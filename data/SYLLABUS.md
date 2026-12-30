# 学段和考试参考词表

`syllabus_words` 保存每个词头对应的来源和标签。`coverage.json` 的 `reference_coverage` 分来源列出规范化后的拼写数，以及缺词或缺标签的明细。`reference_union` 统计这些来源合并去重后的 17,698 个词头。同一拼写的多个意思、多个来源或多个标签只算一个词头。成品还保留旧版有效标签，直接标记的总数可能更高。

## 课程标准和考试大纲

| 文件及标识 | 标签和范围 | 整理行数 | 展开后不同拼写 |
| --- | --- | ---: | ---: |
| `compulsory.tsv` | `xx` 义务教育二级 | 505 | 529 |
| `compulsory.tsv` | `zk` 义务教育三级，含二级 | 1,600 | 1,670 |
| `standards.tsv` | `gk` 高中 2020 年修订 | 3,000 | 3,058 |
| `senior_2025.tsv` | `gk` 高中 2025 年修订 | 3,099 | 3,171 |
| `standards.tsv` | `cet4` 四、六级共用词表中未标星的行 | 4,114 | 6,290 |
| `standards.tsv` | `cet6` 四、六级共用词表中标星的行 | 1,263 | 1,724 |

- 教育部[《义务教育英语课程标准（2022 年版）》](https://www.moe.gov.cn/srcsite/A26/s8001/202204/W020220420582349487953.pdf)附录 3。按印刷页码第 88–97 页的二级词汇表和第 98–128 页的三级词汇表整理。原 PDF 的 SHA-256 为 `59ec3971e0dbd6ca487c4e4972cbc80effaf2fd62418d07e5f62c6698fa222fb`。数词、月份和星期另纳入 `syllabus.tsv`，小学也列入 `zero`。
- 高中词汇表取自[人民教育出版社提供的 2020 年修订本](https://www.pep.com.cn/xw/zt/rjwy/gzkb2020/202205/P020220517522153664167.pdf)和[2025 年修订本 PDF 镜像](https://cdn.zizzs.com/zixunzhan/%E6%99%AE%E9%80%9A%E9%AB%98%E4%B8%AD%E8%8B%B1%E8%AF%AD%E8%AF%BE%E7%A8%8B%E6%A0%87%E5%87%86%E6%97%A5%E5%B8%B8%E4%BF%AE%E8%AE%A2%E7%89%88%EF%BC%882017%E5%B9%B4%E7%89%882025%E5%B9%B4%E4%BF%AE%E8%AE%A2%EF%BC%891762759636958.pdf)。两个版本都保留，便于对照。
- [中国教育考试网公布的四、六级考试大纲](https://cet.neea.edu.cn/html1/folder/16113/1588-1.htm)所附[词表 PDF](https://cet.neea.edu.cn/res/Home/1704/55b02330ac17274664f06d9d3db8249d.pdf)。同一行的派生词与拼写变体按该行标记收录。六级复习可合并 `cet4` 和 `cet6`，仅筛 `cet6` 会遗漏共用词。
- `appendix.tsv` 补录地名、节日等附表项目，初中 111 个拼写、高中 208 个拼写。`irregular.tsv` 另列初中不规则动词及其过去式、过去分词，共 248 个不同拼写。

上表中的三个 TSV 文件均不含表头，首列为标签，其后为同一行的词头、拼写变体或派生词。比如 `child` 和 `children` 可在同一行。字母统一转为小写，弯撇号改为直撇号，合并部分缩写的有点和无点写法。`miss` 和 `Miss` 可以占原表两行，查词时同属一个词头。书中词数、整理行数和展开后的拼写总数口径各异。上表按实际整理结果计数。

### 同一行的关系核对

对于每一行的第一个词和后续每个不同拼写，分别在词形、词族及其他写法中核对是否双向可查。跨行、跨表的重复出现按原行分别计数。这些关联与合并去重的参考词头数量有不同的含义。

- 在 `coverage.json` 的 `grouped_references` 中，`pairs` 为 2,959，`direct` 为 2,955。直接关联可以是同族词、词形、原形、拼写变体或对应表达。
- `via_one` 保留了需要中间词的四项和实际路径。一个是 `policeman → policewoman → policewomen`。其余三个的起点是 `humane`，可以通过 `human` 或 `humanity` 找到 `humanism`、`humanist` 和 `humanitarian`。这些路径不表示后一个词直接从行首词派生。
- `missing` 列出没有直接关系、也无法通过一个中间词查到的项目。当前为空。此检查只适用于上表的三份整理表，不涵盖互联网上所有词表的词族。

规范化时单独处理部分括号写法。例如 `humo(u)rous` 取 `humorous`，`jewel(l)ery` 对应 `jewelry` 和 `jewellery`。拼写表还保留了 [glamourous](https://www.merriam-webster.com/dictionary/glamourous) 这类有词典记录的较少见变体。

## 教材和备考参考

`syllabus.tsv` 将义务教育课标词、部分附表与 [KyleBing / english-vocabulary 的 21 本词书](https://github.com/KyleBing/english-vocabulary/tree/731240a848dca14e2cf17510f384312b788863c1/full_line_jsonl/simple)合并，共 15,282 个不同拼写。

| 标签 | 所选词书 | 合并去重后 | 其中含空格 |
| --- | --- | ---: | ---: |
| `xx` | 人教小学三至六年级 | 1,006 | 112 |
| `zk` | 初中正序及乱序、人教初中七至九年级、外研社初中 | 3,095 | 542 |
| `gk` | 高中正序及乱序、人教高中、北师高中 | 6,318 | 673 |
| `cet4` | 四级正序及乱序 | 4,543 | 0 |
| `cet6` | 六级正序及乱序 | 3,992 | 0 |
| `ielts` | 雅思正序及乱序 | 5,274 | 20 |
| `toefl` | 托福正序 | 10,358 | 0 |

此表仅统计 `syllabus.tsv`，标签可重叠。脚本保留可单独检索的短语、缩写和部分中文释义，排除带占位符的残缺结构、部分课文角色名及明显噪声，并按显式映射修正拼写。其他输入还包括 ECDICT 中具有相应标签的词条。成品 `words.tag` 同时保留旧版有效标签。雅思和托福按所选学习资料统计，无法据此推断全部可能的考题用词。

## 独立学术词族核对

参考 Averil Coxhead 的 [Academic Word List 分表](https://www.wgtn.ac.nz/lals/resources/academicwordlist/publications/awlsublists1.pdf)，用 [Florida IPDAE 讲义中的版本](https://www.floridaipdae.org/dfiles/resources/webinars/032217/IPDAE_Webinar_032217_Handout_AcademicWordListTier2.pdf)提取待核对拼写。按分栏缩进识别核心词，合并跨行拆开的 `disproportionately`，对照原表校正 `minimalisation` 一组的转录错误，保留两版中的英美拼写。脚本依据 PDF 和规范化后的拼写集合各自的 SHA-256 检查输入。

本项目核对的 570 个核心词、3,113 个不同拼写均可查到中文释义。该数字包含派生和屈折变化，与前面的资料有大量重叠。此项独立复核不计入 `reference_union`，不改变学段和考试标签。词族关系按本项目的词性、用法和构词证据整理。拼写相近、含义不同的词可以仅作辨析提示。

## 复核和再生成

- 学习表 `xcdict_study.csv` 各学段列可筛选“直接收录”“原形”“词形”“同族词”“同族词形”。在数据库中查询 `exam_vocabulary` 可看到同一拼写的多条来源路径。若只需严格对应某套课标或大纲的词头，请按 `syllabus_words.source` 和 `tag` 筛选。
- 查看单词进入参考表的原因，可执行 `SELECT source,tag FROM syllabus_words WHERE word='education' ORDER BY source,tag`。
- `python -X utf8 tools/syllabus.py` 重新生成 `syllabus.tsv`。固定版本、文件清单和各自的 SHA-256 在脚本中，首次下载会缓存至 `.cache/syllabus/`。
- `python -X utf8 tools/standards.py` 重新提取两版高中和四六级的 TSV，需另装 PyMuPDF。脚本以 SHA-256 核对文档，以页码、行数和字符范围检查提取结果。
- `python -X utf8 tools/check_academic.py` 单独核对学术词表与成品数据库，需安装 PyMuPDF，首次运行下载核对用的讲义至 `.cache/awl.pdf`。常规构建和离线验证无需此文件。
- 其余核对表随仓库维护。用现有 TSV 构建词典无需重新提取 PDF。发布包中的数据库已包含逐词来源，原始 TSV 和构建脚本在源码仓库。
