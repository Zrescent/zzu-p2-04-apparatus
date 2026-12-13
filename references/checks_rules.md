# 校验规则与判定口径

`scripts/validate.py` 对模型做确定性检查，`scripts/disconnect.py` 对生成（或被编辑）的 SVG
做断连检查。两者都不猜测数据，只报告“缺失/冲突/悬空/重复/漏项”。

## validate.py 的检查码

| 码 | 级别 | 触发条件 |
|---|---|---|
| `DUP_COMPONENT_ID` | error | 部件 id 重复 |
| `DUP_PORT_ID` | error | 端口 id 重复 |
| `DUP_CONNECTION_ID` | error | 连接 id 重复 |
| `DUP_STEP_ID` | error | 步骤 id 重复 |
| `MISSING_ENDPOINT` | error | 连接 from/to 为空 |
| `UNRESOLVED_PORT` | error | 连接引用不存在的端口 |
| `FLOATING_PORT` | error | 端口未接且未声明开放（悬空端口） |
| `OPEN_PORT_UNJUSTIFIED` | warning | 端口声明开放但无出处/备注 |
| `DIRECTION_CONFLICT` | error/warning | 从输入端口引出、接入输出端口、两端同向 |
| `KIND_MISMATCH` | warning | 流类型与端口类型不兼容（如物料线接信号口） |
| `SELF_LOOP` | warning | 连接首尾同一端口 |
| `UNRESOLVED_STEP_REF` | error/warning | 步骤引用不存在的步骤/部件 |
| `UNVERIFIABLE_SOURCE` | warning | 出处文件不在材料目录中 |
| `MISSING_NAME` | warning | 部件/端口缺名称 |
| `EMPTY_UNKNOWN` | warning | unknown 条目缺说明 |

级别含义：error 表示图稿很可能错误，结果状态降为 `partial`（仍给出草稿，便于人工修）；
warning 表示需要人工确认但不阻断绘制；info 仅记录。

## 拓扑计算（自动，不人工标注）

- 串联 series：连接两端部件在该链上只有单一进出。
- 分支 branch：起点部件出度 >1（并联分流）。
- 汇集 merge：终点部件入度 >1（并联汇流）。
- 回路 loop：连接落在有向环上（回流/循环）。
- unresolved：端点未解析，无法归类。

## disconnect.py 的断连判定

- `missing`：模型里有的连接，SVG 里找不到对应路径（被删/断连）。
- `disconnected_from` / `disconnected_to`：路径端点没有落在对应端口锚点上（端口被移动或线被拉断）。
- `orphan`：SVG 里有、模型里没有的连接路径。
- `floating_port`：SVG 层面端口标记没有任何连接端点触及。

自测办法：`disconnect.py --break L2 --svg-out broken.svg` 先删除某条连接路径，再对
`broken.svg` 检测，应报告该连接 `missing`。

## 不猜的原则

- 原文没有的流量、管径、电压、波长、浓度等数值：不填、进 `unknowns`。
- 端口是否“开放”只在原文明说时认定；否则按悬空报错，由人工决定是否补 `open`。
- 冲突的原文说法同时保留出处，不擅自取舍。
