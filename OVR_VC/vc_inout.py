# -*- coding: utf-8 -*-
"""
OVR_VC/vc_inout.py ― 入力 → 割り当て → vJoy へ出す道 (InputLayer / TriggerState / パネルの状態 / プロファイルの読み込み / InputBus / KeyboardOut / VirtualDPad)

(0.1.76) _joystick.py から動かした (中身は変えていない。軸の名前を引く globals()[...] だけ vjoy_axis_id に替えた)。
道すじ: VR コントローラーの生のボタン (RAW_BUTTON_NAMES) → InputLayer (割り当て = プロファイルの bindings、トリガーは TriggerState) → 命令
  → InputBus (vJoy への書き込みを 1 か所にまとめる。同じ値は書かない) / KeyboardOut (キー出力) / VirtualDPad (十字キー)。
  パネルの定義と状態 (PanelState)、プロファイルの読み込み (load_input_profile) もここ。スティックやスロットルの値を軸に書く所は Joystick (_joystick.py) に残る。
import の向き: この道は _joystick.py を読まない (vc_config / vc_hud_parts / vc_usersettings だけ)。HUD (vc_hud*) がこの道を読む形は作らない。
"""
import json
import math
import os
import time
from collections import deque

import openvr

from OVR_VC import vc_config as C
from OVR_VC import vc_paths
from OVR_VC import vc_settings
from OVR_VC.pyvjoy import vjoydevice
from OVR_VC.vc_hud_parts import _DPAD_DIR_NAMES, hud_indicator_defs
from OVR_VC.vc_usersettings import load_user_settings

def vjoy_axis_id(name):
    """(0.1.76) 'HID_USAGE_X' のような軸の名前を、vJoy の軸の番号にする。以前は _joystick.py の globals()[名前] で引いていたが、
    入力の道を別のファイルに分けると見えなくなるので、vjoydevice から引く。HID_USAGE_ で始まらない名前・無い名前は KeyError
    (呼ぶ側の try で警告になる。プロファイルの書き違いで落ちない)。"""
    name = str(name)
    if not name.startswith('HID_USAGE_') or not hasattr(vjoydevice, name):
        raise KeyError(name)
    return getattr(vjoydevice, name)



# ==============================================================================
# 仮想レバー（Virtual D-Pad）抽象化レイヤー
# ==============================================================================
class VirtualDPad:
    def __init__(self):
        self.enter_deadzone = 0.60
        self.exit_deadzone = 0.45
        self.disable_diagonal = False

        self.current_dir = 5
        self.last_dir = 5
        self.is_new_press = False

        self.pos_history = deque(maxlen=3)

        # Q29-3 調査用: 判定の中身 (動きは変えない。読むだけ)
        self.dbg_dist = 0.0          # 3 回平均の距離
        self.dbg_angle = 0.0         # 3 回平均の角度 [度] (atan2(y, x))
        self.dbg_threshold = self.enter_deadzone
        self.dbg_changes = 0         # 方向が変わった回数 (中立も1つの方向として数える)
        self.dbg_change_time = time.time()

    def _get_sector(self, angle_deg):
        if -22.5 <= angle_deg < 22.5:
            return 6
        elif 22.5 <= angle_deg < 67.5:
            return 9
        elif 67.5 <= angle_deg < 112.5:
            return 8
        elif 112.5 <= angle_deg < 157.5:
            return 7
        elif angle_deg >= 157.5 or angle_deg < -157.5:
            return 4
        elif -157.5 <= angle_deg < -112.5:
            return 1
        elif -112.5 <= angle_deg < -67.5:
            return 2
        elif -67.5 <= angle_deg < -22.5:
            return 3
        return 5

    def update(self, rx, ry):
        self.pos_history.append((rx, ry))
        avg_rx = sum(p[0] for p in self.pos_history) / len(self.pos_history)
        avg_ry = sum(p[1] for p in self.pos_history) / len(self.pos_history)

        distance = math.sqrt(avg_rx * avg_rx + avg_ry * avg_ry)
        self.dbg_dist = distance
        self.dbg_angle = math.degrees(math.atan2(avg_ry, avg_rx))
        self.dbg_threshold = self.enter_deadzone if self.current_dir == 5 else self.exit_deadzone

        if self.current_dir == 5:
            target_dir = 5 if distance < self.enter_deadzone else self._get_sector(math.degrees(math.atan2(avg_ry, avg_rx)))
        else:
            target_dir = 5 if distance < self.exit_deadzone else self._get_sector(math.degrees(math.atan2(avg_ry, avg_rx)))

        if self.disable_diagonal and target_dir in (7, 9, 1, 3):
            target_dir = 5

        self.is_new_press = (target_dir != 5) and (self.current_dir == 5)
        if target_dir != self.current_dir:
            now = time.time()
            self.dbg_changes += 1
            if C.DPAD_DEBUG_LOG:
                print("[DPAD] {} -> {}  R {:.2f} A {:+.1f} TH {:.2f} {}ms".format(
                    _DPAD_DIR_NAMES.get(self.current_dir, '?'), _DPAD_DIR_NAMES.get(target_dir, '?'),
                    distance, self.dbg_angle, self.dbg_threshold, int((now - self.dbg_change_time) * 1000)))
            self.dbg_change_time = now
        self.last_dir = self.current_dir
        self.current_dir = target_dir
        return self.current_dir


# ==============================================================================
# 入力の仮想化の層 (段階 1): 出力のバス InputBus  (0.1.19)
# ==============================================================================


class InputBus(object):
    """vJoy への出力のバス。VJoyDevice と同じ set_button / set_axis / set_cont_pov を持つ (上の説明を参照)。"""
    DEFAULT_SOURCE = 'main'

    def __init__(self, device, refresh_sec=None):
        self._dev = device
        self.buttons = {}        # ボタン番号 -> OR 済みのオン / オフ (HUD の 'vbtn:番号' が読む)
        self._btn_src = {}       # ボタン番号 -> {経路の名前: 押しているか}
        self._btn_sent = {}      # ボタン番号 -> vJoy に最後に書いた値
        self.axes = {}           # 軸 (HID_USAGE_*) -> 今の値 (0x0000〜0x8000)
        self._axis_sent = {}     # 軸 -> vJoy に最後に書いた値
        self.povs = {}           # POV 番号 -> 今の値 (-1 = 中立、0〜35999)
        self._pov_sent = {}      # POV 番号 -> vJoy に最後に書いた値
        self.refresh_sec = float(C.INPUT_BUS_REFRESH_SEC if refresh_sec is None else refresh_sec)
        self._last_refresh = time.time()
        self.n_calls = 0         # set_* が呼ばれた回数 (bus_status 用)
        self.n_writes = 0        # 実際に vJoy へ書いた回数 (bus_status 用)
        self.n_fail = 0          # vJoy への書き込みが失敗した回数 (例外 / POV は戻り値 0)。bus_status 用
        self.last_fail = ''      # 最後の失敗の中身

    def __getattr__(self, name):
        # ここに無い属性 (rID, _sdk, reset など) は元の VJoyDevice へ渡す。
        if name == '_dev':
            raise AttributeError(name)
        return getattr(self._dev, name)

    # --- ボタン ---
    def set_button(self, b_id, value, source=None):
        """経路 source のボタン b_id を押す / 離す。OR した結果が変わったときだけ vJoy に書く。"""
        self.n_calls += 1
        if source is None:
            source = self.DEFAULT_SOURCE
        srcs = self._btn_src.get(b_id)
        if srcs is None:
            srcs = {}
            self._btn_src[b_id] = srcs
        srcs[source] = bool(value)
        merged = False
        for v in srcs.values():
            if v:
                merged = True
                break
        self.buttons[b_id] = merged
        if C.INPUT_BUS_SKIP_SAME and self._btn_sent.get(b_id) is merged:
            return True
        try:
            r = self._dev.set_button(b_id, merged)
        except Exception as e:
            self._note_fail('button {} = {}: {!r}'.format(b_id, merged, e))
            raise
        self._btn_sent[b_id] = merged
        self.n_writes += 1
        return r

    def release_source(self, source):
        """経路 source が押しているボタンを全部離す (経路を止めるとき用)。"""
        for b_id in list(self._btn_src.keys()):
            if self._btn_src[b_id].get(source):
                self.set_button(b_id, False, source)

    def button_sources(self, b_id):
        """ボタン b_id を今押している経路の名前の一覧 (調べる用)。"""
        return sorted(k for k, v in self._btn_src.get(b_id, {}).items() if v)

    # --- 軸 ---
    def set_axis(self, axis_id, value):
        """軸に値を出す。値が変わったときだけ vJoy に書く。"""
        self.n_calls += 1
        self.axes[axis_id] = value
        if C.INPUT_BUS_SKIP_SAME and self._axis_sent.get(axis_id) == value:
            return True
        try:
            r = self._dev.set_axis(axis_id, value)
        except Exception as e:
            self._note_fail('axis {:#x} = {}: {!r}'.format(axis_id, value, e))
            raise
        self._axis_sent[axis_id] = value
        self.n_writes += 1
        return r

    # --- POV (連続) ---
    def _write_pov(self, value, pov_id):
        # 0.1.18 までの Joystick._set_pov と同じ順で探す。どちらも無ければ何もしない。
        dev = self._dev
        if hasattr(dev, 'set_cont_pov'):
            return dev.set_cont_pov(value, pov_id)
        if hasattr(dev, '_sdk') and hasattr(dev._sdk, 'SetContPov'):
            return dev._sdk.SetContPov(int(value), dev.rID, int(pov_id))
        return None

    def set_cont_pov(self, value, pov_id=1):
        """連続 POV に値を出す (-1 = 中立)。値が変わったときだけ vJoy に書く。"""
        self.n_calls += 1
        self.povs[pov_id] = value
        if C.INPUT_BUS_SKIP_SAME and self._pov_sent.get(pov_id) == value:
            return True
        r = self._write_pov(value, pov_id)
        if r == 0 or r is False:
            # SetContPov は失敗しても例外を出さず 0 を返す。覚えずに、次の呼び出しでもう一度書く
            self._note_fail('pov {} = {}: 戻り値 {!r}'.format(pov_id, value, r))
            return r
        self._pov_sent[pov_id] = value
        self.n_writes += 1
        return r

    # --- 毎フレーム ---
    def tick(self, now=None):
        """Joystick.update() が毎フレーム呼ぶ。refresh_sec ごとに今の値を全部書き直す。"""
        if self.refresh_sec <= 0:
            return False
        if now is None:
            now = time.time()
        if now - self._last_refresh < self.refresh_sec:
            return False
        self._last_refresh = now
        self.refresh()
        return True

    def refresh(self):
        """今の値を全部 vJoy に書き直す (値は変えない)。"""
        for b_id, v in list(self._btn_sent.items()):
            self._dev.set_button(b_id, v)
        for axis_id, v in list(self._axis_sent.items()):
            self._dev.set_axis(axis_id, v)
        for pov_id, v in list(self._pov_sent.items()):
            self._write_pov(v, pov_id)

    def _note_fail(self, text):
        self.n_fail += 1
        self.last_fail = text

    def status_lines(self):
        """今の状態を文字の行にする (コマンド 'bus_status')。"""
        on = []
        for b_id in sorted(self.buttons.keys()):
            if self.buttons[b_id]:
                on.append("{}({})".format(b_id, '+'.join(self.button_sources(b_id))))
        lines = []
        lines.append("[Bus] 押下中のボタン (経路): {}".format(' '.join(on) if on else 'なし'))
        lines.append("[Bus] 軸: {}".format(' '.join(
            "{:#x}={}".format(a, self.axes[a]) for a in sorted(self.axes.keys())) or 'なし'))
        lines.append("[Bus] POV: {}".format(' '.join(
            "{}={}".format(p, self.povs[p]) for p in sorted(self.povs.keys())) or 'なし'))
        lines.append("[Bus] 呼び出し {} 回のうち vJoy へ書いたのは {} 回 (知っているボタン {} 個)".format(
            self.n_calls, self.n_writes, len(self.buttons)))
        lines.append("[Bus] 同じ値を省く: {} / 書き込みの失敗: {} 回{}".format(
            'する' if C.INPUT_BUS_SKIP_SAME else 'しない (毎回書く)', self.n_fail,
            (' (最後: ' + self.last_fail + ')') if self.last_fail else ''))
        return lines


