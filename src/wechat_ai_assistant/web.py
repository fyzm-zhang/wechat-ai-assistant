"""轻量本地 Web 工作台（纯标准库 http.server，零额外外部依赖）。"""

from __future__ import annotations

from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import unquote, urlparse
import webbrowser

from . import __version__
from .ai_detector import audit_article
from .config import AppConfig
from .llm import STYLE_PROMPTS
from .pipeline import PipelineOptions, run_pipeline
from .wechat_html import DEFAULT_THEME, WECHAT_THEMES, render_wechat_article_fragment


STYLE_LABELS: Dict[str, str] = {
    "warm": "温暖口语（warm）",
    "sharp": "犀利观点（sharp）",
    "story": "故事叙述（story）",
    "tech": "科技解读（tech）",
}

SAMPLE_ARTICLE = """在当今社会，随着科技的不断发展，人工智能正在赋能各行各业，扮演着重要角色。
值得注意的是，AI 写作是一把双刃剑。首先，它能够显著提升创作效率；其次，它带来了前所未有的内容生产力；最后，不可否认的是，很多 AI 生成的公众号文章读起来依然有很重的塑料味。

总而言之，综上所述，创作者需要找到合适的抓手，打通内容表达的底层逻辑，才能写出真正打动读者的好文章。"""


