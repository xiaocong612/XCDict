"""Extract normalized spellings from senior high and CET appendices using PyMuPDF."""
from hashlib import sha256
from pathlib import Path
import re
from urllib.request import urlopen

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "gk2025": ("https://cdn.zizzs.com/zixunzhan/%E6%99%AE%E9%80%9A%E9%AB%98%E4%B8%AD%E8%8B%B1%E8%AF%AD%E8%AF%BE%E7%A8%8B%E6%A0%87%E5%87%86%E6%97%A5%E5%B8%B8%E4%BF%AE%E8%AE%A2%E7%89%88%EF%BC%882017%E5%B9%B4%E7%89%882025%E5%B9%B4%E4%BF%AE%E8%AE%A2%EF%BC%891762759636958.pdf",
               "4d2d0f33e511dc0d239d2cdc53fe16f38a107afde9bd1ae557cec9ce7bb1bba0"),
    "gk": ("https://www.pep.com.cn/xw/zt/rjwy/gzkb2020/202205/P020220517522153664167.pdf",
           "8ebd6bb12e9eb1c58e422ee01b540a4a71d2e681a4c4a764a36ee3a34b21c1be"),
    "cet": ("https://cet.neea.edu.cn/res/Home/1704/55b02330ac17274664f06d9d3db8249d.pdf",
            "9166d3c03b7bc43abd9d9df91bd2ef8085b4419286f1e5ca100dea68f3cfd1f1"),
}


def pdf(key):
    url, digest = SOURCES[key]
    path = ROOT / ".cache" / (key + ".pdf")
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        with urlopen(url, timeout=120) as source:
            path.write_bytes(source.read())
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected edition of {key}")
    return pymupdf.open(path)


def senior(edition):
    pages = (75, 132) if edition == "gk2025" else (128, 184)
    with pdf(edition) as book:
        lines = "\n".join(pg.get_text() for pg in book.pages(*pages))
    lines = lines.split("\nA\n")[1].split("\nzoo")[0] + "\nzoo"
    lines = re.sub(r"kilogramme,\s+kilogram", "kilogramme, kilogram", lines)
    skipped_i = False
    for raw in lines.splitlines():
        word = raw.strip().rstrip("*").strip()
        if not re.match("[A-Za-z]", word):
            continue
        if word == "I" and not skipped_i:
            skipped_i = True
            continue
        if len(word) == 1 and word != "I":
            continue
        word = word.lower().replace("’", "'").replace("pl. ", "").replace("toward(s)", "toward / towards")
        word = word.replace("=", "").replace("according (to)", "according / according to")
        word = word.replace("humourous", "humorous")
        yield "gk", [w.strip() for w in re.split("[()/,]", word) if w.strip()]


def spellings(token):
    fixed = {"accordingto": "according to", "owingto": "owing to", "oughtto": "ought to",
             "coup(d'état)": "coup/coup d'état", "connection/-xion": "connection/connexion",
             # Prefer standard English spellings over two questionable printed variants.
             "celsius/-cius": "celsius", "sober/-re": "sober", "instal(l)ation": "installation",
             "hono(u)rary": "honorary", "humo(u)rous": "humorous", "jewel(l)ery": "jewelry/jewellery"}
    token = fixed.get(token, token)
    for variant in token.split("/"):
        if variant.startswith("-"):
            variant = token.split("/")[0][:1-len(variant)] + variant[1:]
        if "(" in variant:
            yield re.sub(r"\(.*?\)", "", variant)
        yield variant.replace("(", "").replace(")", "")


def cet():
    with pdf("cet") as book:
        for page in book.pages(20, 149):
            groups = []
            for x, y, _, _, w, *_ in page.get_text("words"):
                if not 63 < y < 660 or w.strip().isnumeric():
                    continue
                if x < 95:
                    groups.append(("cet6" if w.startswith("★") else "cet4", []))
                w = re.sub("[１２３　★]", "", w).replace("Ｇ", "-").replace("．", ".").replace("\U001001b3", "'")
                row = groups[-1][1]
                if w in {"ing", "ld", "l)", "l)ous", "/cheque"}:
                    row[-1] += w
                elif w:
                    row.append(w)
            assert len(groups) == (1 if page.number == 148 else 42)
            for level, row in groups:
                yield level, list(dict.fromkeys(s for w in row for s in spellings(w.lower())))


def output(filename, entries):
    with (ROOT / "data" / filename).open("w", encoding="utf-8", newline="\n") as out:
        for level, row in entries:
            for word in row:
                assert re.fullmatch(r"[\wé '.,-]+", word), word
            print(level, *row, sep="\t", file=out)

if __name__ == "__main__":
    old, current, college = list(senior("gk")), list(senior("gk2025")), list(cet())
    # Count lines in the appendices, including same-spelling homographs.
    # The introductory totals count some variant spellings separately.
    assert (len(old), len(current), len(college)) == (3000, 3099, 5377)
    output("standards.tsv", old + college)
    output("senior_2025.tsv", current)
    print(len(old), len(current), "school rows and", len(college), "CET rows")
