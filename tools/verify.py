"""Offline, row-by-row verification of XCDict. No network or optional libraries."""
from collections import Counter, defaultdict
import csv
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
from hashlib import sha256
from itertools import combinations
from graphlib import TopologicalSorter

from catalog import (ARCHIVE, ARTIFACTS, DOCUMENTS, FORMAT, VERSION, BASE_HASH,
                     REVERSE, archive_document, references)
from expand import BASE, BLOCKED, EXCLUDED, expansions, manual_families, pos_set
from lexicon import ROOT, HAN, KIND, FORM_GLOSSES, clean, rows
from expand import reviewed_pairs
from revision import HEADINGS as CHANGE_HEADINGS, PREVIOUS, previous_entries, read_ids, differences, place_examples
from study import HEADINGS, LEVELS, RELATIONS, study_row

ROLE_CODES = {"过去式": "p", "过去时": "p", "第三人称": "3", "现在分词": "i", "过去分词": "d",
              "复数": "s", "比较级": "r", "最高级": "t"}
ROLE = re.compile(r"(?<![a-zA-Z])([a-zA-Z][a-zA-Z'-]*)(?:\s*的)?\s*(" + "|".join(ROLE_CODES) + ")")


def check(ok, *context):
    if not ok:
        raise ValueError(" ".join(map(str, context)))


def check_punctuation(word, gloss):
    # Equal counts alone let reversed brackets or crossed pairs slip through.
    pairs = dict(zip("([（【〔“《", ")]）】〕”》"))
    ends = set(pairs.values())
    stack = []
    for char in gloss:
        if char in pairs:
            stack.append(pairs[char])
        elif char in ends:
            check(stack and stack.pop() == char, "Misplaced punctuation", word, gloss)
    check(not stack, "Unbalanced gloss", word, gloss)


