# -*- coding: utf-8 -*-
"""
tools/make_dist.py (0.1.98) ― 配布用のきれいなフォルダ VirtualCockpit/ を、今の環境とこのリポジトリから組み立てる。

  python tools/make_dist.py <古いフォルダ> <出力先> [--no-users] [--hotas-gui <フォルダ>]

  <古いフォルダ> = 今の環境 (steam-vr-wheel-2.5.4a/。中に steam_vr_wheel_dist/ がある) か、その steam_vr_wheel_dist/ そのもの。
  <出力先>       = 作る VirtualCockpit/ (空か、無いこと)。
  --no-runtime   = runtime/ を空で作る (ランタイムが手元に無いとき。あとで本人の runtime/ を入れる)。このとき <古いフォルダ> は users/ と古いコードを読むためだけに使う。
  --no-users     = 本人の設定 (users/) を入れない (他の人に配る版)。付けなければ users/ を引き継ぐ。
  --hotas-gui    = vJoy HOTAS 設定 GUI のフォルダ。あれば ac8_hotas_vjoy_gui/ に入れて AC8_HOTAS_VjoySETTING_GUI.bat を作る。

作るもの:
  VirtualCockpit.bat / VirtualCockpit_ConsoleOnly.bat / VirtualCockpit_ForceDebug.bat    起動 (ForceDebug は DEBUG 付き + pause)
  install_from_old.bat                      引き継ぎだけ (旧フォルダを指して users/ を写し直す)。--no-users の版には入れない
  runtime/    Python 3.5 の埋め込み版 + ライブラリ (wx・numpy・openvr・Lib/site-packages) を 1 か所に
  app/        run_vc.py・OVR_VC/ (このリポジトリから。.bak・__pycache__・開発用のピボットは除く)・legacy/ (元のモードの入口。隠す)
  users/      本人の設定 (--no-users なら空)。.tmp と .bak は写さない。同梱の見本と中身が違う旧プロファイルは users/profiles_old/ に避ける
  README.md / THIRD_PARTY_NOTICES.md / LICENSE   ルートに (README は英語と日本語)
  移行メモ.txt  何をどこへ写したか (--no-users のときは作らない)
Python 3.5 でも動く書き方 (f-string なし)。
"""
from __future__ import print_function
import io
import json
import os
import shutil
import stat
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_NAMES = ('__pycache__',)
SKIP_EXT = ('.pyc', '.bak', '.tmp')
RUNTIME_DIRS = ('wx', 'numpy', 'openvr', 'Lib')                 # Lib/site-packages (PIL・OpenGL・glfw など)。トップの site-packages/ は 3.5 で使えない版なので入れない
RUNTIME_EXTRA = ('python.exe', 'pythonw.exe', 'python35.zip', 'pyvenv.cfg')
SKIP_USERS_NAMES = ('.migrated_from_app_users',)               # 写した印は新しい所で作り直す


def _skip(name):
    return name in SKIP_NAMES or name.lower().endswith(SKIP_EXT)


def copy_tree(src, dst, extra_skip=()):
    """src を dst へ。__pycache__・.pyc・.bak・.tmp は写さない。写した数を返す。"""
    n = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if not _skip(d)]
        rel = os.path.relpath(root, src)
        out = dst if rel == '.' else os.path.join(dst, rel)
        if not os.path.isdir(out):
            os.makedirs(out)
        for f in files:
            full = os.path.join(root, f)
            relf = os.path.normpath(os.path.join(rel, f)).replace('\\', '/')
            if _skip(f) or relf in extra_skip:
                continue
            shutil.copy2(full, os.path.join(out, f))
            n += 1
    return n


def find_old_dist(old, need_runtime=True):
    """古いフォルダの中の steam_vr_wheel_dist/ (python.exe があるフォルダ) を返す。"""
    for cand in (old, os.path.join(old, 'steam_vr_wheel_dist')):
        if os.path.isdir(cand) and (not need_runtime or os.path.exists(os.path.join(cand, 'python.exe')) or os.path.isdir(os.path.join(cand, 'openvr'))):
            return cand
    return None


