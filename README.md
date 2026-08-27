# 坐得健康 · 智能健康问答系统

[![跨平台检查](https://github.com/ZebraL415/Smart_Health_QA/actions/workflows/ci.yml/badge.svg)](https://github.com/ZebraL415/Smart_Health_QA/actions/workflows/ci.yml)

一个面向办公室久坐场景的健康科普问答系统。它从本地 CSV 知识库和 OWL 本体中检索证据，给出带来源的建议；不连接大模型也能完整运行，并可按需接入本地 Ollama 或云端 DeepSeek。

当前版本：`3.1.2` · 支持 macOS / Windows · 默认仅在本机运行

> [!WARNING]
> 本项目用于课程实验和一般健康科普，不提供医学诊断、处方或治疗。当前知识已完成来源与逻辑审计，但持证临床人员逐条复核覆盖率仍为 **0%**；出现持续、加重或紧急症状时应及时就医。

## 3.1.2 更新重点

- 修复“疼肚子”已识别出腹部，却追问眼睛、手腕等无关选项的问题；现在只显示腹胀、排便困难、体重/腰围变化和腹痛就医边界等相关选项。
- 补齐“肚子/小肚子→腹部”“肠胃/胃肠→消化相关”的口语与规范表达联系。“内脏”不是“腹部”的严格同义词，只作为宽泛领域线索并主动追问，不直接推断病因。
- 保持不使用 LLM 的默认路径；本轮只运行腹部口语、追问按钮落点和原有手腕/越界分流的轻量回归。

## 3.1.1 更新重点

这一版优先改善了 **LLM 关闭时** 的真实口语问答，不再依赖大模型补救基础检索。

| 用户表达 | 3.1.1 的处理 |
| --- | --- |
| “手腕不舒服”“好困啊” | 识别口语症状，进入对应知识检索 |
| “手腕”“腿不舒服” | 判定为“领域内但信息不足”，给出可点击的补充选项 |
| 追问“发麻”“酸痛” | 结合上一轮部位继续检索 |
| 天气、娱乐等无领域线索的问题 | 明确说明超出当前知识范围 |

内部同步新增了口语语义词典、部分匹配、多路召回和主动追问状态，并将“检索命中”“需要补充信息”“真正超出范围”分开处理。LLM 仍是可选增强，关闭后不影响上述能力。

## 这个项目能做什么

| 功能 | 用户能看到什么 |
| --- | --- |
| 智能问答 | 输入“腿酸痛”“久坐后手腕不灵活”等自然语言问题，系统会归一近义表达并给出核心建议和关联方案 |
| 证据追溯 | 展开“系统为什么这样回答”，查看原始知识、来源和本体关系 |
| 上下文对话 | 在同一对话中继续追问，识别“已经试过但没用”等否定和替代意图 |
| 主动追问 | 识别到“手腕”“腿不舒服”等领域内但不够明确的表达时，先给出可点击选项让用户补充，而不是误报超范围 |
| 知识浏览 | 搜索、筛选本地知识记录，核对来源与适用边界 |
| 本体图谱 | 查看健康问题、方案和来源之间的关系 |
| 对话管理 | 新建、保存和删除本机对话记录 |
| 增强开关 | 在系统状态页独立开启或关闭本体增强、LLM 增强 |
| 系统检查 | 查看数据版本、记录数量、模型状态和运行环境 |

当前本地数据库包含：

- 280 条启用知识记录、1137 条口语关键词；
- 57 个本体类、360 条关系；
- 24 个登记来源，其中 21 个已被当前记录引用；
- 280 条逐记录证据链。

## 五分钟开始使用

### 1. 准备环境

| 项目 | 要求 |
| --- | --- |
| 操作系统 | macOS 或 Windows 10/11 |
| Python | 3.10—3.13，推荐 3.11 或 3.12 |
| 浏览器 | Safari、Chrome、Edge、Firefox 等现代浏览器 |
| 网络 | 首次安装依赖时需要；不使用云端 LLM 时，之后可离线运行 |
| 大模型 | 非必需，核心问答无需模型即可工作 |

先安装 [Python](https://www.python.org/downloads/)。Windows 安装时请勾选 **Add Python to PATH**。

### 2. 下载项目

熟悉 Git 的用户可以运行：

```bash
git clone https://github.com/ZebraL415/Smart_Health_QA.git
cd Smart_Health_QA
```

也可以在 GitHub 页面选择 **Code → Download ZIP**，解压后进入项目文件夹。

### 3. 启动软件

#### macOS

双击根目录中的 `启动_macOS.command`。首次启动会自动创建 `.venv` 虚拟环境并安装依赖。

也可以使用终端：

```bash
sh scripts/setup_mac.sh
sh scripts/run_mac.command
```

如果 macOS 阻止首次打开，请在“系统设置 → 隐私与安全性”中允许该脚本，或在项目目录运行：

```bash
chmod +x 启动_macOS.command scripts/*.command scripts/*.sh
```

#### Windows 10/11

双击根目录中的 `启动_Windows.bat`。首次启动会自动创建 `.venv` 虚拟环境并安装依赖。

也可以在命令提示符中运行：

```bat
scripts\setup_windows.bat
scripts\run_windows.bat
```

### 4. 打开和停止

启动成功后，浏览器通常会自动打开。若没有弹出页面，请访问终端或命令窗口中显示的网址，默认是：

```text
http://127.0.0.1:8765
```

如果 `8765` 已被占用，启动器会寻找其他可用端口，并显示实际网址。重复启动时，启动器会尽量识别已运行的本系统并打开原页面。

停止软件：

- macOS：回到终端按 `Control + C`；
- Windows：回到命令窗口按 `Ctrl + C`，或关闭该窗口。

## 第一次打开后怎么用

1. 在左侧点击“新建对话”。
2. 在“智能问答”页输入一个具体问题，例如“久坐后右手有点麻怎么办”。
3. 先阅读核心回答和补充方案；需要核对依据时，展开“系统为什么这样回答”。
4. 可以继续追问，例如“这个动作已经做过但还是疼”，系统会结合当前对话重新判断。
5. 前往“知识浏览”“本体图谱”和“资料来源”查看原始数据；在“系统状态”中管理增强开关与模型配置。

提问时尽量写清楚部位、症状、持续时间和已经尝试过的方法。信息不足或超出知识范围时，系统可能返回“信息不足”或“超出当前范围”，而不是编造答案。

## 系统怎样生成回答

```text
用户问题与当前对话
        ↓
分句语义框架：部位、症状、方案、否定、意图和医学边界
        ↓
信息充分度判断 ── 领域内但不清楚 → 主动追问；无领域锚点 → 超范围
        ↓
概念 / 关键词 / 别名 / 字符片段多路召回
        ↓（本地零召回且已启用 LLM 时，可选概念白名单第三路）
本地证据重检索 ── 可选的一跳本体关系扩展
        ↓
证据筛选、排序与安全检查
        ↓
确定性回答模板 ── 可选的 LLM 证据约束整理
        ↓
回答 + 原始知识 + 来源 + 检索说明
```

LLM 有两项受限用途：整理已经检索到的证据；或在本地零召回时从现有本体概念白名单中判断用户可能在问什么，再交回本地检索。它不能添加未经知识库支持的医学结论，也不能绕过急症、用药和越界规则。检索设计详见 [检索规则](docs/RETRIEVAL_RULES.md)，整体组件关系见 [系统架构](docs/ARCHITECTURE.md)。

## 是否需要配置大模型

不需要。不配置模型时，确定性检索、本体增强、来源追溯、对话和所有管理页面仍可使用。

> [!NOTE]
> LLM 是可选的语言整理与概念消歧层，不是知识来源。课堂演示或离线使用可保持关闭；希望回答更自然或为零召回增加一次受控理解机会时，再在“系统状态”页启用。

系统保留两类接口：

| 接口 | 适合场景 | 额外准备 |
| --- | --- | --- |
| Ollama | 数据不离开本机、电脑性能允许 | 安装 Ollama 并下载兼容模型 |
| DeepSeek API | 不希望在本机部署模型 | 可用 API Key 和网络连接 |

DeepSeek Key 只保存在当前 Python 进程内存中，不写入配置文件、SQLite、浏览器存储或日志；软件关闭后即清除。云端模式会发送当前问题和最少量对话上下文，请勿输入姓名、证件号、联系方式或其他敏感信息。模型安装和接口说明见 [LLM 扩展文档](docs/LLM_EXTENSION.md)。

## 使用边界和已知限制

- **覆盖范围有限**：知识主要覆盖久坐、肩颈腰背、眼部疲劳、手腕不适、下肢循环、消化代谢和疲劳情绪等办公室健康主题，不是开放领域医学问答。
- **不是临床系统**：不得将结果用于诊断、处方、急救判断或替代医生意见。
- **数据仍在扩充**：280 条知识无法覆盖所有个体情况；语义词典可以减少表达差异导致的漏检，但不能创造数据库没有的医学结论。
- **来源不等于临床复核**：来源和证据链可追溯，但当前尚未完成持证临床人员逐条审核。
- **LLM 不保证更正确**：模型可能改善语言连贯性，却不会扩大经过验证的知识范围。
- **跨平台验证有边界**：持续集成会在 macOS、Windows 的 Python 3.11/3.12 上执行代码检查；正式交付前仍应在目标 Windows 10/11 真机完成一次双击安装、启动、提问和停止验收。
- **仅供当前项目使用**：仓库目前未附开放源代码许可证，未获得明确授权前，不应将代码或数据用于商业产品或医学部署。

医学安全设计详见 [医学安全说明](docs/MEDICAL_SAFETY.md)。

## 文件组织

```text
Smart_Health_QA/
├── app.py                         程序统一入口
├── 启动_macOS.command             macOS 一键启动
├── 启动_Windows.bat               Windows 一键启动
├── database/
│   ├── master/                   唯一可编辑的主数据
│   │   └── query_lexicon.csv     口语、近义词、症状和受控错字映射
│   ├── raw/v2.7.0/               冻结的旧版原始数据
│   ├── evaluation/               回归测试和独立挑战样本
│   ├── audit/                    构建、来源和评测报告
│   ├── schema/                   字段定义
│   └── 健康知识数据库_3.0.xlsx    供人工浏览和复核的工作簿
├── data/                         由构建脚本生成的运行数据和 OWL
├── config/                       程序设置与生成配置
├── src/health_qa/                查询理解、检索、安全、回答、存储和 API
├── web/                          本地 Web 界面
├── scripts/                      安装、启动、数据构建和评测脚本
├── tests/                        自动化测试
├── docs/                         架构、规则、安全和迭代文档
├── runtime/                      本机对话数据库，不提交到 Git
└── logs/                         本机审计日志，不提交到 Git
```

第一次阅读代码，建议从 `app.py`、`src/health_qa/application.py`、`src/health_qa/retrieval.py` 和 `web/` 开始。

## 数据库和 OWL 怎样维护

`database/master/*.csv` 是唯一权威编辑层。`data/knowledge.csv`、`data/health_ontology.owl`、`config/*.json` 和清单文件均由脚本生成，不应手工维护多份副本。

```text
database/master/*.csv
        │  scripts/build_database.py
        ▼
data/*.csv + OWL + config/*.json + manifest.json
        │  哈希、一致性、关系和来源校验
        ▼
语义归一 / 多路检索 / 本体增强 / 证据展示 / 可选 LLM 整理与消歧
```

修改主数据后的标准流程：

```bash
python3 scripts/build_database.py
python3 scripts/build_database.py --check
.venv/bin/python app.py --validate
```

Windows 的最后一条命令为：

```bat
.venv\Scripts\python.exe app.py --validate
```

字段含义、来源准入、版本迭代和正式接入流程见 [数据库维护说明](database/README.md) 与 [数据字典](docs/DATA_DICTIONARY.md)。

## 验证和测试

运行完整自动化测试：

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Windows：

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

检索逻辑发生变化时，再运行独立语义挑战集：

```bash
.venv/bin/python scripts/evaluate_retrieval.py \
  --cases database/evaluation/independent_challenge.csv \
  --output database/audit/semantic_retrieval_report.json
```

GitHub Actions 会在 macOS 和 Windows、Python 3.11 与 3.12 上检查数据构建、程序校验、核心逻辑、API 和可移植性。当前测试范围和结果见 [测试报告](docs/TEST_REPORT.md)。

## 常见问题

### 浏览器没有自动打开

复制终端中显示的 `http://127.0.0.1:端口号`，在浏览器中打开。不要只尝试固定端口，因为端口冲突时程序会自动换用其他端口。

### 出现 `Address already in use`

通常说明旧进程仍在运行。先访问原来的网址，或回到旧终端按 `Control + C` / `Ctrl + C` 停止后再启动。当前启动器会尽量自动识别本项目进程和空闲端口。

### 出现 `No module named jieba`

说明依赖没有安装到项目虚拟环境，请重新运行对应平台的安装脚本：

```bash
sh scripts/setup_mac.sh
```

```bat
scripts\setup_windows.bat
```

### 回答与问题不相关

先展开“系统为什么这样回答”，检查系统识别出的关键词、否定和本体概念。然后尝试补充具体部位、症状和上下文。若仍可稳定复现，请提交 Issue，并附上问题文本、预期主题和实际命中的记录编号；不要附带个人健康隐私。

更多启动问题见 [故障排查](docs/TROUBLESHOOTING.md)。

## 进一步了解

- [系统架构](docs/ARCHITECTURE.md)：后端、前端、数据层和回答链路；
- [API 说明](docs/API.md)：本地 HTTP 接口；
- [检索规则](docs/RETRIEVAL_RULES.md)：语义识别、否定和排序；
- [可追溯性](docs/TRACEABILITY.md)：知识、证据和来源如何连接；
- [医学安全](docs/MEDICAL_SAFETY.md)：拒答、边界和审核状态；
- [LLM 扩展](docs/LLM_EXTENSION.md)：Ollama 与云端模型接口；
- [迭代历史](docs/ITERATION_LOG.md) 与 [变更记录](CHANGELOG.md)；
- [后续任务](TODO.md)。

## 获取帮助

如果遇到可复现的问题，请在 [GitHub Issues](https://github.com/ZebraL415/Smart_Health_QA/issues) 中说明：

- 操作系统和 Python 版本；
- 启动方式与完整错误信息；
- 最小复现步骤；
- 期望结果和实际结果。

请先删除 API Key、姓名、联系方式、病历或其他个人信息。项目由 `ZebraL415` 与课程项目组维护。
