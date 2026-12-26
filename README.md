# 🚀 WeChat AI Assistant — 公众号文章实时配图与去 AI 味润色助手

> 解决 AI 写作“塑料味重”、AI 配图“一眼假”两大痛点：一键完成 **去 AI 味风格润色 + 备选标题/摘要生成 + Unsplash 高清实拍配图与摄影师署名整理**。

![CI](https://github.com/fyzm-zhang/wechat-ai-assistant/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.9%2B-blue?style=flat-square)
![OpenAI Compatible](https://img.shields.io/badge/LLM-OpenAI%20%2F%20DeepSeek%20%2F%20Qwen%20%2F%20Ollama-purple?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## ✨ 核心特性

- **✍️ 4 种公众号润色风格**：内置 `warm`（温暖口语）、`sharp`（犀利观点）、`story`（故事叙述）、`tech`（科技解读），主动去除常见 AI 模板套话，适配微信手机端短段落阅读节奏。
- **🌐 轻量本地 Web 工作台（v0.5 新增）**：纯 Python 标准库内置，零额外重依赖；运行 `python main.py --web` 即可在浏览器中粘贴文章、免费去 AI 味体检、切换风格与排版主题，并一键复制富文本进微信公众号后台。
- **🩺 去 AI 味体检评分与改写对比（v0.4 新增）**：内置纯本地规则诊断引擎，自动扫描高频 AI 套话、长句/超长段落占比与模板结构，输出 **0–100 AI 味指数**、润色前后降分对比、已清除/残留套话标签与预估阅读时长；并支持 `--audit-only` 免费本地体检（无需 API Key）。
- **🎨 微信公众号一键排版 HTML 导出（v0.3 新增）**：内置 4 套精排主题——`emerald`（极简青）、`business`（商务蓝）、`warm`（温暖橙）、`tech`（科技深灰），自动生成带内联样式的 `article_wechat.html`，按建议位置智能嵌入高清配图与摄影师署名，浏览器打开后点「一键复制公众号排版」即可直接粘贴进微信后台。
- **🏷️ 标题与摘要助手**：自动生成 3 个不同切入角度的备选标题（悬念 / 痛点 / 干货）与 50 字以内公众号摘要。
- **📸 多图源实拍配图 + 自动兜底（v0.6 增强）**：同时支持 **Unsplash** 与 **Pexels** 免费高清摄影图库，支持 `--image-provider auto/unsplash/pexels`；主图源未配置、无结果或网络失败时自动切换备用图源，自动去重并按协议整理摄影师署名。
- **🗂️ 批量目录处理（v0.6 新增）**：`-i` 直接传入文件夹路径即可批量处理整目录的 `.md` / `.txt` 文章，自动按文章名分子目录输出并生成全局汇总 `batch_report.json`；搭配 `--audit-only` 可一键批量体检。
- **🔌 兼容主流国内外大模型**：不绑定单一模型，配置 `OPENAI_BASE_URL` 即可无缝切换 **OpenAI / DeepSeek / 通义千问 / Kimi / 智谱 GLM / 本地 Ollama**。
- **📦 开箱即用的排版产物**：自动输出一键复制排版页 `article_wechat.html`、结构化 `article_polished.md`、`report.json` 与高清图文件夹（并兼容旧版 `润色后文章.txt`）。

---

## 📁 项目结构

```text
wechat-ai-assistant/
├── main.py                        # 兼容入口（支持直接 python main.py）
├── pyproject.toml                 # 项目元信息与 wechat-ai 命令配置
├── requirements.txt               # Python 依赖
├── .env.example                   # 环境变量配置模板
├── examples/
│   └── sample_article.md          # 示例文章，方便快速试跑
├── src/wechat_ai_assistant/
│   ├── config.py                  # 配置加载与校验
│   ├── llm.py                     # OpenAI 兼容模型封装（润色/标题/视觉词提取）
│   ├── ai_detector.py             # 去 AI 味体检评分与润色前后对比引擎
│   ├── images.py                  # Unsplash 搜索下载与署名整理
│   ├── wechat_html.py             # 微信公众号多主题内联样式 HTML 排版渲染
│   ├── web.py                     # 轻量本地 Web 可视化工作台（零额外依赖）
│   ├── pipeline.py                # 端到端编排与 Markdown/HTML/JSON 产物导出
│   └── cli.py                     # 命令行参数解析与多行交互输入
└── tests/
    ├── test_pipeline.py           # 流水线与图库单元测试
    ├── test_wechat_html.py        # 微信排版渲染与插图单元测试
    ├── test_ai_detector.py        # 去 AI 味体检评分与对比单元测试
    └── test_web.py                # 本地 Web 工作台 HTTP 接口单元测试
```

---

## 🛠️ 快速开始

### 1. 克隆项目并安装依赖

```bash
git clone https://github.com/fyzm-zhang/wechat-ai-assistant.git
cd wechat-ai-assistant
pip install -r requirements.txt
```

> 可选：如果想在任意目录直接使用 `wechat-ai` 命令，可执行 `pip install -e .`

### 2. 配置环境变量

复制 `.env.example` 为 `.env`，并填入你的 API Key：

```bash
cp .env.example .env
```

常见大模型配置参考（填写到 `.env` 中）：

| 服务商 | `OPENAI_BASE_URL` | `OPENAI_MODEL` 示例 |
| :--- | :--- | :--- |
| **OpenAI 官方** | 留空 | `gpt-4o-mini` |
| **DeepSeek** | `https://api.deepseek.com/v1` | `deepseek-chat` |
| **通义千问 (DashScope)** | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| **Kimi (Moonshot)** | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| **本地 Ollama** | `http://localhost:11434/v1` | `qwen2.5:7b` |

配图密钥 `UNSPLASH_ACCESS_KEY` 可在 [Unsplash Developers](https://unsplash.com/developers) 免费申请；如果暂不配置，程序也会保留配图关键词建议并正常完成文章润色。

### 3. 运行示例

```bash
# 0）启动本地 Web 可视化工作台（默认 http://127.0.0.1:8765，支持免费体检与一键复制微信排版）
python main.py --web

# 1）无 API Key 先免费做一次本地去 AI 味体检评分
python main.py -i examples/sample_article.md --audit-only

# 2）无 API Key 体验完整输出结构（Dry-Run 预览模式）
python main.py -i examples/sample_article.md --dry-run

# 3）处理本地文章（默认温暖口语风格 + 极简青排版 + 3 张横图）
python main.py -i examples/sample_article.md

# 4）指定犀利观点风格 + 商务蓝微信排版主题 + 下载 4 张配图
python main.py -i examples/sample_article.md -s sharp -t business -n 4 -o ./output/issue01

# 5）科技解读风格 + 科技深灰排版主题
python main.py -i examples/sample_article.md -s tech -t tech

# 6）仅润色正文，跳过配图（如需跳过 HTML 排版或体检可加 --no-html / --no-audit）
python main.py -i examples/sample_article.md --no-images

# 7）批量处理整个草稿目录（或加 --audit-only 批量免费体检）
python main.py -i ./drafts -o ./output_batch --image-provider auto

# 8）交互式多行粘贴文章（输入 END 或 Ctrl+D 结束）
python main.py
```

---

## 📤 输出产物说明

运行完成后，输出目录（默认 `./output/`）包含：

```text
output/
├── article_wechat.html   # 微信公众号一键排版预览页（内联样式，浏览器打开一键复制粘贴进微信后台）
├── article_polished.md   # 含推荐标题、摘要、润色正文、配图预览与摄影师署名
├── 润色后文章.txt          # 纯文本润色正文（兼容旧版脚本）
├── report.json           # 结构化运行报告（模型、主题、关键词、图片路径、告警信息）
└── images/
    ├── 01_minimalist_desk_coffee.jpg
    └── ...
```

---

## 🧪 运行测试

```bash
python -m unittest discover -s tests -v
```

---

## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 开源。使用 Unsplash 下载的摄影图片时，请遵守 [Unsplash License](https://unsplash.com/license) 并保留摄影师署名信息。
