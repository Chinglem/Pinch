"""Check the published Pinch version without blocking the desktop UI."""

import re

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

APP_VERSION = '1.1.2'
REPOSITORY = 'Chinglem/Pinch'
RELEASES_URL = f'https://github.com/{REPOSITORY}/releases'
LATEST_RELEASE = f'{RELEASES_URL}/latest'
TAG_PATH = f'/{REPOSITORY}/releases/tag/'
RELEASE_TAG = re.compile(r'v?(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})')


def newer_release(redirect: QUrl | None, installed=APP_VERSION):
    if redirect is None or redirect.isEmpty():
        raise ValueError('Missing latest release redirect')

    target = QUrl(LATEST_RELEASE).resolved(redirect)
    path = target.path()
    if (target.scheme() != 'https' or target.host() != 'github.com' or target.port(443) != 443
            or target.userInfo() or not path.startswith(TAG_PATH)):
        raise ValueError('Unexpected latest release redirect')

    tag = path[len(TAG_PATH):]
    match = RELEASE_TAG.fullmatch(tag)
    if not match:
        raise ValueError('Invalid stable release tag')
    if tuple(map(int, match.groups())) > tuple(map(int, installed.split('.'))):
        return tag
    return ''


def release_url(tag):
    return QUrl(f'{RELEASES_URL}/tag/{tag}')


class ReleaseCheck(QObject):
    # A null result means GitHub could not be checked. An empty tag means up to date.
    finished = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.reply = None

    def check(self):
        if self.reply is not None:
            return
        request = QNetworkRequest(QUrl(LATEST_RELEASE))
        request.setRawHeader(b'User-Agent', f'Pinch/{APP_VERSION}'.encode('ascii'))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(10_000)
        # The public latest-release URL can identify the tag without downloading a page or using the REST quota.
        self.reply = self.network.head(request)
        self.reply.finished.connect(self.complete)

    def complete(self):
        reply, self.reply = self.reply, None
        tag = None
        if reply.error() == QNetworkReply.NetworkError.NoError:
            try:
                tag = newer_release(reply.attribute(QNetworkRequest.Attribute.RedirectionTargetAttribute))
            except ValueError:
                pass
        reply.deleteLater()
        self.finished.emit(tag)
