"""Correspondence tables: component / port / connection / step / source mapping.

The tables are generated from the model only; nothing is added that is not
already in the model document.  They exist so a reviewer can trace every drawn
object back to the source material and to the schematic ids.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FLOW_TYPE_LABEL = {
    "series": "串联",
    "branch": "并联(分支)",
    "merge": "并联(汇集)",
    "loop": "回路/回流",
    "unresolved": "未解析",
}

KIND_LABEL = {
    "material": "物料流", "signal": "信号流", "power": "能源/动力",
    "optical": "光路", "data": "数据流", "precedence": "先后关系",
    "other": "其他",
}

ROLE_LABEL = {
    "source": "源", "sink": "汇", "process": "过程/反应", "sensor": "传感器",
    "controller": "控制器", "actuator": "执行器", "junction": "节点/汇流",
    "storage": "储存", "other": "其他",
}


def _params_str(params):
    if not params:
        return ""
    parts = []
    for k, v in params.items():
        if isinstance(v, dict):
            val = v.get("value", "")
            src = v.get("source", "")
            parts.append("%s=%s%s" % (k, val, (" (%s)" % src) if src else ""))
        else:
            parts.append("%s=%s" % (k, v))
    return "; ".join(parts)


def _ports_str(comp):
    out = []
    for p in comp.get("ports", []):
        bits = [p.get("id", ""), p.get("name", ""), p.get("direction", "none"),
                p.get("kind", "any")]
        if p.get("open"):
            bits.append("开放")
        out.append(" ".join(x for x in bits if x))
    return "<br>".join(out) if out else "—"


def build_component_rows(doc):
    rows = []
    for c in doc["components"]:
        rows.append({
            "id": c["id"],
            "name": c.get("name", ""),
            "quantity": c.get("quantity", 1),
            "role": ROLE_LABEL.get(c.get("role", "other"), c.get("role")),
            "symbol": c.get("symbol", "box"),
            "ports": _ports_str(c),
            "params": _params_str(c.get("params", {})),
            "source": c.get("source", ""),
        })
    return rows


def build_connection_rows(doc, topology):
    ft = (topology or {}).get("connections", {})
    rows = []
    for c in doc["connections"]:
        rows.append({
            "id": c["id"],
            "from": c["from"],
            "to": c["to"],
            "kind": KIND_LABEL.get(c.get("kind"), c.get("kind")),
            "flow_type": FLOW_TYPE_LABEL.get(ft.get(c["id"], ""),
                                             ft.get(c["id"], "")),
            "label": c.get("label", ""),
            "source": c.get("source", ""),
        })
    return rows


def build_step_rows(doc):
    rows = []
    for s in doc["steps"]:
        rows.append({
            "id": s["id"],
            "text": s.get("text", ""),
            "after": ", ".join(s.get("after", [])) if s.get("after") else "—",
            "component_ids": ", ".join(s.get("component_ids", [])),
            "source": s.get("source", ""),
        })
    return rows


def build_correspondence_md(doc, topology=None):
    """Return a self-contained Markdown correspondence document."""
    L = []
    title = doc.get("title", "实验装置 / 技术路线")
    L.append("# %s — 部件/端口/连接/步骤对应表" % title)
    L.append("")
    L.append("> 本表由模型数据机械生成，仅列出模型中已存在的对象；未给出的参数一律留空，不推测。")
    L.append("")
    L.append("## 1. 部件表")
    L.append("")
    L.append("| ID | 名称 | 数量 | 角色 | 符号 | 端口(编号/名称/方向/类型) | 参数(带出处) | 出处 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in build_component_rows(doc):
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                 % (r["id"], r["name"], r["quantity"], r["role"], r["symbol"],
                    r["ports"], r["params"], r["source"]))
    L.append("")
    L.append("## 2. 连接表")
    L.append("")
    L.append("| ID | 起点端口 | 终点端口 | 流类型 | 拓扑(串/并/回路) | 标注 | 出处 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in build_connection_rows(doc, topology):
        L.append("| %s | %s | %s | %s | %s | %s | %s |"
                 % (r["id"], r["from"], r["to"], r["kind"], r["flow_type"],
                    r["label"], r["source"]))
    L.append("")
    L.append("## 3. 步骤 / 先后关系")
    L.append("")
    if doc["steps"]:
        L.append("| ID | 步骤内容 | 前序 | 涉及部件 | 出处 |")
        L.append("|---|---|---|---|---|")
        for r in build_step_rows(doc):
            L.append("| %s | %s | %s | %s | %s |"
                     % (r["id"], r["text"], r["after"], r["component_ids"],
                        r["source"]))
    else:
        L.append("（无步骤）")
    L.append("")
    L.append("## 4. 流向分型汇总")
    L.append("")
    kinds = {}
    ft = (topology or {}).get("connections", {})
    for c in doc["connections"]:
        kinds.setdefault(c.get("kind", "other"), 0)
        kinds[c.get("kind", "other")] += 1
    for k, n in sorted(kinds.items(), key=lambda kv: -kv[1]):
        L.append("- %s：%d 条" % (KIND_LABEL.get(k, k), n))
    topo_counts = {}
    for v in ft.values():
        topo_counts[v] = topo_counts.get(v, 0) + 1
    for k in ("series", "branch", "merge", "loop", "unresolved"):
        if k in topo_counts:
            L.append("- %s：%d 条" % (FLOW_TYPE_LABEL.get(k, k), topo_counts[k]))
    if doc["steps"]:
        L.append("- 先后关系步骤：%d 步" % len(doc["steps"]))
    L.append("")
    L.append("## 5. 未知参数 / 缺失项")
    L.append("")
    if doc.get("unknowns"):
        L.append("| 对象 | 字段 | 说明 | 出处 |")
        L.append("|---|---|---|---|")
        for u in doc["unknowns"]:
            if isinstance(u, dict):
                L.append("| %s | %s | %s | %s |"
                         % (u.get("object", ""), u.get("field", ""),
                            u.get("note", ""), u.get("source", "")))
    else:
        L.append("（未记录未知参数）")
    L.append("")
    if doc.get("notes"):
        L.append("## 6. 备注")
        L.append("")
        for n in doc["notes"]:
            L.append("- %s" % n)
    L.append("")
    return "\n".join(L)


def build_tables_json(doc, topology=None):
    return {
        "components": build_component_rows(doc),
        "connections": build_connection_rows(doc, topology),
        "steps": build_step_rows(doc),
        "unknowns": list(doc.get("unknowns", [])),
        "open_ports": list(doc.get("open_ports", [])),
    }


def validate_mod_tables(m):
    import validate as validate_mod
    return validate_mod.validate_model(m)


if __name__ == "__main__":
    import model as model_mod
    import util
    if len(sys.argv) < 3:
        util.eprint("usage: tables.py MODEL.json OUT.md")
        sys.exit(2)
    m = model_mod.load_model(sys.argv[1])
    _, _, topo = validate_mod_tables(m)
    md = build_correspondence_md(m, topo)
    util.save_text(md, sys.argv[2])
    print("tables=%s" % sys.argv[2])
