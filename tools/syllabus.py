"""Rebuild data/syllabus.tsv from the fixed edition documented in data/SYLLABUS.md."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "syllabus"
REV = "731240a848dca14e2cf17510f384312b788863c1"
BASE = f"https://raw.githubusercontent.com/KyleBing/english-vocabulary/{REV}/"
TAGS = "xx zk gk cet4 cet6 ielts toefl".split()
BOOKS = {
    "乱序-六级": ("cet6", "54ae38a6a59aaeba87b132fffb94c9a5dc61f99e76e3b35d7c15348220512c6e"),
    "乱序-初中": ("zk", "e87bb54fcbaec83c80f2e4262b69112b1c38c32bdb34c7b8f0f4a559da7f42d1"),
    "乱序-四级": ("cet4", "8514cd361a02f12093ed5cb814c214969ce8d70940344f9f2e602c807580df38"),
    "乱序-雅思": ("ielts", "bbb2c9e88fe8d09fc7ecd67c325bb5f4fd150b8c799c337a148f6f72cca5a804"),
    "乱序-高中": ("gk", "2261fe27dab6d6282f71b7a2a6740570c1612e89f346a517a0c83d2be2e5a768"),
    "正序-人教初中七年级": ("zk", "c404044a88202298a1f0004edcad7be51aefaed9af44177daa8509a5c01782e3"),
    "正序-人教初中九年级": ("zk", "b654bc7b9db63b9df2640b5d70cf45f50cf6a323bff02a7e21d65497ab68dfa4"),
    "正序-人教初中八年级": ("zk", "d3639054071531da20c708331719784731030f6b73cc95e06d495fb6bfad5b6d"),
    "正序-人教小学三年级": ("xx", "9d16f14fc6238876ac4f2710b2833fed82a4a91ff2efb80be4d24636929056fe"),
    "正序-人教小学五年级": ("xx", "fec1595d324f517d43297d0c25086599d1bc7ae0afe7c8fead3e37bf6c5bfd46"),
    "正序-人教小学六年级": ("xx", "b9feb6cfc28152fa0029d9924db348c75429d72b591d62b36f03098a498b6a6a"),
    "正序-人教小学四年级": ("xx", "bde4c2cbff577b4efe9e5f7799c9c562e9fe24e5f61ff455f0dc2add0e8e91cf"),
    "正序-人教高中": ("gk", "7c7ebd8185f1db3080263d00abddfb076939e7cd7ddb70987a630e4e80a42285"),
    "正序-六级": ("cet6", "e902347a69724f420b970f89c94f64a82bb03c2128347fc1f775fa2f87a060e2"),
    "正序-初中": ("zk", "c2ac8cef313d725b5727805f3a5514b355e67789b9ca2664b0dc9673c29e0249"),
    "正序-北师高中": ("gk", "45d989ae36304fc17eb68765672cc63abece1d4d369876be5b3382557ef59cd3"),
    "正序-四级": ("cet4", "d099f10a9faaeaf694c332ad7aa73648a777af01dbc2f6f4088cae52906a5649"),
    "正序-外研社初中": ("zk", "d4defbcddd36d9cb10f6e1bdc0660f79aee9ec341e33ce855710e9d11f327a80"),
    "正序-托福": ("toefl", "cc759e2becca4b744e99ceb8598180399a371316006b2b703b9ca9a78e05597f"),
    "正序-雅思": ("ielts", "d19150185321c7c17e03fe30ac6e6caf55bda3a8b2b0fa5af8b7383415c98293"),
    "正序-高中": ("gk", "88b09e1374cdf2a9f36d9ca48b234a0700fcce1a110ca8c9577fd6c68e713636"),
}

# Numerals, months and days are listed separately on pp. 128–130.
# Include zero (from Level 3) in both lists as an elementary number.
NUMBERS_CALENDAR = """
zero one first two second three third four fourth five fifth six sixth seven seventh
eight eighth nine ninth ten tenth eleven eleventh twelve twelfth thirteen thirteenth
fourteen fourteenth fifteen fifteenth sixteen sixteenth seventeen seventeenth
eighteen eighteenth nineteen nineteenth twenty twentieth thirty thirtieth forty
fortieth fifty fiftieth sixty sixtieth seventy seventieth eighty eightieth ninety
ninetieth hundred hundredth thousand million january february march april may june
july august september october november december monday tuesday wednesday thursday
friday saturday sunday
""".split()

# Headword errors in the pinned files. Do not blindly generate new forms.
REPLACE = {
    "loder": "loader",
    "behavious": "behaviour", "eletricity": "electricity", "lowa": "iowa", "reservior": "reservoir",
    "relinguish": "relinquish",
    "2ussian": "russian", "agro-scientifc": "agro-scientific", "ajustment": "adjustment",
    "come ture": "come true", "datebase": "database", "disonest": "dishonest",
    "groa": "groan", "guilde": "guild", "lvory": "ivory", "merchandis": "merchandise",
    "misinterprete": "misinterpret", "overnignt": "overnight", "owenrship": "ownership",
    "pleasureable": "pleasurable", "staight away": "straight away", "strorage": "storage",
    "have...class": "have class", "having...class": "having class",
    "do morning exercise": "do morning exercises", "p.e.": "pe",
    "i'm = i am": "i'm", "let's = let us": "let's", "can't = cannot": "can't",
    "phd=doctor of philosophy": "phd", "colombia vmbi": "colombia",
    "the mid autumn festival": "mid-autumn festival", "rock'n'roll": "rock and roll",
    "rock 'n' roll": "rock and roll", "self respect": "self-respect",
    "montgommery": "montgomery", "raffesia arnoldii": "rafflesia arnoldii",
    "funnelweb spider": "funnel-web spider",
    "guiness book of world records": "guinness book of world records",
}
EXCLUDE = {
    "adj.", "keep x", "rusia", "anti-", "antispit", "d'incaville",
    "once upon", "the foundation", "trunk library", "the world wireless forum",
    "akira nagata", "arthur", "ashrita furman", "atticus", "caius", "captain bligh",
    "caroline", "cordelia", "ewell", "father farges", "goneril", "hussey", "jem",
    "joseph", "king lear", "mayella", "merlin the wizard", "odysseus", "orson",
    "oswald", "penelope", "perseus", "regan", "samuel", "scrooge", "serena",
    "sri chinmoy", "telemachus", "the monkees", "whitney", "wildaid", "futuroscope",
    "kakadu", "weld quay", "camelot park", "dollywood",
}
# Exclude names specific to characters in a passage, isolated surnames, titles
# and incomplete templates. Keep geographic terms and names of holidays.
NAMES = re.compile(r"人名|姓氏|（姓）|（名）|男名|女名|作家|小说名|书名|神话|电影名|画家|[•·]|[一-龥]\.[一-龥]")
WORD = re.compile(r"[a-zéç]+(?:[-' ][a-zéç]+)*")
TEMPLATES = re.compile(r"\b(?:sb|sth)\b")
FALLBACK = {
    "ai": ("n", "人工智能"),
    "gps": ("abbr", "全球定位系统"),
    "ielts": ("abbr", "雅思，国际英语语言测试系统"),
    "café": ("n", "咖啡馆；小餐馆"),
    "cliché": ("n", "陈词滥调；老套的说法"),
    "façade": ("n", "建筑物正面；外表，假象"),
    "greengrocer's": ("n", "蔬菜水果店"),
    "risqué": ("adj", "有些不雅的；有些下流的"),
    "pe": ("n", "体育课；体育教育"),
    "ms": ("n", "女士（用在女子姓氏或姓名前）"),
    "rsvp": ("abbr", "请回复（用于请柬）"),
    "agro-scientific": ("adj", "农业科学的"),
    "cenotes": ("n", "天然井，石灰岩塌陷形成的深水坑（cenote 的复数）"),
    "dress-down": ("adj", "穿便装的；着装随意的"),
    "dropstone": ("n", "落石，冰筏沉积的岩块"),
    "ex-gangster": ("n", "曾经的黑帮成员"),
    "icepack": ("n", "冰袋；浮冰群"),
    "interteam": ("adj", "团队之间的"),
    "midcontinent": ("n", "大陆中部"),
    "obon": ("n", "盂兰盆节（日本节日）"),
    "orange-and-white": ("adj", "橙白相间的"),
    "over-emotional": ("adj", "过于激动的；过于敏感的"),
    "over-fishing": ("n", "过度捕捞"),
    "overcultivation": ("n", "过度耕种"),
    "overstimulate": ("v", "过度刺激；使过度兴奋"),
    "qomolangma": ("n", "珠穆朗玛峰"),
    "stress-reducing": ("adj", "减轻压力的"),
    "sugarlike": ("adj", "像糖的；似糖的"),
    "sun-blindness": ("n", "日盲症，因阳光过强而暂时失明"),
    "superorganisms": ("n", "超个体，像单个生物一样协作的群体（superorganism 的复数）"),
    "weight-training": ("n", "负重训练，举重训练"),
    "well-liked": ("adj", "讨人喜欢的；受欢迎的"),
    "physical education": ("n", "体育，体育教育"),
    "artificial intelligence": ("n", "人工智能"),
    "per cent": ("n", "百分之……"),
    "kung fu": ("n", "中国功夫"),
    "have class": ("phr", "上课"),
    "having class": ("phr", "正在上课"),
    "do morning exercises": ("phr", "做早操"),
    "be up to": ("phr", "由……决定；忙于；胜任"),
    "call up": ("phr", "打电话给；征召；使想起"),
    "feel free": ("phr", "请随意；请自便"),
    "how about": ("phr", "……怎么样？"),
    "how much": ("phr", "多少；多少钱"),
    "how old": ("phr", "多大年纪；几岁"),
    "in one's opinion": ("phr", "在某人看来"),
    "make a life": ("phr", "建立自己的生活；安顿下来"),
    "take breaks": ("phr", "间歇休息"),
    "the amazon": ("n", "亚马孙河；亚马孙流域"),
    "the parana river": ("n", "巴拉那河"),
    "the faroe islands": ("n", "法罗群岛"),
    "what about": ("phr", "……怎么样？"),
}


def read_book(name):
    tag, digest = BOOKS[name]
    path = CACHE / (name + ".jsonl")
    if path.exists():
        data = path.read_bytes()
    else:
        url = BASE + "full_line_jsonl/simple/" + quote(name.replace("-", "/")) + ".jsonl"
        with urlopen(url, timeout=90) as response:
            data = response.read()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Wrong checksum for {path}")
    if not path.exists():
        path.write_bytes(data)
    return tag, [json.loads(line) for line in data.splitlines()]


def normalize(raw):
    word = " ".join(raw.lower().replace("’", "'").split())
    if word in EXCLUDE or TEMPLATES.search(word):
        return None
    word = REPLACE.get(word, word)
    # Parenthetical British/American variants are already present separately.
    word = re.sub(r" \((?:ame |bre |=)[^)]*\)$", "", word)
    if word in ("a.m.", "p.m."):
        return word
    word = word.rstrip("!? .…⋯")
    if WORD.fullmatch(word):
        return word
    return None


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    words = defaultdict(set)
    fallback = dict(FALLBACK)
    with ThreadPoolExecutor(max_workers=6) as pool:
        for tag, entries in pool.map(read_book, BOOKS):
            for entry in entries:
                raw = entry["word"]
                word = normalize(raw)
                if not word:
                    continue
                zh = entry["translations"][0]["translation"].strip()
                if raw[0].isupper() and NAMES.search(zh):
                    continue
                words[word].add(tag)
                if " " in word:
                    zh = re.sub(r"(?:\.{2,}|[⋯…]+) *", "……", zh)
                    zh = zh.replace("(", "（").replace(")", "）").replace(";", "；")
                    fallback.setdefault(word, ("phr", zh))
    counts = Counter()
    with (ROOT / "data/compulsory.tsv").open(encoding="utf-8") as source:
        for line in source:
            tag, *forms = line.strip().split("\t")
            counts[tag] += 1
            for word in forms:
                if not word or normalize(word) != word:
                    raise ValueError(f"Invalid compulsory spelling: {word!r}")
                words[word].add(tag)
    if counts != {"xx": 505, "zk": 1600}:
        raise ValueError(f"Incomplete compulsory lists: {counts}")
    for word in NUMBERS_CALENDAR:
        words[word].update(("xx", "zk"))
    target = ROOT / "data" / "syllabus.tsv"
    target.parent.mkdir(exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as out:
        out.write("word\ttags\tpos\tdef_zh\n")
        for word, tags in sorted(words.items()):
            pos, zh = fallback.get(word, ("", ""))
            out.write("\t".join((word, " ".join(t for t in TAGS if t in tags), pos, zh)) + "\n")
    print(len(words), Counter(t for tags in words.values() for t in tags))


if __name__ == "__main__":
    main()
