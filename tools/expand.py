"""Join syllabus data, independent lexical senses, word families and forms."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
import json
import re
import zipfile

from affixes import pairs, supported, EXCLUDE_PAIRS, candidates as affix_candidates

from lexicon import (ROOT, POS, MORPH, KIND, FORM_GLOSSES, DEGREE,
                     rows, clean, readable_labels, load_ecdict, meanings, morphology, forms, exchanges)

BASE = ROOT / "release/XCDict-v1.0.1.zip"
TYPOS = dict(datebase="database", groa="groan", guilde="guild", lvory="ivory", relinguish="relinquish",
             behavious="behaviour", eletricity="electricity", lowa="iowa", reservior="reservoir", loder="loader",
             merchandis="merchandise", misinterprete="misinterpret")
# Never attach new secondary meanings or paradigms to spurious acronym matches.
PROTECT = set("""
an as be are is am was were could would should might may did does had has been your us
her its my our his me him it we you he she they their them i a an the this these that
every each all none some there which whatever nothing where no how etc mr mrs ms dr
ai pe gps cd bbc diy id it cm tv uk usa pm ad ok bc f e-mail
""".split())
DOMAIN = {"n", "adj", "adv", "v"}
BLOCKED = {("bedsit", "v"), ("spiritize", "v"), ("undivided", "v"), ("unmarried", "v"),
           ("hardworking", "v"), ("lightning", "v"), ("glasswork", "v"), ("art", "v"),
           ("whilst", "n"), ("leafing", "n"), ("planetary", "n"), ("monogamous", "n"),
           ("antiestablishment", "n"), ("unincorporated", "n"), ("ethological", "n"),
           ("avocational", "n"), ("ectothermic", "n"), ("hydroponically", "n"),
           ("narrower", "n"), ("tenser", "n"), ("yellower", "n"),
           ("indoor", "adv"), ("outdoor", "adv"), ("then", "conj"), ("yours", "adj"),
           ("against", "adj"), ("ideas", "abbr"), ("hats", "abbr"), ("topics", "abbr")}
EXCLUDED = set("""
favore outgass undivide accessment appropriatement beacher calibrater changement cleanlily develope
humourous humourousness humourously jewelery advertizement
bathable breezer clother clusterer corkily fatigueless filterableness grateless groveless
hundredthly increasedly islandless passionful precedable quadrilateralness scalarly smally
spadable stunter sweatful undissolute uneducational unforensic unliterate wearful yawnful
inventer narrater animater distributer processer exhibiter constructer advocater
confederater conglomerater contracter creater employless englisher gration humourously
instaler invester mantler mation mincement peachful regretable regretably skilledly
skilledness slougher smartless smellless surfacely truely undonely
""".split())
FORM_LABEL = {"s": "plural", "3": "third-person singular", "i": "present participle or gerund",
              "p": "past tense", "d": "past participle", "r": "comparative", "t": "superlative",
              "am": "first-person singular present", "are": "second-person or plural present",
              "obj": "objective form", "det": "possessive determiner", "poss": "possessive pronoun",
              "refl": "reflexive pronoun", "gen": "possessive form"}


def sense(pos, zh, status, en=None):
    return dict(pos=pos, def_zh=zh, def_en=en, examples=[], status=status)


def old_records():
    with zipfile.ZipFile(BASE) as z:
        original = json.loads(z.read("xcdict.json"))
    corrections = {(w, p): (q, zh) for w, p, q, zh in rows("legacy.tsv")}
    edits = {(int(i), w, p): zh for i, w, p, zh in rows("sense_edits.tsv")}
    split = {w: (p, zh, q, alt) for w, p, zh, q, alt in rows("split.tsv")}
    # v1.0.1 word and sense ids follow the JSON order.
    sid = 0
    for i, item in enumerate(original, 1):
        item["_id"] = i
        w = item["word"]
        item["phonetic_us"] = item["phonetic_us"] or ""
        item["phonetic_uk"] = item["phonetic_uk"] or ""
        extra = []
        for s in item["senses"]:
            sid += 1
            s["_id"] = sid
            if (w, s["pos"]) in corrections:
                pos, zh = corrections.pop((w, s["pos"]))
                s.update(pos=pos, def_zh=zh, status="curated")
            if s["pos"] in {"vt&vi", "vi&vt"}:
                s["pos"] = "v"
            if s["pos"] == "[复]n":
                s["pos"] = "n"
            if "&" in s["pos"] and w in split:
                p, zh, q, alt = split.pop(w)
                s.update(pos=p, def_zh=zh, status="curated")
                extra.append(sense(q, alt, "curated"))
            if s["pos"] in {'"a', '"vi', '"v', 'rise', '除'}:
                p = s["pos"].strip('"')
                s["pos"] = POS.get(p, p)
            if w == "misled":
                s["pos"] = "v"
            if w == "a.":
                item["phonetic_uk"] = ""
                s.update(pos="abbr", def_zh="形容词（adjective 的词性缩写）")
            if w == "adj.":
                s.update(pos="abbr", def_zh="形容词（adjective 的缩写）")
            if w in TYPOS:
                meaning = "装载机；（计算机）加载程序" if w == "loder" else clean(s["def_zh"])
                s.update(pos="typo", def_zh=f"拼写有误，应为 {TYPOS[w]}（{meaning}）")
            if w == "would" and s["pos"] == "v":
                s.update(pos="aux", def_zh="将会，愿意（will 的过去式）")
            if w == "could" and s["pos"] == "v":
                s["pos"] = "aux"
            if (s["status"] == "reviewed" or s["def_zh"].endswith('"')
                    or re.match(r"^\[[a-zA-Z ,/-]+\]", s["def_zh"])):
                s["def_zh"] = clean(s["def_zh"])
            updated = edits.pop((sid, w, s["pos"]), None)
            if updated:
                s.update(def_zh=updated, status="curated")
        item["senses"].extend(extra)
        if w in TYPOS:
            item["tag"] = "typo"
        if w == "rusia":
            item["tag"] = "proper"
        yield item
    if corrections or split or edits:
        raise ValueError(f"Unmatched legacy corrections: {list(corrections)}, {list(split)}, {list(edits)}")


def pos_set(p):
    p = POS.get(p, p)
    return {POS.get(v, v) for v in p.replace("[复]", "").replace("(缩作ok)", "").replace(" ", "").split("&")}


def tags_and_glosses():
    tags = defaultdict(set)
    fallback = {}
    for w, t, p, zh in rows("syllabus.tsv"):
        tags[w].update(t.split())
        if zh:
            fallback[w] = p, zh
    for file in ["compulsory.tsv", "standards.tsv", "senior_2025.tsv"]:
        for level, *variants in rows(file, False):
            for w in variants:
                tags[w].add(level)
    for w, levels, *_ in rows("appendix.tsv"):
        tags[w].update(levels.split())
    for lemma, past, participle in rows("irregular.tsv"):
        for w in [lemma] + past.split() + participle.split():
            if w != "-":
                tags[w].add("zk")
    return tags, fallback


def manual_families():
    for (line,) in rows("families.tsv", False):
        yield [tuple(pair.split(":")) for pair in line.split()]
    # Link each component to the compound. Sharing a compound does not
    # imply a derivation between the components themselves.
    for word, left, right in rows("compounds.tsv"):
        for part in (left, right):
            yield [tuple(part.split(":")), (word, "n")]


def reviewed_pairs():
    """Direct, part-of-speech-specific derivations. Do not join sibling bases."""
    for w, p, _, bases in rows("recheck.tsv"):
        if bases != "-":
            for part in bases.split("|"):
                yield tuple(part.rsplit(":", 1)), (w, p)
    for parent, child in rows("reviewed_links.tsv"):
        yield tuple(parent.rsplit(":", 1)), tuple(child.rsplit(":", 1))


def adjective_extensions(links):
    """Connect regularly derived adverbs and abstract nouns to the same typed family.

    Both edges must pre-exist in the reviewed graph. Only a single adjective
    may mediate the link, and only an attested spelling rule can qualify an
    endpoint. Newly inferred links never seed a second round of expansion.
    """
    neighbors = defaultdict(set)
    for a, b in links:
        if a[1] == "adj":
            neighbors[a[0]].add(b)
        if b[1] == "adj":
            neighbors[b[0]].add(a)
    directed = set(reviewed_pairs())
    for w, group in neighbors.items():
        if not w.isalpha() or len(w) < 3:
            continue
        # Adverb and -ness forms share their adjective's meaning. Do not use
        # broad graph closure through a shared prefix, antonym, or compound.
        tails = {(w + "ly", "adv"), (w + "ness", "n")}
        if w.endswith("y"):
            tails.update({(w[:-1] + "ily", "adv"), (w[:-1] + "iness", "n")})
        if w.endswith("ic"):
            tails.add((w + "ally", "adv"))
        if w.endswith(("le", "ll")):
            tails.add((w[:-1] + ("y" if w.endswith("le") else "ly"), "adv"))
        if w.endswith("ue"):
            tails.add((w[:-1] + "ly", "adv"))
        endpoints = tails & group
        if not endpoints:
            continue
        eligible = set(endpoints)
        for b, p in group - endpoints:
            if p not in ("n", "v") or not b.isalpha() or len(b) < 3 or w[:2] != b[:2]:
                continue
            # Existing typed pairs only, e.g. fact -> factual, hope -> hopeful,
            # pure -> purity, careful -> carefulness, silent -> silence.
            if ((b, p), (w, "adj")) in directed or ((w, "adj"), (b, p)) in directed:
                eligible.add((b, p))
            elif any((v, q) == (w, "adj") and aff.startswith("-")
                   for v, q, aff in affix_candidates(b, p)):
                eligible.add((b, p))
            elif any((v, q) == (b, p) and aff in ("-ity", "-cy", "-en", "-ize", "-ise", "-ify")
                     for v, q, aff in affix_candidates(w, "adj")):
                eligible.add((b, p))
            elif p == "n" and w.endswith(("ent", "ant")) and b in (
                    w[:-1] + "ce", w[:-1] + "cy"):
                eligible.add((b, p))
            elif p == "n" and w.endswith(("able", "ible")) and b == w[:-2] + "ility":
                eligible.add((b, p))
            elif p == "n" and w.endswith(("ous", "ive", "al", "ic")) and b in (
                    w[:-3] + "ity", w[:-3] + "ion", w[:-2] + "y", w[:-2] + "ics"):
                eligible.add((b, p))
            elif p == "v" and w in {b + "ed", b + "ing", b.removesuffix("e") + "ing", b + "d"}:
                eligible.add((b, p))
        for a in endpoints:
            for b in eligible:
                if a != b:
                    yield a, b


def expansions():
    """Resolve each possible long form separately, including ambiguous 's and 'd."""
    definitions = {w.lower(): zh for w, zh in rows("expansions.tsv")}
    pairs = list(rows("contractions.tsv"))
    for _, full, zh in pairs:
        if " / " not in full:
            definitions.setdefault(full.lower(), zh)
    for short, full, _ in pairs:
        for text in full.split(" / "):
            yield short, text.lower(), definitions[text.lower()]


def phrase_forms(word, lex, evidence):
    # Only the reviewed, verb-initial phrases in verb_phrases.tsv are eligible.
    # The intended sense rules out homographic paradigms such as lie/lied.
    head, tail = word.split(" ", 1)
    wrong = {"bear": {"born"}, "hang": {"hanged"}, "lie": {"lied"}, "ring": {"ringed"},
             "spit": {"spitted"}, "show": {"showed"}, "wind": {"winded"}}
    for code, form in forms(head, "v", lex, evidence):
        if form in wrong.get(head, ()) and not (head == "show" and code == "p"):
            continue
        yield code, form + " " + tail


def suffix_pairs(w, pos):
    # A pattern proposes a spelling only. The target must have an independent
    # lexical entry and a matching POS and Chinese gloss before it can enter.
    if not w.isalpha() or len(w) < 3:
        return
    if pos == "adj":
        base = w[:-1] + "i" if w.endswith("y") and w[-2] not in "aeiou" else w
        if w.endswith("le") and w[-3] not in "aeiou":
            yield w[:-1] + "y", "adv"
        if w.endswith("ic"):
            yield w + "ally", "adv"
        if w.endswith("ll"):
            yield w + "y", "adv"
        yield base + "ly", "adv"
        yield base + "ness", "n"
        if w.endswith(("able", "ible")):
            yield w[:-2] + "ility", "n"
        if len(w) >= 4:
            yield "un" + w, "adj"
    if pos == "v":
        yield w + "ment", "n"
        if len(w) >= 5:
            yield w + ("r" if w.endswith("e") else "er"), "n"
        yield w.removesuffix("e") + "able", "adj"
        if w.endswith("ate"):
            yield w[:-1] + "ion", "n"
            yield w[:-1] + "ive", "adj"
        if w.endswith(("ize", "ise")):
            yield w[:-1] + "ation", "n"
    if pos == "n":
        base = w[:-1] + "i" if w.endswith("y") and w[-2] not in "aeiou" else w
        yield base + "ful", "adj"
        yield w + "less", "adj"
        if w.endswith(("tion", "ment", "ic", "ent", "ion")):
            yield w + "al", "adj"
        if w.endswith("ness") and len(w) > 6:
            stem = w[:-4]
            yield stem[:-1] + "y" if stem.endswith("i") else stem, "adj"
    if pos == "adv" and w.endswith("ly") and len(w) > 4:
        stem = w[:-2]
        yield stem, "adj"
        if stem.endswith("i"):
            yield stem[:-1] + "y", "adj"
        if stem.endswith("b"):
            yield stem + "le", "adj"


def build():
    entries = {d["word"]: d for d in old_records()}
    tags, fallback = tags_and_glosses()
    for w, item in entries.items():
        tags[w].update(item["tag"].split())
    manual = [r for name in ("curated.tsv", "extras.tsv", "family_senses.tsv", "supplement.tsv", "review.tsv",
                             "definitions.tsv", "senses.tsv", "additions.tsv", "refinements.tsv")
              for r in rows(name)]
    groups = list(manual_families())
    lex, ext = load_ecdict(set(tags) | {w for w, *_ in manual} | {w for g in groups for w, p in g})
    for w, levels in ext.items():
        tags[w].update(levels)
    evidence = morphology()
    base = set(tags)
    needed = base | {w for g in groups for w, _ in g} | {w for w, *_ in manual}

    def ensure(w):
        if w not in entries:
            entries[w] = dict(word=w, phonetic_us="", phonetic_uk="", frequency=None, tag="",
                              senses=[], culture=None)
        return entries[w]["senses"]

    def find(w, pos):
        if w in entries:
            return next((s for s in entries[w]["senses"] if pos in pos_set(s["pos"])), None)

    for w, p, zh, mode in manual:
        old = find(w, p)
        if old and mode == "replace":
            if len(pos_set(old["pos"])) > 1:
                for other in sorted(pos_set(old["pos"]) - {p}):
                    ensure(w).append(sense(other, old["def_zh"], old["status"]))
                old["pos"] = p
            old.update(def_zh=zh, status="curated")
        elif not old or old["def_zh"] != zh:
            ensure(w).append(sense(p, zh, "curated"))

    for w, _, p, zh in rows("appendix.tsv"):
        if not find(w, p):
            ensure(w).append(sense(p, zh, "curated"))
    for w, _, zh in rows("plurals.tsv"):
        if not find(w, "n"):
            ensure(w).append(sense("n", zh, "curated"))

    @lru_cache(None)
    def lookup(w):
        return meanings(lex, w)

    def include(w, p):
        if find(w, p):
            return True
        zh, _ = lookup(w)
        if p not in zh or w in PROTECT or w in EXCLUDED or (w, p) in BLOCKED:
            return False
        ensure(w).append(sense(p, zh[p], "ecdict"))
        return True

    # Restore lemmas for seeds which are themselves grammatical forms. Require
    # an independently attested forward edge to avoid e.g. stripping -s from us.
    inverse = defaultdict(set)
    for (lemma, pos), grouped in evidence.items():
        for variants in grouped.values():
            for v in variants:
                if v in needed and v != lemma:
                    inverse[v].add((lemma, pos))
    for w in sorted(needed):
        root = exchanges(lex, w).get("0")
        if root and root != w and root in lex and len(root) > 1:
            for pos in DOMAIN.intersection(lookup(root)[0]):
                if any(v == w for _, v in forms(root, pos, lex, evidence)):
                    inverse[w].add((root, pos))
        for root, pos in sorted(inverse[w]):
            if root in needed or w in PROTECT or len(root) < 3 or root not in lex:
                continue
            if root == exchanges(lex, w).get("0") or (len(w) >= 5 and w.startswith(root[:3])):
                include(root, pos)

    for w in sorted(needed):
        senses = ensure(w)
        if w in fallback and (not senses or w in ("ai", "ms", "gps", "pe")):
            p, zh = fallback[w]
            if not find(w, p) and not (p == "phr" and senses):
                senses.insert(0, sense(p, zh, "syllabus"))
        if w in TYPOS or (senses and (w in PROTECT or " " in w or w in fallback)):
            continue
        zh, en = lookup(w)
        new = not senses
        for p in zh:
            if find(w, p) or (w, p) in BLOCKED:
                continue
            if any(q == p and root in entries for root, q in inverse[w]) and (w, p) not in evidence:
                continue
            if new or (p in DOMAIN and ((w, p) in evidence or (p in en and p in ("adj", "adv")))):
                if new:
                    senses.append(sense(p, zh[p], "ecdict"))
                else:
                    include(w, p)

    links = set()

    def connect(a, b):
        if a[0] != b[0] and (a[0], b[0]) not in EXCLUDE_PAIRS and (b[0], a[0]) not in EXCLUDE_PAIRS:
            links.add(tuple(sorted((a, b))))

    for group in groups:
        for w, p in group:
            include(w, p)

    def lexical():
        return {(w, p) for w, item in entries.items() for s in item["senses"]
                if not re.search(r"[a-z]\s*的?(?:过去式|过去时|第三人称|现在分词|过去分词|复数|比较级|最高级|ing形式)", s["def_zh"])
                for p in pos_set(s["pos"]) & DOMAIN}

    wordnet = [((w, p), (v, q)) for w, p, v, q in rows("derivations.tsv")
               if w[:2] == v[:2] or (w, v) in {("die", "death"), ("death", "die")}]
    # Two passes allow success -> successful -> successfully, without extending
    # a chain indefinitely through uncommon technical words or polysemy.
    for depth in range(2):
        start = lexical()
        candidates = [(a, b) for a, b in wordnet if a in start]
        candidates.extend((a, b) for a in sorted(start) for b in suffix_pairs(*a))
        for a, b in candidates:
            v, q = b
            if v in PROTECT or len(v) < 3 or (depth and q not in ("adv", "n") and b not in start):
                continue
            if (a[0], v) in EXCLUDE_PAIRS or (v, a[0]) in EXCLUDE_PAIRS:
                continue
            if b in start or include(v, q):
                connect(a, b)

    start = lexical()
    for a, b, affix in pairs(start, base):
        if b in start or include(*b):
            connect(a, b)

    # An inflected word can carry separate dictionary senses, e.g. written
    # (adjective), offering (noun) and saw (a tool, and a distinct verb).
    form_map = defaultdict(set)
    before = lexical()
    for w, p in sorted(before | {(w, p) for w, p in evidence if p == "aux" and find(w, p)}):
        if w in PROTECT and (w, p) not in evidence:
            continue
        for code, v in forms(w, p, lex, evidence):
            form_map[w, p, v].add(code)

    # Only list idiomatic analytic comparisons. For instance, "more careful"
    # is a useful lookup, whereas "more wooden" is rarely one for learners.
    for w, p, definition in rows("comparisons.tsv"):
        if not include(w, p):
            ensure(w).append(sense(p, definition, "curated"))
        for code, prefix in [("r", "more "), ("t", "most ")]:
            form_map[w, p, prefix + w].add(code)

    pronouns = {}
    for w, v, codes, zh in rows("pronouns.tsv"):
        form_map[w, "pron", v].update(codes.split())
        pronouns[w, v] = zh
    for w, full, definition in rows("contractions.tsv"):
        senses = ensure(w)
        zh = f"{definition}（{full} 的缩略形式）"
        en = f"Short for {full}."
        if not senses:
            senses.append(sense("contr", zh, "curated", en))
        else:
            senses[0].update(pos="adv" if w == "o'clock" else "contr", def_zh=zh,
                             status="curated", def_en=senses[0]["def_en"] or en)
    for _, term, definition in expansions():
        meanings_here = ensure(term)
        if not meanings_here or (" " in term and not any(s["def_zh"] == definition for s in meanings_here)):
            meanings_here.append(sense("phr", definition, "curated"))

    # A participle can have an independent adjective or noun sense even if
    # another dictionary sense already exists. Complete these before generating
    # the plurals of countable -ing nouns or rendering any inflection gloss.
    inventory = supported()
    for (w, p, v), codes in sorted(form_map.items()):
        if w == v or p != "v" or not codes.intersection({"i", "d"}):
            continue
        zh, en = lookup(v)
        for q in ("adj", "n"):
            if q in zh and (q in en or (v, q) in inventory) and (q == "adj" or "i" in codes):
                include(v, q)
    # Give the secondary senses the same opportunity to acquire derivatives
    # (e.g. admiring -> admiringly). Require both an ESDB headword and a
    # separate, usable Chinese sense. The pass is bounded to a single step.
    part_words = lexical()
    for a, b, _ in pairs(part_words, set(entries)):
        if b not in part_words and b[1] != "v" and include(*b):
            connect(a, b)
    # Apply the second review before generating surface glosses and forms, but
    # after lexical discovery. A new lexical sense must not seed speculative
    # interpretations of the same spelling in other parts of speech.
    checked = set()
    for w, p, zh, _ in rows("recheck.tsv"):
        if (w, p) in checked or (w, p) in BLOCKED or w in EXCLUDED:
            raise ValueError(f"Invalid review row: {w} {p}")
        checked.add((w, p))
        old = next((s for s in ensure(w) if p in pos_set(s["pos"]) and
                    not re.search(r"[a-z]\s*的?(?:过去式|过去时|第三人称|现在分词|过去分词|复数|比较级|最高级)", s["def_zh"])), None)
        if old is None:
            ensure(w).append(sense(p, zh, "curated"))
        else:
            if len(pos_set(old["pos"])) != 1:
                raise ValueError(f"Split mixed sense before revising {w} {p}")
            old.update(def_zh=zh, status="curated")
    # Register multiword verbs before resolving typed family links, so
    # e.g. coming back -> come back -> comeback also works in reverse.
    for w, meaning in rows("verb_phrases.tsv"):
        senses = ensure(w)
        if not senses:
            senses.append(sense("v", meaning, "curated"))
        elif len(senses) == 1 and senses[0]["pos"] in {"phr", "v", "n"}:
            senses[0].update(pos="v", def_zh=meaning, status="curated")
        else:
            raise ValueError(f"Ambiguous phrase {w}")
        for code, v in phrase_forms(w, lex, evidence):
            form_map[w, "v", v].add(code)

    final = lexical()
    # Resolve groups after the final sense import. A reviewed compound such
    # as backstory may have no entry in the external dictionary.
    for group in groups:
        for a, b in combinations(group, 2):
            if find(*a) and find(*b):
                connect(a, b)
    for a, b in reviewed_pairs():
        if a not in final or b not in final or a[0] == b[0]:
            raise ValueError(f"Missing reviewed family member: {a} {b}")
        connect(a, b)
    for w, p in sorted(final - before):
        for code, v in forms(w, p, lex, evidence):
            form_map[w, p, v].add(code)
    # Connect both endpoints of any supported derivation added in a later
    # pass without recursively introducing new words from unrelated senses.
    for a, b in wordnet:
        if a in final and b in final:
            connect(a, b)
    for a in sorted(final):
        for b in suffix_pairs(*a):
            if b in final:
                connect(a, b)
    for a, b, _ in pairs(final, set()):
        connect(a, b)
    unrelated = {frozenset(r) for r in rows("separate.tsv")}
    wrong_pos = {frozenset(tuple(x.rsplit(":", 1)) for x in row) for row in rows("separate_pos.tsv")}
    def allowed(pair):
        return frozenset(x[0] for x in pair) not in unrelated and frozenset(pair) not in wrong_pos

    links = {pair for pair in links if allowed(pair)}
    for a, b in adjective_extensions(links):
        if allowed((a, b)):
            connect(a, b)

    for (w, p, v), codes in sorted(form_map.items()):
        if w == v:
            continue
        senses = ensure(v)
        codes = sorted(codes, key=list(KIND).index)
        label = "和".join(KIND[c] for c in codes)
        name = "I" if w == "i" else w
        en = " and ".join(FORM_LABEL[c] for c in codes).capitalize() + " of " + name + "."
        if p == "pron":
            desc = f"{pronouns[w, v]}（{name} 的{label}）"
            old = find(v, p)
            if old:
                old.update(def_zh=desc, def_en=old["def_en"] or en, status="curated")
            else:
                senses.append(sense(p, desc, "inflected", en))
            continue
        # Include distinct uses of one part of speech (proposed: 提议 / 求婚).
        # Skip inflections of other lemmas already attached to this spelling.
        meanings_here = []
        for s in entries[w]["senses"]:
            if p not in pos_set(s["pos"]) or s["status"] == "inflected" or re.search(
                    r"[a-z]\s*的?(?:过去|现在分词|第三人称|复数|比较级|最高级)", s["def_zh"]):
                continue
            text = clean(s["def_zh"])
            if text and not any(text in meaning for meaning in meanings_here):
                meanings_here.append(text)
        gloss = FORM_GLOSSES.get((w, p, v)) or "；".join(meanings_here) or clean(find(w, p)["def_zh"])
        if p in ("adv", "adj") and (w, p, v) not in FORM_GLOSSES:
            core = re.sub(r"^(?:\[[^\]]+\]|[(（][^)）]+[)）])+\s*", "", gloss)
            raw = DEGREE.get((w, p), re.split("[,;；，、]", core)[0].strip())
            gloss = ("更" if codes == ["r"] else "最") + raw
        desc = f"{gloss}（{w} 的{label}）"
        if (w, p, v) == ("use", "v", "used"):
            desc += "；（used to）过去常常"
        # Match the actual lemma, not just a substring of another form's gloss.
        # Legacy entries combine English with 的 without an intervening space.
        # Some auxiliaries mention the source in the middle of a usage note.
        existing = None
        for s in senses:
            if p not in pos_set(s["pos"]):
                continue
            text = s["def_zh"]
            if ((w == "be" and v in {"is", "am", "are"})
                    or (MORPH.search(text) and re.search(
                        r"(?<![a-zA-Z'-])" + re.escape(w) + r"\s*的(?:过去|现在|第三人称|复数|比较级|最高级|ing形式)", text))):
                existing = s
                break
        if not existing and " " in w and len(senses) == 1 and senses[0]["pos"] == "phr":
            existing = senses[0]
            existing.update(pos=p, def_zh=desc, status="inflected")
        if existing:
            if not all(KIND[c] in existing["def_zh"] for c in codes):
                existing.update(def_zh=desc, status="inflected")
            elif p == "v" and (w, v) != ("bear", "born"):
                # Previously curated tense labels can already be correct even
                # though the Chinese sense (e.g. wrote, writing) is stale.
                existing["def_zh"] = desc
            if not existing["def_en"]:
                existing["def_en"] = en
        else:
            senses.append(sense(p, desc, "inflected", en))

    for w, pos, us, uk, en, zh in rows("usage.tsv"):
        s = find(w, pos)
        if s is None:
            raise ValueError(f"Example not matched to a sense: {w} {pos}")
        s["examples"].append(dict(en=en, zh=zh))
        entries[w]["phonetic_us"] = entries[w]["phonetic_us"] or us
        entries[w]["phonetic_uk"] = entries[w]["phonetic_uk"] or uk

    # Add homograph notes after rendering inflections, so e.g. reading does not
    # repeat the pronunciation of the past participle of read.
    for w, us, uk, p, note in rows("readings.tsv"):
        item = entries[w]
        item.update(phonetic_us=us, phonetic_uk=uk)
        if p != "-":
            head = find(w, p)
            if not head or head["status"] == "inflected":
                raise ValueError(f"Missing pronunciation sense: {w} {p}")
            head.update(def_zh=head["def_zh"] + "（" + note + "）", status="curated")

    forms_only = {v for w, p, v in form_map if w != v}
    for w, item in entries.items():
        for s in item["senses"]:
            s["def_zh"] = readable_labels(s["def_zh"])
        if not tags[w]:
            pure_form = w in forms_only and all(s["status"] == "inflected" or MORPH.search(s["def_zh"])
                                                for s in item["senses"])
            tags[w].add("form" if pure_form else "derived")
        item["tag"] = " ".join(sorted(tags[w]))
        phon = lex.get(w, ("",))[0].replace("ә", "ə").replace("є", "ɛ").replace("ʃ:", "ʃ")
        item["phonetic"] = item["phonetic_us"] or item["phonetic_uk"] or phon
    missing = [w for w in sorted(entries) if not entries[w]["senses"]]
    if missing:
        for w in missing:
            print(w, lex.get(w, ("", "", "", ""))[1][:90], inverse[w])
        raise ValueError(f"{len(missing)} empty entries")
    print(len(entries), "words,", len(base), "tagged seeds,", len(links), "family links")
    print(Counter(s["status"] for d in entries.values() for s in d["senses"]))
    return entries, form_map, links, ext


if __name__ == "__main__":
    build()
