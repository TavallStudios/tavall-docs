"""Structural checks for portable visual reports and Workflow declarations."""
from html.parser import HTMLParser
import base64
import binascii
import json
import os
from pathlib import Path
import re

HTML = 'output.html-visual-first-class'
ATLAS = 'output.atlas-before-after-required'
CAROUSEL = 'output.image-html-carousel-required'
POINT = 'output.workflow-output-point-contract'
RULES = (HTML, ATLAS, CAROUSEL, POINT)
ATLAS_FILES = {'TAVALL_UNIFIED_ATLAS.html', 'atlas-data.json'}


def manifest_errors(manifest):
    if not isinstance(manifest, dict):
        return ['expected a Workflow object']
    points = manifest.get('output_points', [])
    if not isinstance(points, list) or len(points) > 64:
        return ['expected an output_points array of at most 64 entries']
    if not points:
        return []
    hooks = manifest.get('hooks')
    if not isinstance(hooks, list):
        return ['missing hooks']
    ids = {h['id'] for h in hooks if isinstance(h, dict) and isinstance(h.get('id'), str)
           and h.get('trigger') in ('EVERY_MESSAGE', 'EVENT', 'INTENT')}
    seen, errors = set(), []
    for i, p in enumerate(points):
        if not isinstance(p, dict):
            errors.append(f'point {i} must be an object')
            continue
        for key, pattern in [('id', '[a-z][a-z0-9_.-]{0,63}'), ('kind', '[a-z][a-z0-9_]{0,63}'),
                             ('title', '[^\\x00-\\x1f]{1,128}'), ('template', '[^\\x00-\\x1f]{1,64}')]:
            value = p.get(key)
            if not isinstance(value, str) or not value.strip() or not re.fullmatch(pattern, value):
                errors.append(f'point {i}: invalid {key}')
        if str(p.get('id')) in seen:
            errors.append(f'point {i}: duplicate id')
        seen.add(str(p.get('id')))
        for key, pattern in [('hooks', '.+'), ('lintRules', '[a-z][a-z0-9.-]*'),
                             ('requiredSections', '[a-z][a-z0-9_-]*')]:
            values = p.get(key)
            if not isinstance(values, list) or not 1 <= len(values) <= 64 or any(
                    not isinstance(v, str) or len(v) > 128 or not re.fullmatch(pattern, v)
                    or (key == 'hooks' and v not in ids) for v in values):
                errors.append(f'point {i}: invalid {key}')
    return errors


