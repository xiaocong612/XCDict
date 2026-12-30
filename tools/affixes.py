"""Conservative English word-family candidates. The POS and meaning are checked separately."""
from functools import lru_cache
import re
from lexicon import source, rows

# Keep derivational semantics separate from grammatical endings. A pattern
# is not, by itself, evidence that a word exists or that two words are related.
PREFIXES = {
    "v": "re mis dis over under out un pre de co counter",
    "adj": "un in im il ir non dis over under sub semi super anti inter ultra hyper pre post",
    "adv": "un in im il ir dis",
    "n": "mis dis non over under anti sub super counter post pre inter co semi",
}
SUFFIXES = {
    "v": {"n": "ment er or ation ance ence ion al ee ant ent", "adj": "able ible ive ant ent"},
    "adj": {"adv": "ly", "n": "ness ity ist ism cy", "v": "en ise ize ify"},
    "n": {"adj": "ful less ish al ial y ic ous ary like ive", "n": "ship hood ist ism er ess ful",
          "v": "ise ize ify"},
}
POS = {"n": ("n",), "n_v": ("n", "v"), "v": ("v",), "aj": ("adj",),
       "aj_av": ("adj", "adv"), "av": ("adv",)}
# These strings are accidental overlaps, irregular relations or misleading
# analyses. Genuine irregular relationships are supplied in the curated groups.
EXCLUDE_PAIRS = set()
for (line,) in rows("no_links.tsv", False):
    first, *others = line.split()
    EXCLUDE_PAIRS.update((first, other) for other in others)

# An occupation, place of origin or habitual activity can form a noun in
# -er. Most short nouns also create accidental overlaps with unrelated words.
NOUN_ER = set("""
bank London island village ranch farm garden city home office apartment mountain
cottage preschool kindergarten football basketball cricket tennis trumpet canoe
vacation holiday bedroom foreign art science paper research travel passenger
babyboom backhand borough Highland Lowland north south west east western eastern
southern northern newcomer insider outsider work farm skateboard marathon
""".lower().split())


@lru_cache(maxsize=1)
def supported():
    inventory = set()
    pattern = re.compile(r": ([a-z]+) <([a-z_]+)>")
    with source("scowl.txt").open(encoding="utf-8") as f:
        for line in f:
            if not line[:2].isdigit() or int(line[:2]) > 60:
                continue
            m = pattern.search(line)
            if m:
                for pos in POS.get(m[2], ()):
                    inventory.add((m[1], pos))
    return inventory


def candidates(w, pos):
    if len(w) < 3 or not w.isalpha() or pos not in SUFFIXES:
        return
    if len(w) >= 4 or w in {"use", "act", "fit", "pay", "own", "tie", "see", "mix", "eat", "due", "arm"}:
        for prefix in PREFIXES[pos].split():
            if prefix == "in" and (w[0] in "bmlpr" or len(w) < 5):
                continue
            if prefix in ("im", "ir", "il") and w[0] not in {"im": "bpm", "il": "l", "ir": "r"}[prefix]:
                continue
            if prefix in {"co", "de", "pre"} and len(w) < 5:
                continue
            if prefix in ("re", "dis", "un") and w.startswith(prefix):
                continue
            yield prefix + w, pos, prefix + "-"
    for q, suffixes in SUFFIXES[pos].items():
        for suffix in suffixes.split():
            if pos == "n" and suffix == "er" and w not in NOUN_ER:
                continue
            if suffix == "y" and w.endswith(("or", "our")):
                continue
            if suffix in {"ist", "ism"} and w.endswith(("ism", "ist")):
                continue
            if len(w) < 4 and suffix not in {"ly", "ful", "less", "ness", "ment", "able", "ish", "hood", "ship", "like"}:
                continue
            if suffix in {"al", "y", "er", "or", "ee", "en", "ant", "ent"} and len(w) < 5:
                continue
            if suffix in {"or", "ion"} and not w.endswith(("t", "s", "ss", "d", "se", "te", "it", "ct", "de")):
                continue
            if suffix == "y" and w.endswith(("e", "er", "al", "ant", "ent")):
                continue
            yield w + suffix, q, "-" + suffix
            if w.endswith("y") and w[-2] not in "aeiou" and suffix in {"ly", "ful", "ness", "able", "er", "al", "ous", "ed"}:
                yield w[:-1] + "i" + suffix, q, "-" + suffix
            if w.endswith("e") and suffix[0] in "aeiou" and suffix not in {"ee", "en", "ess"}:
                yield w[:-1] + suffix, q, "-" + suffix
            if suffix in {"able", "er", "en", "ish", "y"} and re.search("[^aeiou][aeiou][bdgmnprt]$", w):
                yield w + w[-1] + suffix, q, "-" + suffix
    if pos == "adj":
        if w.endswith("ic"):
            yield w + "ally", "adv", "-ally"
        if w.endswith("le"):
            yield w[:-1] + "y", "adv", "-ly"
        if w.endswith(("able", "ible")):
            yield w[:-2] + "ility", "n", "-ity"
        if w.endswith(("ent", "ant")):
            yield w[:-1] + "ce", "n", "-ce"
            yield w[:-1] + "cy", "n", "-cy"
        if w.endswith(("ll", "ue")):
            yield w[:-1] + "ly", "adv", "-ly"
        if w.endswith("ive"):
            yield w[:-1] + "ism", "n", "-ism"
            yield w[:-1] + "ist", "n", "-ist"
    if pos == "v":
        if w.endswith("y") and w[-2] not in "aeiou":
            yield w[:-1] + "ication", "n", "-ication"
            if w.endswith("ify"):
                yield w[:-1] + "iable", "adj", "-able"
        if w.endswith(("ize", "ise")):
            yield w[:-1] + "ation", "n", "-ation"
        if w.endswith(("mit", "pel", "cur", "fer")):
            yield w + w[-1] + "al", "n", "-al"
            yield w + w[-1] + "er", "n", "-er"
        if w.endswith("de"):
            yield w[:-2] + "sion", "n", "-sion"
    if pos == "n":
        if w.endswith("ion"):
            yield w[:-3] + "ive", "adj", "-ive"
        if w.endswith("y"):
            yield w[:-1] + "ist", "n", "-ist"
            yield w[:-1] + "ical", "adj", "-ical"
        if w.endswith("ism"):
            yield w[:-3] + "ist", "n", "-ist"
        if w.endswith("ic"):
            yield w + "ian", "n", "-ian"


def pairs(start, core):
    inventory = supported()
    for w, p in sorted(start):
        for v, q, affix in candidates(w, p):
            if (w, v) in EXCLUDE_PAIRS or (v, w) in EXCLUDE_PAIRS or w == v:
                continue
            if (v, q) in start or (w in core and (v, q) in inventory):
                yield (w, p), (v, q), affix