# ==============================================================================
# 入力の仮想化の層 (段階 2a): 生の入力 → 名前つきの入力 → 割り当て → 命令 → バス  (0.1.21)
# ==============================================================================

RAW_BUTTON_NAMES = [                       # SteamVR のボタン番号 → 名前つきの入力の名前 (手の名前の後ろ)
    (openvr.k_EButton_ApplicationMenu, 'menu'),
    (openvr.k_EButton_Grip, 'grip'),
    (openvr.k_EButton_SteamVR_Touchpad, 'stick_click'),
    (openvr.k_EButton_SteamVR_Trigger, 'trigger'),
    (openvr.k_EButton_A, 'a'),
]


TRIGGER_BUTTON_BINDINGS = {                # (0.1.24) トリガーのボタンの割り当て。TRIGGER_BUTTON_FROM で選ぶ
    'analog': [                            #   アナログの値の引き切り (TriggerState のロックを通る。段階 4 からの既定)
        ('left.trigger_full', 'vjoy_button', {'button': 1, 'press_needs': 'trigger_press_button'}),
        ('right.trigger_full', 'vjoy_button', {'button': 9, 'press_needs': 'trigger_press_button'}),
    ],
    'steamvr': [                           #   SteamVR の「押した」イベント (0.1.23 まで。押したと見なす深さは SteamVR が決める)
        ('left.trigger', 'vjoy_button', {'button': 1, 'press_needs': 'trigger_press_button'}),
        ('right.trigger', 'vjoy_button', {'button': 9, 'press_needs': 'trigger_press_button'}),
    ],
}


def default_input_bindings(button_from=None):
    """(0.1.24) 既定の割り当て = DEFAULT_INPUT_BINDINGS + トリガーのボタン (button_from、None なら TRIGGER_BUTTON_FROM)。"""
    want = C.TRIGGER_BUTTON_FROM if button_from is None else button_from
    key = want if want in TRIGGER_BUTTON_BINDINGS else 'analog'
    if key != want:
        print("[Input] Warning: トリガーのボタンの出し方 {!r} は知らない値です。'analog' にします".format(want))
    return list(TRIGGER_BUTTON_BINDINGS[key]) + list(C.DEFAULT_INPUT_BINDINGS)


# ■ プロファイル JSON (0.1.25、段階 5)
#   外側の形は非公開の作業メモ「01 の 3.3」で決めたもの (format / format_version / profile / settings / panels)。
#   入力の割り当ては一番外側の "input" に置く (3.3 にまだ無いキー。パネルの項目の中身と一緒に決め直す予定)。
#   {
#     "format": "vc-profile", "format_version": 1,
#     "profile": {"id": "default", "name": "既定", "note": ""},
#     "settings": {"input.trigger_half": 0.25, "input.trigger_full": 0.90, "input.trigger_release": 0.10,
#                  "input.trigger_button_from": "analog"},
#     "input": {
#       "base": "none",            ← "none" = 下の bindings だけ / "default" = コードの既定の割り当ての後ろに bindings を足す
#       "bindings": [ {"input": "right.trigger_full", "command": "vjoy_button", "args": {"button": 9}}, ... ]
#     }
#   }
#   - settings のキーは 04 の設定名 (input.trigger_half など)。書かないキーはコードの [CONFIG] の値になる。
#   - 知らない format / format_version、壊れた JSON は読まない (コードの既定で動く)。知らない命令・入力の名前は警告して、その行だけ使わない / そのまま使う。
#   - 割り当ての順 = 呼ぶ順。同じ入力に何行書いてもよい。
#   - (0.1.38) "input": {"unbind": ["left.trigger_value", ...]} = その入力の割り当てを全部外す (既定の割り当ても)。
#     入力そのものは名前つきの入力として残る (仮想化したまま、ゲームへの元の出力だけを止める)。
INPUT_PROFILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'profiles')   # コード同梱の見本のプロファイルの置き場所 (読むだけ)。(0.1.70) 自分のプロファイルは users/Panel/ (vc_paths.py)、同じ名前は users/Panel/ が勝つ


def startup_profile_file():
    """(0.1.47) 起動時に読むプロファイルのファイル名 (前回のものを引き継ぐ)。"""
    if C.INPUT_PROFILE_CONTINUE_LAST:
        try:
            last = load_user_settings(None).get('profile.last')
            if last and vc_paths.profile_path(str(last)):
                print("[Input] 前回のプロファイル {} を読みます (users/vc_user.json の profile.last)".format(last))
                return os.path.basename(str(last))
        except Exception as e:
            print("[Input] Warning: 前回のプロファイルを調べられません: {}".format(e))
    return C.INPUT_PROFILE_FILE


def load_input_profile(path):
    """(0.1.25) プロファイルの JSON を読み、InputLayer に渡す形 {'name', 'bindings', 'settings', 'path'} にする。
    読めない・形が違うときは理由を print して None を返す (呼ぶ側はコードの既定で続ける)。"""
    if not path:
        return None
    if not os.path.isabs(path):
        path = vc_paths.profile_path(path) or os.path.join(INPUT_PROFILE_DIR, path)   # (0.1.70) users/Panel/ → 見本
    if not os.path.exists(path):
        print("[Input] プロファイルがありません: {}。コードの既定の割り当てで動きます".format(path))
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print("[Input] Warning: プロファイルを読めません (JSON が壊れている?): {}: {}".format(path, e))
        return None
    if not isinstance(data, dict) or data.get('format') != 'vc-profile' or data.get('format_version') != 1:
        print("[Input] Warning: 知らない形のプロファイルなので読みません (format = 'vc-profile'、format_version = 1 だけ読む): {}".format(path))
        return None
    prof = data.get('profile') or {}
    name = prof.get('name') or prof.get('id') or os.path.basename(path)
    settings = data.get('settings') or {}
    inp = data.get('input') or {}
    base = inp.get('base', 'default')
    bindings = []
    if base == 'default':
        bindings = default_input_bindings(settings.get('input.trigger_button_from'))
    elif base != 'none':
        print("[Input] Warning: input.base = {!r} は知らない値です。'default' として読みます".format(base))
        bindings = default_input_bindings(settings.get('input.trigger_button_from'))
    unbind = inp.get('unbind') or []                     # 0.1.38
    if unbind:                                           # 0.1.46: 外すのは既定の割り当てだけ (下で足すプロファイルの行は外さない)
        drop = set(input_alias(str(n)) for n in unbind)
        before = len(bindings)
        bindings = [b for b in bindings if b[0] not in drop]
        print("[Input] {}: input.unbind で既定の割り当てを {} 行外しました ({})".format(
            os.path.basename(path), before - len(bindings), ', '.join(sorted(drop))))
    for i, row in enumerate(inp.get('bindings') or []):
        try:
            bindings.append((input_alias(str(row['input'])), str(row['command']), dict(row.get('args') or {})))
        except Exception as e:
            print("[Input] Warning: {} の input.bindings の {} 行目を読めません: {}".format(os.path.basename(path), i + 1, e))
    base_settings = dict(settings)
    over = load_user_settings(path)                       # 0.1.43: コンフィグメニューで変えた値 (users/Config/<名前>.json)
    if over:
        settings = dict(settings)
        settings.update(over)
        print("[Config] {}: users/ に保存した設定を {} 個重ねました ({})".format(
            os.path.basename(path), len(over), ', '.join(sorted(over.keys()))))
    return {'name': name, 'bindings': bindings, 'settings': settings, 'path': path, 'settings_base': base_settings,
            'id': str(prof.get('id') or os.path.basename(path)),
            'panels': read_panel_definitions(data.get('panels'))}   # 0.1.29


def input_alias(name):
    """(0.1.45) 入力の別名を中の名前にする (知らない名前はそのまま)。"""
    return C.INPUT_ALIASES.get(name, name)


def list_input_profiles():
    """(0.1.25) INPUT_PROFILE_DIR の中の *.json を名前順に返す (N キーの切り替え用)。"""
    try:
        return vc_paths.profile_names()
    except Exception:
        return []

# ==============================================================================
# パネルの定義の読み込みと今の階層 PanelState  (0.1.29、段階 1: 画面にはまだ出さない)
# ==============================================================================
# ■ 決まり (正本は非公開の作業メモの「01 の 3.1〜3.3」。ここはそれをコードにしたもの)
#   - プロファイルの "panels": {"left_game": {"root", "folders"}, "right_game": {"items"}}。どちらも無くてもよい。
#   - スロットのキーは文字列 "1"〜"8"。"0" は中央 (何もしない) なので、書かれていたら警告して捨てる。
#   - 下の階層 (ルート以外のフォルダ) の "1" は「戻る」の予約。書かれていたら警告して捨てる。
#     (0.1.35) ゲームパネルの "8" は普通の項目。「8 = 次へ」の自動の階層はメニューパネルだけの決まり (01 の 3.2、段階 3)。
#   - (0.1.35) 項目の数 n = 書いた項目の数 (下の階層は「戻る」の 1 を足す)。360/n の扇形の 1〜n 番が選べる (Q19)。
#     n より大きい番号は届かないので警告する。1〜n の中で書いていない番号は「エラーの NONE」(選べない、01 の 3.1)。
#   - (0.1.35) 項目の "type": "NONE" = 選べない / "REST" = 選べるが何もしない (Q25)。書かなければ普通の項目。
#   - (0.1.35) 項目の "block_a": true = その項目を選んでいる間、そのパネルの側の A ボタンをゲームへ出さない (Q31、GEAR など)。
#   - 右パネルには階層が無い。フォルダを書いたら警告して捨て、項目は "items" の 1 つの表だけ。
#   - "folder" は、そのスロットを実行したときに入るフォルダの名前。無い名前・循環は警告して、その行を捨てる。
#   - PanelState が持つのは、今いる階層の道 (stack) と選んでいるスロット (selected) だけ。
#     プロファイルを切り替えると InputLayer ごと作り直すので、階層はルートから始まる (3.3)。
PANEL_SLOTS = ('1', '2', '3', '4', '5', '6', '7', '8')
PANEL_BACK_SLOT = '1'     # 下の階層で「戻る」


def _check_panel_folders(root, folders):
    """(0.1.29) ルートから届く 'folder' を調べる。指す先が無い行、フォルダの循環は警告して捨てる。ルートが無ければ空で作る。"""
    if root not in folders:
        folders[root] = {}

    def visit(name, path):
        for slot in list(folders.get(name, {}).keys()):
            target = folders[name][slot].get('folder')
            if target is None:
                continue
            target = str(target)
            if target not in folders:
                print("[Panel] Warning: フォルダ '{}' の '{}' が指す '{}' がありません。この行は捨てます".format(name, slot, target))
                del folders[name][slot]
            elif target in path:
                print("[Panel] Warning: フォルダ '{}' の '{}' が循環しています ('{}')。この行は捨てます".format(name, slot, target))
                del folders[name][slot]
            else:
                visit(target, path + [target])

    visit(root, [root])


