"""Report the latest stable GitHub release without installing it."""

from configparser import ConfigParser, Error as ConfigError
import json
import re
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import HTTPException
from pydantic import BaseModel

from .processing.tools import ROOT


class ReleaseStatus(BaseModel):
    status: Literal['unconfigured', 'current', 'none', 'available']
    current: str = ''
    latest: str = ''
    url: str = ''


def release_version(tag: str) -> tuple[int, int, int, bool]:
    match = re.fullmatch(r'v?(\d{1,9})\.(\d{1,9})\.(\d{1,9})(-[a-zA-Z0-9.-]+)?', tag)
    if not match:
        raise ValueError('Expected a release version such as v1.2.3')
    major, minor, patch, prerelease = match.groups()
    return int(major), int(minor), int(patch), prerelease is None


def check_release() -> ReleaseStatus:
    config = ConfigParser(interpolation=None)
    try:
        config.read(ROOT / 'installed.ini', encoding='utf-8-sig')
        repository = config.get('PetsKTV', 'ReleaseRepo', fallback='')
        current = config.get('PetsKTV', 'Version', fallback='')
    except (ConfigError, UnicodeError) as error:
        raise HTTPException(500, 'Could not read PetsKTV release settings.') from error
    if not repository:
        return ReleaseStatus(status='unconfigured', current=current)
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_][a-zA-Z0-9._-]*', repository):
        raise HTTPException(500, 'Invalid GitHub repository in PetsKTV release settings.')

    request = Request(f'https://api.github.com/repos/{repository}/releases/latest', headers={
        'Accept': 'application/vnd.github+json', 'User-Agent': 'PetsKTV',
    })
    try:
        with urlopen(request, timeout=8) as response:
            latest = json.loads(response.read(1024 * 1024))['tag_name']
        if release_version(latest) > release_version(current):
            return ReleaseStatus(status='available', current=current, latest=latest,
                                 url=f'https://github.com/{repository}/releases/tag/{latest}')
    except HTTPError as error:
        if error.code == 404:
            return ReleaseStatus(status='none', current=current)
        raise HTTPException(502, 'Could not check GitHub Releases.') from error
    except (URLError, OSError, KeyError, ValueError, TypeError) as error:
        raise HTTPException(502, 'Could not check GitHub Releases.') from error
    return ReleaseStatus(status='current', current=current, latest=latest)
