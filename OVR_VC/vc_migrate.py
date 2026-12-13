# -*- coding: utf-8 -*-
"""
OVR_VC/vc_migrate.py (0.1.98) ― 古いフォルダから設定 (users/) を新しい VirtualCockpit/ へ引き継ぐ。標準ライブラリだけ。Python 3.5 で動く。

  python -m OVR_VC.vc_migrate <古いフォルダ> <新しい VirtualCockpit フォルダ>      (install_from_old.bat がやる)

  - 古い users/ を新しい users/ へ写す。.tmp と .bak と「写した印」は写さない。
  - 新しい users/ に既にある物は、先に users_backup_<日時>/ へ避けてから上書きする (本人の物を黙って消さない)。
  - vc_user.json は常に古い (本人の) 物を採る。throttle.pivot が無く、古いコードの throttle_pivot.json があれば、その値を足す。
  - 古いコードの同梱プロファイルで、今の見本 (OVR_VC/profiles) と中身が違う物は users/profiles_old/ に避ける (本人が直した物を失わない。自動では混ぜない)。
  - 古いフォルダは消さない。何をどこへ写したかを行の一覧で返す (移行メモ.txt になる)。
"""
from __future__ import print_function
import io
import json
import os
import shutil
import sys
import time

SKIP_EXT = ('.tmp', '.bak')
SKIP_NAMES = ('.migrated_from_app_users', '__pycache__')
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def _old_dist(old):
    for cand in (old, os.path.join(old, 'steam_vr_wheel_dist')):
        if os.path.isdir(os.path.join(cand, 'users')) or os.path.isdir(os.path.join(cand, 'steam_vr_wheel')) or os.path.isdir(os.path.join(cand, 'OVR_VC')):
            return cand
    return None


def _same(a, b):
    try:
        with open(a, 'rb') as fa, open(b, 'rb') as fb:
            return fa.read().replace(b'\r\n', b'\n') == fb.read().replace(b'\r\n', b'\n')
    except Exception:
        return False


def _read_json(path):
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def migrate(old, new_root):
    memo = []
    od = _old_dist(old)
    if od is None:
        return ['Error: {} has no users/ or code folder (not an old VirtualCockpit / steam-vr-wheel folder)'.format(old)]
    new_users = os.path.join(new_root, 'users')
    if not os.path.isdir(new_users):
        os.makedirs(new_users)
    if os.listdir(new_users):
        backup = os.path.join(new_root, 'users_backup_' + time.strftime('%Y%m%d_%H%M%S'))
        shutil.copytree(new_users, backup)
        memo.append('Backed up the current users/ to {}'.format(os.path.basename(backup)))
    n = 0
    src_users = os.path.join(od, 'users')
    if os.path.isdir(src_users):
        for root, dirs, files in os.walk(src_users):
            dirs[:] = [d for d in dirs if d not in SKIP_NAMES]
            rel = os.path.relpath(root, src_users)
            out = new_users if rel == '.' else os.path.join(new_users, rel)
            if not os.path.isdir(out):
                os.makedirs(out)
            for f in files:
                if f in SKIP_NAMES or f.lower().endswith(SKIP_EXT):
                    continue
                shutil.copy2(os.path.join(root, f), os.path.join(out, f))
                n += 1
        memo.append('users/: copied {} files from {} (.tmp / .bak not copied; vc_user.json is the old one)'.format(n, src_users))
    else:
        memo.append('users/: the old folder has no users/ (nothing copied)')
    code = None
    for name in ('OVR_VC', 'steam_vr_wheel'):
        if os.path.isdir(os.path.join(od, name)):
            code = os.path.join(od, name)
            break
    if code:
        user_json = os.path.join(new_users, 'vc_user.json')
        data = _read_json(user_json) or {}
        settings = data.get('settings')
        if not isinstance(settings, dict):
            settings = data['settings'] = {}
        piv = os.path.join(code, 'throttle_pivot.json')
        if 'throttle.pivot' not in settings and os.path.exists(piv):
            p = _read_json(piv)
            off = p.get('offset') if p else None
            if isinstance(off, list) and len(off) == 3:
                settings['throttle.pivot'] = [float(x) for x in off]
                data.setdefault('format', 'vc-user-settings')
                data.setdefault('format_version', 1)
                tmp = user_json + '.tmp'
                with io.open(tmp, 'w', encoding='utf-8') as f:
                    f.write(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))
                os.replace(tmp, user_json)
                memo.append('throttle.pivot: taken from the old throttle_pivot.json {} and added to vc_user.json'.format(off))
            else:
                memo.append('throttle_pivot.json: unreadable (skipped)')
        elif 'throttle.pivot' in settings:
            memo.append('throttle.pivot: already in vc_user.json (the old throttle_pivot.json is not used)')
        prof = os.path.join(code, 'profiles')
        mine = os.path.join(PACKAGE_DIR, 'profiles')
        moved = []
        if os.path.isdir(prof):
            for f in sorted(os.listdir(prof)):
                if not f.lower().endswith('.json'):
                    continue
                if os.path.exists(os.path.join(mine, f)) and _same(os.path.join(prof, f), os.path.join(mine, f)):
                    continue
                if any(os.path.exists(os.path.join(new_users, d, f)) for d in ('Panel', 'profiles')):
                    continue      # 同じ名前が users/ にあれば、そちらが本人の最新 (旧い物は profiles_old に増やさない)      # 同じ名前が users/Panel/ にあれば、そちらが本人の最新
                dst = os.path.join(new_users, 'profiles_old')
                if not os.path.isdir(dst):
                    os.makedirs(dst)
                shutil.copy2(os.path.join(prof, f), os.path.join(dst, f))
                moved.append(f)
        if moved:
            memo.append('profiles_old/: {} bundled profile(s) of the old folder that differ from the current samples (not merged): {}'.format(len(moved), ', '.join(moved)))
        else:
            memo.append('profiles_old/: nothing (the old bundled profiles are the same as the samples, or already in users/Panel)')
    memo.append('The old folder was not changed or deleted.')
    return memo


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    memo = migrate(argv[1], argv[2])
    for line in memo:
        print(line)
    try:
        with io.open(os.path.join(argv[2], u'移行メモ.txt'), 'w', encoding='utf-8') as f:
            f.write(u'\r\n'.join(memo) + u'\r\n')
    except Exception as e:
        print('Warning: cannot write the memo: {}'.format(e))
    return 1 if memo and memo[0].startswith('Error') else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
