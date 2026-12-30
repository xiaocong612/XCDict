"""Optional independent spelling audit. See data/SYLLABUS.md for both PDF editions."""
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from urllib.request import urlopen

import pymupdf


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / ".cache/awl.pdf"
URL = ("https://www.floridaipdae.org/dfiles/resources/webinars/032217/"
       "IPDAE_Webinar_032217_Handout_AcademicWordListTier2.pdf")
FILE_DIGEST = "d8742ffbfc0b8192aa5e74fc2347078fa14295a0168493925e19e59254cfad38"
HEADS_DIGEST = "cd2ba3eab4aeba56444c3c9722cced5f54ec91e171a151b6bd0eb9f9622ab3b0"
SPELLINGS_DIGEST = "b7542c2f691de25ffb05b3f48d34a88a6cd56427db82ee8e0c03f10993a93adc"


def digest(words):
    return sha256("\n".join(sorted(words)).encode("ascii")).hexdigest()


def reference():
    raw = PDF.read_bytes() if PDF.is_file() else urlopen(URL, timeout=60).read()
    if sha256(raw).hexdigest() != FILE_DIGEST:
        raise ValueError(f"Unexpected reference PDF. Check {PDF} or {URL}.")
    if not PDF.is_file():
        PDF.parent.mkdir(exist_ok=True, parents=True)
        PDF.write_bytes(raw)
    heads, words = set(), set()
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        for page in list(doc)[1:]:
            for x, y, _, _, word, *_ in page.get_text("words"):
                if y < 65 or (page.number == 1 and y < 294):
                    continue
                if word in {"of", "the"} or not re.fullmatch(r"[a-z-]+", word):
                    continue
                # Column starts in this edition are at 72, 234 and 397 pt.
                # Family members are indented. Ignore the broken line ending in y.
                if word in {"disproportionatel", "y"}:
                    continue
                if any(abs(x - left) < 10 for left in (72, 234, 397)):
                    heads.add(word)
                words.add(word)
    # Reconcile the handout with the version from Victoria University of
    # Wellington. The minimal group in this copy has two transcription errors.
    words.difference_update({"mineralization", "mineralisation"})
    words.update("""
        disproportionately refocussed refocusses labeled labeling parallelled parallelling
        subsidiaries acknowledgements dramatise dramatised dramatising dramatises
        dramatisation dramatisations minimalisation minimalise minimalises minimalising minimalization
    """.split())
    if digest(heads) != HEADS_DIGEST or digest(words) != SPELLINGS_DIGEST:
        raise ValueError(f"Reference extraction changed: {len(heads)} groups and {len(words)} spellings")
    return heads, words


def main():
    heads, words = reference()
    db = sqlite3.connect((ROOT / "dist/xcdict.db").as_uri() + "?mode=ro", uri=True)
    try:
        translated = {w for w, zh in db.execute(
            "SELECT w.word, s.def_zh FROM words w JOIN senses s ON w.id=s.word_id WHERE w.tag<>'typo'"
        ) if re.search("[一-龥]", zh)}
    finally:
        db.close()
    missing = words - translated
    print(f"Academic cross-check: {len(heads & translated)}/{len(heads)} heads, "
          f"{len(words & translated)}/{len(words)} spellings with Chinese definitions.")
    if missing:
        raise ValueError("Missing: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    main()