def find_old_code(old_dist):
    for name in ('OVR_VC', 'steam_vr_wheel'):
        p = os.path.join(old_dist, name)
        if os.path.isdir(p):
            return p
    return None


def write_text(path, text, crlf=True):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    text = text.replace('\r\n', '\n')
    if crlf:
        text = text.replace('\n', '\r\n')
    with io.open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def set_read_only(folder):
    """同梱の見本 (OVR_VC/profiles) を読み取り専用にする (本人 12-14: 役割を取り違えないため)。Windows では読み取り専用の属性になる。数を返す。"""
    n = 0
    if not os.path.isdir(folder):
        return 0
    for f in os.listdir(folder):
        full = os.path.join(folder, f)
        if os.path.isfile(full):
            try:
                os.chmod(full, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
                n += 1
            except Exception:
                pass
    return n


def build_runtime(old_dist, out, memo):
    rt = os.path.join(out, 'runtime')
    os.makedirs(rt)
    n = 0
    for name in sorted(os.listdir(old_dist)):
        full = os.path.join(old_dist, name)
        low = name.lower()
        if os.path.isfile(full) and (low.endswith(('.dll', '.pyd')) or name in RUNTIME_EXTRA):
            shutil.copy2(full, os.path.join(rt, name))
            n += 1
        elif os.path.isdir(full) and name in RUNTIME_DIRS:
            n += copy_tree(full, os.path.join(rt, name))
    memo.append('runtime: {} files (Python + wx + numpy + openvr + Lib/site-packages). Left out: site-packages (not usable on 3.5), Lib.zip, *.whl, *.7z, get-pip.py, Scripts, old tools, logs.'.format(n))
    return n


def build_app(out, memo, hotas_gui):
    app = os.path.join(out, 'app')
    os.makedirs(app)
    shutil.copy2(os.path.join(REPO, 'run_vc.py'), os.path.join(app, 'run_vc.py'))
    n = copy_tree(os.path.join(REPO, 'OVR_VC'), os.path.join(app, 'OVR_VC'),
                  extra_skip=('throttle_pivot.json', 'media/vc_log.txt'))     # 開発用のピボットとログは入れない
    n += copy_tree(os.path.join(REPO, 'legacy'), os.path.join(app, 'legacy'))
    ro = set_read_only(os.path.join(app, 'OVR_VC', 'profiles'))
    memo.append('app/OVR_VC/profiles: {} sample profiles set read-only (samples are only read; your own go to users/Panel).'.format(ro))
    memo.append('app: {} files (run_vc.py, OVR_VC/, legacy/).'.format(n))
    if hotas_gui:
        n2 = copy_tree(hotas_gui, os.path.join(out, 'ac8_hotas_vjoy_gui'), extra_skip=('make_default_config.py',))     # 既定の割り当てを作る開発用は入れない
        write_text(os.path.join(out, 'AC8_HOTAS_VjoySETTING_GUI.bat'),
                   '@echo off\nrem vJoy HOTAS setting GUI (edits the game ini; the save location is chosen in the window, which opens in users\\hotas)\nif not exist "%~dp0users\\hotas" mkdir "%~dp0users\\hotas"\ncd /d "%~dp0users\\hotas"\nset PYTHONDONTWRITEBYTECODE=1\n"%~dp0runtime\\pythonw.exe" "%~dp0ac8_hotas_vjoy_gui\\hotas_vjoy_gui.py"\nif errorlevel 1 pause\n')
        memo.append('ac8_hotas_vjoy_gui: {} files (AC8_HOTAS_VjoySETTING_GUI.bat to start; the window opens in users/hotas/. make_default_config.py is left out).'.format(n2))


BAT_VC = """@echo off
rem SteamVR Virtual Cockpit
cd /d "%~dp0app"
set PYTHONDONTWRITEBYTECODE=1
..\\runtime\\python.exe run_vc.py
if errorlevel 1 pause
"""
BAT_DEBUG = """@echo off
rem SteamVR Virtual Cockpit (DEBUG: console keys / extra logs; the debug.enabled switch is separate)
cd /d "%~dp0app"
set PYTHONDONTWRITEBYTECODE=1
..\\runtime\\python.exe run_vc.py DEBUG
pause
"""
BAT_CONSOLE = """@echo off
rem Settings Console only
cd /d "%~dp0app"
set PYTHONDONTWRITEBYTECODE=1
start "" ..\\runtime\\pythonw.exe -m OVR_VC.vc_gui
"""
BAT_MIGRATE = """@echo off
rem Copy users/ (settings and profiles) from an older folder. Usage: install_from_old.bat "C:\\path\\to\\steam-vr-wheel-2.5.4a"
if "%~1"=="" (
  echo Usage: install_from_old.bat "path to the old folder"
  echo        Drag the old folder onto this file.
  pause
  exit /b 1
)
cd /d "%~dp0app"
..\\runtime\\python.exe -m OVR_VC.vc_migrate "%~1" "%~dp0"
pause
"""


def write_bats(out, with_migrate=True):
    """with_migrate = False (他の人に配る --no-users の版) のときは install_from_old.bat を入れない (本人 12-14: 配布には要らない)。"""
    items = [('VirtualCockpit.bat', BAT_VC), ('VirtualCockpit_ForceDebug.bat', BAT_DEBUG), ('VirtualCockpit_ConsoleOnly.bat', BAT_CONSOLE)]
    if with_migrate:
        items.append(('install_from_old.bat', BAT_MIGRATE))
    for name, text in items:
        write_text(os.path.join(out, name), text)


def main(argv):
    args = [a for a in argv[1:]]
    no_users = '--no-users' in args
    no_runtime = '--no-runtime' in args
    hotas = None
    if '--hotas-gui' in args:
        i = args.index('--hotas-gui')
        hotas = args[i + 1]
        del args[i:i + 2]
    args = [a for a in args if a not in ('--no-users', '--no-runtime')]
    if len(args) != 2:
        print(__doc__)
        return 2
    old, out = args
    old_dist = find_old_dist(old, need_runtime=not no_runtime)
    if old_dist is None:
        print('Error: {} has no python.exe / openvr (is it the steam-vr-wheel folder?)'.format(old))
        return 1
    if os.path.exists(out) and os.listdir(out):
        print('Error: {} is not empty'.format(out))
        return 1
    memo = []
    if no_runtime:
        os.makedirs(os.path.join(out, 'runtime'))
        write_text(os.path.join(out, 'runtime', 'README.txt'), 'Put the Python runtime here (python.exe, pythonw.exe, python35.zip, *.dll, *.pyd, wx/, numpy/, openvr/, Lib/site-packages/).\nThis folder was left empty on purpose (--no-runtime).\n')
        memo.append('runtime: left empty (--no-runtime). Copy your runtime/ folder into it.')
    else:
        build_runtime(old_dist, out, memo)
    build_app(out, memo, hotas)
    write_bats(out, with_migrate=not no_users)
    users = os.path.join(out, 'users')
    os.makedirs(users)
    if not no_users:
        sys.path.insert(0, REPO)
        from OVR_VC import vc_migrate
        memo.extend(vc_migrate.migrate(old, out))
    for name in ('README.md', 'THIRD_PARTY_NOTICES.md', 'LICENSE'):      # 配布のルートに (README.md は英語と日本語の 2 言語)
        src = os.path.join(REPO, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(out, name))
    if not no_users:
        write_text(os.path.join(out, '移行メモ.txt'), '\n'.join(memo) + '\n')
    print('\n'.join(memo))
    print('OK: {}'.format(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
