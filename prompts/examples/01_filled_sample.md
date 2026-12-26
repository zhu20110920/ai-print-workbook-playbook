# Filled Sample: Open Science & Everyday English Starter (Level B)

> 本文件是基于 [01_master_workbook_generator.md](../01_master_workbook_generator.md) 完整填写的脱敏示例，演示每个 `{{PLACEHOLDER}}` 的推荐颗粒度。
> 示例主题为 100% 原创的“开源科普与日常英语入门”，**不含任何真实校名或第三方版权教材原文**。

---

## 占位符映射速查表 (Placeholder Mapping)

| Placeholder | 示例填充值 | 颗粒度建议 |
| :--- | :--- | :--- |
| `{{PROJECT_TITLE}}` | `Open Science & Everyday English Starter` | 简短明确，可直接上封面主标题 |
| `{{TIER_NAME}}` | `Level B · Intermediate Bridge` | 包含层级代号 + 定位副标 |
| `{{MAX_PAGES}}` | `20` | 硬性页数上限（建议预留 2–4 页缓冲） |
| `{{TARGET_PAGE_RANGE}}` | `16–18` | 理想偶数页区间，便于双面胶装 |
| `{{COVER_COLOR_THEME}}` | `#16324F` 深海蓝主色 + `#2A7B88` 青绿点缀 + `#F4F7FA` 浅灰底 | 给出精确 HEX 色值，仅作用于第 1 页封面 |
| `{{HEADER_LEFT}}` | `Demo Open Academy · Level B Workbook` | 单行简洁标识，避免挤压右侧模块名 |
| `{{MODULE_TYPE}}` | `Reading & Writing` / `Listening & Vocabulary` | 保持全册固定 2–3 类模块标签 |
| `{{ATTACHED_ASSET_PACK_MAPPING}}` | `ngsl_1_2_band_b.csv`（开源 NGSL 1.2，CC BY-SA 4.0）+ `open_charts_pack.pdf`（P.1–P.4 自建统计数据） | 写清文件名、协议来源与对应页码 |
| `{{OUTPUT_PREFIX}}` | `open_science_level_b` | 统一英文字母与下划线，便于脚本批处理 |

---

## 完整填参后指令正文 (Ready-to-Send Prompt)

```markdown
# 任务指令：制作《Open Science & Everyday English Starter（Level B · Intermediate Bridge）》独立完整打印版 PDF

请你作为资深教研员与前端排版工程师，独立完成一份**可直接交付图文店印刷装订的 A4 纸质学习手册**。
**重要前提**：本次不需要生成或输出任何《参考答案与解析》PDF，仅专注交付学生版手册、源码与质检报告，学生版内不得出现引导翻阅答案册的措辞。

## 一、核心硬性红线（缺一不可）
1. **总页数红线**：学生版总页数**严格不超过 20 页**（理想控制在 16–18 页，总页数必须为偶数页以适配双面打印装订），全册零空白页、零填充度 `<50%` 的孤立尾巴页、右侧零溢出。
2. **色彩红线（彩色封面 + 100% 纯黑白双色内页）**：
   - **第 1 页（封面）**：全彩满版设计（`@page :first { margin: 0; }`），现代简约学术风，主色调采用 `#16324F` 深海蓝主色 + `#2A7B88` 青绿点缀 + `#F4F7FA` 浅灰底，包含主副标题、层级标识、学生信息栏（姓名 / 班级，不写死具体年份）与部门落款 `Demo Open Academy`。
   - **第 2 页至末页（全部内页）**：**严格使用纯黑白与中性灰度**（仅限 `#000000`、`#222222`、`#555555`、`#CCCCCC`、`#EEEEEE`、`#F7F7F7`），**包括所有裁剪嵌入的图片与矢量图，像素 RGB 差值必须为 0**。
   - **黑白打印语义降级**：严禁依赖红字或彩色高亮标记重点词/图表系列。重点词统一改用 **加粗 + 下划线** 或 **`★` 前缀**；多维统计图统一改用 **纯黑 / 深灰 / 斜纹 / 点纹 / 浅灰** 5 种黑白纹理区分，并同步消除题干中对颜色的指代。
3. **零幻觉、零剧透与零后台话术**：
   - 附件素材包中的统计图表必须直接采用原数据并重绘为黑白 5 纹样 SVG，留足 `viewBox` 边距，严禁编造数据。
   - **零剧透**：审题提示与课前词表搭配中，严禁提前泄露原题填空答案词、专有名词拼写或答案数字；同页挖空词严禁以明文出现在邻句或辅助提示框中。
   - **零后台话术**：学生版全文严禁出现面向出题人或质检流程的元说明（如“详见质检报告”“严守零编造红线”“教研核实”“您指定”“待补图”或 `DRAFT ONLY` 等）。
