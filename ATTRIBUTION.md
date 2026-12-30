# XCDict 数据来源与署名

XCDict 的项目许可见 [LICENSE](LICENSE)。发布包内的 [licenses](licenses/) 保存第三方许可和声明。使用、修改和分发数据时，请一并保留相关版权、许可和免责声明。

## 词典、词书与构词数据

| 来源 | 用途 | 随附文件 |
| --- | --- | --- |
| [KyleBing / english-vocabulary](https://github.com/KyleBing/english-vocabulary/tree/731240a848dca14e2cf17510f384312b788863c1/full_line_jsonl/simple) | 原版词书、部分释义和例句。新版另从 21 本教材及考试词书提取词头和部分中文释义 | [BSD 3-Clause](licenses/KyleBing.txt) |
| [skywind3000 / ECDICT](https://github.com/skywind3000/ECDICT/tree/39cfb9672c0906b63569e0453c2e6abfb9ab182a) | `ecdict.csv` 的词性、释义、音标、考试标签与词形线索，`wordroot.txt` 的构词成分及例词 | [MIT](licenses/ECDICT.txt) |
| [Princeton WordNet 3.1](https://wordnet.princeton.edu/) | 从[词典数据](https://wordnetcode.princeton.edu/wn3.1.dict.tar.gz)提取不同拼写之间的直接构词关系，筛选后双向记录 | [WordNet 3.1](licenses/WordNet.txt) |
| [LemmInflect 0.2.4](https://github.com/bjascob/LemmInflect) | 词形范式和不规则变化的交叉核对 | [MIT](licenses/LemmInflect.txt) |
| [English Speller Database / SCOWL](https://github.com/en-wl/wordlist-diff/tree/fb126c0b3666c73ee6e2e76a0302c3725cca0ac7) | 拼写、词性和词形证据 | [ESDB 及其来源声明](licenses/ESDB.txt) |
| [CMU Pronouncing Dictionary](https://github.com/cmusphinx/cmudict/tree/74790861f652b15e4ac49015a90074ad62a27690) | 在美音缺失时将部分 ARPAbet 读音转为近似的宽式音标 | [CMUdict](licenses/CMUdict.txt) |

WordNet 3.1 Copyright 2011 by Princeton University. All rights reserved.

## 授课与考试参考

词头核对使用教育部《义务教育英语课程标准（2022 年版）》、普通高中英语课程标准 2017 年版的 2020 和 2025 年修订本及全国大学英语四、六级考试大纲。具体链接、整理方法和统计口径见[学段和考试参考词表](data/SYLLABUS.md)。课程标准和大纲用于核对拼写和分组，学习释义由多个来源合并、补充和校订。

学术词汇另用 Averil Coxhead 的 [Academic Word List](https://www.wgtn.ac.nz/lals/resources/academicwordlist/publications/awlsublists1.pdf) 与 [Florida IPDAE 讲义](https://www.floridaipdae.org/dfiles/resources/webinars/032217/IPDAE_Webinar_032217_Handout_AcademicWordListTier2.pdf) 交叉核对拼写。核对说明见 [SYLLABUS.md](data/SYLLABUS.md)。发布包不包含讲义或原版词族表。

校核过程中还参考了 [Cambridge Grammar 的比较形式说明](https://dictionary.cambridge.org/grammar/british-grammar/comparison-adjectives-)、[UniMorph 英语词形表](https://github.com/unimorph/eng)和[牛津大学英美拼写说明](https://www.ox.ac.uk/about/the-university/brand/style-guide/words)。部分同形词参照 Collins 的 [read](https://www.collinsdictionary.com/dictionary/english/read)、[wind](https://www.collinsdictionary.com/dictionary/english/wind)、[underlay](https://www.collinsdictionary.com/us/dictionary/english/underlay) 和 [re-lay](https://www.collinsdictionary.com/dictionary/english/re-lay) 核对。上述资料用于检查，构建程序不导入其原文。

## v1.2.0 复核资料

使用 [MorphyNet 英语派生词表](https://github.com/kbatsuren/MorphyNet)、WordNet 和 ESDB 对比词族，用 [wordfreq 3.1.1](https://pypi.org/project/wordfreq/3.1.1/) 辅助确定复查次序。使用 [NLTK 英语词性标注工具](https://www.nltk.org/api/nltk.tag.html) 在本地筛查旧例句，再结合上下文核对。个别词性与常见义项参考 Cambridge Dictionary 的 [gingerly](https://dictionary.cambridge.org/dictionary/english/gingerly) 和 [peaceably](https://dictionary.cambridge.org/dictionary/english/peaceably) 等条目。

高频词族另用 Paul Nation 的 [BNC/COCA word family lists](https://www.wgtn.ac.nz/lals/resources/paul-nations-resources/vocabulary-analysis-programs) 交叉检查，核对版本取自 [EAP Foundation 的 2.0.0 版整理表](https://www.eapfoundation.com/vocab/general/bnccoca/)。这项对照用于发现可能漏收的词和拼写，不据此授予考试标签。发布包不包含上述外部核对表、模型或词频数据。

拼写与用法复核还参考了 Cambridge Dictionary 的 [indoor](https://dictionary.cambridge.org/dictionary/english/indoor)、[outdoors](https://dictionary.cambridge.org/dictionary/english/outdoors)、[stereotype](https://dictionary.cambridge.org/us/dictionary/english/stereotype)、[financials](https://dictionary.cambridge.org/dictionary/english/financials)、[yielding](https://dictionary.cambridge.org/dictionary/english/yielding)、[write off](https://dictionary.cambridge.org/dictionary/english/write-off)、[pedestrianize](https://dictionary.cambridge.org/dictionary/english/pedestrianize)、[-ization 与 -isation](https://dictionary.cambridge.org/dictionary/english/ization)、[指小词](https://dictionary.cambridge.org/uk/grammar/british-grammar/diminutives)、[-ward 与 -wards](https://dictionary.cambridge.org/dictionary/learner-english/ward-wards) 等条目。另用 [Dictionary.com 的 lip](https://www.dictionary.com/browse/lip)、[reoffer](https://www.dictionary.com/browse/reoffer)、[disconfirm](https://www.dictionary.com/browse/disconfirm) 和 [physic](https://www.dictionary.com/browse/physic) 核对个别用法。

词根及构词分析参照 Dictionary.com 的 [found](https://www.dictionary.com/browse/found)、[refund](https://www.dictionary.com/browse/refund)、[ingratiate](https://www.dictionary.com/browse/ingratiate)、[anesthesia](https://www.dictionary.com/browse/anesthesia)、[digit](https://www.dictionary.com/browse/digit) 和 Online Etymology Dictionary 的 [improvise](https://www.etymonline.com/word/improvise)、[advertise](https://www.etymonline.com/word/advertise)、[school](https://www.etymonline.com/word/school)、[human](https://www.etymonline.com/word/human)、[history](https://www.etymonline.com/word/history)、[create](https://www.etymonline.com/word/create) 等资料。以上链接是核对用例，成品的中文补订由项目自行编写。

常用义、专门用法和复数形式另抽查了 Cambridge Dictionary 的 [groom](https://dictionary.cambridge.org/dictionary/learner-english/groom)、[mint](https://dictionary.cambridge.org/dictionary/english/mint)、[sickly](https://dictionary.cambridge.org/dictionary/english/sickly)、[sublime](https://dictionary.cambridge.org/dictionary/english/sublime)、[disposable](https://dictionary.cambridge.org/dictionary/english/disposable)、[denomination](https://dictionary.cambridge.org/dictionary/english/denomination)、[exceptional](https://dictionary.cambridge.org/dictionary/english/exceptional) 和 [exceptionable](https://dictionary.cambridge.org/dictionary/english/exceptionable)。动物词义和同形复数参照 [elk](https://dictionary.cambridge.org/dictionary/english/elk)、[moose](https://dictionary.cambridge.org/dictionary/english/moose)、[bass](https://dictionary.cambridge.org/dictionary/english/bass)、[carp](https://dictionary.cambridge.org/dictionary/english/carp)、[goldfish](https://dictionary.cambridge.org/dictionary/english/goldfish) 和 [trout](https://dictionary.cambridge.org/dictionary/english/trout) 等条目。中文释义按本项目的学习场景整理。

同形后缀 [‑th 的两种来源](https://www.etymonline.com/word/-th) 参考 Online Etymology Dictionary。名词后缀 [‑ery](https://www.dictionary.com/browse/ery) 参考 Dictionary.com。派生词义另核对了 Cambridge Dictionary 的 [regrowth](https://dictionary.cambridge.org/dictionary/english/regrowth)、[wattage](https://dictionary.cambridge.org/dictionary/english/wattage)、[roughage](https://dictionary.cambridge.org/dictionary/english/roughage) 和 [viscose](https://dictionary.cambridge.org/dictionary/english/viscose)。

## 项目维护内容

v1.1.0 以 v1.0.1 发布包中的词条、双语例句和文化注释为基础，新增词表对照、词义修订、词形反查、词族与词根词缀索引、查询工具和跨格式验证。各固定输入的版本或 SHA-256 见仓库的 `tools/lexicon.py`、`tools/derivations.py`、`tools/standards.py` 和 `tools/syllabus.py`。

v1.2.0 以保留的两个旧版发布包为对照。词义修订见 `data/recheck.tsv`、`data/legacy.tsv` 和 `data/sense_edits.tsv`，例句归类见 `data/example_moves.tsv`。对照词性整理的词族、历史词根和词缀分别见 `data/reviewed_links.tsv`、`data/reviewed_roots.tsv` 和 `data/reviewed_affixes.tsv`。其他考纲整理、词形和构词输入见仓库的 `data/`。发布包附带中文学习表、逐词修订表和覆盖报告。
