"""Pinned dictionary inputs, cleaned lexical senses and inflection evidence."""
import csv
import gzip
import re
import zipfile
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
DATA = ROOT / "data"
ECDICT = "https://raw.githubusercontent.com/skywind3000/ECDICT/39cfb9672c0906b63569e0453c2e6abfb9ab182a/"
WHEEL = "lemminflect-0.2.4-py3-none-any.whl"
SOURCES = {
    "cmudict.dict": ("https://raw.githubusercontent.com/cmusphinx/cmudict/74790861f652b15e4ac49015a90074ad62a27690/cmudict.dict",
                    "81917843c7f44ce2b094ac63873c2c7a4cf802040792c455ba3ca406891c3d22"),
    "scowl.txt": ("https://raw.githubusercontent.com/en-wl/wordlist-diff/fb126c0b3666c73ee6e2e76a0302c3725cca0ac7/scowl.txt",
                  "3eb95041753bd9caf6ee73f0d1f7e08c6b8e16371ec497886ae588d3d6ce0cd3"),
    "ecdict.csv": (ECDICT + "ecdict.csv", "d1ecbdf9ee2b920afb6f430ca6b6bb9f559588cf0dff86e04bd255f9390843cc"),
    "wordroot.txt": (ECDICT + "wordroot.txt", "4b400dc5980e4a362fa12c7a49b326bb621c4e6bebd5f37146fbdcbe9db6bb6e"),
    WHEEL: ("https://files.pythonhosted.org/packages/20/17/964b84ed61601bc9b3e8fdf76d0d3ff81af850e5ab3f2cf6d520f754c555/" + WHEEL,
            "d307475e294b235331aa22067f7de4fd3af2764ccc2db6abd81d5e5b0f39f31a"),
}
EXAMS = set("xx zk gk cet4 cet6 ielts toefl".split())
SPELLING_FIXES = {"jewelery": "jewelry", "behavious": "behaviour", "eletricity": "electricity",
                  "lowa": "iowa", "reservior": "reservoir", "relinguish": "relinquish"}
SIMPLE = re.compile(r"[a-z]+(?:[-'][a-z]+)*")
HAN = re.compile("[一-龥]")
MORPH = re.compile("过去式|过去时|第三人称|分词|复数|单数|比较级|最高级|动名词|ing形式")
POS = {"a": "adj", "ad": "adv", "pl": "n", "vi": "v", "vt": "v", "vt.vi": "v",
       "vi.vt": "v", "interj": "int", "interjection": "int", "modal verb": "aux",
       "indefinite article": "art", "rise": "v", "除": "prep"}
PART = re.compile(r"^(n|pl|v[ti]?|vt\.vi|vi\.vt|a|adj|adv|pron|prep|art|conj|aux|abbr|int|interj|num)\.\s*(.*)$")
KIND = {"3": "第三人称单数", "i": "现在分词或动名词", "p": "过去式", "d": "过去分词",
        "s": "复数", "r": "比较级", "t": "最高级", "am": "第一人称单数现在式", "are": "第二人称或复数现在式",
        "obj": "宾格", "det": "形容词性物主代词", "poss": "名词性物主代词", "refl": "反身代词", "gen": "所有格"}
