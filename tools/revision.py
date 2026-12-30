"""Reconcile stable IDs and prepare a per-headword comparison with the frozen last release."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import re
import sqlite3
import zipfile

from expand import pos_set
from lexicon import ROOT, KIND, HAN, rows, readable_labels

PREVIOUS = ROOT / "release" / "XCDict-v1.1.0.zip"
PREVIOUS_SHA = "31df241d627187d88de9cf0af539477463e9952f942cdb54fe135de925274b15"
HEADINGS = ["词头", "修订类型", "修订前释义", "当前释义", "新增同族词", "移除的关联",
            "新增词形", "移除的词形", "新增原形", "移除的原形", "修订前词根与词缀", "当前词根与词缀",
            "修订前词基", "当前词基", "修订前标签", "当前标签", "例句调整", "新增写法或表达", "移除的写法或表达"]


def read_ids(db, entries):
    """Attach real IDs to the JSON, whose senses are ordered by ID within each headword."""
    counts = defaultdict(int)
    for i, w in db.execute("SELECT id,word FROM words"):
        entries[w]["_id"] = i
    for sid, w, p, zh in db.execute("SELECT s.id,w.word,s.pos,s.def_zh FROM senses s "
                                     "JOIN words w ON w.id=s.word_id ORDER BY s.id"):
        sense = entries[w]["senses"][counts[w]]
        counts[w] += 1
        if (p, zh) != (sense["pos"], sense["def_zh"]):
            raise ValueError(f"Sense order mismatch: {sid} {w}")
        sense["_id"] = sid
    if any(counts[w] != len(d["senses"]) for w, d in entries.items()):
        raise ValueError("Missing SQL IDs")


def previous_entries():
    if sha256(PREVIOUS.read_bytes()).hexdigest() != PREVIOUS_SHA:
        raise ValueError(f"Unexpected release: {PREVIOUS}")
    with zipfile.ZipFile(PREVIOUS) as src, TemporaryDirectory() as folder:
        entries = {d["word"]: d for d in json.loads(src.read("xcdict.json"))}
        path = Path(folder) / "previous.db"
        path.write_bytes(src.read("xcdict.db"))
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            read_ids(db, entries)
        finally:
            db.close()
    return entries


def reconcile(previous, entries):
    """Match unchanged senses first. Never assign an old ID to a different headword."""
    wid = max(d["_id"] for d in previous.values())
    sid = max(s["_id"] for d in previous.values() for s in d["senses"])
    if previous.keys() - entries.keys():
        raise ValueError(f"Missing headwords: {sorted(previous.keys() - entries.keys())[:10]}")
    for w, d in sorted(entries.items()):
        prior = previous.get(w)
        if prior:
            if d.get("_id", prior["_id"]) != prior["_id"]:
                raise ValueError(f"Conflicting historical IDs for {w}")
            d["_id"] = prior["_id"]
            free = {s["_id"]: s for s in prior["senses"]}
            for s in d["senses"]:
                if "_id" in s:
                    del free[s["_id"]]
            for fields in (("pos", "def_zh"), ("pos", "def_en"), ("pos",)):
                for s in d["senses"]:
                    if "_id" in s or ("def_en" in fields and not s["def_en"]):
                        continue
                    for i, old in free.items():
                        if ((s["status"] == "inflected") == (old["status"] == "inflected")
                                and all(old[k] == s[k] for k in fields)):
                            s["_id"] = i
                            del free[i]
                            break
        else:
            wid += 1
            d["_id"] = wid
        for s in d["senses"]:
            if "_id" not in s:
                sid += 1
                s["_id"] = sid
        d["senses"].sort(key=lambda s: s["_id"])


def place_examples(previous, entries, verify=False):
    """Retain previous pairs, apply reviewed moves and add examples to unambiguous meanings."""
    additions = defaultdict(lambda: defaultdict(list))
    used = {(w, ex["en"]) for w, d in previous.items() for s in d["senses"] for ex in s["examples"]}
    for w, p, hint, en, zh in rows("review_examples.tsv"):
        matches = [s for s in entries[w]["senses"] if p in pos_set(s["pos"]) and hint in s["def_zh"]]
        if len(matches) != 1:
            raise ValueError(f"Ambiguous example target: {w} {p} {hint}")
        if ((w, en) in used or not HAN.search(zh) or
                not re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", en.lower())):
            raise ValueError(f"Invalid or repeated example: {w} {en}")
        used.add((w, en))
        additions[w][matches[0]["_id"]].append(dict(en=en, zh=zh))
    plan = defaultdict(dict)
    for w, sid, number, pos in rows("example_moves.tsv"):
        loc = int(sid), int(number) - 1
        if loc in plan[w]:
            raise ValueError(f"Duplicate example instruction: {w} {loc}")
        plan[w][loc] = pos
    for w, entry in entries.items():
        d = previous.get(w, {"senses": []})
        moves = plan.pop(w, {})
        if w not in additions and not moves and not any(s["examples"] for s in d["senses"]):
            continue
        senses = entry["senses"]
        expected = defaultdict(list)
        incoming = defaultdict(list)
        for old in d["senses"]:
            sid = old["_id"]
            for i, example in enumerate(old["examples"]):
                p = moves.pop((sid, i), None)
                if not p:
                    expected[sid].append(example)
                    continue
                # An example filed under the noun "dating" can illustrate the
                # present participle of "date". Allow an explicitly reviewed
                # move to a unique inflection when no lexical sense matches.
                options = [s for s in senses if p in pos_set(s["pos"])]
                dest = next((s for s in options if s["status"] != "inflected"), None)
                if dest is None and len(options) == 1:
                    dest = options[0]
                if not dest or dest["_id"] == sid:
                    raise ValueError(f"Missing or redundant example target: {w} {sid} {i+1} {p}")
                incoming[dest["_id"]].append(example)
        if moves:
            raise ValueError(f"Unknown example for {w}: {moves}")
        for s in senses:
            sid = s["_id"]
            target = expected.pop(sid, []) + incoming.pop(sid, []) + additions.get(w, {}).get(sid, [])
            if verify:
                if s["examples"] != target:
                    raise ValueError(f"Example mismatch: {w} {sid}")
            else:
                s["examples"] = target
        if expected or incoming:
            raise ValueError(f"Missing example sense: {w}")
    if plan:
        raise ValueError(f"Unmatched example words: {list(plan)}")


def sense_text(d):
    return " / ".join(s["pos"] + ". " + s["def_zh"] for s in d.get("senses", ()))


def morphology(d, stem):
    def describe(m):
        pos = " (" + m["key"].rsplit(":", 1)[1] + ")" if m["key"].startswith("base:") else ""
        return m["form"] + pos + "（" + m["def_zh"] + "）"
    return "；".join(sorted(describe(m) for m in d.get("morphemes", ()) if (m["kind"] == "stem") == stem))


def relatives(d):
    return {(x["pos"], x["word"], x["related_pos"]) for x in d.get("family", ())}


def family_text(items):
    return "；".join(f"{p}. → {w} ({q})" for p, w, q in sorted(items))


def grammar(d, key):
    return {(r["word"], r["pos"], c) for r in d.get(key, ()) for c in r["codes"]}


def grammar_text(items):
    return "；".join(f"{w} ({p}) {KIND[code]}" for w, p, code in sorted(items))


def lexical_pos(senses):
    return {p for s in senses if s["status"] != "inflected" for p in pos_set(s["pos"])}


def normalized(s):
    return s["pos"], re.sub(r"""[\s,，;；.。…"'“”‘’()（）:：、]+""", "", readable_labels(s["def_zh"]))


