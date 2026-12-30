"""Separate historical morphemes, English family bases and inflected forms."""
from collections import defaultdict
import json
import re
from affixes import candidates
from expand import manual_families, pos_set, reviewed_pairs
from lexicon import rows, source, clean


# Homographic affixes have separate entries in the root dictionary.
ALIASES = {
    "-ly": "-ly1", "-able": "-able, -ible, -ble", "-ible": "-able, -ible, -ble",
    "-er": "-er, -or, -ar2", "-or": "-er, -or, -ar2", "-ian": "-an, -ian, -ean",
    "-ary": "-ary1", "-y": "-y1, -ey", "-ive": "-ive, -ative", "-al": "-al2, -ial, -ual",
    "-ial": "-al2, -ial, -ual", "-ant": "-ant, -ent", "-ent": "-ant, -ent",
    "-ance": "-ance, -ence, -ency, -ancy", "-ence": "-ance, -ence, -ency, -ancy",
    "-ous": "-ous, -ious", "-ise": "-ize, -ise", "-ize": "-ize, -ise",
    "-en": "-en1", "-ify": "-fy, -ify, -efy", "-ity": "-ty, -ity, -uity, -eity",
    "-ism": "-ism2", "-ally": "-ly1", "-ication": "-ation", "-sion": "-ion",
    "-ce": "-ance, -ence, -ency, -ancy",
    "im-": "im-2", "in-": "in-2", "ir-": "ir-2", "il-": "il-2", "un-": "un-1",
    "semi-": "semi-, demi-", "super-": "super-, supra-, sur-2", "counter-": "counter-, contra-",
}

EXTRA = {
    "un-2": ("un-", "prefix", "解除，去掉；使恢复原状", "reverse an action or remove"),
    "-ship": ("-ship", "noun-forming suffix", "身份，关系，技能或状态", "state, skill or relationship"),
    "-ess": ("-ess", "noun-forming suffix", "女性，雌性（传统用法）", "female person or animal"),
    "-ical": ("-ical", "adjective-forming suffix", "与…有关的，具有…性质的", "relating to"),
}


# Some numbered examples in the root list refer to just one homograph.
# Restrict propagation along typed edges, including subsequent inflections.
# "found" in the metalworking sense takes the same verb forms as "establish",
# but that sense is not the base of foundation, co-founder or well-founded.
SENSE_ONLY = {
    ("grave", "grav"): "adj",
    ("defile", "fil2"): "n",
    ("graver", "-er, -or, -ar2"): "n",
    ("batter", "-er, -or, -ar2"): "n",
}


def inherits(base, key, pos, *, inflection=False):
    if (base, key) == ("found", "fus, found2"):
        return inflection and pos == "v"
    return SENSE_ONLY.get((base, key), pos) == pos


def affix_id(affix, pos, target, word=""):
    if affix == "in-" and word in {"inbound", "incoming", "infield", "ingoing", "inpatient"}:
        return "in-1"
    if affix == "un-" and pos == "v":
        return "un-2"
    if affix == "-ful":
        return "-ful2" if target == "n" and word not in {"hopeful", "faithful"} else "-ful1"
    if affix == "-ication" and word.endswith("fication"):
        return "-faction, -ification, -efaction"
    if affix == "-ly" and target == "adj":
        return "-ly2"
    if affix == "-al" and target == "n":
        return "-al1"
    if affix == "-ary" and target == "n":
        return "-ary2"
    if affix == "-ism" and pos == "v":
        return "-ism1"
    return ALIASES.get(affix, affix)


def attested_candidates(w, pos, neighbors):
    """Analyze existing links only. Short bases are too ambiguous for word generation."""
    yield from candidates(w, pos)
    if pos not in {"n", "v", "adj"} or not w.isalpha():
        return
    stems = {w, w.removesuffix("e")}
    if w.endswith("y") and len(w) > 1 and w[-2] not in "aeiou":
        stems.add(w[:-1] + "i")
    if re.search(r"[^aeiou][aeiou][bdgklmnprtz]$", w):
        stems.add(w + w[-1])
    for v, q in sorted(neighbors):
        if q == "n" and pos == "v":
            if v.endswith(("er", "or")) and v[:-2] in stems and v not in {
                    "armor", "error", "prayer", "supper", "plier", "footer", "slipper", "poster"}:
                yield v, q, "-" + v[-2:]
            if v.endswith(("ance", "ence")) and v[:-4] in stems:
                yield v, q, "-" + v[-4:]
            if v.endswith("ment") and v[:-4] in stems:
                yield v, q, "-ment"
            if v.endswith("al") and v[:-2] in stems:
                yield v, q, "-al"
        if q == "adj" and pos == "n":
            if v == w + "ly" and v not in {"woolly", "gravelly", "rascally"}:
                yield v, q, "-ly"
            if v.endswith("y") and v[:-1] in stems:
                yield v, q, "-y"
        if q == "adj" and pos == "v" and v.endswith("able") and v[:-4] in stems:
            yield v, q, "-able"