def verify_relations(db, entries, coverage):
    forms = set(db.execute("SELECT lemma,word,pos,code FROM word_forms"))
    forward = {(w, r["word"], r["pos"], c) for w, d in entries.items()
               for r in d["forms"] for c in r["codes"]}
    reverse = {(r["word"], w, r["pos"], c) for w, d in entries.items()
               for r in d["lemmas"] for c in r["codes"]}
    check(forms == forward == reverse, "Form graph mismatch", list(forms ^ reverse)[:5])
    check(Counter(c for w, v, p, c in forms) == Counter(coverage["forms_by_code"]), "Form totals")
    # Check every recorded paradigm, including verb senses attached to homographs.
    verb_codes = defaultdict(set)
    for lemma, _, pos, code in forms:
        if pos == "v":
            verb_codes[lemma].add(code)
    for lemma, codes in verb_codes.items():
        check(set("pdi3") <= codes, "Partial verb paradigm", lemma, sorted(codes))
    complete_verbs = 0
    phrases = dict(rows("verb_phrases.tsv"))
    check(coverage["verb_phrases_with_four_forms"] == len(phrases), "Verb phrase totals")
    for w, zh in phrases.items():
        check(any(s["pos"] == "v" and s["def_zh"] == zh for s in entries[w]["senses"]), "Verb phrase", w)
        for r in entries[w]["forms"]:
            check(r["word"].split(" ", 1)[1] == w.split(" ", 1)[1], "Phrase complement", w, r["word"])
            for code in r["codes"]:
                check((w.split()[0], r["word"].split()[0], "v", code) in forms, "Phrase head", w, r["word"])
    for w, d in entries.items():
        if (" " in w and w not in phrases) or w == "beware":
            continue
        if not any("v" in pos_set(s["pos"]) and s["status"] != "inflected" and
                   not re.search(r"[a-z]\s*的?(?:过去式|过去时|第三人称|现在分词|过去分词|复数|比较级|最高级|ing形式)",
                                 s["def_zh"]) for s in d["senses"]):
            continue
        missing = set("pdi3") - {c for r in d["forms"] if r["pos"] == "v" for c in r["codes"]}
        check(not missing, "Incomplete verb", w, missing)
        complete_verbs += 1
    check(complete_verbs == coverage["verbs_with_four_forms"], "Verb totals", complete_verbs)
    check(complete_verbs - len(phrases) == coverage["single_word_verbs_with_four_forms"], "Single verb totals")
    for w, plural, _ in rows("plurals.tsv"):
        for v in ([plural] if " " in w else plural.split()):
            check((w, v, "n", "s") in forms, "Plural", w, v)
    # A legacy comparative may already carry a valid label but a stale gloss.
    graded = {}
    for w, p, gloss in rows("graded.tsv"):
        check((w, p) not in graded, "Duplicate degree base", w, p)
        graded[w, p] = gloss
        targets = {(r["word"], code) for r in entries[w]["forms"] if r["pos"] == p
                   for code in r["codes"] if code in ("r", "t")}
        check({code for _, code in targets} == {"r", "t"}, "Incomplete degree pair", w, p)
        for target, code in targets:
            wanted = FORM_GLOSSES.get((w, p, target), ("更" if code == "r" else "最") + gloss)
            check(any(p in pos_set(s["pos"]) and wanted in s["def_zh"]
                      and w + " 的" + KIND[code] in s["def_zh"] for s in entries[target]["senses"]),
                  "Degree meaning", w, p, target, wanted)
    for w, p, _ in rows("comparisons.tsv"):
        for code, prefix in (("r", "more "), ("t", "most ")):
            check((w, prefix + w, p, code) in forms, "Comparison", w, p, code)
    for w, full, _ in rows("contractions.tsv"):
        check(any(full in s["def_zh"] for s in entries[w]["senses"]), "Contraction", w, full)
    for w, v, codes, zh in rows("pronouns.tsv"):
        for c in codes.split():
            check((w, v, "pron", c) in forms, "Pronoun", w, v, c)
    for w, v, p, c in forms:
        check(any(p in pos_set(s["pos"]) for s in entries[w]["senses"]), "Missing lemma POS", w, p)
        if w != v:
            check(any(p in pos_set(s["pos"]) and w in s["def_zh"].lower() and KIND[c] in s["def_zh"]
                      for s in entries[v]["senses"]), "Missing relation in definition", w, v, p, c)
    # Catch double-imported forms, including older bowl的现在分词 labels.
    for v, entry in entries.items():
        for r in entry["lemmas"]:
            w = r["word"]
            if r["pos"] != "v" or w == v:
                continue
            markers = (f"（{w} 的", f"（{w}的")
            matches = [s for s in entry["senses"] if "v" in pos_set(s["pos"])
                       and any(marker in s["def_zh"] for marker in markers)]
            check(len(matches) == 1, "Ambiguous verb-form gloss", w, v, len(matches))
    # Verify the actual Chinese text on every non-identical verb form.
    # Homographs may have their own meanings. Only test the cited verb lemma.
    notes = {w: "（" + note + "）" for w, _, _, pos, note in rows("readings.tsv") if pos == "v"}
    for w, d in entries.items():
        variants = [r["word"] for r in d["forms"] if r["pos"] == "v" and r["word"] != w]
        if not variants:
            continue
        verbs = [clean(s["def_zh"].removesuffix(notes.get(w, ""))) for s in d["senses"]
                 if "v" in pos_set(s["pos"]) and s["status"] != "inflected" and not ROLE.search(s["def_zh"])]
        check(verbs, "Missing lexical verb", w)
        for v in variants:
            expected = [FORM_GLOSSES[w, "v", v]] if (w, "v", v) in FORM_GLOSSES else verbs
            check(any("v" in pos_set(s["pos"]) and ("（" + w + " 的") in s["def_zh"]
                      and all(gloss in s["def_zh"] for gloss in expected)
                      for s in entries[v]["senses"]), "Stale verb meaning", w, v, expected)
    # Check the reverse direction as well. A pre-existing gloss such as "rise 的
    # 过去式" must still resolve after an independent sense of rose is added.
    for w, d in entries.items():
        for sense in d["senses"]:
            if sense["status"] == "inflected":
                continue
            for m in ROLE.finditer(sense["def_zh"]):
                lemma, code = m[1].lower(), ROLE_CODES[m[2]]
                check(any((r["word"] == lemma or r["word"].endswith(" " + lemma)) and
                          code in r["codes"] and r["pos"] in pos_set(sense["pos"]) for r in d["lemmas"]),
                      "Unindexed form mentioned in gloss", w, m[0], sense["pos"])
    for w, v, p, codes in [
        ("read", "read", "v", "pd"), ("go", "went", "v", "p"), ("go", "gone", "v", "d"),
        ("be", "were", "aux", "p"), ("live", "lives", "v", "3"), ("life", "lives", "n", "s"),
        ("lie down", "lay down", "v", "p"), ("take off", "taken off", "v", "d"),
        ("elk", "elk", "n", "s"), ("carp", "carp", "n", "s"), ("goldfish", "goldfish", "n", "s"),
        ("goldfish", "goldfishes", "n", "s"), ("fisherwoman", "fisherwomen", "n", "s"),
    ]:
        check(all((w, v, p, c) in forms for c in codes), "Inflection", w, v, p, codes)
    for w, past, pp in rows("irregular.tsv"):
        for vs, c in ((past, "p"), (pp, "d")):
            for v in vs.split():
                if v != "-":
                    check(any((w, v, p, c) in forms for p in ("v", "aux")), "Irregular verb", w, v, c)
    links = set(db.execute("SELECT word,pos,related,related_pos FROM word_family"))
    check(len(links) == 2 * coverage["family_pairs"], "Family totals")
    check(len({w for w, p, v, q in links}) == coverage["family_headwords"], "Family headwords")
    check(dict(db.execute("SELECT pos, COUNT(DISTINCT word) FROM word_family GROUP BY pos"))
          == coverage["family_headwords_by_part"], "Family headwords by POS")
    check(links == {(w, r["pos"], r["word"], r["related_pos"]) for w, d in entries.items()
                    for r in d["family"]}, "Family graph mismatch")
    for w, p, v, q in links:
        check(w != v and (v, q, w, p) in links, "Missing reverse family link", w, v)
        check(any(p in pos_set(s["pos"]) and s["status"] != "inflected" for s in entries[w]["senses"]),
              "Family POS", w, p)
    for w, v in (("iron", "ironic"), ("fin", "finnish"), ("grate", "grateful"), ("paste", "pastor"),
                 ("are", "arable"), ("lie", "liable"), ("cap", "capable"), ("pig", "pigment"),
                 ("dent", "dental"), ("organist", "organism"), ("vie", "viable"), ("bet", "better"),
                 ("let", "letter"), ("live", "liver"), ("tow", "tower"), ("easter", "easterly")):
        check(not any(r["word"] == v for r in entries[w]["family"]), "Unrelated pair", w, v)
    for source, phrase, noun in (("logged in", "log in", "login"), ("came back", "come back", "comeback"),
                                 ("took over", "take over", "takeover"), ("broke down", "break down", "breakdown")):
        check((phrase, source, "v", "p") in forms and (phrase, "v", noun, "n") in links,
              "Verb phrase to noun", source, phrase, noun)
    for lemma, part, adjective, extension, pos in (
            ("benefit", "n", "beneficial", "beneficially", "adv"),
            ("benefit", "v", "beneficial", "beneficially", "adv"),
            ("grammar", "n", "grammatical", "grammatically", "adv"),
            ("risk", "n", "risky", "riskiness", "n"),
            ("risk", "v", "risky", "riskiness", "n"),
            ("nutrition", "n", "nutritious", "nutritiously", "adv")):
        check((lemma, part, adjective, "adj") in links
              and (adjective, "adj", extension, pos) in links
              and (lemma, part, extension, pos) in links,
              "Adjective extension unavailable from base", lemma, part, extension)
    for group in manual_families():
        for a, b in combinations(group, 2):
            if a[0] != b[0]:
                check((*a, *b) in links, "Missing manually curated link", a, b)
    for a, b in reviewed_pairs():
        check((*a, *b) in links, "Missing reviewed family", a, b)
    for w, p, zh, _ in rows("recheck.tsv"):
        check(any(s["status"] != "inflected" and p in pos_set(s["pos"]) and zh in s["def_zh"]
                  for s in entries[w]["senses"]), "Missing reviewed sense", w, p, zh)
    for a, b in rows("separate.tsv"):
        check(a in entries and b in entries and not any(r["word"] == b for r in entries[a]["family"]),
              "Unrelated entries", a, b)
    for a, b in rows("separate_pos.tsv"):
        check((*a.rsplit(":", 1), *b.rsplit(":", 1)) not in links, "Incorrect POS link", a, b)
    for key, group in rows("reviewed_roots.tsv"):
        for w in group.split():
            check(any(r["key"] == key and r["kind"] == "root" for r in entries[w]["morphemes"]),
                  "Missing reviewed root", w, key)
    # Check the longer spelling on every attested noun/adverb pair, including
    # prefixes such as un-/in-. A simple ending must not be counted twice.
    for w, d in entries.items():
        if not w.isalpha() or not w.endswith(("able", "ible")):
            continue
        if not any(m["key"] == "-able, -ible, -ble" for m in d["morphemes"]):
            continue
        for child, pos, full, short in (
                (w[:-1] + "y", "adv", "-ably, -ibly", "-ly1"),
                (w[:-2] + "ility", "n", "-ability, -ibility, -bility, -ubility", "-ty, -ity, -uity, -eity")):
            if (w, "adj", child, pos) in links:
                displayed = {m["key"] for m in entries[child]["morphemes"]}
                check(full in displayed and short not in displayed, "Compound suffix", w, child, full)
    for kind, base, ordinal, _ in rows("alternatives.tsv"):
        if kind == "ordinal" and ordinal.endswith("th"):
            marks = {r["key"] for r in entries[ordinal]["morphemes"]}
            check("-th2" in marks and "-th1" not in marks, "Ordinal ending", ordinal)
    for noun in ("warmth", "growth", "depth", "length", "youth", "regrowth", "width", "strength"):
        marks = {r["key"] for r in entries[noun]["morphemes"]}
        check("-th1" in marks and "-th2" not in marks, "Noun ending", noun)
    for key, group in rows("reviewed_affixes.tsv"):
        for w in group.split():
            check(any(r["key"] == key and r["kind"] not in {"root", "stem"} for r in entries[w]["morphemes"]),
                  "Missing reviewed affix", w, key)
    for head, group in rows("primary_bases.tsv"):
        for child in group.split():
            check(any(r["key"] == "base:" + head for r in entries[child]["morphemes"]),
                  "Missing preferred base", head, child)
    stem_pairs = {(w, m["form"]) for w, d in entries.items() for m in d["morphemes"]
                  if m["kind"] == "stem" and w != m["form"]}
    # A learner following bases must reach a root even across three or more
    # levels. Self references are the headword's own base annotation.
    graph = TopologicalSorter()
    for w, base in sorted(stem_pairs):
        graph.add(w, base)
    graph.prepare()  # raises CycleError with a path if any dependency repeats
    compound_words = set()
    stem_of = {w: key for key, zh, en, group in rows("stems.tsv") for w in group.split()}
    for w, first, second in rows("compounds.tsv"):
        a, b = first.split(":")[0], second.split(":")[0]
        check(w not in compound_words and w in {a + sep + b for sep in ("", "-", " ")}, "Compound", w)
        compound_words.add(w)
        for spelling in [w] + [r["word"] for r in entries[w]["forms"] if r["pos"] == "n"]:
            bases = {m["form"] for m in entries[spelling]["morphemes"] if m["kind"] == "stem"}
            check({stem_of.get(part, part) for part in (a, b)} <= bases, "Compound stem", spelling, bases)
    check(len(compound_words) == coverage["analyzed_compounds"], "Compound totals")
    for w in phrases:
        check(any(r["kind"] == "stem" for r in entries[w]["morphemes"]), "Verb phrase base", w)
    for a, b in (("basket", "ball"), ("book", "shelf"), ("swimming", "pool"), ("school", "bag")):
        check(not any(r["word"] == b for r in entries[a]["family"]), "Unrelated compound parts", a, b)
    alternatives = set(db.execute("SELECT * FROM word_alternatives"))
    check(len(alternatives) == 2 * coverage["alternative_pairs"], "Alternative totals")
    check(alternatives == {(w, r["word"], r["kind"], r["note"]) for w, d in entries.items()
                           for r in d["alternatives"]}, "Alternative graph mismatch")
    check(Counter(k for w, v, k, note in alternatives) == coverage["alternatives_by_kind"], "Alternative labels")
    for w, v, k, note in alternatives:
        check(w != v and (v, w, REVERSE[k], note) in alternatives, "Reverse alternative", w, v)
    for k, w, v, note in rows("alternatives.tsv"):
        check((w, v, "uk" if k == "us_uk" else k, "" if note == "-" else note) in alternatives,
              "Missing alternative", w, v)
        if k == "ordinal":
            check(all(any(s["pos"] == "num" for s in entries[x]["senses"]) for x in (w, v)), "Numerals", w, v)
    # A reversed source row would still pass a graph symmetry check.
    variants = {(w, v, k) for w, v, k, _ in alternatives}
    for us, uk in (("color", "colour"), ("organization", "organisation"),
                   ("mustache", "moustache"), ("pajama", "pyjama"),
                   ("esophagus", "oesophagus"), ("esophageal", "oesophageal"),
                   ("esophagitis", "oesophagitis"), ("hemoglobin", "haemoglobin"),
                   ("mollusk", "mollusc"), ("dike", "dyke"), ("edema", "oedema"),
                   ("disheveled", "dishevelled"), ("edematous", "oedematous"),
                   ("stigmatize", "stigmatise"), ("metastasize", "metastasise"),
                   ("ostracize", "ostracise"), ("valor", "valour"), ("ocher", "ochre"),
                   ("encyclopedic", "encyclopaedic"), ("encyclopedist", "encyclopaedist"),
                   ("diarrheal", "diarrhoeal"), ("leukemia", "leukaemia")):
        check((us, uk, "uk") in variants and (uk, us, "us") in variants, "Regional spelling", us, uk)
    for short, long, zh in expansions():
        check(any(r["word"] == long and r["kind"] == "expanded" for r in entries[short]["alternatives"]),
              "Unlinked contraction", short, long)
        if " " in long:
            check(any(s["def_zh"] == zh for s in entries[long]["senses"]), "Expanded sense", long)
    for w, p, us, uk, en, zh in rows("usage.tsv"):
        check(any(p in pos_set(s["pos"]) and {"en": en, "zh": zh} in s["examples"]
                  for s in entries[w]["senses"]), "Missing bilingual example", w, p, en)
    for w, us, uk, p, note in rows("readings.tsv"):
        d = entries[w]
        check((us, uk) == (d["phonetic_us"], d["phonetic_uk"]), "Homograph pronunciation", w)
        if p != "-":
            check(any(p in pos_set(s["pos"]) and note in s["def_zh"] for s in d["senses"]), "Reading note", w)
    roots = {k: dict(key=k, form=f, kind=t, origin=o, def_zh=zh, def_en=en)
             for k, f, t, o, zh, en in db.execute("SELECT * FROM morphemes")}
    check(len(roots) == coverage["morphemes"] and all(HAN.search(x["def_zh"]) for x in roots.values()),
          "Morpheme inventory")
    check(Counter(r["kind"] for r in roots.values()) == coverage["morphemes_by_kind"], "Morpheme kinds")
    all_kinds = set(coverage["morphemes_by_kind"])
    for column, kinds in [("with_historical_roots", {"root"}), ("with_stems", {"stem"}),
                          ("with_affixes", all_kinds - {"root", "stem"}), ("with_morphemes", all_kinds)]:
        check(coverage[column] == len({w for w, key in db.execute("SELECT word,key FROM word_morphemes")
                                       if roots[key]["kind"] in kinds}), column)
    check(set(db.execute("SELECT * FROM word_morphemes")) ==
          {(w, r["key"], r["via"]) for w, d in entries.items() for r in d["morphemes"]}, "Root graph")
    for w, d in entries.items():
        if any(r["word"] != w and r["pos"] in {"n", "v", "adj", "adv"} for r in d["lemmas"]):
            check(any(r["kind"] == "stem" for r in d["morphemes"]), "Missing form base", w)
        lemma_pos = defaultdict(set)
        for item in d["lemmas"]:
            lemma_pos[item["word"]].add(item["pos"])
        for r in d["morphemes"]:
            if r["key"].startswith("base:") and r["form"] in lemma_pos:
                relevant = lemma_pos[r["form"]] & {"n", "adj", "v", "adv"}
                shown = {m["key"].rsplit(":", 1)[1] for m in d["morphemes"]
                         if m["key"].startswith("base:") and m["form"] == r["form"]}
                other = {x["related_pos"] for x in d["family"] if x["word"] == r["form"]}
                check(not relevant or (relevant <= shown and shown <= relevant | other),
                      "Wrong lemma POS in stem", w, r["key"], relevant, shown)
            check(r == dict(**roots[r["key"]], via=r["via"]), "Root definition", w, r)
            parents = {w} | {x["word"] for x in d["lemmas"]}
            check(r["via"] in parents or any(x["word"] == r["via"] for v in parents for x in entries[v]["family"]),
                  "Root path", w, r)
    expected = references({})
    actual = defaultdict(set)
    for n, t, w in db.execute("SELECT * FROM syllabus_words"):
        actual[n, t].add(w)
        check(t in entries[w]["tag"].split(), "Missing syllabus tag", n, t, w)
    for key, words in expected.items():
        check(words == actual[key], "Reference discrepancy", key, list(words ^ actual[key])[:5])
    for (n, t), words in actual.items():
        check(coverage["reference_coverage"][n][t] == {"spellings": len(words), "missing": []}, n, t)
    check(coverage["reference_union"] == len(set().union(*actual.values())), "Reference union")
    # Independently check the published reference paths against SQLite.
    adjacency = defaultdict(set)
    for a, b in db.execute("""SELECT lemma, word FROM word_forms
                              UNION ALL SELECT word, related FROM word_family
                              UNION ALL SELECT word, related FROM word_alternatives"""):
        if a != b:
            adjacency[a].add(b)
            adjacency[b].add(a)
    pairs = direct = 0
    through = []
    for source in ("compulsory", "standards", "senior_2025"):
        for number, (tag, head, *words) in enumerate(rows(source + ".tsv", False), 1):
            for word in words:
                if head == word:
                    continue
                pairs += 1
                if word in adjacency[head]:
                    direct += 1
                else:
                    via = sorted(adjacency[head] & adjacency[word])
                    check(via, "Disconnected reference group", source, number, tag, head, word)
                    through.append(dict(source=source, row=number, tag=tag, head=head, word=word, via=via))
    check(coverage["grouped_references"] == dict(pairs=pairs, direct=direct, via_one=through, missing=[]),
          "Grouped reference path counts")
    levels = defaultdict(lambda: {"listed": set(), "with_forms": set(), "with_families": set()})
    for t, w, v, rel in db.execute("SELECT * FROM exam_vocabulary"):
        check(t in entries[w]["tag"].split() and v in entries, "Exam word", t, w, v)
        check(rel in {"listed", "lemma", "form", "family", "family_form"} and (rel == "listed") == (w == v),
              "Exam relationship", t, w, v, rel)
        level = levels[t]
        if rel == "listed":
            level["listed"].add(v)
        if rel in {"listed", "lemma", "form"}:
            level["with_forms"].add(v)
        level["with_families"].add(v)
    check({t: {k: len(v) for k, v in x.items()} for t, x in levels.items()} == coverage["by_exam"],
          "Exam expansion totals")
    # Examples of regular, irregular, identical, variant and ambiguous forms.
    for lemma, targets in {
        "confirm": "confirmed confirms confirming", "offer": "offered offers offering",
        "write": "wrote written writing writes", "stop": "stopped stopping", "try": "tries trying tried",
        "study": "studied studies studying", "run": "runs ran running run", "see": "saw seen",
        "lie": "lay lied lying lain", "lay": "laid", "be": "am are is was were been being",
        "travel": "traveled travelled traveling travelling", "learn": "learned learnt",
        "leave": "left", "teach": "taught", "understand": "understood", "cut": "cut",
        "overspend": "overspent", "unmake": "unmade", "outspread": "outspread",
        "sunburn": "sunburned sunburnt", "clothe": "clothed clad", "spotlight": "spotlighted spotlit",
        "panel": "paneled panelled paneling panelling", "spokesperson": "spokespeople spokespersons",
        "child": "children", "person": "people", "goose": "geese", "life": "lives",
        "live": "lives", "mouse": "mice", "foot": "feet", "business": "businesses",
        "witness": "witnesses", "good": "better best", "well": "better best",
        "bookshelf": "bookshelves", "fireman": "firemen", "daydream": "daydreamed daydreamt",
        "prefix": "prefixes prefixed prefixing", "suffix": "suffixes suffixed suffixing",
        "bad": "worse worst", "happy": "happier happiest", "big": "bigger biggest",
        "fast": "faster fastest", "far": "farther further farthest furthest",
        "sling": "slung slinging", "handwrite": "handwrote handwritten handwriting",
        "stepchild": "stepchildren", "subspace": "subspaces", "admin": "admins",
        "pistol": "pistols pistoling pistolling pistoled pistolled",
        "thickness": "thicknesses", "signing": "signings", "renewable": "renewables",
        "furnishing": "furnishings", "belonging": "belongings", "taking": "takings",
    }.items():
        found = {r["word"] for r in entries[lemma]["forms"]}
        check(set(targets.split()) <= found, lemma, "missing:", set(targets.split()) - found)
    for w in ("goed", "writed", "writting", "runned", "happyness", "teached", "buyed", "swimed",
              "informations", "equipments", "advices", "furnitures", "controled", "controling",
              "regretably", "truely", "creater", "invester", "childs", "lied down", "born in mind",
              "hanged out", "ringed up", "taked off", "putted on", "humourous", "jewelery", "develope",
              "overspended", "outspreaded", "unmaked", "underlayed", "winded up", "winded down"):
        check(w not in entries, "Nonstandard form", w)
    for w, p, fragment in [
        ("confirmed", "v", "确认"), ("confirmed", "adj", "证实"), ("offered", "v", "提供"),
        ("written", "v", "过去分词"), ("written", "adj", "书面"), ("saw", "n", "锯"),
        ("lies", "n", "谎言"), ("lies", "v", "说谎"), ("lie", "v", "躺"), ("lied", "v", "说谎"),
        ("successful", "adj", "成功"), ("successfully", "adv", "成功"), ("education", "n", "教育"),
        ("children", "n", "孩子"), ("wrote", "v", "写"), ("independent", "adj", "独立"),
        ("proposed", "v", "求婚"), ("winded", "v", "喘不过气"), ("wound", "v", "缠绕"),
        ("relaid", "v", "重新铺设"), ("relayed", "v", "转述"), ("underlaid", "v", "支撑"),
        ("underlay", "v", "基础"), ("wound up", "v", "结束"), ("unfriended", "v", "删除好友"),
        ("muscularly", "adv", "肌肉"), ("planetary", "adj", "行星"), ("gymnasts", "n", "体操运动员"),
        ("parents", "n", "父母"), ("peoples", "n", "各民族"), ("contents", "n", "目录"),
        ("effects", "n", "个人财物"), ("alps", "n", "阿尔卑斯"), ("employment", "n", "就业"),
        ("proposed", "adj", "拟议"), ("stolen", "adj", "被盗"), ("terms", "n", "关系"),
        ("unhesitatingly", "adv", "毫不犹豫"), ("implacability", "n", "不可调和"),
        ("overlay", "v", "overlie 的过去式"), ("overlaid", "v", "overlay 的过去式和过去分词"),
        ("overlain", "v", "overlie 的过去分词"), ("worst", "adv", "最糟"),
        ("narrower", "adj", "比较级"), ("homeowner", "n", "房主"),
        ("homeownership", "n", "住房所有权"), ("badgering", "n", "纠缠"),
        ("baffled", "adj", "困惑"), ("supposedly", "adv", "据说"), ("takings", "n", "营业收入"),
        ("self-consciousness", "n", "自我意识"), ("well-written", "adj", "文笔"),
        ("irreverence", "n", "不敬"), ("gamer", "n", "玩家"), ("renewables", "n", "可再生能源"),
        ("values", "n", "价值观"), ("values", "n", "数值"), ("arts", "n", "文科"),
        ("arms", "n", "武器"), ("arms", "n", "手臂"), ("arms", "v", "武装"),
        ("wrote", "v", "作曲"), ("writing", "v", "编写"), ("mistaken", "v", "错当"),
        ("riskiness", "n", "危险性"), ("pedestrianised", "v", "步行区"),
        ("stereotype", "v", "刻板印象"), ("wrote off", "v", "注销"),
        ("watercolorists", "n", "水彩画家"), ("watercolourists", "n", "水彩画家"),
        ("groomed", "v", "培养"), ("grooming", "v", "梳理"), ("franked", "v", "邮资"),
        ("marines", "n", "海军陆战队"), ("supporting", "adj", "佐证"), ("elements", "n", "恶劣天气"),
        ("mint", "n", "薄荷"), ("mints", "n", "薄荷糖"), ("minted", "v", "铸造"),
        ("sickly", "adj", "多病"), ("sublime", "adj", "壮丽"), ("sublimity", "n", "崇高"),
        ("sublimely", "adv", "极其"), ("disposable", "adj", "一次性"), ("exceptional", "adj", "非凡"),
        ("uphill", "adj", "艰难"), ("clockwise", "adv", "顺时针"), ("anticlockwise", "adv", "逆时针"),
        ("bass", "n", "/bæs/"), ("elk", "n", "马鹿"), ("trout", "n", "鳟鱼"), ("carp", "n", "鲤鱼"),
        ("carp", "v", "挑剔"), ("fishing rods", "n", "钓鱼竿"), ("swordfish", "n", "剑鱼"),
        ("denomination", "n", "面额"), ("realization", "n", "领悟"), ("realisation", "n", "领悟"),
        ("alder", "n", "（植物）"), ("alkaloid", "n", "（化学）"),
        ("barometer", "n", "晴雨表"), ("wattage", "n", "功率"), ("regrowth", "n", "重新生长"),
        ("riflemen", "n", "步枪手"), ("voltmeter", "n", "电压表"), ("volatility", "n", "波动性"),
        ("withdrawal", "n", "取款"), ("artistry", "n", "艺术技巧"), ("royalties", "n", "版税"),
    ]:
        check(any(p in pos_set(s["pos"]) and fragment in s["def_zh"] for s in entries[w]["senses"]),
              "Missing meaning", w, p, fragment)
    for w, k in (("confirmed", "firm"), ("offered", "fer, lat2, -late"), ("written", "write"),
                 ("application", "-ation"), ("applications", "-ation"), ("decision", "-ion"),
                 ("convenience", "-ance, -ence, -ency, -ancy"), ("winner", "-er, -or, -ar2"),
                 ("farmers", "base:farm:v"), ("identification", "-faction, -ification, -efaction")):
        check(k in {r["key"] for r in entries[w]["morphemes"]}, "Missing root", w, k)
    for w in ("application", "applications", "implication", "multiplication", "misapplication"):
        check(not any(r["key"] == "-faction, -ification, -efaction" for r in entries[w]["morphemes"]),
              "Spurious suffix", w)
    for w, wanted in {
        "carefully": {"care", "-ful1", "-ly1"}, "carelessness": {"care", "-less", "-ness"},
        "beautifully": {"beauty", "-ful1", "-ly1"}, "unsuccessfully": {"un-1", "-ful1", "-ly1"},
        "independently": {"in-2", "pend, pens", "-ly1"},
        "inpatient": {"in-1", "base:patient:n"}, "technician": {"techn, techno", "-ician"},
        "leadership": {"lead", "-ship"}, "foreword": {"fore-", "base:word:n"},
        "dice": {"base:die:n"}, "cleaner": {"base:clean:adj", "base:clean:v"},
        "self-consciousness": {"self-", "-ness"}, "well-written": {"well-", "write"},
        "reliably": {"-ably, -ibly"}, "credibly": {"-ably, -ibly"},
        "credibility": {"-ability, -ibility, -bility, -ubility"},
        "possibilities": {"-ability, -ibility, -bility, -ubility"},
        "reconfirmation": {"re-", "con-", "firm", "-ation"},
        "educationally": {"-ation", "-al2, -ial, -ual", "-ly1", "duc, duct"},
        "found": {"fund, found", "fus, found2", "base:find:v"},
        "foundation": {"fund, found", "-ation"}, "co-founder": {"co-", "fund, found"},
        "foundry": {"fus, found2"}, "refundable": {"fus, found2", "re-"},
        "gravely": {"grav", "-ly1"}, "graveyards": {"base:grave:n"},
        "defile": {"fil2"}, "self-confidently": {"self-", "-ly1"},
        "laborers": {"labor, laborat, lab"}, "labourers": {"labor, laborat, lab"},
        "organization": {"-ization"}, "organisation": {"-ization"},
        "organizations": {"-ization"}, "organisations": {"-ization"}, "pressurisation": {"-ization"},
        "reoffered": {"re-", "fer, lat2, -late"}, "disconfirmation": {"dis-", "firm"},
        "ingratiatingly": {"grat", "-ly1"}, "encyclopaedia": {"cycl, cyclo", "ped2, pedo"},
    }.items():
        check(wanted <= {r["key"] for r in entries[w]["morphemes"]}, "Layered derivation", w)
    for w, invalid in (("multiplication", "-ly1"), ("multiplied", "-ly1"), ("informed", "in-2"),
                       ("dependence", "-ant, -ent"), ("inefficiency", "-cy"), ("faithful", "-ful2"),
                       ("technician", "-an, -ian, -ean"), ("impaired", "im-2"), ("inpatient", "in-2"),
                       ("foundation", "fus, found2"), ("founders", "fus, found2"),
                       ("cofounder", "fus, found2"), ("well-founded", "fus, found2"),
                       ("foundling", "fund, found"), ("refundable", "fund, found"),
                       ("graving", "grav"), ("graves", "grav"), ("gravers", "grav"),
                       ("graveyards", "grav"), ("defilement", "fil2"), ("defiling", "fil2"),
                       ("organisation", "-ation"), ("organization", "-ation"),
                       ("improvisation", "-ization"), ("improvise", "-ize, -ise"),
                       ("improvise", "base:improv:adj"), ("specify", "base:spec:n"),
                       ("static", "base:stat:n"), ("advertise", "-ize, -ise"),
                       ("stably", "-ably, -ibly"), ("reliably", "-ly1"),
                       ("worse", "-ly1"), ("worst", "-ly1"), ("dice", "base:die:v")):
        check(invalid not in {r["key"] for r in entries[w]["morphemes"]}, "Unrelated affix", w, invalid)


