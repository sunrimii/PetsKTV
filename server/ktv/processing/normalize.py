"""Prepare sung text for forced alignment."""

import re
from unicodedata import category

CREDIT = re.compile(
    r'^\s*(?:作[詞词曲]|[詞词]曲|[詞词曲]|編曲|编曲|演唱|原唱|製作人|制作人|混音|錄音|录音|'
    r'作[詞词]作曲|填[詞词]|和聲|和声|歌手|歌名|專輯|专辑|發行|发行|母帶|母带|'
    r'lyrics?|music|vocals?|artist|producer|composer)\s*[:：]|'
    r'^(?:lyrics?|words|music|written|produced|composed) by(?:\s|[:：])',
    re.I,
)
LABEL = re.compile(
    r'[\[【(（]\s*(?:verse|pre[- ]?chorus|chorus|bridge|intro|outro|instrumental|solo|'
    r'主歌|副歌|前奏|間奏|间奏|尾奏|獨唱|独唱|合唱|男|女)\s*\d*(?:[:：][^\]】)）]*)?[\]】)）]',
    re.I,
)
JOINER = re.compile(r"(?<=[A-Za-z])['-](?=[A-Za-z])")


def clean_line(text: str) -> str:
    text = LABEL.sub(' ', text).strip().replace('’', "'")
    text = re.sub(r'^(?:\[\d+:\d+(?:\.\d+)?\]\s*)+', '', text)
    text = re.sub(r'^(?:男|女|合|合唱|男女合唱)\s*[:：]\s*', '', text)
    # A standalone performer label can mix Chinese, Latin letters and digits.
    if re.fullmatch(r"[\w.'’-]{1,32}\s*[:：]", text):
        return ''
    if CREDIT.match(text.strip('【】[]()（） ')) or re.fullmatch(r'\[(?:ar|ti|al|by|offset):.*\]', text, re.I):
        return ''
    characters = [
        ' ' if category(char)[0] in 'PS' and not JOINER.match(text, index) else char
        for index, char in enumerate(text)
    ]
    return ' '.join(''.join(characters).split())


def clean(document: dict) -> int:
    if document.get('version') != '1.0':
        raise ValueError('Only Lyricsfile 1.0 is supported')
    removed = 0
    lines = []
    for line in document.get('lines') or []:
        text = clean_line(line['text'])
        if not text:
            removed += 1
            continue
        if text != line['text']:
            line = dict(line, text=text)
            line.pop('words', None)
        lines.append(line)
    plain = []
    for original in (document.get('plain') or '').splitlines():
        text = clean_line(original)
        if text:
            plain.append(text)
        elif original.strip():
            removed += 1
    if not lines and not plain:
        raise ValueError('No lyrics left after cleaning.')
    document['lines'] = lines
    document['plain'] = '\n'.join(plain)
    return removed
