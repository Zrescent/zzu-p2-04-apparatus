---
name: apparatus-and-technical-route
description: 把给定的实验装置或技术路线资料（非敏感）转换为按端口连线的分层可编辑 SVG 示意图并导出真实 PNG/PDF，同时生成部件/数量/端口/连接/步骤/流向/出处对应表，区分物料流、信号流与先后关系并自动判定串并联/回路/交叉，检查悬空端口、方向冲突、重复编号、漏项和断连，支持局部改名。仅用于把既有装置/路线资料转成图稿；不用于设计新实验，也不用于普通流程图或数据图表。
---

# 实验装置与技术路线图（apparatus-and-technical-route）

只把**给定的非敏感装置/技术路线资料**转成图稿。不设计实验、不补造参数。把资料中可核验的
部件、数量、端口、连接、步骤、流向和出处整理成结构化模型，再用确定性脚本画分层 SVG、
导出真实 PNG/PDF、生成对应表，并做校验。科学判断（从原文读取出什么）由本 Agent 完成，
确定性绘制/导出/校验由 `scripts/` 完成，两者分开。

## 触发与不触发

- 触发：需要把论文/说明书/方案里的实验装置、光路、管路或技术路线画成可编辑示意图，
  并要求按端口连线、区分流向、能复核来源、能检查断连与改名。
- 不触发：设计新实验方案；画普通业务流程图/思维导图；画数据图表（柱状/散点等）；
  只要一张不要求来源映射的装饰图。

## 输入发现

1. 读 `/input/case.json`：取 `case_id`、`output_contract`（**原样保留**）、材料文件引用。
2. 读 `/input/task.md` 和 `environment/resources.yaml`（若存在），按契约和可用工具选实现。
3. 读实际材料文件。文本/markdown 直接读；PDF 先 `pdftotext`（或平台解析），逐页/逐行定位，
   不依据文件名或领域标签补造内容。
4. 建检查表：材料清单、编辑范围、禁止改动项、目标格式。目标格式缺省为
   SVG + PNG + PDF + 对应表；若 `output_contract` 指定了其他格式/尺寸，以契约为准。

## 执行顺序

1. **抽取**：按 `references/extraction_rules.md` 与 `references/model_schema.md`，把材料整理成
   `/app/work/model.json`。参数只写原文有的；缺失项进 `unknowns`，不猜。
2. **校验**（可选、快速）：
   `python <skill>/scripts/validate.py /app/work/model.json <材料文件…>`
   看 error/warning，修复确实可修的（如补 id、改方向），不为了消错而编数据。
3. **生成与导出**：
   `python <skill>/scripts/run.py --case /input/case.json --model /app/work/model.json --workdir /app/work --outdir /app/output`
   产出自 `scripts/build_svg.py`、`render.py`、`tables.py`，并写 `/app/output/result.json`。
4. **复核**：读 `/app/output/result.json` 的 `checks`；有 error 时按
   `references/checks_rules.md` 逐条处理。核对 `result.json` 保留 `case_id` 与
   `output_contract` 全字段，并含来源、状态、不确定性与变更记录。
5. **局部改名**（需要时）：
   `python <skill>/scripts/rename.py /app/work/model.json --object C1 --new R1 --out /app/work/model.json`
   再重跑 `run.py`。改名会级联更新端口/连接/步骤引用，且拒绝重复编号。
6. **断连检测**（需要时）：
   `python <skill>/scripts/disconnect.py --model /app/work/model.json --svg /app/output/apparatus.svg`
   报告缺失/断连/悬空/孤儿路径；也可用 `--break L2 --svg-out /app/work/broken.svg` 自检。

`<skill>` 指本 SKILL.md 所在目录（安装后为 `/skills/weekly-skill`）。所有脚本只接受显式参数，
失败返回非零并写 stderr。

## 脚本接口

| 脚本 | 用途 | 关键参数 |
|---|---|---|
| `scripts/run.py` | 编排：校验→SVG→PNG/PDF→对应表→result.json | `--case --model --workdir --outdir --prefix --png-scale` |
| `scripts/validate.py` | 模型校验 + 拓扑（串/并/回路） | `MODEL.json [材料文件…]` |
| `scripts/build_svg.py` | 只生成分层 SVG | `MODEL.json OUT.svg [--no-port-labels]` |
| `scripts/render.py` | SVG→真实 PNG/PDF（cairosvg→rsvg→svglib+fitz 回退） | `IN.svg OUTDIR [PREFIX] [SCALE]` |
| `scripts/tables.py` | 对应表 Markdown | `MODEL.json OUT.md` |
| `scripts/rename.py` | 局部改名并级联更新引用 | `--object OLD --new NEW --out OUT` |
| `scripts/disconnect.py` | 断连/悬空/孤儿检测 | `--model --svg [--break] [--svg-out]` |

渲染后端优先级：cairosvg（首选，中文经 fontconfig 正确渲染）→ rsvg-convert →
svglib+reportlab 出 PDF、PyMuPDF 把 PDF 转 PNG。依赖见 `requirements.txt`；缺后端时
`result.json` 记入 `limitations`，不伪造文件。

## 分层 SVG 约定

SVG 图层：`layer-connections`（连接+箭头）→ `layer-components`（部件）→ `layer-ports`
（端口圆点）→ `layer-steps`（步骤/先后）→ `layer-legend`（图例）。对象 id 稳定：
`conn-L1`、`comp-C1`、`port-C1.out`、`step-S1`，带 `data-from/data-to/data-id`，模型清单
内嵌于 `<metadata>`，支持改名与断连的往返核对。物料流实线、信号流虚线、光路蓝色实线、
数据流点划、先后关系编号点线；交叉留白表示“交叉无连接”，实心端口圆点表示接点。

## 失败分支

- 材料缺关键数值/关系：进 `unknowns` 并在 `result.json` 写 `partial`，不编造。
- 校验有 error：仍输出草稿 SVG/PNG/PDF，`status=partial`，`checks` 保留全部 error。
- 无可用渲染后端：保留 SVG，PNG/PDF 记为缺失，`status=partial`，写清后端错误。
- 找不到 model.json / 模型损坏：`run.py` 写 `status=failed` 的 `result.json` 并退出非零。
- 冲突的原文说法：两处出处都保留，不擅自取舍。

## 输出与复核

`/app/output/` 交付：`apparatus.svg`（分层可编辑源）、`apparatus.png`（真实预览）、
`apparatus.pdf`（印刷/检查）、`correspondence.md`（对应表）、`result.json`（含 `case_id`、
`output_contract` 全字段、`status`、`sources`、`unknowns`、`limitations`、`changes`、
`human_review`）。复核时逐一打开 SVG/PNG/PDF 确认可打开、编号一致、无方向冲突，并核对
对应表能回到原文位置。预算内**尽早**保存首版 result.json，再逐步改进。