def verify_db(path, entries, coverage):
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "DB integrity")
        check(not db.execute("PRAGMA foreign_key_check").fetchall(), "Foreign key failure")
        check(db.execute("PRAGMA user_version").fetchone() == (FORMAT,), "DB version")
        ids, found, old_ids = {}, defaultdict(list), {}
        for i, w, us, uk, phon, tag, freq in db.execute("SELECT * FROM words"):
            ids[i] = w
            d = entries[w]
            check((us, uk, phon, tag, freq) == (d["phonetic_us"], d["phonetic_uk"], d["phonetic"],
                                                d["tag"], d["frequency"]), "SQL word", w)
        check(set(ids.values()) == set(entries), "SQL word set")
        for sid, i, p, zh, en, ex, status in db.execute(
                "SELECT s.*,t.status FROM senses s LEFT JOIN sense_status t ON t.sense_id=s.id ORDER BY s.id"):
            w = ids[i]
            found[w].append(dict(pos=p, def_zh=zh, def_en=en, examples=json.loads(ex), status=status))
            old_ids[sid] = w
        culture = {ids[i]: dict(origin_lang=o, category=c, note_zh=zh, note_en=en)
                   for i, o, c, zh, en in db.execute("SELECT * FROM culture_notes")}
        check(len(culture) == coverage["with_culture"], "Culture totals")
        for w, d in entries.items():
            check(found[w] == d["senses"] and d["culture"] == culture.get(w), "SQL sense or note", w)
        with zipfile.ZipFile(BASE) as z:
            old = json.loads(z.read("xcdict.json"))
        sid = 0
        for i, d in enumerate(old, 1):
            w = d["word"]
            check(ids[i] == w and d["culture"] == culture.get(w), "Baseline word ID or note", i, w)
            for s in d["senses"]:
                sid += 1
                check(old_ids[sid] == w, "Baseline sense", sid, w)
            def pairs(senses):
                return Counter((e["en"], e["zh"]) for s in senses for e in s["examples"])
            check(pairs(d["senses"]) <= pairs(found[w]), "Lost baseline example", w)
        check((len(old), sid) == (13524, 16878), "Baseline totals")
        verify_relations(db, entries, coverage)
    finally:
        db.close()


