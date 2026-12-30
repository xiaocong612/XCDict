# XCDict · 英汉离线词典

**v1.2.0**　70,433 个词头 · 83,029 个义项 · 21,317 组双语例句

XCDict 可以从一个英文单词或短语查到中文释义、原形、词形变化和同族词。用 `written` 查词，既能看到形容词“书面的”，也能回到动词 `write`，对照过去式 `wrote` 和过去分词 `written`。

<!-- repository -->
**[下载 XCDict v1.2.0 离线包](https://github.com/xiaocong612/XCDict/raw/refs/heads/main/release/XCDict-v1.2.0.zip)** · [校验值](release/SHA256SUMS.txt) · [历史版本](release/)

下载后解压即可使用。压缩包把查询工具和六份数据文件放在同一目录。源码仓库把它们分别放在 `tools/` 和 `dist/`。
<!-- /repository -->

## 开始使用

**用表格背单词**　用 Excel 或 LibreOffice 打开 [中文学习表](dist/xcdict_study.csv)。搜索“词头”列，横向查看“原形及用法”“同族词释义”“词根与词缀”和“词基”。按右侧的学段或考试列筛选，就能生成自己的复习词表。

**用命令行查词**　在解压目录打开终端，运行下面的命令。需要 Python 3.10 或更高版本，查词时无需联网或安装第三方库。

```sh
python -X utf8 lookup.py confirmed offered written
python -X utf8 lookup.py --family success "gave up"
python -X utf8 lookup.py --examples values
```

<!-- repository -->
在源码仓库根目录运行时，把上面的 `lookup.py` 换成 [tools/lookup.py](tools/lookup.py)。
<!-- /repository -->

短语用双引号括起来。`--family` 展开同族词的中文释义，`--examples` 显示已有的中英对照例句。两个选项可以一起使用。用 `--db` 指定其他位置的同版本数据库。

| 试着查 | 可以学到什么 |
| --- | --- |
| `confirmed` | 既是 `confirm` 的过去式和过去分词，也有形容词义“已确认的、根深蒂固的”。还能查到词根 `firm` 和名词 `confirmation`。 |
| `offered` | 回到 `offer`，区分“提供”“主动提出”和“出价”。同族词 `offering` 作名词时可以指产品、服务或供品。 |
| `lives` | 作 `life` 的复数读 /laɪvz/，作 `live` 的第三人称单数读 /lɪvz/。 |
| `success` | 对照动词 `succeed`、名词 `success`、形容词 `successful` 和副词 `successfully` 的中文释义。 |
| `carefully` | 查看现代英语词基 `care` 和后缀 `-ful`、`-ly`。 |
| `values` | 结合例句分辨名词“数值”“价值观”和动词“重视”。 |

## 按学段和考试筛选

以高中为例，在学习表的“高中”列只勾选“直接收录”，得到 6,793 个词头。再勾选“原形”和“词形”，得到 17,943 个。选中所有非空项，还会加入一层同族词及其相应词形，共 35,579 个。

| 学段或考试 | 标签 | 直接收录 | 加上原形和词形 | 再加同族词及其词形 |
| --- | --- | ---: | ---: | ---: |
| 小学 | `xx` | 1,006 | 2,907 | 7,353 |
| 初中 | `zk` | 3,777 | 10,396 | 23,424 |
| 高中 | `gk` | 6,793 | 17,943 | 35,579 |
| 四级 | `cet4` | 6,955 | 18,375 | 35,653 |
| 六级 | `cet6` | 6,719 | 18,188 | 36,539 |
| 雅思 | `ielts` | 6,555 | 17,597 | 37,425 |
| 托福 | `toefl` | 12,207 | 29,444 | 51,101 |

每列都按小写拼写去重，三列依次扩大范围。一个词可以属于多个学段，各行不能相加。六级复习可以合并四级和六级两组。扩展词保留原有标签，学习表在多条路径中优先显示“直接收录”，其次是“原形”“词形”“同族词”“同族词形”。

**统计范围**　项目采用的课标、大纲整理表、词书和 ECDICT 标签合并后共有 17,698 个不同拼写，均可查到中文释义。直接收录还包括旧版保留的标签。雅思、托福按所选学习资料统计，表中的扩展数量不能当作官方必背词数。查阅[参考词表说明](data/SYLLABUS.md)可了解版本、来源和去重规则。

## 词典收录了什么

- **词头和释义**　词头包括原形、变形、派生词、缩写和部分短语。每个义项都有中文释义。学习表收录 70,421 个词头。数据库为兼容旧 ID 保留了 12 个旧版错拼词头，并用 `typo` 标记，学习表已排除这些记录。
- **词形和词族**　可双向查询 37,086 对同族词。7,013 个动词或动词短语记录了过去式、过去分词、现在分词和第三人称单数，其中包括 799 个动词短语。同一拼写可以承担多种语法作用。
- **构词分析**　64,913 个词头有构词信息，其中 16,622 个词头标注了历史词根。现代英语词基和历史词根分开记录。另有 571 个合写、分写或带连字符的复合名词做了拆分，例如 `bookshelves → bookshelf → book + shelf`。
- **音标和例句**　54,832 个词头至少有一种音标，部分美音由 CMUdict 转写。英音、美音、英文释义和例句均可能为空，学习表只列词义和相关信息，例句可通过查询工具、SQLite 或 JSON 查看。

词形和派生关系按词性、用法及来源证据整理。生僻派生、临时复合词和固定搭配仍可能缺漏。程序校验能发现结构错误与选定词表的缺项，词义和构词关系仍需结合上下文判断。

<details>
<summary>查看参考词表中同一行各拼写的关联检查</summary>

三份课标和大纲整理表中，行首词与同行的其他拼写、词形或派生词共形成 2,959 组关联。其中 2,955 组能从行首词直接查到，4 组需要经过另一个词，例如 `policeman → policewoman → policewomen`。完整路径见 [coverage.json](dist/coverage.json) 的 `grouped_references`。

</details>

## v1.2.0 修订记录

本版逐条检查了 v1.1.0 的 60,819 个词头和 71,992 个义项，新增 9,614 个词头，补入 85 组中英对照例句，并调整了 533 组例句的归属。比如 `commoner` 保留了 `common` 的比较级用法，也补入了名词“平民”。

打开[逐词修订表](dist/xcdict_changes.csv)，按“词头”搜索或按“修订类型”筛选。对比“修订前释义”和“当前释义”可区分词义修订和排版整理。“例句调整”列记录例句的归属变化。新增例句可在“修订类型”中筛选。

[覆盖报告](dist/coverage.json) 中的 `previous_review` 以 v1.1.0 为基准，顶层 `added_headwords` 以 v1.0.1 为基准。一个词头可能涉及多类修订。

## 数据文件与应用接入

| 文件 | 适合的用途 |
| --- | --- |
| [xcdict_study.csv](dist/xcdict_study.csv) | 按学段筛词，查看词形、同族词释义和构词分析 |
| [xcdict_changes.csv](dist/xcdict_changes.csv) | 逐词对照 v1.1.0 和 v1.2.0，两份中文表格均为带 BOM 的 UTF-8 文件 |
| [xcdict.db](dist/xcdict.db) | 离线应用按需查询，SQLite 数据库版本 `PRAGMA user_version = 120` |
| [xcdict.json](dist/xcdict.json) | 批量处理，UTF-8 数组，每个词头一条记录 |
| [xcdict_ecdict_compat.csv](dist/xcdict_ecdict_compat.csv) | 导入兼容工具，`translation` 为中文释义，`exchange` 仅保留常用变化的首选拼写和至多一个原形 |
| [coverage.json](dist/coverage.json) | 核对收录数量、参考词表覆盖情况和版本差异 |

**用 Python 只读查询**　下例查出 `written` 的所有义项和对应原形。

```python
import sqlite3

db = sqlite3.connect("file:dist/xcdict.db?mode=ro", uri=True)
word = "written"
for row in db.execute("""
    SELECT pos, def_zh FROM words JOIN senses ON words.id = senses.word_id
    WHERE word = ? ORDER BY senses.id
""", (word,)):
    print(*row)
for row in db.execute("SELECT lemma, pos, code FROM word_forms WHERE word = ?", (word,)):
    print(*row)
db.close()
```

**按考试导出词表**　下例取小学直接收录的词头、原形和词形。去掉 `AND relation IN (...)` 即可包含同族词和同族词形。

```sql
SELECT DISTINCT word FROM exam_vocabulary
WHERE tag = 'xx' AND relation IN ('listed', 'lemma', 'form')
ORDER BY word;
```

<details>
<summary>SQLite、JSON 字段和词形代码</summary>

`words.word` 存小写查询键，`words.tag` 用空格分隔标签。`senses.examples` 是包含 `en` 和 `zh` 字段的 JSON 数组。`culture_notes` 存放文化注释。

| SQLite 表或视图 | JSON 字段或报告 | 内容 |
| --- | --- | --- |
| `word_forms(lemma,word,pos,code)` | `forms` / `lemmas` | 原形、变化和语法作用 |
| `word_family(word,pos,related,related_pos)` | `family` | 按词性区分的双向词族关系 |
| `word_alternatives(word,related,kind,note)` | `alternatives` | 英美拼写、其他写法、缩写和相关表达 |
| `morphemes` 和 `word_morphemes(word,key,via)` | `morphemes` | 词根、词基、词缀及分析来源 |
| `sense_status(sense_id,status)` | `senses[].status` | 义项的来源或处理状态 |
| `syllabus_words(source,tag,word)` | `reference_coverage` | 各来源的词头，报告只提供统计 |
| `exam_vocabulary(tag,headword,word,relation)` | `by_exam` | 按标签追溯扩展词的来源词头，报告提供三种范围的数量 |

- `p / d / i / 3` 分别指过去式、过去分词、现在分词或动名词、第三人称单数。`am / are` 用于 `be` 的特殊现在式。
- `s` 表示复数，`r / t` 表示比较级和最高级。`obj / det / poss / refl / gen` 分别指宾格、形容词性物主代词、名词性物主代词、反身代词和所有格。
- `reviewed` 保留旧版状态，`curated` 表示项目补订，`ecdict`、`syllabus`、`inflected` 分别表示外部词典、参考词书和词形释义。

</details>

移动端可参考 [Rust 查询示例](examples/rust/dict_engine.rs) 和 [Flutter 加载示例](examples/flutter/dict_service.dart)。Flutter 示例从 `assets/db/xcdict.db` 复制数据库，升级时请同步更新本地缓存文件名，避免继续使用旧库。

<!-- repository -->
## 从源码构建与验证

在仓库根目录运行，使用 Python 3.10+ 标准库即可。已有仓库数据时，可以只运行第二条命令离线验证。

```sh
python -X utf8 tools/build.py
python -X utf8 tools/verify.py
```

构建使用仓库内的 TSV、[v1.0.1](release/XCDict-v1.0.1.zip) 和 [v1.1.0](release/XCDict-v1.1.0.zip) 两个历史包。首次运行会下载固定版本的外部数据并核对 SHA-256，之后优先读取 `.cache/`。临时目录中的结果通过验证后，才会更新 `dist/` 和 `release/`。

验证会比对数据库、JSON、CSV、参考词表、旧版 ID 和例句，检查词形反查、词族关联、构词路径、文档统计、压缩包和文件校验值。另可通过 [高频词族检查](tools/check_families.py) 和 [学术词表检查](tools/check_academic.py) 交叉核对，后者需要 PyMuPDF。
<!-- /repository -->

## 许可与来源

项目采用 [BSD 3-Clause](LICENSE)。词典整合了多个来源的数据，使用和分发前请查看[数据来源与署名](ATTRIBUTION.md)及[第三方许可文件](licenses/)，并保留相应的版权、许可和免责声明。
