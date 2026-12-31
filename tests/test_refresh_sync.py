"""Exercise the publisher's pre-render sync with a local origin, offline."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class RefreshSync(unittest.TestCase):
    def test_sync_before_render(self):
        script = (Path(__file__).resolve().parents[1] / 'cron/refresh_v3_pages.sh').read_text()
        start = script.index('if ! /usr/bin/git pull --ff-only')
        end = script.index('\nfi\n', start) + 4
        self.assertLess(end, script.index('v3.web.coverage_public'))
        with tempfile.TemporaryDirectory() as tmp:
            origin = Path(tmp) / 'origin'
            publisher = Path(tmp) / 'publisher'

            def git(repo, *args):
                return subprocess.run(
                    ['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                     '-c', 'commit.gpgSign=false', *args],
                    cwd=repo, capture_output=True, text=True, check=True
                ).stdout.strip()

            def sync():
                return subprocess.run(['bash', '-c', script[start:end]], cwd=publisher,
                                      capture_output=True, text=True).returncode

            git(tmp, 'init', '-b', 'main', str(origin))
            for name in ('index.html', 'daemon.log'):
                (origin / name).write_text('initial')
            git(origin, 'add', '.')
            git(origin, 'commit', '-m', 'base')
            git(tmp, 'clone', str(origin), str(publisher))
            (publisher / 'daemon.log').write_text('running')
            (origin / 'index.html').write_text('new layout')
            git(origin, 'commit', '-am', 'homepage change')
            self.assertEqual(sync(), 0)
            self.assertEqual((publisher / 'index.html').read_text(), 'new layout')
            self.assertEqual((publisher / 'daemon.log').read_text(), 'running')
            self.assertEqual(sync(), 0)

            (publisher / 'index.html').write_text('operator edit')
            (origin / 'index.html').write_text('another layout')
            git(origin, 'commit', '-am', 'concurrent edit')
            self.assertEqual(sync(), 84)
            self.assertEqual((publisher / 'index.html').read_text(), 'operator edit')
            git(publisher, 'commit', '-m', 'pending local change', '--', 'index.html')
            head = git(publisher, 'rev-parse', 'HEAD')
            self.assertEqual(sync(), 84)
            self.assertEqual(git(publisher, 'rev-parse', 'HEAD'), head)
            self.assertEqual(git(publisher, 'branch', '--show-current'), 'main')
            self.assertEqual(git(publisher, 'ls-files', '-u'), '')


if __name__ == '__main__':
    unittest.main()
