# -*- coding: utf-8 -*-
"""
vc_paths.py (0.1.70 2026-12-12): ユーザーの設定の置き場所 users/ を決める。コクピット本体 (_joystick.py)、VC コンソール (vc_gui.py)、
言語 (vc_lang.py) の 3 つが、ここで決めた 1 か所を共有する。os だけを使う (wx も numpy も読まない)。Python 3.5 で動く書き方。

  - 置き場所の候補 (この順):
      1. 最上位の users/ ... 配布の形 (VirtualCockpit/app/OVR_VC/ のとき VirtualCockpit/users/)。app/ を入れ替えても消えない。
         配布の形でない (git の checkout など) ときは、パッケージの 1 つ上 (= 旧い置き場所) と同じ。
      2. app/users/ (旧い置き場所。パッケージの 1 つ上の users/)
      3. OVR_VC/media/users/ (上が書けないときの予備)
  - (0.1.81) 一時ファイル (ログ・状態・指令・生存の印・調査用 CSV) の置き場 temp/ も、ここで 1 回だけ決める。users/ と同じ階層の temp/
    (配布の形なら VirtualCockpit/temp/、そうでなければパッケージの 1 つ上の temp/)。作れないときはパッケージの中の temp/。
    起動のたびに作り直す使い捨てのファイルだけを置く (設定は置かない)。media/ は読むだけの素材の置き場に戻した。
  - (0.1.81) 旧来の設定 media/config.json (PadConfig、古い configurator と VC コンソールの古い設定が読み書きする 17 項目) は、
    users/pad_config.json に移した。初めて使うとき 1 回だけ media/config.json を写す (元は残す)。写せないときは元の場所をそのまま使う。
  - 決め方: 最上位が無くて旧い app/users/ があるとき、最上位を作って中身を 1 回だけ写す (元は残す。写した印 .migrated_from_app_users を最上位に置く)。
    決めた結果はプロセスの中で覚える (書く先と読む先が途中でずれない)。決めた場所だけを作る。
  - users/ の中 (0.1.70): Config/ = コンフィグのメニューで変えた値の上書き (0.1.69 までの users/profiles/)、Panel/ = プロファイル本体
    (パネルと設定。GUI で保存する先)、vc_user.json = 全体の設定。Config と Panel を別の名前にして、取り違えて上書きするのを防ぐ。
    コード同梱の見本のプロファイルは OVR_VC/profiles/ (読むだけ)。同じ名前があれば users/Panel/ が勝つ。
"""
import io
import os
import shutil

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
MIGRATED_MARK = '.migrated_from_app_users'

CONFIG_NAME = 'Config'
PANEL_NAME = 'Panel'
CONFIG_MARK = '.migrated_from_profiles'

_state = {'dir': None, 'notes': []}


def _top_dir():
    """最上位の users/ の場所。パッケージの 1 つ上が app/ ならその 1 つ上、そうでなければパッケージの 1 つ上 (旧い置き場所と同じ)。"""
    parent = os.path.dirname(PACKAGE_DIR)
    if os.path.basename(parent).lower() == 'app':
        return os.path.join(os.path.dirname(parent), 'users')
    return os.path.join(parent, 'users')


def legacy_dir():
    """旧い置き場所 (パッケージの 1 つ上の users/)。"""
    return os.path.join(os.path.dirname(PACKAGE_DIR), 'users')


def fallback_dir():
    return os.path.join(PACKAGE_DIR, 'media', 'users')


def candidates():
    """候補の順 (重なりは除く)。"""
    out = []
    for d in (_top_dir(), legacy_dir(), fallback_dir()):
        if d not in out:
            out.append(d)
    return out


def _copy_missing(src, dst):
    """src の中身を dst へ。dst に無いファイルだけ写す。写した数を返す。"""
    n = 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target = dst if rel == '.' else os.path.join(dst, rel)
        if not os.path.isdir(target):
            os.makedirs(target)
        for fn in files:
            to = os.path.join(target, fn)
            if not os.path.exists(to):
                shutil.copy2(os.path.join(root, fn), to)
                n += 1
    return n


def _migrate(top, old):
    """最上位 top に旧い old の中身を 1 回だけ写す。印があれば何もしない。"""
    mark = os.path.join(top, MIGRATED_MARK)
    if os.path.exists(mark):
        return
    n = _copy_missing(old, top)
    with io.open(mark, 'w', encoding='utf-8', newline='\n') as f:
        f.write(u'copied from ' + old + u'\n')
    _state['notes'].append(('log.users.copied', {'old': old, 'n': n, 'new': top}))


def _migrate_config(base):
    """users/profiles/ (0.1.69 まで) の中身を users/Config/ へ 1 回だけ写す (元は残す)。"""
    old = os.path.join(base, 'profiles')
    new = os.path.join(base, CONFIG_NAME)
    if not os.path.isdir(old) or os.path.exists(os.path.join(new, CONFIG_MARK)):
        return
    n = _copy_missing(old, new)
    with io.open(os.path.join(new, CONFIG_MARK), 'w', encoding='utf-8', newline='\n') as f:
        f.write(u'copied from ' + old + u'\n')
    _state['notes'].append(('log.users.copied', {'old': old, 'n': n, 'new': new}))


