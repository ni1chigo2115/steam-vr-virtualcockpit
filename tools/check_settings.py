#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
設定の表の食い違いを見つける機械チェック (PR の自動確認用、0.1.30 で追加)

使い方:  python check_settings.py [リポジトリの直下 (省略時はこのファイルの 1 つ上)]

設定は 3 か所に書かれている: コクピット本体 (_joystick.py の STARTUP_SETTINGS / DRIVE_ASSIST_SETTINGS / ENGINE_SETTINGS と
[CONFIG] の変数)、VC コンソール (vc_gui.py の SETTING_SPECS)、言語ファイル (lang/vc_*.json)。
別のブランチが片方だけ変えても気づけるよう、ここで突き合わせる。コードは読み込まない (ast で読むだけ。wx も openvr も要らない)。

見ること:
  1. 両方に出てくる設定の 下限・上限・選べる値・種類・既定値 が同じか
  2. 言語ファイル: 日本語と英語のキーが同じか、{} の穴が同じか、コードの T('...') のキーが両方にあるか
終了コード: 食い違いなし 0 / あり 1。使われていないキーは知らせるだけ (終了コードには影響しない)。
"""
import ast
import json
import os
import re
import sys

PROBLEMS = []
NOTES = []


def problem(msg):
    PROBLEMS.append(msg)


def read_tree(path):
    with open(path, 'rb') as f:
        return ast.parse(f.read().decode('utf-8'))


def module_consts(tree):
    """モジュール直下の NAME = <リテラル> を集める (リテラルでないものは無視)。"""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except Exception:
                pass
    return out


def lit(node, consts):
    if isinstance(node, ast.Name) and node.id in consts:
        return consts[node.id]
    try:
        return ast.literal_eval(node)
    except Exception:
        return None                  # 計算で作る値 (tuple(sorted(...)) など) は照合しない


def assigned(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node.value
    return None


def gui_specs(tree):
    """vc_gui.py の SETTING_SPECS を {key: {kind, default, choices, lo, hi}} にする。"""
    node = assigned(tree, 'SETTING_SPECS')
    out = {}
    if node is None:
        problem('vc_gui.py: SETTING_SPECS が見つからない')
        return out
    for call in node.elts:
        if not (isinstance(call, ast.Call) and getattr(call.func, 'id', '') == '_spec'):
            continue
        try:
            a = [ast.literal_eval(x) for x in call.args[:4]]
            kw = dict((k.arg, ast.literal_eval(k.value)) for k in call.keywords if k.arg in ('choices', 'lo', 'hi'))
        except Exception:
            continue
        out[a[0]] = {'kind': a[2], 'default': a[3], 'choices': kw.get('choices'), 'lo': kw.get('lo'), 'hi': kw.get('hi')}
    return out


def table(tree, name, consts):
    node = assigned(tree, name)
    if node is None:
        problem('_joystick.py: %s が見つからない' % name)
        return []
    rows = []
    for el in node.elts:
        try:
            rows.append(tuple(lit(x, consts) for x in el.elts))
        except Exception as e:
            problem('_joystick.py: %s の行を読めない (行 %s): %s' % (name, getattr(el, 'lineno', '?'), e))
    return rows


def same_num(a, b):
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) < 1e-9


def compare(src, key, kind, lo, hi, choices, cname, gui, jconsts):
    g = gui.get(key)
    if g is None:
        NOTES.append('%s: 本体の表にあるが VC コンソールの SETTING_SPECS に無い (%s)' % (key, src))
        return
    gk = g['kind']
    if kind == 'float_or_none':
        kind = 'floatnull'
    if kind != gk and not (kind in ('float', 'int') and gk in ('float', 'int')):
        problem('%s: 種類が違う (本体 %s / GUI %s)' % (key, kind, gk))
    if kind in ('float', 'int', 'floatnull'):
        if not same_num(lo, g['lo']):
            problem('%s: 下限が違う (本体 %s / GUI %s)' % (key, lo, g['lo']))
        if not same_num(hi, g['hi']):
            problem('%s: 上限が違う (本体 %s / GUI %s)' % (key, hi, g['hi']))
    if kind == 'choice' and choices is not None and g['choices'] is not None and list(choices) != list(g['choices']):
        problem('%s: 選べる値が違う (本体 %s / GUI %s)' % (key, list(choices), g['choices']))
    if cname in jconsts and g['default'] is not None and kind != 'text' and not isinstance(jconsts[cname], (tuple, list)):
        d = jconsts[cname]
        if isinstance(d, bool) or isinstance(g['default'], bool):
            ok = d == g['default']
        else:
            try:
                ok = same_num(d, g['default'])
            except Exception:
                ok = d == g['default']
        if not ok:
            problem('%s: 既定値が違う (本体 %s = %r / GUI %r)' % (key, cname, d, g['default']))


def check_settings(root):
    gui = gui_specs(read_tree(os.path.join(root, 'steam_vr_wheel', 'vc_gui.py')))
    jtree = read_tree(os.path.join(root, 'steam_vr_wheel', '_joystick.py'))
    jconsts = module_consts(jtree)
    for key, cname, kind, lo, hi in table(jtree, 'STARTUP_SETTINGS', jconsts):
        compare('STARTUP_SETTINGS', key, kind, lo, hi, None, cname, gui, jconsts)
    for key, cname, kind, lo, hi, choices in table(jtree, 'DRIVE_ASSIST_SETTINGS', jconsts):
        compare('DRIVE_ASSIST_SETTINGS', key, kind, lo, hi, choices, cname, gui, jconsts)
    eng = jconsts.get('ENGINE_SETTINGS')
    if isinstance(eng, dict):
        for key, d in eng.items():
            g = gui.get(key)
            if g is None:
                NOTES.append('%s: ENGINE_SETTINGS にあるが SETTING_SPECS に無い' % key)
            elif g['default'] != d:
                problem('%s: 既定値が違う (ENGINE_SETTINGS %r / GUI %r)' % (key, d, g['default']))
    return gui


def holes(s):
    return sorted(re.findall(r'\{[A-Za-z0-9_.]*(?::[^{}\s"]*)?\}', s))


def check_lang(root):
    ldir = os.path.join(root, 'steam_vr_wheel', 'lang')
    langs = {}
    for name in ('vc_japanese.json', 'vc_english.json'):
        with open(os.path.join(ldir, name), 'rb') as f:
            langs[name] = json.loads(f.read().decode('utf-8'))['strings']
    ja, en = langs['vc_japanese.json'], langs['vc_english.json']
    for k in sorted(set(ja) - set(en)):
        problem('言語: %s が英語に無い' % k)
    for k in sorted(set(en) - set(ja)):
        problem('言語: %s が日本語に無い' % k)
    for k in sorted(set(ja) & set(en)):
        if holes(ja[k]) != holes(en[k]):
            problem('言語: %s の {} の穴が日本語と英語で違う (%s / %s)' % (k, holes(ja[k]), holes(en[k])))
    used = set()
    for fname in ('vc_gui.py', 'vc_lang.py', '_joystick.py'):
        path = os.path.join(root, 'steam_vr_wheel', fname)
        if not os.path.exists(path):
            continue
        for node in ast.walk(read_tree(path)):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'T' and node.args:
                a = node.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    used.add(a.value)
                    if a.value not in ja or a.value not in en:
                        problem('言語: %s:%s の T(%r) のキーが言語ファイルに無い' % (fname, node.lineno, a.value))
                elif isinstance(a, ast.IfExp):
                    for b in (a.body, a.orelse):
                        if isinstance(b, ast.Constant) and isinstance(b.value, str):
                            used.add(b.value)
                            if b.value not in ja or b.value not in en:
                                problem('言語: %s:%s の T(%r) のキーが言語ファイルに無い' % (fname, node.lineno, b.value))
    unused = sorted(k for k in ja if k not in used)
    if unused:
        NOTES.append('言語: コードの T(\'...\') に直接出てこないキーが %d 個 (組み立てて使うものもあるので知らせるだけ)' % len(unused))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    gui = check_settings(root)
    check_lang(root)
    print('GUI の設定 %d 個を本体の表と突き合わせました' % len(gui))
    for n in NOTES:
        print('メモ: ' + n)
    if PROBLEMS:
        for p in PROBLEMS:
            print('NG: ' + p)
        print('食い違い %d 件' % len(PROBLEMS))
        return 1
    print('OK: 食い違いなし')
    return 0


if __name__ == '__main__':
    sys.exit(main())