def morphemes(entries):
    words = json.loads(source("wordroot.txt").read_text(encoding="utf-8"))
    zh = dict(rows("morphemes.tsv"))
    if set(zh) != set(words):
        raise ValueError("Missing or unexpected translations in morphemes.tsv")
    direct = defaultdict(set)
    result = {}
    for key, r in words.items():
        meaning = "below, beneath" if key == "infra-" else r["meaning"]
        result[key] = dict(key=key, form=re.sub(r"\d+", "", key), kind=r["class"],
                           origin=r["origin"], def_zh=zh[key], def_en=meaning.strip())
        for example in r["example"]:
            w = re.sub(r"\d+$", "", example.strip().lower())
            if w in entries:
                direct[w].add(key)
    for key, (form, kind, meaning, en) in EXTRA.items():
        result[key] = dict(key=key, form=form, kind=kind, origin="English", def_zh=meaning, def_en=en)
    for key, kind, origin, meaning, en in rows("morpheme_additions.tsv"):
        if key in result:
            raise ValueError(f"Duplicate morpheme: {key}")
        result[key] = dict(key=key, form=key, kind=kind, origin=origin, def_zh=meaning, def_en=en)
    # Fore- is productive in foreword, foretell and related compounds.
    result["fore-"]["kind"] = "prefix"
    direct["fore"].discard("fore-")
    # Retain the historic key for clients. Display both established endings.
    result["-ization"]["form"] = "-ization, -isation"
    result["-latry"]["kind"] = "noun-forming suffix"
    result["-age"]["def_en"] = "an action, process, result, collection or measured quantity"
    # The two -th endings have different meanings and histories. The index
    # numbers disambiguate the keys, not the spelling a learner sees.
    for key in ("-th1", "-th2"):
        result[key]["form"] = "-th"
    for key, group in rows("reviewed_affixes.tsv"):
        if key not in result or result[key]["kind"] in {"root", "stem"}:
            raise ValueError(f"Unknown affix: {key}")
        for w in group.split():
            if w not in entries:
                raise ValueError(f"Missing affix example: {w}")
            direct[w].add(key)
    # The example in the source is the adjective, not a verb in -ate.
    direct["adequate"].discard("-ate1")
    direct["advertise"].discard("-ize, -ise")
    for key, group in rows("reviewed_roots.tsv"):
        if key not in result or result[key]["kind"] != "root":
            raise ValueError(f"Unknown historical root: {key}")
        for w in group.split():
            if w not in entries:
                raise ValueError(f"Missing root example: {w}")
            direct[w].add(key)
    explicit = {}
    for key, meaning, en, examples in rows("stems.tsv"):
        result[key] = dict(key=key, form=key, kind="stem", origin="English", def_zh=meaning, def_en=en)
        for w in examples.split():
            if w in entries:
                direct[w].add(key)
                explicit[w] = key

    def base_key(w, p):
        # "stem" means a vocabulary-learning base, not a claim about etymology.
        if len(w) < 2:
            return
        if w in explicit:
            key = explicit[w]
        else:
            key = "base:" + w + ":" + p
            if key not in result:
                head = next((s for s in entries[w]["senses"] if p in pos_set(s["pos"])
                             and s["status"] != "inflected"
                             and not re.search(r"[a-z]\s*的(?:过去|现在|第三人称|复数|比较级|最高级)", s["def_zh"])), None)
                if not head:
                    return
                definition = clean(head["def_zh"])
                result[key] = dict(key=key, form=w, kind="stem", origin="English",
                                   def_zh=definition, def_en=head["def_en"])
        return key

    compounds = {w for w, _, _ in rows("compounds.tsv")}

    def assign_base(w, p, v):
        if w == v or (v in explicit and v not in compounds):
            return
        key = base_key(w, p)
        if not key:
            return
        direct[v].add(key)
        direct[w].add(key)

    # Prefer a curated head over the reverse direction of a spelling pattern.
    specified = set()
    for group in manual_families():
        w, p = group[0]
        for v, q in group[1:]:
            assign_base(w, p, v)
            specified.add(v)
    for (w, p), (v, _) in reviewed_pairs():
        if v not in specified:
            assign_base(w, p, v)

    # A verified verb-to-noun link, not a spelling guess. The transitive
    # ending must have a corresponding -ize spelling to admit -isation:
    # organise -> organisation qualifies, improvise -> improvisation does not.
    for w, d in entries.items():
        if not w.isalpha() or not w.endswith(("ization", "isation")):
            continue
        verb = w[:-5] + "e"
        if verb[:-3] + "ize" not in entries:
            continue
        if any(r["pos"] == "n" and r["word"] == verb and r["related_pos"] == "v"
               for r in d["family"]):
            direct[w].add("-ization")
            direct[verb].add("-ize, -ise")

    choices = defaultdict(list)
    parents = defaultdict(set)
    for w, d in entries.items():
        by_pos = defaultdict(set)
        for rel in d["family"]:
            by_pos[rel["pos"]].add((rel["word"], rel["related_pos"]))
        for p, neighbors in by_pos.items():
            for v, q, suffix in attested_candidates(w, p, neighbors):
                if (v, q) not in neighbors:
                    continue
                # A modern abbreviation can be shorter than the verb in the
                # same family without being its base (improv < improvisation).
                if (w, v) in {("improv", "improvise"), ("spec", "specify"),
                              ("advert", "advertise"), ("advert", "advertize")}:
                    continue
                if suffix == "post-" and v in {"postcard", "postcode", "postmark", "postpaid", "postwoman"}:
                    continue  # Postal services, not the temporal prefix.
                key = affix_id(suffix, p, q, v)
                if key in result and not (suffix == "-ship" and w in {
                        "air", "battle", "flag", "gun", "light", "space", "steam", "troop", "war"}):
                    direct[v].add(key)
                    if len(w) < len(v) or (len(w) == len(v) and p == "adj" and q == "adv"):
                        parents[v].add((w, p, q, suffix))
                if v in specified or len(w) > len(v) or (len(w) == len(v) and (p, q) != ("adj", "adv")):
                    continue
                # Prefer a non-derived base with a compatible part of speech,
                # e.g. teach (v) -> teacher (n), instead of a coincident noun.
                score = (d["tag"] in ("derived", "form"), {"v": 0, "adj": 1, "n": 2, "adv": 3}[p],
                         len(w), w, p)
                choices[v].append(score)
    for v, items in choices.items():
        *_, w, p = min(items)
        assign_base(w, p, v)

    # The family graph is symmetric. The learning-base graph has a direction.
    # Keep alternate spellings as peers and resolve ambiguous POS explicitly.
    for a, b in (("analyse", "analyze"), ("analyze", "analyse")):
        direct[a].discard("base:" + b + ":v")
    for head, children in rows("primary_bases.tsv"):
        parent, pos = head.rsplit(":", 1)
        for child in children.split():
            if not any(r["word"] == child and r["pos"] == pos for r in entries[parent]["family"]):
                raise ValueError(f"Not a typed family pair: {head} -> {child}")
            for a, b in ((parent, child), (child, parent)):
                direct[a] = {k for k in direct[a] if not k.startswith("base:" + b + ":")}
            assign_base(parent, pos, child)

    # A head may have n and v senses and be a base for two families. For each
    # display spelling prefer the matching lemma POS, then the verb. Keep the
    # shorter base if the word is a derivative and also has its own derivatives.
    def prefer_specific(via):
        # Two different routes can analyze the very same ending.
        for longer, shorter in (
                ("-ation", "-ion"), ("-ization", "-ation"),
                ("-ician", "-an, -ian, -ean"), ("-ics", "-ic"), ("-ical", "-ics"),
                ("-al2, -ial, -ual", "-al1"),
                ("-ator", "-er, -or, -ar2"), ("-ical", "-ic"),
                ("-ical", "-al2, -ial, -ual"), ("-ance, -ence, -ency, -ancy", "-cy"),
                ("-ability, -ibility, -bility, -ubility", "-ty, -ity, -uity, -eity"),
                ("-faction, -ification, -efaction", "-fy, -ify, -efy"),
                ("-ably, -ibly", "-ly1"), ("-ly2", "-ly1")):
            if longer in via:
                via.pop(shorter, None)

    def fits_pos(key, pos):
        kind = result[key]["kind"]
        return not ((kind == "adverb-forming suffix" and pos != "adv") or
                    (kind == "verb-forming suffix" and pos != "v"))

    inherited = {}
    for w, d in entries.items():
        via = {k: w for k in direct.get(w, ())}
        for r in d["family"]:
            base = r["word"]
            if not w.startswith(base[:3]) and not w.endswith(base):
                continue
            if not any(result[k]["form"] == base and result[k]["kind"] == "stem" for k in via):
                continue
            for k in sorted(direct.get(base, ())):
                if result[k]["kind"] == "root" and inherits(base, k, r["related_pos"]):
                    via.setdefault(k, base)
        for prefix in ("un", "in", "im", "il", "ir", "mis", "dis"):
            if w.startswith(prefix) and any(r["word"] == w[len(prefix):] for r in d["family"]):
                k = affix_id(prefix + "-", "adj", "adj", w)
                if k in result and "un-2" not in via:
                    via[k] = w
        prefer_specific(via)
        if any(result[k]["kind"] == "stem" and result[k]["form"] != w for k in via):
            via = {k: via[k] for k in via if result[k]["kind"] != "stem" or result[k]["form"] != w}
        inherited[w] = via
    # A spelling can have multiple layers, e.g. care -> careful -> carefully.
    # Keep a path via a direct family member. Never copy the parent's POS or
    # stem into the child. An intact parent can retain its suffix, while a
    # replacement ending such as -ent -> -ence must not keep both endings.
    for w in sorted(parents, key=lambda x: (len(x), x)):
        via = inherited[w]
        for parent, p, q, suffix in sorted(parents[w], key=lambda x: (-len(x[0]), x)):
            intact = (w.startswith(parent) or (suffix.endswith("-") and w.endswith(parent)) or
                      (parent.endswith("y") and w.startswith(parent[:-1] + "i")))
            # Preserve the full recorded suffix when a verified adjective in
            # -able/-ible changes its ending. The letters alone are insufficient
            # (stable -> stably keeps the ordinary adverb ending).
            if (p == "adj" and parent.endswith(("able", "ible"))
                    and ALIASES["-able"] in inherited[parent]):
                if q == "adv" and w == parent[:-1] + "y":
                    via["-ably, -ibly"] = parent
                elif q == "n" and w == parent[:-2] + "ility":
                    via["-ability, -ibility, -bility, -ubility"] = parent
            for k in sorted(inherited[parent]):
                kind = result[k]["kind"]
                if kind == "stem" or k in via or not fits_pos(k, p) or not inherits(parent, k, p):
                    continue
                if kind.endswith("suffix") and not intact:
                    continue
                if kind == "prefix" and k in {"un-1", "un-2"} and {"un-1", "un-2"} & via.keys():
                    continue
                via[k] = parent
        prefer_specific(via)
    phrases = {w for w, _ in rows("verb_phrases.tsv")}
    for phrase in sorted(phrases):
        key = base_key(phrase.split()[0], "v")
        if key:
            inherited[phrase][key] = phrase
    for w, d in entries.items():
        by_key = inherited[w].copy()
        preferred = {r["word"] + ":" + r["pos"] for r in d["lemmas"]}
        # Cleaner is the comparative of clean (adj) and an agent of clean (v).
        # Preserve a separately evidenced lexical base for these homographs.
        lemmas = {r["word"] for r in d["lemmas"]}
        preferred.update(r["word"] + ":" + r["related_pos"] for r in d["family"] if r["word"] in lemmas)
        for lemma in d["lemmas"]:
            parent, pos = lemma["word"], lemma["pos"]
            parent_info = inherited[parent]
            for k, v in parent_info.items():
                # Suppletive degrees change the whole word, including any
                # derivational suffix of the original (badly -> worse).
                if (set(lemma["codes"]) & {"r", "t"} and parent[:2] != w[:2] and
                        " " not in w and result[k]["kind"] != "stem"):
                    continue
                if fits_pos(k, pos) and inherits(parent, k, pos, inflection=True):
                    by_key.setdefault(k, v)
            if pos not in {"n", "v", "adj", "adv"}:
                continue
            # Some words are their own past tense or have a second derivation.
            # Prefer the exact POS even when a second family provided a stem.
            if any(k.startswith("base:") and result[k]["form"] == parent for k in by_key):
                key = base_key(parent, pos)
                if key:
                    by_key.setdefault(key, parent)
            if w == parent:
                continue
            # A regular plural or an irregular verb can have a perfectly clear
            # base without an attested historical root or derivational family.
            # Do not put an extra self-referential stem on the base entry.
            if not any(result[k]["kind"] == "stem" for k in parent_info):
                head = parent.split()[0] if parent in phrases else parent
                key = base_key(head, pos)
                if key:
                    by_key.setdefault(key, parent)
        prefer_specific(by_key)
        if any(result[k]["kind"] == "stem" and result[k]["form"] != w for k in by_key):
            by_key = {k: via for k, via in by_key.items() if result[k]["kind"] != "stem" or result[k]["form"] != w}
        seen = set()
        selected = []
        for k in sorted(by_key, key=lambda k: (k.removeprefix("base:") not in preferred, not k.endswith(":v"), k)):
            item = result[k]
            if item["kind"] == "stem":
                # A single spelling may be both a plural and a verb form.
                # Show both corresponding stems, for example dies (n, v).
                if item["form"] in seen and k.removeprefix("base:") not in preferred:
                    continue
                seen.add(item["form"])
            selected.append(dict(**item, via=by_key[k]))
        d["morphemes"] = selected
    used = {r["key"] for d in entries.values() for r in d["morphemes"]}
    result = {k: v for k, v in result.items() if not k.startswith("base:") or k in used}
    return result
