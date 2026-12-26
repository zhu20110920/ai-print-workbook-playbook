# AI Print-First Workbook Publishing Playbook
**多模型协同与自动化质检驱动的印刷级长文档出版工作流**

[English Version (README_EN.md)](./README_EN.md) | [工程踩坑与复盘日志 (POSTMORTEM.md)](./docs/POSTMORTEM.md) | [脱敏提示词源码库 (prompts/)](./prompts/) | [自动化质检脚本 (scripts/)](./scripts/pdf_qa_audit.py)

> 用双账号解耦架构（规划/审计 + 批量渲染）+ 多模态视觉补齐 + Python 自动化像素/文本质检，单人端到端交付 **3 个能力层级、36 个学习日、140 页印刷级 A4 纸质学习手册**（彩色满版封面 + 100% 纯黑白内页 + 无损流压缩）。

---

## 项目背景与量化战绩 (Project Metrics)

大多数人使用 AI 生成超过 15 页的长文档时，都会遇到上下文污染、后半程内容注水、跨页排版撕裂、隐性透题以及 HTML 封面简陋等典型崩溃问题。

本项目沉淀了一套在真实大规模纸质教辅制作中跑通的 **Multi-Model & Cross-Account Publishing Workflow**。本仓库不包含任何受版权保护的第三方教材原文或校内专有文件，仅开源可 100% 复用的**架构方法论、脱敏元提示词、工程踩坑复盘与 Python 自动化 PDF 质检工具**。

| 交付维度 | 实测指标 | 工程验收结果 |
| :--- | :--- | :--- |
| **总交付规模** | 3 册分层手册（44 页 / 50 页 / 46 页）= **140 页** | 全部满足偶数页装订要求与 ≤55 页红线 |
| **结构化词汇工程** | 累计超 **1,350 词**（分层防重切片 + 英式音标 + 搭配） | Python 校验 **0 重复**、**0 省略号截断** |
| **印刷色彩红线** | 第 1 页 300 DPI 全彩满版封面 + 内页纯黑白灰度 | 全 137 页内页 RGB 像素审计 **0 彩色像素违规** |
| **页面饱满度治理** | 消除 18%–35% 孤立尾巴页，重构手写区换页节奏 | 全册内页版心填充度达 **59.3%–93.6%** |
| **无损体积优化** | 定位底层未压缩内容流与 ASCII85 封装膨胀 | 单册体积 **12.89 MB → 5.07 MB（-60.7%）**，像素差值 `0` |

---

## 脱敏排版效果预览 (Print-First Visual Showcase)

> 下方展示页严格采用开源词表（NGSL 1.2，CC BY-SA 4.0）与 100% 原创微写作/每日复盘模板，零校名、零第三方版权原文。直观呈现：**25 行 × 2 栏紧凑英式音标词表（0 截断）+ 8mm 标准手写行距 + 100% 纯黑白印刷规范**。

![Print-First Layout Showcase](./showcase/01_print_layout_showcase.png)

---

## 核心架构：单主线总控 + 跨账号执行解耦 (Architecture)

为了防止冗长的 HTML 源码与渲染报错撑爆主对话上下文，同时规避单一模型“既当运动员又当裁判”的盲区，流水线采用了**职责分离 + 闭环独立审计**架构：

```mermaid
flowchart TD
    GPT[Phase 0 · 外部检索模型<br/>高效定位公开素材与文件直链] --> Slice[素材预切片与分级<br/>原图硬切片防 AI 幻觉]
    Stakeholder([需求沟通与多轮对齐]) --> Main

    subgraph Acc1 [总控与独立审计节点 · 单主线架构师]
        Main[反向访谈确立顶层规范<br/>顺次生成 Tier A / B / C 定制 Prompt]
        QA[接收 PDF 回传 → 独立代码+视觉复检<br/>抓出漏报硬伤并输出精准 diff 修改指令]
        CoverP[编写多模态封面生成与修订 Prompt]
        Main --> QA
        Main --> CoverP
    end

    Slice --> Acc2
    Main -->|下发结构化指令与防坑红线| Acc2[执行与渲染节点 · 独立任务账号<br/>HTML5/CSS3 @page 渲染 + 150 DPI 逐页自检]
    Acc2 -->|回传学生版 PDF + 源码 + 自检报告| QA
    QA -->|定向修复指令，多轮闭环迭代| Acc2

    CoverP --> IMG[多模态图像模型<br/>生成与精细修订 300 DPI 封面]
    IMG -->|边缘平滑延展适配 A4 + pypdf 无损拼装| Post[终版无损修补与流压缩<br/>pdfplumber 定位 + FlateDecode 重压]
    Acc2 --> Post

    Post --> Final([印刷级终版交付：3 册 / 140 页 / 0 缺陷])
```

