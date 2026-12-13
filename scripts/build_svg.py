"""Deterministic layered SVG builder for apparatus / technical-route diagrams.

Input: a validated model document (see model.py / references/model_schema.md).
Output: a single self-contained SVG with named layers, stable object ids, and a
round-trip model manifest embedded in <metadata>.  No parameter is guessed:
labels, units and values only appear if present in the model.

The layout is either taken from component.pos (explicit, in SVG user units) or
computed by a stable longest-path layering of the connection graph.  Ports are
anchored on component edges by their declared direction, and connections are
routed as orthogonal polylines between port anchors.  Geometric crossings are
detected and rendered as an open gap (white break) rather than a junction dot.
"""
from __future__ import annotations

import os
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model as model_mod  # noqa: E402
import validate as validate_mod  # noqa: E402

FONT_STACK = ("Noto Sans SC, 'Microsoft YaHei', SimHei, "
              "'WenQuanYi Micro Hei', sans-serif")

COMP_W = 120.0
COMP_H = 64.0
COL_DX = 250.0
ROW_DY = 150.0
MARGIN = 60.0
PORT_R = 4.0
STUB = 22.0
LANE_GAP = 16.0
LOOP_CHANNEL = 60.0

KIND_STYLE = {
    "material": {"stroke": "#2c3e50", "width": 2.0, "dash": "", "label": "物料流"},
    "signal": {"stroke": "#c0392b", "width": 2.0, "dash": "7,4", "label": "信号流"},
    "power": {"stroke": "#e67e22", "width": 2.0, "dash": "", "label": "能源/动力"},
    "optical": {"stroke": "#1f77b4", "width": 2.0, "dash": "", "label": "光路"},
    "data": {"stroke": "#16a085", "width": 2.0, "dash": "2,3", "label": "数据流"},
    "other": {"stroke": "#7f8c8d", "width": 2.0, "dash": "", "label": "其他"},
    "precedence": {"stroke": "#8e44ad", "width": 1.6, "dash": "3,3", "label": "先后关系"},
}

SYMBOL_LABEL = {
    "box": "设备/单元", "circle": "节点/接点", "valve": "阀门",
    "pump": "泵", "tank": "容器/储罐", "source": "源/汇",
}


def _esc(s):
    return escape(str(s), {'"': "&quot;"})


class _Geometry:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.comp_boxes = {}   # component id -> (x, y, w, h)
        self.port_anchors = {}  # port id -> (x, y)
        self.routes = {}       # connection id -> list of (x, y)
        self.crossings = []    # list of dicts
        self.step_order = []   # linear order of step ids


def _seg_intersect(a, b, c, d):
    """Return intersection point for segments ab and cd, or None.

    Only proper crossings are reported; shared endpoints and collinear
    overlaps are excluded so junctions do not become crossings.
    """
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

    d1 = cross(a, b, c)
    d2 = cross(a, b, d)
    d3 = cross(c, d, a)
    d4 = cross(c, d, b)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and \
       ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        denom = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
        if abs(denom) < 1e-9:
            return None
        t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / denom
        return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    return None


def _longest_path_layers(comps, conns, loop_edges):
    """Return {component_id: rank} using longest-path layering on the DAG
    obtained after removing recirculation (loop) edges."""
    adj = {c["id"]: [] for c in comps}
    in_deg = {c["id"]: 0 for c in comps}
    for conn in conns:
        fc = _component_of(conn["from"], comps)
        tc = _component_of(conn["to"], comps)
        if not fc or not tc or fc == tc:
            continue
        if conn["id"] in loop_edges:
            continue
        if tc not in adj[fc]:
            adj[fc].append(tc)
            in_deg[tc] += 1
    rank = {c["id"]: 0 for c in comps}
    queue = [cid for cid, d in in_deg.items() if d == 0]
    queue.sort()
    head = 0
    while head < len(queue):
        u = queue[head]
        head += 1
        for v in sorted(adj[u]):
            if rank[v] < rank[u] + 1:
                rank[v] = rank[u] + 1
            in_deg[v] -= 1
            if in_deg[v] == 0:
                queue.append(v)
    return rank