def verify_csv(path, entries):
    seen = set()
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == "word phonetic definition translation pos collins oxford tag bnc frq exchange".split(),
              "CSV fields")
        for row in reader:
            w = row["word"]
            check(w not in seen and w in entries and None not in row, "CSV word", w)
            seen.add(w)
            d = entries[w]
            for k, lang in (("translation", "def_zh"), ("definition", "def_en")):
                check(row[k] == r"\n".join(f"{s['pos']}. {s[lang]}" for s in d["senses"] if s[lang]), k, w)
            check(row["tag"] == d["tag"] and row["phonetic"] == d["phonetic"] and
                  row["pos"] == "/".join(dict.fromkeys(s["pos"] for s in d["senses"])), "CSV values", w)
            pairs = dict(kv.split(":", 1) for kv in row["exchange"].split("/") if kv)
            for c, v in pairs.items():
                if c not in "01":
                    check(any(r["word"] == v and c in r["codes"] for r in d["forms"]), "CSV form", w, v, c)
            codes = {c for r in d["forms"] for c in r["codes"]} & set("pdi3rts")
            check(codes == pairs.keys() - {"0", "1"}, "CSV forward codes", w)
            if any(r["word"] != w for r in d["lemmas"]):
                linked = [r for r in d["lemmas"] if r["word"] == pairs.get("0")]
                check(linked and {c for r in linked for c in r["codes"]} & set("pdi3rts") ==
                      set(pairs.get("1", "")), "CSV lemma", w)
    check(seen == set(entries), "CSV word set")


