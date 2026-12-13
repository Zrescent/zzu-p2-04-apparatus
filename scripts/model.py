"""Apparatus / technical-route model.

The model is a plain JSON document written by the extraction step (LLM agent,
guided by references/extraction_rules.md) and consumed by the deterministic
pipeline.  This module only loads, sanity-checks and indexes the document; it
does not invent any component, port, connection, parameter or source.

Schema version: 1.0
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import util  # noqa: E402

SCHEMA_VERSION = "1.0"

# Allowed enumerations (kept permissive: "other"/"any" are escape hatches that
# the validator treats as unknown rather than as an error).
COMPONENT_ROLES = ("source", "sink", "process", "sensor", "controller",
                   "actuator", "junction", "storage", "other")
PORT_DIRECTIONS = ("in", "out", "inout", "none", "open")
PORT_KINDS = ("material", "signal", "power", "optical", "data", "other", "any")
CONNECTION_KINDS = ("material", "signal", "power", "optical", "data",
                    "precedence", "other")
COMPONENT_SYMBOLS = ("box", "circle", "valve", "pump", "tank", "source")


def _list(v):
    return v if isinstance(v, list) else []


class ModelError(ValueError):
    pass


def load_model(path):
    """Load and minimally sanity-check a model JSON document."""
    try:
        doc = util.load_json(path)
    except Exception as exc:  # noqa: BLE001 - report as a model error
        raise ModelError("cannot read model JSON: %s" % exc)

    if not isinstance(doc, dict):
        raise ModelError("model JSON must be an object")

    version = doc.get("schema_version", SCHEMA_VERSION)
    if str(version) != SCHEMA_VERSION:
        raise ModelError(
            "unsupported schema_version %r (expected %s)" % (version, SCHEMA_VERSION))

    doc.setdefault("title", "实验装置 / 技术路线")
    doc.setdefault("source_files", [])
    doc.setdefault("components", [])
    doc.setdefault("connections", [])
    doc.setdefault("steps", [])
    doc.setdefault("unknowns", [])
    doc.setdefault("open_ports", [])
    doc.setdefault("notes", [])
    doc.setdefault("case_id", doc.get("case_id", ""))

    # Normalise to lists for the mutable containers.
    for key in ("components", "connections", "steps", "unknowns", "open_ports",
                "notes", "source_files"):
        if doc[key] is None:
            doc[key] = []
        if not isinstance(doc[key], list):
            raise ModelError("model.%s must be a list" % key)

    for i, comp in enumerate(doc["components"]):
        if not isinstance(comp, dict):
            raise ModelError("components[%d] must be an object" % i)
        if not comp.get("id"):
            raise ModelError("components[%d] missing id" % i)
        comp.setdefault("name", comp["id"])
        comp.setdefault("quantity", 1)
        comp.setdefault("ports", [])
        comp.setdefault("params", {})
        comp.setdefault("source", "")
        comp.setdefault("note", "")
        comp.setdefault("symbol", "box")
        comp.setdefault("role", "other")
        for p in comp["ports"]:
            p.setdefault("id", "")
            p.setdefault("name", "")
            p.setdefault("direction", "none")
            p.setdefault("kind", "any")
            p.setdefault("open", False)

    for i, conn in enumerate(doc["connections"]):
        if not isinstance(conn, dict):
            raise ModelError("connections[%d] must be an object" % i)
        if not conn.get("id"):
            raise ModelError("connections[%d] missing id" % i)
        conn.setdefault("from", "")
        conn.setdefault("to", "")
        conn.setdefault("kind", "other")
        conn.setdefault("label", "")
        conn.setdefault("source", "")
        conn.setdefault("direction", "")  # "", "forward", "backward", "undirected"

    for i, step in enumerate(doc["steps"]):
        if not isinstance(step, dict):
            raise ModelError("steps[%d] must be an object" % i)
        if not step.get("id"):
            raise ModelError("steps[%d] missing id" % i)
        step.setdefault("text", "")
        step.setdefault("after", [])
        step.setdefault("component_ids", [])
        step.setdefault("source", "")
        if isinstance(step["after"], str):
            step["after"] = [step["after"]]

    return doc


class Model:
    """Indexed view over a loaded model document."""

    def __init__(self, doc):
        self.doc = doc
        self.components = {}
        self.ports = {}          # port id -> (component id, port dict)
        self.connections = {}    # connection id -> connection dict
        self.steps = {}          # step id -> step dict
        self._index()

    def _index(self):
        for comp in self.doc["components"]:
            self.components[comp["id"]] = comp
            for p in comp["ports"]:
                self.ports[p.get("id")] = (comp["id"], p)
        for conn in self.doc["connections"]:
            self.connections[conn["id"]] = conn
        for step in self.doc["steps"]:
            self.steps[step["id"]] = step

    def component_of_port(self, port_id):
        hit = self.ports.get(port_id)
        return hit[0] if hit else None

    def connections_of_port(self, port_id):
        out = []
        for conn in self.doc["connections"]:
            if conn["from"] == port_id or conn["to"] == port_id:
                out.append(conn)
        return out

    def out_degree(self, component_id):
        n = 0
        for conn in self.doc["connections"]:
            if self.component_of_port(conn["from"]) == component_id:
                n += 1
        return n

    def in_degree(self, component_id):
        n = 0
        for conn in self.doc["connections"]:
            if self.component_of_port(conn["to"]) == component_id:
                n += 1
        return n