def _read_panel_side(side, is_left):
    """(0.1.29) 左 (folders あり) か右 (items だけ) の一方を読み、{'root', 'folders'} にする。形が違えば None。"""
    if not isinstance(side, dict):
        print("[Panel] Warning: パネルの中身は {} の形で書いてください。このパネルは無しで続けます")
        return None
    if is_left:
        root = str(side.get('root', 'main'))
        raw_folders = side.get('folders') or {}
    else:
        root = 'main'
        if 'folders' in side:
            print("[Panel] Warning: right_game にフォルダは書けません。'folders' を捨てます")
        raw_folders = {root: side.get('items') or {}}
    if not isinstance(raw_folders, dict):
        print("[Panel] Warning: folders は {フォルダ名: {スロット: 項目}} の形で書いてください。このパネルは無しで続けます")
        return None
    folders = {}
    for fname, table in raw_folders.items():
        fname = str(fname)
        if not isinstance(table, dict):
            print("[Panel] Warning: フォルダ '{}' は {{スロット: 項目}} の形で書いてください。このフォルダは捨てます".format(fname))
            continue
        rows = {}
        for slot, row in table.items():
            slot = str(slot)
            if slot not in PANEL_SLOTS:
                print("[Panel] Warning: フォルダ '{}' のスロット '{}' は使えません (1〜8 だけ)。捨てます".format(fname, slot))
                continue
            if fname != root and slot == PANEL_BACK_SLOT:
                print("[Panel] Warning: 下の階層の '1' は「戻る」の予約なので書けません (フォルダ '{}')。捨てます".format(fname))
                continue
            if not isinstance(row, dict):
                print("[Panel] Warning: フォルダ '{}' のスロット '{}' の項目は {{}} の形で書いてください。捨てます".format(fname, slot))
                continue
            if not is_left and 'folder' in row:
                print("[Panel] Warning: 右パネルの項目にフォルダは書けません (スロット '{}')。'folder' を捨てます".format(slot))
                row = dict((k, v) for k, v in row.items() if k != 'folder')
            rows[slot] = row
        n = len(rows) + (0 if fname == root else 1)
        for slot in sorted(rows.keys()):
            if int(slot) > n:
                print("[Panel] Warning: フォルダ '{}' の '{}' は届きません (項目は {} 個なので 1〜{} 番だけ選べる。空きは NONE で埋める)".format(
                    fname, slot, n, n))
        folders[fname] = rows
    _check_panel_folders(root, folders)
    latch = side.get('latch', True)                        # 0.1.43
    if not isinstance(latch, bool):
        print("[Panel] Warning: パネルの latch は true か false で書いてください (今の値 {!r})。true を使います".format(latch))
        latch = True
    return {'root': root, 'folders': folders, 'latch': latch}


def read_panel_definitions(raw):
    """(0.1.29) プロファイルの "panels" を読む。返り値 = {'left_game': 定義 か None, 'right_game': 定義 か None}。
    'panels' が無ければ None (パネル無しで続ける)。形が違えば警告して None。"""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        print("[Panel] Warning: panels は {'left_game': ..., 'right_game': ...} の形で書いてください。パネルは無しで続けます")
        return None
    left = _read_panel_side(raw['left_game'], True) if 'left_game' in raw else None
    right = _read_panel_side(raw['right_game'], False) if 'right_game' in raw else None
    return {'left_game': left, 'right_game': right}


class PanelState(object):
    engine_filter = True                # (0.1.62) ENGINE_OFF で項目を隠すパネルか (ゲームのパネル。コンフィグのパネルは False)
    ALLOW_ALL = [None]                  # (0.1.67) 関数を 1 つ入れる入れ物。True を返すと、エンジン停止中も全項目を見せて使える ('engine.off_allow_all')。Joystick が入れる
    ENGINE_OFF = False                  # (0.1.61) True = エンジンを止めている (Joystick.engine_set が入れる。コンフィグのパネルには効かない)
    """(0.1.29) 1 枚のパネルの今の階層 (stack) と選んでいるスロット (selected)。画面にはまだ出さない (段階 1)。
    execute() は選んでいるスロットを実行した結果を (動き, 中身) で返す:
      ('none', None)    何もしない (スロット 0、空き、選んでいない)
      ('item', 項目)    項目を実行する (中身は JSON の項目の dict)
      ('enter', 名前)   フォルダに入った (stack を進めた)
      ('back', None)    1 つ上の階層へ戻った (stack を戻した)
      ('rest', None)    REST (選べるが何もしない)
    """

    def __init__(self, side_name, defs):
        self.side_name = side_name
        self.root = defs['root']
        self.folders = defs['folders']
        self.stack = [self.root]        # 今いる階層の道 (先頭 = ルート)
        self.latch = bool(defs.get('latch', True))   # 0.1.43: False = スティックを中央に戻すと選びが消える (パネル全体の既定)
        self.latched = None             # 0.1.43: 最後に選んだ「残る」項目 (latch: false の項目から戻るときの行き先)
        self.selected = None            # 選んでいるスロット (文字列)、無ければ None

    def table(self):
        return self.folders.get(self.stack[-1], {})

    def slot_count(self):
        """(0.1.35) 今の階層の項目の数 (扇形の数 n) = 書いた項目の数。下の階層は「戻る」の 1 を足す (01 の Q19)。"""
        n = len(self.table()) + (1 if len(self.stack) > 1 else 0)
        return max(1, min(8, n))

    def slot_kind(self, slot):
        """(0.1.35) スロットの種類: 'back' / 'error_none' (書いていない) / 'none' / 'rest' / 'folder' / 'item'。"""
        if len(self.stack) > 1 and slot == PANEL_BACK_SLOT:
            return 'back'
        row = self.table().get(slot)
        if row is None:
            return 'error_none'
        t = str(row.get('type', '')).upper()
        if PanelState.ENGINE_OFF and self.engine_filter and not self._engine_visible(row) and not PanelState.allow_all():
            if t == 'NONE' or row.get('folder') is not None:
                return 'hidden'             # 0.1.61: エンジンを止めている間は見せない。ENGINE START を含まないフォルダと NONE は選べない (0.1.64: 実機で REST が残った)
            return 'dead'                   # 0.1.67 (本人 12-11): 項目 (REST も) は文字なしで選べるだけ。実行はしない (参考にしたワールドの仕様)
        if t == 'NONE':
            return 'none'
        if t == 'REST':
            return 'rest'
        return 'folder' if row.get('folder') is not None else 'item'

    @staticmethod
    def allow_all():
        """(0.1.67) 'engine.off_allow_all' が true か (本人 12-11: 止めている間も、許された項目以外のパネルを出して使えるオプション)。"""
        try:
            fn = PanelState.ALLOW_ALL[0]
            return bool(fn()) if fn is not None else False
        except Exception:
            return False

    def _engine_visible(self, row, seen=None):
        """(0.1.61) エンジンを止めている間に見せる項目か: ENGINE START、CONFIG、ENGINE START を (深くても) 含むフォルダ。"""
        if row.get('engine_off') is True:       # 0.1.67 (本人 12-11): 項目ごとに「エンジン停止中も表示して使う」(パネルタブのフォームの欄)
            return True
        if row.get('command') in ('engine_start', 'config', 'view'):   # VIEW (頭の向き) はコクピットと関係ないので使える (ユーザー 2026-12-06)
            return True
        name = row.get('folder')
        if name is None:
            return False
        seen = seen or set()
        if name in seen:
            return False
        seen.add(name)
        return any(isinstance(r, dict) and self._engine_visible(r, seen) for r in (self.folders.get(name) or {}).values())

    def selectable(self, slot):
        return self.slot_kind(slot) not in ('error_none', 'none', 'hidden')     # 'dead' (0.1.67) は選べる

    def select(self, slot):
        """スロットを選ぶ。'0' と知らないスロットは、選んでいない扱いにする。"""
        slot = str(slot)
        self.selected = slot if slot in PANEL_SLOTS else None
        return self.selected

    def execute(self):
        slot = self.selected
        if slot is None:
            return ('none', None)
        kind = self.slot_kind(slot)
        if kind == 'back':
            self.stack.pop()
            self.selected = None            # 0.1.33: 階層が変わったら選びを消す
            return ('back', None)
        if kind in ('error_none', 'none', 'dead'):
            return ('none', None)
        if kind == 'rest':
            return ('rest', None)
        row = self.table().get(slot)
        target = row.get('folder')
        if target is not None:
            self.stack.append(str(target))
            self.selected = None                # 0.1.33: 階層が変わったら選びを消す
            return ('enter', str(target))
        return ('item', row)


def build_panel_states(profile):
    """(0.1.29) プロファイルの panels から {'left_game': PanelState, 'right_game': PanelState} を作る。無ければ空の dict。"""
    defs = (profile or {}).get('panels') or {}
    out = {}
    if defs.get('left_game'):
        out['left_game'] = PanelState('left_game', defs['left_game'])
    if defs.get('right_game'):
        out['right_game'] = PanelState('right_game', defs['right_game'])
    if out:
        try:                                             # 0.1.46: パッドの印 (draw_panel_image が見る)
            side, gmap = read_panel_glyph_settings((profile or {}).get('settings'))
        except Exception as e:
            print("[Panel] Warning: パッドの印の設定を読めません: {}".format(e))
            side, gmap = 'off', {}
        for ps in out.values():
            ps.glyph_side, ps.glyph_map = side, gmap
    return out


PANEL_TILT_EXECS = ('centre', 'threshold')
PANEL_ITEM_COMMANDS = ('vjoy_button', 'brake', 'cruise', 'config', 'key', 'view', 'engine_start')   # (0.1.34) パネルの項目に書ける命令 (0.1.42: 'brake' と 'cruise' は DriveAssist。0.1.43: 'config' = コンフィグモードへ。0.1.47: 'key' = キーボード、'view' = 頭の向きを RX / RY へ)
# (0.1.73) エンジンの設定の既定は vc_settings.py の表から作る (where = engine の行)。0.1.72 までの手書きの説明は次のとおり:
#   ENGINE_SETTINGS = {                        # (0.1.61) プロファイルの settings のキー → 既定
#   'engine.start_off': False,
#   'engine.reboot_on_start': False,
#   'engine.off_pad': False,
#   'engine.off_allow_all': False,         # (0.1.67) True = 止めている間も、パネルの全項目を見せて使える (ENGINE START / CONFIG / VIEW 以外も)。
#   #   ゲームへの出力の停止 (軸・スロットル 0・クルーズ切り) は変えない。False = 今までの動き (許した項目だけ。ほかは文字なしで選べるだけ)
#   'engine.keep_window': True,            # (0.1.62) 止めている間も覗く窓のふち (縦線) は出す。窓は物理的にある物なので (本人 12-06)
#   'engine.boot_once': False,             # (0.1.65) True = 起動の流れ (HUD_BOOT_SEQUENCE) を出すのは、エンジンが動いている状態で
#   #   1 回目だけ。2 回目以降のエンジン始動では出さず、すぐいつもの HUD にする (本人 12-10)。
#   #   False = かけるたびに出す (0.1.62 から)。HUD REBOOT とプロファイルの読み込みの作り直しは別で、出す。
#   }
ENGINE_SETTINGS = dict((r[vc_settings.KEY], r[vc_settings.DEFAULT]) for r in vc_settings.SETTINGS if r[vc_settings.WHERE] == 'engine')
PANEL_ITEM_HUD_MARKS = ('mnvr', 'brake')  # (0.1.42) 項目の "hud" に書ける印 (そのボタンを押している間 'sig:<印>' が入る)


def assist_cfg(owner, key, default):
    """(0.1.54) owner (Joystick) の assist.cfg (プロファイルとコンフィグのメニューで変えた値) から key を読む。無ければ default。"""
    c = getattr(getattr(owner, 'assist', None), 'cfg', None) or {}
    return c.get(key, default)


