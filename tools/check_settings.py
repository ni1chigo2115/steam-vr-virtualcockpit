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


def gui_specs(tree, root=None):
    """vc_gui.py の SETTING_SPECS を {key: {kind, default, choices, lo, hi, step}} にする。
    名前 (VJOY_AXES など) は vc_gui.py の中の定数から引く。読めない行は問題として知らせる (0.1.72 から。前は黙って飛ばしていた)。"""
    node = assigned(tree, 'SETTING_SPECS')
    out = {}
    if node is None:
        problem('vc_gui.py: SETTING_SPECS が見つからない')
        return out
    if not isinstance(node, ast.List):
        # 0.1.35: vc_gui.py は一覧を表 (vc_settings.py) から作る (SETTING_SPECS = _specs_from_table())。表の行を GUI の一覧として扱う
        tab = read_settings_table(root) if root else None
        if tab is None:
            problem('vc_gui.py: SETTING_SPECS が表から作る形なのに vc_settings.py が無い')
            return out
        for key, row in tab.items():
            out[key] = {'kind': row[2], 'default': row[3], 'choices': row[6], 'lo': row[4], 'hi': row[5], 'step': row[7]}
        return out
    gconsts = module_consts(tree)
    for call in node.elts:
        if not (isinstance(call, ast.Call) and getattr(call.func, 'id', '') == '_spec'):
            continue
        try:
            a = [lit(x, gconsts) for x in call.args[:4]]
            kw = dict((k.arg, lit(k.value, gconsts)) for k in call.keywords if k.arg in ('choices', 'lo', 'hi', 'step'))
        except Exception as e:
            problem('vc_gui.py: SETTING_SPECS の行 %s を読めない: %s' % (getattr(call, 'lineno', '?'), e))
            continue
        out[a[0]] = {'kind': a[2], 'default': a[3], 'choices': kw.get('choices'), 'lo': kw.get('lo'), 'hi': kw.get('hi'),
                     'step': kw.get('step')}
    return out


def table(tree, name, consts):
    node = assigned(tree, name)
    if node is None:
        # (0.1.77) 表から作る一覧は _joystick.py の外 (vc_inout.py など) へ動いた。手書きの一覧が無いので突き合わせるものも無い
        NOTES.append('%s は _joystick.py に無い (表から作る形なので照合は飛ばした)' % name)
        return []
    if not isinstance(node, (ast.List, ast.Tuple)):
        return []                    # 0.1.73: 表 (vc_settings.py) から作る形。手書きの一覧が無いので突き合わせるものが無い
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
    if isinstance(a, str) or isinstance(b, str):         # 選べる値 (文字) の既定値
        return a == b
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
    gui = gui_specs(read_tree(os.path.join(root, 'OVR_VC', 'vc_gui.py')), root)
    jtree = read_tree(os.path.join(root, 'OVR_VC', '_joystick.py'))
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


def read_settings_table(root):
    """vc_settings.py の SETTINGS を {key: 行} にする (ast で読むだけ)。"""
    path = os.path.join(root, 'OVR_VC', 'vc_settings.py')
    if not os.path.exists(path):
        return None
    tree = read_tree(path)
    node = assigned(tree, 'SETTINGS')
    out = {}
    for el in node.elts:
        row = ast.literal_eval(el)
        if row[0] in out:
            problem('vc_settings.py: キー %s が 2 回ある' % row[0])
        out[row[0]] = row
    return out


