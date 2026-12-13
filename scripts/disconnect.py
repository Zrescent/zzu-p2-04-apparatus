"""Disconnection detection for a generated (possibly edited) schematic SVG.

Compares the connection paths and port anchors inside the SVG against the model:

  * every model connection must have a path whose first/last point lands on its
    ``from``/``to`` port anchor (tolerance ~2 px);
  * every non-open port must be touched by at least one connection endpoint;
  * orphan paths (drawn but absent from the model) are reported.

``--break CONN_ID`` writes a copy of the SVG with that connection's path
removed, so the self-test can prove the detector actually finds the break.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model as model_mod  # noqa: E402
import util  # noqa: E402

TOL = 2.0

_CONN_RE = re.compile(
    r'<path id="conn-([^"]+)"[^>]*data-from="([^"]*)"[^>]*'
    r'data-to="([^"]*)"[^>]*d="([^"]+)"')
_PORT_RE = re.compile(
    r'<circle id="port-([^"]+)"[^>]*cx="([0-9.+-]+)"[^>]*cy="([0-9.+-]+)"')


def _path_endpoints(d):
    nums = [float(x) for x in re.findall(r'[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?', d)]
    if len(nums) < 4:
        return None, None
    first = (nums[0], nums[1])
    last = (nums[-2], nums[-1])
    return first, last


def parse_svg(svg_text):
    conns = {}
    for m in _CONN_RE.finditer(svg_text):
        cid, frm, to, d = m.group(1), m.group(2), m.group(3), m.group(4)
        first, last = _path_endpoints(d)
        conns[cid] = {"from": frm, "to": to, "first": first, "last": last}
    ports = {}
    for m in _PORT_RE.finditer(svg_text):
        ports[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    return conns, ports


def _near(a, b):
    if a is None or b is None:
        return False
    return (abs(a[0] - b[0]) <= TOL and abs(a[1] - b[1]) <= TOL)


def detect(doc, svg_text):
    conns, ports = parse_svg(svg_text)
    connected_ports = set()
    findings = []
    for conn in doc["connections"]:
        cid = conn["id"]
        svg_conn = conns.get(cid)
        if svg_conn is None:
            findings.append({"connection": cid, "status": "missing",
                             "message": "SVG 中缺少该连接路径（断连/被删除）"})
            continue
        from_ok = _near(svg_conn["first"], ports.get(conn["from"]))
        to_ok = _near(svg_conn["last"], ports.get(conn["to"]))
        if from_ok and to_ok:
            status = "connected"
            msg = ""
            if conn["from"]:
                connected_ports.add(conn["from"])
            if conn["to"]:
                connected_ports.add(conn["to"])
        elif not from_ok and not to_ok:
            status = "disconnected"
            msg = "起点与终点均未落在端口锚点上"
        elif not from_ok:
            status = "disconnected_from"
            msg = "起点 %s 未落在端口锚点上" % conn["from"]
        else:
            status = "disconnected_to"
            msg = "终点 %s 未落在端口锚点上" % conn["to"]
        findings.append({"connection": cid, "status": status, "message": msg})

    for cid in conns:
        if cid not in [c["id"] for c in doc["connections"]]:
            findings.append({"connection": cid, "status": "orphan",
                             "message": "SVG 中存在模型未定义的连接路径"})

    # Floating ports at the SVG level (port marker without any connection).
    for c in doc["components"]:
        for p in c["ports"]:
            pid = p.get("id")
            if pid and not p.get("open") and pid not in connected_ports \
               and pid not in doc.get("open_ports", []):
                findings.append({"connection": None, "status": "floating_port",
                                 "message": "端口 %s 在 SVG 中未接任何连接" % pid})

    broken = [f for f in findings if f["status"] not in ("connected",)]
    return findings, broken


def break_connection(svg_text, conn_id):
    """Return a copy of the SVG with connection conn_id's path removed."""
    pattern = re.compile(r'<path id="conn-%s"[^>]*/>' % re.escape(conn_id))
    if not pattern.search(svg_text):
        raise ValueError("connection %s not found in SVG" % conn_id)
    return pattern.sub("", svg_text, count=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--svg", required=True)
    ap.add_argument("--break", dest="break_id", default=None)
    ap.add_argument("--svg-out", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    doc = model_mod.load_model(args.model)
    svg_text = util.read_text(args.svg)

    if args.break_id:
        try:
            svg_text = break_connection(svg_text, args.break_id)
        except ValueError as exc:
            util.eprint("break failed: %s" % exc)
            return 2
        if args.svg_out:
            util.save_text(svg_text, args.svg_out)

    findings, broken = detect(doc, svg_text)
    report = {"findings": findings,
              "broken_count": len(broken),
              "broken": broken}
    if args.out:
        util.save_json(report, args.out)
    print(json.dumps(report, ensure_ascii=False))
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
