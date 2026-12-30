"""Regenerate data/derivations.tsv and licenses/WordNet.txt with Python 3.10+.

Run python tools/derivations.py. The first run caches the original archive.
The rows are symmetric, direct lexical links between different spellings.
They do not specify which word is the historical root. The separate, manually
maintained data/families.tsv supplements omissions in WordNet.

Record format and pointer symbols:
https://wordnet.princeton.edu/documentation/wndb5wn
https://wordnet.princeton.edu/documentation/wninput5wn
"""

from hashlib import sha256
from pathlib import Path
import re
import tarfile
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "wn3.1.dict.tar.gz"
URL = "https://wordnetcode.princeton.edu/" + ARCHIVE
SHA256 = "3f7d8be8ef6ecc7167d39b10d66954ec734280b5bdcd57f7d9eafe429d11c22a"
POS = {"s": "adj", "a": "adj", "r": "adv", "v": "v", "n": "n"}
FILES = {"dict/data." + suffix for suffix in ("noun", "verb", "adj", "adv")}
WORD = re.compile("[a-z]+(?:[-'][a-z]+)*")

# Some pointers refer to a synonym in a synset instead of the morphological
# counterpart, or to a different stem. Keys are in alphabetical order.
EXCLUDE = {
    ("aimlessness", "purposeless"),
    ("allogeneic", "immunology"),
    ("blitheness", "cheerful"),
    ("castrate", "neutering"),
    ("extensiveness", "large"),
    ("grandness", "important"),
    ("hyperthermal", "hypothermia"),
    ("immunology", "xenogeneic"),
    ("keenness", "sharp"),
    ("mulishness", "stubborn"),
    ("neatness", "tidy"),
}


def source_archive():
    path = ROOT / ".cache" / "derivations" / ARCHIVE
    if path.is_file():
        data = path.read_bytes()
    else:
        with urlopen(URL, timeout=120) as source:
            data = source.read()
    if sha256(data).hexdigest() != SHA256:
        raise ValueError(f"Unexpected WordNet archive checksum: {path}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path


def read_wordnet(path):
    synsets, links, notice = {}, [], []
    with tarfile.open(path, "r|gz") as archive:
        for entry in archive:
            if entry.name not in FILES:
                continue
            for raw in archive.extractfile(entry):
                if raw.startswith(b"  "):
                    if entry.name == "dict/data.noun":
                        notice.append(raw.decode("ascii").split(" ", 3)[3].rstrip())
                    continue
                fields = raw.partition(b"|")[0].decode("ascii").split()
                offset, _, category, count = fields[:4]
                source = (POS[category], offset)
                end = 4 + 2 * int(count, 16)
                # Remove adjective markers such as (p) but preserve original
                # case to distinguish common nouns from names.
                synsets[source] = [w.partition("(")[0] for w in fields[4:end:2]]
                for i in range(end + 1, end + 1 + 4 * int(fields[end]), 4):
                    symbol, target_offset, target_pos, pair = fields[i:i + 4]
                    if symbol not in {"+", "\\"}:
                        continue
                    # Two nonzero 1-based word indices denote a lexical link.
                    # Never expand these to all synonyms in the two synsets.
                    a, b = int(pair[:2], 16), int(pair[2:], 16)
                    if a and b:
                        target = (POS[target_pos], target_offset)
                        links.append((symbol, source, a - 1, target, b - 1))
    return synsets, links, "\n".join(notice) + "\n"


def keep_link(symbol, word, pos, other):
    if not WORD.fullmatch(word) or not WORD.fullmatch(other):
        return False
    if word.replace("-", "") == other.replace("-", ""):
        return False
    if tuple(sorted((word, other))) in EXCLUDE:
        return False
    if symbol == "+":
        return True  # Explicit derivation, including irregular stems (die/death).
    if pos == "adv":
        # Reject comparisons and adverbs linked only to a synonym of the stem.
        return word.endswith("ly") and word.startswith(other[:-1])
    # Pertainyms can be purely semantic (oral/mouth, solar/sun). Require
    # spelling evidence as well as WordNet's lexical pointer.
    return word[:3] == other[:3] or (len(other) >= 4 and other in word)


def main():
    synsets, links, notice = read_wordnet(source_archive())
    edges = set()
    for symbol, src, i, dest, j in links:
        a, b = synsets[src][i], synsets[dest][j]
        if keep_link(symbol, a, src[0], b):
            edges.add((a, src[0], b, dest[0]))
            edges.add((b, dest[0], a, src[0]))

    output = ROOT / "data" / "derivations.tsv"
    license_file = ROOT / "licenses" / "WordNet.txt"
    for path in (output, license_file):
        path.parent.mkdir(parents=True, exist_ok=True)
    license_file.write_text(notice, encoding="utf-8", newline="\n")
    with output.open("w", encoding="utf-8", newline="\n") as file:
        file.write("word\tpos\trelated\trelated_pos\n")
        for edge in sorted(edges):
            file.write("\t".join(edge) + "\n")
    print(f"{len(edges):,} directed links, {len({e[0] for e in edges}):,} spellings")


if __name__ == "__main__":
    main()
