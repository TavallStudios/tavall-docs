#!/usr/bin/env python3
"""Render Tavall Architecture Atlas chart specs to SVG in the canonical Agent WebMCP style.

Style source: tavall-docs docs/quality/DIAGRAM_STANDARDS.md ("Visual Grammar").
Input: charts.json (array of chart specs, see atlas-facts brief). Output: one SVG per chart.
"""
import argparse
import html
import json
from pathlib import Path

W = 1600
MARGIN = 82
GAP_X = 46
CARD_H = 124
CARD_H_SUB = 150
ROW_GAP = 104
FONT = 'Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif'

STYLE = f"""
.t{{font-family:{FONT};fill:#F8FAFC}}
.m{{fill:#A8B3C4}}.title{{font-size:54px;font-weight:760;letter-spacing:-1px}}.sub{{font-size:25px}}
.head{{font-weight:700}}.small{{font-size:21px}}
.card{{fill:#111823;stroke:#2B3646;stroke-width:2}}.soft{{fill:#0D141E;stroke:#263243;stroke-width:2}}
.emph{{fill:#0D1A25;stroke:#5FD6F3;stroke-width:2.5}}.ext{{fill:#0D141E;stroke:#2B3646;stroke-width:2;stroke-dasharray:6 6}}
.excl{{fill:#291318;stroke:#FB7185;stroke-width:2}}.frame{{fill:none;stroke:#263243;stroke-width:2}}
.frameok{{fill:#0D211D;stroke:#34D399;stroke-width:2}}.framebad{{fill:#1E1014;stroke:#FB7185;stroke-width:2}}
.line{{stroke:#7DD3FC;stroke-width:4;fill:none}}.dash{{stroke:#A78BFA;stroke-width:4;stroke-dasharray:12 10;fill:none}}
"""


def esc(text):
    return html.escape(str(text), quote=True)


def wrap(text, size, width, em=0.6):
    """Greedy word wrap; em is a conservative average glyph width so fallback fonts still fit."""
    limit = max(4, int(width / (size * em)))
    lines, line = [], ""
    for word in str(text).split():
        candidate = f"{line} {word}".strip()
        if len(candidate) <= limit or not line:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def fit(text, width, sizes=(30, 27, 24, 22), em=0.62, max_lines=2):
    for size in sizes:
        lines = wrap(text, size, width, em)
        if len(lines) <= max_lines:
            return size, lines
    return sizes[-1], wrap(text, sizes[-1], width, em)


def layout(chart):
    rows = chart["rows"]
    nodes = chart["nodes"]
    has_sub = any(nodes[n].get("sub") for row in rows for n in row)
    card_h = CARD_H_SUB if has_sub else CARD_H
    bullets = chart.get("bullets", [])[:3]
    top = 118 + 34 * len(bullets) + (60 if chart.get("groups") else 30)
    boxes = {}
    for r, row in enumerate(rows):
        n = len(row)
        w = min(440 if n == 1 else 360, (W - 2 * MARGIN - (n - 1) * GAP_X) / n)
        total = n * w + (n - 1) * GAP_X
        x0 = (W - total) / 2
        y = top + r * (card_h + ROW_GAP)
        for i, node in enumerate(row):
            boxes[node] = (x0 + i * (w + GAP_X), y, w, card_h, r)
    height = top + len(rows) * (card_h + ROW_GAP) - ROW_GAP + 90
    return boxes, height, bullets


def side_path(a, b):
    """Route around the right side so the edge never crosses an intervening card."""
    ax, ay, aw, ah, _ = a
    bx, by, bw, bh, _ = b
    x1, y1 = ax + aw, ay + ah / 2
    x2, y2 = bx + bw, by + bh / 2
    xr = max(x1, x2) + 80
    return f"M{x1:.0f} {y1:.0f} C{xr:.0f} {y1:.0f} {xr:.0f} {y2:.0f} {x2 + 4:.0f} {y2:.0f}", (xr - 20, (y1 + y2) / 2)


