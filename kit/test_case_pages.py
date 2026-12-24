import json
from pathlib import Path
import tempfile
import unittest
import render_hub as H

ROOT = Path(__file__).resolve().parent.parent


class CasePageTests(unittest.TestCase):
    def test_directory_and_studies_share_routes(self):
        data = (ROOT / 'hub.json').read_text()
        projects = [p for g in json.loads(data)['groups'] for p in g['projects']]
        cases = json.loads((ROOT / 'kit/cases.json').read_text())
        self.assertEqual(set(cases), {p['slug'] for p in projects})
        self.assertLessEqual(set(H.C.MODELS), set(cases))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'hub.json').write_text(data)
            for owner in ('ted-h-com', 'teddashh'):
                self.assertEqual(H.main(['render_hub.py', d, '--site-owner', owner]), 0)
                site = root / 'site'
                index = (site / 'index.html').read_text()
                sitemap = (site / 'sitemap.xml').read_text()
                career = (site / 'experience' / 'index.html').read_text()
                self.assertIn(f'https://{owner}.github.io/experience/', sitemap)
                self.assertIn(f'href="https://{owner}.github.io/experience/"', career)
                self.assertEqual(5, career.count('<article id="'))
                for anchor in ('domo', 'nav', 'salesforce', 'eums', 'plant', 'warehouse', 'collaboration'):
                    self.assertEqual(1, career.count(f'<section id="{anchor}">'))
                    self.assertIn(f'href="#{anchor}"', career)
                self.assertIn('組織發展與資訊技術主管', career)
                self.assertIn('Director - IT &amp; Organization Development', career)
                for anchor in ('ohana', 'enterprise-it', 'intune', 'awareness', 'sharepoint', 'cross-plant', 'teams', 'identity'):
                    self.assertEqual(1, career.count(f'<section id="{anchor}">'))
                for term in ('OHANATMR', 'SIEM', 'Microsoft Intune', 'Conditional Access', 'Office 365', 'SharePoint Online', 'Microsoft Teams'):
                    self.assertGreaterEqual(career.count(term), 2)
                for lang, code in (('en', 'en'), ('zh-TW', 'zh')):
                    self.assertIn('href="/experience/?lang=' + lang + '"', index)
                    self.assertEqual(3, index.count(f'class="lang-{code} pick"'))
                for p in projects:
                    slug = p['slug']
                    study = (site / 'cases' / slug / 'index.html').read_text()
                    for url in H.C.route(slug).values():
                        self.assertIn('href="' + url + '"', index)
                    self.assertIn(f'https://{owner}.github.io/cases/{slug}/', sitemap)
                    self.assertIn('https://github.com/' + H.project_repo(p), study)
                    self.assertIn('#p-' + slug.lower(), study)
                    for field in H.C.FIELDS:
                        self.assertIn(H.R.bi(cases[slug][field], 'p'), study)
                    if slug in H.C.MODELS:
                        model = H.C.MODELS[slug]
                        self.assertEqual(2, study.count('class="chain"'))
                        self.assertIn(model['source'], study)
                        self.assertIn(H.R.bi(model['limit']), study)
                        self.assertRegex(model['source'], r'/blob/[a-f0-9]{40}/README.md#L\d+-L\d+$')
