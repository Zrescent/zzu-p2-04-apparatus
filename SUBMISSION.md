# 提交说明：实验装置与技术路线图（apparatus-and-technical-route）

## 好任务

本题要解决的是科研绘图里一个高频、可检查的问题：把论文/说明书/方案中的实验装置或技术路线，
**只依据给定资料**转成可继续编辑的示意图。难点不是“画出来”，而是：

- 部件、数量、端口、连接、步骤、流向、出处要一一对应，且能逐项回到原文位置；
- 连接必须**按端口**建立，串并联、回路、交叉无连接不能混淆；
- 物料流、信号流、先后关系要分型表达；
- 悬空端口、方向冲突、重复编号、漏项、断连要能被机器检查，而不是靠肉眼；
- 参数缺失时不能“看着合理就填”。

本 Skill 把“抽取（科学判断）”与“绘制/导出/校验（确定性脚本）”分开：Agent 负责从原文读出
结构并写入一份结构化模型，脚本负责把同一模型稳定地画成分层 SVG、导出真实 PNG/PDF、生成对应表、
做校验和改名/断连检测。这样同样输入能复现结构一致的图，且每个元素可追溯。

## 好作品

- **可编辑源**：分层 SVG（连接/部件/端口/步骤/图例），对象 id 稳定（`conn-L1`、`comp-C1`、
  `port-C1.out`），模型清单内嵌于 `<metadata>`，支持改名与断连的往返核对。
- **真实导出**：PNG 与 PDF 由真实渲染后端产出（cairosvg 优先，rsvg / svglib+PyMuPDF 回退），
  并记录后端、尺寸、字节数与魔法数检查，不伪造文件。
- **对应表**：部件表（id/名称/数量/角色/符号/端口/参数/出处）、连接表（起止端口/流类型/
  拓扑/出处）、步骤表、流向分型汇总、未知参数表。
- **校验**：`validate.py` 检查重复编号、悬空端口、方向冲突、端口引用、出处可核验性，
  并自动计算串/并/回路拓扑；`disconnect.py` 检查 SVG 层级的断连、悬空与孤儿路径。
- **诚实记录**：`result.json` 保留 `case_id` 与 `output_contract` 全字段，写清来源、状态、
  不确定性、局限与变更；缺材料、无法判定、运行失败分开说明。

## 好效果

- 相比直接让基础 Agent 手绘，本 Skill 把“结构正确性”前置为模型校验：重复编号、方向冲突、
  悬空端口在出图前就被机器发现，避免画完后才发现错。
- 串并联/回路/交叉由拓扑与几何确定性计算，不靠每次重新猜；改名会级联更新引用并拒绝重复编号。
- 同样输入重复运行，图层、编号、版式、对应表结构一致，便于复核与迭代。
- 未对照正式白板，**本说明不给出任何得分或提速数据**；实际质量/效率增益以平台三个固定案例、
  每条件三次重复的对照结果为准。

## 最小调用示例

见 `examples/`（合成示例，非正式案例结果）：

1. `examples/material.txt` —— 一份光学装置文字说明（合成）。
2. `examples/model.json` —— 由该说明抽取出的模型（示例抽取结果）。
3. `examples/case.json` / `examples/task.md` —— 模拟平台输入。
4. 运行：`python scripts/run.py --case examples/case.json --model examples/model.json --workdir examples/work --outdir examples/out`
5. 预期输出：`examples/out/apparatus.svg|png|pdf`、`correspondence.md`、`result.json`
   （`status=completed`，校验零 error）。这些输出仅作示意，**不冒充正式案例结果**。

## 依赖与限制

- 脚本本体仅需 Python 3.8+（标准库），无第三方依赖；渲染可选 cairosvg（首选）或
  rsvg-convert / svglib+reportlab+PyMuPDF，见 `requirements.txt`。
- 中文标签经 fontconfig 用 Noto Sans SC 等字体渲染；环境缺 CJK 字体会出现方块，几何与拓扑仍
  正确，并在 `result.json.limitations` 中记录。
- 本包不包含符号链接、密钥、预制答案或正式案例结果。