def blocked(a, b, boxes):
    """True when a straight edge between a and b would pass through a card in a row between them."""
    lo, hi = sorted((a[4], b[4]))
    xa, xb = a[0] + a[2] / 2, b[0] + b[2] / 2
    left, right = min(xa, xb) - 12, max(xa, xb) + 12
    return any(lo < box[4] < hi and box[0] < right and box[0] + box[2] > left for box in boxes.values())


def edge_path(a, b, boxes):
    ax, ay, aw, ah, ar = a
    bx, by, bw, bh, br = b
    if ar != br and blocked(a, b, boxes):
        return side_path(a, b)
    if br < ar and abs((ax + aw / 2) - (bx + bw / 2)) < 20:  # feedback in one column
        return side_path(a, b)
    if br < ar:  # upward: source top to target bottom
        x1, y1, x2, y2 = ax + aw / 2, ay, bx + bw / 2, by + bh
        dy = (y1 - y2) / 2
        return f"M{x1:.0f} {y1:.0f} C{x1:.0f} {y1 - dy:.0f} {x2:.0f} {y2 + dy:.0f} {x2:.0f} {y2 + 4:.0f}", ((x1 + x2) / 2, (y1 + y2) / 2)
    if br > ar:  # downward
        x1, y1, x2, y2 = ax + aw / 2, ay + ah, bx + bw / 2, by
        dy = (y2 - y1) / 2
        return f"M{x1:.0f} {y1:.0f} C{x1:.0f} {y1 + dy:.0f} {x2:.0f} {y2 - dy:.0f} {x2:.0f} {y2 - 4:.0f}", ((x1 + x2) / 2, (y1 + y2) / 2)
    if br == ar:  # same row
        if bx > ax:
            x1, x2 = ax + aw, bx
        else:
            x1, x2 = ax, bx + bw
        y = ay + ah / 2
        return f"M{x1:.0f} {y:.0f} L{x2 + (-4 if bx > ax else 4):.0f} {y:.0f}", ((x1 + x2) / 2, ay - 22)