def _component_of(port_id, comps):
    for c in comps:
        if port_id in [p.get("id") for p in c["ports"]]:
            return c["id"]
    return None


def _compute_layout(doc, topology):
    """Assign component boxes and return (boxes, loop_edge_ids)."""
    comps = doc["components"]
    loop_edges = set()
    for cid, ft in topology.get("connections", {}).items():
        if ft == "loop":
            loop_edges.add(cid)

    boxes = {}
    has_explicit = all("pos" in c for c in comps) if comps else False
    if has_explicit:
        for c in comps:
            x = float(c["pos"].get("x", 0))
            y = float(c["pos"].get("y", 0))
            boxes[c["id"]] = (x, y, COMP_W, COMP_H)
    else:
        rank = _longest_path_layers(comps, doc["connections"], loop_edges)
        cols = {}
        for c in comps:
            cols.setdefault(rank.get(c["id"], 0), []).append(c)
        for r in cols:
            cols[r].sort(key=lambda c: c["id"])
        for r, group in cols.items():
            for i, c in enumerate(group):
                boxes[c["id"]] = (
                    MARGIN + r * COL_DX + COMP_W / 2.0,
                    MARGIN + i * ROW_DY + COMP_H / 2.0,
                    COMP_W, COMP_H)
    return boxes, loop_edges


def _port_anchors(doc, boxes):
    anchors = {}
    for c in doc["components"]:
        x, y, w, h = boxes[c["id"]]
        left, top = x - w / 2.0, y - h / 2.0
        right, bottom = x + w / 2.0, y + h / 2.0
        groups = {"in": [], "out": [], "top": []}
        for p in c["ports"]:
            d = p.get("direction", "none")
            if d == "in":
                groups["in"].append(p)
            elif d == "out":
                groups["out"].append(p)
            else:
                groups["top"].append(p)
        def _spread(group, fixed, span_start, span_len, axis):
            n = len(group)
            if n == 0:
                return
            for i, p in enumerate(group):
                t = span_start + (i + 1) * span_len / (n + 1)
                if axis == "y":
                    anchors[p.get("id")] = (fixed, t)
                else:
                    anchors[p.get("id")] = (t, fixed)
        _spread(groups["in"], left, top, h, "y")
        _spread(groups["out"], right, top, h, "y")
        _spread(groups["top"], top, left, w, "x")
    return anchors


def _route(conn, boxes, anchors, lane, loop_lane):
    """Return the orthogonal polyline for one connection."""
    src = anchors.get(conn["from"])
    dst = anchors.get(conn["to"])
    if not src or not dst:
        return None
    sx, sy = src
    tx, ty = dst
    if tx > sx:
        stub = STUB + lane * LANE_GAP
        return [(sx, sy), (sx + stub, sy), (sx + stub, ty), (tx, ty)]
    # Backward / recirculation: go down into a channel under the drawing.
    # The channel y is provided by the caller through the lane offset below;
    # it is finalised after the full canvas extent is known, so we store a
    # placeholder and resolve it in a second pass.
    return None


def _route_backward(conn, boxes, anchors, y_channel, loop_lane):
    src = anchors.get(conn["from"])
    dst = anchors.get(conn["to"])
    if not src or not dst:
        return None
    sx, sy = src
    tx, ty = dst
    stub = STUB + loop_lane * LANE_GAP
    yb = y_channel + loop_lane * LANE_GAP
    return [(sx, sy), (sx + stub, sy), (sx + stub, yb), (tx, yb), (tx, ty)]


