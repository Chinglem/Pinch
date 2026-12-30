"""Regression coverage for selecting and linking to a stable Pinch release."""

import unittest

from PySide6.QtCore import QUrl

from release_check import RELEASES_URL, newer_release, release_url


class ReleaseCheckTest(unittest.TestCase):
    def test_newer_versions_are_compared_numerically(self):
        self.assertEqual(newer_release(QUrl(f'{RELEASES_URL}/tag/v1.10.0'), '1.9.0'), 'v1.10.0')
        self.assertEqual(newer_release(QUrl('/Chinglem/Pinch/releases/tag/2.0.0'), '1.9.0'), '2.0.0')

    def test_older_and_equal_releases_are_ignored(self):
        self.assertEqual(newer_release(QUrl(f'{RELEASES_URL}/tag/v1.9.0'), '1.9.0'), '')
        self.assertEqual(newer_release(QUrl(f'{RELEASES_URL}/tag/v1.8.0'), '1.9.0'), '')

    def test_rejects_missing_and_invalid_release_tags(self):
        invalid = [None, QUrl(), QUrl(RELEASES_URL), QUrl(f'{RELEASES_URL}/tag/v2.0.0-beta'),
                   QUrl(f'{RELEASES_URL}/tag/v2.0.0/extra')]
        for redirect in invalid:
            with self.subTest(redirect=redirect), self.assertRaises(ValueError):
                newer_release(redirect, '1.9.0')

    def test_rejects_redirects_outside_the_official_repository(self):
        urls = ('https://example.com/Chinglem/Pinch/releases/tag/v2.0.0',
                'https://github.com:1234/Chinglem/Pinch/releases/tag/v2.0.0',
                'http://github.com/Chinglem/Pinch/releases/tag/v2.0.0',
                'https://github.com/someone/Pinch/releases/tag/v2.0.0')
        for url in urls:
            with self.subTest(url=url), self.assertRaises(ValueError):
                newer_release(QUrl(url), '1.9.0')

    def test_release_link_stays_on_the_official_repository(self):
        redirect = QUrl(f'{RELEASES_URL}/tag/v2.0.0')
        self.assertEqual(release_url(newer_release(redirect, '1.9.0')).toString(),
                         'https://github.com/Chinglem/Pinch/releases/tag/v2.0.0')


if __name__ == '__main__':
    unittest.main()
