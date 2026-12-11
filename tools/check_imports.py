#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VC の起動が wx・numpy・使わないモードを読んでいないかを調べる (0.1.68、#27 のコード分割の確かめ)

使い方:  python check_imports.py [リポジトリの直下 (省略時はこのファイルの 1 つ上)]

OVR_VC.py から import をたどり (ファイルの先頭の import だけ。関数の中の遅延 import は読み込み時に走らないので数えない)、
禁止の名前 (wx、numpy、steam_vr_wheel の configurator / wheel / _wheel / _touchwheel / _double_joystick) に着いたら NG。
コードは読み込まない (ast だけ。openvr や wx が無くても動く)。終了コード: 問題なし 0 / あり 1。
"""
import ast
import os
import sys

FORBIDDEN_TOP = ('wx', 'numpy')
FORBIDDEN_PKG = ('configurator', 'wheel', '_wheel', '_touchwheel', '_double_joystick')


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
    pkg_dir = os.path.join(root, 'steam_vr_wheel')
    start = os.path.join(root, 'OVR_VC.py')
    seen, queue, bad = {}, [('OVR_VC', start)], []
    while queue:
        name, path = queue.pop()
        if name in seen:
            continue
        seen[name] = path
        for mod in top_level_imports(path, 'steam_vr_wheel'):
            if mod is None:
                continue
            top = mod.split('.')[0]
            if top in FORBIDDEN_TOP:
                bad.append('%s が %s を読む' % (name, mod))
                continue
            if top != 'steam_vr_wheel':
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
    for b in bad:
        print('NG: ' + b)
    if bad:
        return 1
    print('OK: OVR_VC.py からたどった %d 個のファイルは、wx・numpy・使わないモードを読まない' % len(seen))
    return 0


if __name__ == '__main__':
    sys.exit(main())
