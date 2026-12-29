#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Greg Davill
# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Convert a KiCad 11 board to InteractiveHtmlBom's generic JSON.

KiCad 11 has no pcbnew Python module, which iBOM needs to open a .kicad_pcb, so
this reads the file directly. It stops on anything it cannot draw correctly
(custom pads, arc tracks) instead of leaving it out.

usage: ibom_json.py board.kicad_pcb out.json
"""
import json
import math
import sys

from sexpr import kid, kids, parse

SIDE = {"F.Cu": "F", "B.Cu": "B"}
DRAW = {"F.SilkS": ("silkscreen", "F"), "B.SilkS": ("silkscreen", "B"),
        "F.Fab": ("fabrication", "F"), "B.Fab": ("fabrication", "B")}


def nums(n):
    return [float(v) for v in n[1:]]


def yes(n, key):
    k = kid(n, key)
    return key in n or bool(k and (len(k) == 1 or k[1] == "yes"))


def unescape(s):
    return s.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")


def placer(x, y, rot):
    """Footprint-local to board coordinates. KiCad angles are counter-clockwise, y is down."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return lambda p: [round(x + p[0] * c + p[1] * s, 6), round(y - p[0] * s + p[1] * c, 6)]


def width(g):
    st = kid(g, "stroke")
    w = kid(st, "width") if st else kid(g, "width")
    return float(w[1]) if w else 0


def arc_path(a, m, b):
    d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
    if abs(d) < 1e-9:
        return "M %g %g L %g %g" % (*a, *b)
    q = [p[0] ** 2 + p[1] ** 2 for p in (a, m, b)]
    cx = (q[0] * (m[1] - b[1]) + q[1] * (b[1] - a[1]) + q[2] * (a[1] - m[1])) / d
    cy = (q[0] * (b[0] - m[0]) + q[1] * (a[0] - b[0]) + q[2] * (m[0] - a[0])) / d
    ang = [math.atan2(p[1] - cy, p[0] - cx) for p in (a, m, b)]
    sweep, mid = (ang[2] - ang[0]) % (2 * math.pi), (ang[1] - ang[0]) % (2 * math.pi)
    cw = mid < sweep                      # increasing angle, which is clockwise on a y-down page
    span = sweep if cw else 2 * math.pi - sweep
    r = math.hypot(a[0] - cx, a[1] - cy)
    return "M %.6f %.6f A %.6f %.6f 0 %d %d %.6f %.6f" % (*a, r, r, span > math.pi, cw, *b)


def shape(g, at):
    kind, w = g[0].split("_")[1], width(g)
    fill = kid(g, "fill")
    filled = int(bool(fill) and fill[1] in ("yes", "solid"))
    p = {k: at(nums(kid(g, k))) for k in ("start", "mid", "end", "center") if kid(g, k)}
    if kind == "line":
        return {"type": "segment", "start": p["start"], "end": p["end"], "width": w}
    if kind == "arc":
        return {"type": "arc", "width": w, "svgpath": arc_path(p["start"], p["mid"], p["end"])}
    if kind == "circle":
        return {"type": "circle", "start": p["center"], "radius": math.dist(p["center"], p["end"]),
                "filled": filled, "width": w}
    if kind == "rect":
        (x1, y1), (x2, y2) = nums(kid(g, "start")), nums(kid(g, "end"))
        pts = [at(q) for q in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]
    elif kind == "poly":
        pts = [at(nums(q)) for q in kids(kid(g, "pts"), "xy")]
    else:
        sys.exit("ibom_json: cannot draw %s" % g[0])
    return {"type": "polygon", "pos": [0, 0], "angle": 0, "polygons": [pts], "filled": filled, "width": w}


def text(g, s, at, upright=False, **flags):
    e = kid(g, "effects")
    font, j = kid(e, "font"), (kid(e, "justify") or [])[1:]
    h, w = nums(kid(font, "size"))
    th = kid(font, "thickness")
    pos = nums(kid(g, "at"))
    ang = pos[2] if len(pos) > 2 else 0
    just = [-1 if "left" in j else 1 if "right" in j else 0,
            -1 if "top" in j else 1 if "bottom" in j else 0]
    if upright and 90 < ang % 360 <= 270:
        ang, just = ang - 180, [-just[0], -just[1]]
    return {"pos": at(pos), "text": s, "height": h, "width": w, "justify": just,
            "thickness": float(th[1]) if th else h * 0.15, "angle": ang % 360,
            "attr": ["mirrored"] if "mirror" in j else [], **flags}


