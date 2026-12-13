#!/usr/bin/env python3
"""Render local PNG/JPEG screenshots and a pair of static SVG/HTML graphs."""
import argparse
import base64
from html import escape
from pathlib import Path
import re

PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; script-src 'unsafe-inline'; frame-src data:">
<title>@TITLE@</title>
<style>
*{box-sizing:border-box}html{color-scheme:dark;background:#0b0e14;color:#edf2ff;font:16px/1.45 system-ui}
body{margin:0}main{max-width:1140px;padding:clamp(16px,4vw,48px);margin:auto;overflow-wrap:anywhere}
h1,h2,p{margin:0 0 12px}h1{font-size:clamp(28px,4vw,42px);letter-spacing:-.04em}
h2{font-size:20px}p,figcaption{color:#bec8da}small,strong{color:#81e4cc;letter-spacing:.12em}
section,article,dialog{background:#141a25;border:1px solid #303a4d;border-radius:16px;padding:16px;min-width:0}
section{margin-top:22px}article{background:#0c111b}button{cursor:pointer;color:inherit;font:inherit;background:#242f42;border:1px solid #43516b;border-radius:9px;padding:8px 13px;min-height:44px}
button:hover,button[aria-pressed=true]{border-color:#81e4cc;color:#81e4cc}button:focus-visible{outline:3px solid #ffbe72}
nav,header{display:flex;gap:10px;align-items:center;flex-wrap:wrap}header{justify-content:space-between;margin-bottom:12px}
.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px}
iframe{display:block;width:100%;height:185px;border:0}figure{margin:0}img{display:block;max-width:100%;margin:auto;max-height:360px;object-fit:contain}
figure button{width:100%;background:#090d14;padding:4px}figcaption,nav{margin-top:10px}
[data-thumb]{padding:3px}nav img{width:64px;height:40px}dialog{max-width:96vw}dialog img{max-height:80vh}dialog::backdrop{background:#000c}
@media(max-width:600px){section,article{padding:10px}iframe{height:145px}button{font-size:14px}}
</style>
<main data-tavall-output-point="@ID@"><small>FORGE / WORKFLOW OUTPUT</small><h1>@TITLE@</h1><p>@SUMMARY@</p>
@ATLAS@
@IMAGES@
</main>
<script>
const panels=document.querySelectorAll('article');
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{
 panels.forEach(p=>p.hidden=b.dataset.view!=='both' && b.dataset.view!==p.dataset.panel);
 document.querySelectorAll('[data-view]').forEach(t=>t.setAttribute('aria-pressed',String(t===b)));
});
const reel=document.querySelector('[data-tavall-carousel]');
if(reel){
 const slides=[...reel.querySelectorAll('figure')], thumbs=reel.querySelectorAll('[data-thumb]'), zoom=reel.querySelector('dialog');
 let current=0;
 function show(i){
  current=(i+slides.length)%slides.length;
  slides.forEach((s,n)=>{s.hidden=n!==current;thumbs[n].setAttribute('aria-pressed',String(n===current))});
  reel.querySelector('output').textContent=(current+1)+' / '+slides.length;
  zoom.querySelector('div').replaceChildren(slides[current].querySelector('img').cloneNode());
 }
 slides.forEach((s,i)=>{thumbs[i].onclick=()=>show(i);s.querySelector('button').onclick=()=>zoom.showModal()});
 zoom.querySelector('button').onclick=()=>zoom.close();
 reel.querySelector('[data-prev]').onclick=()=>show(current-1);
 reel.querySelector('[data-next]').onclick=()=>show(current+1);
 reel.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(current+(e.key==='ArrowLeft'?-1:1))}});
 show(0);
}
</script></html>"""
ATLAS = """<section data-tavall-atlas-diff><header><h2>Atlas · Before vs. After</h2><nav aria-label="Graph view">
<button data-view="both" aria-pressed="true">Split</button><button data-view="before">Before</button><button data-view="after">After</button></nav></header>
<div class="panels">@PANELS@</div></section>"""
CAROUSEL = """<section data-tavall-carousel aria-label="Screenshot carousel" tabindex="0">
<header><h2>Visual evidence</h2><nav aria-label="Slides"><button data-prev aria-label="Previous slide">←</button>
<output aria-live="polite"></output><button data-next aria-label="Next slide">→</button></nav></header>
@SLIDES@<nav aria-label="Thumbnails">@THUMBS@</nav>
<dialog aria-label="Zoomed image"><button>Close</button><div></div></dialog></section>"""


def panel(label, graph, metric):
    if not graph.strip() or re.search(r'<(?:script|iframe|object|embed|link|base|meta)\b|\bon\w+\s*=|@import|url\s*\(|(?:src|href)\s*=', graph, re.I):
        raise ValueError("Use static self-contained graph markup")
    content = '<meta charset="utf-8"><style>body{margin:0;color:white;background:#0c111b}svg{width:100%;height:100vh}</style>' + graph
    data = base64.b64encode(content.encode()).decode()
    return (f'<article data-panel="{label.lower()}"><strong>{label}</strong> {escape(metric)}'
            f'<iframe sandbox title="{label} Atlas graph" src="data:text/html;base64,{data}"></iframe></article>')


def render(title, summary, point, images=(), before=None, after=None, metrics=None):
    if not re.fullmatch('[a-z][a-z0-9_.-]{0,63}', point) or not title.strip():
        raise ValueError("Invalid title or point id")
    atlas = reel = ''
    if before is not None or after is not None:
        if not before or not after:
            raise ValueError("Provide both Atlas graphs")
        a, b = metrics or (None, None)
        panels = panel('Before', before, '' if a is None else str(a))
        panels += panel('After', after, '' if b is None else f'{b} (Δ {b-a:+g})')
        atlas = ATLAS.replace('@PANELS@', panels)
    slides, thumbs = [], []
    for i, path in enumerate(images, 1):
        raw = Path(path).read_bytes()
        mime = 'png' if raw.startswith(b'\x89PNG\r\n\x1a\n') else 'jpeg' if raw.startswith(b'\xff\xd8\xff') else None
        if not mime:
            raise ValueError("Expected a PNG or JPEG")
        src = f'data:image/{mime};base64,' + base64.b64encode(raw).decode()
        caption = escape(Path(path).stem.replace('-', ' '))
        slides.append(f'<figure><button aria-label="Zoom slide {i}"><img src="{src}" alt="{caption}"></button><figcaption>{caption}</figcaption></figure>')
        thumbs.append(f'<button data-thumb aria-label="Slide {i}"><img src="{src}" alt=""></button>')
    if slides:
        reel = CAROUSEL.replace('@SLIDES@', ''.join(slides)).replace('@THUMBS@', ''.join(thumbs))
    values = dict(TITLE=escape(title), SUMMARY=escape(summary), ID=point, ATLAS=atlas, IMAGES=reel)
    return re.sub('@([A-Z]+)@', lambda m: values[m[1]], PAGE)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--title', required=True)
    parser.add_argument('--summary', default='')
    parser.add_argument('--output-point', default='report')
    parser.add_argument('--image', action='append', default=[], type=Path)
    parser.add_argument('--atlas-before', type=Path)
    parser.add_argument('--atlas-after', type=Path)
    parser.add_argument('--metrics', type=float, nargs=2)
    parser.add_argument('-o', '--output', required=True, type=Path)
    args = parser.parse_args()
    args.output.write_text(render(args.title, args.summary, args.output_point, args.image,
                                  args.atlas_before and args.atlas_before.read_text(),
                                  args.atlas_after and args.atlas_after.read_text(), args.metrics), encoding='utf-8')
