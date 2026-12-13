"""Export an SVG to real PNG and PDF, trying available backends in order.

Preferred: cairosvg (uses fontconfig, renders CJK text correctly and exports
both formats).  Fallbacks: rsvg-convert (system), then svglib + reportlab for
PDF and PyMuPDF (fitz) for rasterising that PDF to PNG.

The backend actually used is reported so the audit trail is honest.  A missing
backend is a limitation, not a silent fake: if neither PNG nor PDF can be
produced, the caller reports partial status instead of fabricating a file.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import util  # noqa: E402

_WH_RE = re.compile(r'<svg[^>]*\bwidth="([0-9.]+)"[^>]*\bheight="([0-9.]+)"')


def _natural_size(svg_bytes):
    m = _WH_RE.search(svg_bytes.decode("utf-8", "replace")[:2000])
    if m:
        return float(m.group(1)), float(m.group(2))
    return None


def _png_via_cairosvg(svg_bytes, png_path, scale):
    import cairosvg
    cairosvg.svg2png(bytestring=svg_bytes, write_to=png_path, scale=scale)
    return "cairosvg"


def _pdf_via_cairosvg(svg_bytes, pdf_path):
    import cairosvg
    cairosvg.svg2pdf(bytestring=svg_bytes, write_to=pdf_path)
    return "cairosvg"


def _png_via_rsvg(svg_path, png_path, scale):
    zoom = float(scale)
    subprocess.run(["rsvg-convert", "-f", "png", "-o", png_path,
                    "-z", str(zoom), svg_path], check=True)
    return "rsvg-convert"


def _pdf_via_rsvg(svg_path, pdf_path):
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", pdf_path, svg_path],
                   check=True)
    return "rsvg-convert"


def _pdf_via_svglib(svg_path, pdf_path):
    from svglib.svglib import svg2rlg
    from reportlab.graphics import renderPDF
    drawing = svg2rlg(svg_path)
    renderPDF.drawToFile(drawing, pdf_path)
    return "svglib+reportlab"


def _png_via_fitz(pdf_path, png_path, scale):
    import fitz  # PyMuPDF
    doc = fitz.open(pdf_path)
    page = doc[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
    pix.save(png_path)
    return "PyMuPDF"


def render_svg(svg_path, outdir, prefix="apparatus", png_scale=2.0,
               want_png=True, want_pdf=True):
    """Render one SVG file.  Returns a dict of results."""
    results = {"png": None, "pdf": None, "backends": {}, "svg": svg_path}
    os.makedirs(outdir, exist_ok=True)
    with open(svg_path, "rb") as fh:
        svg_bytes = fh.read()

    png_path = os.path.join(outdir, prefix + ".png")
    pdf_path = os.path.join(outdir, prefix + ".pdf")

    errors = []

    if want_pdf:
        backends = [("cairosvg", lambda: _pdf_via_cairosvg(svg_bytes, pdf_path))]
        backends.append(("rsvg-convert",
                         lambda: _pdf_via_rsvg(svg_path, pdf_path)))
        backends.append(("svglib", lambda: _pdf_via_svglib(svg_path, pdf_path)))
        for name, fn in backends:
            try:
                used = fn()
                if util.is_pdf_bytes(pdf_path):
                    results["pdf"] = pdf_path
                    results["backends"]["pdf"] = used
                    break
                errors.append("pdf/%s: output not a valid PDF" % name)
            except Exception as exc:  # noqa: BLE001
                errors.append("pdf/%s: %s" % (name, exc))
        if results["pdf"] is None:
            results.setdefault("render_errors", []).extend(errors)

    if want_png:
        # cairosvg directly from SVG (best text handling).
        try:
            _png_via_cairosvg(svg_bytes, png_path, png_scale)
            if util.is_png_bytes(png_path):
                results["png"] = png_path
                results["backends"]["png"] = "cairosvg"
        except Exception as exc:  # noqa: BLE001
            errors.append("png/cairosvg: %s" % exc)
        if results["png"] is None and shutil.which("rsvg-convert"):
            try:
                _png_via_rsvg(svg_path, png_path, png_scale)
                if util.is_png_bytes(png_path):
                    results["png"] = png_path
                    results["backends"]["png"] = "rsvg-convert"
            except Exception as exc:  # noqa: BLE001
                errors.append("png/rsvg: %s" % exc)
        # Last resort: rasterise the already-produced PDF.
        if results["png"] is None and results["pdf"]:
            try:
                _png_via_fitz(results["pdf"], png_path, png_scale)
                if util.is_png_bytes(png_path):
                    results["png"] = png_path
                    results["backends"]["png"] = "PyMuPDF(from PDF)"
            except Exception as exc:  # noqa: BLE001
                errors.append("png/fitz: %s" % exc)

    results["errors"] = errors
    natural = _natural_size(svg_bytes)
    if natural:
        results["svg_size"] = {"width": natural[0], "height": natural[1]}
    if results["png"]:
        dims = util.is_png_bytes(results["png"])
        results["png_size"] = {"width": dims[0], "height": dims[1],
                               "bytes": util.file_size(results["png"])}
    if results["pdf"]:
        results["pdf_bytes"] = util.file_size(results["pdf"])
    return results


if __name__ == "__main__":
    import json
    if len(sys.argv) < 3:
        util.eprint("usage: render.py IN.svg OUTDIR [PREFIX] [SCALE]")
        sys.exit(2)
    prefix = sys.argv[3] if len(sys.argv) > 3 else "apparatus"
    scale = float(sys.argv[4]) if len(sys.argv) > 4 else 2.0
    res = render_svg(sys.argv[1], sys.argv[2], prefix, scale)
    print(json.dumps(res, ensure_ascii=False))
    sys.exit(0 if (res["png"] or res["pdf"]) else 3)
