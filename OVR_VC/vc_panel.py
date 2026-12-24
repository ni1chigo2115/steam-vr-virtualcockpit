# -*- coding: utf-8 -*-
"""
OVR_VC/vc_panel.py ― パネルの描画とコンフィグモード (ConfigMode / draw_panel_image)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import math
import os
import re

from PIL import Image, ImageDraw

from OVR_VC import vc_config as C
from OVR_VC import vc_settings
from OVR_VC.vc_hud_parts import HUD_GLYPH_TOKEN_RE, hud_glyph_token_name
from OVR_VC.vc_inout import (PanelState, PANEL_BACK_SLOT, list_input_profiles, panel_slot_from_stick, assist_cfg)
from OVR_VC.vc_settings import (load_user_settings, save_user_setting, _users_dir, VIEW_REFS, THROTTLE_MODES, STICK_ANGLE_MODES,
                                BRAKE_METHODS, CRUISE_ADJUSTS, DRIVE_ASSIST_SETTINGS, _assist_setting)
from OVR_VC.vc_lang import T



# ==============================================================================
# コンフィグモード ConfigMode  (0.1.43)
# ==============================================================================
CONFIG_EXECS = ('flick', 'hold')


def stick_is_up(x, y):
    """(0.1.43) スティックが「上」か (出入りの操作用)。"""
    if math.hypot(x, y) < C.CONFIG_GESTURE_MIN:
        return False
    return abs(math.degrees(math.atan2(x, y))) <= C.CONFIG_GESTURE_ANGLE_DEG


class ConfigGesture(object):
    """(0.1.43) 両スティックを上に保つ操作。state = 'idle' / 'hold' (候補、進み具合あり) / 'wait' (中央に戻るのを待つ)。"""

    def __init__(self):
        self.state = 'idle'
        self.t0 = 0.0
        self._back = [False, False]     # 0.1.61: 'wait' の間に、左 / 右が一度でも中央に戻ったか

    def wait(self):
        """左右のスティックが中央に戻るまで、パネルを止める。"""
        self.state, self._back = 'wait', [False, False]

    @property
    def frozen(self):
        return self.state != 'idle'

    def progress(self, now):
        if self.state != 'hold':
            return 0.0
        return max(0.0, min(1.0, (now - self.t0) / max(0.01, C.CONFIG_GESTURE_SEC)))

    def frame(self, lx, ly, rx, ry, now, allowed=True):
        """毎フレーム。成り立ったら 'toggle' を返す。"""
        both = allowed and stick_is_up(lx, ly) and stick_is_up(rx, ry)
        if self.state == 'idle':
            if both:
                self.state, self.t0 = 'hold', now
            return None
        if self.state == 'hold':
            if not both:
                self.state, self._back = 'wait', [False, False]
                print(T('log.panel.config.01'))
                return None
            if now - self.t0 >= C.CONFIG_GESTURE_SEC:
                self.state, self._back = 'wait', [False, False]
                return 'toggle'
            return None
        # 0.1.61 (ユーザー 2026-12-06: スティックに触れている間、右パネルが動かない): 0.1.60 までは両方が「同時に」中央に
        # 戻るまで待ったので、親指を乗せて少し倒れたままだと、パネルが止まったままになった。左右それぞれ一度戻れば解く。
        if math.hypot(lx, ly) < C.PANEL_STICK_RELEASE:
            self._back[0] = True
        if math.hypot(rx, ry) < C.PANEL_STICK_RELEASE:
            self._back[1] = True
        if self._back[0] and self._back[1]:
            self.state = 'idle'
        return None


class ConfigPanelState(PanelState):
    """(0.1.43) コンフィグのパネル。8 項目固定 (01 の 3.2)。書いていない番号はエラーではなく、ただの空き (NONE)。"""
    engine_filter = False               # 0.1.62: エンジンを止めていてもコンフィグの項目は全部見せる (止めている間にコンフィグが効かなかった。本人 12-07)
    blank = False                       # 0.1.62: True = 背景だけ (右の補助で、左が値を持たない項目のとき。文字なし・選べない)

    def slot_count(self):
        return 8

    def slot_kind(self, slot):
        if self.blank:
            return 'hidden'
        if len(self.stack) > 1 and slot == PANEL_BACK_SLOT:
            return 'back'
        row = self.table().get(slot)
        if row is None:
            return 'none'
        return PanelState.slot_kind(self, slot)


CONFIG_CHOICES = {
    'hud.mode': ['fakefar', 'far', 'plate'],
    'throttle.mode': list(THROTTLE_MODES),
    'brake.method': list(BRAKE_METHODS),
    'cruise.adjust': list(CRUISE_ADJUSTS),
    'debug.keys': [False, True],
    'stick.angle_mode': list(STICK_ANGLE_MODES),       # 0.9.1
    'view.ref': list(VIEW_REFS),       # 0.1.47
    'panel.bg_shape': ['circle', 'square', 'none'],   # 0.1.52
    'panel.tilt_exec': ['centre', 'threshold'],       # 0.1.54
    'panel.slide_exec': [False, True],
    'panel.select_shape': ['straight', 'arc'],
    'panel.select_mark': ['sector', 'arrow', 'both'],  # 0.1.61
    'panel.inner_ring': [False, True],
    'panel.bg_hide_engine_off': [False, True],                   # 0.1.64
    'panel.stick_dot': [False, True],
    'config.exec': ['flick', 'hold'],                 # 0.1.55
}
CONFIG_NUMBERS = {   # 名前: (小さい刻み, 大きい刻み, 下限, 上限, 見せ方)
    'hud.up_m': (0.001, 0.005, -0.3, 0.3, 'cm'),       # 0.1.61: HUD (覗く窓と板) の上下。右パネルで 1 mm / 5 mm (ユーザー 2026-12-05)
    'stick.anti_deadzone_x': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'stick.anti_deadzone_y': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'stick.anti_deadzone_z': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'throttle.anti_deadzone': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'stick.adz_buffer': (0.005, 0.02, 0.0, 0.2, 'pct1'),
    'stick.deadzone_x': (0.01, 0.05, 0.0, 0.5, 'pct'),          # 0.1.47
    'stick.deadzone_y': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'stick.deadzone_z': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'stick.ramp_min_x': (0.01, 0.05, 0.0, 0.5, 'pct'),          # 0.1.49
    'stick.ramp_min_y': (0.01, 0.05, 0.0, 0.5, 'pct'),
    'stick.ramp_max_x': (0.01, 0.05, 0.5, 1.0, 'pct'),
    'stick.ramp_max_y': (0.01, 0.05, 0.5, 1.0, 'pct'),
    'stick.max_angle_x': (1.0, 5.0, 10.0, 120.0, 'deg'),        # 0.1.50
    'throttle.sensitivity': (0.1, 0.5, 0.3, 5.0, 'num'),         # 0.1.52
    'cruise.travel_cut': (5.0, 20.0, 0.0, 90.0, 'pctn'),
    'cruise.travel_cut_center': (5.0, 20.0, 0.0, 90.0, 'pctn'),
    'panel.bg_alpha': (0.05, 0.20, 0.0, 1.0, 'pct'),
    'panel.tilt_deg': (5.0, 15.0, -30.0, 80.0, 'deg'),
    'panel.side_offset_m': (0.005, 0.02, 0.0, 0.5, 'cm'),
    'hud.window_scale': (0.02, 0.1, 0.3, 1.5, 'pct'),          # 0.1.60
    'hud.window_width_scale': (0.02, 0.1, 0.3, 2.0, 'pct'),
    'panel.below_gap_m': (0.005, 0.02, -0.3, 0.5, 'cm'),
    'panel.width_m': (0.01, 0.04, 0.05, 0.5, 'cm'),             # 0.1.61
    'panel.text_scale': (0.05, 0.2, 0.5, 2.0, 'pct'),
    'panel.arrow_scale': (0.05, 0.2, 0.2, 2.0, 'pct'),
    'panel.aspect': (0.05, 0.2, 1.0, 2.0, 'num'),
    'stick.max_angle_y': (1.0, 5.0, 10.0, 120.0, 'deg'),
    'stick.max_angle_z': (1.0, 5.0, 10.0, 120.0, 'deg'),
    'throttle.accel_threshold': (0.002, 0.01, 0.0, 0.2, 'num3'),   # 0.1.47
    'brake.max': (0.05, 0.20, 0.0, 1.0, 'pct'),
    'brake.curve': (0.1, 0.5, 0.2, 5.0, 'num'),
    'brake.smooth_sec': (0.02, 0.10, 0.0, 1.0, 'sec'),
    'panel.tilt_exec_min': (0.01, 0.05, 0.5, 0.98, 'pct'),       # 0.1.54
    'panel.rearm_margin': (0.01, 0.05, 0.0, 0.2, 'pct'),
    'config.flick_min': (0.01, 0.05, 0.5, 1.0, 'pct'),
    'config.flick_back': (0.01, 0.05, 0.3, 0.95, 'pct'),
    'panel.stick_deadzone': (0.01, 0.05, 0.2, 0.95, 'pct'),     # 0.1.55
    'panel.stick_release': (0.01, 0.05, 0.1, 0.9, 'pct'),
    'config.flick_return_sec': (0.01, 0.05, 0.05, 1.0, 'sec'),
    'panel.select_alpha': (0.05, 0.20, 0.0, 1.0, 'pct'),
}
CONFIG_LABELS = {'hud.window_scale': 'WIN SIZE', 'hud.window_width_scale': 'WIN WIDTH',     # 0.1.60
                 'hud.up_m': 'HUD HEIGHT',                                                  # 0.1.61
                 'hud.mode': 'HUD MODE', 'throttle.mode': 'THR MODE', 'brake.method': 'BRAKE TYPE', 'brake.max': 'BRAKE MAX',
                 'brake.curve': 'BRAKE CURVE', 'brake.smooth_sec': 'BRAKE SMOOTH', 'cruise.adjust': 'CRUISE ADJ',
                 'stick.anti_deadzone_x': 'ADZ ROLL', 'stick.anti_deadzone_y': 'ADZ PITCH', 'stick.anti_deadzone_z': 'ADZ YAW',
                 'throttle.anti_deadzone': 'ADZ THR', 'stick.adz_buffer': 'ADZ BUFFER', 'debug.keys': 'KEYS',
                 'stick.deadzone_x': 'DZ ROLL', 'stick.deadzone_y': 'DZ PITCH', 'stick.deadzone_z': 'DZ YAW', 'throttle.accel_threshold': 'THR PUSH', 'view.ref': 'VIEW REF',
                 'stick.ramp_min_x': 'RMIN ROLL', 'stick.ramp_min_y': 'RMIN PITCH',   # 0.1.49
                 'stick.ramp_max_x': 'RMAX ROLL', 'stick.ramp_max_y': 'RMAX PITCH',
                 'stick.max_angle_x': 'ANG ROLL', 'stick.max_angle_y': 'ANG PITCH', 'stick.max_angle_z': 'ANG YAW', 'stick.angle_mode': 'ANG MODE',   # 0.1.50
                 'throttle.sensitivity': 'THR SENS', 'cruise.travel_cut': 'CRUISE CUT', 'cruise.travel_cut_center': 'C CRUISE CUT',   # 0.1.52
                 'panel.bg_alpha': 'PNL ALPHA', 'panel.bg_shape': 'PNL SHAPE', 'panel.tilt_deg': 'PNL TILT',
                 'panel.side_offset_m': 'PNL SIDE', 'panel.below_gap_m': 'PNL GAP',
                 'panel.width_m': 'PNL WIDTH', 'panel.text_scale': 'TEXT SIZE',     # 0.1.61
                 'panel.select_mark': 'SEL MARK', 'panel.arrow_scale': 'ARROW SIZE', 'panel.inner_ring': 'INNER RING',
                 'panel.stick_dot': 'STICK DOT', 'panel.aspect': 'PNL ASPECT',
                 'panel.tilt_exec': 'TILT EXEC', 'panel.tilt_exec_min': 'EXEC AT', 'panel.rearm_margin': 'REARM',   # 0.1.54
                 'panel.slide_exec': 'SLIDE EXEC', 'config.flick_min': 'FLICK AT', 'config.flick_back': 'FLICK BACK',
                 'panel.select_shape': 'SEL SHAPE',
                 'panel.stick_deadzone': 'SELECT AT', 'panel.stick_release': 'RELEASE AT', 'config.exec': 'CFG EXEC',   # 0.1.55
                 'config.flick_return_sec': 'FLICK TIME', 'panel.select_alpha': 'SEL ALPHA'}


def config_value_text(key, v):
    if v is None:
        return '-'
    if isinstance(v, bool):
        return 'ON' if v else 'OFF'
    spec = CONFIG_NUMBERS.get(key)
    if spec:
        if spec[4] == 'pct':
            return '{:.0f}%'.format(float(v) * 100)
        if spec[4] == 'pct1':
            return '{:.1f}%'.format(float(v) * 100)
        if spec[4] == 'sec':
            return '{:.2f}S'.format(float(v))
        if spec[4] == 'deg':
            return '{:.0f} DEG'.format(float(v))           # 0.1.50
        if spec[4] == 'pctn':
            return '{:.0f}%'.format(float(v))              # 0.1.52: 値そのものが %
        if spec[4] == 'cm':
            return '{:.1f} CM'.format(float(v) * 100)      # 0.1.52: 値は m
        if spec[4] == 'num3':
            return '{:.3f}'.format(float(v))
        return '{:.1f}'.format(float(v))
    return str(v).upper()


def config_menu_folders(profiles, has_prev):
    """(0.1.43) コンフィグメニューの中身 (プログラムが持つ。プロファイルの JSON には書かない)。"""
    f = {
        'config': {
            '1': {'label': 'GAME', 'act': 'exit'},      # 0.1.45: ルートの 1 = ゲームに戻る (ユーザーの指示 2026-11-23)
            '2': {'label': 'HUD MODE', 'cfg': 'hud.mode'},
            '3': {'label': 'PROFILE', 'folder': 'profile'},
            '4': {'label': 'THROTTLE', 'folder': 'throttle'},
            '5': {'label': 'POSITION', 'folder': 'position'},
            '6': {'label': 'LOG', 'folder': 'log'},
            '7': {'label': 'STICK', 'folder': 'stick'},
            '8': {'label': 'DEBUG', 'folder': 'debug'},
        },
        # (0.1.52) メニューを整理した (ユーザー 2026-12-01: 階層を深くして、合う設定をフォルダにまとめる)。下の階層の 1 = 戻る。
        'stick': {
            '2': {'label': 'ADZ', 'folder': 'adz'},                              # 0.1.45
            '3': {'label': 'DEADZONE', 'folder': 'deadzone'},                    # 0.1.47
            '4': {'label': 'RAMP', 'folder': 'ramp'},                            # 0.1.49
            '5': {'label': 'ANGLE', 'folder': 'angle'},                          # 0.1.50
            '6': {'label': 'PNL EXEC', 'folder': 'panelexec'},                   # 0.1.54
        },
        'panelexec': {                                  # 0.1.54: パネルの実行の閾値 (右パネルの倒し実行とコンフィグの flick)
            '2': {'label': 'TILT EXEC', 'cfg': 'panel.tilt_exec'},
            '3': {'label': 'EXEC AT', 'cfg': 'panel.tilt_exec_min'},
            '4': {'label': 'REARM', 'cfg': 'panel.rearm_margin'},
            '5': {'label': 'SLIDE EXEC', 'cfg': 'panel.slide_exec'},
            '6': {'label': 'FLICK AT', 'cfg': 'config.flick_min'},
            '7': {'label': 'FLICK BACK', 'cfg': 'config.flick_back'},
            '8': {'label': 'MORE', 'folder': 'panelexec2'},                      # 0.1.55
        },
        'panelexec2': {                                 # 0.1.55: 選び始めと戻り、コンフィグの実行の方式
            '2': {'label': 'SELECT AT', 'cfg': 'panel.stick_deadzone'},
            '3': {'label': 'RELEASE AT', 'cfg': 'panel.stick_release'},
            '4': {'label': 'CFG EXEC', 'cfg': 'config.exec'},
            '5': {'label': 'FLICK TIME', 'cfg': 'config.flick_return_sec'},
        },
        'adz': {                                        # アンチデッドゾーン (ゲーム側のデッドゾーンを打ち消す)
            '2': {'label': 'ADZ ROLL', 'cfg': 'stick.anti_deadzone_x'},
            '3': {'label': 'ADZ PITCH', 'cfg': 'stick.anti_deadzone_y'},
            '4': {'label': 'ADZ YAW', 'cfg': 'stick.anti_deadzone_z'},
            '5': {'label': 'ADZ BUFFER', 'cfg': 'stick.adz_buffer'},
        },
        'deadzone': {                                   # デッドゾーン (中央付近を 0 にする)
            '2': {'label': 'DZ ROLL', 'cfg': 'stick.deadzone_x'},
            '3': {'label': 'DZ PITCH', 'cfg': 'stick.deadzone_y'},
            '4': {'label': 'DZ YAW', 'cfg': 'stick.deadzone_z'},
        },
        'ramp': {                                       # 出力ランプ (ロールとピッチ)
            '2': {'label': 'RMIN ROLL', 'cfg': 'stick.ramp_min_x'},
            '3': {'label': 'RMIN PITCH', 'cfg': 'stick.ramp_min_y'},
            '4': {'label': 'RMAX ROLL', 'cfg': 'stick.ramp_max_x'},
            '5': {'label': 'RMAX PITCH', 'cfg': 'stick.ramp_max_y'},
        },
        'angle': {                                      # 角度の範囲 (この角度で出力が端)
            '2': {'label': 'ANG ROLL', 'cfg': 'stick.max_angle_x'},
            '3': {'label': 'ANG PITCH', 'cfg': 'stick.max_angle_y'},
            '4': {'label': 'ANG YAW', 'cfg': 'stick.max_angle_z'},
            '5': {'label': 'ANG MODE', 'cfg': 'stick.angle_mode'},      # 0.9.1
        },
        'throttle': {
            '2': {'label': 'THR MODE', 'cfg': 'throttle.mode'},
            '3': {'label': 'THR SENS', 'cfg': 'throttle.sensitivity'},           # 0.1.52
            '4': {'label': 'BRAKE', 'folder': 'brake'},
            '5': {'label': 'CRUISE', 'folder': 'cruise'},
            '6': {'label': 'ADZ THR', 'cfg': 'throttle.anti_deadzone'},          # 0.1.52: STICK から移した
            '7': {'label': 'THR PUSH', 'cfg': 'throttle.accel_threshold'},
        },
        'brake': {
            '2': {'label': 'BRAKE TYPE', 'cfg': 'brake.method'},
            '3': {'label': 'BRAKE MAX', 'cfg': 'brake.max'},
            '4': {'label': 'BRAKE CURVE', 'cfg': 'brake.curve'},
            '5': {'label': 'BRAKE SMOOTH', 'cfg': 'brake.smooth_sec'},
        },
        'cruise': {
            '2': {'label': 'CRUISE ADJ', 'cfg': 'cruise.adjust'},
            '3': {'label': 'CRUISE CUT', 'cfg': 'cruise.travel_cut'},            # 0.1.52
            '4': {'label': 'C CRUISE CUT', 'cfg': 'cruise.travel_cut_center'},
        },
        'position': {
            '2': ({'label': 'RECENTER', 'act': 'cmd', 'cmd': 'hud_recenter'} if C.HUD_RECENTER_ENABLED
                  else {'label': 'POS RESET', 'act': 'cmd', 'cmd': 'hud_position_reset', 'hold_exec': True}),   # 0.1.61: RECENTER は既定で使わない
            '3': {'label': 'HUD', 'folder': 'hudpos'},
            '4': {'label': 'PANEL', 'folder': 'panelpos'},                       # 0.1.52
            '5': {'label': 'VIEW REF', 'cfg': 'view.ref'},                       # 0.1.47
            '6': {'label': 'PNL SIZE', 'folder': 'panelsize'},                   # 0.1.61
        },
        'panelsize': {                                  # 0.1.61: パネルの大きさと文字の大きさ
            '2': {'label': 'PNL WIDTH', 'cfg': 'panel.width_m'},
            '3': {'label': 'TEXT SIZE', 'cfg': 'panel.text_scale'},
            '4': {'label': 'SEL MARK', 'cfg': 'panel.select_mark'},
            '5': {'label': 'ARROW SIZE', 'cfg': 'panel.arrow_scale'},
            '6': {'label': 'INNER RING', 'cfg': 'panel.inner_ring'},
            '7': {'label': 'STICK DOT', 'cfg': 'panel.stick_dot'},
            '8': {'label': 'PNL ASPECT', 'cfg': 'panel.aspect'},
        },
        'hudpos': {
            # 2026-12-06: HUD UP / DOWN / CENTER は外した (上下は HUD HEIGHT、中心は 'eye' が前提。キーの , / . / Y には残る)
            '2': {'label': 'HUD HEIGHT', 'cfg': 'hud.up_m'},                    # 0.1.61: 上下を右パネルで細かく (1 mm / 5 mm)
            '3': {'label': 'HUD REBOOT', 'act': 'cmd', 'cmd': 'hud_reboot'},     # 0.1.61: HUD だけ作り直す (起動時の設定を効かせる)
            '5': {'label': 'POS RESET', 'act': 'cmd', 'cmd': 'hud_position_reset', 'hold_exec': True},  # 0.1.47: 保存した HUD の位置を消す
            '6': {'label': 'WIN SIZE', 'cfg': 'hud.window_scale'},              # 0.1.60: 覗く窓の大きさ (全体)
            '7': {'label': 'WIN WIDTH', 'cfg': 'hud.window_width_scale'},       # 0.1.60: 覗く窓の横幅
        },
        'panelpos': {                                   # 0.1.52: パネルの置き場所と見た目
            '2': {'label': 'PNL TILT', 'cfg': 'panel.tilt_deg'},
            '3': {'label': 'PNL SIDE', 'cfg': 'panel.side_offset_m'},
            '4': {'label': 'PNL GAP', 'cfg': 'panel.below_gap_m'},
            '5': {'label': 'PNL ALPHA', 'cfg': 'panel.bg_alpha'},
            '6': {'label': 'PNL SHAPE', 'cfg': 'panel.bg_shape'},
            '7': {'label': 'SEL SHAPE', 'cfg': 'panel.select_shape'},            # 0.1.54
            '8': {'label': 'SEL ALPHA', 'cfg': 'panel.select_alpha'},            # 0.1.55
        },
        'log': {
            '2': {'label': 'LOG SIZE', 'act': 'cmd', 'cmd': 'hud_log_cycle'},
            '3': {'label': 'LOG CLEAR', 'act': 'cmd', 'cmd': 'hud_log_clear'},
            '4': {'label': 'VERSION', 'act': 'cmd', 'cmd': 'version'},
            '5': {'label': 'KEYS', 'cfg': 'debug.keys'},          # 0.1.45
            '6': {'label': 'BTN LOG', 'act': 'cmd', 'cmd': 'button_log'},
            '7': {'label': 'HUD DBG', 'act': 'cmd', 'cmd': 'hud_debug_rows'},   # 0.1.46
        },
        'debug': {
            '2': {'label': 'STATS', 'act': 'cmd', 'cmd': 'hud_stats'},
            '3': {'label': 'DIAG', 'act': 'cmd', 'cmd': 'hud_diagnose'},
            '4': {'label': 'BUS', 'act': 'cmd', 'cmd': 'bus_status'},
            '5': {'label': 'DRIVE', 'act': 'cmd', 'cmd': 'drive_status'},
            '6': {'label': 'TRG TEST', 'act': 'cmd', 'cmd': 'trigger_test'},
            '7': {'label': 'PIVOT', 'act': 'cmd', 'cmd': 'pivot_calibration', 'hold_exec': True},   # 0.1.95: 倒したまま CONFIG_HOLD_EXEC_SEC 待ってから始める (本人 12-13: 長押しを要る)
            '8': {'label': 'DPAD', 'act': 'cmd', 'cmd': 'dpad_debug'},
        },
    }
    items = []
    if has_prev:
        items.append({'label': 'PREV', 'act': 'profile_prev'})
    for name in profiles:
        items.append({'label': os.path.splitext(name)[0].replace('_', ' ').upper(), 'act': 'profile', 'file': name})
    page, k = 'profile', 1
    while True:
        table = {}
        chunk, items = items[:6], items[6:]
        for i, it in enumerate(chunk):
            table[str(i + 2)] = it
        if items:
            k += 1
            nxt = 'profile{}'.format(k)
            if len(items) == 1:
                table['8'] = items.pop(0)          # 1 つだけ余ったら 8 番に置く (次の階層を作らない)
                f[page] = table
                break
            table['8'] = {'label': 'NEXT', 'folder': nxt}
            f[page] = table
            page = nxt
            continue
        f[page] = table
        break
    # (0.1.86) 使えないデバッグ命令 (調査用・入力系。debug.enabled が false のとき) の項目は出さない。中身が空になったフォルダも出さない
    for fname in list(f.keys()):
        for slot in list(f[fname].keys()):
            it = f[fname][slot]
            if it.get('act') == 'cmd' and not vc_settings.debug_allowed(it.get('cmd')):
                del f[fname][slot]
    for fname in list(f.keys()):
        for slot in list(f[fname].keys()):
            it = f[fname][slot]
            if it.get('folder') and not f.get(it['folder']):
                del f[fname][slot]
    return f


class ConfigMode(object):
    """(0.1.43) コンフィグモード (上の説明)。Joystick が 1 つ持つ。owner = Joystick。"""

    def __init__(self, owner):
        self.owner = owner
        self.active = False
        self.gesture = ConfigGesture()
        self.left = None
        self.right = None             # 補助のパネル (無ければ None)
        self._right_for = None        # 補助が何の項目のためか (スロットの道)
        self._undo = {}               # 項目を選んだときの値 (元に戻す用)
        self._tilt = {}               # 'left' / 'right' -> [スロット, 倒した時刻, 実行したか]
        self._flick_rearm, self._flick_last = {}, {}   # 0.1.62 (#164): flick の連続の実行を止める
        self._trg = {'left': False, 'right': False}
        self.prev_profile = None      # 直前のプロファイルのファイル名 (PREV)
        self._message = ''

    # --- 出入り ---
    def toggle(self):
        if self.active:
            self.exit()
        else:
            self.enter()

    def enter(self):
        js = self.owner
        inp = js.inputs
        if inp is None:
            print(T('log.panel.config.02'))
            return
        inp.release_panel_buttons()
        inp.release_all()
        inp.config_mode = True
        self.active = True
        self._build_left(keep=True)
        self._trg = {'left': True, 'right': True}   # 入ったときに押していたトリガーは、一度離すまで使わない
        self._tilt = {}
        print(T('log.panel.config.03', config_gesture_sec=C.CONFIG_GESTURE_SEC))

    def exit(self):
        js = self.owner
        self.active = False
        self.right = None
        self._right_for = None
        if js.inputs is not None:
            js.inputs.config_mode = False
        for t in (getattr(js, 'throttle_z', None), getattr(js, 'throttle_y', None), getattr(js, 'throttle_x', None)):
            if t is not None:
                t.throttle_relative_zeroed = False       # つかみ直しの基準を合わせ直す (軸が跳ばないように)
        print(T('log.panel.config.04'))

    # --- パネル ---
    def _build_left(self, keep=True):
        names = list_input_profiles()
        folders = config_menu_folders(names, self.prev_profile is not None)
        old = self.left
        self.left = ConfigPanelState('config', {'root': 'config', 'folders': folders})
        if keep and old is not None and all(s in folders for s in old.stack):
            self.left.stack = list(old.stack)
            self.left.selected = old.selected if old.selected in folders.get(old.stack[-1], {}) else None
        self._sync_right()

    def panels(self):
        out = {'left_game': self.left}
        if self.right is not None:
            out['right_game'] = self.right
        return out

    def _left_row(self):
        ps = self.left
        if ps is None or ps.selected is None or ps.slot_kind(ps.selected) != 'item':
            return None
        return ps.table().get(ps.selected)

    def _sync_right(self):
        """左で選んでいる項目に合わせて補助のパネルを作り直す。"""
        row = self._left_row()
        key = row.get('cfg') if row else None
        path = (tuple(self.left.stack), self.left.selected) if self.left else None
        if key is None:
            # 0.1.62 (#164 のお願い 4): 右パネルを消さず、暗い背景だけ残す (位置がつかみやすい)
            self.right, self._right_for = ConfigPanelState('config_right', {'root': '-', 'folders': {'-': {}}, 'latch': False}), None
            self.right.blank = True
            return
        if path != self._right_for:
            self._undo[key] = self.get_value(key)
        self._right_for = path
        v = self.get_value(key)
        items = {}
        if key in CONFIG_CHOICES:
            for i, c in enumerate(CONFIG_CHOICES[key][:8]):
                items[str(i + 1)] = {'label': config_value_text(key, c), 'set': c}
        else:
            small, big = CONFIG_NUMBERS[key][0], CONFIG_NUMBERS[key][1]
            kind = CONFIG_NUMBERS[key][4]
            fmt = ((lambda d: '{:+.0f}%'.format(d * 100)) if kind == 'pct' else
                   (lambda d: '{:+.1f}%'.format(d * 100)) if kind == 'pct1' else
                   (lambda d: '{:+.3f}'.format(d)) if kind == 'num3' else
                   (lambda d: '{:+.0f}'.format(d)) if kind in ('deg', 'pctn') else              # 0.1.52
                   (lambda d: '{:+.1f}CM'.format(d * 100)) if kind == 'cm' else (lambda d: '{:+.2f}'.format(d)))
            items = {'1': {'label': fmt(small), 'step': small}, '2': {'label': fmt(-small), 'step': -small},
                     '3': {'label': fmt(big), 'step': big}, '4': {'label': fmt(-big), 'step': -big},
                     '5': {'label': 'DEFAULT', 'reset': True, 'hold_exec': True}, '6': {'label': 'UNDO', 'undo': True}}
        title = '{} {}'.format(CONFIG_LABELS.get(key, key), config_value_text(key, v))
        old_sel = self.right.selected if self.right is not None else None
        self.right = ConfigPanelState('config_right', {'root': title, 'folders': {title: items}, 'latch': False})
        self.right.selected = old_sel if old_sel in items else None

    # --- 値 ---
    def get_value(self, key):
        js = self.owner
        if key == 'hud.mode':
            return getattr(js.hud, 'mode', None) if js.hud is not None else None
        if key == 'debug.keys':
            return js.debug_keys_on()
        if key == 'hud.up_m':                       # 0.1.61: HUD の今の中心 (EYE / LOW) の上下 [m]
            return round(float(js.hud._center_adj[js.hud.center][1]), 4) if js.hud is not None else None
        a = js.assist
        return a.cfg.get(key) if a is not None else None

    def _default_value(self, key):
        js = self.owner
        if key == 'hud.mode':
            return load_user_settings(None).get('hud.mode') or C.HUD_DEPTH_MODE   # 0.1.55: プロファイルに無いときの値
        if key == 'debug.keys':
            return C.DEBUG_KEYS_ENABLED
        if key == 'hud.up_m':                       # [CONFIG] の今の中心の上下 (HUD_CENTER_EYE / LOW_ADJUST_M の [1])
            c = js.hud.center if js.hud is not None else 'eye'
            return round(float((C.HUD_CENTER_EYE_ADJUST_M if c == 'eye' else C.HUD_CENTER_LOW_ADJUST_M)[1]), 4)
        base = js.inputs.settings_base if js.inputs is not None else {}
        for k, cname, kind, lo, hi, choices in DRIVE_ASSIST_SETTINGS:
            if k == key:
                return _assist_setting(base, key, getattr(C, cname), kind, lo, hi, choices)
        return None

    def set_value(self, key, v, reset=False):
        js = self.owner
        old = self.get_value(key)
        if key == 'hud.mode':
            if js.hud is None or not js.hud.set_mode(v):
                print(T('log.panel.config.05', v1=config_value_text(key, v)))
                return
            prof = js.inputs.profile_path if js.inputs is not None else None
            path = save_user_setting(key, v, prof, remove=reset)       # 0.1.55: プロファイルごと (プロファイルが無ければ全体)
            if js.inputs is not None:
                if reset:
                    js.inputs.settings.pop(key, None)
                else:
                    js.inputs.settings[key] = v
        elif key == 'hud.up_m':                     # 0.1.61: 窓と板をいっしょに上下 (HUD UP / DOWN と同じ。users/ に保存)
            if js.hud is None:
                return
            js.hud.nudge_center(float(v) - float(old or 0.0))      # 保存は nudge_center (hud.position、プロファイルごと)
            print(T('log.panel.config.06', v1=config_value_text(key, old), v2=config_value_text(key, v), v3=T('log.w.panel.04') if reset else ''))
            self._sync_right()
            return
        elif key == 'debug.keys':
            js._debug_keys = bool(v)
            js._keys_off_said = False
            path = save_user_setting(key, bool(v), None, remove=reset)
        else:
            prof = js.inputs.profile_path if js.inputs is not None else None
            path = save_user_setting(key, v, prof, remove=reset) if prof else None
            if key == 'throttle.mode':
                if prof:
                    js.input_profile_load(os.path.basename(prof), keep_prev=True, engine=False)   # 元の軸の割り当てを戻すため読み直す (エンジンはそのまま)
                    js.inputs.config_mode = True
                else:                               # 0.1.66: プロファイル無し (コードの既定) では読み直す先が無い (前は basename(None) で落ちた)
                    print(T('log.panel.config.07'))
            elif js.assist is not None:
                js.assist.cfg[key] = v
                js.assist._item_cache = {}
                js.assist.brake_cfg = js.assist.cfg
        print(T('log.panel.config.08', v1=CONFIG_LABELS.get(key, key), v2=config_value_text(key, old), v3=config_value_text(key, v), v4=T('log.w.panel.01') if reset else '', v5=(T('log.w.panel.03').format(os.path.relpath(path, os.path.dirname(_users_dir())))) if path else T('log.w.panel.02')))
        self._sync_right()

    def _apply_right(self, row, key):
        v = self.get_value(key)
        if 'set' in row:
            self.set_value(key, row['set'])
        elif row.get('reset'):
            self.set_value(key, self._default_value(key), reset=True)
        elif row.get('undo'):
            if key in self._undo:
                self.set_value(key, self._undo[key])
        elif 'step' in row and v is not None:
            small, big, lo, hi, _ = CONFIG_NUMBERS[key]
            nv = round(max(lo, min(hi, float(v) + float(row['step']))), 4)
            if nv != v:
                self.set_value(key, nv)

    def _run_left(self, held=False):
        js = self.owner
        ps = self.left
        slot = ps.selected
        kind = ps.slot_kind(slot) if slot else 'none'
        if kind in ('folder', 'back'):
            self._move(ps)
            return
        row = self._left_row()
        if row is None:
            return
        if row.get('hold_exec') and not held:      # 0.1.61: 戻せない操作は、倒したまま CONFIG_HOLD_EXEC_SEC で
            print(T('log.panel.config.09', v1=row.get('label'), v2=float(assist_cfg(self.owner, 'config.hold_exec_sec', C.CONFIG_HOLD_EXEC_SEC))))
            return
        key = row.get('cfg')
        act = row.get('act')
        if key in CONFIG_CHOICES:
            ch = CONFIG_CHOICES[key]
            v = self.get_value(key)
            self.set_value(key, ch[(ch.index(v) + 1) % len(ch)] if v in ch else ch[0])
        elif key is not None:
            print(T('log.panel.config.10', v1=row.get('label')))
        elif act == 'exit':
            self.gesture.wait()
            self.exit()
        elif act == 'cmd':
            print(T('log.panel.config.11', v1=row.get('label'), v2=row.get('cmd')))
            js.debug_command(row.get('cmd'))
        elif act in ('profile', 'profile_prev'):
            name = self.prev_profile if act == 'profile_prev' else row.get('file')
            if name:
                js.input_profile_load(name)
                if js.inputs is not None:
                    js.inputs.config_mode = True
                self._build_left(keep=True)

    def reset_tilt(self):
        """(0.1.45) 出入りの操作の間は、倒しの記録を捨てる (戻した動きを「素早く戻した」と取り違えないように)。"""
        self._tilt = {}
        self._flick_rearm, self._flick_last = {}, {}

    def _exec_slot(self, hand, ps, slot, held=False):
        """(0.1.45) スティックの操作でスロットを実行する。左 = フォルダ・戻る・項目 (トリガーと同じ)、右 = 値を変える。"""
        if ps.selected != slot:
            ps.select(slot)
        if hand == 'left':
            if ps.slot_kind(slot) in ('folder', 'back'):
                self._move(ps)
            elif ps.table().get(slot, {}).get('cfg') is not None:
                pass        # 0.1.60: 値を持つ項目 (右に補助のパネルが出る) は、倒しでは選ぶだけ。値は右スティックで変える。
                            #   0.1.59 までは倒しきって戻すと _run_left が値を 1 つ進めていた (HUD MODE が PLATE → FAKEFAR に戻る、ユーザーの報告 2026-12-03)。
                            #   左トリガーの半押しでは、今までどおり 1 つ進む。
            elif held:
                self._run_left(held=True)                # 0.1.61: 倒したまま CONFIG_HOLD_EXEC_SEC たった
            elif assist_cfg(self.owner, 'config.exec', C.CONFIG_EXEC) == 'flick':     # 0.1.55: 設定で変えられる
                self._run_left()
            return
        row = ps.table().get(slot)
        key = self._left_row().get('cfg') if self._left_row() else None
        if row is not None and row.get('hold_exec') and not held:   # 0.1.61: DEFAULT は倒したまま
            print(T('log.panel.config.12', v1=row.get('label'), v2=float(assist_cfg(self.owner, 'config.hold_exec_sec', C.CONFIG_HOLD_EXEC_SEC))))
            return
        if row is not None and key is not None:
            self._apply_right(row, key)

    def _move(self, ps):
        kind, what = ps.execute()
        if kind == 'enter':
            print(T('log.panel.config.13', what=what))
        elif kind == 'back':
            print(T('log.panel.config.14', v1=ps.stack[-1]))
        self._sync_right()

    # --- 毎フレーム ---
    def frame(self, lx, ly, rx, ry, now):
        js = self.owner
        inp = js.inputs
        if inp is None or self.left is None:
            return
        # 左右: 倒して選ぶ。CONFIG_EXEC = 'flick' なら倒しきって素早く戻したとき、'hold' なら倒したまま待ったときに実行
        f_min = float(assist_cfg(js, 'config.flick_min', C.CONFIG_FLICK_MIN))      # 0.1.54: プロファイル / コンフィグで変えられる
        f_back = min(float(assist_cfg(js, 'config.flick_back', C.CONFIG_FLICK_BACK)), f_min - 0.01)   # 戻しは倒しきりより内側
        mode = assist_cfg(js, 'config.exec', C.CONFIG_EXEC)                         # 0.1.55
        f_sec = float(assist_cfg(js, 'config.flick_return_sec', C.CONFIG_FLICK_RETURN_SEC))
        p_dead = float(assist_cfg(js, 'panel.stick_deadzone', C.PANEL_STICK_DEADZONE))
        p_release = min(float(assist_cfg(js, 'panel.stick_release', C.PANEL_STICK_RELEASE)), p_dead)
        for hand, ps, x, y in (('left', self.left, lx, ly), ('right', self.right, rx, ry)):
            t = self._tilt.get(hand)        # [スロット, 倒した時刻, 実行したか, 最後に倒しきっていた時刻] (0.1.53: スロット None = フォルダを移った後)
            if ps is None:
                self._tilt[hand] = None
                continue
            dz = p_release if t else p_dead
            slot = panel_slot_from_stick(x, y, 8, dz)
            if slot is None:
                if (t is not None and mode == 'flick' and not t[2] and t[3] is not None
                        and now - t[3] <= f_sec):
                    self._exec_slot(hand, ps, t[0])     # 倒しきって素早く戻した
                self._tilt[hand] = None
                self._flick_rearm[hand] = False         # 0.1.62: 中央に戻した = 再装填済み (残すと次の 1 回目の倒しきりを数えず、2 回倒さないと実行されなかった)
                if hand == 'right' and ps.selected is not None:
                    ps.selected = None                  # 補助は戻すと消える
                continue
            if t is not None and t[0] is None:
                continue                                # 0.1.53: フォルダを移った後は、中央に戻すまで選ばない
            if not ps.selectable(slot):
                continue
            mag = math.hypot(x, y)
            full = mag >= f_min
            hrow = ps.table().get(slot) or {}
            if hrow.get('hold_exec') and t is not None and t[0] == slot:   # 0.1.61: 戻せない操作は倒したまま待って 1 回だけ
                if not t[2] and now - t[1] >= float(assist_cfg(js, 'config.hold_exec_sec', C.CONFIG_HOLD_EXEC_SEC)):
                    t[2] = True
                    self._exec_slot(hand, ps, slot, held=True)
                continue
            if t is None or t[0] != slot:                  # 0.1.62: 0346d7f で消してしまった行を戻す (コンフィグに入ると落ちた)
                self._tilt[hand] = [slot, now, False, now if full else None]
                self._flick_rearm[hand] = False         # 0.1.62: 新しく倒した (別の項目へ動いた) ら、連続の止めは解く
                if ps.selected != slot:
                    ps.select(slot)
                    if hand == 'left':
                        self._sync_right()
                continue
            rearm = self._flick_rearm.get(hand)                 # 0.1.62 (#164): 実行のあと、十分戻すまで倒しきりを数えない
            if rearm and mag < f_back - C.CONFIG_FLICK_REARM_GAP:
                self._flick_rearm[hand] = rearm = False
            if full and not rearm:
                t[3] = now
            elif (mode == 'flick' and t[3] is not None and mag < f_back
                    and now - t[3] <= f_sec
                    and now - self._flick_last.get(hand, 0.0) >= C.CONFIG_FLICK_REPEAT_SEC):
                self._flick_rearm[hand] = True
                self._flick_last[hand] = now
                moved = hand == 'left' and ps.slot_kind(slot) in ('folder', 'back')
                self._exec_slot(hand, ps, slot)         # 0.1.53: 少し戻しただけで実行 (中央まで戻さなくてよい)
                if moved:
                    self._tilt[hand] = [None, now, True, None]
                else:
                    t[3] = None                         # 再装填: もう一度倒しきると、また実行できる
                continue
            if mode != 'hold' or t[2] or now - t[1] < C.CONFIG_TILT_CONFIRM_SEC:
                continue
            t[2] = True
            self._exec_slot(hand, ps, slot)
        # 左トリガーの半押し = 左の項目を実行
        for hand in ('left', 'right'):
            on = bool(inp.values.get(hand + '.trigger_half'))
            if on and not self._trg[hand] and hand == 'left':
                self._run_left()
            self._trg[hand] = on

    def hud_text(self, now):
        if self.gesture.state == 'hold':
            return '{} CONFIG {:.0f}%'.format('EXIT' if self.active else 'ENTER', self.gesture.progress(now) * 100)
        if not self.active:
            return ''
        row = self._left_row()
        key = row.get('cfg') if row else None
        if key:
            # 0.1.60: 頭の 'CONFIG' を外した (段はクロスヘアの下。幅を詰める)
            return '{} {}'.format(CONFIG_LABELS.get(key, key), config_value_text(key, self.get_value(key)))
        return 'CONFIG'


# ==============================================================================
# パネルの描画 PanelOverlay  (0.1.36、段階 4)
# ==============================================================================
PANEL_BG_SHAPES = ('circle', 'square', 'none')
PANEL_SELECT_SHAPES = ('straight', 'arc')
PANEL_SELECT_MARKS = ('sector', 'arrow', 'both')


def panel_label_glyph(ps, row):
    """(0.1.46) 項目のラベルに足すパッドの印の名前 (無ければ None)。
    項目の "glyph": false = 出さない / "LB" などの名前 = それを出す / 書いていない = ボタン番号から自動 (panel.glyph_map)。
    ラベルにもう {A} などの印が書いてあれば、自動では足さない。"""
    g = row.get('glyph')
    if g is False:
        return None
    if isinstance(g, str) and g.strip():
        name = g.strip().upper()
        return name if (name in C.HUD_BUTTON_GLYPHS and not name.startswith('DPAD')) else None
    side = getattr(ps, 'glyph_side', 'off')
    if side == 'off' or row.get('command') != 'vjoy_button':
        return None
    label = str(row.get('label', ''))
    if any(hud_glyph_token_name(p) for p in re.split(HUD_GLYPH_TOKEN_RE, label) if p):
        return None
    try:
        num = str(int((row.get('args') or {}).get('button')))
    except (TypeError, ValueError):
        return None
    return (getattr(ps, 'glyph_map', None) or {}).get(num)


def _panel_run_box(font, text):
    """(0.1.46) 文字の (送り幅, 上, 下) [px]。描く原点からの値 (印のフォントと文字のフォントで高さをそろえるため)。"""
    try:
        b = font.getbbox(text)
        return b[2], b[1], b[3]
    except AttributeError:
        w, h = font.getsize(text)
        return w, 0, h


def _panel_text_size(font, text):
    """(0.1.36) 文字の幅と高さ [px]。新しい Pillow (getbbox) と古い Pillow (getsize) の両方で動く。"""
    try:
        b = font.getbbox(text)
        return b[2] - b[0], b[3] - b[1]
    except AttributeError:
        return font.getsize(text)


def _panel_ring(c, r, a0, a1, steps):
    """(0.1.36) 中心 c、半径 r の円弧の点 (角度は真上 0°、時計回り [度])。"""
    pts = []
    for k in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * k / float(steps))
        pts.append((c + r * math.sin(a), c - r * math.cos(a)))
    return pts


def _panel_label_runs(fonts, text, fs):
    """(0.1.46) ラベルを (文字, フォント, 送り幅) の並びにし、全体の幅・上・下 [px] も返す。{btn:A} / {A} はパッドのフォント。"""
    out = []
    w, top, bot = 0.0, None, None
    for t, f in fonts._runs({'text': text, 'size': fs, 'font': C.HUD_TEXT_FONT}):
        adv, t0, t1 = _panel_run_box(f, t)
        out.append((t, f, adv))
        w += adv
        top = t0 if top is None else min(top, t0)
        bot = t1 if bot is None else max(bot, t1)
    return out, w, (top or 0), (bot or 0)


def panel_bg_shape(settings):
    """(0.1.47) プロファイルの settings から背景の形を読む (おかしい値は既定)。"""
    v = (settings or {}).get('panel.bg_shape', C.PANEL_BG_SHAPE)
    return v if v in PANEL_BG_SHAPES else C.PANEL_BG_SHAPE


_PANEL_ARROW_IMG = {}


def _panel_arrow_image(name=None):
    """(0.1.61) パネルの素材 (既定は矢印) を読む (透明な余白を切り詰める)。無ければ None (警告は 1 回だけ)。"""
    name = name or C.PANEL_ARROW_FILE
    if name in _PANEL_ARROW_IMG:
        return _PANEL_ARROW_IMG[name]
    img = None
    here = os.path.abspath(os.path.dirname(__file__))
    for d in (os.path.join(here, 'media', 'hotas_sacc'), os.path.join(here, 'media')):
        p = os.path.join(d, name)
        if os.path.exists(p):
            try:
                img = Image.open(p).convert('RGBA')
                bb = img.getbbox()
                if bb:
                    img = img.crop(bb)
            except Exception as e:
                print(T('log.panel.panel.01', p=p, e=e))
                img = None
            break
    if img is None:
        print(T('log.panel.panel.02', name=name))
    _PANEL_ARROW_IMG[name] = img
    return img


def _panel_draw_ping(img, c, r_from, width, angle_deg, color):
    """(0.1.61) ping (台形) を、細い方の端が中心から r_from の所、広い方が外を向くように、angle_deg (真上 0、時計回り) の向きで重ねる。
    素材の不透明度だけを使い、color で塗る。"""
    src = _panel_arrow_image(C.PANEL_PING_FILE)
    if src is None or width < 3:
        return
    k = float(width) / max(1, src.size[0])
    a = src.resize((max(1, int(round(src.size[0] * k))), max(1, int(round(src.size[1] * k)))), Image.LANCZOS)
    solid = Image.new('RGBA', a.size, tuple(color[:3]) + (255,))
    alpha = a.split()[3].point(lambda v: int(v * (color[3] if len(color) > 3 else 255) / 255.0))
    solid.putalpha(alpha)
    S = img.size[0]
    canvas = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    r_from = max(0.0, float(r_from) - a.size[1] * max(0.0, min(1.0, float(C.PANEL_PING_INSET))))   # 円の線をまたぐ
    y0 = int(round(c - r_from - a.size[1]))                     # 下の端 (細い方) が中心から r_from の所
    if y0 < 0:
        return
    canvas.alpha_composite(solid, (max(0, int(round(c - a.size[0] / 2.0))), y0))
    img.alpha_composite(canvas.rotate(-float(angle_deg), resample=Image.BICUBIC))


def _panel_draw_arrow(img, c, length, angle_deg):
    """(0.1.61) 矢印を、下の端の真ん中が (c, c)、先が angle_deg (真上 0、時計回り) の向きになるように重ねる。"""
    src = _panel_arrow_image()
    if src is None or length < 4:
        return
    k = float(length) / max(1, src.size[1])
    a = src.resize((max(1, int(round(src.size[0] * k))), max(1, int(round(src.size[1] * k)))), Image.LANCZOS)
    S = img.size[0]
    L = min(a.size[1], int(c))                                  # 絵の外へははみ出さない (alpha_composite の位置は 0 以上)
    if L < a.size[1]:
        a = a.crop((0, a.size[1] - L, a.size[0], a.size[1]))
    canvas = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    canvas.alpha_composite(a, (max(0, int(round(c - a.size[0] / 2.0))), max(0, int(round(c - L)))))   # 下の端の真ん中 = 絵の中心
    img.alpha_composite(canvas.rotate(-float(angle_deg), resample=Image.BICUBIC))   # 絵の中心のまわりに回す (時計回り)


def draw_panel_image(ps, fonts, size=None, bg_shape=None, bg_alpha=None, select_shape=None, select_alpha=None, text_scale=None,
                     select_mark=None, arrow_scale=None, inner_ring=None, pings=None, aspect=None, cruise_c=False, minimal=False):
    """(0.1.62) minimal = True: 外と中心の円・区切りの斜線を描かない (エンジン停止中。項目の文字・選び・矢印・スティックの点は残す。本人 12-07)。
    (0.1.61) cruise_c = True なら、CRUISE の項目 (command 'cruise') の文字の下に C を足す (次に入れるクルーズがセンター。
    入れる前にわかるように。ユーザー 2026-12-06)。
    (0.1.36) PanelState の今の階層を、ラジアルのパネルの絵 (PIL の RGBA) にする。
    (0.1.47) bg_shape = 'circle' / 'square' / 'none' (None = PANEL_BG_SHAPE)。
    (0.1.52) bg_alpha = 背景の濃さ 0〜1 (None = PANEL_BG の 4 つ目の値)。
    (0.1.54) select_shape = 選んでいる扇形の辺 'straight' / 'arc' (None = PANEL_SELECT_SHAPE)。
    (0.1.55) select_alpha = 選んでいる扇形の濃さ 0〜1 (None = PANEL_COLOR_SELECT の 4 つ目の値)。
    (0.1.61) text_scale = 文字の大きさの倍率 (None = PANEL_TEXT_SCALE)。select_mark = 'sector' / 'arrow' / 'both'
    (None = PANEL_SELECT_MARK)。arrow_scale = 矢印の長さの倍率 (None = PANEL_ARROW_SCALE)。
    inner_ring = 中心の円の線 (None = PANEL_INNER_RING)。pings = {スロット: 色} 実行中の項目に ping (台形) を出す。
    aspect = 横長の割合 (None = PANEL_ASPECT)。項目の間隔と背景だけを横に広げ、文字・中心の円・矢印・ping は伸ばさない。
    横 S x aspect の絵に描いてから S x S に縮めて返す (テクスチャは正方形のまま)。オーバーレイ側でテクセルの縦横比 aspect を
    掛けて、元の横長に戻す (HudPlateOverlay.panel_request の texel_aspect)。"""
    S = int(size or C.PANEL_TEX_PX)
    ts = max(0.5, min(2.0, float(C.PANEL_TEXT_SCALE if text_scale is None else text_scale)))
    A = max(1.0, min(2.0, float(C.PANEL_ASPECT if aspect is None else aspect)))     # 0.1.61
    W = int(round(S * A))
    img = Image.new('RGBA', (W, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2.0               # 縦の中心 (と、横に広げる前の横の中心)
    cx = W / 2.0              # 0.1.61: 横の中心

    def XA(pts):              # 0.1.61: 正方形のときの点を、横に広げた絵の点にする
        return [(cx + (px - c) * A, py) for px, py in pts]

    def ang_a(deg):           # 0.1.61: 横に広げた絵での、項目への向き [度]
        r = math.radians(deg)
        return math.degrees(math.atan2(math.sin(r) * A, math.cos(r)))

    def paste_sq(sq):         # 0.1.61: 正方形 (S x S) の層を真ん中に重ねる
        img.alpha_composite(sq, (int(round(cx - c)), 0))
    R = S * 0.44              # 外の円
    r_in = S * 0.11           # 中心の円
    r_lab = S * 0.29          # 文字の中心
    lw = max(2, S // 170)
    n = ps.slot_count()
    w = 360.0 / n
    shape = bg_shape or C.PANEL_BG_SHAPE
    bg = C.PANEL_BG
    if bg is not None and bg_alpha is not None:
        bg = tuple(bg[:3]) + (int(round(255 * max(0.0, min(1.0, float(bg_alpha))))),)   # 0.1.52
    if bg is not None and shape == 'square':
        d.rectangle([cx - R * A, c - R, cx + R * A, c + R], fill=bg)
    elif bg is not None and shape != 'none':
        d.ellipse([cx - R * A, c - R, cx + R * A, c + R], fill=bg)
    mark = select_mark if select_mark in PANEL_SELECT_MARKS else C.PANEL_SELECT_MARK
    if ps.selected is not None and int(ps.selected) <= n and mark != 'arrow':
        i = int(ps.selected) - 1
        a0, a1 = i * w - w / 2.0, i * w + w / 2.0
        straight = (select_shape or C.PANEL_SELECT_SHAPE) == 'straight'  # 0.1.54: 外側も内側も、両端の 2 点だけ (直線)
        sel_fill = C.PANEL_COLOR_SELECT
        if select_alpha is not None:                                    # 0.1.55
            sel_fill = tuple(C.PANEL_COLOR_SELECT[:3]) + (int(round(255 * max(0.0, min(1.0, float(select_alpha))))),)
        sel = Image.new('RGBA', (W, S), (0, 0, 0, 0))                  # 0.1.61: 別の層に描いて重ねる (下の背景に足す)
        ImageDraw.Draw(sel).polygon(XA(_panel_ring(c, R, a0, a1, 1 if straight else 24) + _panel_ring(c, r_in, a1, a0, 1 if straight else 12)),
                                    fill=sel_fill)
        img.alpha_composite(sel)
    if ps.selected is not None and int(ps.selected) <= n and n > 1 and mark in ('arrow', 'both'):
        k = max(0.2, min(2.0, float(C.PANEL_ARROW_SCALE if arrow_scale is None else arrow_scale)))
        try:
            sq = Image.new('RGBA', (S, S), (0, 0, 0, 0))
            _panel_draw_arrow(sq, c, (r_lab - S * 0.06) * k, ang_a((int(ps.selected) - 1) * w))   # 0.1.61: 中心から項目の文字の手前まで
            paste_sq(sq)
        except Exception as e:
            print(T('log.panel.panel.03', e=e))
    for slot, col in sorted((pings or {}).items()):                      # 0.1.61: 実行中の項目 (クルーズなど)
        if str(slot).isdigit() and 1 <= int(slot) <= n and n > 1:
            try:
                sq = Image.new('RGBA', (S, S), (0, 0, 0, 0))
                _panel_draw_ping(sq, c, r_in, S * float(C.PANEL_PING_SIZE), ang_a((int(slot) - 1) * w), col)
                paste_sq(sq)
            except Exception as e:
                print(T('log.panel.panel.04', e=e))
    fg = Image.new('RGBA', (W, S), (0, 0, 0, 0))     # 0.1.61: 線と文字の層。最後に重ねる
    d = ImageDraw.Draw(fg)
    if minimal:
        pass                                  # 0.1.62: エンジン停止中は円と斜線なし
    elif C.PANEL_RINGS:
        d.line(XA(_panel_ring(c, R, 0, 360, 96)), fill=C.PANEL_COLOR, width=lw)
        d.ellipse([cx - r_in, c - r_in, cx + r_in, c + r_in], outline=C.PANEL_COLOR, width=lw)
    elif C.PANEL_INNER_RING if inner_ring is None else inner_ring:
        d.ellipse([cx - r_in, c - r_in, cx + r_in, c + r_in], outline=C.PANEL_COLOR, width=lw)   # 0.1.61: 中心の円だけ (横に伸ばさない)
    if n > 1 and not minimal:
        trim = (R - r_in) * max(0.0, min(0.45, float(C.PANEL_DIVIDER_TRIM)))     # 0.1.47: 両端を削る
        r0, r1 = r_in + trim, R - trim
        for i in range(n):
            a = math.radians(i * w - w / 2.0)
            d.line([(cx + r0 * math.sin(a) * A * _panel_dvd_in(a, A, r_in, r0), c - r0 * math.cos(a) * _panel_dvd_in(a, A, r_in, r0)),
                    (cx + r1 * math.sin(a) * A, c - r1 * math.cos(a))],
                   fill=C.PANEL_COLOR, width=lw)
    # 文字 (扇形の幅に収まるまで小さくする)
    max_w = S * 0.30 if n <= 2 else min(S * 0.30, 2.0 * r_lab * math.sin(math.radians(w / 2.0)) * 0.92)
    for i in range(n):
        slot = str(i + 1)
        kind = ps.slot_kind(slot)
        row = ps.table().get(slot) or {}
        color = C.PANEL_COLOR
        if kind == 'back':
            text = 'BACK'
        elif kind == 'error_none':
            text, color = 'NONE', C.PANEL_COLOR_ERROR
        elif kind in ('hidden', 'dead'):
            text, color = '', C.PANEL_COLOR_DIM     # 0.1.61: エンジンを止めている間は文字も出さない (0.1.67: 'dead' は選べるだけ)
        elif kind in ('none', 'rest'):
            text, color = str(row.get('label', kind.upper())), C.PANEL_COLOR_DIM
        else:
            text = str(row.get('label', slot))
            if cruise_c and row.get('command') == 'cruise':
                text = text + '\n' + 'C'          # 0.1.61: センタークルーズになる (クルーズ中でも)
        text = text.upper().replace('\\N', '\n')     # 0.1.61: 改行。JSON の "\n" (本当の改行) か、文字の \n (バックスラッシュと n) で行を分ける
        lines = [t.strip() for t in text.split('\n')][:3] or ['']   #   3 行まで
        glyph = panel_label_glyph(ps, row) if kind not in ('back', 'error_none', 'hidden', 'dead') else None   # 0.1.46: パッドの印 (0.1.64: 隠す項目は印も出さない)
        if glyph:
            tok = '{btn:' + glyph + '}'
            if getattr(ps, 'glyph_side', 'left') == 'right':
                lines[-1] = lines[-1] + ' ' + tok
            else:
                lines[0] = tok + ' ' + lines[0]
        fs = int(S * 0.066 * ts)                        # 0.1.61: 倍率
        nl = len(lines)
        while True:
            meas = [_panel_label_runs(fonts, t, fs) for t in lines]   # 各行 (runs, 幅, 上, 下)
            tri = fs * 0.55 if kind == 'folder' else 0.0     # フォルダの印 (▸ を描く。HUD のフォントに '>' が無いので図形で。最後の行の右)
            widest = max(m[1] + (tri * 1.4 if j == nl - 1 else 0.0) for j, m in enumerate(meas))
            pitch = fs * 1.15
            if (widest <= max_w and pitch * nl <= S * 0.20) or fs <= 10:
                break
            fs -= 2
        if n == 1:
            x, y = cx, c - (r_in + R) / 2.0
        else:
            a = math.radians(i * w)
            k = 1.08 if n > 4 else 0.92                  # 項目が少ないと扇形が広いので、文字を少し内側へ
            x, y = cx + r_lab * math.sin(a) * k * A, c - r_lab * math.cos(a) * k   # 0.1.61: 横は A 倍に広げる
        for j, (runs, tw, top, bot) in enumerate(meas):
            ly = y + (j - (nl - 1) / 2.0) * pitch        # 行の中心 (全体の真ん中が y)
            tri_j = tri if j == nl - 1 else 0.0
            x0 = x - (tw + tri_j * 1.4) / 2.0
            rx = x0
            for t, f, adv in runs:                       # 0.1.46: 文字と印を順に描く (上下は行の真ん中にそろえる)
                d.text((rx, ly - (top + bot) / 2.0), t, font=f, fill=color)
                rx += adv
            if tri_j:
                tx = x0 + tw + tri_j * 0.4
                d.polygon([(tx, ly - tri_j / 2.0), (tx + tri_j, ly), (tx, ly + tri_j / 2.0)], fill=color)
    # 上に今の階層 (区切りは '/'。HUD のフォントに '>' が無い)
    crumb = ' / '.join(ps.stack).upper()
    font = fonts.get(C.HUD_TEXT_FONT, int(S * 0.045 * ts))
    tw, th = _panel_text_size(font, crumb)
    d.text((cx - tw / 2.0, S * 0.005), crumb, font=font, fill=C.PANEL_COLOR)
    img.alpha_composite(fg)
    if W != S:
        img = img.resize((S, S), Image.LANCZOS)     # 0.1.61: テクスチャは正方形。オーバーレイのテクセルの縦横比で横長に戻す
    return img


def _panel_dvd_in(a, A, r_in, r0):
    """(0.1.61) 境目の線の内側の端を、横に広げても中心の円 (伸ばさない) の外に保つための倍率 (横に広げない向きでは 1)。"""
    sx, sy = math.sin(a) * A, math.cos(a)
    m = math.hypot(sx, sy)
    if m <= 1e-6:
        return 1.0
    return max(1.0, (r_in * 1.15) / (r0 * m)) if r0 * m < r_in * 1.15 else 1.0
