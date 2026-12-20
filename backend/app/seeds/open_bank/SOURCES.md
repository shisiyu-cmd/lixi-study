# 网络题库 · 本地候选题包

教师可检索 107,308 道题。外部题包共 107,012 道，其中初始四个题包共 11,423 道，按来源分包，不参与随机抽题。另有 132 道自编三问综合题和 164 道自编初中理化生单选题。面向教师备课核对。初始四包的下载版本和 SHA-256 在 [sources.json](sources.json)。初高中学段、考点由词表推测，来源给出的答案可能有误。仅收录题干、选项、参考答案、部分图和出处，未导入模型推理过程或完整精讲。

| 来源和发布者 | 条数 | 来源声明及记录定位 |
| --- | ---: | --- |
| [GAOKAO-Bench · OpenLMLab](https://github.com/OpenLMLab/GAOKAO-Bench) | 545 | 仓库 [Apache-2.0](LICENSE-Apache-2.0.txt)，2010–2022 年选择题文件名中的学科及 index |
| [GAOKAO-MM · OpenMOSS](https://github.com/OpenMOSS/GAOKAO-MM) | 191 | 仓库 [Apache-2.0](LICENSE-Apache-2.0.txt)，2010–2023 年选择题文件名中的学科及 index，保留单幅 PNG |
| [C-MHChem · AI4Chem](https://huggingface.co/datasets/AI4Chem/C-MHChem-Benchmark-Chinese-Middle-high-school-Chemistry-Test) | 314 | 数据卡 [MIT](LICENSE-MIT.txt)，JSONL 原始行号从 1 起算 |
| [CMID · Mxode](https://huggingface.co/datasets/Mxode/CMID-Chinese_Math_Instruct_Dataset) | 10,373 | 数据卡 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)，保留原始 id，答案从模型回复抽取。此整理后的 CMID 题包沿用相同许可 |

初始四包做过结构化拆分、题号和格式清洗、数学符号与化学下标整理、去重、题型及考点标注。选择题要求四个不同的非空选项，填空题限单一数字参考答案。题图仅从对应快照内读取。构建时用 KaTeX 和 Typst 过滤无法编译的公式。通过不保证原题转录、学科内容、难度划分或答案正确。教师在每份卷中单独核对，可修正判分答案。

仓库与数据卡的许可声明不能证明每份原卷和插图均已取得商业再分发许可。题包独立于自编母题，使用者应保留出处、改动及许可说明。对外发布或商用前另行核实相关权利。未取得学科网题目。

## 初高中理化生扩充

整理自公开数据集 [zhenliuu/k12-multidisciplinary](https://huggingface.co/datasets/zhenliuu/k12-multidisciplinary)。原始来源包含公开题集、实体书 OCR 和合成改写题。上游数据页没有明确的商用授权，未核实各题的原始权利归属。随仓库附带仅用于开源教学研究与教师本地审阅预览，**不适用于未经权利核实的商业再分发**；若相关权利人有异议，请通过仓库 Issue 联系移除。题源编号 K12 加学段科目缩写和原记录 id 去掉 k12_ 前缀后的前 16 位，完整快照地址、各包条数和散列见 [K12.json](K12.json)。

| 学科 | 初中新增选择题 | 高中新增选择题 | 其中附题源解析 |
| --- | ---: | ---: | ---: |
| 物理 | 1,679 | 15,750 | 7,463 |
| 化学 | 2,443 | 40,070 | 23,182 |
| 生物 | 2,371 | 31,065 | 18,098 |

选择题共 93,378 道，48,743 道附题源解析。导入时剔除图片、表格、无效选项和明显冲突，按规范化题干和无序选项去重。学段和考点为规则推断，特别是初高中共用概念仍可能错分。题干、解析和答案未经逐题人工审定。修改答案后，原解析不随题入卷。系统对外部题的检查只覆盖格式与判分兼容性。

原创三问题包含 [经典综合](../../services/question_bank/science)、[初中专项变式](../../services/question_bank/junior_cases) 和 [初中综合探究](../../services/question_bank/inquiry)。物理、化学、生物每科初中 38 道、高中 6 道。初中每科有 20 道可换数据，每道 200 组，含默认的第 1 组。检索列表只收录默认组，题名和知识点编码均可搜索。教师切换数据后按 LJ 编号复现题干、答案和评分点。与自动组卷共用母题，不重复统计小问、自动组卷实例或不同分值的副本。默认 3、4、5 分，改总分后同步调整各问及其采分点，提交后由教师阅卷。

使用安装了 pyarrow 的 Python 在项目根目录重建理化生选择题。脚本读取指定的本地快照，若文件缺失则下载固定版本，校验散列后重建 6 个压缩包和清单。重建前应保留前四个包以便跨来源查重。运行时后端不依赖 pyarrow。

```powershell
python backend/scripts/build_science_bank.py output/science/all.parquet
```

## 初中科学拓展与解析

[Clark 等，2018，ARC](https://arxiv.org/abs/1803.05457) 的 [AI2 ARC-Easy 英文题](https://huggingface.co/datasets/allenai/ai2_arc/tree/210d026faf9955653af8916fad021475a3f00453/ARC-Easy) 由 [chris0809 机器翻译为中文](https://huggingface.co/datasets/chris0809/arc-easy-zh/tree/4175fc6a7c1706ce4f4d8e1ffeb5415a4c460dfa)。英文数据和译本均标注 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。本地 ARC-ZH 题包含本次整理和补写的解析，按该许可共享。题号去掉 ARC 前缀后可回查两份快照。原题来自海外科学测评，供初中基础拓展练习，未按国内中考难度校准。机器翻译、答案和考点归类需在加题前核对。

| 初中科目 | ARC-ZH | 其中补写解析 | 新增原创情境单选 | 新增原创综合探究 | 原知识卡单选接入检索 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 物理 | 573 | 20 | 30 | 12 | 30 |
| 化学 | 428 | 20 | 26 | 12 | 26 |
| 生物 | 1,210 | 20 | 26 | 12 | 26 |

[构建脚本](../../../scripts/build_arc_bank.py) 固定两份快照版本并核验各文件 SHA-256，按题号交叉核对答案、选项标签和数字。进一步筛除依赖缺失材料、内容不适用或存在歧义的题目，清洗格式、按题干去重、按考点归类，附加 [逐题解析](../../../scripts/arc_explanations.txt)。原数据中的数字标签映射到 A–D。只做题面和结构核对，不保证所有译文和参考答案无误。解压后 JSONL 的 SHA-256 为 `26b9952f1ca1ed3cf1066f04fe9ea0931d5583489d11f1511112a3e82768b570`。在项目根目录使用带 pyarrow 的 Python，保留其他压缩题包以供查重。

```powershell
python backend/scripts/build_arc_bank.py output/expand
```

[情境单选](../../services/question_bank/applied_checks) 与[知识卡辨析题](../../services/question_bank/checks) 共用生成和判分逻辑，每个初中理化生知识点各一题。LA、LC 分别标记情境与知识卡题。LI、LJ、LX 分别表示综合探究、专项变式和经典综合。教师自行核定的判分答案与原答案不一致时，不再沿用原解析。

## 初始四包复现

在仓库根目录使用已安装后端依赖的 Python 和安装了前端依赖的 Node。首条命令只取清单中本地缺失的快照，两条命令都核对散列。快照约 670 MB。已有文件内容变化会停止，需另行核对版本。构建会更新本目录的四个压缩包。服务通过进程缓存加载，更新后重启后端。

```powershell
.\backend\.venv\Scripts\python.exe backend/scripts/fetch_open_bank.py output/web-bank
.\backend\.venv\Scripts\python.exe backend/scripts/build_open_bank.py output/web-bank
```

运行时不需要下载脚本、原始大文件或网络访问，不写入学生数据库。教师确认插题后，所选题目及其核定答案随试卷保存。