CODES = {"v": "pdi3", "n": "s", "adj": "rt", "adv": "rt", "aux": "p"}
NO_PLURAL = set("""
ai dy kg mm me awe
    rich poor needy unemployed homeless disadvantaged injured deaf inevitable
static statics forensics aquatics diagnostics classics
arming belting brewing budding bundling flooring lending loaning toweling towelling veiling
advice information furniture equipment homework luggage baggage progress news knowledge
weather traffic music money research bread rice meat beef pork milk air water clothing
scenery evidence sunshine sunlight rubbish garbage fun luck health wealth happiness
kindness fitness goodness darkness sadness poverty safety childhood adulthood youth
understanding patience honesty beauty courage intelligence freedom importance confidence
english chinese japanese french spanish german italian russian korean arabic
math maths mathematics physics economics politics history geography biology chemistry
technology electricity education assistance permission access software hardware
machinery jewelry jewellery behavior behaviour transportation transport feedback
staff police cattle children men women teeth feet mice geese sheep deer fish
salmon aircraft means bacteria species series data criteria millennia media phenomena
alumni fungi linguistics athletics statistics admiration anger glue misinformation
entertainment employment poverty pollution vocabulary grammar leisure enjoyment
electricity traffic scenery news agriculture manufacturing cooperation
trousers pants jeans shorts scissors glasses clothes stairs surroundings belongings
riches tights furnishings demographics peasantry multimedia bourgeoisie unease
collecting monitoring tracking scoring teasing goings droppings pickings stylistics
alps midlands functioning impassability sports skincare brainstorming footwear daycare
broking robotics pragmatics telecoms specs diabetes groundwork footwork goalkeeping
wastewater hindsight humankind weaponry silverware woodwork clockwork biomass
streaming cyberbullying orthodontics macroeconomics microeconomics dialectics
genomics epidemiology hepatitis diarrhoea diarrhea apartheid ethanol sherry mahogany
satin lavender parsley metaphysics pornography unison infantry sperm
bile anaemia anemia genitalia platinum margarine cinnamon glee graffiti photonics
united states america china india australia canada england britain europe asia africa
""".split())
COUNTABLE_NESS = set("business illness weakness sickness witness eyewitness harness wilderness likeness highness".split())
# The same spellings can have other senses. These paradigms apply to the
# specified part of speech only. Separate rows preserve both kinds of "lie".
OVERRIDES = {
    ("run", "v"): {"3": "runs", "i": "running", "p": "ran", "d": "run"},
    ("bid", "v"): {"3": "bids", "i": "bidding", "p": "bid bade", "d": "bid bidden"},
    ("mow", "v"): {"3": "mows", "i": "mowing", "p": "mowed", "d": "mowed mown"},
    ("pay", "v"): {"3": "pays", "i": "paying", "p": "paid", "d": "paid"},
    ("stay", "v"): {"3": "stays", "i": "staying", "p": "stayed", "d": "stayed"},
    ("tear", "v"): {"3": "tears", "i": "tearing", "p": "tore", "d": "torn"},
    ("torpedo", "v"): {"3": "torpedoes", "i": "torpedoing", "p": "torpedoed", "d": "torpedoed"},
    ("handwrite", "v"): {"3": "handwrites", "i": "handwriting", "p": "handwrote", "d": "handwritten"},
    ("outgas", "v"): {"3": "outgasses", "i": "outgassing", "p": "outgassed", "d": "outgassed"},
    ("text", "v"): {"3": "texts", "i": "texting", "p": "texted", "d": "texted"},
    ("beware", "v"): {},
    ("passerby", "n"): {"s": "passersby"},
    ("apparatus", "n"): {"s": "apparatuses"},
    ("spoonful", "n"): {"s": "spoonfuls"},
    ("fee", "v"): {"p": "fee'd", "d": "fee'd", "i": "feeing", "3": "fees"},
    ("chilli", "n"): {"s": "chillies"},
    ("chili", "n"): {"s": "chilies chilis"},
    ("chile", "n"): {"s": "chiles"},
    ("passer-by", "n"): {"s": "passers-by"},
    ("ok", "v"): {"3": "oks", "i": "okaying", "p": "okayed", "d": "okayed"},
    ("tread", "v"): {"3": "treads", "i": "treading", "p": "trod", "d": "trodden trod"},
    ("forbid", "v"): {"3": "forbids", "i": "forbidding", "p": "forbade forbad", "d": "forbidden"},
    ("grind", "v"): {"3": "grinds", "i": "grinding", "p": "ground", "d": "ground"},
    ("overgrow", "v"): {"3": "overgrows", "i": "overgrowing", "p": "overgrew", "d": "overgrown"},
    ("offset", "v"): {"3": "offsets", "i": "offsetting", "p": "offset", "d": "offset"},
    ("typewrite", "v"): {"3": "typewrites", "i": "typewriting", "p": "typewrote", "d": "typewritten"},
    ("smite", "v"): {"3": "smites", "i": "smiting", "p": "smote", "d": "smitten"},
    ("ski", "v"): {"3": "skis", "i": "skiing", "p": "skied", "d": "skied"},
    ("plead", "v"): {"3": "pleads", "i": "pleading", "p": "pleaded pled", "d": "pleaded pled"},
    ("sneak", "v"): {"3": "sneaks", "i": "sneaking", "p": "sneaked snuck", "d": "sneaked snuck"},
    ("slay", "v"): {"3": "slays", "i": "slaying", "p": "slew", "d": "slain"},
    ("ring", "v"): {"3": "rings", "i": "ringing", "p": "rang ringed", "d": "rung ringed"},
    ("cost", "v"): {"3": "costs", "i": "costing", "p": "cost costed", "d": "cost costed"},
    ("bacterium", "n"): {"s": "bacteria"}, ("criterion", "n"): {"s": "criteria"},
    ("phenomenon", "n"): {"s": "phenomena"}, ("datum", "n"): {"s": "data"},
    ("fungus", "n"): {"s": "fungi funguses"}, ("stamen", "n"): {"s": "stamens"},
    ("leaf", "n"): {"s": "leaves"}, ("roof", "n"): {"s": "roofs"},
    **{(w, "n"): {"s": w} for w in ("salmon", "aircraft", "means", "species", "series", "moose", "trout", "offspring", "spacecraft")},
    **{(w, "v"): {"p": w + " " + w + "ed", "d": w + " " + w + "ed", "3": w + "s", "i": w + "ing"}
       for w in ("broadcast", "forecast", "rebroadcast")},
    ("be", "v"): {"3": "is", "i": "being", "p": "was were", "d": "been", "am": "am", "are": "are"},
    ("be", "aux"): {"3": "is", "i": "being", "p": "was were", "d": "been", "am": "am", "are": "are"},
    ("have", "v"): {"3": "has", "i": "having", "p": "had", "d": "had"},
    ("have", "aux"): {"3": "has", "i": "having", "p": "had", "d": "had"},
    ("do", "v"): {"3": "does", "i": "doing", "p": "did", "d": "done"},
    ("do", "aux"): {"3": "does", "p": "did"},
    ("lie", "v"): {"3": "lies", "i": "lying", "p": "lay lied", "d": "lain lied"},
    ("lay", "v"): {"3": "lays", "i": "laying", "p": "laid", "d": "laid"},
    ("bear", "v"): {"3": "bears", "i": "bearing", "p": "bore", "d": "borne born"},
    ("fly", "v"): {"3": "flies", "i": "flying", "p": "flew", "d": "flown"},
    ("hang", "v"): {"3": "hangs", "i": "hanging", "p": "hung hanged", "d": "hung hanged"},
    ("can", "v"): {"3": "cans", "i": "canning", "p": "canned", "d": "canned"},
    ("can", "aux"): {"p": "could"}, ("may", "aux"): {"p": "might"}, ("must", "aux"): {"p": "must"},
    ("shall", "aux"): {"p": "should"}, ("will", "aux"): {"p": "would"},
    ("person", "n"): {"s": "people persons"}, ("child", "n"): {"s": "children"},
    ("millennium", "n"): {"s": "millennia millenniums"}, ("paparazzo", "n"): {"s": "paparazzi"},
    ("telework", "v"): {"p": "teleworked", "d": "teleworked", "i": "teleworking", "3": "teleworks"},
    ("fund-raise", "v"): {"p": "fund-raised", "d": "fund-raised", "i": "fund-raising", "3": "fund-raises"},
    ("mouse", "n"): {"s": "mice mouses"}, ("ox", "n"): {"s": "oxen"},
    ("fish", "n"): {"s": "fish fishes"}, ("sheep", "n"): {"s": "sheep"},
    ("deer", "n"): {"s": "deer"}, ("index", "n"): {"s": "indexes indices"},
    ("formula", "n"): {"s": "formulas formulae"}, ("medium", "n"): {"s": "media mediums"},
    ("good", "adj"): {"r": "better", "t": "best"}, ("well", "adv"): {"r": "better", "t": "best"},
    ("ill", "adj"): {"r": "worse", "t": "worst"},
    ("well", "adj"): {"r": "better", "t": "best"}, ("bad", "adj"): {"r": "worse", "t": "worst"},
    ("badly", "adv"): {"r": "worse", "t": "worst"}, ("little", "adj"): {"r": "less littler", "t": "least littlest"},
    ("many", "adj"): {"r": "more", "t": "most"}, ("much", "adj"): {"r": "more", "t": "most"},
    ("much", "adv"): {"r": "more", "t": "most"}, ("old", "adj"): {"r": "older elder", "t": "oldest eldest"},
    ("far", "adv"): {"r": "farther further", "t": "farthest furthest"},
    ("far", "adj"): {"r": "farther further", "t": "farthest furthest"},
}
FORM_GLOSSES = {
    ("ring", "ringed"): "围绕，包围；给…戴环（或圈）",
    ("ring", "rang"): "响，鸣；使响；打电话", ("ring", "rung"): "响，鸣；使响；打电话",
    ("cost", "costed"): "估算…的成本", ("bid", "bade"): "吩咐；向…致意",
    ("ill", "worse"): "病得更重的", ("ill", "worst"): "病得最重的",
    ("lie", "lay"): "躺；平放；位于，在于", ("lie", "lain"): "躺；平放；位于，在于",
    ("lie", "lied"): "说谎", ("lie", "lying"): "躺；位于；说谎", ("lie", "lies"): "躺；位于；说谎",
    ("bear", "born"): "出生", ("bear", "borne"): "承受；承担；携带；生育",
    ("hang", "hung"): "悬挂；垂下", ("hang", "hanged"): "被处以绞刑；绞死",
    ("person", "people"): "人，人们", ("mouse", "mouses"): "计算机鼠标",
    ("be", "was"): "是；处于；存在（用于第一、第三人称单数）",
    ("be", "were"): "是；处于；存在（用于第二人称、复数或虚拟语气）",
    ("old", "elder"): "年长的（尤指家人）", ("old", "eldest"): "最年长的（尤指家人）",
    ("little", "less"): "较少的", ("little", "least"): "最少的",
    ("can", "could"): "能，能够；可以", ("may", "might"): "可能；可以",
    ("will", "would"): "将，会；愿意", ("shall", "should"): "应该；将会",
}
FORM_GLOSSES = {
    (w, "n" if w in ("person", "mouse") else "aux" if w in ("can", "may", "will", "shall")
     else "adj" if w in ("old", "little", "ill") else "v", v): zh
    for (w, v), zh in FORM_GLOSSES.items()
}
DEGREE = {("good", "adj"): "好的", ("well", "adv"): "好地", ("well", "adj"): "健康的",
          ("few", "adj"): "少的（修饰可数名词）", ("likely", "adj"): "有可能的",
          ("wee", "adj"): "小的", ("early", "adv"): "早", ("late", "adv"): "晚",
          ("bloody", "adj"): "血腥的", ("thin", "adj"): "薄的，瘦的",
          ("light", "adj"): "轻的，颜色浅的", ("cheap", "adj"): "便宜的",
          ("hot", "adj"): "热的", ("cool", "adj"): "凉爽的", ("poor", "adj"): "贫穷的，差的",
          ("close", "adv"): "近", ("deep", "adv"): "深", ("near", "adv"): "近",
          ("small", "adj"): "小的", ("large", "adj"): "大的", ("able", "adj"): "有能力的",
          ("nice", "adj"): "好的，令人愉快的", ("fast", "adv"): "快", ("hard", "adv"): "努力地",
          ("bad", "adj"): "差的", ("badly", "adv"): "差地", ("much", "adj"): "多的",
          ("many", "adj"): "多的", ("much", "adv"): "多", ("little", "adj"): "小的",
          ("far", "adv"): "远", ("far", "adj"): "远的", ("old", "adj"): "老的，年长的"}


