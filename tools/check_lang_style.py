# -*- coding: utf-8 -*-
"""言語ファイルの文体チェック (英語の「Claude 語」除け、日本語の言い回しのそろえ)。

使い方: python3 tools/check_lang_style.py [リポジトリのルート]

英語 (vc_english.json) で避ける言い回し:
  - em dash / en dash / 三点リーダー文字 / 曲がった引用符 (半角の - . ' " を使う)
  - 前置きや飾りの語: please, simply, seamlessly, successfully, gracefully,
    ensure, leverage, robust, delve, kindly, feel free, note that
  - 感嘆符 (!r などの書式指定は除く)
  - 長い説明は短い文に分ける。1 文に ; を 2 つ以上使わない
日本語 (vc_japanese.json) で避ける言い回し:
  - 「知らない〜」(不明な〜に)、em dash、「インジゲータ」(インジケーター)
log.* の文言は Warning / Error の語を残す (check_settings.py が見る)。
"""
import json
import os
import re
import sys

root = sys.argv[1] if len(sys.argv) > 1 else '.'

EN_BAD = [
    (re.compile(u'[—–…‘’“”]'), 'em/en dash, ellipsis or curly quote'),
    (re.compile(r'\b(please|simply|seamlessly|successfully|gracefully|ensures?|ensuring|leverag\w*|robust\w*|delve|kindly|feel free)\b', re.I), 'filler word'),
    (re.compile(r'\b(note that|note:)', re.I), 'filler phrase'),
    (re.compile(r'!(?![rsa]\b|=)'), 'exclamation mark'),
    (re.compile(r';[^;]*;'), 'two or more semicolons in one string'),
]
JA_BAD = [
    (re.compile(u'[—–]'), 'em/en dash'),
    (re.compile(u'知らない'), '「知らない」は「不明な」に'),
    (re.compile(u'インジゲータ'), '「インジケーター」に'),
]


def load(name):
    p = os.path.join(root, 'OVR_VC', 'lang', name)
    with open(p, encoding='utf-8') as f:
        return json.load(f)['strings']

bad = 0
for name, rules in (('vc_english.json', EN_BAD), ('vc_japanese.json', JA_BAD)):
    for key, text in load(name).items():
        for rx, why in rules:
            if rx.search(text):
                print('%s: %s: %s | %s' % (name, key, why, text[:80]))
                bad += 1
if bad:
    print('NG: %d 件' % bad)
    sys.exit(1)
print('OK: 言語ファイルの文体チェックに引っかかる所なし')
