"""Rebuild all release files from the frozen baseline and pinned inputs."""
import csv
import json
import os
import sqlite3
import zipfile
from hashlib import sha256

from lexicon import ROOT, CACHE
from expand import BASE, build
from study import write_study
from revision import PREVIOUS, PREVIOUS_SHA, previous_entries, reconcile, write_changes, place_examples
from catalog import (ARCHIVE, ARTIFACTS, BASE_HASH, DOCUMENTS, FORMAT,
                     archive_document, index, references, report, exchange)


SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE words (
    id INTEGER PRIMARY KEY, word TEXT UNIQUE NOT NULL, phonetic_us TEXT, phonetic_uk TEXT,
    phonetic TEXT, tag TEXT, frequency INTEGER
);
CREATE TABLE senses (
    id INTEGER PRIMARY KEY, word_id INTEGER REFERENCES words(id), pos TEXT,
    def_zh TEXT NOT NULL, def_en TEXT, examples TEXT
);
CREATE TABLE culture_notes (
    word_id INTEGER REFERENCES words(id) PRIMARY KEY, origin_lang TEXT,
    category TEXT, note_zh TEXT, note_en TEXT
);
CREATE TABLE sense_status (sense_id INTEGER PRIMARY KEY REFERENCES senses(id), status TEXT NOT NULL);
CREATE TABLE word_forms (
    lemma TEXT REFERENCES words(word), word TEXT REFERENCES words(word), pos TEXT, code TEXT,
    PRIMARY KEY (lemma,word,pos,code)
) WITHOUT ROWID;
CREATE TABLE word_family (
    word TEXT REFERENCES words(word), pos TEXT, related TEXT REFERENCES words(word), related_pos TEXT,
    PRIMARY KEY (word,pos,related,related_pos)
) WITHOUT ROWID;
CREATE TABLE word_alternatives (
    word TEXT REFERENCES words(word), related TEXT REFERENCES words(word), kind TEXT NOT NULL, note TEXT NOT NULL,
    PRIMARY KEY (word,related)
) WITHOUT ROWID;
CREATE TABLE morphemes (
    key TEXT PRIMARY KEY, form TEXT, kind TEXT, origin TEXT, def_zh TEXT NOT NULL, def_en TEXT
) WITHOUT ROWID;
CREATE TABLE word_morphemes (
    word TEXT REFERENCES words(word), key TEXT REFERENCES morphemes(key), via TEXT REFERENCES words(word),
    PRIMARY KEY (word,key)
) WITHOUT ROWID;
CREATE TABLE syllabus_words (
    source TEXT, tag TEXT, word TEXT REFERENCES words(word), PRIMARY KEY (source,tag,word)
) WITHOUT ROWID;
"""
INDEXES = """
CREATE INDEX idx_word ON words(word);
CREATE INDEX idx_words_tag ON words(tag);
CREATE INDEX idx_senses_word_id ON senses(word_id);
CREATE INDEX idx_forms_word ON word_forms(word);
CREATE INDEX idx_morphemes_key ON word_morphemes(key);
CREATE INDEX idx_syllabus_word ON syllabus_words(word);
CREATE INDEX idx_syllabus_tag ON syllabus_words(tag,word);
CREATE VIEW exam_vocabulary(tag,headword,word,relation) AS
WITH levels(tag) AS (VALUES ('xx'),('zk'),('gk'),('cet4'),('cet6'),('ielts'),('toefl')),
listed(tag,headword) AS (
    SELECT levels.tag, w.word FROM levels JOIN words w
      ON instr(' ' || w.tag || ' ', ' ' || levels.tag || ' ') > 0
),
bases(tag,headword,lemma,pos) AS (
    SELECT tag, headword, headword, NULL FROM listed
    UNION ALL
    SELECT l.tag, l.headword, f.lemma, f.pos FROM listed l JOIN word_forms f ON l.headword=f.word
    WHERE f.lemma<>l.headword
),
relatives(tag,headword,lemma,pos) AS (
    SELECT DISTINCT b.tag, b.headword, r.related, r.related_pos
    FROM bases b JOIN word_family r ON b.lemma=r.word AND (b.pos IS NULL OR b.pos=r.pos)
    WHERE b.headword<>r.related
)
SELECT tag, headword, lemma, CASE WHEN headword=lemma THEN 'listed' ELSE 'lemma' END FROM bases
UNION
SELECT b.tag, b.headword, f.word, 'form' FROM bases b
    JOIN word_forms f ON f.lemma=b.lemma AND (b.pos IS NULL OR f.pos=b.pos)
    WHERE f.word<>b.headword AND f.word<>f.lemma
UNION
SELECT tag, headword, lemma, 'family' FROM relatives
UNION
SELECT b.tag, b.headword, f.word, 'family_form' FROM relatives b
    JOIN word_forms f ON f.lemma=b.lemma AND f.pos=b.pos
    WHERE f.word<>b.headword AND f.word<>f.lemma;
