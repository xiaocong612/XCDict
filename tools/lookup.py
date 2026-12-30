"""Query the packaged XCDict database offline. Python 3.10+, no dependencies."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sqlite3
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
ALTERNATIVE_LABELS = {"us": "美式常用", "uk": "英式常用", "spelling": "另一写法",
                      "full": "全称", "short": "简称", "also": "相关表达",
                      "ordinal": "对应序数词", "cardinal": "对应基数词",
                      "expanded": "完整形式", "contracted": "缩略形式"}
DB = HERE / "xcdict.db" if (HERE / "xcdict.db").is_file() else HERE.parent / "dist" / "xcdict.db"
LABELS = {"3": "第三人称单数", "i": "现在分词或动名词", "p": "过去式", "d": "过去分词",
          "s": "复数", "r": "比较级", "t": "最高级", "am": "第一人称单数现在式", "are": "第二人称或复数现在式",
          "obj": "宾格", "det": "形容词性物主代词", "poss": "名词性物主代词", "refl": "反身代词", "gen": "所有格"}


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'").lower().split())


def forms(db, term, reverse=False):
    attr, key = ("lemma", "word") if reverse else ("word", "lemma")
    result = defaultdict(set)
    sql = f"SELECT {attr},pos,code FROM word_forms WHERE {key}=?"
    for other, pos, code in db.execute(sql, (term,)):
        result[other, pos].add(code)
    for (other, pos), codes in sorted(result.items()):
        yield other, pos, "、".join(v for k, v in LABELS.items() if k in codes)


def display(db, query, expand=False, examples=False):
    w = normalize(query)
    word = db.execute("SELECT id,phonetic_us,phonetic_uk,phonetic,tag FROM words WHERE word=?", (w,)).fetchone()
    if word is None and w.endswith("."):
        bare = w[:-1]
        word = db.execute("SELECT id,phonetic_us,phonetic_uk,phonetic,tag FROM words WHERE word=? "
                          "AND EXISTS (SELECT 1 FROM senses WHERE word_id=words.id AND pos='abbr')", (bare,)).fetchone()
        if word:
            w = bare
    if word is None:
        print(f"未收录 {query}")
        return False
    wid, us, uk, phon, tag = word
    sounds = "  ".join(name + " /" + v + "/" for name, v in (("美", us), ("英", uk)) if v)
    print("  ".join(v for v in (w, sounds or (f"/{phon}/" if phon else ""), f"[{tag}]") if v))
    for pos, meaning, texts in db.execute("SELECT pos,def_zh,examples FROM senses WHERE word_id=? ORDER BY id", (wid,)):
        print(f"  {pos}. {meaning}")
        if examples:
            # Preserve original pairs in the database, suppress exact repeats here.
            for en, zh in dict.fromkeys((r["en"], r["zh"]) for r in json.loads(texts)):
                print(f"      {en}  {zh}")
    for other, kind, note in db.execute(
        "SELECT related,kind,note FROM word_alternatives WHERE word=? ORDER BY related", (w,)
    ):
        print(f"  {ALTERNATIVE_LABELS[kind]}  {other}" + (f"（{note}）" if note else ""))
    parents = defaultdict(set)
    parents[w] = set()
    for lemma, pos, role in forms(db, w, reverse=True):
        if lemma != w:
            parents[lemma].add(pos)
            print(f"  原形  {lemma} ({pos})  {role}")
    for head in sorted(parents):
        grouped = defaultdict(list)
        for other, pos, role in forms(db, head):
            if not parents[head] or pos in parents[head]:
                grouped[pos].append(other + "（" + role + "）")
        for pos, variants in grouped.items():
            print(f"  词形  {head} ({pos})  " + "  ".join(variants))
    for key, form, kind, zh, via in db.execute(
        "SELECT m.key,m.form,m.kind,m.def_zh,a.via FROM word_morphemes a JOIN morphemes m USING(key) "
        "WHERE a.word=? ORDER BY m.kind,m.form,m.key", (w,)
    ):
        label = {"root": "词根", "stem": "词基", "prefix": "前缀"}.get(kind, "后缀")
        if key.startswith("base:"):
            form += " (" + key.rsplit(":", 1)[1] + ")"
        print(f"  {label}  {form}  {zh}" + (f"（见 {via}）" if via != w else ""))
    related = defaultdict(set)
    for head in parents:
        for other, base_pos, p in db.execute("SELECT related,pos,related_pos FROM word_family WHERE word=?", (head,)):
            if other != w and (not parents[head] or base_pos in parents[head]):
                related[other].add(p)
    if not expand and related:
        print("  词族  " + "  ".join(sorted(related)))
    if expand:
        for other in sorted(related):
            for pos, zh in db.execute(
                "SELECT pos,def_zh FROM senses JOIN words ON words.id=senses.word_id "
                "JOIN sense_status t ON t.sense_id=senses.id WHERE word=? AND t.status<>'inflected' ORDER BY senses.id",
                (other,)
            ):
                parts = {{"vi": "v", "vt": "v", "a": "adj", "ad": "adv"}.get(x, x)
                         for x in pos.replace(" ", "").split("&")}
                if parts & related[other]:
                    print(f"  同族  {other} ({pos})  {zh}")
    return True


def main():
    parser = argparse.ArgumentParser(description="按英语单词或短语查中文词义、词形和同族词")
    parser.add_argument("words", nargs="+", help="多个单词用空格分开，短语用双引号括起")
    parser.add_argument("--family", action="store_true", help="展开同族词中文释义")
    parser.add_argument("--examples", action="store_true", help="显示已有双语例句")
    parser.add_argument("--db", type=Path, default=DB, help="指定 xcdict.db 路径")
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error(f"找不到词典文件 {args.db}")
    db = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    success = True
    try:
        for i, term in enumerate(args.words):
            if i:
                print()
            success &= display(db, term, args.family, args.examples)
    finally:
        db.close()
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