def _arrow(tip, prev):
    """Return a small triangle polygon string pointing from prev to tip."""
    dx, dy = tip[0] - prev[0], tip[1] - prev[1]
    import math
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    a = 9.0
    base = (tip[0] - ux * a, tip[1] - uy * a)
    hw = 4.0
    p1 = (base[0] + px * hw, base[1] + py * hw)
    p2 = (base[0] - px * hw, base[1] - py * hw)
    return "M %g %g L %g %g L %g %g Z" % (tip[0], tip[1], p1[0], p1[1], p2[0], p2[1])


def _detect_crossings(routes):
    segs = []  # (conn_id, seg_index, p1, p2)
    for cid, pts in routes.items():
        for i in range(len(pts) - 1):
            segs.append((cid, i, pts[i], pts[i + 1]))
    crossings = []
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            a_id, _, a1, a2 = segs[i]
            b_id, _, b1, b2 = segs[j]
            if a_id == b_id:
                continue
            pt = _seg_intersect(a1, a2, b1, b2)
            if pt is not None:
                crossings.append({"conn_a": a_id, "conn_b": b_id,
                                  "x": pt[0], "y": pt[1]})
    return crossings


def _topo_order_steps(doc):
    ids = [s["id"] for s in doc["steps"]]
    after = {s["id"]: list(s.get("after", [])) for s in doc["steps"]}
    indeg = {i: 0 for i in ids}
    for i in ids:
        for a in after[i]:
            if a in indeg:
                indeg[i] += 1
    order = []
    ready = sorted([i for i, d in indeg.items() if d == 0])
    while ready:
        u = ready.pop(0)
        order.append(u)
        for i in ids:
            if u in after.get(i, []):
                indeg[i] -= 1
                if indeg[i] == 0:
                    ready.append(i)
                    ready.sort()
    # Any step not reached (cycles / bad refs) appended by id.
    for i in sorted(ids):
        if i not in order:
            order.append(i)
    return order


def _svg_of_symbol(symbol, x, y, w, h):
    """Return (inner_svg, label_inset_y)."""
    left, top = x - w / 2.0, y - h / 2.0
    if symbol == "circle":
        r = min(w, h) / 2.0
        body = ('<circle cx="%g" cy="%g" r="%g" fill="#f7f9fb" '
                'stroke="#2c3e50" stroke-width="1.6"/>' % (x, y, r))
        return body, y + 4
    if symbol == "valve":
        pts = [(left, top), (x + w / 2.0, y), (left, top + h), (left, top)]
        body = ('<polygon points="%s" fill="#fdecea" stroke="#2c3e50" '
                'stroke-width="1.6"/>'
                % " ".join("%g,%g" % p for p in pts))
        return body, y + 20
    if symbol == "pump":
        r = min(w, h) / 2.0
        body = ('<circle cx="%g" cy="%g" r="%g" fill="#fff7e6" '
                'stroke="#2c3e50" stroke-width="1.6"/><polygon points="%g,%g '
                '%g,%g %g,%g" fill="#2c3e50"/>'
                % (x, y, r, x - r + 8, y - r + 10, x - r + 8, y + r - 10,
                   x + r - 10, y))
        return body, y + 4
    if symbol == "tank":
        rx = w / 2.0
        body = ('<rect x="%g" y="%g" width="%g" height="%g" rx="10" '
                'fill="#eef7fb" stroke="#2c3e50" stroke-width="1.6"/>'
                % (left, top, w, h))
        return body, y + 4
    if symbol == "source":
        body = ('<rect x="%g" y="%g" width="%g" height="%g" rx="8" '
                'fill="#eefbf0" stroke="#27ae60" stroke-width="2"/>'
                % (left, top, w, h))
        return body, y + 4
    # default box
    body = ('<rect x="%g" y="%g" width="%g" height="%g" rx="8" '
            'fill="#f7f9fb" stroke="#2c3e50" stroke-width="1.6"/>'
            % (left, top, w, h))
    return body, y + 4


