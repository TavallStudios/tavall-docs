#!/usr/bin/env python3
"""Render local PNG/JPEG screenshots and a pair of static SVG/HTML graphs.

Default: a standalone dark report page. `--t3-navigable`: the T3 chat form (rule
`output.t3-chat-navigable-html-images`) for `html_preview` + `html_render`: transparent page,
T3 theme variables, fluid width, one tab per screenshot group, a carousel per tab with
thumbnails, counter, arrow keys and a lightbox, and the optional Atlas Before/After diff."""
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


T3_PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; script-src 'unsafe-inline'; frame-src data:">
<title>@TITLE@</title>
<style>
:root{color-scheme:dark light}*{box-sizing:border-box}
html,body{background:transparent;margin:0}
body{color:var(--foreground,#ececec);font:14px/1.45 var(--font-sans,system-ui)}
main{width:100%;min-width:0;overflow-wrap:anywhere}
h1{font-size:clamp(18px,3vw,22px);margin:0 0 4px}h2{font-size:15px;margin:0}p{margin:0 0 12px;color:var(--muted-foreground,#a1a1aa)}
button{cursor:pointer;color:inherit;font:inherit;background:transparent;border:1px solid var(--border,#2a2a2a);border-radius:calc(var(--radius,10px) - 2px);padding:6px 10px;min-height:36px}
button:hover,button[aria-pressed=true],button[aria-selected=true]{border-color:var(--ring,#7aa2ff);color:var(--foreground,#fff);background:var(--accent,rgba(255,255,255,.06))}
button:focus-visible{outline:2px solid var(--ring,#7aa2ff);outline-offset:2px}
[role=tablist]{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}
section{border:1px solid var(--border,#2a2a2a);border-radius:var(--radius,10px);padding:16px;margin:0 0 12px;min-width:0}
header{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin:0 0 10px}
header nav,[data-thumbs]{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
figure{margin:0}figure>button{display:block;width:100%;padding:4px;background:var(--code-background,rgba(0,0,0,.25))}
img{display:block;max-width:100%;height:auto;margin:auto;max-height:520px;object-fit:contain}
figcaption{margin-top:8px;color:var(--muted-foreground,#a1a1aa)}
[data-thumbs]{margin-top:10px}[data-thumb]{padding:2px;min-height:0}[data-thumb] img{width:72px;height:44px;object-fit:cover}
output{color:var(--muted-foreground,#a1a1aa);min-width:48px;text-align:center}
.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:10px}
article{border:1px solid var(--border,#2a2a2a);border-radius:var(--radius,10px);padding:10px;min-width:0}
iframe{display:block;width:100%;height:180px;border:0}
dialog{max-width:96%;border:1px solid var(--border,#2a2a2a);border-radius:var(--radius,10px);background:var(--popover,#111);color:var(--popover-foreground,#eee);padding:10px}
dialog img{max-height:80svh}dialog::backdrop{background:rgba(0,0,0,.8)}
@media(max-width:480px){section{padding:10px}[data-thumb] img{width:56px;height:36px}}
</style>
<main data-tavall-output-point="@ID@" data-tavall-t3-navigable><h1>@TITLE@</h1><p>@SUMMARY@</p>
@TABS@
@ATLAS@
</main>
<script>
const tabs=[...document.querySelectorAll('[role=tab]')], groups=[...document.querySelectorAll('[role=tabpanel]')];
function pick(i){tabs.forEach((t,n)=>{t.setAttribute('aria-selected',String(n===i));t.tabIndex=n===i?0:-1;groups[n].hidden=n!==i});}
tabs.forEach((t,i)=>{t.addEventListener('click',()=>pick(i));t.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();const j=(i+(e.key==='ArrowLeft'?-1:1)+tabs.length)%tabs.length;pick(j);tabs[j].focus()}})});
if(tabs.length)pick(0);
document.querySelectorAll('[data-tavall-carousel]').forEach(reel=>{
 const slides=[...reel.querySelectorAll('figure')], thumbs=reel.querySelectorAll('[data-thumb]'), zoom=reel.querySelector('dialog');
 let current=0;
 function show(i){
  current=(i+slides.length)%slides.length;
  slides.forEach((s,n)=>{s.hidden=n!==current;thumbs[n].setAttribute('aria-pressed',String(n===current))});
  reel.querySelector('output').textContent=(current+1)+' / '+slides.length;
  zoom.querySelector('div').replaceChildren(slides[current].querySelector('img').cloneNode());
 }
 slides.forEach((s,i)=>{thumbs[i].addEventListener('click',()=>show(i));s.querySelector('button').addEventListener('click',()=>zoom.showModal())});
 zoom.querySelector('button').addEventListener('click',()=>zoom.close());
 reel.querySelector('[data-prev]').addEventListener('click',()=>show(current-1));
 reel.querySelector('[data-next]').addEventListener('click',()=>show(current+1));
 reel.addEventListener('keydown',e=>{if(e.target.closest('[role=tab]'))return;if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(current+(e.key==='ArrowLeft'?-1:1))}});
 show(0);
});
const panels=document.querySelectorAll('[data-tavall-atlas-diff] article');
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>{
 panels.forEach(p=>p.hidden=b.dataset.view!=='both' && b.dataset.view!==p.dataset.panel);
 document.querySelectorAll('[data-view]').forEach(t=>t.setAttribute('aria-pressed',String(t===b)));
}));
</script></html>"""
T3_REEL = """<section data-tavall-carousel aria-label="@LABEL@ screenshots" tabindex="0">
<header><h2>@LABEL@</h2><nav aria-label="@LABEL@ slides"><button data-prev aria-label="Previous slide">←</button>
<output aria-live="polite"></output><button data-next aria-label="Next slide">→</button></nav></header>
@SLIDES@<div data-thumbs aria-label="Thumbnails">@THUMBS@</div>
<dialog aria-label="Zoomed image"><button aria-label="Close zoom">Close</button><div></div></dialog></section>"""


def image_source(path):
    raw = Path(path).read_bytes()
    mime = 'png' if raw.startswith(b'\x89PNG\r\n\x1a\n') else 'jpeg' if raw.startswith(b'\xff\xd8\xff') else None
    if not mime:
        raise ValueError("Expected a PNG or JPEG")
    return f'data:image/{mime};base64,' + base64.b64encode(raw).decode()


def render_t3(title, summary, point, groups, before=None, after=None, metrics=None):
    """T3 chat form: `groups` is an ordered list of (tab label, [image paths]); one tab per group."""
    if not re.fullmatch('[a-z][a-z0-9_.-]{0,63}', point) or not title.strip():
        raise ValueError("Invalid title or point id")
    groups = [(label, list(paths)) for label, paths in groups if paths]
    if not groups and before is None and after is None:
        raise ValueError("Give at least one image or an Atlas Before/After pair")
    tabs, reels = [], []
    for g, (label, paths) in enumerate(groups):
        slides, thumbs = [], []
        for i, path in enumerate(paths, 1):
            src = image_source(path)
            caption = escape(Path(path).stem.replace('-', ' '))
            slides.append(f'<figure><button aria-label="Zoom {caption}"><img src="{src}" alt="{escape(label)}: {caption}"></button><figcaption>{caption}</figcaption></figure>')
            thumbs.append(f'<button data-thumb aria-label="Slide {i}: {caption}"><img src="{src}" alt=""></button>')
        reel = T3_REEL.replace('@LABEL@', escape(label)).replace('@SLIDES@', ''.join(slides)).replace('@THUMBS@', ''.join(thumbs))
        tabs.append(f'<button role="tab" id="tab-{g}" aria-controls="group-{g}" aria-selected="{str(g == 0).lower()}">{escape(label)} · {len(paths)}</button>')
        reels.append(f'<div role="tabpanel" id="group-{g}" aria-labelledby="tab-{g}">{reel}</div>')
    tablist = f'<div role="tablist" aria-label="Screenshot groups">{"".join(tabs)}</div>' if tabs else ''
    atlas = ''
    if before is not None or after is not None:
        if not before or not after:
            raise ValueError("Provide both Atlas graphs")
        a, b = metrics or (None, None)
        panels = panel('Before', before, '' if a is None else str(a))
        panels += panel('After', after, '' if b is None else f'{b} (Δ {b-a:+g})')
        atlas = ATLAS.replace('@PANELS@', panels)
    values = dict(TITLE=escape(title), SUMMARY=escape(summary), ID=point, TABS=tablist + ''.join(reels), ATLAS=atlas)
    return re.sub('@([A-Z]+)@', lambda m: values[m[1]], T3_PAGE)


def group_images(paths, by='parent'):
    """Ordered (label, paths) groups: by parent folder name (e.g. desktop-1440, phone-390) or one group."""
    if by == 'none':
        return [('Screenshots', list(paths))]
    groups = {}
    for path in paths:
        groups.setdefault(Path(path).parent.name or 'Screenshots', []).append(path)
    return list(groups.items())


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
    parser.add_argument('--t3-navigable', action='store_true',
                        help='T3 chat form for html_preview + html_render (tabs, carousel, lightbox, theme variables)')
    parser.add_argument('--group-by', choices=('parent', 'none'), default='parent',
                        help='--t3-navigable: one tab per image folder (default) or one tab')
    args = parser.parse_args()
    if args.t3_navigable:
        args.output.write_text(render_t3(args.title, args.summary, args.output_point,
                                         group_images(args.image, args.group_by),
                                         args.atlas_before and args.atlas_before.read_text(),
                                         args.atlas_after and args.atlas_after.read_text(), args.metrics), encoding='utf-8')
        raise SystemExit(0)
    args.output.write_text(render(args.title, args.summary, args.output_point, args.image,
                                  args.atlas_before and args.atlas_before.read_text(),
                                  args.atlas_after and args.atlas_after.read_text(), args.metrics), encoding='utf-8')