### 为什么这套架构有效？
1. **单主线保梯度，副账号保纯净**：三层提示词在同一条总控主线内顺次产出，天然保持视觉语言、题型体例与难度坡度一致；同时把耗时耗上下文的 HTML 渲染与报错调试甩给执行账号，主线上下文始终保持极高信噪比。
2. **绝不轻信执行端的“自检报告”**：实战中，执行端生成的《质检报告》多次漏报严重问题（如 18% 填充度的孤立尾巴页、手绘 SVG 地图比例尺矛盾、词表 `...` 截断）。将 PDF 跨账号回传总控端做**独立像素与文本审计**，才真正实现零缺陷收口。
3. **规则逐层沉淀（Error-to-Guardrail Loop）**：在 Tier A 踩出的坑（题前剧透、AI 后台话术残留、WeasyPrint `inline-flex` 换行崩坏、孤立尾巴页），在启动 Tier B 和 Tier C 前全部写死为自动化门禁规则，使后两册的首版可用率呈指数级提升。

---

## 仓库目录结构 (Repository Structure)

```text
ai-print-workbook-playbook/
├── README.md                                  # 中文项目总览（本文件）
├── README_EN.md                               # English Overview
├── LICENSE                                    # MIT 开源协议
├── docs/
│   └── POSTMORTEM.md                          # 核心干货：8 大真实翻车现场与工程化修复实录
├── prompts/                                   # 脱敏泛化后的全套可复用元提示词模板
│   ├── 01_master_workbook_generator.md        # 印刷级 HTML/CSS 长文档母版生成模板
│   ├── 02_independent_qa_and_revision.md      # 跨账号独立质检与精准返工指令模板
│   ├── 03_multimodal_cover_edit_and_replace.md# 多模态封面无损修图 + A4 比例适配拼装模板
│   └── 04_pdf_lossless_patch_and_compress.md  # PDF 坐标级文字修补 + 100% 无损流压缩模板
├── scripts/
│   └── pdf_qa_audit.py                        # 可直接运行的 Python PDF 自动化质检与无损压缩工具
└── showcase/
    └── README.md                              # 脱敏视觉对比图放置说明与合规自查清单
```

---

## 快速使用自动化质检脚本 (Quick Start)

仓库内置的 `scripts/pdf_qa_audit.py` 提炼了本次项目中所有核心自动化门禁（页数核验、内页纯黑白 RGB 像素审计、孤立尾巴页填充度检测、违禁后台话术与省略号截断扫描、以及纯无损 `/FlateDecode` 流重压缩）：

```bash
# 安装依赖
pip install pypdf pypdfium2 pillow

# 1. 运行全量印刷级质检审计
python scripts/pdf_qa_audit.py audit your_workbook.pdf --max-pages 55 --min-fill 0.50

# 2. 对 pypdf 拼接/修补后体积暴涨的 PDF 执行 100% 无损内容流重压缩
python scripts/pdf_qa_audit.py compress bloated.pdf optimized_lossless.pdf
```

---

## 版权与隐私合规声明 (Compliance Notice)

- 本项目开源范围严格限定为**多模型编排工作流、通用 HTML/CSS 打印排版规范、脱敏提示词工程模板与 Python 质检脚本**。
- 仓库内**不包含**任何第三方商业出版物（如剑桥系列真题、国家地理教材、商业播客逐字稿等）的原文、习题、音频或下载链接；文中涉及的公开词表方法论仅参考采用 CC BY-SA 4.0 协议的开源词频表（NGSL 1.2）。
- 如复用本工作流制作内部学习资料，请务必使用您拥有合法使用权或采用开源协议的语料素材。