def build_svg(doc, topology=None, show_port_labels=True):
    """Build the SVG string and return (svg, geometry)."""
    if topology is None:
        _, _, topology = validate_mod.validate_model(doc)

    geo = _Geometry(0, 0)
    boxes, loop_edges = _compute_layout(doc, topology)
    geo.comp_boxes = boxes
    anchors = _port_anchors(doc, boxes)
    geo.port_anchors = anchors

    # Canvas extent (components only; legend and step strip added later).
    xs = [b[0] - b[2] / 2 for b in boxes.values()]
    ys = [b[1] - b[3] / 2 for b in boxes.values()]
    xr = [b[0] + b[2] / 2 for b in boxes.values()]
    yb = [b[1] + b[3] / 2 for b in boxes.values()]
    min_x = min(xs) if xs else MARGIN
    min_y = min(ys) if ys else MARGIN
    max_x = max(xr) if xr else MARGIN
    max_y = max(yb) if yb else MARGIN
    # Normalise so top-left starts at MARGIN.
    shift_x = MARGIN - min_x
    shift_y = MARGIN - min_y
    for cid in boxes:
        x, y, w, h = boxes[cid]
        boxes[cid] = (x + shift_x, y + shift_y, w, h)
    anchors = _port_anchors(doc, boxes)
    geo.port_anchors = anchors
    content_w = (max_x - min_x) + 2 * MARGIN
    content_h = (max_y - min_y) + 2 * MARGIN

    # Route connections.
    lanes = {}
    loop_lanes = {}
    forward, backward = [], []
    for conn in doc["connections"]:
        fc = _component_of(conn["from"], doc["components"])
        lanes.setdefault(fc, 0)
        if conn["id"] in loop_edges:
            ll = loop_lanes.get(fc, 0)
            backward.append((conn, ll))
            loop_lanes[fc] = ll + 1
        else:
            forward.append((conn, lanes[fc]))
            lanes[fc] += 1

    y_channel = content_h + LOOP_CHANNEL
    for conn, lane in forward:
        r = _route(conn, boxes, anchors, lane, 0)
        if r:
            geo.routes[conn["id"]] = r
    for conn, ll in backward:
        r = _route_backward(conn, boxes, anchors, y_channel, ll)
        if r:
            geo.routes[conn["id"]] = r

    # Extend content height for loop channel.
    loop_bottom = max((p[1] for pts in geo.routes.values() for p in pts),
                      default=content_h)
    content_h = max(content_h, loop_bottom + MARGIN / 2)

    geo.crossings = _detect_crossings(geo.routes)

    # Steps strip.
    step_order = _topo_order_steps(doc)
    geo.step_order = step_order
    strip_h = 0.0
    step_badges = {}
    if step_order:
        strip_h = 90.0
        n = len(step_order)
        span = max(content_w - 2 * MARGIN, n * 60)
        start_x = MARGIN + (content_w - 2 * MARGIN - span) / 2.0
        for i, sid in enumerate(step_order):
            step_badges[sid] = (start_x + (i + 0.5) * (span / n),
                                content_h + 34)

    legend_w = 230.0
    total_w = content_w + legend_w + MARGIN
    total_h = content_h + strip_h + MARGIN

    geo.width = total_w
    geo.height = total_h

    svg = []
    svg.append('<?xml version="1.0" encoding="UTF-8"?>')
    svg.append('<svg xmlns="http://www.w3.org/2000/svg" '
               'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
               'xmlns:sodipodi="http://www.inkscape.org/namespaces/sodipodi" '
               'width="%g" height="%g" viewBox="0 0 %g %g">'
               % (total_w, total_h, total_w, total_h))
    svg.append('<title>%s</title>' % _esc(doc.get("title", "装置/技术路线")))

    # Embedded model manifest for round-trip (rename/disconnect audits).
    import json
    manifest = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    svg.append('<metadata><model id="apparatus-model">%s</model></metadata>'
               % _esc(manifest))

    def _layer(name, label):
        svg.append('<g id="layer-%s" inkscape:groupmode="layer" '
                   'inkscape:label="%s" data-layer="%s">' % (name, label, name))

    _layer("background", "背景")
    svg.append('<rect x="0" y="0" width="%g" height="%g" fill="#ffffff"/>'
               % (total_w, total_h))
    svg.append('</g>')

    _layer("connections", "连接")
    for cid in sorted(geo.routes, key=lambda c: c):
        pts = geo.routes[cid]
        conn = next(c for c in doc["connections"] if c["id"] == cid)
        style = KIND_STYLE.get(conn.get("kind"), KIND_STYLE["other"])
        d = "M " + " L ".join("%g %g" % (x, y) for x, y in pts)
        dash = (' stroke-dasharray="%s"' % style["dash"]) if style["dash"] else ""
        svg.append('<path id="conn-%s" class="conn %s" data-from="%s" '
                   'data-to="%s" d="%s" fill="none" stroke="%s" '
                   'stroke-width="%g"%s/>'
                   % (_esc(cid), _esc(conn.get("kind", "other")),
                      _esc(conn["from"]), _esc(conn["to"]), d,
                      style["stroke"], style["width"], dash))
        # arrow head
        tip = pts[-1]
        prev = pts[-2] if len(pts) > 1 else pts[0]
        svg.append('<path class="arrow" fill="%s" d="%s"/>'
                   % (style["stroke"], _arrow(tip, prev)))
        if conn.get("label"):
            mid = pts[len(pts) // 2]
            svg.append('<text class="conn-label" x="%g" y="%g" font-size="9" '
                       'font-family="%s" fill="#333" stroke="#fff" '
                       'stroke-width="2.5" paint-order="stroke" '
                       'text-anchor="middle">%s</text>'
                       % (mid[0], mid[1] - 4, FONT_STACK, _esc(conn["label"])))

    # crossing breaks (white gap) drawn after all connection strokes.
    for x in geo.crossings:
        svg.append('<circle class="crossing-gap" cx="%g" cy="%g" r="4.4" '
                   'fill="#ffffff" stroke="none"/>' % (x["x"], x["y"]))
    svg.append('</g>')

    _layer("components", "部件")
    for c in doc["components"]:
        x, y, w, h = boxes[c["id"]]
        body, inset = _svg_of_symbol(c.get("symbol", "box"), x, y, w, h)
        svg.append('<g id="comp-%s" class="component role-%s" data-id="%s">'
                   % (_esc(c["id"]), _esc(c.get("role", "other")),
                      _esc(c["id"])))
        svg.append(body)
        name = c.get("name", c["id"])
        svg.append('<text class="comp-name" x="%g" y="%g" font-size="12" '
                   'font-family="%s" fill="#111" text-anchor="middle">%s</text>'
                   % (x, inset, FONT_STACK, _esc(name)))
        qty = c.get("quantity", 1)
        qlabel = (" ×%s" % qty) if qty not in (1, "1", None) else ""
        svg.append('<text class="comp-id" x="%g" y="%g" font-size="9" '
                   'font-family="%s" fill="#7f8c8d" text-anchor="middle">%s%s'
                   '</text>'
                   % (x, y + 4 + 12, FONT_STACK, _esc(c["id"]), _esc(qlabel)))
        svg.append('</g>')
    svg.append('</g>')

    _layer("ports", "端口")
    for pid, (x, y) in anchors.items():
        svg.append('<circle id="port-%s" class="port" data-port="%s" '
                   'cx="%g" cy="%g" r="%g" fill="#34495e" stroke="#fff" '
                   'stroke-width="1"/>' % (_esc(pid), _esc(pid), x, y, PORT_R))
        if show_port_labels:
            svg.append('<text class="port-label" x="%g" y="%g" font-size="7" '
                       'font-family="%s" fill="#5d6d7e" text-anchor="middle">%s'
                       '</text>' % (x, y + PORT_R + 8, FONT_STACK, _esc(pid)))
    svg.append('</g>')

    _layer("steps", "步骤/先后")
    if step_order:
        for i, sid in enumerate(step_order):
            step = next(s for s in doc["steps"] if s["id"] == sid)
            bx, by = step_badges[sid]
            svg.append('<g id="step-%s" class="step" data-id="%s">'
                       % (_esc(sid), _esc(sid)))
            svg.append('<circle cx="%g" cy="%g" r="14" fill="#f4ecf7" '
                       'stroke="#8e44ad" stroke-width="1.6"/>' % (bx, by))
            svg.append('<text x="%g" y="%g" font-size="11" font-family="%s" '
                       'fill="#6c3483" text-anchor="middle">%d</text>'
                       % (bx, by + 4, FONT_STACK, i + 1))
            txt = step.get("text", "") or step["id"]
            svg.append('<text x="%g" y="%g" font-size="9" font-family="%s" '
                       'fill="#333" text-anchor="middle">%s</text>'
                       % (bx, by + 28, FONT_STACK, _esc(txt)))
            svg.append('</g>')
        for i in range(len(step_order) - 1):
            a = step_badges[step_order[i]]
            b = step_badges[step_order[i + 1]]
            svg.append('<path class="precedence" d="M %g %g L %g %g" '
                       'fill="none" stroke="#8e44ad" stroke-width="1.4" '
                       'stroke-dasharray="3,3"/>'
                       % (a[0] + 14, a[1], b[0] - 14, b[1]))
            svg.append('<path class="arrow" fill="#8e44ad" d="%s"/>'
                       % _arrow((b[0] - 14, b[1]), (b[0] - 34, b[1])))
    svg.append('</g>')

    _layer("legend", "图例")
    lgx = content_w + MARGIN / 2
    svg.append('<g transform="translate(%g,%g)">' % (lgx, MARGIN))
    svg.append('<text x="0" y="0" font-size="13" font-weight="bold" '
               'font-family="%s" fill="#111">图例</text>' % FONT_STACK)
    yy = 22
    used_kinds = set(c.get("kind", "other") for c in doc["connections"])
    if step_order:
        used_kinds.add("precedence")
    for k in ("material", "signal", "optical", "power", "data", "other",
              "precedence"):
        if k not in used_kinds:
            continue
        style = KIND_STYLE[k]
        dash = (' stroke-dasharray="%s"' % style["dash"]) if style["dash"] else ""
        svg.append('<line x1="0" y1="%g" x2="34" y2="%g" stroke="%s" '
                   'stroke-width="%g"%s/>'
                   % (yy, yy, style["stroke"], style["width"], dash))
        svg.append('<text x="42" y="%g" font-size="10" font-family="%s" '
                   'fill="#333">%s</text>' % (yy + 3, FONT_STACK, style["label"]))
        yy += 18
    svg.append('<text x="0" y="%g" font-size="10" font-family="%s" '
               'fill="#555">· 实心端口圆点为接点</text>' % (yy + 2, FONT_STACK))
    yy += 16
    svg.append('<text x="0" y="%g" font-size="10" font-family="%s" '
               'fill="#555">· 交叉留白 = 交叉无连接</text>' % (yy + 2, FONT_STACK))
    svg.append('</g>')
    svg.append('</g>')

    svg.append('</svg>')
    return "\n".join(svg), geo


if __name__ == "__main__":
    import util
    if len(sys.argv) < 3:
        util.eprint("usage: build_svg.py MODEL.json OUT.svg [--no-port-labels]")
        sys.exit(2)
    m = model_mod.load_model(sys.argv[1])
    show = "--no-port-labels" not in sys.argv
    svg_text, geo = build_svg(m, show_port_labels=show)
    util.save_text(svg_text, sys.argv[2])
    print("svg=%s w=%g h=%g components=%d connections=%d crossings=%d"
          % (sys.argv[2], geo.width, geo.height, len(m["components"]),
             len(m["connections"]), len(geo.crossings)))
