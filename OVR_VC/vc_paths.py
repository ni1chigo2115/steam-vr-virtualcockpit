# -*- coding: utf-8 -*-
"""
vc_paths.py (0.1.70 2026-12-12): ユーザーの設定の置き場所 users/ を決める。コクピット本体 (_joystick.py)、VC コンソール (vc_gui.py)、
言語 (vc_lang.py) の 3 つが、ここで決めた 1 か所を共有する。os だけを使う (wx も numpy も読まない)。Python 3.5 で動く書き方。

  - 置き場所の候補 (この順):
      1. 最上位の users/ ... 配布の形 (VirtualCockpit/app/OVR_VC/ のとき VirtualCockpit/users/)。app/ を入れ替えても消えない。
         配布の形でない (git の checkout など) ときは、パッケージの 1 つ上 (= 旧い置き場所) と同じ。
      2. app/users/ (旧い置き場所。パッケージの 1 つ上の users/)
      3. OVR_VC/media/users/ (上が書けないときの予備)
  - 決め方: 最上位が無くて旧い app/users/ があるとき、最上位を作って中身を 1 回だけ写す (元は残す。写した印 .migrated_from_app_users を最上位に置く)。
    決めた結果はプロセスの中で覚える (書く先と読む先が途中でずれない)。決めた場所だけを作る。
"""
import io
import os
import shutil

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
MIGRATED_MARK = '.migrated_from_app_users'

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
    _state['notes'].append("[Users] {} のファイル {} 個を {} へ写しました (元は残してあります)".format(old, n, top))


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
                raise OSError('書き込めません')
            if d == top and top != old and os.path.isdir(old):
                _migrate(top, old)
            chosen = d
            break
        except Exception as e:
            _state['notes'].append("[Users] {} を使えません ({}): 次の候補へ".format(d, e))
            continue
    _state['dir'] = chosen
    if chosen is not None:
        _state['notes'].append("[Users] 設定の置き場所: {}".format(chosen))
    return chosen


def notes():
    """決めたときの知らせ (ログに出す 1 行ずつ)。users_dir() を呼んだ後に読む。"""
    return list(_state['notes'])


def reset_for_test():
    _state['dir'] = None
    del _state['notes'][:]