def _json_bytes(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _build_index_html() -> str:
    """构建单页本地 Web 工作台 HTML。"""
    style_options = "\n".join(
        f'<option value="{k}">{STYLE_LABELS.get(k, k)}</option>'
        for k in sorted(STYLE_PROMPTS.keys())
    )
    theme_options = "\n".join(
        f'<option value="{t.key}"{" selected" if t.key == DEFAULT_THEME else ""}>'
        f"{t.name}（{t.key}）- {t.description}</option>"
        for t in WECHAT_THEMES.values()
    )
    sample_json = json.dumps(SAMPLE_ARTICLE, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>WeChat AI Assistant v{__version__} · 公众号创作工作台</title>
  <style>
    :root {{
      --bg: #f4f6f8;
      --card: #ffffff;
      --border: #e5e7eb;
      --text: #1f2937;
      --muted: #6b7280;
      --primary: #07c160;
      --primary-dark: #05964b;
      --danger: #dc2626;
      --warn: #d97706;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    header {{
      background: var(--card);
      border-bottom: 1px solid var(--border);
      padding: 14px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .brand h1 {{
      margin: 0;
      font-size: 18px;
      font-weight: 700;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      background: #ecfdf5;
      color: #047857;
    }}
    .env-status {{
      font-size: 12.5px;
      color: var(--muted);
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
    }}
    .layout {{
      max-width: 1320px;
      margin: 20px auto;
      padding: 0 18px 40px;
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
      align-items: start;
    }}
    @media (max-width: 960px) {{
      .layout {{ grid-template-columns: 1fr; }}
    }}
    .panel {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
      box-shadow: 0 2px 10px rgba(0,0,0,0.03);
    }}
    .panel-title {{
      margin: 0 0 12px;
      font-size: 15px;
      font-weight: 700;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    textarea {{
      width: 100%;
      min-height: 300px;
      padding: 12px 14px;
      border: 1px solid #d1d5db;
      border-radius: 8px;
      font-size: 14px;
      line-height: 1.7;
      resize: vertical;
      font-family: inherit;
    }}
    textarea:focus {{
      outline: none;
      border-color: var(--primary);
      box-shadow: 0 0 0 3px rgba(7, 193, 96, 0.12);
    }}
    .controls {{
      margin-top: 14px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }}
    .field label {{
      display: block;
      font-size: 12.5px;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    select, input[type="number"] {{
      width: 100%;
      padding: 8px 10px;
      border: 1px solid #d1d5db;
      border-radius: 8px;
      font-size: 13.5px;
      background: #fff;
    }}
    .checks {{
      margin-top: 12px;
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 13px;
      color: #374151;
    }}
    .checks label {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      cursor: pointer;
    }}
    .actions {{
      margin-top: 16px;
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
    }}
    .btn {{
      border: 1px solid #d1d5db;
      background: #fff;
      color: var(--text);
      padding: 9px 14px;
      border-radius: 8px;
      font-size: 13.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .btn:hover {{ background: #f9fafb; }}
    .btn-primary {{
      background: var(--primary);
      border-color: var(--primary);
      color: #fff;
    }}
    .btn-primary:hover {{ background: var(--primary-dark); }}
    .btn:disabled {{
      opacity: 0.55;
      cursor: not-allowed;
    }}
    .status-line {{
      margin-top: 10px;
      font-size: 13px;
      color: var(--muted);
      min-height: 20px;
    }}
    .audit-card {{
      border: 1px solid #e5e7eb;
      border-radius: 10px;
      padding: 12px 14px;
      background: #fafafa;
      margin-bottom: 14px;
    }}
    .score-row {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .score-num {{
      font-size: 24px;
      font-weight: 800;
      color: var(--primary-dark);
    }}
    .tags {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }}
    .tag {{
      font-size: 12px;
      padding: 2px 8px;
      border-radius: 6px;
      background: #eef2ff;
      color: #3730a3;
    }}
    .tag-ok {{ background: #ecfdf5; color: #047857; }}
    .tag-warn {{ background: #fff7ed; color: #c2410c; }}
    .tabs {{
      display: flex;
      gap: 8px;
      margin-bottom: 12px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 8px;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
    }}
    .tab-group {{
      display: flex;
      gap: 6px;
    }}
    .tab-btn {{
      border: none;
      background: transparent;
      padding: 6px 12px;
      border-radius: 6px;
      font-size: 13px;
      font-weight: 600;
      color: var(--muted);
      cursor: pointer;
    }}
    .tab-btn.active {{
      background: #ecfdf5;
      color: var(--primary-dark);
    }}
    .preview-box {{
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px 18px;
      background: #fff;
      min-height: 260px;
      max-height: 620px;
      overflow-y: auto;
    }}
    .md-box {{
      display: none;
      white-space: pre-wrap;
      font-family: Menlo, Monaco, Consolas, monospace;
      font-size: 13px;
      line-height: 1.65;
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      max-height: 620px;
      overflow-y: auto;
    }}
    .meta-box {{
      margin-bottom: 14px;
      padding: 12px 14px;
      border: 1px solid var(--border);
      border-radius: 10px;
      background: #fcfcfd;
      font-size: 13.5px;
    }}
    .meta-box ul {{
      margin: 6px 0 0;
      padding-left: 18px;
    }}
    .warning-box {{
      margin-bottom: 12px;
      padding: 10px 12px;
      border-radius: 8px;
      background: #fffbeb;
      border: 1px solid #fde68a;
      color: #92400e;
      font-size: 13px;
    }}
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>🚀 WeChat AI Assistant</h1>
      <span class="badge">v{__version__} 本地工作台</span>
    </div>
    <div id="env-status" class="env-status">正在检测本地配置...</div>
  </header>

  <main class="layout">
    <section class="panel">
      <div class="panel-title">
        <span>✍️ 原文输入</span>
        <button type="button" id="fill-sample-btn" class="btn" style="padding:4px 10px;font-size:12px;">填入示例文章</button>
      </div>
      <textarea id="article-input" placeholder="粘贴你的公众号初稿（支持 Markdown 或纯文本）..."></textarea>

      <div class="controls">
        <div class="field">
          <label for="style-select">润色风格</label>
          <select id="style-select">{style_options}</select>
        </div>
        <div class="field">
          <label for="theme-select">微信公众号排版主题</label>
          <select id="theme-select">{theme_options}</select>
        </div>
        <div class="field">
          <label for="image-count">配图数量（1-8）</label>
          <input id="image-count" type="number" min="1" max="8" value="3" />
        </div>
        <div class="field">
          <label for="orientation-select">配图方向</label>
          <select id="orientation-select">
            <option value="landscape" selected>横图（推荐公众号）</option>
            <option value="portrait">竖图</option>
            <option value="squarish">方图</option>
          </select>
        </div>
      </div>

      <div class="checks">
        <label><input type="checkbox" id="opt-polish" checked /> 去 AI 味润色</label>
        <label><input type="checkbox" id="opt-metadata" checked /> 生成标题与摘要</label>
        <label><input type="checkbox" id="opt-images" checked /> Unsplash 实拍配图</label>
        <label><input type="checkbox" id="opt-dryrun" /> Dry-Run 预览（免 API Key）</label>
      </div>

      <div class="actions">
        <button type="button" id="audit-btn" class="btn">🩺 免费去 AI 味体检</button>
        <button type="button" id="run-btn" class="btn btn-primary">✨ 开始润色与微信排版</button>
      </div>
      <div id="status-line" class="status-line"></div>
    </section>

    <section class="panel">
      <div class="panel-title">
        <span>📤 体检与排版输出</span>
        <button type="button" id="copy-wechat-btn" class="btn btn-primary" disabled>一键复制公众号排版</button>
      </div>

      <div id="warnings-area"></div>
      <div id="audit-area"></div>
      <div id="meta-area"></div>

      <div class="tabs">
        <div class="tab-group">
          <button type="button" class="tab-btn active" data-tab="preview">微信排版预览</button>
          <button type="button" class="tab-btn" data-tab="markdown">Markdown 源码</button>
        </div>
        <span id="copy-feedback" style="font-size:12.5px;color:#05964b;"></span>
      </div>

      <div id="preview-box" class="preview-box">
        <p style="color:#9ca3af;margin:0;">点击左侧「免费去 AI 味体检」或「开始润色与微信排版」，结果将在这里实时呈现。</p>
      </div>
      <pre id="md-box" class="md-box"></pre>
    </section>
  </main>

  <script>
    const SAMPLE_ARTICLE = {sample_json};
    const articleInput = document.getElementById("article-input");
    const statusLine = document.getElementById("status-line");
    const auditArea = document.getElementById("audit-area");
    const metaArea = document.getElementById("meta-area");
    const warningsArea = document.getElementById("warnings-area");
    const previewBox = document.getElementById("preview-box");
    const mdBox = document.getElementById("md-box");
    const copyWechatBtn = document.getElementById("copy-wechat-btn");
    const copyFeedback = document.getElementById("copy-feedback");

    function escapeHtml(str) {{
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }}

    fetch("/api/meta")
      .then((r) => r.json())
      .then((meta) => {{
        const envEl = document.getElementById("env-status");
        const llmBadge = meta.has_openai_key ? "✅ 已配置 LLM Key" : "⚠️ 未配置 LLM Key（可用免费体检 / Dry-Run）";
        const imgBadge = meta.has_unsplash_key ? "✅ 已配置 Unsplash" : "ℹ️ 未配置 Unsplash";
        envEl.innerHTML = `<span>模型：<strong>${{escapeHtml(meta.model)}}</strong></span><span>${{llmBadge}}</span><span>${{imgBadge}}</span>`;
        if (!meta.has_openai_key) {{
          document.getElementById("opt-dryrun").checked = true;
        }}
      }})
      .catch(() => {{}});

    document.getElementById("fill-sample-btn").addEventListener("click", () => {{
      articleInput.value = SAMPLE_ARTICLE;
      statusLine.textContent = "已填入示例文章，可直接点击「免费去 AI 味体检」体验。";
    }});

    document.querySelectorAll(".tab-btn").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const isPreview = btn.dataset.tab === "preview";
        previewBox.style.display = isPreview ? "block" : "none";
        mdBox.style.display = isPreview ? "none" : "block";
      }});
    }});

    function renderSingleAudit(m) {{
      const hits = Object.entries(m.cliche_hits || {{}})
        .map(([k, v]) => `<span class="tag tag-warn">${{escapeHtml(k)}} ×${{v}}</span>`)
        .join("");
      const tips = (m.suggestions || []).map((s) => `<li>${{escapeHtml(s)}}</li>`).join("");
      auditArea.innerHTML = `
        <div class="audit-card">
          <div class="score-row">
            <div><strong>🩺 去 AI 味体检结果</strong>（0-100，越低越自然）</div>
            <div class="score-num">${{m.ai_score}} 分 · ${{escapeHtml(m.grade)}}</div>
          </div>
          <div style="font-size:13px;color:#4b5563;margin-top:6px;">
            有效字数：${{m.char_count}} 字 · 预计阅读 ${{m.estimated_read_minutes}} 分钟 · 长句占比 ${{Math.round((m.long_sentence_ratio || 0) * 100)}}%
          </div>
          ${{hits ? `<div class="tags">${{hits}}</div>` : ""}}
          ${{tips ? `<ul style="margin:8px 0 0;padding-left:18px;font-size:13px;color:#374151;">${{tips}}</ul>` : ""}}
        </div>`;
    }}

    function renderAuditComparison(c) {{
      const removed = (c.removed_cliches || [])
        .map((w) => `<span class="tag tag-ok">已清除：${{escapeHtml(w)}}</span>`)
        .join("");
      const remain = (c.remaining_cliches || [])
        .map((w) => `<span class="tag tag-warn">仍残留：${{escapeHtml(w)}}</span>`)
        .join("");
      auditArea.innerHTML = `
        <div class="audit-card">
          <div class="score-row">
            <div><strong>🩺 润色前后去 AI 味对比</strong></div>
            <div class="score-num">${{c.before.ai_score}} → ${{c.after.ai_score}}（${{escapeHtml(c.after.grade)}}）</div>
          </div>
          <div style="font-size:13px;color:#4b5563;margin-top:6px;">
            ${{escapeHtml(c.summary_text)}} 约 ${{c.after.char_count}} 字，预计阅读 ${{c.after.estimated_read_minutes}} 分钟。
          </div>
          ${{(removed || remain) ? `<div class="tags">${{removed}}${{remain}}</div>` : ""}}
        </div>`;
    }}

    document.getElementById("audit-btn").addEventListener("click", async () => {{
      const text = articleInput.value.trim();
      if (!text) {{
        statusLine.textContent = "请先粘贴文章内容。";
        return;
      }}
      statusLine.textContent = "正在执行本地去 AI 味体检...";
      warningsArea.innerHTML = "";
      metaArea.innerHTML = "";
      try {{
        const resp = await fetch("/api/audit", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            article_text: text,
            theme: document.getElementById("theme-select").value
          }})
        }});
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "体检失败");
        renderSingleAudit(data.metrics);
        previewBox.innerHTML = data.html_fragment || "";
        mdBox.textContent = text;
        copyWechatBtn.disabled = !data.html_fragment;
        statusLine.textContent = "体检完成（纯本地计算，未消耗 API 额度）。";
      }} catch (err) {{
        statusLine.textContent = "错误：" + err.message;
      }}
    }});

    document.getElementById("run-btn").addEventListener("click", async () => {{
      const text = articleInput.value.trim();
      if (!text) {{
        statusLine.textContent = "请先粘贴文章内容。";
        return;
      }}
      const runBtn = document.getElementById("run-btn");
      runBtn.disabled = true;
      statusLine.textContent = "正在润色、生成标题与排版，请稍候...";
      warningsArea.innerHTML = "";
      metaArea.innerHTML = "";
      try {{
        const resp = await fetch("/api/process", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            article_text: text,
            style: document.getElementById("style-select").value,
            theme: document.getElementById("theme-select").value,
            image_count: Number(document.getElementById("image-count").value || 3),
            orientation: document.getElementById("orientation-select").value,
            enable_polish: document.getElementById("opt-polish").checked,
            enable_metadata: document.getElementById("opt-metadata").checked,
            enable_images: document.getElementById("opt-images").checked,
            dry_run: document.getElementById("opt-dryrun").checked
          }})
        }});
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "处理失败");

        if (data.warnings && data.warnings.length) {{
          warningsArea.innerHTML = `<div class="warning-box">${{data.warnings.map(escapeHtml).join("<br/>")}}</div>`;
        }}
        if (data.audit) {{
          renderAuditComparison(data.audit);
        }}
        if (data.metadata && ((data.metadata.titles && data.metadata.titles.length) || data.metadata.summary)) {{
          const titlesHtml = (data.metadata.titles || []).map((t) => `<li>${{escapeHtml(t)}}</li>`).join("");
          const summaryHtml = data.metadata.summary ? `<div style="margin-top:8px;"><strong>推荐摘要：</strong>${{escapeHtml(data.metadata.summary)}}</div>` : "";
          metaArea.innerHTML = `<div class="meta-box"><strong>🏷️ 推荐标题与摘要</strong><ul>${{titlesHtml}}</ul>${{summaryHtml}}</div>`;
        }}
        previewBox.innerHTML = data.html_fragment || "";
        mdBox.textContent = data.markdown || "";
        copyWechatBtn.disabled = !data.html_fragment;
        statusLine.textContent = "处理完成！已同步导出至本地输出目录：" + (data.output_dir || "./output");
      }} catch (err) {{
        statusLine.textContent = "处理失败：" + err.message;
      }} finally {{
        runBtn.disabled = false;
      }}
    }});

    copyWechatBtn.addEventListener("click", () => {{
      const contentEl = previewBox.querySelector("#wechat-article-content") || previewBox;
      if (navigator.clipboard && window.ClipboardItem) {{
        const htmlBlob = new Blob([contentEl.outerHTML], {{ type: "text/html" }});
        const textBlob = new Blob([contentEl.innerText], {{ type: "text/plain" }});
        navigator.clipboard.write([
          new ClipboardItem({{ "text/html": htmlBlob, "text/plain": textBlob }})
        ]).then(() => {{
          copyFeedback.textContent = "已复制，直接去微信公众号后台粘贴！";
          setTimeout(() => {{ copyFeedback.textContent = ""; }}, 2800);
        }}).catch(() => fallbackCopy(contentEl));
      }} else {{
        fallbackCopy(contentEl);
      }}
    }});

    function fallbackCopy(node) {{
      const sel = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(node);
      sel.removeAllRanges();
      sel.addRange(range);
      const ok = document.execCommand("copy");
      sel.removeAllRanges();
      copyFeedback.textContent = ok ? "已复制，直接去微信公众号后台粘贴！" : "请手动全选预览正文复制";
      setTimeout(() => {{ copyFeedback.textContent = ""; }}, 2800);
    }}
  </script>
