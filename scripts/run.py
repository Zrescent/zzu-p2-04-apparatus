"""Orchestrator for the apparatus-and-technical-route skill.

Reads the extraction result (model JSON written by the agent into the working
directory), validates it, builds the layered SVG, renders real PNG/PDF, writes
the correspondence tables and an honest result.json that preserves case_id and
the full output_contract from /input/case.json.

Exit codes: 0 = a result.json was written (completed / with warnings / partial),
2 = no usable model document, 3 = rendering produced no SVG.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build_svg  # noqa: E402
import model as model_mod  # noqa: E402
import render as render_mod  # noqa: E402
import tables as tables_mod  # noqa: E402
import util  # noqa: E402
import validate as validate_mod  # noqa: E402

SKILL_NAME = "apparatus-and-technical-route"
SKILL_VERSION = "1.0.0"

_MATERIAL_KEYS = ("materials", "files", "attachments", "artifacts", "data",
                  "inputs", "material", "sources")


def _first_existing(base, *names):
    for n in names:
        p = os.path.join(base, n)
        if os.path.isfile(p):
            return p
    return None


def discover_case(case_path):
    """Return (case_id, output_contract, available_files, material_refs)."""
    case_id = "local-test"
    output_contract = {}
    material_refs = []
    input_dir = os.path.dirname(os.path.abspath(case_path)) if case_path else ""

    if case_path and os.path.isfile(case_path):
        try:
            case = util.load_json(case_path)
        except Exception as exc:  # noqa: BLE001
            case = {}
        if isinstance(case, dict):
            case_id = (case.get("case_id") or case.get("id")
                       or os.path.basename(case_path).rsplit(".", 1)[0]
                       or "local-test")
            for k in _MATERIAL_KEYS:
                v = case.get(k)
                if isinstance(v, str):
                    material_refs.append(v)
                elif isinstance(v, list):
                    material_refs.extend(x for x in v if isinstance(x, str))
                elif isinstance(v, dict):
                    for _, vv in v.items():
                        if isinstance(vv, str):
                            material_refs.append(vv)
            output_contract = (case.get("output_contract")
                               or case.get("contract") or {})

    # Actual files present in the input directory (best-effort basenames).
    available_files = set()
    if input_dir and os.path.isdir(input_dir):
        for name in os.listdir(input_dir):
            if os.path.isfile(os.path.join(input_dir, name)):
                available_files.add(name)
    # Also count basenames referenced in case.json even if not yet materialised.
    for ref in material_refs:
        available_files.add(os.path.basename(ref))

    return case_id, output_contract, sorted(available_files), material_refs


def build_result(case_id, output_contract, doc, issues, summary, topology,
                 svg_meta, render_res, tables_json, files, status,
                 limitations, changes, uncertainties, human_review):
    results = []
    draft = files.get("model_draft")
    if draft:
        results.append({
            "object_id": "model_draft", "role": "extraction_draft",
            "path": draft, "format": "json", "bytes": util.file_size(draft),
        })
    if svg_meta and svg_meta.get("svg"):
        results.append({
            "object_id": "schematic", "role": "editable_source",
            "path": svg_meta["svg"], "format": "svg",
            "bytes": util.file_size(svg_meta["svg"]),
            "layers": ["connections", "components", "ports", "steps", "legend"],
        })
    if render_res.get("png"):
        results.append({
            "object_id": "schematic", "role": "preview",
            "path": render_res["png"], "format": "png",
            "bytes": render_res.get("png_size", {}).get("bytes"),
            "width_px": render_res.get("png_size", {}).get("width"),
            "height_px": render_res.get("png_size", {}).get("height"),
        })
    if render_res.get("pdf"):
        results.append({
            "object_id": "schematic", "role": "print",
            "path": render_res["pdf"], "format": "pdf",
            "bytes": render_res.get("pdf_bytes"),
        })
    md_file = files.get("tables")
    if md_file:
        results.append({
            "object_id": "tables", "role": "correspondence",
            "path": md_file, "format": "markdown",
            "bytes": util.file_size(md_file),
        })

    return {
        "case_id": case_id,
        "output_contract": output_contract,
        "schema_version": model_mod.SCHEMA_VERSION,
        "skill": SKILL_NAME,
        "skill_version": SKILL_VERSION,
        "status": status,
        "started_at": files.get("started_at"),
        "finished_at": util.now_iso(),
        "results": results,
        "checks": {
            "passed": summary["passed"],
            "errors": summary["errors"],
            "warnings": summary["warnings"],
            "items": issues,
        },
        "topology": topology,
        "tables": tables_json,
        "export_checks": {
            "backends": render_res.get("backends", {}),
            "render_errors": render_res.get("errors", []),
            "svg_size": render_res.get("svg_size"),
            "png_size": render_res.get("png_size"),
            "pdf_bytes": render_res.get("pdf_bytes"),
        },
        "sources": sorted(set(
            (c.get("source") or "") for c in doc["components"] + doc["connections"]
            + doc["steps"] if (c.get("source") or ""))),
        "unknowns": doc.get("unknowns", []),
        "open_ports": doc.get("open_ports", []),
        "uncertainties": uncertainties,
        "limitations": limitations,
        "changes": changes,
        "human_review": human_review,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", default="/input/case.json",
                    help="path to /input/case.json")
    ap.add_argument("--model", default=None,
                    help="path to the extracted model JSON")
    ap.add_argument("--workdir", default="/app/work")
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--prefix", default="apparatus")
    ap.add_argument("--png-scale", type=float, default=2.0)
    ap.add_argument("--no-port-labels", action="store_true", default=False)
    args = ap.parse_args(argv)

    os.makedirs(args.workdir, exist_ok=True)
    os.makedirs(args.outdir, exist_ok=True)
    started = util.now_iso()

    case_id, output_contract, available_files, material_refs = \
        discover_case(args.case if os.path.isfile(args.case) else None)

    model_path = args.model or _first_existing(
        args.workdir, "model.json", "apparatus_model.json", "model.yaml")
    if not model_path or not os.path.isfile(model_path):
        res = {
            "case_id": case_id,
            "output_contract": output_contract,
            "schema_version": model_mod.SCHEMA_VERSION,
            "skill": SKILL_NAME,
            "skill_version": SKILL_VERSION,
            "status": "failed",
            "started_at": started,
            "finished_at": util.now_iso(),
            "results": [],
            "checks": {"passed": False, "errors": 1, "warnings": 0, "items": [{
                "code": "NO_MODEL", "severity": "error",
                "message": "未找到抽取结果 model.json（应在 /app/work/model.json）",
                "objects": [], "source": ""}]},
            "sources": [], "unknowns": [], "open_ports": [],
            "uncertainties": [], "limitations": [
                "缺少由抽取步骤生成的模型 JSON，无法绘制。"],
            "changes": [], "human_review": [],
        }
        util.save_json(res, os.path.join(args.outdir, "result.json"))
        print(json.dumps({"status": "failed", "reason": "no model JSON"},
                         ensure_ascii=False))
        return 2

    try:
        doc = model_mod.load_model(model_path)
    except model_mod.ModelError as exc:
        res = {
            "case_id": case_id, "output_contract": output_contract,
            "schema_version": model_mod.SCHEMA_VERSION,
            "skill": SKILL_NAME, "skill_version": SKILL_VERSION,
            "status": "failed", "started_at": started,
            "finished_at": util.now_iso(), "results": [],
            "checks": {"passed": False, "errors": 1, "warnings": 0, "items": [{
                "code": "BAD_MODEL", "severity": "error",
                "message": str(exc), "objects": [], "source": model_path}]},
            "sources": [], "unknowns": [], "open_ports": [],
            "uncertainties": [], "limitations": [str(exc)],
            "changes": [], "human_review": [],
        }
        util.save_json(res, os.path.join(args.outdir, "result.json"))
        print(json.dumps({"status": "failed", "reason": str(exc)},
                         ensure_ascii=False))
        return 2

    doc["case_id"] = doc.get("case_id") or case_id

    issues, summary, topology = validate_mod.validate_model(doc, available_files)

    # Changes / uncertainties provided by the agent (optional).
    changes = ["由 model.json 确定性生成 SVG/PNG/PDF/对应表"]
    uncertainties = list(doc.get("unknowns", []))
    changes_file = _first_existing(args.workdir, "changes.json")
    if changes_file:
        try:
            extra = util.load_json(changes_file)
            if isinstance(extra, list):
                changes = list(extra) + changes
        except Exception:  # noqa: BLE001
            pass

    limitations = []
    human_review = [
        {"kind": "open_port", "object": pid,
         "note": "端口声明开放，需人工确认与原资料一致"}
        for pid in doc.get("open_ports", [])
    ]
    for i in issues:
        if i["code"] in ("UNVERIFIABLE_SOURCE", "OPEN_PORT_UNJUSTIFIED",
                         "KIND_MISMATCH", "EMPTY_UNKNOWN"):
            human_review.append({"kind": "issue", "object": ",".join(i["objects"]),
                                 "note": i["message"]})

    # Build SVG.
    svg_text, geo = build_svg.build_svg(doc, topology,
                                        show_port_labels=not args.no_port_labels)
    svg_path = os.path.join(args.outdir, args.prefix + ".svg")
    util.save_text(svg_text, svg_path)
    svg_meta = {"svg": svg_path, "width": geo.width, "height": geo.height,
                "crossings": geo.crossings,
                "component_positions": geo.comp_boxes}

    # Render PNG / PDF.
    render_res = render_mod.render_svg(svg_path, args.outdir, args.prefix,
                                       png_scale=args.png_scale)

    if not render_res.get("png"):
        limitations.append("未能导出真实 PNG：%s" % "; ".join(
            render_res.get("errors", []) or ["无可用渲染后端"]))
    if not render_res.get("pdf"):
        limitations.append("未能导出真实 PDF：%s" % "; ".join(
            render_res.get("errors", []) or ["无可用渲染后端"]))
    if render_res.get("errors") and (render_res.get("png") and render_res.get("pdf")):
        limitations.append("渲染过程中有后端尝试失败，已回退：%s"
                           % "; ".join(render_res["errors"]))

    # Preserve the extraction draft (original model) alongside the deliverables.
    draft_path = os.path.join(args.outdir, "model_draft.json")
    util.save_json(doc, draft_path)

    # Correspondence tables.
    tables_md = tables_mod.build_correspondence_md(doc, topology)
    tables_path = os.path.join(args.outdir, "correspondence.md")
    util.save_text(tables_md, tables_path)
    tables_json = tables_mod.build_tables_json(doc, topology)

    files = {"tables": tables_path, "model_draft": draft_path,
             "started_at": started}
    if not svg_text.strip():
        status = "failed"
    elif summary["errors"]:
        status = "partial"
        limitations.append("校验存在 %d 个错误，图稿仅作草稿。"
                           % summary["errors"])
    elif not (render_res.get("png") and render_res.get("pdf")):
        status = "partial"
    elif summary["warnings"]:
        status = "completed_with_warnings"
    else:
        status = "completed"

    result = build_result(
        case_id, output_contract, doc, issues, summary, topology, svg_meta,
        render_res, tables_json, files, status, limitations, changes,
        uncertainties, human_review)
    result_path = os.path.join(args.outdir, "result.json")
    util.save_json(result, result_path)

    print(json.dumps({
        "status": status,
        "case_id": case_id,
        "svg": svg_path if svg_meta else None,
        "png": render_res.get("png"),
        "pdf": render_res.get("pdf"),
        "tables": tables_path,
        "result": result_path,
        "checks": summary,
        "crossings": len(geo.crossings),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
