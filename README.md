# AI Print-First Workbook Publishing Playbook
**多模型协同与自动化质检驱动的印刷级长文档出版工作流**

[![CI](https://github.com/zhu20110920/ai-print-workbook-playbook/actions/workflows/ci.yml/badge.svg)](https://github.com/zhu20110920/ai-print-workbook-playbook/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)

[English Version (README_EN.md)](./README_EN.md) | [工程踩坑与复盘日志 (POSTMORTEM.md)](./docs/POSTMORTEM.md) | [脱敏提示词源码库 (prompts/)](./prompts/) | [最小可复现示例 (examples/)](./examples/) | [自动化质检脚本 (scripts/)](./scripts/pdf_qa_audit.py)

> 用双账号解耦架构（规划/审计 + 批量渲染）+ 多模态视觉补齐 + Python 自动化像素/文本质检，单人端到端交付 **3 个能力层级、36 个学习日、140 页印刷级 A4 纸质学习手册**（彩色满版封面 + 100% 纯黑白内页 + 无损流压缩）。

---

## 项目背景与量化战绩 (Project Metrics)

大多数人使用 AI 生成超过 15 页的长文档时，都会遇到上下文污染、后半程内容注水、跨页排版撕裂、隐性透题以及 HTML 封面简陋等典型崩溃问题。

本项目沉淀了一套在真实大规模纸质教辅制作中跑通的 **Multi-Model & Cross-Account Publishing Workflow**。本仓库不包含任何受版权保护的第三方教材原文或校内专有文件，仅开源可 100% 复用的**架构方法论、脱敏元提示词、工程踩坑复盘、最小可运行闭环与 Python 自动化 PDF 质检工具**。

| 交付维度 | 实测指标 | 工程验收结果 |
| :--- | :--- | :--- |
| **总交付规模** | 3 册分层手册（44 页 / 50 页 / 46 页）= **140 页** | 全部满足偶数页装订要求与 ≤55 页红线 |
| **结构化词汇工程** | 累计超 **1,350 词**（分层防重切片 + 英式音标 + 搭配） | Python 校验 **0 重复**、**0 省略号截断** |
| **印刷色彩红线** | 第 1 页 300 DPI 全彩满版封面 + 内页纯黑白灰度 | 全 137 页内页 RGB 像素审计 **0 彩色像素违规** |
| **页面饱满度治理** | 消除 18%–35% 孤立尾巴页，重构手写区换页节奏 | 全册内页版心填充度达 **59.3%–93.6%** |
| **无损体积优化** | 剥离 `/ASCII85Decode` 封装 + `/FlateDecode` 重压未压缩流 | 单册体积 **12.89 MB → 5.07 MB（-60.7%）**，像素差值 `0` |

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
    IMG -->|边缘平滑延展适配 A4 + pypdf 无损拼装| Post[终版无损修补与流压缩<br/>pdfplumber 定位 + 去 A85 + FlateDecode]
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
├── .github/
│   └── workflows/
│       └── ci.yml                             # GitHub Actions CI：单测 + 示例严格审计 + 无损压缩校验
├── .gitignore                                 # 屏蔽工作区 PDF/HTML，显式放行 examples/ 示例
├── LICENSE                                    # MIT 开源协议
├── README.md                                  # 中文项目总览（本文件）
├── README_EN.md                               # English Overview
├── requirements.txt                           # Python 依赖声明（pypdf / pypdfium2 / pillow）
├── docs/
│   └── POSTMORTEM.md                          # 核心干货：8 大真实翻车现场与工程化修复实录
├── examples/                                  # 最小可复现 4 页 A4 闭环示例（开源语料，零校名）
│   ├── README.md                              # 渲染复现与一键验收指南
│   ├── minimal_workbook.html                  # 4 页 HTML/CSS 印刷级母版（彩封 + 黑白内页 + 5 纹样 SVG）
│   ├── minimal_workbook.pdf                   # 预渲染成品 PDF，可直接跑全套 CI 门禁
│   ├── toc_config.json                        # --toc-config 目录页码校准示例
│   ├── spoilers_config.json                   # --spoilers-config 同页自透题检查示例
│   └── forbidden_words.txt                    # --forbidden-words-file 外部黑名单模板
├── prompts/                                   # 脱敏泛化后的全套可复用元提示词模板
│   ├── 01_master_workbook_generator.md        # 印刷级 HTML/CSS 长文档母版生成模板
│   ├── 02_independent_qa_and_revision.md      # 跨账号独立质检与精准返工指令模板
│   ├── 03_multimodal_cover_edit_and_replace.md# 多模态封面无损修图 + A4 比例适配拼装模板
│   ├── 04_pdf_lossless_patch_and_compress.md  # PDF 坐标级文字修补 + 100% 无损流压缩模板
│   └── examples/
│       └── 01_filled_sample.md                # Template 01 完整填参范例（开源科普主题）
├── scripts/
│   └── pdf_qa_audit.py                        # Python PDF 自动化质检与无损压缩工具（v1.1.0）
├── showcase/
│   ├── 01_print_layout_showcase.png           # 已上线脱敏双页排版展示图
│   └── README.md                              # 展示图说明与后续计划清单
└── tests/
    └── test_pdf_qa_audit.py                   # unittest 自动化测试（元数据/黑名单/灰阶/透题/去 A85）
```

---

## 快速使用自动化质检脚本 (Quick Start)

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 对仓库内置 4 页示例跑全量严格门禁
python scripts/pdf_qa_audit.py audit examples/minimal_workbook.pdf \
  --max-pages 10 \
  --min-fill 0.50 \
  --strict-gray \
  --fail-on-ellipsis \
  --forbidden-words-file examples/forbidden_words.txt \
  --toc-config examples/toc_config.json \
  --spoilers-config examples/spoilers_config.json

# 3. 无损压缩（剥离 /ASCII85Decode + /FlateDecode level=9 + 资源去重 + 逐页零像素差校验）
python scripts/pdf_qa_audit.py compress bloated.pdf optimized_lossless.pdf

# 4. 运行单元测试
python -m unittest discover -s tests -v
```

### 新增 CLI 门禁参数说明（v1.1.0）
- **色彩容差与严格灰阶**：默认 `color_threshold=12`（容忍部分 PDF 渲染引擎抗锯齿导致的轻微 RGB 边缘色偏）；可通过 `--color-threshold <int>` 自定义，或使用 **`--strict-gray`** 强制阈值设为 `0` 实现绝对零色偏拦截。
- **元数据与外部黑名单**：自动扫描 `/Title`、`/Author`、`/Subject`、`/Creator` 等全部 PDF 元数据；支持 `--forbidden-words-file <.txt|.json>` 与内置黑名单合并（加 `--replace-default-forbidden` 可完全替换）。
- **省略号截断硬门禁**：默认发现 `...` / `…` 仅输出 `[INFO]`；启用 `--fail-on-ellipsis` 对全内页强拦截，或通过 `--ellipsis-pages 3,6,10` 仅对指定词表页强拦截。
- **同页自透题与目录校准**：通过 `--spoilers-config <json>`（词边界不区分大小写检查答案词是否误泄于同页）与 `--toc-config <json>`（验证目标页含指定标题标识）实现确定性回归拦截。
- **增强双重题号检测**：同时捕获行首、多栏与行内填空前的相邻/回显重复题号（如 `21 21 ____`、`11 The museum closes at 11 ____`），同时规避年份、日期、小数与单位误报。
- **真·`/ASCII85Decode` 无损剥壳**：`compress` 遍历内容流与嵌套 XObject 图像流，仅解开 `/ASCII85Decode` 文本封装层并保留原始 `/DCTDecode` JPEG 二进制码流，零重编码降质。

---

## 版权与隐私合规声明 (Compliance Notice)

- 本项目开源范围严格限定为**多模型编排工作流、通用 HTML/CSS 打印排版规范、脱敏提示词工程模板、最小开源示例与 Python 质检脚本**。
- 仓库内**不包含**任何第三方商业出版物（如剑桥系列真题、国家地理教材、商业播客逐字稿等）的原文、习题、音频或下载链接；示例与展示页中的词表仅采用 CC BY-SA 4.0 协议的开源词频表（NGSL 1.2）。
- 如复用本工作流制作内部学习资料，请务必使用您拥有合法使用权或采用开源协议的语料素材。