</body>
</html>
"""


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    config: Optional[AppConfig] = None,
) -> ThreadingHTTPServer:
    """创建本地 Web 工作台 HTTP 服务器实例（便于生产运行与测试注入）。"""
    base_config = config or AppConfig.from_env()
    index_bytes = _build_index_html().encode("utf-8")

    class WorkbenchHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # 保持终端输出整洁
            return

        def _send_bytes(
            self,
            content: bytes,
            content_type: str,
            status: int = HTTPStatus.OK,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(min(length, 2 * 1024 * 1024))
            try:
                data = json.loads(raw.decode("utf-8"))
                return data if isinstance(data, dict) else {}
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"请求体不是有效的 JSON：{exc}") from exc

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                self._send_bytes(index_bytes, "text/html; charset=utf-8")
                return

            if path == "/api/meta":
                payload = {
                    "version": __version__,
                    "model": base_config.openai_model,
                    "has_openai_key": bool(base_config.openai_api_key),
                    "has_unsplash_key": bool(base_config.unsplash_access_key),
                    "has_pexels_key": bool(base_config.pexels_api_key),
                    "styles": sorted(STYLE_PROMPTS.keys()),
                    "image_providers": ["auto", "unsplash", "pexels"],
                    "themes": [
                        {"key": t.key, "name": t.name, "description": t.description}
                        for t in WECHAT_THEMES.values()
                    ],
                }
                self._send_bytes(_json_bytes(payload), "application/json; charset=utf-8")
                return

            if path.startswith("/outputs/"):
                rel = unquote(path[len("/outputs/") :]).lstrip("/")
                root = base_config.output_dir.resolve()
                target = (root / rel).resolve()
                try:
                    target.relative_to(root)
                except ValueError:
                    self._send_bytes(
                        _json_bytes({"error": "非法路径访问"}),
                        "application/json; charset=utf-8",
                        HTTPStatus.FORBIDDEN,
                    )
                    return
                if not target.is_file():
                    self._send_bytes(
                        _json_bytes({"error": "文件不存在"}),
                        "application/json; charset=utf-8",
                        HTTPStatus.NOT_FOUND,
                    )
                    return
                mime, _ = mimetypes.guess_type(str(target))
                self._send_bytes(target.read_bytes(), mime or "application/octet-stream")
                return

            self._send_bytes(
                _json_bytes({"error": "Not Found"}),
                "application/json; charset=utf-8",
                HTTPStatus.NOT_FOUND,
            )

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                body = self._read_json_body()
            except ValueError as exc:
                self._send_bytes(
                    _json_bytes({"error": str(exc)}),
                    "application/json; charset=utf-8",
                    HTTPStatus.BAD_REQUEST,
                )
                return

            if path == "/api/audit":
                article_text = str(body.get("article_text") or "").strip()
                if not article_text:
                    self._send_bytes(
                        _json_bytes({"error": "文章内容不能为空。"}),
                        "application/json; charset=utf-8",
                        HTTPStatus.BAD_REQUEST,
                    )
                    return
                theme = str(body.get("theme") or DEFAULT_THEME)
                metrics = audit_article(article_text)
                html_fragment = render_wechat_article_fragment(article_text, theme_name=theme)
                self._send_bytes(
                    _json_bytes(
                        {
                            "metrics": asdict(metrics),
                            "html_fragment": html_fragment,
                        }
                    ),
                    "application/json; charset=utf-8",
                )
                return

            if path == "/api/process":
                article_text = str(body.get("article_text") or "").strip()
                if not article_text:
                    self._send_bytes(
                        _json_bytes({"error": "文章内容不能为空。"}),
                        "application/json; charset=utf-8",
                        HTTPStatus.BAD_REQUEST,
                    )
                    return

                style = str(body.get("style") or "warm")
                if style not in STYLE_PROMPTS:
                    style = "warm"
                theme = str(body.get("theme") or DEFAULT_THEME)
                if theme not in WECHAT_THEMES:
                    theme = DEFAULT_THEME

                try:
                    image_count = max(1, min(int(body.get("image_count", 3)), 8))
                except (TypeError, ValueError):
                    image_count = 3

                orientation = str(body.get("orientation") or "landscape")
                if orientation not in ("landscape", "portrait", "squarish"):
                    orientation = "landscape"

                image_provider = str(body.get("image_provider") or "auto")
                if image_provider not in ("auto", "unsplash", "pexels"):
                    image_provider = "auto"

                options = PipelineOptions(
                    style=style,
                    image_count=image_count,
                    orientation=orientation,
                    image_provider=image_provider,
                    wechat_theme=theme,
                    enable_polish=bool(body.get("enable_polish", True)),
                    enable_images=bool(body.get("enable_images", True)),
                    enable_metadata=bool(body.get("enable_metadata", True)),
                    enable_wechat_html=True,
                    enable_audit=True,
                    dry_run=bool(body.get("dry_run", False)),
                )

                try:
                    result = run_pipeline(
                        article_text=article_text,
                        config=base_config,
                        options=options,
                    )
                except Exception as exc:
                    self._send_bytes(
                        _json_bytes({"error": str(exc)}),
                        "application/json; charset=utf-8",
                        HTTPStatus.BAD_REQUEST,
                    )
                    return

                html_fragment = render_wechat_article_fragment(
                    markdown_text=result.polished_article,
                    theme_name=theme,
                    images=result.images,
                    output_dir=result.output_dir,
                )
                # 将相对图片路径转为 /outputs/ URL 以便 Web 工作台实时展示图片
                html_fragment = html_fragment.replace('src="images/', 'src="/outputs/images/')

                payload = {
                    "output_dir": str(result.output_dir),
                    "markdown": result.markdown_path.read_text(encoding="utf-8"),
                    "polished_article": result.polished_article,
                    "html_fragment": html_fragment,
                    "metadata": asdict(result.metadata),
                    "audit": asdict(result.audit) if result.audit else None,
                    "warnings": result.warnings,
                }
                self._send_bytes(_json_bytes(payload), "application/json; charset=utf-8")
                return

            self._send_bytes(
                _json_bytes({"error": "Not Found"}),
                "application/json; charset=utf-8",
                HTTPStatus.NOT_FOUND,
            )

    return ThreadingHTTPServer((host, port), WorkbenchHandler)


def serve_web(
    host: str = "127.0.0.1",
    port: int = 8765,
    config: Optional[AppConfig] = None,
    open_browser: bool = True,
) -> None:
    """启动本地 Web 工作台直到用户按 Ctrl+C 退出。"""
    server = create_server(host=host, port=port, config=config)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"🌐 WeChat AI Assistant 本地工作台已启动：{url}")
    print("   按 Ctrl+C 停止服务。")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 已停止本地 Web 工作台。")
    finally:
        server.server_close()