def pad(p, ref, at, first):
    kind, form = p[2], p[3]
    layers = kid(p, "layers")[1:]
    pos = nums(kid(p, "at"))
    out = {"layers": [s for s in "FB" if s + ".Cu" in layers or "*.Cu" in layers or "F&B.Cu" in layers],
           "pos": at(pos), "size": nums(kid(p, "size")), "angle": pos[2] if len(pos) > 2 else 0,
           "shape": form, "type": "th" if "thru_hole" in kind else "smd"}
    if form == "roundrect":
        out["radius"] = min(out["size"]) * float(kid(p, "roundrect_rratio")[1])
        ch = kid(p, "chamfer")
        if ch:
            bits = {"top_left": 1, "top_right": 2, "bottom_left": 4, "bottom_right": 8}
            out.update(shape="chamfrect", chamfpos=sum(bits[c] for c in ch[1:]),
                       chamfratio=float(kid(p, "chamfer_ratio")[1]))
    elif form not in ("rect", "circle", "oval"):
        sys.exit("ibom_json: %s pad %s has shape %s, which is not supported" % (ref, p[1], form))
    drill = kid(p, "drill")
    if out["type"] == "th":
        v = [float(x) for x in drill[1:] if not isinstance(x, list) and x != "oval"]
        out.update(drillshape="oblong" if "oval" in drill else "circle", drillsize=[v[0], v[-1]])
    off = kid(drill, "offset") if drill else None
    if off:
        out["offset"] = nums(off)
    if kid(p, "net"):
        out["net"] = kid(p, "net")[-1]
    if first:
        out["pin1"] = 1
    return out


