# -*- coding: utf-8 -*-
"""
OVR_VC/vc_usersettings.py ― ユーザーの設定ファイル (users/) の読み書き

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import json
import os

from OVR_VC import vc_paths


# --- (0.1.43) ユーザーの設定ファイル (users/) ------------------------------------------------------------------
# 01 の 3.5: 変えた設定は自動でユーザーの JSON に保存し、以後それを使う。置き場所は vc_paths.py が決める (最上位の users/、無ければ旧い app/users/ から写す、書けなければ media/users/)。
#   users/Config/<プロファイルのファイル名>  {"format": "vc-user-settings", "format_version": 1, "settings": {...}}
#       プロファイルの settings に重ねる (プロファイルのファイルは書き換えない)。コンフィグメニューの「既定に戻す」でキーを消す。
#   users/vc_user.json  プロファイルによらない設定 ('hud.mode' など)。
_users_noted = [False]   # 置き場所を決めた知らせを 1 回だけ出す


def _users_dir():
    """(0.1.70) users/ の置き場所。決める所は vc_paths.py の 1 か所 (VC コンソールと言語も同じ場所を使う)。"""
    d = vc_paths.users_dir()
    if not _users_noted[0]:
        _users_noted[0] = True
        for line in vc_paths.notes():
            print(line)
    return d


def _user_json_path(kind, profile_path=None):
    d = _users_dir()
    if d is None:
        return None
    if kind == 'profile':
        return os.path.join(d, vc_paths.CONFIG_NAME, os.path.basename(profile_path or 'none.json'))   # (0.1.70) users/profiles/ → users/Config/
    return os.path.join(d, 'vc_user.json')


def _read_user_json(path):
    try:
        if path and os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get('settings'), dict):
                return dict(data['settings'])
    except Exception as e:
        print("[Config] Warning: {} を読めません: {}".format(path, e))
    return {}


def _write_user_json(path, settings):
    try:
        d = os.path.dirname(path)
        if not os.path.isdir(d):
            os.makedirs(d)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'format': 'vc-user-settings', 'format_version': 1, 'settings': settings}, f,
                      ensure_ascii=False, indent=2, sort_keys=True)
        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp, path)
        return True
    except Exception as e:
        print("[Config] Warning: {} に書けません: {}".format(path, e))
        return False


def load_user_settings(profile_path=None):
    """(0.1.43) profile_path があればそのプロファイルの上書き、無ければ vc_user.json の settings。"""
    return _read_user_json(_user_json_path('profile' if profile_path else 'user', profile_path))


def save_user_setting(key, value, profile_path=None, remove=False):
    """(0.1.43) 1 つの値を保存する (remove = True ならキーを消す)。返り値 = 書いたファイル (書けなければ None)。"""
    path = _user_json_path('profile' if profile_path else 'user', profile_path)
    if path is None:
        return None
    s = _read_user_json(path)
    if remove:
        s.pop(key, None)
    else:
        s[key] = value
    return path if _write_user_json(path, s) else None
