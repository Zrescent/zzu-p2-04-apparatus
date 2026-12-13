"""Deterministic validation of an apparatus / technical-route model.

Checks implemented here:
  * duplicate IDs (components / ports / connections / steps)
  * unresolved port references and step references
  * floating ports (a port with no connection and not declared open)
  * open ports without a documented justification
  * direction conflicts (flow into an outlet / out of an inlet / same-side)
  * kind mismatches (e.g. a material line wired to a signal-only port)
  * self loops and recirculation loops
  * series / branch / merge topology annotation
  * unverifiable source locators (only when the available file list is known)
  * missing names and empty "unknown" entries

No parameter, quantity or direction is guessed: anything absent stays absent and
is reported as an "unknown"/"none", never fabricated.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model as model_mod  # noqa: E402

_KIND_COMPAT = {
    "material": {"material", "any", "other"},
    "signal": {"signal", "optical", "data", "any", "other"},
    "power": {"power", "any", "other"},
    "optical": {"optical", "signal", "any", "other"},
    "data": {"data", "signal", "any", "other"},
    "precedence": {"any", "other", "material", "signal", "power", "optical", "data"},
    "other": {"any", "other", "material", "signal", "power", "optical", "data"},
}

_SRC_RE = re.compile(r"^(?P<file>[^#\s]+)(?:#(?P<loc>.+))?$")


def _issue(code, severity, message, objects=None, source=""):
    return {
        "code": code,
        "severity": severity,
        "message": message,
        "objects": sorted(set(objects or [])),
        "source": source or "",
    }


def _find_cycles(adj):
    """Return the set of component ids that lie on some directed cycle."""
    WHITE, GREY, BLACK = 0, 1, 2
    color = {}
    stack = []
    on_cycle = set()

    def dfs(u):
        color[u] = GREY
        stack.append(u)
        for v in adj.get(u, []):
            if color.get(v, WHITE) == WHITE:
                dfs(v)
            elif color.get(v) == GREY:
                # Found a back edge; mark the cycle part of the stack.
                try:
                    k = stack.index(v)
                except ValueError:
                    continue
                on_cycle.update(stack[k:])
        stack.pop()
        color[u] = BLACK

    for node in adj:
        if color.get(node, WHITE) == WHITE:
            dfs(node)
    return on_cycle


def validate_model(mdl, available_files=None):
    """Return (issues, summary, topology).

    ``mdl`` is a loaded model document (dict) as produced by model.load_model.
    ``available_files`` is an optional iterable of basenames that actually
    exist on disk in the case material directory; used only to flag source
    locators that point at a file we cannot see.
    """
    doc = mdl
    comps = {c["id"]: c for c in doc["components"]}
    ports = {}
    port_to_comp = {}
    for c in doc["components"]:
        for p in c["ports"]:
            ports[p.get("id")] = p
            port_to_comp[p.get("id")] = c["id"]
    conns = {c["id"]: c for c in doc["connections"]}
    steps = {s["id"]: s for s in doc["steps"]}
    open_ports = set(doc.get("open_ports") or [])

    issues = []

    # --- duplicate IDs ----------------------------------------------------
    def _dups(ids, code, label):
        seen = {}
        for i in ids:
            seen[i] = seen.get(i, 0) + 1
        for i, n in seen.items():
            if n > 1:
                issues.append(_issue(
                    code, "error", "%s id 重复 %d 次: %s" % (label, n, i), [i]))

    _dups([c["id"] for c in doc["components"]], "DUP_COMPONENT_ID", "部件")
    _dups([p.get("id") for c in doc["components"] for p in c["ports"]],
          "DUP_PORT_ID", "端口")
    _dups([c["id"] for c in doc["connections"]], "DUP_CONNECTION_ID", "连接")
    _dups([s["id"] for s in doc["steps"]], "DUP_STEP_ID", "步骤")

    # --- missing names / ids ------------------------------------------------
    for c in doc["components"]:
        if not str(c.get("name", "")).strip():
            issues.append(_issue("MISSING_NAME", "warning",
                                 "部件 %s 缺少名称" % c["id"], [c["id"]],
                                 c.get("source", "")))
        for p in c["ports"]:
            if not str(p.get("id", "")).strip():
                issues.append(_issue(
                    "MISSING_PORT_ID", "warning",
                    "部件 %s 存在缺少 id 的端口" % c["id"], [c["id"]],
                    c.get("source", "")))
            elif not str(p.get("name", "")).strip():
                issues.append(_issue(
                    "MISSING_NAME", "warning",
                    "端口 %s 缺少名称" % p.get("id"), [p.get("id")],
                    c.get("source", "")))

    # --- connection endpoint resolution ------------------------------------
    for conn in doc["connections"]:
        f, t = conn["from"], conn["to"]
        for end, label in ((f, "from"), (t, "to")):
            if not end:
                issues.append(_issue("MISSING_ENDPOINT", "error",
                                     "连接 %s 的 %s 端为空" % (conn["id"], label),
                                     [conn["id"]], conn.get("source", "")))
            elif end not in ports:
                issues.append(_issue("UNRESOLVED_PORT", "error",
                                     "连接 %s 引用不存在的端口 %s" % (conn["id"], end),
                                     [conn["id"], end], conn.get("source", "")))
        if f and t and f == t:
            issues.append(_issue("SELF_LOOP", "warning",
                                 "连接 %s 首尾为同一端口 %s" % (conn["id"], f),
                                 [conn["id"]], conn.get("source", "")))

    # --- floating ports -----------------------------------------------------
    connected = set()
    for conn in doc["connections"]:
        if conn["from"]:
            connected.add(conn["from"])
        if conn["to"]:
            connected.add(conn["to"])

    for c in doc["components"]:
        for p in c["ports"]:
            pid = p.get("id")
            if not pid:
                continue
            if p.get("open") or pid in open_ports:
                if not p.get("open") and pid in open_ports:
                    p["open"] = True
                # Open port must be deliberate: require a note/source.
                if not str(p.get("note", "")).strip() and not str(c.get("source", "")).strip():
                    issues.append(_issue(
                        "OPEN_PORT_UNJUSTIFIED", "warning",
                        "端口 %s 声明为开放(悬空)但无出处或备注" % pid,
                        [pid], c.get("source", "")))
            elif pid not in connected:
                issues.append(_issue("FLOATING_PORT", "error",
                                     "端口 %s 未连接且未声明开放" % pid,
                                     [pid], c.get("source", "")))

    # --- direction conflicts -----------------------------------------------
    for conn in doc["connections"]:
        f, t = conn["from"], conn["to"]
        if f not in ports or t not in ports:
            continue
        pd = ports[f].get("direction", "none")
        td = ports[t].get("direction", "none")
        kind = conn.get("kind", "other")

        if pd == "in" and kind != "other":
            issues.append(_issue("DIRECTION_CONFLICT", "error",
                                 "连接 %s 从输入端口 %s 引出" % (conn["id"], f),
                                 [conn["id"], f], conn.get("source", "")))
        if td == "out" and kind != "other":
            issues.append(_issue("DIRECTION_CONFLICT", "error",
                                 "连接 %s 接入输出端口 %s" % (conn["id"], t),
                                 [conn["id"], t], conn.get("source", "")))
        if pd == "out" and td == "out":
            issues.append(_issue("DIRECTION_CONFLICT", "warning",
                                 "连接 %s 两端均为输出端口" % conn["id"],
                                 [conn["id"]], conn.get("source", "")))
        if pd == "in" and td == "in":
            issues.append(_issue("DIRECTION_CONFLICT", "warning",
                                 "连接 %s 两端均为输入端口" % conn["id"],
                                 [conn["id"]], conn.get("source", "")))

        # kind compatibility.
        allowed = _KIND_COMPAT.get(kind, set())
        pk = ports[f].get("kind", "any")
        tk = ports[t].get("kind", "any")
        if pk not in allowed and pk != "any":
            issues.append(_issue("KIND_MISMATCH", "warning",
                                 "连接 %s(%s) 接在 %s 类端口 %s 上"
                                 % (conn["id"], kind, pk, f),
                                 [conn["id"], f], conn.get("source", "")))
        if tk not in allowed and tk != "any":
            issues.append(_issue("KIND_MISMATCH", "warning",
                                 "连接 %s(%s) 接在 %s 类端口 %s 上"
                                 % (conn["id"], kind, tk, t),
                                 [conn["id"], t], conn.get("source", "")))

    # --- step references -----------------------------------------------------
    for step in doc["steps"]:
        for after in step.get("after", []):
            if after not in steps:
                issues.append(_issue("UNRESOLVED_STEP_REF", "error",
                                     "步骤 %s 引用不存在的先后步骤 %s"
                                     % (step["id"], after),
                                     [step["id"], after], step.get("source", "")))
        for cid in step.get("component_ids", []):
            if cid not in comps:
                issues.append(_issue("UNRESOLVED_STEP_REF", "warning",
                                     "步骤 %s 引用不存在的部件 %s"
                                     % (step["id"], cid),
                                     [step["id"], cid], step.get("source", "")))

    # --- unverifiable source locators ---------------------------------------
    if available_files:
        for c in doc["components"] + doc["connections"] + doc["steps"]:
            src = c.get("source", "")
            m = _SRC_RE.match(str(src).strip()) if str(src).strip() else None
            if not m:
                continue
            fname = m.group("file")
            if fname and fname not in available_files:
                issues.append(_issue(
                    "UNVERIFIABLE_SOURCE", "warning",
                    "%s 的出处文件 %s 不在材料目录中" % (c["id"], fname),
                    [c["id"]], src))

    # --- empty unknowns -------------------------------------------------------
    for u in doc.get("unknowns", []):
        if not isinstance(u, dict):
            continue
        if not str(u.get("note", "")).strip():
            issues.append(_issue(
                "EMPTY_UNKNOWN", "warning",
                "未知参数条目缺少说明: %s" % (u.get("object") or u.get("field") or u),
                [u.get("object", "")]))

    # --- topology ------------------------------------------------------------
    adj = {}
    for conn in doc["connections"]:
        fc = port_to_comp.get(conn["from"])
        tc = port_to_comp.get(conn["to"])
        if not fc or not tc:
            continue
        adj.setdefault(fc, [])
        if tc not in adj[fc]:
            adj[fc].append(tc)

    cycle_nodes = _find_cycles(adj)
    out_deg = {}
    in_deg = {}
    for conn in doc["connections"]:
        fc = port_to_comp.get(conn["from"])
        tc = port_to_comp.get(conn["to"])
        if not fc or not tc:
            continue
        out_deg[fc] = out_deg.get(fc, 0) + 1
        in_deg[tc] = in_deg.get(tc, 0) + 1

    conn_topology = {}
    for conn in doc["connections"]:
        fc = port_to_comp.get(conn["from"])
        tc = port_to_comp.get(conn["to"])
        if not fc or not tc:
            conn_topology[conn["id"]] = "unresolved"
            continue
        if fc in cycle_nodes and tc in cycle_nodes:
            ft = "loop"
        elif out_deg.get(fc, 0) > 1:
            ft = "branch"
        elif in_deg.get(tc, 0) > 1:
            ft = "merge"
        else:
            ft = "series"
        conn_topology[conn["id"]] = ft

    topology = {
        "connections": conn_topology,
        "loop_components": sorted(cycle_nodes),
        "fan_out": sorted(k for k, v in out_deg.items() if v > 1),
        "fan_in": sorted(k for k, v in in_deg.items() if v > 1),
    }

    errs = [i for i in issues if i["severity"] == "error"]
    warns = [i for i in issues if i["severity"] == "warning"]
    infos = [i for i in issues if i["severity"] == "info"]
    summary = {
        "errors": len(errs),
        "warnings": len(warns),
        "info": len(infos),
        "passed": len(errs) == 0,
    }
    return issues, summary, topology


if __name__ == "__main__":
    import util
    if len(sys.argv) < 2:
        util.eprint("usage: validate.py MODEL.json [MATERIAL_FILE ...]")
        sys.exit(2)
    m = model_mod.load_model(sys.argv[1])
    avail = set(os.path.basename(x) for x in sys.argv[2:])
    issues, summary, topo = validate_model(m, avail or None)
    util.save_json({"summary": summary, "issues": issues, "topology": topo},
                   sys.argv[1] + ".check.json")
    print("errors=%d warnings=%d" % (summary["errors"], summary["warnings"]))
    sys.exit(0 if summary["passed"] else 1)
