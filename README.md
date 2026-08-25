# 坐得健康 · 智能健康问答系统 3.0.1

这是一个面向办公室久坐场景的课程实验软件。它先从本地 CSV 与 OWL 中检索可追溯证据，再组织回答；可选接入本地 Ollama 或云端 DeepSeek，但 LLM 不能绕过医学边界，也不能替代原始证据。

GitHub：`git@github.com:ZebraL415/Smart_Health_QA.git`

## 本次交付

- 280 条启用知识、1137 条口语关键词、57 个本体类、360 条关系。
- 24 个登记来源（其中 21 个已被当前记录引用）和 280 条逐记录证据链，知识页可直接打开原始来源。
- CSV、OWL、来源、别名、概念和清单均由 `database/master` 自动生成，避免双份手工维护。
- 智能问答、知识浏览、本体图谱、资料来源和系统状态五个页面。
- 对话存档、删除、上下文承接、否定语义和“做过但仍无效”的替代方案处理。
- 本体增强和 LLM 增强开关；Ollama 与 DeepSeek 两套接口并存。
- macOS 与 Windows 启动脚本，项目可放在中文或带空格的路径。

> 医学边界：当前启用记录完成了来源和逻辑审计，但持证临床人员逐条复核覆盖率仍为 **0%**。软件只能用于课程实验和一般科普，不能标注为医学审核通过，不能用于诊断、处方或治疗。

## 从零开始运行

需要 Python 3.10—3.13，推荐 3.11 或 3.12。首次安装需要联网下载 `jieba`；之后不启用云端 LLM 时可离线运行。

### macOS

1. 双击 `启动_macOS.command`；首次运行会自动建立 `.venv` 并安装依赖。
2. 浏览器未自动打开时，访问终端显示的 `http://127.0.0.1:8765`。
3. 停止时回到终端按 `Control + C`。

若重复双击，启动器会识别已经运行的本系统并直接打开原页面；若 `8765` 被其他软件占用，则自动选择另一个本机端口，并在终端显示实际网址。

终端方式：

```bash
sh scripts/setup_mac.sh
sh scripts/run_mac.command
```

### Windows 10/11

1. 安装 Python 3.10—3.13，并勾选 “Add Python to PATH”。
2. 双击 `启动_Windows.bat`；首次运行会自动建立 `.venv` 并安装依赖。
3. 停止时在命令窗口按 `Ctrl + C`，或直接关闭窗口。

## LLM 是可选增强，不是运行前提

- 不配置模型：系统使用确定性检索、本体关系和证据模板，全部核心功能仍可运行。
- 本地 Ollama：在系统状态页选择 Ollama；需另行安装模型。
- 云端 DeepSeek：在系统状态页选择模型并载入临时 API Key。Key 仅保存在当前 Python 进程内存，不写入文件、SQLite、浏览器存储或日志；关闭软件后清除。
- 云端模式会发送当前问题和最少量上下文，请勿输入姓名、证件号、联系方式等可识别个人信息。

## 数据库怎样维护

正式编辑只发生在 `database/master/*.csv`，不要直接修改 `data/knowledge.csv` 或 OWL：

```text
database/master/*.csv
        │  scripts/build_database.py
        ▼
data/*.csv + health_ontology.owl + config/*.json + manifest.json
        │  启动时 SHA-256、一致性与关系校验
        ▼
检索 / 本体增强 / 证据展示 / 可选 LLM 整理
```

修改主数据后的标准流程：

```bash
python3 scripts/build_database.py
python3 scripts/build_database.py --check
.venv/bin/python app.py --validate
```

Windows 将最后一条换成 `.venv\Scripts\python.exe app.py --validate`。字段、来源准入、迭代步骤和文件关系见 [数据库交付说明](database/README.md)。

## 精简验收

常规提交只运行发布阻断项；检索链路变更时额外运行 50 条独立语义挑战集：

```bash
.venv/bin/python -m unittest tests.test_core tests.test_api tests.test_portability -v
```

验收覆盖数据清单与哈希、关键急症、用药边界、否定语义、失败方案上下文、280 条分页、API、本地资源和跨平台路径。50 条独立挑战集还覆盖部位＋症状组合、局部否定、多概念、信息不足和跨领域干扰；报告保存在 `database/audit/semantic_retrieval_report.json`。

## 文件结构

```text
├── app.py                         统一入口
├── database/
│   ├── master/                   唯一可编辑的主数据
│   ├── raw/v2.7.0/               冻结的旧版原始数据
│   ├── evaluation/               回归与独立挑战样本
│   ├── audit/                    构建、来源和测试报告
│   └── 健康知识数据库_3.0.xlsx    供人工浏览与复核的工作簿
├── data/                         软件运行文件，由构建脚本生成
├── config/                       生成配置与程序设置
├── src/health_qa/                加载、检索、安全、回答与 API
├── web/                          本地前端
├── tests/                        精简发布验收与 LLM 单元测试
├── scripts/                      构建、校验、启动和评测
├── docs/                         架构、安全、迭代与报告
├── runtime/                      本机对话 SQLite，不提交
└── logs/                         本机审计日志，不提交
```

## 常用命令

```bash
.venv/bin/python app.py --validate
.venv/bin/python app.py --no-llm
.venv/bin/python app.py --no-ontology
.venv/bin/python app.py --cli
```

可加 `--no-browser`、`--port 9000` 或 `--host 127.0.0.1`。默认只监听本机 `127.0.0.1`。

## 发布前检查

- 不提交 `.venv`、`runtime/*.sqlite3`、`logs/*.jsonl`、API Key 或个人绝对路径。
- 运行 `python3 scripts/build_database.py --check` 和精简验收。
- 在真实 Windows 10/11 机器完成一次双击安装、启动、提问和停止；CI 不能替代真机验收。
- 对急症、疾病名、药物、禁忌和具体动作完成持证临床复核后，才能提升审核状态。

更多说明：[架构](docs/ARCHITECTURE.md) · [医学安全](docs/MEDICAL_SAFETY.md) · [可追溯性](docs/TRACEABILITY.md) · [TODO](TODO.md) · [迭代历史](docs/ITERATION_LOG.md)