def panel_slot_from_stick(x, y, n, deadzone=None):
    """(0.1.30) スティックの (x, y) (右 +、上 +) から選ぶスロット '1'〜'n' を返す。
    項目 1 が真上、時計回りに 360/n の扇形 (01 の Q19)。倒し量が deadzone 未満なら None (選びを変えない)。"""
    if deadzone is None:
        deadzone = C.PANEL_STICK_DEADZONE
    if n < 1 or math.hypot(x, y) < deadzone:
        return None
    sector = 360.0 / n
    ang = math.degrees(math.atan2(x, y)) % 360.0            # 真上 = 0、時計回り
    idx = int(((ang + sector / 2.0) % 360.0) // sector)      # 項目 1 の扇形を真上に中心づける
    return str(idx + 1)


# ==============================================================================
# 入力の仮想化の層 (段階 3): トリガーの状態機械 TriggerState  (0.1.23)
# ==============================================================================
TRIGGER_MODES = ('lock', 'both', 'switch')


class TriggerState(object):
    """1 本のトリガーの区間とロック (上の決まり)。update() を毎フレーム 1 回呼ぶ。"""

    def __init__(self):
        self.value = 0.0
        self.half_zone = False     # 半押しの区間にいるか (ヒステリシス込み)
        self.full_zone = False     # 引き切りの区間にいるか
        self.fired = None          # 今成り立っている操作: None / 'half' / 'full' (二段のときは引き切りを優先して 1 つ)
        self._half_since = None    # (0.1.28) 二段: 半押しの区間に入った時刻 (戻るまで)
        self._half_ok = False      # (0.1.28) 二段: この引きで半押しを出してよいと決まった
        self._half_skip = False    # (0.1.28) 二段: 待ちの間に引き切りに入ったので、この引きでは半押しを出さない
        self._tap_until = 0.0      # (0.1.28) 二段: 待ちの間に戻したときの短い半押しの終わりの時刻
        self.half_on = False       # (0.1.26) 半押しが成り立っているか
        self.full_on = False       # (0.1.26) 引き切りが成り立っているか (ロックありなら half_on と同時には立たない)
        self.n_fired = 0           # 操作が成り立った回数 (調べる用)

    def update(self, value, half_assigned, full_assigned, thresholds=None, mode='lock', now=None,
               half_delay=None, tap_hold=None):
        """value = トリガーの値 0〜1。half_assigned / full_assigned = その操作に割り当てがあるか。fired を返す。
        thresholds = (半押し, 引き切り, 解除)。None なら TRIGGER_HALF / TRIGGER_FULL / TRIGGER_RELEASE (0.1.25: プロファイルで変えられる)。
        mode = 'lock' / 'both' / 'switch' (0.1.28。上の説明)。now = 今の時刻 [秒] (None なら time.time())。
        half_delay / tap_hold = 二段の待ちと短い半押しの時間 (None なら TRIGGER_HALF_DELAY_SEC / TRIGGER_TAP_HOLD_SEC)。"""
        half, full, release = thresholds if thresholds else (C.TRIGGER_HALF, C.TRIGGER_FULL, C.TRIGGER_RELEASE)
        v = float(value)
        self.value = v
        if v <= release:
            self.half_zone = False
            self.full_zone = False
        else:
            if v >= half:
                self.half_zone = True
            if v >= full:
                self.full_zone = True
        if mode != 'lock':
            # 二段: 引き切りは区間にいる間だけ。半押しは待ってから (上の説明)。戻った更新では区間が両方外れている
            now = time.time() if now is None else now
            half_delay = C.TRIGGER_HALF_DELAY_SEC if half_delay is None else half_delay
            tap_hold = C.TRIGGER_TAP_HOLD_SEC if tap_hold is None else tap_hold
            full_on = bool(full_assigned and self.full_zone)
            if half_assigned and self.half_zone:
                if self._half_since is None:
                    self._half_since = now
                if full_on and not self._half_ok:
                    self._half_skip = True             # 待ちの間に引き切った: この引きでは半押しを出さない
                if not self._half_ok and not self._half_skip and now - self._half_since >= half_delay:
                    self._half_ok = True
            elif not self.half_zone:
                if (half_assigned and self._half_since is not None and not self._half_ok and not self._half_skip
                        and tap_hold > 0):
                    self._tap_until = now + tap_hold   # 待ちの間に戻した: 短く半押しを出す
                self._half_since = None
                self._half_ok = False
                self._half_skip = False
            half_on = bool(half_assigned and ((self._half_ok and self.half_zone and not (mode == 'switch' and full_on))
                                              or now < self._tap_until))
            self.n_fired += int(half_on and not self.half_on) + int(full_on and not self.full_on)
            self.half_on, self.full_on = half_on, full_on
            self.fired = 'full' if full_on else ('half' if half_on else None)
            return self.fired
        if self.fired is not None:
            if v <= release:
                self.fired = None          # ロックを外す。新しい操作は次の更新から
            self.half_on = self.fired == 'half'
            self.full_on = self.fired == 'full'
            return self.fired
        if half_assigned and self.half_zone:
            self.fired = 'half'
            self.n_fired += 1
        elif full_assigned and self.full_zone:
            self.fired = 'full'
            self.n_fired += 1
        self.half_on = self.fired == 'half'
        self.full_on = self.fired == 'full'
        return self.fired

    def zone_key(self):
        """(0.1.26) HUD の段用: 'none' / 'half' / 'full'。"""
        return 'full' if self.full_zone else ('half' if self.half_zone else 'none')

    def zone_text(self):
        if self.full_zone:
            return '引き切り'
        if self.half_zone:
            return '半押し'
        return '戻り'


def key_scancode(name):
    """(0.1.47) キーの名前 → (スキャンコード, 拡張キーか)。'sc:0x1E' / 'sc:0xE048' (E0 = 拡張) の形も書ける。知らない名前は None。"""
    s = str(name).strip().upper()
    if s.startswith('SC:'):
        try:
            v = int(s[3:], 0)
        except ValueError:
            return None
        if 0 < v <= 0xFF:
            return (v, False)
        if 0xE000 < v <= 0xE0FF:
            return (v & 0xFF, True)
        return None
    return C.KEY_SCANCODES.get(s)


class KeyboardOut(object):
    """(0.1.47) キーボードのキーを押す / 離す (Windows の SendInput、スキャンコード)。Windows 以外では何もしない (警告を 1 回)。"""

    def __init__(self):
        self._held = {}            # (スキャンコード, 拡張) → 押している数
        self._send = None
        self._warned = False
        try:
            import ctypes
            from ctypes import wintypes
            ULONG_PTR = ctypes.c_size_t

            class KEYBDINPUT(ctypes.Structure):
                _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                            ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]

            class MOUSEINPUT(ctypes.Structure):       # 共用体の大きさを合わせるためだけ (いちばん大きい)
                _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                            ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]

            class _U(ctypes.Union):
                _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT)]

            class INPUT(ctypes.Structure):
                _fields_ = [('type', wintypes.DWORD), ('u', _U)]

            user32 = ctypes.windll.user32
            self._ctypes, self._INPUT, self._KEYBDINPUT, self._user32 = ctypes, INPUT, KEYBDINPUT, user32
            self._send = user32.SendInput
        except Exception as e:
            self._why = str(e)

    def _post(self, code, ext, down):
        if self._send is None:
            if not self._warned:
                self._warned = True
                print("[Key] Warning: キーボードへ出せません (Windows の SendInput が使えない: {})".format(getattr(self, '_why', '?')))
            return False
        flags = 0x0008 | (0x0001 if ext else 0) | (0 if down else 0x0002)   # SCANCODE | EXTENDEDKEY | KEYUP
        try:
            inp = self._INPUT(type=1)                   # INPUT_KEYBOARD
            inp.u.ki = self._KEYBDINPUT(0, code, flags, 0, 0)
            n = self._send(1, self._ctypes.byref(inp), self._ctypes.sizeof(inp))
            if n != 1 and not self._warned:
                self._warned = True
                print("[Key] Warning: SendInput が 0 を返しました (別のアプリに止められたかもしれない)")
            return n == 1
        except Exception as e:
            if not self._warned:
                self._warned = True
                print("[Key] Warning: キーを送れません: {}".format(e))
            return False

    def set(self, sc, down):
        """sc = key_scancode() の結果。押している数を数えて、0 → 1 で押し、1 → 0 で離す。"""
        n = self._held.get(sc, 0)
        if down:
            self._held[sc] = n + 1
            if n == 0:
                self._post(sc[0], sc[1], True)
        elif n > 0:
            if n == 1:
                del self._held[sc]
                self._post(sc[0], sc[1], False)
            else:
                self._held[sc] = n - 1

    def release_all(self):
        for sc in list(self._held):
            self._post(sc[0], sc[1], False)
        self._held = {}


KEYBOARD_OUT = KeyboardOut()


def key_args_names(args):
    """(0.1.47) 命令 'key' の args から、キーの名前の一覧 (押す順) を返す。"""
    if isinstance(args.get('keys'), list):
        return [str(k) for k in args['keys']]
    if 'key' in args:
        return [str(args['key'])]
    return []


_ZONE_BUTTONS = {'left': [4, 5, 6, 7, 8], 'right': [12, 13, 14, 15, 16]}   # VirtualPad の区画ボタン (unpressed_*_trackpad と同じ)


