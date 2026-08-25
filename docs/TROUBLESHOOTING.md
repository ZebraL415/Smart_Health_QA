# 故障排查

## 浏览器没有自动打开

查看终端中的 `http://127.0.0.1:端口` 并手动访问。也可运行 `python app.py --no-browser`。

## 8765 端口已被占用

运行 `python app.py --port 9000`。不要把 host 改成 `0.0.0.0`，除非明确理解局域网暴露风险。

## 找不到 Python

- Windows：重新安装 Python 并勾选 Add Python to PATH，或确认 `py -3 --version` 可执行。
- macOS：运行 `python3 --version`；如未安装，可从 Python 官方发行版或包管理器安装。

## jieba 安装失败

确认首次安装时网络可用，升级 pip 后重试：`python -m pip install --upgrade pip`，再运行安装脚本。

## 页面显示基线检索

OWL 文件缺失或解析失败时系统会自动降级。运行 `python app.py --validate` 查看数据报告，确认 `data/health_ontology.owl` 未被改名或损坏。

## 页面显示 Ollama 未连接或模型未下载

核心问答仍可正常使用，只是暂时采用本地确定性顺序。先确认 Ollama 应用已启动，再执行 `ollama list`；清单没有 `qwen3.5:4b` 时运行 `ollama pull qwen3.5:4b`。若不需要模型，可用 `python app.py --no-llm` 启动。

## 页面显示“云端待配置”或缺少 DEEPSEEK_API_KEY

进入【系统状态】，选择“云端 DeepSeek API”和需要的 Flash/Pro 模型，在密码框中粘贴 Key，再点击“载入临时密钥”。页面显示“密钥已载入”表示可以尝试首次调用；它不等于 Key/余额已被云端验证。密钥只存当前 Python 进程，关闭程序后需重新输入。

如果不想每次输入，可在启动软件的同一个终端设置 `DEEPSEEK_API_KEY`，然后重新运行启动脚本。不要把 Key 写进 `settings.json`、JavaScript、截图或提交文件。如果仍失败，在“系统状态”查看是无效 Key、余额不足、限流还是网络错误。所有情况均会自动回退本地回答。

macOS/Linux：`export DEEPSEEK_API_KEY="sk-..."`；Windows PowerShell：`$env:DEEPSEEK_API_KEY="sk-..."`。

## 如何停止软件

回到正在显示 `[HTTP]` 日志的终端按 `Control/Ctrl + C`。macOS 和 Windows 均可直接关闭该终端窗口；关闭 Ollama 应用只会停用模型，不会替代停止本软件。

## 追问仍重复刚刚试过的方案

请确认是在同一个【对话】中连续提问，并尽量明确说出已尝试的动作，例如“已经做了扭转拉伸，但还是疼”。回答首层应显示“替代建议 · 已排除尝试过的方案”；展开“系统为什么这样回答”可核对已尝试/排除编号。只说“这个不管用”时需要启用且正确配置 Ollama 或 DeepSeek 以消解代词；模型不可用时系统不会猜测具体编号。

## 数据校验失败

不要直接在原 CSV/OWL 上试错。先复制备份，再根据错误检查字段名、重复 ID、source_id、concept_id 和关系目标。

## 如何完全清空本机问答记录

关闭程序后删除 `runtime/health_qa.sqlite3` 和 `logs/audit.jsonl`。这些文件只包含本地运行记录，不影响知识数据。