def render(chart):
    boxes, height, bullets = layout(chart)
    nodes = chart["nodes"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height:.0f}" viewBox="0 0 {W} {height:.0f}" role="img" aria-labelledby="title desc">',
           f'<title id="title">{esc(chart["title"])}</title>',
           f'<desc id="desc">{esc("; ".join(bullets) or chart["title"])}. Sources: {esc(", ".join(chart.get("sources", [])))}</desc>',
           '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#090B0F"/><stop offset="1" stop-color="#10151D"/></linearGradient>',
           f"<style>{STYLE}</style>",
           '<marker id="a" markerUnits="userSpaceOnUse" markerWidth="18" markerHeight="18" refX="15" refY="9" orient="auto"><path d="M0 0L18 9L0 18Z" fill="#7DD3FC"/></marker>',
           '<marker id="p" markerUnits="userSpaceOnUse" markerWidth="18" markerHeight="18" refX="15" refY="9" orient="auto"><path d="M0 0L18 9L0 18Z" fill="#A78BFA"/></marker></defs>',
           f'<rect width="{W}" height="{height:.0f}" rx="34" fill="url(#bg)"/>',
           f'<text x="{MARGIN}" y="92" class="t title">{esc(chart["title"])}</text>']
    for i, bullet in enumerate(bullets):
        out.append(f'<text x="{MARGIN}" y="{138 + 34 * i}" class="t sub m">• {esc(bullet)}</text>')

    grouped = {m for g in chart.get("groups", []) for m in g["members"]}
    loose = [n for n in nodes if nodes[n].get("kind") == "excluded" and n not in grouped]
    groups = list(chart.get("groups", [])) + ([{"label": "Not allowed", "members": loose}] if loose else [])
    for group in groups:
        members = [boxes[m] for m in group["members"] if m in boxes]
        if not members:
            continue
        x0 = min(b[0] for b in members) - 24
        y0 = min(b[1] for b in members) - 52
        x1 = max(b[0] + b[2] for b in members) + 24
        y1 = max(b[1] + b[3] for b in members) + 24
        kinds = {nodes[m].get("kind", "default") for m in group["members"] if m in nodes}
        cls = "framebad" if kinds == {"excluded"} else "frame"
        out.append(f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{x1 - x0:.0f}" height="{y1 - y0:.0f}" rx="30" class="{cls}"/>')
        out.append(f'<text x="{x0 + 22:.0f}" y="{y0 + 34:.0f}" class="t small m">{esc(group["label"])}</text>')

    labels = []
    for edge in chart.get("edges", []):
        if edge["from"] not in boxes or edge["to"] not in boxes:
            raise ValueError(f'{chart["id"]}: edge references unknown node {edge}')
        path, mid = edge_path(boxes[edge["from"]], boxes[edge["to"]], boxes)
        alt = edge.get("style") == "alt"
        out.append(f'<path d="{path}" class="{"dash" if alt else "line"}" marker-end="url(#{"p" if alt else "a"})"/>')
        if edge.get("label"):
            labels.append((mid, edge["label"], alt))

    for node, (x, y, w, h, _) in boxes.items():
        spec = nodes[node]
        cls = {"emphasis": "emph", "external": "ext", "excluded": "excl"}.get(spec.get("kind", "default"), "card")
        out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="26" class="{cls}"/>')
        size, lines = fit(spec["label"], w - 36)
        sub = spec.get("sub")
        sub_size, sub_lines = fit(sub, w - 36, sizes=(21, 19, 17), em=0.56, max_lines=2) if sub else (0, [])
        block = len(lines) * size * 1.15 + len(sub_lines) * sub_size * 1.25 + (8 if sub else 0)
        ty = y + (h - block) / 2 + size * 0.9
        cx = x + w / 2
        for line in lines:
            out.append(f'<text x="{cx:.0f}" y="{ty:.0f}" text-anchor="middle" class="t head" font-size="{size}">{esc(line)}</text>')
            ty += size * 1.15
        ty += 8 if sub else 0
        for line in sub_lines:
            out.append(f'<text x="{cx:.0f}" y="{ty:.0f}" text-anchor="middle" class="t m" font-size="{sub_size}">{esc(line)}</text>')
            ty += sub_size * 1.25

    for (mx, my), text, alt in labels:
        width = len(text) * 11 + 26
        out.append(f'<rect x="{mx - width / 2:.0f}" y="{my - 18:.0f}" width="{width:.0f}" height="32" rx="12" class="soft"/>')
        out.append(f'<text x="{mx:.0f}" y="{my + 5:.0f}" text-anchor="middle" class="t small" fill="{"#A78BFA" if alt else "#7DD3FC"}" style="fill:{"#A78BFA" if alt else "#7DD3FC"}">{esc(text)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def validate(chart):
    assert len(chart.get("bullets", [])) <= 3, chart["id"]
    assert len(chart["rows"]) <= 5 and all(len(r) <= 4 for r in chart["rows"]), chart["id"]
    placed = [n for row in chart["rows"] for n in row]
    assert len(placed) == len(set(placed)), f'{chart["id"]}: node placed twice'
    assert set(placed) == set(chart["nodes"]), f'{chart["id"]}: rows and nodes differ'
    assert chart.get("sources"), f'{chart["id"]}: no sources'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("charts")
    parser.add_argument("out")
    args = parser.parse_args()
    charts = json.loads(Path(args.charts).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for chart in charts:
        validate(chart)
        (out / f'{chart["id"]}.svg').write_text(render(chart), encoding="utf-8")
    print(f"{len(charts)} charts rendered to {out}")


if __name__ == "__main__":
    main()