def verify_study(path, entries, coverage):
    expected = {w for w, d in entries.items() if "typo" not in d["tag"].split()}
    seen, counts = set(), defaultdict(Counter)
    code = {v: k for k, v in RELATIONS.items()}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        check(next(reader) == HEADINGS, "Study columns")
        for row in reader:
            w = row[0]
            check(w in expected and w not in seen and len(row) == len(HEADINGS), "Study word", w)
            check(bool(row[4]) == bool(row[5]) and all(name + " " in row[5] for name in row[4].split("；") if name),
                  "Study family definitions", w)
            seen.add(w)
            levels = {}
            for tag, label in zip(LEVELS, row[-len(LEVELS)-1:-1]):
                check((label == RELATIONS["listed"]) == (tag in entries[w]["tag"].split()), "Study tag", tag, w)
                if label:
                    levels[tag] = code[label]
                    counts[tag][code[label]] += 1
            check(row == study_row(entries[w], entries, levels), "Study contents", w)
    check(seen == expected and len(seen) == coverage["study_headwords"], "Study words")
    for tag in LEVELS:
        c = counts[tag]
        check(coverage["by_exam"][tag] == dict(listed=c["listed"], with_forms=c["listed"]+c["lemma"]+c["form"],
                                               with_families=sum(c.values())), "Study level totals", tag)