def check_table(root, gui):
    """(0.1.72) vc_settings.py の表を、本体の表・既定値 [CONFIG]・VC コンソールの SETTING_SPECS・言語ファイルと突き合わせる。"""
    tab = read_settings_table(root)
    if tab is None:
        NOTES.append('vc_settings.py がまだ無い (表の照合は飛ばした)')
        return 0
    jtree = read_tree(os.path.join(root, 'OVR_VC', '_joystick.py'))
    jconsts = module_consts(jtree)
    # (0.1.74) [CONFIG] の変数は vc_config.py にある (あれば)。無ければ従来どおり _joystick.py の直下。
    cpath = os.path.join(root, 'OVR_VC', 'vc_config.py')
    ctree = read_tree(cpath) if os.path.exists(cpath) else jtree
    cname_file = 'vc_config.py' if ctree is not jtree else '_joystick.py'
    cconsts = module_consts(ctree)
    top_names = set()                                 # [CONFIG] の変数の置き場所の直下で代入している名前
    for node in ctree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    top_names.add(t.id)
    code = {}                                         # key -> (where, var, kind, lo, hi, choices)
    live = set(jconsts.get('STARTUP_LIVE_KEYS', ()))
    for key, var, kind, lo, hi in table(jtree, 'STARTUP_SETTINGS', jconsts):
        code[key] = ('startup_live' if key in live else 'startup', var, kind, lo, hi, None)
    for key, var, kind, lo, hi, ch in table(jtree, 'DRIVE_ASSIST_SETTINGS', jconsts):
        code[key] = ('drive', var, kind, lo, hi, ch)
    for key in (jconsts.get('ENGINE_SETTINGS') or {}):
        code[key] = ('engine', None, 'bool', None, None, None)
    for key in sorted(set(code) | set(gui)):
        if key not in tab:
            problem('vc_settings.py: 表にキー %s が無い (本体 / GUI にはある)' % key)
    for key in sorted(tab):
        if key not in code and key not in gui:
            problem('vc_settings.py: 表のキー %s が本体にも GUI にも無い' % key)
    for key, row in sorted(tab.items()):
        _k, var, kind, default, lo, hi, choices, step, where = row
        g = gui.get(key)
        if g is not None:
            for name, tv, gv in (('種類', kind, g['kind']), ('既定値', default, g['default']), ('選べる値', choices, g['choices']),
                                 ('刻み', step, g['step'])):
                if tv != gv and not (isinstance(tv, (int, float)) and isinstance(gv, (int, float)) and same_num(tv, gv)):
                    problem('%s: 表と GUI の %s が違う (表 %r / GUI %r)' % (key, name, tv, gv))
            if not same_num(lo, g['lo']) or not same_num(hi, g['hi']):
                problem('%s: 表と GUI の範囲が違う (表 %s〜%s / GUI %s〜%s)' % (key, lo, hi, g['lo'], g['hi']))
        if var is not None and var not in top_names:
            problem('%s: 表の var %s が %s の直下に無い ([CONFIG] の変数名が違う)' % (key, var, cname_file))
        if where in ('startup', 'startup_live', 'drive') and var is None:
            problem('%s: where = %s なのに var が無い' % (key, where))
        if key == 'view.double_key' and isinstance(jconsts.get('KEY_SCANCODES'), dict):
            if list(choices or []) != sorted(jconsts['KEY_SCANCODES'].keys()):
                problem('%s: 表の選べる値が KEY_SCANCODES のキーの並びと違う' % key)
        c = code.get(key)
        if c is not None:
            cw, cvar, ckind, clo, chi, cch = c
            if cw != where:
                problem('%s: 表の where が違う (表 %s / 本体 %s)' % (key, where, cw))
            if cvar is not None and cvar != var:
                problem('%s: 表の var が違う (表 %s / 本体 %s)' % (key, var, cvar))
            if ckind in ('float', 'int', 'float_or_none') and (not same_num(lo, clo) or not same_num(hi, chi)):
                problem('%s: 表と本体の範囲が違う (表 %s〜%s / 本体 %s〜%s)' % (key, lo, hi, clo, chi))
            if cch is not None and choices is not None and list(cch) != list(choices):
                problem('%s: 表と本体の選べる値が違う' % key)
        elif code and where not in ('profile',):
            problem('%s: 本体の表に無いのに where = %s' % (key, where))
        if var is not None and var in cconsts and kind != 'text' and not isinstance(cconsts[var], (tuple, list)):
            d = cconsts[var]
            ok = (d == default) if (isinstance(d, bool) or isinstance(default, bool) or d is None or default is None) else same_num(d, default)
            if not ok:
                problem('%s: 表の既定値が [CONFIG] %s の初期値と違う (表 %r / 本体 %r)' % (key, var, default, d))
        elif var is not None and var not in cconsts:
            NOTES.append('%s: 表の var %s は %s の直下のリテラルでない (照合しない)' % (key, var, cname_file))
    ldir = os.path.join(root, 'OVR_VC', 'lang')
    for name in ('vc_japanese.json', 'vc_english.json'):
        with open(os.path.join(ldir, name), 'rb') as f:
            st = json.loads(f.read().decode('utf-8'))['strings']
        for key in sorted(tab):
            for part in ('title', 'help'):
                if 'setting.%s.%s' % (key, part) not in st:
                    problem('言語 %s: setting.%s.%s が無い (表のキー)' % (name, key, part))
    return len(tab)



