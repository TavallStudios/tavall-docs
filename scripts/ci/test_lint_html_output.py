"""Portable visual output regression tests."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from render_visual_output import render
from tavall_lint.rules_html_output import ATLAS, CAROUSEL, HTML, POINT, check, manifest_errors
from tavall_lint.rules_agent_enforcement import provider_pointer_problems

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
CONTRACT = dict(id='photos', hooks=['review'], title='Screens', template='html',
                kind='html_carousel', requiredSections=['carousel'], lintRules=[HTML,CAROUSEL])
MANIFEST = dict(hooks=[dict(id='review', trigger='EVERY_MESSAGE')], output_points=[CONTRACT])


class OutputTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.path = Path(sandbox.name)/'view.png'
        self.path.write_bytes(PNG)
        self.page = render('A & B', '<script>unsafe()</script>', 'photos',
                           [self.path]*2, '<svg/>', '<svg/>', (3,5))

    def test_full_report(self):
        self.assertFalse(any(check(self.page, ['docs/atlas-data.json'], MANIFEST, 'photos').values()))
        self.assertIn('Δ +2', self.page)
        self.assertNotIn('<script>unsafe', self.page)

    def test_bad_resource_or_placeholder(self):
        for value in ('<script src="//cdn.test/x"></script>', '<a href="#absent">x</a>',
                      '<link href="https://x/y">', '{{caption}}', '/tmp/sample.png', '<style>@import "x"</style>'):
            with self.subTest(value=value):
                self.assertTrue(check(self.page+value)[HTML])

    def test_theme_and_viewport(self):
        for key in ('color-scheme:dark','device-width','lang="en"'):
            self.assertTrue(check(self.page.replace(key,''))[HTML])

    def test_missing_atlas(self):
        for path in ['docs/TAVALL_UNIFIED_ATLAS.html','atlas-data.json']:
            self.assertTrue(check(render('X','','report'), [path])[ATLAS])
        self.assertTrue(check(self.page.replace('data-panel="after"', ''))[ATLAS])

    def test_carousel_features(self):
        for key in ('data-prev','data-next','data-thumb','ArrowLeft','ArrowRight','figcaption','aria-live'):
            with self.subTest(key=key):
                self.assertTrue(check(self.page.replace(key,''))[CAROUSEL])

    def test_bare_images(self):
        self.assertTrue(check('<img><img>')[CAROUSEL])
        self.assertTrue(check('a.png b.jpg')[CAROUSEL])
        self.assertFalse(check(render('X','','one',[self.path]))[CAROUSEL])

    def test_legacy_and_invalid_manifest(self):
        self.assertEqual([],manifest_errors({}))
        for field in CONTRACT:
            self.assertTrue(manifest_errors(MANIFEST | dict(output_points=[CONTRACT | {field:None}])))
        for points in [[CONTRACT,CONTRACT], [CONTRACT | dict(hooks=['absent'])], [1], {}]:
            self.assertTrue(manifest_errors(MANIFEST | dict(output_points=points)))

    def test_slot_and_required_section(self):
        self.assertTrue(check(self.page,point='missing')[POINT])
        self.assertTrue(check(render('X','','photos'),manifest=MANIFEST)[CAROUSEL])

    def test_reject_unsafe_inputs(self):
        for graph in ['<script>alert(1)</script>', '<img src="//remote">', '<svg onload="bad()">', None]:
            with self.assertRaises(ValueError):
                render('X','','report',before='<svg/>',after=graph)
        self.path.write_text('html')
        with self.assertRaises(ValueError):
            render('X','','report',[self.path])

    def test_contract_cannot_pass_with_one_image_or_missing_custom_section(self):
        self.assertTrue(check(render('X','','photos',[self.path]),manifest=MANIFEST)[CAROUSEL])
        custom = MANIFEST | dict(output_points=[CONTRACT | dict(requiredSections=['changes'])])
        self.assertTrue(check(self.page,manifest=custom)[POINT])
        self.assertFalse(check(self.page+'<section id="changes">Diff</section>',manifest=custom)[POINT])

    def test_broken_data_and_external_graph(self):
        self.assertTrue(check(self.page.replace('iVBOR','invalid'))[HTML])
        payload = base64.b64encode(b'<img src="//remote">').decode()
        self.assertTrue(check(f'<iframe sandbox src="data:text/html;base64,{payload}"></iframe>'+self.page)[HTML])
        self.assertTrue(check('<a href="a.png">a</a><a href="b.png">b</a>')[CAROUSEL])

    def test_cli_exit_status(self):
        path = self.path.with_suffix('.html')
        for source,code in [(self.page,0),('<p>bad</p>',1)]:
            path.write_text(source)
            run = subprocess.run([sys.executable,Path(__file__).with_name('check_html_output.py'),path],
                                 capture_output=True)
            self.assertEqual(code,run.returncode)
            self.assertEqual(5,len(json.loads(run.stdout)))

    def test_t3_chat_navigable_html_images_rule(self):
        from tavall_lint.rules_html_output import chat_message_errors, t3_document_errors
        good = (
            '<style>html,body{background:transparent;color:var(--foreground)} .c{border:1px solid var(--border)}</style>'
            '<div data-tavall-t3-navigable="true"><section data-tavall-carousel="g1">'
            '<figure><img src="data:image/png;base64,iVBORw0KGgo=" alt="a"></figure>'
            '<button aria-label="Previous"></button><button aria-label="Next"></button>'
            '<dialog></dialog></section></div>'
        )
        self.assertEqual([], t3_document_errors(good))
        self.assertEqual([], chat_message_errors('Reviewed desktop.png in gallery.', [good]))
        self.assertTrue(chat_message_errors('![shot](desktop.png)', [good]))
        self.assertTrue(chat_message_errors('See desktop.png', []))

    def test_old_pointer_is_insufficient(self):
        self.assertTrue(provider_pointer_problems('T3','tavall_workflows_resolve_hooks local fallback'))


if __name__ == '__main__':
    unittest.main()
