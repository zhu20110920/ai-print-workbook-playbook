# Showcase 脱敏视觉展示说明

本目录用于展示本工作流产出的脱敏印刷排版效果（零校名、零第三方版权教材原文）。

## 已上线展示图

- [`01_print_layout_showcase.png`](./01_print_layout_showcase.png)
  - **展示内容**：双页拼版预览——左侧为 **25 行 × 2 栏紧凑英式音标词表（开源 NGSL 1.2，CC BY-SA 4.0，0 截断）+ 8 词拼写默写区**；右侧为 **语法导向微写作区（标准 `8.0mm` 手写行距）+ `Daily Reflection` 每日复盘框**。
  - **合规状态**：已脱敏（无校名、无版权原文、100% 纯黑白内页）。
  - **可复现对照**：本仓库 [`examples/minimal_workbook.pdf`](../examples/minimal_workbook.pdf) 提供了同规格的最小 4 页可运行闭环。

## 后续计划补充的对比图（可选）

1. `02_cover_before_vs_after.png`：早期 HTML 简陋封面 vs 多模态生图 + A4 边缘延展无损替换终版封面的左右对比。
2. `03_tail_page_fix.png`：重构前 18% 孤立尾巴页 vs 添加 `break-before: page` 后 80%+ 饱满度末页的实测对比。
3. `04_monochrome_chart_spec.png`：复杂统计图从彩色降级为 5 种黑白纹理（纯黑/深灰/斜纹/点纹/浅灰白框）的高辨识度示例。

## 新增截图合规自查

- [ ] 是否已移除/替换所有真实学校名称与内部部门抬头？
- [ ] 是否避开了商业教材/真题原文及完整套题？
- [ ] 是否未提交任何受版权保护的教材 PDF 或下载直链？