def source(name):
    url, digest = SOURCES[name]
    CACHE.mkdir(exist_ok=True)
    path = CACHE / name
    if not path.exists():
        with urlopen(url, timeout=180) as stream:
            path.write_bytes(stream.read())
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Wrong source checksum for {path}")
    return path


def rows(name, header=True):
    with (DATA / name).open(encoding="utf-8-sig") as f:
        if header:
            next(f)
        for line in f:
            if line.strip() and not line.startswith("#"):
                yield line.rstrip("\r\n").split("\t")


# A headword's first dictionary gloss need not be the gradable sense.
for word, pos, gloss in rows("graded.tsv"):
    DEGREE[word, pos] = gloss
for lemma, third, present, past, participle in rows("paradigms.tsv"):
    OVERRIDES[lemma, "v"] = {"3": third, "i": present, "p": past, "d": participle}
for lemma, plural, gloss in rows("plurals.tsv"):
    OVERRIDES[lemma, "n"] = {"s": plural}
    for form in ([plural] if " " in lemma else plural.split()):
        FORM_GLOSSES[lemma, "n", form] = gloss
for lemma, pos, gloss in rows("comparisons.tsv"):
    FORM_GLOSSES[lemma, pos, "more " + lemma] = "更" + gloss
    FORM_GLOSSES[lemma, pos, "most " + lemma] = "最" + gloss