def differences(previous, entries):
    """Count actual changed records, excluding metadata-only edits and punctuation from gloss totals."""
    counts = Counter()
    parts = defaultdict(Counter)
    changes = []
    moves = defaultdict(list)
    additions = defaultdict(list)
    for w, p, _, en, zh in rows("review_examples.tsv"):
        additions[w].append(f"新增 {p}. {en} {zh}")
        counts["added_examples"] += 1
    for w, sid, number, p in rows("example_moves.tsv"):
        s = next(s for s in previous[w]["senses"] if s["_id"] == int(sid))
        excerpt = s["examples"][int(number) - 1]["en"]
        moves[w].append(s["pos"] + ". → " + p + ". " + excerpt)
        counts["examples_reassigned"] += 1
    for w, now in sorted(entries.items()):
        old = previous.get(w, {})
        before = {s["_id"]: s for s in old.get("senses", ())}
        after = {s["_id"]: s for s in now["senses"]}
        labels = []
        if not old:
            counts["added_headwords"] += 1
            labels.append("新增词头" if lexical_pos(after.values()) else "新增变化形式")
        new_parts = lexical_pos(after.values()) - lexical_pos(before.values())
        if new_parts:
            parts["new_pos_on_existing" if old else "lexical_pos_on_new"].update(new_parts)
        added = after.keys() - before.keys()
        removed = before.keys() - after.keys()
        changed = {i for i in before.keys() & after.keys() if
                   (before[i]["pos"], before[i]["def_zh"]) != (after[i]["pos"], after[i]["def_zh"])}
        lexical = {i for i in changed if after[i]["status"] != "inflected" and
                   normalized(before[i]) != normalized(after[i])}
        inflected = {i for i in changed if after[i]["status"] == "inflected" and
                     normalized(before[i]) != normalized(after[i])}
        counts["added_senses"] += len(added)
        counts["removed_senses"] += len(removed)
        counts["revised_lexical_senses"] += len(lexical)
        counts["revised_inflected_senses"] += len(inflected)
        counts["format_only_senses"] += len(changed - lexical - inflected)
        counts["revised_pos"] += sum(before[i]["pos"] != after[i]["pos"] for i in changed)
        if old and added:
            labels.append("新增义项")
        if removed:
            labels.append("移除义项")
        if lexical:
            labels.append("词性或释义修订")
        if inflected:
            labels.append("词形释义更新")
        if changed - lexical - inflected:
            labels.append("释义排版")
        plus = relatives(now) - relatives(old)
        minus = relatives(old) - relatives(now)
        counts["added_family_pairs"] += sum(w < b for _, b, _ in plus)
        counts["removed_family_pairs"] += sum(w < b for _, b, _ in minus)
        if plus or minus:
            labels.append("词族")
        forms = []
        for key, label in (("forms", "词形"), ("lemmas", "原形")):
            a, b = grammar(old, key), grammar(now, key)
            if a != b:
                labels.append(label)
            if key == "forms":
                counts["added_form_codes"] += len(b - a)
                counts["removed_form_codes"] += len(a - b)
            forms.extend([grammar_text(b - a), grammar_text(a - b)])
        for kind in ("stem", "root", "affix"):
            def keys(d):
                return {r["key"] for r in d.get("morphemes", ()) if
                        (r["kind"] if r["kind"] in ("root", "stem") else "affix") == kind}
            a, b = keys(old), keys(now)
            counts[f"added_{kind}_links"] += len(b - a)
            counts[f"removed_{kind}_links"] += len(a - b)
            counts[f"first_{kind}_on_existing"] += int(bool(old and b and not a))
        roots = []
        for stem, label in ((False, "词根或词缀"), (True, "词基")):
            a, b = morphology(old, stem), morphology(now, stem)
            if a != b:
                labels.append(label)
            roots.extend([a, b])
        if old and old["tag"] != now["tag"]:
            labels.append("标签")
        if w in moves:
            labels.append("例句归类")
        if w in additions:
            labels.append("新增例句")
        def alternatives(d):
            return {r["word"] for r in d.get("alternatives", ())}
        extra = alternatives(now) - alternatives(old)
        missing = alternatives(old) - alternatives(now)
        counts["added_alternative_pairs"] += sum(w < b for b in extra)
        counts["removed_alternative_pairs"] += sum(w < b for b in missing)
        if extra or missing:
            labels.append("其他写法与表达")
        if labels:
            changes.append([w, "、".join(labels), sense_text(old), sense_text(now), family_text(plus),
                            family_text(minus), *forms, *roots, old.get("tag", ""), now["tag"],
                            " / ".join(moves.get(w, []) + additions.get(w, [])),
                            "；".join(sorted(extra)), "；".join(sorted(missing))])
    summary = {"version": "1.1.0", "scanned_headwords": len(previous),
               "scanned_senses": sum(len(d["senses"]) for d in previous.values()),
               "changed_or_added_headwords": len(changes), **dict(sorted(counts.items())),
               **{k: dict(sorted(v.items())) for k, v in sorted(parts.items())}}
    return summary, changes


def write_changes(path, previous, entries):
    summary, changes = differences(previous, entries)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADINGS)
        writer.writerows(changes)
    return summary
