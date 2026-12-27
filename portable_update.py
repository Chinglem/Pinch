"""Download and validate the official portable update before closing Pinch."""

import hashlib
from html.parser import HTMLParser
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from release_check import RELEASES_URL, RELEASE_TAG
from update_helper import HELPER_NAME, STAGE_PREFIX, require_update_helper, spawn

ASSET_NAME = 'Pinch-Windows-x64.zip'
MAX_PACKAGE_BYTES = 1024 * 1024 * 1024
BLOCK_SIZE = 256 * 1024
DOWNLOAD_HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


class UpdateCancelled(Exception):
    pass


class AssetDigestParser(HTMLParser):
    def __init__(self, asset_path):
        super().__init__()
        self.asset_path = asset_path
        self.in_asset_row = False
        self.digest = None

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == 'li':
            self.in_asset_row = False
        elif tag == 'a' and attributes.get('href') == self.asset_path:
            self.in_asset_row = True
        elif tag == 'clipboard-copy' and self.in_asset_row:
            value = attributes.get('value', '')
            if value and re.fullmatch(r'sha256:[0-9a-fA-F]{64}', value):
                self.digest = value.removeprefix('sha256:').lower()

    def handle_endtag(self, tag):
        if tag == 'li':
            self.in_asset_row = False


class GithubDownloadRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme != 'https' or target.hostname not in DOWNLOAD_HOSTS
                or target.port not in (None, 443) or target.username is not None or target.password is not None):
            raise ValueError('Unexpected GitHub download redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_cancelled(cancelled):
    if cancelled():
        raise UpdateCancelled


def download_update(tag, archive, cancelled, progress):
    if not isinstance(tag, str) or RELEASE_TAG.fullmatch(tag) is None:
        raise ValueError('Invalid release tag')
    download_url = f'{RELEASES_URL}/download/{tag}/{ASSET_NAME}'
    opener = build_opener(GithubDownloadRedirects())
    headers = {'User-Agent': 'Pinch update checker'}
    digest_page = f'{RELEASES_URL}/expanded_assets/{tag}'
    with opener.open(Request(digest_page, headers=headers), timeout=15) as response:
        assets = response.read(BLOCK_SIZE + 1)
    if len(assets) > BLOCK_SIZE:
        raise ValueError('Unexpected GitHub asset list size')
    parser = AssetDigestParser(urlsplit(download_url).path)
    parser.feed(assets.decode('utf-8'))
    if parser.digest is None:
        raise ValueError('Missing SHA-256 digest for the official portable archive')

    check_cancelled(cancelled)
    digest = hashlib.sha256()
    received = 0
    with opener.open(Request(download_url, headers=headers), timeout=15) as response, archive.open('xb') as output:
        length = int(response.headers.get('Content-Length') or 0)
        if not 0 <= length <= MAX_PACKAGE_BYTES:
            raise ValueError('Unexpected update download size')
        while chunk := response.read(BLOCK_SIZE):
            check_cancelled(cancelled)
            received += len(chunk)
            if received > MAX_PACKAGE_BYTES:
                raise ValueError('Update download exceeds size limit')
            output.write(chunk)
            digest.update(chunk)
            if length:
                progress(min(100, received * 100 // length))
    check_cancelled(cancelled)
    if digest.hexdigest() != parser.digest:
        raise ValueError('Update archive does not match the published SHA-256 digest')
    progress(100)


def extract_update(archive, bundle, cancelled):
    seen = set()
    total_size = 0
    with ZipFile(archive) as package:
        for member in package.infolist():
            check_cancelled(cancelled)
            parts = member.orig_filename.removesuffix('/').split('/')
            if (any(part in ('', '.', '..') or part.endswith((' ', '.')) or PureWindowsPath(part).is_reserved()
                    or re.search(r'[\x00-\x1f<>:"\\|?*]', part) for part in parts)
                    or stat.S_ISLNK(member.external_attr >> 16)):
                raise ValueError('Unsafe path in the update archive')
            path_key = tuple(part.casefold() for part in parts)
            if path_key in seen:
                raise ValueError('Duplicate path in the update archive')
            seen.add(path_key)
            if parts != ['Pinch.exe'] and parts[0] != '_internal':
                continue
            total_size += member.file_size
            if total_size > MAX_PACKAGE_BYTES:
                raise ValueError('Extracted update exceeds size limit')
            destination = bundle.joinpath(*parts)
            if member.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with package.open(member) as source, destination.open('xb') as output:
                    shutil.copyfileobj(source, output, BLOCK_SIZE)

    executable = bundle / 'Pinch.exe'
    if not executable.is_file() or not (bundle / '_internal/host/PicoHost.dll').is_file():
        raise ValueError('The update archive is missing required Pinch files')
    with executable.open('rb') as executable_file:
        if executable_file.read(2) != b'MZ':
            raise ValueError('The update archive does not contain a Windows executable')


def prepare_update(tag, install_dir, cancelled, progress):
    check_cancelled(cancelled)
    stage = Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=install_dir))
    try:
        archive = stage / ASSET_NAME
        download_update(tag, archive, cancelled, progress)
        extract_update(archive, stage / 'bundle', cancelled)
        require_update_helper(stage / 'bundle')
        check_cancelled(cancelled)
        archive.unlink()
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return stage


def launch_updater(install_dir, stage, parent_pid, english):
    # The updater stays outside the two paths it replaces and can clean the stage after restarting.
    cache = Path(tempfile.gettempdir()) / 'PinchUpdater'
    cache.mkdir(exist_ok=True)
    if cache.is_symlink() or cache.is_junction():
        raise ValueError('Invalid updater cache directory')
    source = install_dir / '_internal' / HELPER_NAME
    helper = cache / HELPER_NAME
    with tempfile.NamedTemporaryFile(dir=cache, suffix='.exe', delete=False) as output:
        pending = Path(output.name)
    try:
        shutil.copyfile(source, pending)
        pending.replace(helper)
    finally:
        pending.unlink(missing_ok=True)
    spawn(helper, str(parent_pid), str(stage), 'en' if english else 'zh')