4. **强制逐页转图视觉验收**：渲染 A4 PDF 后，必须通过脚本将每一页导出为 150 DPI PNG 并逐页审查，零缺陷后再交付。

## 二、HTML/CSS 印刷与手写工程防坑规范
- **页面规格**：A4 纵向（`210mm × 297mm`）；内页页边距建议上 `13mm`、下 `12.5mm`、左（装订侧）`17mm`、右 `12mm`。
- **页眉页脚与双遍目录**：第 2 页起显示细线页眉（左：`Demo Open Academy · Level B Workbook`，右：`Day X | Reading & Writing` 或 `Day X | Listening & Vocabulary`）与页脚（`Page X of N`）；总目录中的每日起始页码必须在最终渲染后双遍校准，确保 100% 吻合。
- **防排版引擎错位（关键）**：
  - 行内填空横线**严禁使用 `inline-flex`**，统一采用 `display: inline` + `display: inline-block; border-bottom: 0.8pt solid #222;`。
  - **严禁出现双重题号**（如 `11 ... 11 ____`），每空仅在横线前标注一次加粗题号。
  - 长阅读正文采用学术双栏排版（`column-count: 2; column-gap: 5mm;`）；`break-inside: avoid` 仅加在单道小题、短表、图表卡片、复盘框上。
  - 每天强制新页起（`break-before: page`）；写作日的完整手写写作区单独起页并与 `Daily Reflection` 排在同一末页，彻底消除孤立尾巴页。
- **手写留白量化**：
  - 写作、听写与反思横线严格使用 `8.0mm` 标准手写行距；
  - 错题复盘表（Error Log）行高 `≥11mm`；词汇摘录表行高 `≥10.5–12mm`；
  - 每日复盘日期栏统一留白为 `Date: ____ / ____`（切勿写死具体月份）；
  - 紧凑双栏词表严格核算列宽（避免 POS 词性跨列挤压与中文释义截断）。

## 三、任务结构与每日内容清单
> 附件说明：`ngsl_1_2_band_b.csv`（开源 NGSL 1.2，CC BY-SA 4.0，已切片第 601–800 词）+ `open_charts_pack.pdf`（P.1–P.4 原创公开科普统计图）。

- **Day 01**（Listening & Vocabulary）：NGSL 601–650 词（25 行 × 2 栏，含英式音标与 ≤7 字中文释义，0 截断）+ 8 词拼写默写区 + 原创科普音频笔记抓取表（主题：*Urban Solar Microgrids*，结构化信息卡 + 4 道情景语法迁移填空）。
- **Day 02**（Reading & Writing）：原创双栏科普短文（约 380 词，主题：*How Wetlands Filter City Rainwater*）+ 6 道事实/推断题 + 错题归因表（行高 `11mm`）+ 独立分页的 12 行 `8.0mm` 微写作区（80 词说明文）与 `Daily Reflection`。
- **Day 03**（Listening & Vocabulary）：NGSL 651–700 词 + 8 词拼写默写区 + 关键数字听记表（主题：*Community Recycling Rates*）+ 5 纹样黑白统计图读图题。
- **Day 04**（Reading & Writing）：原创双栏科普短文（约 400 词，主题：*Pollinators in Urban Parks*）+ 6 道理解题 + 错题归因表 + 12 行 `8.0mm` 写作区与 `Daily Reflection`。

## 四、强制自动化校验 + 全量逐页转图验收门禁
生成 PDF 后，必须跑完以下两道门禁，发现任何问题就地修改源码重渲并复查：
1. **Python 自动化审计**：
   ```bash
   python scripts/pdf_qa_audit.py audit open_science_level_b_学生版.pdf \
     --max-pages 20 \
     --min-fill 0.50 \
     --strict-gray \
     --fail-on-ellipsis \
     --forbidden-words-file examples/forbidden_words.txt \
     --toc-config toc_level_b.json \
     --spoilers-config spoilers_level_b.json
   ```
2. **全量 150 DPI PNG 逐页人工审查（严禁抽查跳页）**：
   从第 1 页到最后一页逐张核对封面、文字锐度、黑白图表纹理与标签防贴边、手写线对齐与字体渲染（零豆腐块）。

## 五、最终交付清单
1. `open_science_level_b_学生版.pdf`
2. `open_science_level_b_源码.html`
3. `open_science_level_b_质检报告.md`（汇总页数、自动化审计日志与逐页修复记录）
```
