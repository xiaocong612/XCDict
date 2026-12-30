"""A learner-facing UTF-8 CSV with one column per exam and explicit relations."""
from collections import defaultdict
import csv
import sqlite3

from expand import pos_set
from lexicon import KIND
from lookup import ALTERNATIVE_LABELS

LEVELS = {"xx": "小学", "zk": "初中", "gk": "高中", "cet4": "四级", "cet6": "六级",
          "ielts": "雅思", "toefl": "托福"}
RELATIONS = {"listed": "直接收录", "lemma": "原形", "form": "词形", "family": "同族词", "family_form": "同族词形"}
HEADINGS = ["词头", "中文释义", "原形及用法", "词形变化", "同族词", "同族词释义", "词根与词缀", "词基", "其他写法与表达", "美音", "英音",
            *LEVELS.values(), "标签"]


def memberships(db):
    # The highest priority wins if the same word occurs via multiple routes.
    result = defaultdict(dict)
    rank = {key: i for i, key in enumerate(RELATIONS)}
    for tag, w, relation in db.execute("SELECT tag,word,relation FROM exam_vocabulary"):
        old = result[w].get(tag)
        if old is None or rank[relation] < rank[old]:
            result[w][tag] = relation
    return result


def describe_forms(forms):
    return "；".join(r["word"] + " (" + r["pos"] + ") " + "、".join(KIND[c] for c in r["codes"])
                     for r in forms)


def family_gloss(d, pos):
    # Keep e.g. the independent verb found (创立) distinct from find -> found.
    meanings = [s["def_zh"] for s in d["senses"] if pos in pos_set(s["pos"]) and s["status"] != "inflected"]
    if not meanings:
        raise ValueError(f"Missing family gloss: {d['word']} {pos}")
    return "；".join(dict.fromkeys(meanings))


def study_row(d, entries, levels):
    w = d["word"]
    parents = [(w, None)] + [(r["word"], r["pos"]) for r in d["lemmas"] if r["word"] != w]
    related = {(r["word"], r["related_pos"]) for v, p in parents for r in entries[v]["family"]
               if r["word"] != w and (p is None or r["pos"] == p)}
    # An inflected input may have multiple analyses (e.g. lives, better).
    # Show the other forms for each base without importing unrelated parts of speech.
    variants = []
    for v, p in parents:
        text = describe_forms(r for r in entries[v]["forms"] if not p or r["pos"] == p)
        if text:
            variants.append((f"【{v}】" if len(parents) > 1 else "") + text)
    family = "；".join(f"{v} ({p})" for v, p in sorted(related))
    family_meanings = " / ".join(f"{v} ({p}) {family_gloss(entries[v], p)}" for v, p in sorted(related))
    roots, stems = [], []
    for r in d["morphemes"]:
        pos = " (" + r["key"].rsplit(":", 1)[1] + ")" if r["key"].startswith("base:") else ""
        text = r["form"] + pos + "（" + r["def_zh"] + "）"
        if r["kind"] == "stem":
            stems.append(text)
        else:
            label = {"prefix": "前缀", "root": "词根"}.get(r["kind"], "后缀")
            roots.append(label + " " + text)
    glosses = " / ".join(f"{s['pos']}. {s['def_zh']}" for s in d["senses"])
    alternatives = "；".join(ALTERNATIVE_LABELS[r["kind"]] + " " + r["word"] +
                             ("（" + r["note"] + "）" if r["note"] else "") for r in d["alternatives"])
    return [w, glosses, describe_forms(d["lemmas"]), " / ".join(variants), family, family_meanings,
            "；".join(roots), "；".join(stems), alternatives, d["phonetic_us"], d["phonetic_uk"],
            *(RELATIONS.get(levels.get(t), "") for t in LEVELS), d["tag"]]


def write_study(path, database, entries):
    db = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    try:
        levels = memberships(db)
    finally:
        db.close()
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADINGS)
        for w, d in sorted(entries.items()):
            if d["tag"] != "typo":
                writer.writerow(study_row(d, entries, levels.get(w, {})))