class Report(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.stack, self.visible, self.scripts, self.styles = [], [], [], [], []

    def handle_starttag(self, tag, attrs):
        node = (tag, dict(attrs))
        self.tags.append((tag, node[1], self.stack.copy()))
        if tag not in 'area base br col embed hr img input link meta param source track wbr'.split():
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        tag = self.stack[-1][0] if self.stack else ''
        (self.styles if tag == 'style' else self.scripts if tag == 'script' else self.visible).append(data)


def check(source, changed=(), manifest=None, point=None):
    doc = Report()
    doc.feed(source)
    tags = doc.tags
    css, js, body = ''.join(doc.styles).lower(), ''.join(doc.scripts), ' '.join(doc.visible)
    result = {key: [] for key in RULES}
    bad = result[HTML]
    if not (any(t == 'html' and a.get('lang') for t,a,_ in tags)
            and any(a.get('name') == 'viewport' and 'device-width' in a.get('content','') for _,a,_ in tags)
            and re.search(r'color-scheme:\s*dark', css) and re.search('@media|clamp[(]|auto-fit', css)):
        bad.append('require language, mobile viewport, dark color scheme and responsive CSS')
    ids = {a.get('id') for _,a,_ in tags}
    if re.search(r'(?i)fetch\s*[(]|XMLHttpRequest|https?://', js):
        bad.append('external script dependency')
    if re.search(r'@import|url\(\s*["\x27]?(?!data:|#)', css) or re.search(r'\{\{|@[A-Z]+@|\$\{|file://|/(?:home|tmp|srv)/', body):
        bad.append('external CSS, raw local path or unresolved placeholder')
    images = []
    linked_images = 0
    for t,a,parents in tags:
        if t == 'a' and re.search(r'\.(png|jpg|jpeg|webp)(?:[?#]|$)', a.get('href') or '', re.I):
            linked_images += 1
        if t == 'img' and not any('data-thumb' in x for _,x in parents):
            images.append(parents)
            if not a.get('alt'):
                bad.append('missing image alternative')
        if t == 'img' and not a.get('src') or 'url(' in (a.get('style') or '').lower():
            bad.append('missing image source or inline URL')
        for key in ('src','srcset','href','xlink:href','poster','action','data'):
            if key not in a:
                continue
            url = a[key] or ''
            if url.startswith('#') and url[1:] in ids:
                continue
            if t == 'img' and key == 'src' and re.fullmatch('data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/]+=*', url):
                try:
                    raw = base64.b64decode(url.split(',', 1)[1], validate=True)
                    if not raw.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff', b'RIFF')):
                        bad.append('invalid image signature')
                except binascii.Error:
                    bad.append('invalid image data')
                continue
            if t == 'iframe' and a.get('sandbox') in (None,'') and 'sandbox' in a and url.startswith('data:text/html;base64,'):
                try:
                    graph = base64.b64decode(url.split(',', 1)[1], validate=True).decode()
                    if re.search(r'<(?:script|iframe|object|link|embed)\b|@import|url\s*\(|(?:src|href)\s*=', graph, re.I):
                        bad.append('embedded graph has active or external content')
                except (binascii.Error, UnicodeError):
                    bad.append('invalid embedded graph')
                continue
            bad.append(f'broken or external {t} {key}')
    slots = [a['data-tavall-output-point'] for _,a,_ in tags if 'data-tavall-output-point' in a]
    required = set()
    if manifest is not None:
        result[POINT] += manifest_errors(manifest)
        if not result[POINT]:
            points = {p['id']: p for p in manifest.get('output_points', [])}
            for key in slots:
                if key not in points:
                    result[POINT].append('undeclared output slot')
                else:
                    sections = set(points[key]['requiredSections'])
                    named = {a.get('data-section') for _,a,_ in tags} | ids
                    for section in sections - {'atlas', 'carousel', 'title', 'summary'} - named:
                        result[POINT].append(f'missing required section {section}')
                    if 'title' in sections and not re.search(r'<h1[^>]*>\s*[^<\s]', source):
                        result[POINT].append('missing title')
                    required.update(sections)
                    required.update(points[key]['lintRules'])
    if isinstance(manifest, dict) and manifest.get('output_points') and not slots:
        result[POINT].append('missing output slot')
    if point and point not in slots or any(not re.fullmatch('[a-z][a-z0-9_.-]{0,63}', x or '') for x in slots):
        result[POINT].append('missing or invalid output slot')
    if 'summary' in required and not re.search(r'<p[^>]*>\s*[^<\s]', source):
        result[POINT].append('missing summary')
    def inside(attr):
        return [(t,a) for t,a,parents in tags if any(attr in x for _,x in parents)]
    panels = inside('data-tavall-atlas-diff')
    if panels or ATLAS in required or 'atlas' in required or any(Path(p).name in ATLAS_FILES for p in changed):
        graph_panels = {a.get('data-panel') for t,_,parents in tags
                        if t in ('svg','iframe','canvas','img')
                        and any('data-tavall-atlas-diff' in x for _,x in parents)
                        for _,a in parents}
        if not {'before','after'} <= graph_panels:
            result[ATLAS].append('include Before and After graph panels')
    slides = inside('data-tavall-carousel')
    if len(images) + linked_images >= 2 or slides or CAROUSEL in required or 'carousel' in required or len(re.findall(r'\.(?:png|jpg|jpeg|webp)\b', body, re.I)) >= 2:
        controls = {key for t,a in slides if t == 'button' and a.get('aria-label') for key in a}
        minimum = 2 if required.intersection({CAROUSEL, 'carousel'}) else 1
        if not (len(images) >= minimum and all(any('data-tavall-carousel' in a for _,a in parents) for parents in images)
                and {'data-prev','data-next','data-thumb'} <= controls
                and sum('data-thumb' in a for _,a in slides) >= len(images)
                and sum(t == 'figcaption' for t,_ in slides) >= len(images)
                and any(t == 'output' and a.get('aria-live') for t,a in slides)
                and all(word in js for word in ('ArrowLeft','ArrowRight','keydown','click'))):
            result[CAROUSEL].append('use captioned slides, accessible controls, thumbnails, counter and arrow navigation')
    return result


def engine(rule):
    def evaluate(snap):
        manifest = snap.root / 'tavall-workflow.json'
        if rule == POINT and manifest.is_file():
            try:
                errors = manifest_errors(json.loads(manifest.read_text()))
            except ValueError as exc:
                errors = [str(exc)]
            if errors:
                return 'FINDINGS', errors
        paths = [snap.root / p for p in snap.files() if p.suffix == '.html' and
                 ('reports' in p.parts or p.stem.startswith(('html_render','html_preview')) or
                  'data-tavall-output-point' in (snap.root/p).read_text(errors='replace'))]
        if os.getenv('TAVALL_HTML_OUTPUT'):
            paths.append(Path(os.environ['TAVALL_HTML_OUTPUT']))
        changed = [*getattr(snap, 'output_changes', ()), *os.getenv('TAVALL_CHANGED_FILES','').splitlines()]
        if not paths:
            if rule == ATLAS and any(Path(p).name in ATLAS_FILES for p in changed):
                return 'FINDINGS', ['Atlas changes require a visual report']
            return ('PASS', []) if rule == POINT and manifest.is_file() else ('NOT_APPLICABLE', [])
        try:
            contract = json.loads(manifest.read_text()) if manifest.is_file() else None
            errors = [f'{p}: {e}' for p in paths for e in check(p.read_text(), changed, contract)[rule]]
        except (ValueError, OSError) as exc:
            return 'FINDINGS', [str(exc)]
        return ('FINDINGS', errors) if errors else ('PASS', [])
    return evaluate


OUTPUT_ENGINES = {rule.replace('.', '-'): engine(rule) for rule in RULES}