def holes(s):
    return sorted(re.findall(r'\{[A-Za-z0-9_.]*(?::[^{}\s"]*)?\}', s))


def check_lang(root):
    ldir = os.path.join(root, 'OVR_VC', 'lang')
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
    # (0.1.80) VC コンソールのログの色分けは、行の中の Warning / Error / 警告 / エラー で決まる (vc_gui)。訳した後も印が残っているか、
    # HUD に出す文字 (id が 'hud.' で始まるもの) は HUD のフォントにある字 (ASCII) だけか。
    for k in sorted(set(ja) & set(en)):
        for mark in (('Warning', 'Error') if k.startswith('log.') else ()):
            if (mark in ja[k]) != (mark in en[k]):
                problem('言語: %s の %s の印が日本語と英語でそろっていない (ログの色分けが効かなくなる)' % (k, mark))
        if k.startswith('hud.'):
            for name, st in (('日本語', ja), ('英語', en)):
                if any(ord(c) > 126 for c in st[k]):
                    problem('言語: HUD 用の %s (%s) に HUD のフォントにない字がある' % (k, name))


    # (0.1.82) デバッグコマンドの表 (vc_settings.DEBUG_COMMANDS): 説明の言語 id と、本体の debug_command の分岐が揃っているか。
    try:
        stree = read_tree(os.path.join(root, 'OVR_VC', 'vc_settings.py'))
        dcmds = None
        for node in stree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'DEBUG_COMMANDS':
                dcmds = [(e.elts[0].value, e.elts[1].value) for e in node.value.elts]
        if dcmds is None:
            problem('デバッグ: vc_settings.py に DEBUG_COMMANDS の表が見つからない')
        else:
            jsrc = open(os.path.join(root, 'OVR_VC', '_joystick.py'), 'rb').read().decode('utf-8')
            body = jsrc[jsrc.index('def debug_command'):jsrc.index('def vc_quit')]
            # (0.1.85) HUD に関わる命令は vc_hud.py の HUD_DEBUG_COMMANDS (辞書) に移した。そのキーも「分岐がある名前」に数える
            hud_keys = set()
            for hn in read_tree(os.path.join(root, 'OVR_VC', 'vc_hud.py')).body:
                if isinstance(hn, ast.Assign) and getattr(hn.targets[0], 'id', '') == 'HUD_DEBUG_COMMANDS' and isinstance(hn.value, ast.Dict):
                    hud_keys = set(k.value for k in hn.value.keys if isinstance(k, ast.Constant))
            if not hud_keys:
                problem('デバッグ: vc_hud.py に HUD_DEBUG_COMMANDS の辞書が見つからない')
            # (0.1.93) HUD の辞書と debug_command の分岐で、同じ名前を二重に持たない (どちらが効くか分からなくなるため)
            for hk in sorted(hud_keys):
                if ("== '%s'" % hk) in body or ("'%s'," % hk) in body.split('def ')[0]:
                    problem('デバッグ: %s が HUD の辞書と debug_command の両方にある' % hk)
            names = [n for n, _ in dcmds]
            if len(set(names)) != len(names):
                problem('デバッグ: DEBUG_COMMANDS に同じ名前が 2 回ある')
            # (0.1.86) 区分と debug.enabled: 区分は 3 種類だけ。入口 (debug_command・キー・パネル・VC コンソール) と HUD のデバッグ段が debug_allowed / debug_enabled を通っているか
            kinds = dict((e.elts[0].value, e.elts[2].value) for e in [x for x in stree.body if isinstance(x, ast.Assign) and getattr(x.targets[0], 'id', '') == 'DEBUG_COMMANDS'][0].value.elts)
            for n, k in sorted(kinds.items()):
                if k not in ('user', 'input', 'investigate'):
                    problem('デバッグ: %s の区分 %r は user / input / investigate のどれでもない' % (n, k))
            for need in ('version', 'pivot_calibration', 'button_log', 'hud_reboot', 'hud_position_reset'):
                if kinds.get(need) != 'user':
                    problem('デバッグ: %s は利用者が普段使うので区分 user のはず (debug.enabled が false でも使えるように)' % need)
            for fn, needle, why in (('_joystick.py', 'vc_settings.debug_allowed(name)', 'debug_command の入口'),
                                    ('_joystick.py', 'vc_settings.debug_allowed(cmd)', 'キーの入口'),
                                    ('_joystick.py', 'vc_settings.debug_enabled() and', 'HUD のデバッグ段'),
                                    ('vc_panel.py', 'debug_allowed', 'コンフィグの DEBUG の項目')):
                if needle not in open(os.path.join(root, 'OVR_VC', fn), 'rb').read().decode('utf-8'):
                    problem('デバッグ: %s に %s の debug.enabled の判定 (%s) が無い' % (fn, why, needle))
            if 'debug_allowed(n)' not in open(os.path.join(root, 'OVR_VC', 'vc_settings.py'), 'rb').read().decode('utf-8'):
                problem('デバッグ: VC コンソールのボタン (debug_console_names) が debug_allowed を通っていない')
            # (0.1.89) debug.* は users/vc_user.json だけ。同梱の見本プロファイルに書かれていたら止める
            import glob as _glob
            for pf in _glob.glob(os.path.join(root, 'OVR_VC', 'profiles', '*.json')):
                if '"debug.' in open(pf, 'rb').read().decode('utf-8'):
                    problem('デバッグ: 同梱のプロファイル %s に debug.* がある (vc_user.json だけに置く)' % os.path.basename(pf))
            for n, gui in dcmds:
                for lid in (['debug.' + n] + (['gui.debug.' + n] if gui else [])):
                    if lid not in ja or lid not in en:
                        problem('デバッグ: 言語ファイルに %s が無い' % lid)
                if ("'%s'" % n) not in body and n not in hud_keys:
                    problem('デバッグ: コマンド %s の分岐が Joystick.debug_command に無い' % n)
            import re as _re
            handled = set(_re.findall(r"'(\w+)'", ' '.join(_re.findall(r"name (?:==|in) [^:]+:", body))))
            handled |= hud_keys
            for n in sorted(handled - set(names)):
                problem('デバッグ: Joystick.debug_command が扱う %s が DEBUG_COMMANDS の表に無い' % n)
            for k in sorted(ja):
                if k.startswith('debug.') and k[6:] not in names:
                    problem('デバッグ: 言語ファイルの %s が表にない名前' % k)
    except Exception as e:
        problem('デバッグ: 表の確認に失敗 (%s)' % e)

    used = set()
    for fname in ('vc_gui.py', 'vc_lang.py', '_joystick.py', 'vc_config.py', 'vc_inout.py', 'vc_panel.py', 'vc_hud.py', 'vc_hud_parts.py', 'vc_log.py', 'vc_settings.py', 'VC_joystick.py'):
        path = os.path.join(root, 'OVR_VC', fname)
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
    n = check_table(root, gui)
    check_lang(root)
    print('GUI の設定 %d 個を本体の表と突き合わせました' % len(gui))
    if n:
        print('vc_settings.py の表 %d 行を本体・GUI・言語ファイルと突き合わせました' % n)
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