class InputLayer(object):
    """生の入力 → 名前つきの入力 → 割り当て → 命令 → バス (上の説明を参照)。owner は Joystick (config と区画の計算に使う)。"""
    COMMANDS = ['vjoy_button', 'vjoy_zone_button', 'vjoy_axis', 'vjoy_dpad', 'panel_execute', 'key', 'view']   # 命令の一覧 (中身は _cmd_<名前>。0.1.47: 'key'、'view')

    def __init__(self, owner, bus, bindings=None, profile=None):
        """bindings = 割り当ての一覧 (無ければ profile、それも無ければコードの既定)。profile = load_input_profile() の結果か None。"""
        self.owner = owner
        self.bus = bus
        self.profile_name = profile['name'] if profile else '(コードの既定)'
        self.profile_path = profile['path'] if profile else None
        settings = (profile or {}).get('settings') or {}
        self.settings = dict(settings)                              # 0.1.42: DriveAssist も読む
        self.settings_base = dict((profile or {}).get('settings_base') or settings)   # 0.1.43: users/ の上書き前 (既定に戻す用)
        self.config_mode = False          # 0.1.43: True の間 (コンフィグモード) は、割り当ての命令を呼ばない (ゲームへ出さない)
        self.panel_frozen = False         # 0.1.43: True の間 (両スティックを上に倒している) は、パネルを選ばず実行もしない
        self.thresholds = self._read_thresholds(settings)          # (半押し, 引き切り, 解除)
        self.trigger_button_from = settings.get('input.trigger_button_from', C.TRIGGER_BUTTON_FROM)
        if self.trigger_button_from not in TRIGGER_BUTTON_BINDINGS:       # 0.1.67: 知らない値は割り当ても起動の表示も 'analog' にそろえる
            print("[Input] Warning: 'input.trigger_button_from' の値 {!r} は知らない値です。'analog' にします".format(self.trigger_button_from))
            self.trigger_button_from = 'analog'
        self.trigger_mode = settings.get('input.trigger_mode', C.TRIGGER_MODE)                    # 0.1.28
        if self.trigger_mode not in TRIGGER_MODES:
            print("[Input] Warning: 'input.trigger_mode' は {} のどれか (今の値 {!r})。'lock' を使います".format(
                ' / '.join(TRIGGER_MODES), self.trigger_mode))
            self.trigger_mode = 'lock'
        self.trigger_lock = self.trigger_mode == 'lock'
        try:
            self.trigger_half_delay = max(0.0, min(1.0, float(settings.get('input.trigger_half_delay', C.TRIGGER_HALF_DELAY_SEC))))   # 0.1.67: 上限 1 秒 (GUI の範囲と同じ)
        except Exception:
            print("[Input] Warning: 'input.trigger_half_delay' を読めません。{} を使います".format(C.TRIGGER_HALF_DELAY_SEC))
            self.trigger_half_delay = C.TRIGGER_HALF_DELAY_SEC
        self.trigger_haptic = self._read_bool(settings, 'input.trigger_haptic', C.TRIGGER_HAPTIC)  # 0.1.26
        self.panels = build_panel_states(profile)   # 0.1.29: 左右のパネルの今の階層 (画面にはまだ出さない)
        for side_name in sorted(self.panels.keys()):
            ps = self.panels[side_name]
            print("[Panel] {}: ルート '{}'、フォルダ {}".format(side_name, ps.root, ', '.join(sorted(ps.folders.keys()))))
        if bindings is None and profile:
            bindings = profile['bindings']
        if bindings is None:
            bindings = default_input_bindings(self.trigger_button_from)
        self.values = {}                  # 名前つきの入力 -> 今の値
        self._button_names = dict(RAW_BUTTON_NAMES)
        self._bind = {}                   # 入力の名前 -> [(命令, 引数), ...]
        self.n_events = 0                 # 名前つきの入力が変わった回数 (bus_status 用)
        self.triggers = {'left': TriggerState(), 'right': TriggerState()}   # 0.1.23: トリガーの状態機械
        self.trigger_test = 0             # 0.1.23: 確かめ用の仮の割り当て 0 = なし / 1 = 引き切りだけ / 2 = 半押しと引き切り
        for name, cmd, args in bindings:
            if cmd not in self.COMMANDS:
                print("[Input] Warning: 知らない命令 '{}' (入力 '{}')。この割り当ては使いません".format(cmd, name))
                continue
            if not self.known_input(name):
                print("[Input] Warning: 知らない入力の名前 '{}' (書き間違い?)。割り当ては残しますが、届かないかもしれません".format(name))
            self._bind.setdefault(name, []).append((cmd, dict(args)))

    @staticmethod
    def _read_bool(settings, key, default):
        """(0.1.26) settings の true / false を読む。それ以外の値なら警告して default。"""
        v = settings.get(key, default)
        if isinstance(v, bool):
            return v
        print("[Input] Warning: '{}' は true か false で書いてください (今の値 {!r})。{} を使います".format(key, v, default))
        return bool(default)

    @staticmethod
    def _read_thresholds(settings):
        """(0.1.25) settings からトリガーのしきい値を読む。おかしい組み合わせなら [CONFIG] の値に戻す。"""
        try:
            half = float(settings.get('input.trigger_half', C.TRIGGER_HALF))
            full = float(settings.get('input.trigger_full', C.TRIGGER_FULL))
            release = float(settings.get('input.trigger_release', C.TRIGGER_RELEASE))
            if 0.0 <= release < half <= full <= 1.0:
                return (half, full, release)
            print("[Input] Warning: トリガーのしきい値の組み合わせがおかしいので使いません (解除 < 半押し <= 引き切り、0〜1): {} / {} / {}".format(
                half, full, release))
        except Exception as e:
            print("[Input] Warning: トリガーのしきい値を読めません: {}".format(e))
        return (C.TRIGGER_HALF, C.TRIGGER_FULL, C.TRIGGER_RELEASE)

    def known_input(self, name):
        """(0.1.25) 名前つきの入力として知っている名前か (書き間違いの警告用)。"""
        hand, _, rest = name.partition('.')
        if hand not in ('left', 'right'):
            return False
        known = set(n for _, n in RAW_BUTTON_NAMES)
        known.update(['trigger_touch', 'trigger_value', 'trigger_half', 'trigger_full', 'stick_dir', 'pov_mode'])
        if name in C.INPUT_ALIASES:
            return True                                  # 0.1.45: ABXY の別名
        return rest in known or (rest.startswith('b') and rest[1:].isdigit())

    def release_panel_buttons(self):
        """(0.1.43) パネルの項目で押しているボタンを全部離す (コンフィグに入るとき)。"""
        for due, cmd, name, args, hold, mark in list(getattr(self, '_panel_releases', [])):
            try:
                getattr(self, '_cmd_' + cmd)(name, False, args)
                what = self._panel_what(cmd, args)   # 0.1.48: 3 か所の同じ書き方をまとめた
                print("[Panel] {}: {} を離す (コンフィグへ)".format(name.replace('panel.', '', 1).replace('.', ' ', 1), what))
            except Exception as e:
                print("[Panel] Warning: {} を離せません: {}".format(name, e))
        self._panel_releases = []
        for held in getattr(self, '_hud_mark_held', {}).values():
            held.clear()

    def release_all(self):
        """(0.1.25) 押している入力を全部離す (プロファイルを切り替える前に、ボタンを押したままにしないため)。"""
        for name in sorted(self.values.keys()):
            if self.values[name] is True:
                self.set(name, False)
        KEYBOARD_OUT.release_all()      # 0.1.47: キーボードのキーも離す (押したままにしない)

    # --- 生の入力の入口 (Joystick が wheel.py のイベントと毎フレームの値から呼ぶ) ---
    def button_name(self, hand, button):
        return '{}.{}'.format(hand, self._button_names.get(button, 'b{}'.format(button)))

    def button_event(self, hand, button, pressed):
        if getattr(self.owner, '_button_log', False):        # 0.1.45: ボタンの番号を確かめる
            name = self.button_name(hand, button)
            alias = [k for k, v in C.INPUT_ALIASES.items() if v == name]
            print("[BTN] {} SteamVR のボタン {} = {}{} {}".format(hand, button, name,
                  ' (' + ', '.join(alias) + ')' if alias else '', '押す' if pressed else '離す'))
        self.set(self.button_name(hand, button), bool(pressed))

    def frame(self, left_ctr, right_ctr):
        self.set('left.trigger_value', float(left_ctr.axis))
        self.set('right.trigger_value', float(right_ctr.axis))
        for hand, ctr in (('left', left_ctr), ('right', right_ctr)):
            self._trigger_frame(hand, float(ctr.axis), ctr)

    def _trigger_frame(self, hand, value, ctr=None):
        """0.1.23: トリガーの状態機械を進め、'<手>.trigger_half' / '<手>.trigger_full' を出す。
        0.1.26: 二段と、成り立ったときの振動 (self.trigger_haptic。ctr はそのコントローラー)。0.1.28: 二段は self.trigger_mode。"""
        n_half = hand + '.trigger_half'
        n_full = hand + '.trigger_full'
        ts = self.triggers[hand]
        old_zone = ts.zone_text()
        was_half, was_full = ts.half_on, ts.full_on
        half_assigned = self._half_assigned(n_half) or self.trigger_test >= 2 or self.config_mode   # 0.1.33 / 0.1.43: コンフィグでは半押しで決定
        ts.update(value, half_assigned, n_full in self._bind or self.trigger_test >= 1, self.thresholds,
                  self.trigger_mode, time.time(), self.trigger_half_delay)
        if self.trigger_test and ts.zone_text() != old_zone:
            print("[TRG] {} 区間 {} → {}  (値 {:.2f})".format(hand, old_zone, ts.zone_text(), value))
        if self.trigger_haptic and ctr is not None and (
                (ts.half_on and not was_half) or (ts.full_on and not was_full and half_assigned)):
            self.owner._haptic_pulse(ctr, C.TRIGGER_HAPTIC_STRENGTH, C.TRIGGER_HAPTIC_PULSES, C.TRIGGER_HAPTIC_INTERVAL_SEC)
        self.set(n_half, ts.half_on)
        self.set(n_full, ts.full_on)

    def update_panel_selection(self, lx, ly, rx, ry, right_enabled=True):
        """(0.1.32) 左右のスティックの倒し方で、各パネルの選ぶスロットを決める。
        倒し量が足りなければ選びを変えない (選んだ項目は残る)。変わったときだけ [Panel] の行を出す。
        (0.1.33) 右パネルは right_enabled (十字キーモードでない) のときだけ動く (01 の 3.1)。
        右の項目で exec が 'trigger' でないもの (既定 'tilt') は、倒した時点で実行する。
        一度中央 (遊びの中) に戻してから同じ向きに倒すと、同じ項目をもう一度実行する。"""
        self._panel_release_due()                    # 0.1.34
        if not self.panels or self.panel_frozen:      # 0.1.43: 出入りの操作の間は選ばない
            return
        if not hasattr(self, '_panel_stick_out'):
            self._panel_stick_out = {}
        threshold = assist_cfg(self.owner, 'panel.tilt_exec', C.PANEL_TILT_EXEC) == 'threshold'   # 0.1.54: プロファイル / コンフィグで変えられる
        p_dead = float(assist_cfg(self.owner, 'panel.stick_deadzone', C.PANEL_STICK_DEADZONE))      # 0.1.55
        p_release = min(float(assist_cfg(self.owner, 'panel.stick_release', C.PANEL_STICK_RELEASE)), p_dead)
        for side, x, y, on in (('left_game', lx, ly, True), ('right_game', rx, ry, right_enabled)):
            ps = self.panels.get(side)
            if ps is None:
                continue
            dz = p_release if self._panel_stick_out.get(side) else p_dead   # 0.1.35 (0.1.55: 設定で変えられる)
            slot = panel_slot_from_stick(x, y, ps.slot_count(), dz) if on else None
            if slot is not None and not ps.selectable(slot):
                slot = None if not self._panel_stick_out.get(side) else ps.selected   # NONE は選べない (選びはそのまま)
                if slot is None:
                    continue
            if slot is None:
                if self._panel_stick_out.get(side) and ps.selected is not None and not self._panel_latches(ps):
                    back = ps.latched if (ps.latched is not None and ps.selectable(ps.latched)) else None
                    ps.select(back or '0')                # 0.1.43: latch: false の項目は、戻すと選びが消える (前の項目へ)
                    print("[Panel] {}: 中央に戻したので選びを {} に戻す".format(side, back or '-'))
                self._panel_stick_out[side] = False
                continue
            was_out = self._panel_stick_out.get(side)
            if was_out and slot == ps.selected:
                continue
            self._panel_stick_out[side] = True
            if slot != ps.selected:
                ps.select(slot)
                print("[Panel] {}: 選ぶ {}".format(side, slot))
                if self._panel_latches(ps):
                    ps.latched = slot                # 0.1.43: 戻り先として覚える
            if not was_out:
                self._panel_tilted(side, slot)       # 0.1.42: 中央から倒した瞬間 (クルーズの 2 回倒し)
            if side == 'right_game' and not threshold and not self._panel_waits_trigger(side):
                self._panel_run(side, 'tilt')
        if threshold:
            self._panel_tilt_threshold('right_game', rx, ry, right_enabled)   # 0.1.53
        self._panel_release_due()                    # 0.1.41: 中央に戻したフレームで、押しっぱなしの項目を離す

    def _panel_tilt_threshold(self, side, x, y, on):
        """(0.1.53) 右パネルの倒し実行 PANEL_TILT_EXEC = 'threshold' (決定 B、連絡箱 #154/006)。選びを決めた後に毎フレーム呼ぶ。
        倒し量が T (PANEL_TILT_EXEC_MIN) を越えた瞬間に、選んでいる項目を実行して装填を外す。
        T - PANEL_TILT_REARM_MARGIN を下回ったら「中心扱い」で再装填する (中央まで戻さなくてよい)。T と T - 幅 の間では何も変えない (自崩れ対策)。
        装填が外れたまま隣の項目へ滑り込んだときは、PANEL_TILT_SLIDE_EXEC が True のときだけ実行する。"""
        if not hasattr(self, '_panel_tilt_arm'):
            self._panel_tilt_arm = {}                # side -> [装填済みか, 最後に実行したスロット]
        st = self._panel_tilt_arm.setdefault(side, [True, None])
        ps = (self.panels or {}).get(side)
        mag = math.hypot(x, y) if on else 0.0
        t_min = float(assist_cfg(self.owner, 'panel.tilt_exec_min', C.PANEL_TILT_EXEC_MIN))     # 0.1.54
        margin = float(assist_cfg(self.owner, 'panel.rearm_margin', C.PANEL_TILT_REARM_MARGIN))
        slide = bool(assist_cfg(self.owner, 'panel.slide_exec', C.PANEL_TILT_SLIDE_EXEC))
        if ps is None or mag < t_min - margin:
            if not st[0]:
                print("[Panel] {}: 再装填 (倒し量 {:.2f})".format(side, mag))
            st[0], st[1] = True, None
            return
        if ps.selected is None:
            return
        if not st[0]:
            changed = ps.selected != st[1]           # 装填が外れている: 滑り込み (選びが変わった) のときだけ実行
            st[1] = ps.selected                      # 0.1.59: 実行しない項目 (GEAR など) を通っても「前の項目」を更新する
            if not (slide and changed):
                return                               #   0.1.58: ここでは T 以上を待たない (T − 幅 より外にいれば実行)
            if self._panel_waits_trigger(side) or panel_slot_from_stick(x, y, ps.slot_count(), 0.0) != ps.selected:
                return
            self._panel_run(side, 'tilt')
            return
        if mag < t_min or self._panel_waits_trigger(side):
            return                                   # 装填済み: T を越えた瞬間に実行
        if panel_slot_from_stick(x, y, ps.slot_count(), 0.0) != ps.selected:
            return                                   # スティックの向きの項目が選べない (NONE など): 実行しない
        st[0], st[1] = False, ps.selected
        self._panel_run(side, 'tilt')

    def _panel_latches(self, ps):
        """(0.1.43) 今選んでいる項目は、スティックを戻しても残るか (項目の "latch"、無ければパネルの "latch"、既定 true)。"""
        row = ps.table().get(ps.selected) if ps.selected is not None else None
        v = row.get('latch', ps.latch) if row else ps.latch
        return v is not False

    def _panel_tilted(self, side, slot):
        """(0.1.42) スティックを中央から倒した瞬間に呼ぶ。トリガーで実行する CRUISE の項目 ('toggle') へ 2 回倒したら、
        標準とセンターのクルーズを切り替える (01 の 3.8)。選ぶために倒した 1 回目も数える。"""
        ps = (self.panels or {}).get(side)
        row = ps.table().get(slot) if ps is not None else None
        if not row or row.get('command') != 'cruise' or not self._panel_waits_trigger(side):
            return
        if str((row.get('args') or {}).get('action', 'toggle')) != 'toggle':
            return
        assist = getattr(self.owner, 'assist', None)
        if assist is None:
            return
        msg = assist.cruise_tilt(time.time(), (side, '/'.join(ps.stack), slot))
        if msg:
            print("[Cruise] {} (スティックを 2 回倒した)".format(msg))

    def panel_brake_item(self):
        """(0.1.42) ブレーキの項目 ("command": "brake") を選んでいるパネルの (側, 項目)。無ければ (None, None)。
        選んでいる間だけ、DriveAssist がその側のトリガーのアナログ値を読む (生の値を読むのはこの項目だけ、01 の 3.6・3.7)。"""
        for side in ('left_game', 'right_game'):
            ps = (self.panels or {}).get(side)
            if ps is None or ps.selected is None or ps.slot_kind(ps.selected) != 'item':
                continue
            row = ps.table().get(ps.selected)
            if row is not None and row.get('command') == 'brake':
                return side, row
        return None, None

    def _hud_mark_key(self, mark, where):
        """(0.1.63) 項目・割り当ての "hud" を印のキーにする: 'mnvr' / 'brake' / 'ind:<通知の段の名前>'。使えなければ None (1 行の警告)。"""
        if mark is None:
            return None
        if str(mark).strip().lower() in PANEL_ITEM_HUD_MARKS:
            return str(mark).strip().lower()                                      # 0.1.61: 'MNVR' と書いても同じ (VC コンソールは大文字で書く)
        ikeys = [d['key'] for d in hud_indicator_defs(self.settings)[0]]         # 0.1.61: 自分で決めた通知の段の名前
        if str(mark).strip().upper() in ikeys:
            return 'ind:' + str(mark).strip().upper()
        print("[Panel] Warning: hud は {} か通知の段の名前 ({}: {!r})。光らせません".format(' / '.join(PANEL_ITEM_HUD_MARKS), where, mark))
        return None

    def _bind_hud_mark(self, name, value, args):
        """(0.1.63) 割り当ての args に "hud" があれば、押している間その HUD の段を光らせる (離してから段の秒数だけ残す。本人 12-07)。"""
        mark = self._hud_mark_key(args.get('hud'), '割り当て {}'.format(name))
        if not mark:
            return
        if not hasattr(self, '_hud_mark_held'):
            self._hud_mark_held = {}
            self._hud_mark_until = {}
        held = self._hud_mark_held.setdefault(mark, set())
        if value:
            held.add(('bind', name))
        else:
            held.discard(('bind', name))
            if not held:
                self._hud_mark_until[mark] = time.time() + (C.HUD_BRAKE_HOLD_SEC if mark == 'brake' else
                                                            0.0 if mark.startswith('ind:') else C.HUD_MNVR_HOLD_SEC)

    def hud_mark(self, mark, now=None):
        """(0.1.42) "hud": mark の項目のボタンを押しているか (離してから HUD_MNVR_HOLD_SEC / HUD_BRAKE_HOLD_SEC の間も True)。"""
        if getattr(self, '_hud_mark_held', {}).get(mark):
            return True
        return (time.time() if now is None else now) < getattr(self, '_hud_mark_until', {}).get(mark, 0.0)

    def drop_axis_bindings(self, axes, why):
        """(0.1.42) 'vjoy_axis' の割り当てのうち、軸 axes ('HID_USAGE_SL0' など) に出すものを外す (同じ軸を 2 つが書くと揺れるため)。"""
        dropped = []
        for name in sorted(self._bind.keys()):
            keep = [(c, a) for c, a in self._bind[name] if not (c == 'vjoy_axis' and a.get('axis') in axes)]
            if len(keep) != len(self._bind[name]):
                dropped.append(name)
                self._bind[name] = keep
        if dropped:
            print("[Input] {}: {} の元の割り当てを外しました ({})".format(why, ' / '.join(a.replace('HID_USAGE_', '') for a in axes),
                                                              ', '.join(dropped)))
        return dropped

    def _panel_waits_trigger(self, side):
        """(0.1.33) そのパネルで今、トリガーで実行する項目を選んでいるか。
        左は項目を選んでいればいつも (左 GAME パネルは全部トリガーで実行)。右は項目の exec が 'trigger' のときだけ。
        下の階層の 1 (戻る) と REST も、左ではトリガー待ち。"""
        ps = (self.panels or {}).get(side)
        if ps is None or ps.selected is None:
            return False
        kind = ps.slot_kind(ps.selected)
        if kind in ('error_none', 'none', 'dead'):
            return False
        if side == 'left_game':
            return True                      # 左 GAME パネルは、戻る・REST・フォルダも全部トリガー
        row = ps.table().get(ps.selected) or {}
        if side == 'left_game':
            return True
        return row.get('exec', 'tilt') == 'trigger'

    def _a_blocked(self, name, value):
        """(0.1.35) A ボタンを封じるか。そのパネルの側 (right.a = 右パネル、left.a = 左パネル) で、
        "block_a": true の項目を選んでいる間に押した A は、ゲームへ出さない。押したときに封じた A は、離すときも出さない。"""
        if not hasattr(self, '_a_held_blocked'):
            self._a_held_blocked = set()
        if not value:
            if name in self._a_held_blocked:
                self._a_held_blocked.discard(name)
                return True
            return False
        ps = (self.panels or {}).get('right_game' if name == 'right.a' else 'left_game')
        row = ps.table().get(ps.selected) if (ps is not None and ps.selected is not None) else None
        if row is not None and row.get('block_a') is True:
            self._a_held_blocked.add(name)
            print("[Panel] {}: A を封じました ({} を選んでいる間)".format(name, row.get('label', ps.selected)))
            return True
        return False

    def _half_assigned(self, n_half):
        """(0.1.33) 半押しに割り当てがあるか (トリガーのロック用)。panel_execute だけの割り当ては、そのパネルで
        今トリガーで実行する項目を選んでいるときだけ「ある」とみなす。選んでいなければ、引き切り (GUN など) が出る。"""
        for cmd, args in self._bind.get(n_half, ()):
            if cmd != 'panel_execute' or self._panel_waits_trigger(args.get('panel', 'left_game')):
                return True
        return False

    @staticmethod
    def _panel_what(cmd, args):
        """(0.1.48) [Panel] の行に出す「何を押す / 離すか」の短い文。"""
        if cmd == 'key':
            return 'キーボード ' + '+'.join(key_args_names(args))
        if cmd == 'view':
            return 'VIEW'
        if cmd == 'view_center':
            return 'RX / RY の中央固定'
        return 'vJoy ボタン {}'.format(args.get('button'))

    def _view_double_click(self, side, slot, row, name, how):
        """(0.1.48) VIEW の項目のダブルクリック。項目の実行 (トリガーなら半押し、スティックで実行する項目なら倒し) の 2 回目が
        1 回目から panel.double_click_sec 以内なら、VIEW を止めて項目の "double" (既定 = vJoy ボタン VIEW_DOUBLE_BUTTON) を押す。
        実行した操作を続けている間 (半押し / 倒したまま) は押し続ける (長押しできる)。その間 RX / RY は中央 (_cmd_view_center)。
        ダブルクリックでないとき (1 回目) は None を返す (呼び出し元がいつもの VIEW を実行する)。
        理由: VIEW の機能の前は、この項目でゲームの視点変更のボタンを出していた (ユーザー 2026-11-29)。"""
        dbl = row.get('double')                          # 0.1.51: 項目に無ければ、プロファイルの view.double / _button / _key
        if 'double' not in row:
            c = getattr(getattr(self.owner, 'assist', None), 'cfg', None) or {}
            how_dbl = c.get('view.double', C.VIEW_DOUBLE)
            if how_dbl == 'key':
                dbl = {'command': 'key', 'args': {'key': c.get('view.double_key', C.VIEW_DOUBLE_KEY)}}
            elif how_dbl == 'button':
                dbl = {'command': 'vjoy_button', 'args': {'button': int(c.get('view.double_button', C.VIEW_DOUBLE_BUTTON))}}
        if dbl is None or dbl is False:
            return None                                  # "double": null / false = 使わない (0.1.47 と同じ)
        if not hasattr(self, '_view_last_press'):
            self._view_last_press = {}
        now = time.time()
        assist = getattr(self.owner, 'assist', None)
        sec = assist.cfg['panel.double_click_sec'] if assist is not None else C.PANEL_DOUBLE_CLICK_SEC
        last = self._view_last_press.get(name)
        if last is None or now - last > sec:
            self._view_last_press[name] = now            # 1 回目: 時刻を覚えて、いつもの VIEW
            return None
        self._view_last_press.pop(name, None)            # 3 回目はまた 1 回目として数える
        dcmd = dbl.get('command') if isinstance(dbl, dict) else None
        dargs = dict(dbl.get('args') or {}) if isinstance(dbl, dict) else {}
        if dcmd not in ('vjoy_button', 'key') or (dcmd == 'vjoy_button' and not isinstance(dargs.get('button'), int)):
            print("[Panel] Warning: {} の {} の double は {{\"command\": \"vjoy_button\", \"args\": {{\"button\": 10}}}} "
                  "か command 'key' の形で書いてください ({!r})。いつもの VIEW にします".format(side, slot, dbl))
            return None
        keep = []
        for e in self._panel_releases:                   # 1 回目の VIEW がまだ続いていれば止める
            if e[1] == 'view' and e[2] == name:
                self._cmd_view(name, False, e[3])
            else:
                keep.append(e)
        self._panel_releases = keep
        dname = name + '.double'
        try:
            getattr(self, '_cmd_' + dcmd)(dname, True, dargs)
        except Exception as e:
            print("[Panel] Warning: {} の {} のダブルクリックを実行できません: {}".format(side, slot, e))
            return 'ダブルクリック: 出せなかった'
        self._cmd_view_center(dname, True, {})
        hold = (how, side, slot)                         # PANEL_ITEM_HOLD によらず長押しできる
        due = now + C.PANEL_PRESS_SEC
        self._panel_releases.append((due, dcmd, dname, dargs, hold, None))
        self._panel_releases.append((due, 'view_center', dname, {}, hold, None))
        until = 'トリガーを戻すまで' if how == 'trigger' else 'スティックを戻すまで'
        return 'ダブルクリック: VIEW を止めて {} を押す ({}。その間 RX / RY は中央)'.format(self._panel_what(dcmd, dargs), until)

    def _panel_item_press(self, side, slot, row, how='trigger'):
        """(0.1.34) 項目の 'command' と 'args' (割り当てと同じ書き方) を呼ぶ。押して、PANEL_PRESS_SEC 後に離す。
        (0.1.41) 押しっぱなし (PANEL_ITEM_HOLD か項目の "hold") なら、実行した操作が続いている間は離さない:
          how 'trigger' = そのパネルのトリガーの半押しを離すまで / 'tilt' = スティックを中央に戻すか、別の項目に移るまで。
        命令が無い項目は行に出すだけ。書ける命令は PANEL_ITEM_COMMANDS だけ。
        (0.1.42) 'brake' と 'cruise' は DriveAssist へ渡す (ボタンは出さない)。"hud": "mnvr" などの項目は、ボタンを押している間
        HUD の印 ('sig:mnvr') を入れる。返り値 = vJoy へ何を出すかの短い文 (_panel_run が [Panel] の行に足す)。"""
        cmd = row.get('command')
        if cmd is None:
            return 'vJoy へは出さない'
        if cmd not in PANEL_ITEM_COMMANDS:
            print("[Panel] Warning: パネルの項目に書ける命令は {} だけです ({} の {}: {!r})".format(
                ', '.join(PANEL_ITEM_COMMANDS), side, slot, cmd))
            return 'vJoy へは出さない (知らない命令)'
        args = dict(row.get('args') or {})
        assist = getattr(self.owner, 'assist', None)
        if cmd == 'brake':
            return assist.brake_text(args, side) if assist is not None else 'vJoy へは出さない (ブレーキの仕組みが無い)'
        if cmd == 'config':
            self.owner._config_request = True       # 0.1.43: Joystick.update が次のフレームでコンフィグモードに入る
            return 'コンフィグモードへ (vJoy へは出さない)'
        if cmd == 'engine_start':                   # 0.1.61: ダブルトリガーで かける / 止める
            now = time.time()
            last = getattr(self, '_engine_click', None)
            if last is None or now - last > float(assist_cfg(self.owner, 'engine.double_sec', C.ENGINE_DOUBLE_SEC)):
                self._engine_click = now
                text = 'ENGINE {}: もう一度で実行'.format('STOP' if self.owner.engine_on else 'START')
                one = row.get('single')             # 0.1.63: 1 回の実行で出すボタン / キー (ゲームのエンジン始動など。パネルの枠の節約。本人 12-07)
                if isinstance(one, dict) and one.get('command') in ('vjoy_button', 'key'):
                    sub = dict(one)
                    sub.setdefault('hud', row.get('hud'))
                    text += '。1 回目: ' + str(self._panel_item_press(side, slot, sub, how))
                elif one is not None:
                    print("[Panel] Warning: ENGINE START の single は {{\"command\": \"vjoy_button\" か \"key\", \"args\": ...}} の形で書いてください ({} の {})".format(side, slot))
                return text
            self._engine_click = None
            self.owner.engine_set(not self.owner.engine_on, 'パネル')
            return 'ENGINE {}'.format('START' if self.owner.engine_on else 'STOP')
        if cmd == 'cruise':
            action = str(args.get('action', 'toggle'))
            if action not in CRUISE_ACTIONS:
                print("[Panel] Warning: クルーズの args の action は {} のどれか ({} の {}: {!r})".format(
                    ' / '.join(CRUISE_ACTIONS), side, slot, action))
                return 'vJoy へは出さない (知らない action)'
            if assist is None:
                return 'vJoy へは出さない (クルーズの仕組みが無い)'
            return assist.cruise_command(action, self.owner.throttle_z.x, time.time())
        name = 'panel.{}.{}'.format(side, slot)
        # (0.1.37) "buttons": [a, b] = 同時押し (MNVR がゲームによっては 2 つのボタンの同時押しなので)
        many = [dict(args, button=b) for b in args['buttons']] if isinstance(args.get('buttons'), list) else [args]
        if not hasattr(self, '_panel_releases'):
            self._panel_releases = []
        if not hasattr(self, '_hud_mark_held'):
            self._hud_mark_held = {}
            self._hud_mark_until = {}
        if cmd == 'view':
            text = self._view_double_click(side, slot, row, name, how)   # 0.1.48: 2 回目ならボタン
            if text is not None:
                return text
        mark = self._hud_mark_key(row.get('hud'), '{} の {}'.format(side, slot))
        hold_on = bool(row.get('hold', C.PANEL_ITEM_HOLD))
        pressed = []
        for a in many:
            try:
                getattr(self, '_cmd_' + cmd)(name, True, a)
            except Exception as e:
                print("[Panel] Warning: {} の {} を実行できません: {}".format(side, slot, e))
                continue
            pressed.append('+'.join(key_args_names(a)) if cmd == 'key' else 'VIEW' if cmd == 'view' else a.get('button'))
            hold = (how, side, slot) if hold_on else None   # 0.1.41
            self._panel_releases.append((time.time() + C.PANEL_PRESS_SEC, cmd, name, a, hold, mark))
            if mark:
                self._hud_mark_held.setdefault(mark, set()).add((name, a.get('button')))
        if not pressed:
            return 'vJoy へは出せなかった'
        if hold_on:
            until = 'トリガーを戻すまで' if how == 'trigger' else 'スティックを戻すまで'
        else:
            until = '{:.1f} 秒'.format(C.PANEL_PRESS_SEC)
        if cmd == 'key':
            return 'キーボード {} を押す ({}。vJoy へは出さない)'.format(' + '.join(str(b) for b in pressed), until)   # 0.1.47
        if cmd == 'view':
            return '頭の向きを vJoy の RX / RY に出す ({})'.format(until)   # 0.1.47
        return 'vJoy ボタン {} を押す ({})'.format(' + '.join(str(b) for b in pressed), until)

    def _panel_still_held(self, hold):
        """(0.1.41) 押しっぱなしの項目で、実行した操作がまだ続いているか。"""
        if hold is None:
            return False
        how, side, slot = hold
        if how == 'trigger':
            return bool(getattr(self, '_panel_trigger_on', {}).get(side))
        ps = (self.panels or {}).get(side)
        return bool(getattr(self, '_panel_stick_out', {}).get(side)) and ps is not None and ps.selected == slot

    def _panel_release_due(self):
        """(0.1.34) 押す時間が過ぎた項目のボタンを離す (毎フレーム、update_panel_selection から)。"""
        rel = getattr(self, '_panel_releases', None)
        if not rel:
            return
        now = time.time()
        keep = []
        for due, cmd, name, args, hold, mark in rel:
            if now < due or self._panel_still_held(hold):
                keep.append((due, cmd, name, args, hold, mark))
                continue
            try:
                getattr(self, '_cmd_' + cmd)(name, False, args)
                what = self._panel_what(cmd, args)   # 0.1.48: 3 か所の同じ書き方をまとめた
                print("[Panel] {}: {} を離す".format(name.replace('panel.', '', 1).replace('.', ' ', 1), what))   # 0.1.42
            except Exception as e:
                print("[Panel] Warning: {} を離せません: {}".format(name, e))
            if mark:                                                    # 0.1.42: HUD の印は離してから少し残す
                held = self._hud_mark_held.get(mark, set())
                held.discard((name, args.get('button')))
                if not held:
                    self._hud_mark_until[mark] = now + (C.HUD_BRAKE_HOLD_SEC if mark == 'brake' else
                                                        0.0 if mark.startswith('ind:') else C.HUD_MNVR_HOLD_SEC)   # 0.1.61: 通知の段は自分の秒数
        self._panel_releases = keep

    def _panel_run(self, side, how):
        """(0.1.33) パネルで選んでいる項目を実行して、結果を [Panel] の行に出す。how = 'trigger' / 'tilt'。
        (0.1.42) 項目の行の後ろに、vJoy へ何を出すか ('→ vJoy ボタン 23 を押す' など) を書く (_panel_item_press の返り値)。"""
        ps = self.panels[side]
        slot = ps.selected
        kind, what = ps.execute()
        if kind == 'item':
            text = self._panel_item_press(side, slot, what, how)
            print("[Panel] {}: 実行 {} {} ({}) → {}".format(side, slot, what.get('label', what), how, text))
        elif kind == 'enter':
            print("[Panel] {}: {} でフォルダ '{}' に入る (vJoy へは出さない)".format(side, slot, what))
        elif kind == 'back':
            print("[Panel] {}: 戻る (今 '{}'。vJoy へは出さない)".format(side, ps.stack[-1]))
        elif kind == 'rest':
            print("[Panel] {}: REST (何もしない。vJoy へは出さない)".format(side))
        else:
            print("[Panel] {}: 何もしない (選び {})".format(side, slot or '-'))

    def panel_hud_values(self):
        """(0.1.31) HUD の段用: 左右のパネルの今の階層と選んでいるスロット。panels が無ければ None。"""
        if not self.panels:
            return None
        out = {}
        for side, mark in (('left_game', 'L'), ('right_game', 'R')):
            ps = self.panels.get(side)
            out[mark] = '-' if ps is None else '{} sel {}'.format('/'.join(ps.stack), ps.selected or '-')   # HUD のフォントに '>' が無い
        return out

    def trigger_hud_values(self):
        """(0.1.26) HUD の区間の段に渡す値 {'left': (区間, 操作), 'right': ...} と、段を出すか。"""
        out = {}
        for hand in ('left', 'right'):
            ts = self.triggers[hand]
            out[hand] = (ts.zone_key(), ts.fired)
        active = any(ts.value > self.thresholds[2] for ts in self.triggers.values())
        return out, active

    def cycle_trigger_test(self):
        """コマンド 'trigger_test': 仮の割り当てを なし → 引き切りだけ → 半押しと引き切り → なし の順に切り替える。"""
        self.trigger_test = (self.trigger_test + 1) % 3
        text = ['なし (ログも止める)', '引き切りだけ', '半押しと引き切り'][self.trigger_test]
        print("[TRG] 確かめ用の仮の割り当て: {}  (しきい値 半押し {:.2f} / 引き切り {:.2f} / 解除 {:.2f}。仮の割り当てはゲームへ出しません)".format(
            text, self.thresholds[0], self.thresholds[1], self.thresholds[2]))
        if self.trigger_test == 2 and self.trigger_button_from == 'analog' and self.trigger_lock:
            print("[TRG] 注意: 半押しに仮の割り当てがある間は、ロックで引き切りのボタン (1 / 9 番) がゲームへ出ません (GEAR を選んでいる間と同じ)")

    # --- 名前つきの入力 ---
    def set(self, name, value):
        """名前つきの入力の値を変える。変わったときだけ、割り当ての命令を呼ぶ。"""
        if name in self.values and self.values[name] == value:
            return
        self.values[name] = value
        self.n_events += 1
        if self.config_mode:
            return                           # 0.1.43: コンフィグ中は値だけ持つ (ConfigMode が読む)
        if not getattr(self.owner, 'engine_on', True) and not self._engine_off_pad():
            for cmd, args in self._bind.get(name, ()):
                if cmd == 'panel_execute':   # 0.1.61: エンジンを止めている間はパネルの実行だけ
                    self._run_cmd(cmd, name, value, args)
            return
        if name in ('left.a', 'right.a') and self._a_blocked(name, value):
            return                           # 0.1.35: パネルの項目の block_a
        if self.trigger_test and (name.endswith('.trigger_half') or name.endswith('.trigger_full')):
            print("[TRG] {} {}".format(name, '成り立った' if value else '外れた'))
        for cmd, args in self._bind.get(name, ()):
            self._run_cmd(cmd, name, value, args)
            if 'hud' in args:
                self._bind_hud_mark(name, value, args)     # 0.1.63: 割り当てから HUD の段を光らせる

    def _run_cmd(self, cmd, name, value, args):
        """(0.1.66 全コードのチェック) 割り当ての命令を 1 つ実行する。形の悪い割り当て (vjoy_button に button が無いなど) が
        1 つあっても、入力の処理全体 (メインのループ) を落とさない。同じ割り当ての警告は 1 回だけ出す。"""
        try:
            getattr(self, '_cmd_' + cmd)(name, value, args)
        except Exception as e:
            said = self.__dict__.setdefault('_cmd_err_said', set())
            k = (name, cmd, str(sorted(args.items())) if isinstance(args, dict) else repr(args))
            if k not in said:
                said.add(k)
                print("[Input] Warning: 割り当て {} → {} {} を実行できません: {}: {} (この割り当ては動きません。プロファイルを直してください)".format(
                    name, cmd, json.dumps(args, ensure_ascii=False) if isinstance(args, dict) else args, type(e).__name__, e))

    def neutral_analog(self):
        """(0.1.66 全コードのチェック) 割り当ての軸 (vjoy_axis) を 0 に、POV を中立 (-1) に戻す。エンジンを止めたとき用
        (ボタンとキーは release_all で離すが、軸と POV は最後の値のまま残っていた)。"""
        for binds in list(self._bind.values()):
            for cmd, args in binds:
                if cmd == 'vjoy_axis':
                    try:
                        self.bus.set_axis(vjoy_axis_id(args['axis']), 0)
                    except Exception:
                        pass
        for pid in list((getattr(self.bus, 'povs', None) or {}).keys()):
            try:
                self.bus.set_cont_pov(-1, pid)
            except Exception:
                pass

    def _engine_off_pad(self):
        """(0.1.61) エンジンを止めている間も、ボタンと十字キーをゲームへ出すか ('engine.off_pad')。"""
        return self.settings.get('engine.off_pad', ENGINE_SETTINGS['engine.off_pad']) is True

    # --- 命令 ---
    def _cmd_vjoy_button(self, name, value, args):
        if value:
            need = args.get('press_needs')
            if need and not getattr(self.owner.config, need):
                return
        self.bus.set_button(args['button'], bool(value), 'in:' + name)

    def _cmd_key(self, name, value, args):
        """(0.1.47) 命令 'key': キーボードのキーを押す / 離す (KeyboardOut)。押すときは書いた順、離すときは逆の順。"""
        names = key_args_names(args)
        if not value:
            names = list(reversed(names))
        for k in names:
            sc = key_scancode(k)
            if sc is None:
                print("[Key] Warning: 知らないキーの名前です ({}: {!r})。KEY_SCANCODES の名前か 'sc:0x1E' の形で書く".format(name, k))
                continue
            KEYBOARD_OUT.set(sc, bool(value))

    def _cmd_view(self, name, value, args):
        """(0.1.47) 命令 'view': True の間、頭の向きを RX / RY に出す (Joystick._view_rxry が毎フレーム読む)。"""
        holders = getattr(self.owner, '_view_holders', None)
        if holders is None:
            holders = self.owner._view_holders = set()
        was = bool(holders)
        if value:
            holders.add(name)
        else:
            holders.discard(name)
        if was != bool(holders):
            print("[View] 頭の向きを RX / RY に{}".format('出します' if holders else '出すのをやめました'))

    def _cmd_view_center(self, name, value, args):
        """(0.1.48) 内部用 (割り当てやパネルの command には書けない)。True の間、vJoy の RX / RY を中央 (0.5) にする
        (Joystick._view_rxry が読む)。VIEW のダブルクリックでボタンを押している間に使う。"""
        holders = getattr(self.owner, '_view_center_holders', None)
        if holders is None:
            holders = self.owner._view_center_holders = set()
        if value:
            holders.add(name)
        else:
            holders.discard(name)

    def _cmd_panel_execute(self, name, value, args):
        """(0.1.33) 命令 'panel_execute': 入力が成り立ったとき、args['panel'] のパネルで選んでいる項目を実行する。
        トリガー待ちの項目 (左は全部、右は exec が 'trigger') だけ。それ以外を選んでいるときは何もしない
        (そのときはロックの決まりで、この入力は割り当てが無いとみなされ、引き切りの割り当てが出る)。"""
        side = args.get('panel', 'left_game')
        if not hasattr(self, '_panel_trigger_on'):
            self._panel_trigger_on = {}
        self._panel_trigger_on[side] = bool(value)       # 0.1.41: 押しっぱなしの項目は、これが False になるまで離さない
        if not value or self.panel_frozen:                # 0.1.43: 出入りの操作の間は実行しない (01 の 3.4、R2)
            return
        if side not in (self.panels or {}):
            print("[Panel] {} がプロファイルに無いので実行できません ({})".format(side, name))
            return
        if self._panel_waits_trigger(side):
            self._panel_run(side, 'trigger')

    def _cmd_vjoy_zone_button(self, name, value, args):
        hand = args['hand']
        src = 'in:' + name
        nums = args.get('buttons')                       # 0.1.45: 区画ごとの番号を変える。5 つの番号を、既定の並び (左 4〜8 / 右 12〜16) と同じ順に書く
        if not (isinstance(nums, list) and len(nums) == len(_ZONE_BUTTONS[hand])):
            if nums is not None and not getattr(self, '_zone_warned', False):
                self._zone_warned = True
                print("[Input] Warning: {} の buttons は {} 個の番号で書いてください。既定の番号を使います".format(name, len(_ZONE_BUTTONS[hand])))
            nums = _ZONE_BUTTONS[hand]
        if value:
            zone = self.owner.get_trackpad_zone(right=(hand == 'right'))
            idx = _ZONE_BUTTONS[hand].index(zone) if zone in _ZONE_BUTTONS[hand] else 0
            self.bus.set_button(int(nums[idx]), True, src)
        else:
            for b_id in nums:
                self.bus.set_button(int(b_id), False, src)

    def _cmd_vjoy_axis(self, name, value, args):
        self.bus.set_axis(vjoy_axis_id(args['axis']), int(value * 0x8000))

    def _cmd_vjoy_dpad(self, name, value, args):
        if 'right.stick_dir' not in self.values or 'left.pov_mode' not in self.values:
            return
        pov = bool(self.values['left.pov_mode'])
        direction = self.values['right.stick_dir']
        if not pov and 'right_game' in (self.panels or {}):
            direction = 5     # 0.1.34: 右パネルがある間、十字キーモードでないときのボタンは出さない (パネルの項目が代わり)
        btns = self.settings.get('dpad.buttons', C.DPAD_BUTTONS)  # 0.1.45: 既定は POV だけ (ボタンは出さない)
        if not (isinstance(btns, list) and len(btns) == 4):
            btns = []
        self.owner._dpad_output(pov, direction, 'in:right.stick_dir', btns, args.get('pov', 1))

    def status_lines(self):
        on = sorted(k for k, v in self.values.items() if v is True)
        lines = ["[Input] 押している入力: {}".format(' '.join(on) if on else 'なし')]
        lines.append("[Input] トリガーの値: 左 {:.3f} / 右 {:.3f}  (入力が変わった回数 {})".format(
            float(self.values.get('left.trigger_value', 0.0)), float(self.values.get('right.trigger_value', 0.0)),
            self.n_events))
        lines.append("[Input] 十字キー: 方向 {} / {}".format(
            self.values.get('right.stick_dir', '-'), 'POV' if self.values.get('left.pov_mode') else 'ボタン'))
        for hand in ('left', 'right'):
            ts = self.triggers[hand]
            lines.append("[Input] トリガー {}: 値 {:.2f} / 区間 {} / 成り立っている操作 {} (成り立った回数 {})".format(
                hand, ts.value, ts.zone_text(), {None: 'なし', 'half': '半押し', 'full': '引き切り'}[ts.fired], ts.n_fired))
        lines.append("[Input] しきい値 半押し {:.2f} / 引き切り {:.2f} / 解除 {:.2f}、確かめ用の割り当て {}".format(
            self.thresholds[0], self.thresholds[1], self.thresholds[2], ['なし', '引き切りだけ', '半押しと引き切り'][self.trigger_test]))
        lines.append("[Input] 半押しと引き切り: {} / 振動 {}".format(
            {'lock': 'ロック (先に成り立った方だけ)', 'both': '二段 (両方)', 'switch': '切り替わる二段 (引き切りで半押しを離す)'}[self.trigger_mode]
            + ('' if self.trigger_lock else '、半押しの待ち {:.2f} 秒'.format(self.trigger_half_delay)),
            'あり' if self.trigger_haptic else 'なし'))
        lines.append("[Input] プロファイル: {} / 割り当て {} 行".format(
            self.profile_name, sum(len(v) for v in self._bind.values())))
        return lines


