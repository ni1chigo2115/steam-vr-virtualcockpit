#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本体 (_joystick.py) を、openvr・OpenGL・glfw・PIL・numpy・vJoy を偽物に差し替えて import し、設定の通り道が壊れていないか確かめる
(PR の自動確認用、0.1.74 で追加)。分割で変数や関数を別のファイルへ動かしたときの、黙って効かなくなる壊れ方 (名前の取り違え・
値が凍る) を見つけるためのもの。

使い方:  python check_stub_import.py [リポジトリの直下 (省略時はこのファイルの 1 つ上)]

見ること:
  1. OVR_VC._joystick を import できる (偽物の部品で)。
  2. vc_settings.py の表の var (変数名) が、設定の持ち主 (OVR_VC/vc_config.py があればそこ、無ければ _joystick) にある。
  3. apply_startup_settings / apply_startup_live が書いた値が、持ち主から読める (書いた先と読む先が同じ)。もう一度呼ぶと元に戻る。
  4. DriveAssist を作れる (表の var から既定値を読む道が生きている)。
終了コード: 食い違いなし 0 / あり 1。
"""
import importlib
import os
import sys
import types
from unittest import mock

PROBLEMS = []


def problem(msg):
    PROBLEMS.append(msg)


def install_stubs():
    for m in ('openvr', 'OpenGL', 'OpenGL.GL', 'OpenGL.GLU', 'glfw', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageFont',
              'numpy', 'wx', 'OVR_VC.pyvjoy', 'OVR_VC.pyvjoy.vjoydevice', 'OVR_VC.vrcontroller'):
        sys.modules[m] = mock.MagicMock()
    vpm = types.ModuleType('OVR_VC._virtualpad')
    for n in ('VirtualPad', 'RightTrackpadAxisDisablerMixin', 'LeftTrackpadAxisDisablerMixin'):
        setattr(vpm, n, type(n, (object,), {}))
    sys.modules['OVR_VC._virtualpad'] = vpm


def check_no_frozen_config(root):
    """(0.1.74) vc_config の値を凍らせる書き方を探す: from vc_config import 名前 / import *、モジュール直下の NAME = C.NAME。"""
    import ast
    pkg = os.path.join(root, 'OVR_VC')
    for fn in sorted(os.listdir(pkg)):
        if not fn.endswith('.py') or fn == 'vc_config.py':
            continue
        with open(os.path.join(pkg, fn), 'rb') as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ''
                if mod.split('.')[-1] == 'vc_config':
                    problem('%s:%d: from vc_config import は禁止 (値が凍る)。使う場所で C.名前 と書く' % (fn, node.lineno))
                elif mod in ('OVR_VC', '') and any(a.name == 'vc_config' for a in node.names):
                    pass                                   # from OVR_VC import vc_config as C は正しい形
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for x in ast.walk(node.value):
                    if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == 'C':
                        problem('%s:%d: モジュール直下で C.%s を写している (値が凍る)' % (fn, node.lineno, x.attr))
                        break


def check_quiet_imports(root):
    """(0.1.75) 切り出したモジュールは、import しただけでは何も起こさない (出力の差し替え・二重起動の鍵・atexit の登録)。
    _joystick.py を読む前に、1 つずつ import して確かめる。"""
    import atexit
    names = ['vc_config', 'vc_version', 'vc_usersettings', 'vc_log', 'vc_hud_parts', 'vc_hud', 'vc_inout', 'vc_math', 'vc_panel']
    for nm in names:
        if not os.path.exists(os.path.join(root, 'OVR_VC', nm + '.py')):
            continue
        out0, err0 = sys.stdout, sys.stderr
        n0 = atexit._ncallbacks() if hasattr(atexit, '_ncallbacks') else None
        try:
            importlib.import_module('OVR_VC.' + nm)
        except BaseException as e:
            problem('%s を単体で import できない: %r' % (nm, e))
            continue
        if sys.stdout is not out0 or sys.stderr is not err0:
            problem('%s を import しただけで sys.stdout / sys.stderr が差し替わった' % nm)
        if n0 is not None and atexit._ncallbacks() != n0:
            problem('%s を import しただけで atexit が登録された' % nm)


def check_log_wrap(J, root):
    """_joystick を読んだ後の出力の包み方: 外 = _VcLogTee、その中 = _HudLogTee (HUD のログ)。HUD_LOG は 1 つだけ。"""
    if not os.path.exists(os.path.join(root, 'OVR_VC', 'vc_log.py')):
        return
    L = importlib.import_module('OVR_VC.vc_log')
    C = importlib.import_module('OVR_VC.vc_config')
    if J.HUD_LOG is not L.HUD_LOG:
        problem('_joystick.HUD_LOG と vc_log.HUD_LOG が別のもの')
    if C.VC_LOG_FILE and not isinstance(sys.stdout, L._VcLogTee):
        problem('sys.stdout の外側が _VcLogTee になっていない')
    elif C.VC_LOG_FILE and C.HUD_LOG_CAPTURE_PRINT and not isinstance(sys.stdout._stream, L._HudLogTee):
        problem('_VcLogTee の中が _HudLogTee になっていない (包む順番が違う)')


def check_axis_names(root):
    """(0.1.76) 軸の名前 ('HID_USAGE_X' など) を vJoy の軸の番号にする道 (vc_inout.vjoy_axis_id) が生きていること。
    HID_USAGE_ で始まらない名前・無い名前は KeyError (呼ぶ側の try が警告にする)。"""
    if not os.path.exists(os.path.join(root, 'OVR_VC', 'vc_inout.py')):
        return
    I = importlib.import_module('OVR_VC.vc_inout')
    real = I.vjoydevice
    I.vjoydevice = types.SimpleNamespace(HID_USAGE_X=1, HID_USAGE_SL1=8, os='x')    # 偽物 (Mock) は何でも持っているので、本物らしい入れ物に替えて試す
    try:
        _axis_names(I)
    finally:
        I.vjoydevice = real


def _axis_names(I):
    for nm in ('HID_USAGE_X', 'HID_USAGE_SL1'):
        try:
            I.vjoy_axis_id(nm)
        except Exception as e:
            problem('vjoy_axis_id(%r) が引けない: %r' % (nm, e))
    for bad in ('os', 'HID_USAGE_NOPE', 'X'):
        try:
            I.vjoy_axis_id(bad)
            problem('vjoy_axis_id(%r) が KeyError にならない' % bad)
        except KeyError:
            pass


def main():
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    sys.path.insert(0, root)
    install_stubs()
    check_quiet_imports(root)                        # _joystick.py より先に、1 つずつ
    try:
        J = importlib.import_module('OVR_VC._joystick')
    except BaseException as e:                       # 二重起動の防止などの SystemExit も拾う
        print('NG: OVR_VC._joystick を import できない: %r' % (e,))
        return 1
    check_no_frozen_config(root)
    check_log_wrap(J, root)
    check_axis_names(root)
    S = importlib.import_module('OVR_VC.vc_settings')
    holder = J
    if os.path.exists(os.path.join(root, 'OVR_VC', 'vc_config.py')):
        holder = importlib.import_module('OVR_VC.vc_config')
    hname = holder.__name__
    for row in S.SETTINGS:
        var = row[S.VAR]
        if var is not None and not hasattr(holder, var):
            problem('表の var %s (%s) が %s に無い' % (var, row[S.KEY], hname))
    # 書いた先と読む先が同じか (apply が globals() で別の名前空間に書いていないか)
    base = getattr(holder, 'HUD_SCALE', None)
    J.apply_startup_settings({'hud.scale': 1.25})
    if getattr(holder, 'HUD_SCALE', None) != 1.25:
        problem('apply_startup_settings が書いた値 (hud.scale) を %s から読めない (書き先と読み先が違う)' % hname)
    J.apply_startup_settings({})
    if getattr(holder, 'HUD_SCALE', None) != base:
        problem('apply_startup_settings({}) で hud.scale が元に戻らない')
    base_ind = getattr(holder, 'HUD_IND_SEC', None)
    J.apply_startup_live('hud.ind_sec', 7.5)
    if getattr(holder, 'HUD_IND_SEC', None) != 7.5:
        problem('apply_startup_live が書いた値 (hud.ind_sec) を %s から読めない' % hname)
    J.apply_startup_live('hud.ind_sec', None)
    if getattr(holder, 'HUD_IND_SEC', None) != base_ind:
        problem('apply_startup_live(None) で hud.ind_sec が元に戻らない')
    try:
        da = J.DriveAssist({'brake.max': 0.5})
        if da.cfg.get('brake.max') != 0.5:
            problem('DriveAssist が settings の値を読まない')
        if da.cfg.get('throttle.mode') != getattr(holder, 'THROTTLE_MODE', None):
            problem('DriveAssist の既定値が %s の THROTTLE_MODE と違う' % hname)
    except Exception as e:
        problem('DriveAssist を作れない: %r' % (e,))
    print('設定の持ち主: %s (表の変数 %d 個を確認)' % (hname, sum(1 for r in S.SETTINGS if r[S.VAR] is not None)))
    if PROBLEMS:
        for p in PROBLEMS:
            print('NG: ' + p)
        print('食い違い %d 件' % len(PROBLEMS))
        return 1
    print('OK: 偽物の部品で import でき、設定の通り道は生きている')
    return 0


if __name__ == '__main__':
    sys.exit(main())
