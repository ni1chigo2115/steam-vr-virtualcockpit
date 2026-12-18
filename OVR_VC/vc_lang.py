# -*- coding: utf-8 -*-
"""
vc_lang.py (0.1.63 2026-12-07): 言語ファイルを読んで、id から表示の文字を返す。VC コンソール (vc_gui.py) と
コクピット本体 (_joystick.py) の両方が使う。Python 3.5 で動く書き方 (f 文字列なし)。ほかのモジュールに依存しない。

  - 言語ファイル: このフォルダの lang/vc_<名前>.json (例 vc_japanese.json、vc_english.json)。置くだけで選べる。
      {"format": "vc-lang", "format_version": 1, "language": "English", "strings": {"<id>": "<文字>", ...}}
  - 選ぶ設定: users/vc_user.json の settings の 'ui.language' (名前 = vc_ と .json の間。既定 'english')。
  - 呼び方: T('gui.tab.log') / T('log.engine.stop', why='...')。差し込む値は名前つきの {why} だけ (訳で語順が変わるため)。
  - 選んだ言語に無い id は日本語 (基準) の文字、日本語にも無ければ id そのものを返す (落とさない)。足りない id は 1 回だけ知らせる。
"""
import io
import json
import os

try:
    from OVR_VC import vc_paths
except ImportError:                        # 直接動かしたとき
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from OVR_VC import vc_paths

LANG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lang')   # [CONFIG] 言語ファイルの置き場所
BASE_LANGUAGE = 'japanese'                 # [CONFIG] 基準の言語 (全部の id がある。足りない訳はこれで出す)
DEFAULT_LANGUAGE = 'english'               # [CONFIG] 設定 ui.language が無いときに使う言語 (本人 12-15: 配布の既定は英語)
def _user_json():
    """(0.1.70) users/vc_user.json の場所。読むのも書くのも、vc_paths.py が決めた 1 か所だけ (読む先と書く先がずれない)。無ければ None。"""
    d = vc_paths.users_dir()
    return os.path.join(d, 'vc_user.json') if d else None


_state = {'name': None, 'strings': {}, 'base': {}, 'missing': set(), 'warned': set()}


def lang_path(name):
    return os.path.join(LANG_DIR, 'vc_{}.json'.format(name))


def available():
    """選べる言語の名前のリスト (lang/vc_*.json)。"""
    out = []
    try:
        for fn in sorted(os.listdir(LANG_DIR)):
            if fn.startswith('vc_') and fn.endswith('.json'):
                out.append(fn[3:-5])
    except Exception:
        pass
    return out


def _read(name):
    """言語ファイルの strings (dict)。読めなければ {} と 1 行の知らせ。"""
    path = lang_path(name)
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        st = data.get('strings') if isinstance(data, dict) else None
        if not isinstance(st, dict):
            raise ValueError('no strings table')
        return dict((str(k), str(v)) for k, v in st.items())
    except Exception as e:
        print("[Lang] Warning: cannot read language file {}: {}".format(path, e))
        return {}


def user_setting(key, default=None):
    """(VC コンソール 0.1.28) users/vc_user.json の settings の key (無ければ default)。ui.language と ui.color_preset で使う。"""
    for p in [_user_json()]:
        try:
            if p and os.path.exists(p):
                with io.open(p, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                st = (data or {}).get('settings') or {}
                if key in st:
                    return st.get(key)
        except Exception:
            continue
    return default


def save_user_setting(key, value):
    """(VC コンソール 0.1.28) users/vc_user.json の settings に key を書く (ほかのキーは残す)。返り値 = 書いたファイル (書けなければ None)。
    0.1.27 までの save_user_language の中身を、キーを選べるようにしたもの。"""
    for p in [_user_json()]:
        try:
            d = os.path.dirname(p)
            if not os.path.isdir(d):
                os.makedirs(d)
            data = {}
            if os.path.exists(p):
                with io.open(p, 'r', encoding='utf-8') as f:
                    data = json.load(f) or {}
            if not isinstance(data, dict):
                data = {}
            st = data.get('settings') if isinstance(data.get('settings'), dict) else {}
            st[key] = value
            data['settings'] = st
            tmp = p + '.tmp'
            with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
            os.replace(tmp, p)
            return p
        except Exception:
            continue
    return None


def user_language():
    """users/vc_user.json の 'ui.language' (無ければ DEFAULT_LANGUAGE)。"""
    v = user_setting('ui.language')
    return v if isinstance(v, str) and v else DEFAULT_LANGUAGE


def save_user_language(name):
    """users/vc_user.json の settings に 'ui.language' を書く (ほかのキーは残す)。返り値 = 書いたファイル (書けなければ None)。"""
    return save_user_setting('ui.language', str(name))


def language_title(name):
    """言語ファイルの "language" (表示の名前)。読めなければ name。"""
    try:
        with io.open(lang_path(name), 'r', encoding='utf-8') as f:
            return str(json.load(f).get('language') or name)
    except Exception:
        return name


def load(name=None):
    """言語を読む (name = None なら users/vc_user.json の設定)。読んだ言語の名前を返す。"""
    name = name or user_language()
    if name not in available():
        if name != BASE_LANGUAGE:
            print("[Lang] Warning: no file for language '{}'. Using {}".format(name, BASE_LANGUAGE))
        name = BASE_LANGUAGE
    base = _read(BASE_LANGUAGE)
    _state['base'] = base
    _state['strings'] = base if name == BASE_LANGUAGE else _read(name)
    _state['name'] = name
    _state['missing'] = set()
    return name


def current():
    if _state['name'] is None:
        load()
    return _state['name']


def get(key, default):
    """id key の文字。今の言語にも日本語にも無ければ default (コードに書いた元の文) を返す。黙って返す (無いのが普通の id 用)。"""
    if _state['name'] is None:
        load()
    s = _state['strings'].get(key)
    if s is None:
        s = _state['base'].get(key)
    return default if s is None else s


def T(key, **kw):
    """id key の文字 (今の言語)。kw は {名前} に差し込む値。"""
    if _state['name'] is None:
        load()
    s = _state['strings'].get(key)
    if s is None:
        s = _state['base'].get(key)
        if key not in _state['missing']:
            _state['missing'].add(key)
            if s is None or _state['name'] != BASE_LANGUAGE:
                print("[Lang] '{}' is missing in {}".format(key, _state['name']))
        if s is None:
            s = key
    if kw:
        try:
            return s.format(**kw)
        except Exception:
            if key not in _state['warned']:
                _state['warned'].add(key)
                print("[Lang] Warning: placeholders do not match for '{}': {!r}".format(key, s))
            return s
    return s
