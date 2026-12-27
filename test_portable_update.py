"""Exercise the update trust boundary and the portable replacement transaction."""

import hashlib
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request
from zipfile import ZipFile

from portable_update import ASSET_NAME, AssetDigestParser, GithubDownloadRedirects, UpdateCancelled
from portable_update import download_update, extract_update, prepare_update
from update_helper import apply_update


class PortableUpdateTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.archive = self.root / ASSET_NAME
        self.bundle = self.root / 'bundle'
        self.assets = '/Chinglem/Pinch/releases/download/v2.0.0/'

    def write_bundle(self, *extra):
        with ZipFile(self.archive, 'w') as archive:
            for path, content in (('Pinch.exe', b'MZnew'), ('_internal/host/PicoHost.dll', b'new'), *extra):
                archive.writestr(path, content)

    def test_extracts_the_portable_files(self):
        self.write_bundle()
        extract_update(self.archive, self.bundle, lambda: False)
        self.assertEqual((self.bundle / 'Pinch.exe').read_bytes(), b'MZnew')

    def test_rejects_unsafe_archive_paths(self):
        for name in ('../outside', '_internal/../outside', 'E:/absolute', '_internal/stream:alternate',
                     '_internal/CON.txt', '_internal/name. ', '_internal\\..\\outside'):
            with self.subTest(name=name):
                archive_path = self.root / 'unsafe.zip'
                with ZipFile(archive_path, 'w') as archive:
                    archive.writestr(name, b'unexpected')
                with self.assertRaisesRegex(ValueError, 'Unsafe path'):
                    extract_update(archive_path, self.bundle, lambda: False)

    def test_rejects_case_insensitive_duplicates(self):
        self.write_bundle(('_internal/host/picohost.DLL', b'duplicate'))
        with self.assertRaisesRegex(ValueError, 'Duplicate path'):
            extract_update(self.archive, self.bundle, lambda: False)

    def test_digest_exists_on_the_matching_asset_row(self):
        parser = AssetDigestParser(self.assets + ASSET_NAME)
        parser.feed(f'<li><a href="{self.assets}{ASSET_NAME}">Pinch</a></li>'
                    f'<li><clipboard-copy value="sha256:{"f" * 64}"></clipboard-copy></li>')
        self.assertIsNone(parser.digest)

    def test_download_checks_published_digest(self):
        payload = b'archive contents'
        for expected in (hashlib.sha256(payload).hexdigest(), '0' * 64):
            with self.subTest(expected=expected):
                markup = (f'<li><a href="{self.assets}{ASSET_NAME}">Pinch</a>'
                          f'<clipboard-copy value="sha256:{expected}"></clipboard-copy></li>')
                asset = BytesIO(payload)
                asset.headers = {'Content-Length': str(len(payload))}
                with patch('portable_update.build_opener') as build_opener:
                    build_opener.return_value.open.side_effect = [BytesIO(markup.encode()), asset]
                    if expected.startswith('0000'):
                        with self.assertRaisesRegex(ValueError, 'SHA-256'):
                            download_update('v2.0.0', self.archive, lambda: False, lambda percent: None)
                    else:
                        download_update('v2.0.0', self.archive, lambda: False, lambda percent: None)
                        self.assertEqual(self.archive.read_bytes(), payload)
                self.archive.unlink()

    def test_rejects_redirects_to_other_download_hosts(self):
        redirects = GithubDownloadRedirects()
        request = Request('https://github.com/Chinglem/Pinch/releases/latest')
        with self.assertRaisesRegex(ValueError, 'redirect'):
            redirects.redirect_request(request, None, 302, '', {}, 'https://example.org/file.zip')

    def test_cancellation_discards_unfinished_stage(self):
        def cancel_during_download(tag, archive, cancelled, progress):
            archive.touch()
            raise UpdateCancelled

        with patch('portable_update.download_update', cancel_during_download), self.assertRaises(UpdateCancelled):
            prepare_update('v2.0.0', self.root, lambda: False, lambda percent: None)
        self.assertEqual(list(self.root.iterdir()), [])


class ApplyUpdateTest(unittest.TestCase):
    def setUp(self):
        self.install = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stage = self.install / '.pinch-update-test'
        self.bundle = self.stage / 'bundle'
        for root, version in ((self.install, b'old'), (self.bundle, b'new')):
            host = root / '_internal' / 'host'
            host.mkdir(parents=True)
            (host / 'PicoHost.dll').write_bytes(version)
            (host / 'config.ini').write_bytes(version)
            (root / 'Pinch.exe').write_bytes(version)
        (self.install / 'personal.txt').write_text('keep', encoding='utf-8')

    def test_replaces_only_managed_files_and_preserves_host_config(self):
        started = []
        apply_update(self.stage, started.append)
        self.assertEqual(started, [self.install / 'Pinch.exe'])
        self.assertEqual((self.install / 'Pinch.exe').read_bytes(), b'new')
        self.assertEqual((self.install / '_internal/host/PicoHost.dll').read_bytes(), b'new')
        self.assertEqual((self.install / '_internal/host/config.ini').read_bytes(), b'old')
        self.assertEqual((self.install / 'personal.txt').read_text(encoding='utf-8'), 'keep')

    def test_rolls_back_when_the_new_process_fails_to_start(self):
        def fail(executable):
            raise OSError('Could not restart')

        with self.assertRaisesRegex(OSError, 'Could not restart'):
            apply_update(self.stage, fail)
        self.assertEqual((self.install / 'Pinch.exe').read_bytes(), b'old')
        self.assertEqual((self.install / '_internal/host/PicoHost.dll').read_bytes(), b'old')

    def test_rolls_back_after_a_partial_replacement(self):
        rename = type(self.install).rename

        def reject_new_internal(source, destination):
            if source == self.bundle / '_internal':
                raise PermissionError('Directory is locked')
            return rename(source, destination)

        with patch.object(type(self.install), 'rename', reject_new_internal):
            with self.assertRaisesRegex(PermissionError, 'Directory is locked'):
                apply_update(self.stage, lambda executable: self.fail('Unexpected launch'))
        self.assertEqual((self.install / 'Pinch.exe').read_bytes(), b'old')
        self.assertEqual((self.install / '_internal/host/PicoHost.dll').read_bytes(), b'old')


if __name__ == '__main__':
    unittest.main()
