"""Build the lookup indexes and the audit of the actual vocabulary inputs."""
from collections import defaultdict, Counter
import re

from lexicon import rows, KIND, EXAMS
from expand import old_records, expansions
from roots import morphemes
from phonetics import supplement

FORMAT = 120
VERSION = "1.2.0"
ARTIFACTS = ("xcdict.db", "xcdict.json", "xcdict_ecdict_compat.csv", "coverage.json", "xcdict_study.csv",
             "xcdict_changes.csv")
ARCHIVE = "XCDict-v" + VERSION + ".zip"
DOCUMENTS = ("LICENSE", "ATTRIBUTION.md", "README.md", "data/SYLLABUS.md",
             "examples/rust/dict_engine.rs", "examples/flutter/dict_service.dart")
BASE_HASH = "25007c5cbc287110d22ae37f3ceac8852128e89dcc2faf18ca3020188a2945a3"
ORDER = ["p", "d", "i", "3", "r", "t", "s", "am", "are", "obj", "det", "poss", "gen", "refl"]
REVERSE = {"us": "uk", "uk": "us", "short": "full", "full": "short", "spelling": "spelling", "also": "also",
           "ordinal": "cardinal", "cardinal": "ordinal",
           "contracted": "expanded", "expanded": "contracted"}


def archive_document(name, path):
    """Keep links in the offline manual local to the unpacked archive."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if name == "README.md":
        data = re.sub(rb"<!-- repository -->\n.*?<!-- /repository -->\n\n?", b"", data, flags=re.S)
        data = data.replace(b"](dist/", b"](").replace(b"file:dist/xcdict.db", b"file:xcdict.db")
    return data


def index_alternatives(entries):
    """Distinguish grammatical relations from spelling, abbreviation and shared uses."""
    links = {}

    def connect(w, v, kind, note, explicit):
        if w == v:
            return
        if (w, v) in links:
            if explicit:
                raise ValueError(f"Duplicate alternative: {w}, {v}")
            return
        links[w, v] = (kind, note)
        links[v, w] = (REVERSE[kind], note)

    def forms_by_code(w):
        result = defaultdict(set)
        for r in entries[w]["forms"]:
            for c in r["codes"]:
                result[r["pos"], c].add(r["word"])
        return result

    spelling = []
    for kind, w, v, note in rows("alternatives.tsv"):
        if w not in entries or v not in entries or w == v:
            raise ValueError(f"Invalid alternative: {w}, {v}")
        note = "" if note == "-" else note
        kind = "uk" if kind == "us_uk" else kind
        connect(w, v, kind, note, True)
        if kind == "uk" or (kind == "spelling" and " " in w + v):
            spelling.append((w, v, note, kind))
    notes = {"ain't": "非标准口语", "o'clock": "用于表示整点", "ma'am": "尊称"}
    for short, long, zh in expansions():
        note = notes[short] if short in notes else zh
        connect(short, long, "expanded", note, True)
    # Only a one-to-one match for the same POS and code can be inherited.
    # Where the parent has a different meaning as a verb, match nouns only.
    nouns = {"license", "meter", "story", "tire", "check", "program", "disk", "judgment"}
    for w, v, note, kind in spelling:
        left, right = forms_by_code(w), forms_by_code(v)
        for key in sorted(left.keys() & right.keys()):
            if kind == "spelling" and key != ("n", "s"):
                continue
            if (w in nouns and key[0] != "n") or (w == "practice" and key[0] != "v"):
                continue
            if len(left[key]) == len(right[key]) == 1:
                a, b = next(iter(left[key])), next(iter(right[key]))
                if a not in (w, v) and b not in (w, v):
                    connect(a, b, kind, note, False)
    for d in entries.values():
        d["alternatives"] = []
    for (w, v), (kind, note) in sorted(links.items()):
        entries[w]["alternatives"].append(dict(word=v, kind=kind, note=note))


def references(ext):
    sources = defaultdict(set)
    for filename in ("compulsory", "standards", "senior_2025"):
        for tag, *words in rows(filename + ".tsv", False):
            sources[filename, tag].update(words)
    for filename in ("syllabus", "appendix"):
        for w, tags, *_ in rows(filename + ".tsv"):
            for tag in tags.split():
                sources[filename, tag].add(w)
    for w, past, past_participle in rows("irregular.tsv"):
        sources["irregular", "zk"].update({w, *past.split(), *past_participle.split()} - {"-"})
    for w, tags in ext.items():
        for tag in tags:
            sources["ecdict", tag].add(w)
    return sources


def index(entries, form_map, links):
    for d in entries.values():
        d.update(forms=[], lemmas=[], family=[])
    for (w, pos, v), codes in sorted(form_map.items()):
        info = dict(pos=pos, codes=sorted(codes, key=ORDER.index))
        entries[w]["forms"].append(dict(word=v, **info))
        entries[v]["lemmas"].append(dict(word=w, **info))
    for a, b in sorted(links):
        for (w, pos), (v, q) in ((a, b), (b, a)):
            entries[w]["family"].append(dict(word=v, pos=pos, related_pos=q))
    priority = {"v": 0, "aux": 1, "n": 2, "adj": 3, "adv": 4, "pron": 5}
    for d in entries.values():
        for k in ("forms", "lemmas"):
            d[k].sort(key=lambda x: (priority[x["pos"]], ORDER.index(x["codes"][0]), x["word"]))
        d["family"].sort(key=lambda x: (x["word"], x["pos"], x["related_pos"]))
    index_alternatives(entries)
    supplement(entries)
    return morphemes(entries)


def exchange(d):
    # ECDICT supports one default per code and one primary lemma. SQL and JSON
    # preserve every spelling and analysis, even when several share a code.
    fields = {}
    for rel in d["forms"]:
        for code in rel["codes"]:
            if code in "pdi3rts" and len(code) == 1:
                fields.setdefault(code, rel["word"])
    if d["word"] == "be":
        fields["p"] = "was"
    if d["word"] == "lie":
        fields.update(p="lay", d="lain")
    if d["word"] == "bear":
        fields["d"] = "borne"
    if d["word"] == "hang":
        fields.update(p="hung", d="hung")
    if d["word"] == "old":
        fields.update(r="older", t="oldest")
    if d["word"] == "little":
        fields["r"] = "less"
    if d["word"] == "get":
        fields["d"] = "got"
    for rel in d["lemmas"]:
        if rel["word"] != d["word"]:
            fields["0"] = rel["word"]
            codes = {c for r in d["lemmas"] if r["word"] == rel["word"] for c in r["codes"]}
            kinds = "".join(c for c in "pdi3rts" if c in codes)
            if kinds:
                fields["1"] = kinds
            break
    return "/".join(k + ":" + fields[k] for k in "pdi3rts01" if k in fields)


def exam_counts(entries):
    """Independent counts for the SQL view. Follow one typed family link at most."""
    sizes = {}
    for tag in sorted(EXAMS):
        direct = {w for w, d in entries.items() if tag in d["tag"].split()}
        bases = {(w, None) for w in direct}
        bases.update((r["word"], r["pos"]) for w in direct for r in entries[w]["lemmas"] if r["word"] != w)
        inflections = {w for w, _ in bases}
        relatives = set()
        for w, p in bases:
            inflections.update(r["word"] for r in entries[w]["forms"] if not p or r["pos"] == p)
            relatives.update((r["word"], r["related_pos"]) for r in entries[w]["family"] if not p or r["pos"] == p)
        total = inflections | {w for w, _ in relatives}
        for w, p in relatives:
            total.update(r["word"] for r in entries[w]["forms"] if r["pos"] == p)
        sizes[tag] = {"listed": len(direct), "with_forms": len(inflections), "with_families": len(total)}
    return sizes


def grouped_references(entries):
    """Audit reachability inside each row without adding family edges or exam tags."""
    def neighbors(word):
        return {item["word"] for field in ("forms", "lemmas", "family", "alternatives")
                for item in entries[word][field] if item["word"] != word}

    totals = {"pairs": 0, "direct": 0, "via_one": [], "missing": []}
    for name in ("compulsory", "standards", "senior_2025"):
        for number, (tag, first, *items) in enumerate(rows(name + ".tsv", False), 1):
            if not items:
                continue
            direct = neighbors(first)
            for target in items:
                if first == target:
                    continue
                totals["pairs"] += 1
                if target in direct:
                    totals["direct"] += 1
                    continue
                intermediate = sorted(direct & neighbors(target))
                record = dict(source=name, row=number, tag=tag, head=first, word=target)
                if intermediate:
                    totals["via_one"].append(dict(record, via=intermediate))
                else:
                    totals["missing"].append(record)
    return totals


def report(entries, form_map, links, roots, sources):
    orig = list(old_records())
    counts = Counter(t for d in entries.values() for t in d["tag"].split())
    status = Counter(s["status"] for d in entries.values() for s in d["senses"])
    by_source = {}
    for (name, tag), words in sorted(sources.items()):
        missing = sorted(w for w in words if w not in entries or tag not in entries[w]["tag"].split())
        by_source.setdefault(name, {})[tag] = {"spellings": len(words), "missing": missing}
        if missing:
            raise ValueError((name, tag, missing))
    forms_by_code = Counter(c for codes in form_map.values() for c in codes)
    keys = defaultdict(set)
    for (w, p, v), codes in form_map.items():
        keys[w, p].update(codes)
    family_words = defaultdict(set)
    for link in links:
        for w, p in link:
            family_words[p].add(w)
    words = set(entries)
    return {
        "version": VERSION,
        "baseline": {"version": "1.0.1", "headwords": len(orig),
                     "senses": sum("_id" in s for d in orig for s in d["senses"])},
        "headwords": len(words),
        "study_headwords": len(words) - counts["typo"],
        "added_headwords": len(words) - len(orig),
        "analytic_comparisons": sum(v.startswith(("more ", "most ")) and p in ("adj", "adv")
                                    for w, p, v in form_map),
        "contractions": sum(1 for _ in rows("contractions.tsv")),
        "multiword_headwords": sum(" " in w for w in words),
        "analyzed_compounds": sum(1 for _ in rows("compounds.tsv")),
        "senses": sum(status.values()),
        "senses_by_status": dict(sorted(status.items())),
        "missing_chinese": sum(not re.search("[一-龥]", s["def_zh"]) for d in entries.values() for s in d["senses"]),
        "examples": sum(len(s["examples"]) for d in entries.values() for s in d["senses"]),
        "with_phonetic": sum(bool(d["phonetic"]) for d in entries.values()),
        "with_us": sum(bool(d["phonetic_us"]) for d in entries.values()),
        "with_uk": sum(bool(d["phonetic_uk"]) for d in entries.values()),
        "with_culture": sum(bool(d["culture"]) for d in entries.values()),
        "by_tag": dict(sorted(counts.items())),
        "by_exam": exam_counts(entries),
        "reference_coverage": by_source,
        "reference_union": len(set().union(*sources.values())),
        "grouped_references": grouped_references(entries),
        "distinct_form_spellings": len({v for w, p, v in form_map if w != v}),
        "forms_by_code": {code: forms_by_code[code] for code in KIND},
        "forms_by_part": dict(Counter(p for w, p, v in form_map)),
        "verbs_with_four_forms": sum(p == "v" and set("pdi3") <= codes for (w, p), codes in keys.items()),
        "single_word_verbs_with_four_forms": sum(p == "v" and " " not in w and set("pdi3") <= codes
                                                 for (w, p), codes in keys.items()),
        "verb_phrases_with_four_forms": sum(p == "v" and " " in w and set("pdi3") <= codes
                                            for (w, p), codes in keys.items()),
        "inflected_noun_lemmas": sum(p == "n" and "s" in codes for (w, p), codes in keys.items()),
        "family_pairs": len(links),
        "family_headwords": sum(bool(d["family"]) for d in entries.values()),
        "family_headwords_by_part": {p: len(ws) for p, ws in sorted(family_words.items())},
        "alternative_pairs": sum(len(d["alternatives"]) for d in entries.values()) // 2,
        "alternatives_by_kind": dict(sorted(Counter(r["kind"] for d in entries.values()
                                                    for r in d["alternatives"]).items())),
        "morphemes": len(roots),
        "morphemes_by_kind": dict(sorted(Counter(x["kind"] for x in roots.values()).items())),
        "with_morphemes": sum(bool(d["morphemes"]) for d in entries.values()),
        "with_historical_roots": sum(any(r["kind"] == "root" for r in d["morphemes"]) for d in entries.values()),
        "with_affixes": sum(any(r["kind"] == "prefix" or r["kind"].endswith("suffix") for r in d["morphemes"])
                            for d in entries.values()),
        "with_stems": sum(any(r["kind"] == "stem" for r in d["morphemes"]) for d in entries.values()),
        "notes": [
            "按小写拼写去重。词头含原形、屈折变化、派生词、缩写和部分短语。学段和考试标签允许重叠。",
            "missing 只核对本项目采用的课标、考纲整理表和参考词书。雅思和托福标签按所选学习资料统计。",
            "grouped_references 逐行核对三份课标和大纲整理表中首词与同列其他拼写的查询路径，包含词形、词族、其他拼写及相关表达。跨表重复出现的组合逐次计入。",
            "同一拼写可以有多个词性和原形。同形变化保留在关系表，词典不为它们重复建词头。",
            "词族表示构词关联。词根、词缀或现代英语词基单独记录，只列有资料支持的关系。",
            "family_headwords_by_part 按词性统计直接参与词族关系的不同拼写，同一拼写可跨词性。",
        ],
    }