def users_dir():
    """使う users/ の場所 (無ければ作る)。どれも使えなければ None。決めた結果は覚えて、以後は同じ場所を返す。"""
    if _state['dir'] is not None:
        return _state['dir']
    top, old = _top_dir(), legacy_dir()
    chosen = None
    for d in candidates():
        try:
            if not os.path.isdir(d):
                os.makedirs(d)
            if not os.access(d, os.W_OK):
                raise OSError('not writable')
            if d == top and top != old and os.path.isdir(old):
                _migrate(top, old)
            _migrate_config(d)
            chosen = d
            break
        except Exception as e:
            _state['notes'].append(('log.users.unusable', {'d': d, 'e': e}))
            continue
    _state['dir'] = chosen
    if chosen is not None:
        _state['notes'].append(('log.users.chosen', {'chosen': chosen}))
    return chosen


# --- (0.1.81) 一時ファイルの置き場 temp/ -------------------------------------------------------------------------
TEMP_NAME = 'temp'


def temp_candidates():
    """temp/ の候補 (この順)。users/ と同じ階層、だめならパッケージの中。"""
    out = []
    parent = os.path.dirname(PACKAGE_DIR)
    if os.path.basename(parent).lower() == 'app':
        out.append(os.path.join(os.path.dirname(parent), TEMP_NAME))
    else:
        out.append(os.path.join(parent, TEMP_NAME))
    out.append(os.path.join(PACKAGE_DIR, TEMP_NAME))
    return out


def temp_dir():
    """一時ファイルの置き場 (無ければ作る)。決めた結果は覚える。どこも作れないときは最後の候補の名前だけ返す (書く側が失敗を黙って流す)。"""
    if _state.get('temp'):
        return _state['temp']
    cands = temp_candidates()
    chosen = cands[-1]
    for d in cands:
        try:
            if not os.path.isdir(d):
                os.makedirs(d)
            if os.access(d, os.W_OK):
                chosen = d
                break
        except Exception:
            continue
    _state['temp'] = chosen
    return chosen


def temp_path(name):
    """一時ファイル name の場所。"""
    return os.path.join(temp_dir(), name)


# --- (0.1.81) 旧来の設定 (PadConfig) -----------------------------------------------------------------------------
PAD_CONFIG_NAME = 'pad_config.json'


def pad_config_path():
    """旧来の設定 (PadConfig の 17 項目) のファイル。users/pad_config.json。無ければ media/config.json から 1 回だけ写す。
    users/ が使えない・写せないときは、元の media/config.json を返す (今までと同じ動き)。"""
    old = os.path.join(PACKAGE_DIR, 'media', 'config.json')
    d = users_dir()
    if not d:
        return old
    new = os.path.join(d, PAD_CONFIG_NAME)
    if not os.path.exists(new) and os.path.exists(old):
        try:
            shutil.copy2(old, new)
            _state['notes'].append(('log.users.pad_copied', {'old': old, 'new': new}))
        except Exception as e:
            _state['notes'].append(('log.users.unusable', {'d': new, 'e': e}))
            return old
    return new


def notes():
    """知らせの一覧: [(言語ファイルの id, {差し込む値}), ...] (文字は持たない。最下層なので vc_lang を読まない。読む側が T で文にする)"""
    return list(_state['notes'])


def reset_for_test():
    _state['dir'] = None
    _state['temp'] = None
    del _state['notes'][:]


# --- プロファイル本体 (Panel/) と上書き (Config/) --------------------------------------------------------------------
def config_dir():
    """コンフィグのメニューで変えた値の上書きの置き場 (users/Config/)。users/ が使えなければ None。"""
    d = users_dir()
    return os.path.join(d, CONFIG_NAME) if d else None


def panel_dir(create=False):
    """プロファイル本体の置き場 (users/Panel/)。GUI の保存先。create = True なら作る。users/ が使えなければ None。"""
    d = users_dir()
    if not d:
        return None
    p = os.path.join(d, PANEL_NAME)
    if create and not os.path.isdir(p):
        os.makedirs(p)
    return p


def sample_dir():
    """コード同梱の見本のプロファイルの置き場 (OVR_VC/profiles/)。読むだけ。"""
    return os.path.join(PACKAGE_DIR, 'profiles')


def profile_dirs():
    """プロファイルを探す順 (users/Panel/ が先、見本が後)。"""
    out = []
    p = panel_dir()
    if p:
        out.append(p)
    out.append(sample_dir())
    return out


def profile_path(name):
    """プロファイルのファイル名 (またはフルパス) から、実際にあるファイルの場所を返す。無ければ None。"""
    if not name:
        return None
    if os.path.isabs(name):
        return name if os.path.exists(name) else None
    base = os.path.basename(str(name))
    for d in profile_dirs():
        p = os.path.join(d, base)
        if os.path.exists(p):
            return p
    return None


def profile_names():
    """選べるプロファイルのファイル名 (Panel/ と見本の合わせ。同じ名前は 1 つ)。名前順。"""
    seen = {}
    for d in profile_dirs():
        try:
            for fn in os.listdir(d):
                if fn.lower().endswith('.json') and fn.lower() not in seen:
                    seen[fn.lower()] = fn
        except Exception:
            continue
    return sorted(seen.values(), key=lambda x: x.lower())


def is_profile_dir(d):
    """d が プロファイルの置き場 (Panel/ か見本) か。"""
    try:
        nd = os.path.normcase(os.path.abspath(d))
        return any(nd == os.path.normcase(os.path.abspath(x)) for x in profile_dirs())
    except Exception:
        return False