FORM_GLOSSES.update({
    ("hard", "adj", "harder"): "更困难的，更坚硬的；更艰苦的",
    ("hard", "adj", "hardest"): "最困难的，最坚硬的；最艰苦的",
    ("soon", "adv", "sooner"): "更早，较快；（would sooner）宁愿",
    ("soon", "adv", "soonest"): "最早，最快",
    ("badly", "adv", "worse"): "更糟，更严重",
    ("badly", "adv", "worst"): "最糟，最严重",
    ("mere", "adj", "merer"): "（罕用）更微不足道的，更纯粹的",
    ("mere", "adj", "merest"): "最微小的，最轻微的；仅仅的",
    ("catering", "n", "caterings"): "（罕用）多次宴席承办，多项餐饮服务",
    ("sledding", "n", "sleddings"): "（罕用）多次乘雪橇的活动",
    ("die", "n", "dice"): "骰子",
    ("die", "n", "dies"): "冲模，铸模",
    ("medium", "n", "mediums"): "通灵者；（艺术创作的）材料、手段",
    ("medium", "n", "media"): "媒介，介质，表现手段",
    ("datum", "n", "data"): "各项数据，资料",
    ("remain", "n", "remains"): "残余，遗迹，遗骸",
    ("physic", "n", "physics"): "（旧用法）药物，泻药",
    ("wind", "v", "wound"): "蜿蜒；缠绕，卷起；给…上发条（读 /waʊnd/）",
    ("wind", "v", "winded"): "使喘不过气，使气喘吁吁",
    ("wind", "v", "winding"): "蜿蜒；缠绕，卷起；给…上发条；使喘不过气",
    ("wind", "v", "winds"): "蜿蜒；缠绕，卷起；给…上发条；使喘不过气",
    ("wind", "n", "winds"): "风，气流；风向，趋势",
    ("relay", "v", "relaid"): "重新铺设，重新安放",
    ("relay", "v", "relayed"): "传达，转述；转播，转发",
    ("shine", "v", "shined"): "擦亮，磨光；把光照向",
    ("shine", "v", "shone"): "发光，照耀；显露，出众",
    ("lead", "n", "leads"): "线索；主要角色；导线；（牵动物的）绳子",
    ("live", "v", "lives"): "生活，居住；活着，生存；经历，度过（读 /lɪvz/）",
    ("life", "n", "lives"): "生命，人生；生活，生平（读 /laɪvz/）",
    ("dive", "v", "dove"): "（尤美）潜水；跳水；俯冲；急剧下降（美音 /doʊv/）",
    ("brother", "n", "brethren"): "（正式或旧用法）同道，教友，弟兄们",
    ("madam", "n", "mesdames"): "（正式称呼）女士们，夫人们",
    ("chile", "n", "chiles"): "辣椒（chile 的一种用法，与国名 Chile 区分）",
    ("mouse", "n", "mice"): "老鼠，小鼠；计算机鼠标",
    ("mouse", "n", "mouses"): "计算机鼠标",
    ("fish", "n", "fishes"): "多种鱼，不同种类的鱼",
    ("recently", "adv", "more recently"): "在更近的时候，近来",
    ("recently", "adv", "most recently"): "最近一次，最近",
    ("often", "adv", "more often"): "更常，更频繁地",
    ("often", "adv", "most often"): "最常，最频繁地",
    ("commonly", "adv", "more commonly"): "更常见，更普遍地",
    ("commonly", "adv", "most commonly"): "最常见，最普遍地",
})