CRUISE_ACTIONS = ('toggle', 'on', 'off', 'center')


def read_panel_glyph_settings(settings):
    """(0.1.46) プロファイルの settings から (印を出す側, {番号の文字: 印の名前}) を読む。おかしい値は警告して既定。
    十字キーの印 (DPAD*) は今は出さない (ユーザーの決定 2026-11-23)。"""
    settings = settings or {}
    side = settings.get('panel.glyph_side', C.PANEL_GLYPH_SIDE)
    if side not in ('left', 'right', 'off'):
        print("[Panel] Warning: 'panel.glyph_side' は left / right / off のどれか (今の値 {!r})。{!r} を使います".format(side, C.PANEL_GLYPH_SIDE))
        side = C.PANEL_GLYPH_SIDE
    raw = settings.get('panel.glyph_map', C.PANEL_GLYPH_MAP)
    if not isinstance(raw, dict):
        print("[Panel] Warning: 'panel.glyph_map' は {\"番号\": \"印の名前\"} の形で書いてください。既定を使います")
        raw = C.PANEL_GLYPH_MAP
    gmap = {}
    for k, v in raw.items():
        name = str(v).strip().upper()
        if name not in C.HUD_BUTTON_GLYPHS or name.startswith('DPAD'):
            print("[Panel] Warning: 'panel.glyph_map' の {} の印 {!r} は使えません。捨てます".format(k, v))
            continue
        try:
            gmap[str(int(k))] = name
        except (TypeError, ValueError):
            print("[Panel] Warning: 'panel.glyph_map' の番号 {!r} は数ではありません。捨てます".format(k))
    return side, gmap


