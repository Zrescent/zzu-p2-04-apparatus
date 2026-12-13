# 装置/技术路线模型 schema（1.0）

抽取步骤（由 Agent 依据原文完成）把资料整理成一份 JSON 文档，脚本只消费这份文档。
字段名固定，未给出的数值一律不填、不猜，用空字符串或空数组表示。

## 顶层字段

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `schema_version` | string | 是 | 固定 `"1.0"` |
| `title` | string | 否 | 图稿标题，默认“实验装置 / 技术路线” |
| `source_files` | string[] | 否 | 参与抽取的原始材料文件名（用于审计） |
| `components` | object[] | 是 | 部件列表 |
| `connections` | object[] | 是 | 端口间连接列表 |
| `steps` | object[] | 否 | 先后关系步骤列表 |
| `unknowns` | object[] | 否 | 原文未给出的参数/缺失项 |
| `open_ports` | string[] | 否 | 明确声明开放（悬空）的端口 id |
| `notes` | string[] | 否 | 备注 |

## 部件 component

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 全局唯一编号，建议 `C1, C2, ...` |
| `name` | string | 部件名称（图上显示） |
| `quantity` | number | 数量；>1 时图上一个符号标注“×N” |
| `role` | string | `source/sink/process/sensor/controller/actuator/junction/storage/other` |
| `symbol` | string | `box/circle/valve/pump/tank/source`，默认 box |
| `ports` | object[] | 端口列表 |
| `params` | object | `参数名 -> 值` 或 `参数名 -> {value, source}`；只写原文有的 |
| `source` | string | 出处定位，如 `material.txt#L12` 或 `paper.pdf#p3` |
| `note` | string | 备注 |
| `pos` | object | 可选 `{x, y}`，显式放置（SVG 用户单位）；缺省走自动布局 |

## 端口 port

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 全局唯一，建议 `部件id.方向`，如 `C1.out` |
| `name` | string | 端口名称，如“出光口” |
| `direction` | string | `in / out / inout / none / open` |
| `kind` | string | `material / signal / power / optical / data / other / any` |
| `open` | bool | 是否明确开放（悬空，如排气口/通大气） |
| `note` | string | 开放原因等 |

## 连接 connection

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 全局唯一，建议 `L1, L2, ...` |
| `from` | string | 起点端口 id（按端口连线，不是部件间连线） |
| `to` | string | 终点端口 id |
| `kind` | string | `material / signal / power / optical / data / precedence / other` |
| `label` | string | 可选标注 |
| `source` | string | 出处定位 |
| `direction` | string | 可选，`forward/backward/undirected`；缺省由端口方向推断 |

## 步骤 step（先后关系）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 全局唯一，建议 `S1, S2, ...` |
| `text` | string | 步骤内容 |
| `after` | string[] | 前序步骤 id |
| `component_ids` | string[] | 涉及部件 id |
| `source` | string | 出处定位 |

## 未知项 unknown

| 字段 | 类型 | 说明 |
|---|---|---|
| `object` | string | 对象 id |
| `field` | string | 缺失字段名，如“流量” |
| `note` | string | 为什么记为未知 |
| `source` | string | 出处（可为空） |

## 约定

- id 全局唯一，跨部件/端口/连接/步骤也不得重复，保证“统一编号”。
- 出处定位用 `文件#定位`：文本用行号 `#L12`，PDF 用页码 `#p3`，可追加更细定位。
- 不允许把原文没有的参数填进去；需要但缺失的，写入 `unknowns` 并留空，而不是猜测。