def load_ecdict(needed):
    lex = {}
    tags = defaultdict(set)
    with source("ecdict.csv").open(encoding="utf-8", newline="") as f:
        next(f)
        for word, phon, en, zh, _, _, _, tag, _, _, exchange, *_ in csv.reader(f):
            w = word.lower()
            if not SIMPLE.fullmatch(w) and w not in needed and not tag:
                continue
            if tag and w != "cance":
                levels = EXAMS.intersection(tag.split())
                if levels:
                    tags[SPELLING_FIXES.get(w, w)].update(levels)
            if not zh or (w not in needed and not tag and not w.isalpha()):
                continue
            if word != w and w not in needed and not tag:
                continue
            lex[w] = (phon, zh, en, exchange)
    return lex, tags


def esdb():
    """Read common US/UK spellings. Ignore rare spellings, possessives and placeholders."""
    groups = defaultdict(lambda: defaultdict(set))
    row = re.compile(r": ([a-z]+(?:-[a-z]+)*) <(v|n|n_v)>(?: \{[^}]+\})?: (.*)")
    branch = re.compile(r"(?:^| )[ABZCD_](?:=|$| )")

    def variants(field):
        for item in field.strip("()").split(" | "):
            label, _, v = item.rpartition(": ")
            v = v.replace("†", "")
            if (not label or branch.search(label)) and "'" not in v and SIMPLE.fullmatch(v):
                yield v

    with source("scowl.txt").open(encoding="utf-8") as f:
        for line in f:
            if not line[:2].isdigit() or int(line[:2]) > 70:
                continue
            match = row.search(line.partition(" #")[0])
            if not match:
                continue
            w, part, fields = match.groups()
            values = [set(variants(field)) for field in fields.split(", ")]
            if part == "n":
                if values[0] - {w}:
                    groups[w, "n"]["s"].update(values[0] - {w})
            elif len(values) >= 3:
                keys = "pdi3" if len(values) >= 4 and any(v.endswith("ing") for v in values[2]) else "pi3"
                for code, forms_ in zip(keys, values):
                    if not forms_:
                        continue
                    groups[w, "v"][code].update(forms_)
                    if code == "p" and keys == "pi3":
                        groups[w, "v"]["d"].update(forms_)
                    if part == "n_v" and code == "3":
                        groups[w, "n"]["s"].update(forms_ - {w})
    return groups


