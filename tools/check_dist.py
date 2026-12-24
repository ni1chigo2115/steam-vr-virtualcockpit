# -*- coding: utf-8 -*-
"""tools/check_dist.py ― make_dist.py と vc_migrate.py の確認。偽の古いフォルダを作って配布フォルダを組み立て、中身を確かめる。
  python tools/check_dist.py [リポジトリのフォルダ]
"""
from __future__ import print_function
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

REPO = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = []


def touch(path, text='x'):
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def need(cond, msg):
    if not cond:
        bad.append(msg)


tmp = tempfile.mkdtemp()
try:
    old = os.path.join(tmp, 'old', 'steam_vr_wheel_dist')
    for n in ('python.exe', 'pythonw.exe', 'python35.dll', 'python35.zip', 'pyvenv.cfg', 'get-pip.py', 'numpy-1.13.whl'):
        touch(os.path.join(old, n))
    for n in ('wx/__init__.py', 'numpy/__init__.py', 'openvr/__init__.py', 'Lib/site-packages/PIL/__init__.py', 'site-packages/pillow/x.py'):
        touch(os.path.join(old, n))
    touch(os.path.join(old, 'users', 'vc_user.json'), json.dumps({'settings': {'ui.language': 'english'}}))
    touch(os.path.join(old, 'users', 'vc_user.json.tmp'))
    touch(os.path.join(old, 'users', 'Panel', 'ac8.json'))
    touch(os.path.join(old, 'users', 'Panel', 'ac8.json.bak'))
    touch(os.path.join(old, 'steam_vr_wheel', 'throttle_pivot.json'), json.dumps({'offset': [0.1, 0.2, 0.3]}))
    touch(os.path.join(old, 'steam_vr_wheel', 'profiles', 'my_old.json'), '{"a": 1}')
    out = os.path.join(tmp, 'VirtualCockpit')
    r = subprocess.call([sys.executable, os.path.join(REPO, 'tools', 'make_dist.py'), os.path.dirname(old), out], stdout=subprocess.PIPE)
    need(r == 0, 'make_dist.py failed ({})'.format(r))
    for n in ('VirtualCockpit.bat', 'VirtualCockpit_ForceDebug.bat', 'VirtualCockpit_ConsoleOnly.bat', 'install_from_old.bat', 'app/run_vc.py', 'app/OVR_VC/VC_joystick.py',
              'app/legacy/run_legacy.py', 'runtime/python.exe', 'runtime/wx/__init__.py', 'runtime/Lib/site-packages/PIL/__init__.py',
              'users/vc_user.json', 'users/Panel/ac8.json', 'users/profiles_old/my_old.json', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'README.md', 'app/OVR_VC/profiles/default.json'):
        need(os.path.exists(os.path.join(out, n)), 'missing: ' + n)
    prof = os.path.join(out, 'app', 'OVR_VC', 'profiles')
    for f in (os.listdir(prof) if os.path.isdir(prof) else []):
        need(not (os.stat(os.path.join(prof, f)).st_mode & stat.S_IWUSR), 'sample profile is writable: ' + f)
    for n in ('runtime/get-pip.py', 'runtime/site-packages', 'runtime/numpy-1.13.whl', 'users/vc_user.json.tmp', 'users/Panel/ac8.json.bak',
              'app/OVR_VC/throttle_pivot.json', 'app/steam_vr_wheel', 'app/open-vr-joystick.py'):
        need(not os.path.exists(os.path.join(out, n)), 'should not exist: ' + n)
    for root, dirs, files in os.walk(out):
        for f in files + dirs:
            if f == '__pycache__' or f.endswith(('.pyc', '.bak', '.tmp')):
                bad.append('junk: ' + os.path.join(root, f))
    try:
        with io.open(os.path.join(out, 'users', 'vc_user.json'), encoding='utf-8') as f:
            s = json.load(f)['settings']
        need(s.get('throttle.pivot') == [0.1, 0.2, 0.3], 'throttle.pivot was not carried over: {}'.format(s))
        need(s.get('ui.language') == 'english', 'vc_user.json is not the old one')
    except Exception as e:
        bad.append('vc_user.json unreadable: {}'.format(e))
    for n in ('VirtualCockpit.bat', 'install_from_old.bat'):
        with open(os.path.join(out, n), 'rb') as f:
            need(b'\r\n' in f.read(), n + ' is not CRLF')
    out2 = os.path.join(tmp, 'Public')
    r = subprocess.call([sys.executable, os.path.join(REPO, 'tools', 'make_dist.py'), os.path.dirname(old), out2, '--no-users'], stdout=subprocess.PIPE)
    need(r == 0 and os.path.isdir(os.path.join(out2, 'users')) and not os.listdir(os.path.join(out2, 'users')), '--no-users must leave users/ empty')
    need(not os.path.exists(os.path.join(out2, 'install_from_old.bat')), '--no-users must not ship install_from_old.bat')
    out3 = os.path.join(tmp, 'NoRuntime')
    r = subprocess.call([sys.executable, os.path.join(REPO, 'tools', 'make_dist.py'), tmp, out3, '--no-users', '--no-runtime'], stdout=subprocess.PIPE)
    need(r == 0 and os.path.isdir(os.path.join(out3, 'runtime')) and os.path.exists(os.path.join(out3, 'app', 'run_vc.py')), '--no-runtime failed')
    need(not os.path.exists(os.path.join(REPO, 'steam_vr_wheel', '__init__.py')), 'the old-name bridge steam_vr_wheel/__init__.py must be gone (0.9.0)')
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    for b in bad:
        print('NG: ' + b)
    sys.exit(1)
print('OK: 配布フォルダの組み立てと引き継ぎ (--no-users も) を確かめた')