# --- (0.1.76) 設定の読み方 (ブレーキ・クルーズ・視点などの選べる値と、プロファイルの settings を読む関数)。_joystick の DriveAssist とコンフィグ (vc_panel) が使う ---
VIEW_REFS = ('hud', 'room')
VIEW_DOUBLES = ('button', 'key', 'off')
THROTTLE_MODES = ('A', 'B')
BRAKE_METHODS = ('pseudo', 'axis', 'button')
BRAKE_AXES = ('HID_USAGE_X', 'HID_USAGE_Y', 'HID_USAGE_Z', 'HID_USAGE_RX', 'HID_USAGE_RY', 'HID_USAGE_RZ', 'HID_USAGE_SL0', 'HID_USAGE_SL1')
CRUISE_ADJUSTS = ('temporary', 'set', 'locked')

# (0.1.73) 一覧は vc_settings.py の表から作る (where = drive の行)。(settings の名前, [CONFIG] の変数名, 種類, 下限, 上限, 選べる値)。
#   表の種類 'floatnull' は、ここでは 'float_or_none'。各設定の説明は言語ファイル (setting.<キー>.help)。
DRIVE_ASSIST_SETTINGS = [(r[vc_settings.KEY], r[vc_settings.VAR], 'float_or_none' if r[vc_settings.KIND] == 'floatnull' else r[vc_settings.KIND],
                          r[vc_settings.LO], r[vc_settings.HI], r[vc_settings.CHOICES])
                         for r in vc_settings.SETTINGS if r[vc_settings.WHERE] == 'drive']