def morphology():
    """Read dictionary rows only. Never predict made-up words with an OOV model."""
    evidence = defaultdict(lambda: defaultdict(set))
    with zipfile.ZipFile(source(WHEEL)) as z:
        text = gzip.decompress(z.read("lemminflect/resources/infl_lu.csv.gz")).decode()
    for line in text.splitlines():
        w, part, *groups = line.split(",")
        if not SIMPLE.fullmatch(w):
            continue
        pos = {"verb": "v", "noun": "n"}.get(part, part)
        if pos not in CODES:
            continue
        for code, values in zip(CODES[pos], groups):
            if code == "d" and not values:
                values = groups[0]
            for v in values.split("/"):
                if SIMPLE.fullmatch(v) and (w != v or pos == "v"):
                    evidence[w, pos][code].add(v)
                    if code == "p" and v.endswith("ed"):
                        evidence[w, pos]["d"].add(v)
    # Prefer the explicitly listed spelling where a second source over-regularizes
    # doubling (control, mimic), irregular pasts (resit), or UK/US variants.
    prefer_esdb = set("""
        appal control corral disorientate distil distill enrol enthral forego forgo fulfil
        fulfill instal install instil instill kidnap mimic outcrop overcast pal program resit tar
    """.split())
    for (w, pos), groups in esdb().items():
        if pos == "n" and (w in NO_PLURAL or (w.endswith("ness") and w not in COUNTABLE_NESS)):
            continue
        for code, values in groups.items():
            if not evidence[w, pos].get(code) or (pos == "v" and w in prefer_esdb):
                evidence[w, pos][code] = values
            if pos == "n":
                evidence[w, pos]["plurals"] = values
    for key, values in OVERRIDES.items():
        evidence[key] = {k: {v} if " " in key[0] else set(v.split()) for k, v in values.items()}
    return evidence


# These short subject labels come from several legacy dictionaries. Preserve
# the domain, including adjacent tags, in a form a learner can read.
SUBJECTS = {
    "化": "化学", "物": "物理", "数": "数学", "动": "动物", "植": "植物", "生": "生物",
    "地": "地学", "解": "解剖", "矿": "矿物", "天": "天文", "昆": "昆虫", "古生": "古生物",
    "语": "语言学", "微": "微生物", "生化": "生物化学", "摄": "摄影", "军": "军事",
    "建": "建筑", "音": "音乐", "脊椎": "脊椎动物", "体": "体育", "宗": "宗教",
    "热": "热学", "医": "医学", "地物": "地球物理",
}


def readable_labels(zh):
    if not zh.startswith("["):
        return zh
    match = re.match(r"(?:\[[一-龥]+\]\s*)+", zh)
    if not match:
        return zh
    topics = re.findall(r"\[([一-龥]+)\]", match[0])
    label = "、".join(SUBJECTS.get(x, x) for x in topics)
    return "（" + label + "）" + zh[match.end():]


