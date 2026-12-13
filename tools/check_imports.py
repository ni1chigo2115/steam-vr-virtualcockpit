#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VC の起動が wx・numpy・使わないモードを読んでいないかを調べる (0.1.68、#27 のコード分割の確かめ)

使い方:  python check_imports.py [リポジトリの直下 (省略時はこのファイルの 1 つ上)]

run_vc.py から import をたどり (ファイルの先頭の import だけ。関数の中の遅延 import は読み込み時に走らないので数えない)、
禁止の名前 (wx、numpy、OVR_VC の configurator / wheel / _wheel / _touchwheel / _double_joystick) に着いたら NG。
コードは読み込まない (ast だけ。openvr や wx が無くても動く)。終了コード: 問題なし 0 / あり 1。
"""
import ast
import os
import sys

FORBIDDEN_TOP = ('wx', 'numpy')
FORBIDDEN_PKG = ('configurator', 'wheel', '_wheel', '_touchwheel', '_double_joystick')
# (0.1.75) 約束のあるモジュール: GL・OpenVR・装置を読まない下回り。CI で画面の無い所でも import して試せるようにするため。
#   vc_hud_parts = HUD の GL を使わない下回り。vc_config / vc_version = 値だけ (標準ライブラリ以外を読まない)。
NO_DEVICE = {
    'vc_hud_parts': ('openvr', 'OpenGL', 'glfw', 'wx', 'numpy'),
    'vc_math': ('openvr', 'OpenGL', 'glfw', 'wx', 'numpy', 'PIL'),
    'vc_panel': ('openvr', 'OpenGL', 'glfw', 'wx', 'numpy'),
    'vc_inout': ('OpenGL', 'glfw', 'wx', 'numpy'),      # openvr は読む (RAW_BUTTON_NAMES のボタン番号の定数のため)。HUD (GL) は読まない
    'vc_config': ('openvr', 'OpenGL', 'glfw', 'wx', 'numpy', 'PIL'),
    'vc_version': ('openvr', 'OpenGL', 'glfw', 'wx', 'numpy', 'PIL'),
}


def top_level_imports(path, pkg_name):
    """ファイルの先頭 (関数・クラスの外) の import を、モジュール名の一覧にする。"""
    with open(path, 'rb') as f:
        tree = ast.parse(f.read().decode('utf-8'))
    out = []
    for node in tree.body:
        nodes = [node]
        if isinstance(node, (ast.If, ast.Try)):       # try / if の中の import も数える (読み込み時に走る)
            nodes = list(ast.walk(node))
        for n in nodes:
            if isinstance(n, ast.Import):
                out.extend(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                if n.level:                              # from . import X / from .X import Y
                    base = pkg_name + ('.' + n.module if n.module else '')
                    out.append(base)
                    out.extend(base + '.' + a.name for a in n.names)
                else:
                    out.append(n.module)
                    out.extend((n.module or '') + '.' + a.name for a in n.names)
    return out


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    pkg_dir = os.path.join(root, 'OVR_VC')
    start = os.path.join(root, 'run_vc.py')
    seen, queue, bad = {}, [('run_vc', start)], []
    while queue:
        name, path = queue.pop()
        if name in seen:
            continue
        seen[name] = path
        for mod in top_level_imports(path, 'OVR_VC'):
            if mod is None:
                continue
            top = mod.split('.')[0]
            if top in FORBIDDEN_TOP:
                bad.append('%s が %s を読む' % (name, mod))
                continue
            if top != 'OVR_VC':
                continue
            parts = mod.split('.')
            if len(parts) >= 2 and parts[1] in FORBIDDEN_PKG:
                bad.append('%s が %s を読む' % (name, mod))
                continue
            rel = os.path.join(pkg_dir, *parts[1:]) if len(parts) > 1 else os.path.join(pkg_dir, '__init__')
            for cand in (rel + '.py', os.path.join(rel, '__init__.py')):
                if os.path.isfile(cand):
                    queue.append((mod, cand))
                    break
    for mod_name, banned in sorted(NO_DEVICE.items()):
        path = os.path.join(pkg_dir, mod_name + '.py')
        if not os.path.isfile(path):
            continue
        for imp in top_level_imports(path, 'OVR_VC'):
            if imp and imp.split('.')[0] in banned:
                bad.append('%s は %s を読んではいけない (約束)' % (mod_name, imp))
    for b in bad:
        print('NG: ' + b)
    if bad:
        return 1
    print('OK: run_vc.py からたどった %d 個のファイルは、wx・numpy・使わないモードを読まない' % len(seen))
    return 0


if __name__ == '__main__':
    sys.exit(main())
