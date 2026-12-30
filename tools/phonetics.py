"""Broad American English transcriptions of actual CMUdict headwords.

CMUdict supplies sequences of stressed ARPAbet phones (not syllable boundaries).
Map vowels and consonants directly and estimate the placement of a stress mark
by the maximal-onset convention. Do not infer an unknown form from a spelling.
"""
import re
from lexicon import source

PHONE = {
    "AA": "ɑː", "AE": "æ", "AH": "ʌ", "AO": "ɔː", "AW": "aʊ", "AY": "aɪ",
    "EH": "ɛ", "ER": "ɝː", "EY": "eɪ", "IH": "ɪ", "IY": "iː", "OW": "oʊ",
    "OY": "ɔɪ", "UH": "ʊ", "UW": "uː", "B": "b", "CH": "tʃ", "D": "d",
    "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "dʒ", "K": "k",
    "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "r",
    "S": "s", "SH": "ʃ", "T": "t", "TH": "θ", "V": "v", "W": "w", "Y": "j",
    "Z": "z", "ZH": "ʒ",
}
REDUCED = {"AH0": "ə", "ER0": "ɚ", "IY0": "i", "UW0": "u"}
ONSETS = set("""
bl br bj dr dw dj fl fr fj gl gr ɡl ɡr ɡj hj kl kr kj kw lj mj nj pl pr pj sk sl sm sn sp st sw
skl skr skw spl spr str tr tw tj θr θw ʃr
""".split())


def transcribe(phones):
    syllables = [i for i, ph in enumerate(phones) if ph[-1].isdigit()]
    sounds = [REDUCED.get(ph) or PHONE[ph.rstrip("012")] for ph in phones]
    previous = -1
    for i in syllables:
        stress = phones[i][-1]
        if stress != "0" and len(syllables) > 1:
            start = previous + 1
            if previous != -1:
                while start < i - 1 and "".join(sounds[start:i]) not in ONSETS:
                    start += 1
                if start == i - 1 and sounds[start] == "ŋ":
                    start = i
            sounds[start] = ("ˈ" if stress == "1" else "ˌ") + sounds[start]
        previous = i
    return "".join(sounds)


def supplement(entries):
    with source("cmudict.dict").open(encoding="utf-8") as f:
        for line in f:
            w, *phones = line.partition(" #")[0].split()
            # Use the first listed pronunciation only for gaps. Never copy US to UK.
            if w not in entries or not phones or not re.fullmatch("[a-z]+(?:[-'][a-z]+)*", w):
                continue
            d = entries[w]
            if d["phonetic_us"] or "typo" in d["tag"] or len(w) < 3:
                continue
            us = transcribe(phones)
            d["phonetic_us"] = us
            d["phonetic"] = us
    for w, d in entries.items():
        if d["phonetic_us"] or d["phonetic_uk"] or not d["phonetic"]:
            continue
        if any(r["word"] != w and d["phonetic"] == entries[r["word"]]["phonetic"] for r in d["lemmas"]):
            d["phonetic"] = ""
