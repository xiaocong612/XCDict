"""Optional spelling audit of the first ten BNC/COCA word-family bands."""
import csv
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import sqlite3
from urllib.request import urlopen
import xml.etree.ElementTree as ET
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / ".cache/bnccoca-2.0.0.xlsx"
URL = "https://www.eapfoundation.com/vocab/general/bnccoca/download/xlsx/index.php"
DIGEST = "ffa12ecc6109c5ea4ecc1b80d9202c6e39b03feee55edc405b347135768bdcfe"
REPORT = ROOT / ".cache/bnccoca-review.csv"
# Keep exact spelling, normalized forms and phrase coverage distinct. Do not
# use these reference-only tokens to seed English headwords or exam tags.
NORMALIZED = {"circumcize": "circumcise", "sciencefiction": "science fiction"}
IN_PHRASES = {"bon": "bon voyage", "doo": "doo-doo", "prix": "grand prix"}
FRAGMENTS = {"sur", "por", "une", "qui", "dans", "nacional"}


def cell_value(cell, raw, strings):
    if cell.get("t") == "s":
        return strings[int(raw)]
    # Excel stored the English headwords TRUE and FALSE as booleans.
    if cell.get("t") == "b":
        return {"1": "true", "0": "false"}[raw]
    return raw


def reference():
    raw = WORKBOOK.read_bytes() if WORKBOOK.is_file() else urlopen(URL, timeout=90).read()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError(f"Unexpected workbook. Check {WORKBOOK} or {URL}.")
    if not WORKBOOK.is_file():
        WORKBOOK.parent.mkdir(exist_ok=True, parents=True)
        WORKBOOK.write_bytes(raw)
    families = {}
    with ZipFile(BytesIO(raw)) as archive:
        strings = ["".join(cell.itertext()) for cell in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        with archive.open("xl/worksheets/sheet1.xml") as sheet:
            for _, row in ET.iterparse(sheet):
                if not row.tag.endswith("}row"):
                    continue
                fields = {c.get("r")[0]: cell_value(c, t, strings)
                          for c in row if (t := c.findtext("{*}v"))}
                row.clear()
                if not re.fullmatch(r"(?:[1-9]|10)k", fields.get("A", "")):
                    continue
                level = int(fields["A"][:-1])
                head = fields["B"].strip().lower()
                spellings = {w.strip().lower(): int(n)
                             for w, n in re.findall(r"([^,()]+) \((\d+)\)", fields["C"])}
                if head in families or not spellings:
                    raise ValueError(f"Duplicate or empty family: {head}")
                families[head] = (level, spellings)
    # The pinned workbook contains 1,001 unique 6k rows, not 1,000.
    if Counter(level for level, _ in families.values()) != {l: (1001 if l == 6 else 1000) for l in range(1, 11)}:
        raise ValueError("Unexpected reference table structure")
    if not all(w.isalpha() for w in families) or not {"true", "false", "führer"} <= families.keys():
        raise ValueError("Unexpected Boolean or non-ASCII headwords")
    if not (NORMALIZED.keys() | IN_PHRASES.keys() | FRAGMENTS) <= families.keys():
        raise ValueError("Unexpected reference exceptions")
    return families


def main():
    families = reference()
    db = sqlite3.connect((ROOT / "dist/xcdict.db").as_uri() + "?mode=ro", uri=True)
    try:
        translated = {w for w, zh in db.execute(
            "SELECT w.word, s.def_zh FROM words w JOIN senses s ON w.id=s.word_id WHERE w.tag<>'typo'"
        ) if re.search("[一-龥]", zh)}
    finally:
        db.close()
    missing = families.keys() - translated
    first = {w for w, (level, _) in families.items() if level <= 7}
    print(f"Exact heads with Chinese definitions, 1-7k: {len(first & translated)}/{len(first)}")
    print(f"Exact heads with Chinese definitions, 1-10k: {len(families) - len(missing)}/{len(families)}")
    for label, mapping in (("Normalized", NORMALIZED), ("In phrases", IN_PHRASES)):
        matched = {w for w in mapping if w in missing and mapping[w] in translated}
        print(f"{label}: " + ", ".join(f"{w} -> {mapping[w]}" for w in sorted(matched)))
        missing -= matched
    print("Foreign fragments excluded: " + ", ".join(sorted(missing & FRAGMENTS)))
    missing -= FRAGMENTS
    # Members can include fragments, names or archaic variants. They are review candidates only.
    candidates = [(level, head, w, n) for head, (level, members) in families.items()
                  for w, n in members.items() if w not in translated]
    with REPORT.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["频级", "词族主词", "待核拼写", "语料次数"])
        writer.writerows(sorted(candidates, key=lambda x: (-x[3], x[:3])))
    print(f"Unmatched family-member rows for review: {len(candidates)}. See {REPORT}")
    if missing:
        raise SystemExit("Missing heads: " + " ".join(sorted(missing)))


if __name__ == "__main__":
    main()
