import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from starlette.testclient import TestClient
import portal

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('guide_generator', ROOT / 'deploy/refresh_maintenance_guide.py')
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)


class MaintenanceGuideTests(unittest.TestCase):
    def test_document_text_is_escaped_and_unsafe_links_are_not_executable(self):
        docs = {'rules.md': '# Rules\n\n<script>alert(1)</script>\n\n[x](javascript:evil)\n',
                'handbook.md': '# Manual\n\n[Rules](rules.md)\n\n```text\n<img onerror=evil>\n```\n'}
        page = G.render(docs, 'a' * 40)
        self.assertNotIn('<script>', page)
        self.assertNotIn('href="javascript:', page)
        self.assertNotIn('<img onerror', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('href="#rules"', page)

    def test_live_route_fails_closed_for_missing_corrupt_or_wrong_skill_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(portal, 'GUIDE_ROOT', Path(tmp)):
            client = TestClient(portal.app)
            self.assertEqual(client.get('/domain-cert-maintenance/guide').status_code, 503)
            body = b'<html>fixed snapshot</html>'
            root = Path(tmp)
            (root / 'domain-cert-maintenance.html').write_bytes(body)
            meta = {'format_version': 1, 'skill_id': G.SKILL_ID, 'source': {'commit': 'a' * 40},
                    'html_sha256': hashlib.sha256(body).hexdigest()}
            metadata = root / 'domain-cert-maintenance.json'
            metadata.write_text(json.dumps(meta))
            response = client.get('/domain-cert-maintenance/guide')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, body)
            self.assertEqual(response.headers['X-Guide-Source-Commit'], 'a' * 40)
            (root / 'domain-cert-maintenance.html').write_bytes(body + b'tampered')
            self.assertEqual(client.get('/domain-cert-maintenance/guide').status_code, 503)
            (root / 'domain-cert-maintenance.html').write_bytes(body)
            meta['skill_id'] = 'another-skill'
            metadata.write_text(json.dumps(meta))
            self.assertEqual(client.get('/domain-cert-maintenance/guide').status_code, 503)

    def test_generator_reads_a_main_commit_and_refuses_an_unmerged_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); repo = root / 'repo'; repo.mkdir()
            def git(*args):
                return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.DEVNULL).decode().strip()
            git('init', '-q')
            git('config', 'user.name', 'fixture'); git('config', 'user.email', 'fixture@example.invalid')
            refs = repo / G.SOURCE_ROOT; refs.mkdir(parents=True)
            for name in ['rules.md', 'handbook.md']:
                (refs / name).write_text('# Canonical\n\n| A | B |\n| --- | --- |\n| X | Y |\n')
            git('add', '.'); git('commit', '-qm', 'initial')
            sha = git('rev-parse', 'HEAD'); git('update-ref', 'refs/remotes/origin/main', sha)
            target = root / 'output'
            meta = G.generate(repo, sha, target)
            self.assertEqual(meta['source']['commit'], sha)
            self.assertEqual(meta['html_sha256'], hashlib.sha256((target / 'domain-cert-maintenance.html').read_bytes()).hexdigest())
            (refs / 'rules.md').write_text('# Changed\n')
            git('add', '.'); git('commit', '-qm', 'not merged')
            with self.assertRaises(subprocess.CalledProcessError):
                G.generate(repo, git('rev-parse', 'HEAD'), root / 'blocked')
            self.assertFalse((root / 'blocked').exists())


if __name__ == '__main__':
    unittest.main()