def convert(b):
    drawings = {k: {"F": [], "B": []} for k in ("silkscreen", "fabrication")}
    edges, feet, comps = [], [], []
    tracks, zones = {"F": [], "B": []}, {"F": [], "B": []}

    def draw(layer, d):
        if layer in DRAW:
            kind, side = DRAW[layer]
            drawings[kind][side].append(d)

    def graphics(n, prefix, at):
        for g in n:
            if isinstance(g, list) and g[0].startswith(prefix) and g[0] != prefix + "text" and kid(g, "layer"):
                layer = kid(g, "layer")[1]
                if layer == "Edge.Cuts":
                    edges.append(shape(g, at))
                elif layer in DRAW:
                    draw(layer, shape(g, at))

    here = placer(0, 0, 0)
    graphics(b, "gr_", here)
    for t in kids(b, "gr_text"):
        if kid(t, "layer")[1] in DRAW:
            draw(kid(t, "layer")[1], text(t, unescape(t[1]), here))

    for f in kids(b, "footprint"):
        props = {p[1]: p for p in kids(f, "property")}
        ref, val = props["Reference"][2], props["Value"][2]
        side = SIDE[kid(f, "layer")[1]]
        tr = kid(f, "transform")
        if tr:
            (x, y), rot = nums(kid(tr, "translate")), float(kid(tr, "rotate")[1])
        else:
            x, y, rot = (nums(kid(f, "at")) + [0])[:3]
        at = placer(x, y, rot)
        graphics(f, "fp_", at)
        copper = [{"layer": SIDE[kid(g, "layer")[1]], "drawing": shape(g, at)} for g in f
                  if isinstance(g, list) and g[0].startswith("fp_") and g[0] != "fp_text"
                  and kid(g, "layer") and kid(g, "layer")[1] in SIDE]
        for name, flag in (("Reference", "ref"), ("Value", "val")):
            p = props[name]
            if not yes(p, "hide") and not yes(kid(p, "effects"), "hide"):
                draw(kid(p, "layer")[1], text(p, unescape(p[2]), at, True, **{flag: 1}))
        for t in kids(f, "fp_text"):
            if not yes(t, "hide"):
                s = unescape(t[2]).replace("${REFERENCE}", ref).replace("${VALUE}", val)
                draw(kid(t, "layer")[1], text(t, s, at, True))

        pads = kids(f, "pad")
        named = sorted(p[1] for p in pads if p[1])
        one = next((n for n in ("1", "A", "A1", "P1", "PAD1") if n in named), named[0] if named else None)
        # Outline used for highlighting: the courtyard, or the pads if there is none.
        pts = []
        for g in f:
            if isinstance(g, list) and g[0].startswith("fp_") and kid(g, "layer") \
                    and kid(g, "layer")[1].endswith(".CrtYd"):
                if g[0] == "fp_circle":
                    c, e = nums(kid(g, "center")), nums(kid(g, "end"))
                    r = math.dist(c, e)
                    pts += [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
                elif g[0] == "fp_poly":
                    pts += [nums(q) for q in kids(kid(g, "pts"), "xy")]
                else:
                    pts += [nums(kid(g, k)) for k in ("start", "end")]
        if not pts:
            for p in pads:
                (px, py), r = nums(kid(p, "at"))[:2], max(nums(kid(p, "size"))) / 2
                pts += [(px - r, py - r), (px + r, py + r)]
        lo, hi = [min(p[i] for p in pts) for i in (0, 1)], [max(p[i] for p in pts) for i in (0, 1)]
        attr = kid(f, "attr") or []
        feet.append({"ref": ref, "center": [x, y], "layer": side, "drawings": copper,
                     "bbox": {"pos": [x, y], "angle": rot, "relpos": lo,
                              "size": [hi[0] - lo[0], hi[1] - lo[1]]},
                     "pads": [pad(p, ref, at, p[1] == one) for p in pads]})
        extra = {k: p[2] for k, p in props.items() if k not in ("Reference", "Value", "Footprint")}
        comps.append({"ref": ref, "val": val, "footprint": f[1].split(":")[-1], "layer": side,
                      "attr": "Virtual" if "exclude_from_bom" in attr else "", "extra_fields": extra})

    for t in kids(b, "segment"):
        s = SIDE.get(kid(t, "layer")[1])
        if s:
            tracks[s].append({"start": nums(kid(t, "start")), "end": nums(kid(t, "end")),
                              "width": float(kid(t, "width")[1]), "net": kid(t, "net")[-1]})
    if kids(b, "arc"):
        sys.exit("ibom_json: arc tracks are not supported")
    for v in kids(b, "via"):
        p = nums(kid(v, "at"))
        for s in "FB":
            tracks[s].append({"start": p, "end": p, "width": float(kid(v, "size")[1]),
                              "net": kid(v, "net")[-1]})
    for z in kids(b, "zone"):
        nt = kid(z, "net")
        for fp in kids(z, "filled_polygon"):
            s = SIDE.get(kid(fp, "layer")[1])
            if s:
                zones[s].append({"polygons": [[nums(q) for q in kids(kid(fp, "pts"), "xy")]],
                                 "net": nt[-1] if nt else ""})

    xs = [c for e in edges for k in ("start", "end") if k in e for c in [e[k]]]
    tb = kid(b, "title_block") or []
    meta = {k: (kid(tb, s) or [0, ""])[1] for k, s in
            (("title", "title"), ("revision", "rev"), ("company", "company"), ("date", "date"))}
    nets = {p["net"] for f in feet for p in f["pads"] if "net" in p}
    nets |= {t["net"] for s in tracks.values() for t in s}
    return {"spec_version": 1, "components": comps, "pcbdata": {
        "edges_bbox": {"minx": min(p[0] for p in xs), "miny": min(p[1] for p in xs),
                       "maxx": max(p[0] for p in xs), "maxy": max(p[1] for p in xs)},
        "edges": edges, "drawings": drawings, "footprints": feet, "metadata": meta,
        "tracks": tracks, "zones": zones, "nets": sorted(nets)}}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = convert(parse(fh.read()))
    with open(sys.argv[2], "w", encoding="utf-8") as fh:
        json.dump(data, fh)