def clean(zh):
    zh = zh.strip(' \t";；,，')
    zh = re.sub(r"^\[[a-zA-Z ,/-]+\]\s*|\[\s*过去式 .+\]$", "", zh)
    zh = re.sub(r"(^|；)v[ti]?\.\s*", r"\1", zh)
    zh = re.sub(r"[，,]\s*", "，", zh)
    zh = re.sub(r"[；;]\s*", "；", zh)
    return zh.replace("...", "…").strip(' \t";；,，')


def meanings(lex, w):
    _, zh, en, _ = lex.get(w, ("", "", "", ""))
    parts = {}
    for item in zh.replace("\\r", "").split("\\n"):
        m = PART.fullmatch(item.strip())
        if not m:
            continue
        raw, meaning = m.groups()
        pos = POS.get(raw, raw)
        meaning = clean(meaning)
        if not HAN.search(meaning) or MORPH.search(meaning) or re.search(r"的(?:变形|[名动副]词形式)", meaning) or any(
            bad in meaning for bad in ("人名", "男子名", "女子名", "地名]", "姓氏）", "服务器", "DOS", "指令系统", "计]", "=系", "主英>", "主美>", "同义词")
        ):
            continue
        if re.match(r"^(?:[（(][a-zA-Z-]+[）)]|[a-zA-Z]+的)", meaning) or re.search(r"[=＝]|<br|<废>|& adv\.|<罕>", meaning):
            continue
        meaning = re.sub("<([^<>]+)>", r"〔\1〕", meaning)
        if pos not in parts:
            parts[pos] = meaning
        elif meaning not in parts[pos]:
            parts[pos] += "；" + meaning
    english = {}
    for item in en.split("\\n"):
        m = re.match(r"^([navrs])\.?\s+([a-zA-Z].+)", item.strip())
        if m:
            pos = {"s": "adj", "a": "adj", "r": "adv"}.get(m[1], m[1])
            english.setdefault(pos, m[2].strip())
    return parts, english


def exchanges(lex, w):
    if w not in lex:
        return {}
    return dict(a.split(":", 1) for a in lex[w][3].split("/") if ":" in a)


def forms(w, pos, lex, evidence):
    key = (w, pos)
    if key in OVERRIDES:
        for code, variants in evidence[key].items():
            for v in sorted(variants):
                yield code, v
        return
    if len(w) < 2 or not SIMPLE.fullmatch(w):
        return
    if pos == "aux" or (pos == "n" and w in NO_PLURAL):
        return
    ex = exchanges(lex, w)
    facts = evidence.get(key, {})
    if pos == "adv" and w not in "fast hard early late soon near far close long high deep wide low loud quick slow".split():
        return
    if pos in ("adj", "adv") and (w in {"wrong", "less", "downtown", "palatial", "flakey", "boney",
                                 "gluey", "homey", "mousey", "nosey", "modern", "distinct", "rapid",
                                 "golden", "void", "loyal", "civil", "tranquil", "prone", "exact"} or
                                 (not facts and not (ex.get("r") and ex.get("t")))):
        return
    for code in CODES[pos]:
        candidates = set(facts.get(code, ()))
        if code == "d" and not candidates and ex.get("p", "").endswith("ed"):
            candidates.add(ex["p"])
        if ex.get(code) and not candidates and (ex.get("0", w) == w or key in evidence):
            v = ex[code]
            if SIMPLE.fullmatch(v) and (pos == "v" or v in lex):
                candidates.add(v)
        for v in sorted(candidates):
            if "-" in v and "-" not in w:
                continue
            if v in {"occured", "occuring", "refered", "refering", "targetted", "targetting",
                     "envelopped", "envelopping", "redevelopped", "redevelopping", "chidded"}:
                continue
            if (w, v) in {("excretion", "excreta"), ("zirconium", "zirconia"), ("camera", "camerae"),
                          ("diva", "dive"), ("colon", "cola")}:
                continue
            if pos == "n" and (v == w or (w.endswith("ness") and w not in COUNTABLE_NESS) or (
                    v not in lex and ex.get("s") != v and v not in facts.get("plurals", ()))):
                continue
            if pos in ("adj", "adv") and (v == w or (not facts and v not in lex) or len(v) > 14):
                continue
            if pos == "v" and v == w and code not in "pd":
                continue
            yield code, v