def verify_lookup(archive):
    # The script and DB must already match the trusted files byte for byte.
    with TemporaryDirectory(prefix="离线词典 ") as tmp:
        directory = Path(tmp)
        for name in ("xcdict.db", "lookup.py"):
            (directory / name).write_bytes(archive.read(name))

        def run(*words, code=0):
            result = subprocess.run([sys.executable, "-I", "-X", "utf8", "lookup.py", *words],
                                    cwd=tmp, capture_output=True, encoding="utf-8", timeout=30)
            check(result.returncode == code, "CLI", words, result.stderr, result.stdout[:120])
            return result.stdout + result.stderr

        out = run("--family", "--examples", "Confirmed", "offered", "written", "  GAVE   UP ",
                  "technologies", "children", "More Focused", "They’re", "successfully", "colours",
                  "went camping", "her", "lives", "she's", "fifth", "wound up", "friendlies")
        for text in ("原形  confirm (v)", "原形  offer (v)", "原形  write (v)", "同族  writer (n)",
                     "The hotel confirmed", "书面的", "wrote（过去式）", "原形  give up (v)",
                     "原形  technology (n)", "原形  child (n)", "原形  focused (adj)",
                     "完整形式  they are", "同族  success (n)", "美式常用  colors",
                     "原形  go camping (v)", "原形  she (pron)", "原形  live (v)", "原形  life (n)",
                     "完整形式  she is", "完整形式  she has", "对应基数词  five",
                     "原形  wind up (v)", "原形  friendly (n)"):
            check(text in out, "Packaged lookup", text)
        review = run("--family", "--examples", "values", "mint", "bass", "fisherwomen", "overfishing")
        for text in ("Enter the two values", "reflect our values", "coach values teamwork", "mint condition",
                     "three bass", "plays bass", "原形  fisherwoman (n)", "原形  overfish (v)"):
            check(text in review, "Packaged review example", text)
        homographs = run("--db", "xcdict.db", "--family", "better", "saw")
        for text in ("词形  well (n)", "词形  well (v)", "词形  good (n)", "词形  see (n)"):
            check(text not in homographs, "Wrong parent POS", text)
        out = run("--family", "--examples", "BOOKSHELVES", "schoolbags", "swimming pools", "carefully",
                  "financial crises", "parts of speech", "word families", "prefixes")
        for text in ("原形  bookshelf (n)", "词基  book ", "词基  shelf ", "另一写法  school bags",
                     "原形  swimming pool (n)", "后缀  -ful ", "后缀  -ly ", "原形  financial crisis (n)",
                     "The two financial crises", "原形  part of speech (n)", "原形  word family (n)",
                     "原形  prefix (n)", "原形  prefix (v)"):
            check(text in out, "Packaged compound and affix lookup", text)
        revision = run("--family", "--examples", "Jan.", "others", "commoner", "fitting", "electricity",
                       "fact", "reallocation", "footer", "singer", "neurologically", "untypical")
        for text in ("一月", "原形  other (pron)", "平民", "更常见的", "new light fittings",
                     "词根  electr ", "同族  factually (adv)", "重新分配", "词基  foot ",
                     "词基  sing ", "神经学", "非典型的"):
            check(text in revision, "Revised lookup", text)
        for text in ("同族  singe (v)", "同族  foot (v)"):
            check(text not in revision, "Unrelated family link", text)
        check("未收录" in run("no_such_word_in_xcdict", code=1), "Unknown word")
        check("找不到词典文件" in run("--db", "absent.db", "write", code=2) and
              not (directory / "absent.db").exists(), "Read-only lookup")


