"""Local rename with reference propagation.

Renames one object (component / port / connection / step) by id and updates
every reference to it: port ids of a renamed component, connection endpoints,
step ``after`` links and ``component_ids``, ``open_ports`` and ``unknowns``.

The new id must be unique across the whole model, so a rename can never
introduce a duplicate number.  A ``--name-only`` mode renames the display name
(label) without touching ids or references.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model as model_mod  # noqa: E402
import util  # noqa: E402


def _all_ids(doc):
    ids = set()
    ids.update(c["id"] for c in doc["components"])
    ids.update(p.get("id") for c in doc["components"] for p in c["ports"])
    ids.update(c["id"] for c in doc["connections"])
    ids.update(s["id"] for s in doc["steps"])
    return ids


def _find(doc, old):
    for c in doc["components"]:
        if c["id"] == old:
            return "component", c
    for c in doc["components"]:
        for p in c["ports"]:
            if p.get("id") == old:
                return "port", p
    for c in doc["connections"]:
        if c["id"] == old:
            return "connection", c
    for s in doc["steps"]:
        if s["id"] == old:
            return "step", s
    return None, None


def rename_object(doc, old, new):
    """Rename object id ``old`` -> ``new`` in place; return list of change dicts."""
    if not new or not str(new).strip():
        raise ValueError("new id is empty")
    new = str(new).strip()
    if old == new:
        return []
    kind, obj = _find(doc, old)
    if kind is None:
        raise ValueError("object id %s not found" % old)
    all_ids = _all_ids(doc)
    if new in all_ids:
        raise ValueError("new id %s already exists (重复编号)" % new)

    changes = []

    def rec(where, what):
        changes.append({"location": where, "old": old, "new": new,
                        "field": what})

    if kind == "component":
        obj["id"] = new
        rec("component", "id")
        for p in obj["ports"]:
            if p.get("id", "").startswith(old + "."):
                new_pid = new + p["id"][len(old):]
                p["id"] = new_pid
                rec("port", "id")
        for conn in doc["connections"]:
            if conn["from"].startswith(old + "."):
                conn["from"] = new + conn["from"][len(old):]
                rec("connection:%s" % conn["id"], "from")
            if conn["to"].startswith(old + "."):
                conn["to"] = new + conn["to"][len(old):]
                rec("connection:%s" % conn["id"], "to")
        for s in doc["steps"]:
            if old in s.get("component_ids", []):
                s["component_ids"] = [new if x == old else x
                                      for x in s["component_ids"]]
                rec("step:%s" % s["id"], "component_ids")
        doc["open_ports"] = [new + x[len(old):] if x.startswith(old + ".")
                             else x for x in doc.get("open_ports", [])]
        for u in doc.get("unknowns", []):
            if u.get("object") == old:
                u["object"] = new
                rec("unknown:%s" % u.get("field", ""), "object")
    elif kind == "port":
        obj["id"] = new
        rec("port", "id")
        for conn in doc["connections"]:
            if conn["from"] == old:
                conn["from"] = new
                rec("connection:%s" % conn["id"], "from")
            if conn["to"] == old:
                conn["to"] = new
                rec("connection:%s" % conn["id"], "to")
        doc["open_ports"] = [new if x == old else x
                             for x in doc.get("open_ports", [])]
    elif kind == "connection":
        obj["id"] = new
        rec("connection", "id")
    elif kind == "step":
        obj["id"] = new
        rec("step", "id")
        for s in doc["steps"]:
            if old in s.get("after", []):
                s["after"] = [new if x == old else x for x in s["after"]]
                rec("step:%s" % s["id"], "after")
    return changes


def rename_name(doc, old, new):
    """Rename a component or port display name (label only)."""
    kind, obj = _find(doc, old)
    if kind is None:
        raise ValueError("object id %s not found" % old)
    if kind not in ("component", "port"):
        raise ValueError("--name-only applies to component/port only")
    obj["name"] = new
    return [{"location": kind, "old": old, "new": new, "field": "name"}]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model")
    ap.add_argument("--object", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name-only", action="store_true")
    args = ap.parse_args(argv)

    doc = model_mod.load_model(args.model)
    try:
        changes = (rename_name(doc, args.object, args.new) if args.name_only
                   else rename_object(doc, args.object, args.new))
    except ValueError as exc:
        util.eprint("rename failed: %s" % exc)
        return 2

    util.save_json(doc, args.out)
    print(json.dumps({"object": args.object, "new": args.new,
                      "name_only": args.name_only,
                      "changes": changes}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
