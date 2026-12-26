# Minimal Reproducible Example (`examples/`)

本目录提供一个**100% 开源、零版权原文、零校名**的 4 页 A4 印刷级最小闭环示例，方便你开箱复现“HTML 排版渲染 → PDF 自动化严格质检 → 无损流压缩”整条流水线。

## 文件说明

| 文件 | 说明 |
| :--- | :--- |
| `minimal_workbook.html` | 4 页 A4 印刷级 HTML/CSS 源模板（P.1 满版彩封、P.2 目录与 5 纹样黑白 SVG 统计图、P.3 NGSL 1.2 节选 50 词双栏表、P.4 禁用 `inline-flex` 的行内填空 + `8.0mm` 手写线 + 复盘框） |
| `minimal_workbook.pdf` | 由 `minimal_workbook.html` 渲染生成的 4 页 A4 成品 PDF（可直接跑全套门禁） |
| `toc_config.json` | `--toc-config` 示例：验证 P.2 含 `Contents`、P.3 含 `Day 01`、P.4 含 `Day 02` |
| `spoilers_config.json` | `--spoilers-config` 示例：验证 P.4 答案词未以明文提前泄露在同页提示中 |
| `forbidden_words.txt` | `--forbidden-words-file` 示例黑名单模板（每行一词，支持 `#` 注释） |

## 1. 重新渲染 HTML → PDF（可选）

### 方案 A：Chrome / Edge 无头模式（推荐 Windows / macOS / Linux）

```powershell
# Windows (Microsoft Edge)
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" `
  --headless=new --disable-gpu --no-pdf-header-footer `
  --print-to-pdf="examples/minimal_workbook.pdf" `
  "file:///$(Resolve-Path examples/minimal_workbook.html)"

# Windows (Google Chrome)
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --headless=new --disable-gpu --no-pdf-header-footer `
  --print-to-pdf="examples/minimal_workbook.pdf" `
  "file:///$(Resolve-Path examples/minimal_workbook.html)"
```

### 方案 B：WeasyPrint

```bash
pip install weasyprint
weasyprint examples/minimal_workbook.html examples/minimal_workbook.pdf
```

## 2. 一键运行严格质检门禁

```bash
python scripts/pdf_qa_audit.py audit examples/minimal_workbook.pdf \
  --max-pages 10 \
  --min-fill 0.50 \
  --strict-gray \
  --fail-on-ellipsis \
  --forbidden-words-file examples/forbidden_words.txt \
  --toc-config examples/toc_config.json \
  --spoilers-config examples/spoilers_config.json
```

## 3. 一键运行无损流压缩与像素零差值校验

```bash
python scripts/pdf_qa_audit.py compress examples/minimal_workbook.pdf /tmp/minimal_workbook_compressed.pdf
```