def verify_revision(dist, entries, coverage):
    previous = previous_entries()
    db = sqlite3.connect((dist / "xcdict.db").as_uri() + "?mode=ro", uri=True)
    try:
        read_ids(db, entries)
    finally:
        db.close()
    old_max = max(s["_id"] for d in previous.values() for s in d["senses"])
    old_map = {s["_id"]: w for w, d in previous.items() for s in d["senses"]}
    old_wid = max(d["_id"] for d in previous.values())
    for w, d in entries.items():
        check((d["_id"] == previous[w]["_id"] if w in previous else d["_id"] > old_wid),
              "Reassigned word ID", w)
        for s in d["senses"]:
            check(s["_id"] > old_max or old_map.get(s["_id"]) == w, "Reassigned sense ID", w, s["_id"])
    for w, d in previous.items():
        check(w in entries and entries[w]["culture"] == d["culture"], "Previous word or note", w)
    place_examples(previous, entries, verify=True)
    original_examples = sum(len(s["examples"]) for d in previous.values() for s in d["senses"])
    extra = list(rows("review_examples.tsv"))
    check(coverage["examples"] == original_examples + len(extra), "Bilingual pair totals")
    check(coverage["previous_review"]["added_examples"] == len(extra), "Added examples")
    for w, pos, hint, en, zh in extra:
        targets = [s for s in entries[w]["senses"] if {"en": en, "zh": zh} in s["examples"]]
        check(len(targets) == 1 and hint in targets[0]["def_zh"] and pos in pos_set(targets[0]["pos"]),
              "New example assigned incorrectly", w, pos, hint, en)
    check(sum(len(s["examples"]) for d in entries.values() for s in d["senses"]) == coverage["examples"],
          "Example totals")
    summary, changes = differences(previous, entries)
    check(summary == coverage["previous_review"], "Revision summary")
    check(len(previous) + summary["added_headwords"] == len(entries), "Previous headwords")
    check(summary["scanned_senses"] + summary["added_senses"] - summary["removed_senses"]
          == coverage["senses"], "Previous senses")
    with (dist / "xcdict_changes.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        check(next(reader) == CHANGE_HEADINGS, "Revision headings")
        for row in changes:
            check(len(row) == len(CHANGE_HEADINGS) and next(reader) == row, "Revision row", row[0])
        check(next(reader, None) is None, "Extra revisions")


def verify(root=ROOT):
    dist, release = root / "dist", root / "release"
    coverage = json.loads((dist / "coverage.json").read_text(encoding="utf-8"))
    records = json.loads((dist / "xcdict.json").read_text(encoding="utf-8"))
    entries = {d["word"]: d for d in records}
    check(coverage["version"] == VERSION and len(entries) == len(records) == coverage["headwords"], "JSON total")
    # Keep the numbers a learner sees in the manual in step with the release.
    manual = (ROOT / "README.md").read_text(encoding="utf-8")
    ref = coverage["grouped_references"]
    previous = coverage["previous_review"]
    check(f"**v{VERSION}**" in manual and f"/release/{ARCHIVE})" in manual, "README version")
    for target in re.findall(r"\]\(([^)]+)\)", manual):
        if target.startswith("https://"):
            check(target == f"https://github.com/xiaocong612/XCDict/raw/refs/heads/main/release/{ARCHIVE}",
                  "README download URL", target)
        else:
            folder = root if target.startswith(("dist/", "release/")) and target not in (
                f"release/{BASE.name}", f"release/{PREVIOUS.name}") else ROOT
            check((folder / target).exists(), "README link", target)
    for number, unit in (
            (coverage["headwords"], "个词头"), (coverage["study_headwords"], "个词头"),
            (coverage["senses"], "个义项"), (coverage["examples"], "组双语例句"),
            (coverage["family_pairs"], "对同族词"), (coverage["with_morphemes"], "个词头有构词信息"),
            (coverage["with_historical_roots"], "个词头标注了历史词根"),
            (coverage["with_phonetic"], "个词头至少有一种音标"),
            (coverage["verbs_with_four_forms"], "个动词或动词短语"),
            (previous["added_headwords"], "个词头"), (previous["examples_reassigned"], "组例句的归属"),
            (coverage["analyzed_compounds"], "个合写"), (coverage["verb_phrases_with_four_forms"], "个动词短语"),
            (coverage["reference_union"], "个不同拼写"), (ref["pairs"], "组关联"),
            (ref["direct"], "组能从行首词直接查到"), (len(ref["via_one"]), "组需要经过另一个词"),
            (previous["scanned_headwords"], "个词头"), (previous["scanned_senses"], "个义项"),
            (previous["added_examples"], "组中英对照例句"),
            (coverage["by_tag"]["typo"], "个旧版错拼词头")):
        check(f"{number:,} {unit}" in manual, "Update README count", number, unit)
    for tag, name in LEVELS.items():
        sizes = coverage["by_exam"][tag]
        columns = " | ".join(f"{sizes[k]:,}" for k in ("listed", "with_forms", "with_families"))
        check(sizes["listed"] == coverage["by_tag"][tag] and
              f"| {name} | `{tag}` | {columns} |" in manual.splitlines(), "Update README exam row", tag)
    count = Counter()
    check(not EXCLUDED.intersection(entries), "Excluded spelling", EXCLUDED.intersection(entries))
    for w, d in entries.items():
        check(w and " ".join(w.lower().split()) == w and d["senses"] and d["tag"], "Invalid headword", w)
        check(len(d["senses"]) == len({(s["pos"], s["def_zh"]) for s in d["senses"]}), "Duplicate sense", w)
        for s in d["senses"]:
            zh = s["def_zh"]
            check(not re.search(r"\[[一-龥]+\]", zh), "Unexpanded domain label", w, zh)
            # A field label such as 【天】 is not a definition. Count Chinese
            # content outside parenthetical labels and reject truncated text.
            content = re.sub(r"〔[^〕]*〕|【[^】]*】|\[[^\]]*\]|（[^）]*）|\([^)]*\)", "", zh)
            check(s["pos"] and HAN.search(content), "Missing Chinese meaning", w, zh)
            check(not re.search(r"[<>�■□]|[，；]{2}|^[，；]|[，；]$", zh), "Malformed gloss", w, zh)
            check_punctuation(w, zh)
            check(all((w, p) not in BLOCKED for p in pos_set(s["pos"])), "Invalid POS", w, s["pos"])
            count[s["status"]] += 1
    check(sum(count.values()) == coverage["senses"] and count == Counter(coverage["senses_by_status"]), "Sense totals")
    check(Counter(t for d in records for t in d["tag"].split()) == coverage["by_tag"], "Tags")
    verify_db(dist / ARTIFACTS[0], entries, coverage)
    verify_csv(dist / ARTIFACTS[2], entries)
    verify_study(dist / "xcdict_study.csv", entries, coverage)
    verify_revision(dist, entries, coverage)
    with zipfile.ZipFile(release / ARCHIVE) as z:
        check(len(z.namelist()) == len(set(z.namelist())), "Duplicate ZIP entry")
        for name in ARTIFACTS:
            check(z.read(name) == (dist / name).read_bytes(), "ZIP", name)
        check(z.read("lookup.py") == (ROOT / "tools/lookup.py").read_bytes().replace(b"\r\n", b"\n"), "ZIP lookup")
        for name in list(DOCUMENTS) + [
                "licenses/" + p.name for p in sorted((ROOT / "licenses").glob("*.txt"))]:
            check(z.read(name) == archive_document(name, ROOT / name), "ZIP docs", name)
        offline = z.read("README.md").decode("utf8")
        check("<!-- repository" not in offline and "tools/" not in offline and "dist/" not in offline
              and "release/" not in offline, "Repo-only instructions in offline manual")
        for target in re.findall(r"\]\(([^)]+)\)", offline):
            check(target in z.namelist() or (target.endswith("/") and any(n.startswith(target) for n in z.namelist())),
                  "ZIP manual link", target)
        verify_lookup(z)
    sums = (release / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    paths = {f"dist/{name}" for name in ARTIFACTS} | {
        f"release/{BASE.name}", f"release/{PREVIOUS.name}", f"release/{ARCHIVE}"}
    check(len(sums) == len(paths) and sha256(BASE.read_bytes()).hexdigest() == BASE_HASH, "Hash list")
    for line in sums:
        expected, name = line.split("  ", 1)
        paths.remove(name)
        path = ROOT / name if name in {f"release/{BASE.name}", f"release/{PREVIOUS.name}"} else root / name
        check(sha256(path.read_bytes()).hexdigest() == expected, "SHA-256", name)
    print(f"Verified {len(entries):,} headwords, {sum(count.values()):,} senses, "
          f"{sum(coverage['forms_by_code'].values()):,} form codes, {coverage['family_pairs']:,} "
          "family pairs, reference lists, old IDs, examples, notes, database, JSON, CSV, ZIP, CLI and checksums.")


if __name__ == "__main__":
    verify()