"""


def write_db(path, entries, roots, sources):
    words, senses, cultures, status = [], [], [], []
    for w, d in sorted(entries.items()):
        k = d.pop("_id")
        words.append((k, w, d["phonetic_us"], d["phonetic_uk"], d["phonetic"], d["tag"], d["frequency"]))
        if d["culture"]:
            cultures.append((k, *(d["culture"][key] for key in ("origin_lang", "category", "note_zh", "note_en"))))
        for s in d["senses"]:
            i = s.pop("_id")
            senses.append((i, k, s["pos"], s["def_zh"], s["def_en"], json.dumps(s["examples"], ensure_ascii=False)))
            status.append((i, s["status"]))
    if path.exists():
        path.unlink()  # disposable staging DB, never the installed version
    con = sqlite3.connect(path)
    try:
        con.executescript(SCHEMA)
        con.execute(f"PRAGMA user_version={FORMAT}")
        con.executemany("INSERT INTO words VALUES(?,?,?,?,?,?,?)", sorted(words))
        con.executemany("INSERT INTO senses VALUES(?,?,?,?,?,?)", sorted(senses))
        con.executemany("INSERT INTO culture_notes VALUES(?,?,?,?,?)", sorted(cultures))
        con.executemany("INSERT INTO sense_status VALUES(?,?)", sorted(status))
        con.executemany("INSERT INTO morphemes VALUES(:key,:form,:kind,:origin,:def_zh,:def_en)",
                        [roots[k] for k in sorted(roots)])
        con.executemany("INSERT INTO word_forms VALUES(?,?,?,?)",
                        ((w, r["word"], r["pos"], c) for w, d in sorted(entries.items())
                         for r in d["forms"] for c in r["codes"]))
        con.executemany("INSERT INTO word_family VALUES(?,?,?,?)",
                        ((w, r["pos"], r["word"], r["related_pos"]) for w, d in sorted(entries.items())
                         for r in d["family"]))
        con.executemany("INSERT INTO word_alternatives VALUES(?,?,?,?)",
                        ((w, r["word"], r["kind"], r["note"]) for w, d in sorted(entries.items())
                         for r in d["alternatives"]))
        con.executemany("INSERT INTO word_morphemes VALUES(?,?,?)",
                        ((w, r["key"], r["via"]) for w, d in sorted(entries.items()) for r in d["morphemes"]))
        con.executemany("INSERT INTO syllabus_words VALUES(?,?,?)",
                        ((n, tag, w) for (n, tag), words in sorted(sources.items()) for w in sorted(words)))
        con.executescript(INDEXES)
        con.commit()
        if con.execute("PRAGMA integrity_check").fetchone() != ("ok",) or con.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Invalid SQLite build")
    finally:
        con.close()


def write_text(folder, entries, coverage):
    with (folder / ARTIFACTS[1]).open("w", encoding="utf-8", newline="\n") as out:
        out.write("[\n")
        for i, (_, d) in enumerate(sorted(entries.items())):
            if i:
                out.write(",\n")
            out.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        out.write("\n]\n")
    with (folder / ARTIFACTS[2]).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("word phonetic definition translation pos collins oxford tag bnc frq exchange".split())
        for w, d in sorted(entries.items()):
            def defs(lang):
                return r"\n".join(s["pos"] + ". " + s[lang] for s in d["senses"] if s[lang])
            pos = "/".join(dict.fromkeys(s["pos"] for s in d["senses"]))
            writer.writerow([w, d["phonetic"], defs("def_en"), defs("def_zh"), pos, "", "",
                             d["tag"], "", d["frequency"], exchange(d)])
    (folder / "coverage.json").write_text(json.dumps(coverage, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8", newline="\n")


def pack(staging):
    dist = staging / "dist"
    release = staging / "release"
    release.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(release / ARCHIVE, "w") as out:
        files = [(name, dist / name) for name in ARTIFACTS]
        files += [(p, ROOT / p) for p in DOCUMENTS]
        files.append(("lookup.py", ROOT / "tools" / "lookup.py"))
        files += [("licenses/" + p.name, p) for p in sorted((ROOT / "licenses").glob("*.txt"))]
        for name, path in files:
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 20, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            data = path.read_bytes() if path.parent == dist else archive_document(name, path)
            out.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
    checks = [f"{sha256((dist / name).read_bytes()).hexdigest()}  dist/{name}" for name in ARTIFACTS]
    checks.append(f"{BASE_HASH}  release/{BASE.name}")
    checks.append(f"{PREVIOUS_SHA}  release/{PREVIOUS.name}")
    checks.append(f"{sha256((release / ARCHIVE).read_bytes()).hexdigest()}  release/{ARCHIVE}")
    (release / "SHA256SUMS.txt").write_text("\n".join(checks) + "\n", encoding="utf-8", newline="\n")


def main():
    if sha256(BASE.read_bytes()).hexdigest() != BASE_HASH:
        raise ValueError(f"Unexpected baseline archive: {BASE}")
    staging = CACHE / "build"
    dist = staging / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    entries, form_map, links, ext = build()
    roots = index(entries, form_map, links)
    sources = references(ext)
    previous = previous_entries()
    reconcile(previous, entries)
    place_examples(previous, entries)
    coverage = report(entries, form_map, links, roots, sources)
    if coverage["missing_chinese"]:
        raise ValueError("Missing Chinese definitions")
    coverage["previous_review"] = write_changes(dist / "xcdict_changes.csv", previous, entries)
    del previous
    write_db(dist / ARTIFACTS[0], entries, roots, sources)
    write_text(dist, entries, coverage)
    write_study(dist / "xcdict_study.csv", dist / ARTIFACTS[0], entries)
    pack(staging)
    from verify import verify
    verify(staging)
    for name in ["dist/" + a for a in ARTIFACTS] + ["release/" + ARCHIVE, "release/SHA256SUMS.txt"]:
        (ROOT / name).parent.mkdir(exist_ok=True, parents=True)
        os.replace(staging / name, ROOT / name)
    print(f"Installed {ARCHIVE} and {len(ARTIFACTS)} data files.")


if __name__ == "__main__":
    main()