def _assist_setting(settings, key, default, kind, lo=None, hi=None, choices=None, where='settings'):
    """(0.1.42) settings[key] を読む。kind = 'float' / 'int' / 'bool' / 'choice' / 'float_or_none'。
    書いていなければ default。形がおかしい値なら警告して default。範囲の外は警告して端に丸める (0.1.67)。"""
    if key not in settings:
        return default
    v = settings[key]
    try:
        if kind == 'bool':
            if isinstance(v, bool):
                return v
            raise ValueError('true か false')
        if kind == 'choice':
            if v in choices:
                return v
            raise ValueError(' / '.join(str(c) for c in choices) + ' のどれか')
        if kind == 'float_or_none' and v is None:
            return None
        if isinstance(v, bool):
            raise ValueError('数で書く')
        v = int(v) if kind == 'int' else float(v)
        if (lo is not None and v < lo) or (hi is not None and v > hi):     # 0.1.67: 範囲の外は端に丸める (既定には戻さない)
            c = v
            if lo is not None and c < lo:
                c = lo
            if hi is not None and c > hi:
                c = hi
            print("[Assist] Warning: {} の '{}' = {!r} は範囲 ({} 〜 {}) の外です。{!r} に丸めます".format(where, key, v, lo, hi, c))
            return c
        return v
    except Exception as e:
        print("[Assist] Warning: {} の '{}' = {!r} は使えません ({})。{!r} を使います".format(where, key, settings[key], e, default))
        return default
