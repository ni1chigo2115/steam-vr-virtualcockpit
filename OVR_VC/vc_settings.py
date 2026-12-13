# -*- coding: utf-8 -*-
"""
vc_settings.py (0.1.72 2026-12-12): プロファイルの settings に書ける設定の一覧 (表)。1 つの設定の情報をここに集める。
データ (表) と、users/ の設定ファイルの読み書き・設定の読み方 (0.1.78 で vc_usersettings.py をここへ統合)。
読むのは標準ライブラリだけ (0.1.78 で vc_paths.py の users/ の置き場所もここへ)。Python 3.5 で動く書き方。

  (0.1.35) VC コンソール (vc_gui.py) の設定の一覧 SETTING_SPECS は、この表から作る (表が正本)。
  本体 (_joystick.py) はまだ今までどおり、[CONFIG] の変数と STARTUP_SETTINGS / DRIVE_ASSIST_SETTINGS / ENGINE_SETTINGS が動きを決める。
  tools/check_settings.py が、この表と本体が食い違っていないか CI で確かめる (違えば NG)。表の行の並びは、VC コンソールの表示順になる。
  画面に出す題と説明は言語ファイル (lang/vc_*.json) の setting.<キー>.title / .help が正本で、この表には持たない。

  列 (SETTINGS の 1 行 = 1 つの設定):
    key     プロファイルの settings のキー (例 'brake.max')
    var     [CONFIG] の変数名 (本体にその変数が無い設定は None)
    kind    'float' / 'int' / 'bool' / 'choice' / 'text' / 'floatnull' (数か null) / ほか (GUI が決める形)
    default 既定値 (書かなかったときの値)。null が既定なら None
    lo, hi  数の下限・上限 (無ければ None)
    choices 選べる値 (choice の形。無ければ None)
    step    GUI の矢印で動かす刻み (無ければ None)
    where   いつ効くか: 'startup' = HUD を作るとき (HUD REBOOT で効く) / 'startup_live' = その場で効く起動時の設定 /
            'drive' = 操縦の設定 (読み込みで効く) / 'engine' = エンジンの設定 / 'profile' = 上のどれでもない (本体の別の場所で読む)
"""
import io
import json
import os
import shutil

KEY, VAR, KIND, DEFAULT, LO, HI, CHOICES, STEP, WHERE = range(9)

SETTINGS = [
    ('throttle.mode', 'THROTTLE_MODE', 'choice', 'A', None, None, ['A', 'B'], None, 'drive'),
    ('throttle.b_center_neutral', 'THROTTLE_B_CENTER_NEUTRAL', 'bool', True, None, None, None, None, 'drive'),
    ('brake.method', 'BRAKE_METHOD', 'choice', 'pseudo', None, None, ['pseudo', 'axis', 'button'], None, 'drive'),
    ('brake.max', 'BRAKE_MAX', 'float', 1.0, 0.0, 1.0, None, 0.05, 'drive'),
    ('brake.curve', 'BRAKE_CURVE', 'float', 1.0, 0.2, 5.0, None, 0.1, 'drive'),
    ('brake.smooth_sec', 'BRAKE_SMOOTH_SEC', 'float', 0.08, 0.0, 1.0, None, 0.01, 'drive'),
    ('brake.start', 'BRAKE_START', 'float', 0.1, 0.0, 0.9, None, 0.01, 'drive'),
    ('brake.full', 'BRAKE_FULL', 'float', 0.95, 0.1, 1.0, None, 0.01, 'drive'),
    ('brake.axis', 'BRAKE_AXIS', 'choice', 'HID_USAGE_SL1', None, None, ['HID_USAGE_X', 'HID_USAGE_Y', 'HID_USAGE_Z', 'HID_USAGE_RX', 'HID_USAGE_RY', 'HID_USAGE_RZ', 'HID_USAGE_SL0', 'HID_USAGE_SL1'], None, 'drive'),
    ('brake.button', 'BRAKE_BUTTON', 'int', 28, 1, 128, None, 1, 'drive'),
    ('brake.button_on', 'BRAKE_BUTTON_ON', 'float', 0.5, 0.0, 1.0, None, 0.05, 'drive'),
    ('panel.double_click_sec', 'PANEL_DOUBLE_CLICK_SEC', 'float', 0.4, 0.1, 1.5, None, 0.05, 'drive'),
    ('cruise.double_tilt_sec', 'CRUISE_DOUBLE_TILT_SEC', 'float', 0.6, 0.1, 1.5, None, 0.05, 'drive'),
    ('cruise.exit_on_move', 'CRUISE_EXIT_ON_MOVE', 'floatnull', None, 0.0, 1.0, None, 0.01, 'drive'),
    ('cruise.adjust', 'CRUISE_ADJUST', 'choice', 'temporary', None, None, ['temporary', 'set', 'locked'], None, 'drive'),
    ('cruise.travel_cut', 'CRUISE_TRAVEL_CUT', 'float', 0.0, 0.0, 90.0, None, 5.0, 'drive'),
    ('cruise.travel_cut_center', 'CRUISE_TRAVEL_CUT_CENTER', 'float', 0.0, 0.0, 90.0, None, 5.0, 'drive'),
    ('stick.anti_deadzone_x', 'STICK_ANTI_DEADZONE_X', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.anti_deadzone_y', 'STICK_ANTI_DEADZONE_Y', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.anti_deadzone_z', 'STICK_ANTI_DEADZONE_Z', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('throttle.anti_deadzone', 'THROTTLE_ANTI_DEADZONE', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.adz_buffer', 'STICK_ADZ_BUFFER', 'float', 0.02, 0.0, 0.2, None, 0.005, 'drive'),
    ('stick.deadzone_x', 'STICK_DEADZONE_X', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.deadzone_y', 'STICK_DEADZONE_Y', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.deadzone_z', 'STICK_DEADZONE_Z', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.ramp_min_x', 'STICK_RAMP_MIN_X', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.ramp_min_y', 'STICK_RAMP_MIN_Y', 'float', 0.0, 0.0, 0.5, None, 0.01, 'drive'),
    ('stick.ramp_max_x', 'STICK_RAMP_MAX_X', 'float', 1.0, 0.5, 1.0, None, 0.01, 'drive'),
    ('stick.ramp_max_y', 'STICK_RAMP_MAX_Y', 'float', 1.0, 0.5, 1.0, None, 0.01, 'drive'),
    ('stick.max_angle_x', 'STICK_MAX_ANGLE_X', 'float', 60.0, 10.0, 120.0, None, 1.0, 'drive'),
    ('stick.max_angle_y', 'STICK_MAX_ANGLE_Y', 'float', 60.0, 10.0, 120.0, None, 1.0, 'drive'),
    ('stick.max_angle_z', 'STICK_MAX_ANGLE_Z', 'float', 60.0, 10.0, 120.0, None, 1.0, 'drive'),
    ('throttle.sensitivity', 'THROTTLE_SENSITIVITY', 'float', 1.4, 0.3, 5.0, None, 0.1, 'drive'),
    ('throttle.accel_threshold', 'THROTTLE_ACCEL_THRESHOLD', 'float', 0.018, 0.0, 0.2, None, 0.002, 'drive'),
    ('throttle.rxry_output', 'THROTTLE_RXRY_OUTPUT', 'bool', True, None, None, None, None, 'drive'),
    ('view.ref', 'VIEW_REF', 'choice', 'hud', None, None, ['hud', 'room'], None, 'drive'),
    ('view.range_yaw_deg', 'VIEW_RANGE_YAW_DEG', 'float', 90.0, 10.0, 180.0, None, 5.0, 'drive'),
    ('view.range_pitch_deg', 'VIEW_RANGE_PITCH_DEG', 'float', 60.0, 10.0, 90.0, None, 5.0, 'drive'),
    ('view.deadzone_deg', 'VIEW_DEADZONE_DEG', 'float', 3.0, 0.0, 30.0, None, 0.5, 'drive'),
    ('view.invert_x', 'VIEW_INVERT_X', 'bool', False, None, None, None, None, 'drive'),
    ('view.invert_y', 'VIEW_INVERT_Y', 'bool', False, None, None, None, None, 'drive'),
    ('view.double', 'VIEW_DOUBLE', 'choice', 'button', None, None, ['button', 'key', 'off'], None, 'drive'),
    ('view.double_button', 'VIEW_DOUBLE_BUTTON', 'int', 10, 1, 128, None, 1, 'drive'),
    ('view.double_key', 'VIEW_DOUBLE_KEY', 'choice', 'V', None, None, ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'A', 'APOSTROPHE', 'B', 'BACKSLASH', 'BACKSPACE', 'C', 'CAPSLOCK', 'COMMA', 'D', 'DELETE', 'DOWN', 'E', 'END', 'ENTER', 'EQUALS', 'ESC', 'F', 'F1', 'F10', 'F11', 'F12', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'G', 'GRAVE', 'H', 'HOME', 'I', 'INSERT', 'J', 'K', 'L', 'LALT', 'LBRACKET', 'LCTRL', 'LEFT', 'LSHIFT', 'M', 'MINUS', 'N', 'NUMPAD0', 'NUMPAD1', 'NUMPAD2', 'NUMPAD3', 'NUMPAD4', 'NUMPAD5', 'NUMPAD6', 'NUMPAD7', 'NUMPAD8', 'NUMPAD9', 'NUMPAD_DIVIDE', 'NUMPAD_ENTER', 'NUMPAD_MINUS', 'NUMPAD_MULTIPLY', 'NUMPAD_PERIOD', 'NUMPAD_PLUS', 'O', 'P', 'PERIOD', 'PGDN', 'PGUP', 'Q', 'R', 'RALT', 'RBRACKET', 'RCTRL', 'RIGHT', 'RSHIFT', 'S', 'SEMICOLON', 'SLASH', 'SPACE', 'T', 'TAB', 'U', 'UP', 'V', 'W', 'X', 'Y', 'Z'], None, 'drive'),
    ('dpad.buttons', None, 'intlist4_or_null', None, None, None, None, None, 'profile'),
    ('input.trigger_half', None, 'float', 0.25, 0.0, 1.0, None, 0.01, 'profile'),
    ('input.trigger_full', None, 'float', 0.9, 0.0, 1.0, None, 0.01, 'profile'),
    ('input.trigger_release', None, 'float', 0.1, 0.0, 1.0, None, 0.01, 'profile'),
    ('input.trigger_half_delay', None, 'float', 0.15, 0.0, 1.0, None, 0.01, 'profile'),
    ('input.trigger_haptic', None, 'bool', True, None, None, None, None, 'profile'),
    ('input.trigger_mode', None, 'choice', 'lock', None, None, ['lock', 'both', 'switch'], None, 'profile'),
    ('input.trigger_button_from', None, 'choice', 'analog', None, None, ['analog', 'steamvr'], None, 'profile'),
    ('panel.bg_shape', 'PANEL_BG_SHAPE', 'choice', 'circle', None, None, ['circle', 'square', 'none'], None, 'drive'),
    ('panel.bg_alpha', 'PANEL_BG_ALPHA', 'float', 0.43, 0.0, 1.0, None, 0.05, 'drive'),
    ('panel.tilt_deg', 'PANEL_TILT_DEG', 'float', 0.0, -30.0, 80.0, None, 1.0, 'drive'),
    ('panel.side_offset_m', 'PANEL_SIDE_OFFSET_M', 'float', 0.1, 0.0, 0.5, None, 0.005, 'drive'),
    ('panel.below_gap_m', 'PANEL_BELOW_HUD_GAP_M', 'float', 0.02, -0.3, 0.5, None, 0.005, 'drive'),
    ('panel.width_m', 'PANEL_OVERLAY_WIDTH_M', 'float', 0.16, 0.05, 0.5, None, 0.01, 'drive'),
    ('panel.text_scale', 'PANEL_TEXT_SCALE', 'float', 1.0, 0.5, 2.0, None, 0.05, 'drive'),
    ('hud.window_scale', 'HUD_WINDOW_SCALE', 'float', 1.0, 0.3, 1.5, None, 0.02, 'drive'),
    ('hud.window_width_scale', 'HUD_WINDOW_WIDTH_SCALE', 'float', 1.0, 0.3, 2.0, None, 0.02, 'drive'),
    ('hud.mode', None, 'choice', 'fakefar', None, None, ['fakefar', 'far', 'plate'], None, 'profile'),
    ('panel.stick_deadzone', 'PANEL_STICK_DEADZONE', 'float', 0.6, 0.2, 0.95, None, 0.01, 'drive'),
    ('panel.stick_release', 'PANEL_STICK_RELEASE', 'float', 0.45, 0.1, 0.9, None, 0.01, 'drive'),
    ('panel.select_alpha', 'PANEL_SELECT_ALPHA', 'float', 0.78, 0.0, 1.0, None, 0.05, 'drive'),
    ('config.exec', 'CONFIG_EXEC', 'choice', 'flick', None, None, ['flick', 'hold'], None, 'drive'),
    ('config.flick_return_sec', 'CONFIG_FLICK_RETURN_SEC', 'float', 0.25, 0.05, 1.0, None, 0.01, 'drive'),
    ('config.hold_exec_sec', 'CONFIG_HOLD_EXEC_SEC', 'float', 1.5, 0.3, 5.0, None, 0.1, 'drive'),
    ('panel.select_shape', 'PANEL_SELECT_SHAPE', 'choice', 'straight', None, None, ['straight', 'arc'], None, 'drive'),
    ('panel.select_mark', 'PANEL_SELECT_MARK', 'choice', 'both', None, None, ['sector', 'arrow', 'both'], None, 'drive'),
    ('panel.bg_hide_engine_off', 'PANEL_BG_HIDE_ENGINE_OFF', 'bool', False, None, None, None, None, 'drive'),
    ('panel.inner_ring', 'PANEL_INNER_RING', 'bool', True, None, None, None, None, 'drive'),
    ('panel.stick_dot', 'PANEL_STICK_DOT', 'bool', True, None, None, None, None, 'drive'),
    ('panel.aspect', 'PANEL_ASPECT', 'float', 1.15, 1.0, 2.0, None, 0.05, 'drive'),
    ('panel.arrow_scale', 'PANEL_ARROW_SCALE', 'float', 1.0, 0.2, 2.0, None, 0.05, 'drive'),
    ('panel.tilt_exec', 'PANEL_TILT_EXEC', 'choice', 'centre', None, None, ['centre', 'threshold'], None, 'drive'),
    ('panel.tilt_exec_min', 'PANEL_TILT_EXEC_MIN', 'float', 0.8, 0.5, 0.98, None, 0.01, 'drive'),
    ('panel.rearm_margin', 'PANEL_TILT_REARM_MARGIN', 'float', 0.05, 0.0, 0.2, None, 0.01, 'drive'),
    ('panel.slide_exec', 'PANEL_TILT_SLIDE_EXEC', 'bool', False, None, None, None, None, 'drive'),
    ('config.flick_min', 'CONFIG_FLICK_MIN', 'float', 0.8, 0.5, 1.0, None, 0.01, 'drive'),
    ('config.flick_back', 'CONFIG_FLICK_BACK', 'float', 0.75, 0.3, 0.95, None, 0.01, 'drive'),
    ('panel.glyph_side', None, 'choice', 'left', None, None, ['left', 'right', 'off'], None, 'profile'),
    ('panel.glyph_map', None, 'glyphmap', {'1': 'A', '2': 'B', '3': 'X', '4': 'Y', '5': 'LB', '6': 'RB', '7': 'VIEW', '8': 'MENU', '9': 'LS', '10': 'RS'}, None, None, None, None, 'profile'),
    ('hud.board_dist_m', 'HUD_PLATE_POS', 'float', 0.55, 0.3, 2.0, None, 0.01, 'startup'),
    ('hud.mnvr_text', 'HUD_BMARK_TEXT', 'text', 'MNVR', None, None, None, None, 'startup'),
    ('hud.brake_text', 'HUD_BRAKE_TEXT', 'text', 'BRAKE', None, None, None, None, 'startup'),
    ('hud.mnvr_hold_sec', 'HUD_MNVR_HOLD_SEC', 'float', 1.5, 0.0, 10.0, None, 0.1, 'startup_live'),
    ('hud.brake_hold_sec', 'HUD_BRAKE_HOLD_SEC', 'float', 0.3, 0.0, 10.0, None, 0.1, 'startup_live'),
    ('hud.depth_distance_m', 'HUD_DEPTH_DISTANCE_M', 'float', 20.0, 0.0, 200.0, None, 1.0, 'startup'),
    ('hud.fakefar_dist_m', 'HUD_FAKEFAR_DIST_M', 'float', 0.56, 0.0, 5.0, None, 0.01, 'startup_live'),
    ('hud.far_window_clip', 'HUD_FAR_WINDOW_CLIP', 'bool', True, None, None, None, None, 'startup_live'),
    ('hud.part_angle_scale', 'HUD_PART_ANGLE_SCALE', 'float', 0.7, 0.3, 1.5, None, 0.01, 'startup'),
    ('hud.scale', 'HUD_SCALE', 'float', 0.85, 0.4, 1.5, None, 0.01, 'startup'),
    ('hud.row_bg_alpha', 'HUD_PANEL_ALPHA', 'float', 0.35, 0.0, 1.0, None, 0.05, 'startup'),
    ('hud.clock', 'HUD_CLOCK_ENABLED', 'bool', True, None, None, None, None, 'startup'),
    ('hud.clock_tenths', 'HUD_CLOCK_TENTHS', 'bool', True, None, None, None, None, 'startup'),
    ('hud.version_show', 'HUD_VERSION_SHOW', 'bool', True, None, None, None, None, 'startup'),
    ('hud.splash_sec', 'HUD_SPLASH_SEC', 'float', 5.0, 0.0, 30.0, None, 0.5, 'startup'),
    ('hud.log', 'HUD_LOG_ENABLED', 'bool', True, None, None, None, None, 'startup'),
    ('hud.ind_sec', 'HUD_IND_SEC', 'float', 2.0, 0.0, 60.0, None, 0.5, 'startup_live'),
    ('hud.bank_scale', 'HUD_BANK_SCALE', 'bool', True, None, None, None, None, 'startup'),
    ('engine.double_sec', 'ENGINE_DOUBLE_SEC', 'float', 0.6, 0.2, 2.0, None, 0.05, 'drive'),
    ('engine.start_off', None, 'bool', False, None, None, None, None, 'engine'),
    ('engine.reboot_on_start', None, 'bool', False, None, None, None, None, 'engine'),
    ('engine.off_pad', None, 'bool', False, None, None, None, None, 'engine'),
    ('engine.off_allow_all', None, 'bool', False, None, None, None, None, 'engine'),
    ('engine.keep_window', None, 'bool', True, None, None, None, None, 'engine'),
    ('engine.boot_once', None, 'bool', False, None, None, None, None, 'engine'),
    ('hud.boot_sequence', 'HUD_BOOT_SEQUENCE', 'bool', True, None, None, None, None, 'startup'),
    ('hud.mnvr_buttons', None, 'intlist_or_null', None, None, None, None, None, 'profile'),
    ('hud.bank_wide', 'HUD_BANK_WIDE', 'bool', False, None, None, None, None, 'startup'),
    ('hud.bank_center', 'HUD_BANK_CENTER', 'bool', True, None, None, None, None, 'startup'),
    ('hud.bank_radius_deg', 'HUD_BANK_RADIUS_DEG', 'float', 11.8, 5.0, 25.0, None, 0.1, 'startup'),
    ('hud.indicator_wide_x_deg', 'HUD_INDICATOR_WIDE_X_DEG', 'float', -12.7, -30.0, 0.0, None, 0.1, 'startup'),
    ('hud.indicator_wide_y_deg', 'HUD_INDICATOR_WIDE_Y_DEG', 'float', -10.0, -30.0, 10.0, None, 0.1, 'startup'),
    ('hud.debug_crosshair', 'HUD_DEBUG_CROSSHAIR', 'bool', True, None, None, None, None, 'startup_live'),
    ('hud.crosshair_gap_px', 'HUD_CROSSHAIR_GAP_PX', 'float', 30.0, 0.0, 50.0, None, 1.0, 'startup_live'),
    ('hud.crosshair_dot', 'HUD_CROSSHAIR_DOT', 'bool', True, None, None, None, None, 'startup_live'),
    ('hud.crosshair_dot_px', 'HUD_CROSSHAIR_DOT_PX', 'float', 4.833, 1.0, 20.0, None, 1.0, 'startup_live'),
    ('exp.cruise', 'CRUISE_MODE_ENABLED', 'bool', True, None, None, None, None, 'startup_live'),
    ('exp.panel_press_sec', 'PANEL_PRESS_SEC', 'float', 0.1, 0.02, 1.0, None, 0.01, 'startup_live'),
    ('exp.config_gesture_sec', 'CONFIG_GESTURE_SEC', 'float', 1.5, 0.5, 5.0, None, 0.1, 'startup_live'),
    ('exp.joy_legacy_scaling', 'JOY_LEGACY_SCALING', 'bool', False, None, None, None, None, 'startup_live'),
    ('exp.joy_align_to_grab_heading', 'JOY_ALIGN_TO_GRAB_HEADING', 'bool', True, None, None, None, None, 'startup_live'),
    ('exp.hud_opacity', 'HUD_OPACITY', 'float', 0.85, 0.1, 1.0, None, 0.05, 'startup'),
    ('exp.hud_softness', 'HUD_SOFTNESS', 'float', 0.15, 0.0, 1.0, None, 0.05, 'startup'),
    ('exp.hud_render_scale', 'HUD_RENDER_SCALE', 'float', 1.5, 0.5, 3.0, None, 0.1, 'startup'),
    ('exp.hud_glow_strength', 'HUD_GLOW_STRENGTH', 'float', 0.35, 0.0, 1.0, None, 0.05, 'startup'),
    ('exp.hud_font_test', 'HUD_FONT_TEST', 'bool', True, None, None, None, None, 'startup'),
    ('exp.throttle_limiter', 'THROTTLE_ACCELERATOR_LIMITTER', 'bool', True, None, None, None, None, 'startup_live'),
    ('exp.throttle_limit_ratio', 'THROTTLE_ACCEL_LIMIT_RATIO', 'float', 0.8, 0.1, 1.0, None, 0.01, 'startup_live'),
    ('exp.panel_hide_right_in_pov', 'PANEL_HIDE_RIGHT_IN_POV', 'bool', False, None, None, None, None, 'startup_live'),
    ('debug.keys', None, 'bool', False, None, None, None, None, 'profile'),
]

BY_KEY = dict((row[KEY], row) for row in SETTINGS)


def keys_where(where):
    """where が同じ設定のキーの一覧 (表の順)。"""
    return [row[KEY] for row in SETTINGS if row[WHERE] == where]


# ==============================================================================
# (0.1.78) users/ の置き場所を決める (旧 vc_paths.py)
#   コクピット本体・VC コンソール (vc_gui.py)・言語 (vc_lang.py) が、ここで決めた 1 か所を共有する。

# ==============================================================================
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
MIGRATED_MARK = '.migrated_from_app_users'

CONFIG_NAME = 'Config'
PANEL_NAME = 'Panel'
CONFIG_MARK = '.migrated_from_profiles'

_state = {'dir': None, 'notes': []}


def _top_dir():
    """最上位の users/ の場所。パッケージの 1 つ上が app/ ならその 1 つ上、そうでなければパッケージの 1 つ上 (旧い置き場所と同じ)。"""
    parent = os.path.dirname(PACKAGE_DIR)
    if os.path.basename(parent).lower() == 'app':
        return os.path.join(os.path.dirname(parent), 'users')
    return os.path.join(parent, 'users')


def legacy_dir():
    """旧い置き場所 (パッケージの 1 つ上の users/)。"""
    return os.path.join(os.path.dirname(PACKAGE_DIR), 'users')


def fallback_dir():
    return os.path.join(PACKAGE_DIR, 'media', 'users')


def candidates():
    """候補の順 (重なりは除く)。"""
    out = []
    for d in (_top_dir(), legacy_dir(), fallback_dir()):
        if d not in out:
            out.append(d)
    return out


def _copy_missing(src, dst):
    """src の中身を dst へ。dst に無いファイルだけ写す。写した数を返す。"""
    n = 0
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target = dst if rel == '.' else os.path.join(dst, rel)
        if not os.path.isdir(target):
            os.makedirs(target)
        for fn in files:
            to = os.path.join(target, fn)
            if not os.path.exists(to):
                shutil.copy2(os.path.join(root, fn), to)
                n += 1
    return n


def _migrate(top, old):
    """最上位 top に旧い old の中身を 1 回だけ写す。印があれば何もしない。"""
    mark = os.path.join(top, MIGRATED_MARK)
    if os.path.exists(mark):
        return
    n = _copy_missing(old, top)
    with io.open(mark, 'w', encoding='utf-8', newline='\n') as f:
        f.write(u'copied from ' + old + u'\n')
    _state['notes'].append("[Users] {} のファイル {} 個を {} へ写しました (元は残してあります)".format(old, n, top))


def _migrate_config(base):
    """users/profiles/ (0.1.69 まで) の中身を users/Config/ へ 1 回だけ写す (元は残す)。"""
    old = os.path.join(base, 'profiles')
    new = os.path.join(base, CONFIG_NAME)
    if not os.path.isdir(old) or os.path.exists(os.path.join(new, CONFIG_MARK)):
        return
    n = _copy_missing(old, new)
    with io.open(os.path.join(new, CONFIG_MARK), 'w', encoding='utf-8', newline='\n') as f:
        f.write(u'copied from ' + old + u'\n')
    _state['notes'].append("[Users] {} のファイル {} 個を {} へ写しました (元は残してあります)".format(old, n, new))


def users_dir():
    """使う users/ の場所 (無ければ作る)。どれも使えなければ None。決めた結果は覚えて、以後は同じ場所を返す。"""
    if _state['dir'] is not None:
        return _state['dir']
    top, old = _top_dir(), legacy_dir()
    chosen = None
    for d in candidates():
        try:
            if not os.path.isdir(d):
                os.makedirs(d)
            if not os.access(d, os.W_OK):
                raise OSError('書き込めません')
            if d == top and top != old and os.path.isdir(old):
                _migrate(top, old)
            _migrate_config(d)
            chosen = d
            break
        except Exception as e:
            _state['notes'].append("[Users] {} を使えません ({}): 次の候補へ".format(d, e))
            continue
    _state['dir'] = chosen
    if chosen is not None:
        _state['notes'].append("[Users] 設定の置き場所: {}".format(chosen))
    return chosen


def notes():
    """決めたときの知らせ (ログに出す 1 行ずつ)。users_dir() を呼んだ後に読む。"""
    return list(_state['notes'])


def reset_for_test():
    _state['dir'] = None
    del _state['notes'][:]


# --- プロファイル本体 (Panel/) と上書き (Config/) --------------------------------------------------------------------
def config_dir():
    """コンフィグのメニューで変えた値の上書きの置き場 (users/Config/)。users/ が使えなければ None。"""
    d = users_dir()
    return os.path.join(d, CONFIG_NAME) if d else None


def panel_dir(create=False):
    """プロファイル本体の置き場 (users/Panel/)。GUI の保存先。create = True なら作る。users/ が使えなければ None。"""
    d = users_dir()
    if not d:
        return None
    p = os.path.join(d, PANEL_NAME)
    if create and not os.path.isdir(p):
        os.makedirs(p)
    return p


def sample_dir():
    """コード同梱の見本のプロファイルの置き場 (OVR_VC/profiles/)。読むだけ。"""
    return os.path.join(PACKAGE_DIR, 'profiles')


def profile_dirs():
    """プロファイルを探す順 (users/Panel/ が先、見本が後)。"""
    out = []
    p = panel_dir()
    if p:
        out.append(p)
    out.append(sample_dir())
    return out


def profile_path(name):
    """プロファイルのファイル名 (またはフルパス) から、実際にあるファイルの場所を返す。無ければ None。"""
    if not name:
        return None
    if os.path.isabs(name):
        return name if os.path.exists(name) else None
    base = os.path.basename(str(name))
    for d in profile_dirs():
        p = os.path.join(d, base)
        if os.path.exists(p):
            return p
    return None


def profile_names():
    """選べるプロファイルのファイル名 (Panel/ と見本の合わせ。同じ名前は 1 つ)。名前順。"""
    seen = {}
    for d in profile_dirs():
        try:
            for fn in os.listdir(d):
                if fn.lower().endswith('.json') and fn.lower() not in seen:
                    seen[fn.lower()] = fn
        except Exception:
            continue
    return sorted(seen.values(), key=lambda x: x.lower())


def is_profile_dir(d):
    """d が プロファイルの置き場 (Panel/ か見本) か。"""
    try:
        nd = os.path.normcase(os.path.abspath(d))
        return any(nd == os.path.normcase(os.path.abspath(x)) for x in profile_dirs())
    except Exception:
        return False


# ==============================================================================
# (0.1.78) ここから下: users/ の設定ファイルの読み書き (旧 vc_usersettings.py) と、設定の読み方
#   上の表 (データ) と同じファイルにまとめた (本人 12-13: 設定まわりは分けすぎ)。表は上、関数は下。
# ==============================================================================
# --- (0.1.43) ユーザーの設定ファイル (users/) ------------------------------------------------------------------
# 01 の 3.5: 変えた設定は自動でユーザーの JSON に保存し、以後それを使う。置き場所は py が決める (最上位の users/、無ければ旧い app/users/ から写す、書けなければ media/users/)。
#   users/Config/<プロファイルのファイル名>  {"format": "vc-user-settings", "format_version": 1, "settings": {...}}
#       プロファイルの settings に重ねる (プロファイルのファイルは書き換えない)。コンフィグメニューの「既定に戻す」でキーを消す。
#   users/vc_user.json  プロファイルによらない設定 ('hud.mode' など)。
_users_noted = [False]   # 置き場所を決めた知らせを 1 回だけ出す


def _users_dir():
    """(0.1.70) users/ の置き場所。決める所は py の 1 か所 (VC コンソールと言語も同じ場所を使う)。"""
    d = users_dir()
    if not _users_noted[0]:
        _users_noted[0] = True
        for line in notes():
            print(line)
    return d


def _user_json_path(kind, profile_path=None):
    d = _users_dir()
    if d is None:
        return None
    if kind == 'profile':
        return os.path.join(d, CONFIG_NAME, os.path.basename(profile_path or 'none.json'))   # (0.1.70) users/profiles/ → users/Config/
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


# (0.1.73) エンジンの設定の既定は py の表から作る (where = engine の行)。0.1.72 までの手書きの説明は次のとおり:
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
ENGINE_SETTINGS = dict((r[KEY], r[DEFAULT]) for r in SETTINGS if r[WHERE] == 'engine')

# --- (0.1.76) 設定の読み方 (ブレーキ・クルーズ・視点などの選べる値と、プロファイルの settings を読む関数)。_joystick の DriveAssist とコンフィグ (vc_panel) が使う ---
VIEW_REFS = ('hud', 'room')
VIEW_DOUBLES = ('button', 'key', 'off')
THROTTLE_MODES = ('A', 'B')
BRAKE_METHODS = ('pseudo', 'axis', 'button')
BRAKE_AXES = ('HID_USAGE_X', 'HID_USAGE_Y', 'HID_USAGE_Z', 'HID_USAGE_RX', 'HID_USAGE_RY', 'HID_USAGE_RZ', 'HID_USAGE_SL0', 'HID_USAGE_SL1')
CRUISE_ADJUSTS = ('temporary', 'set', 'locked')

# (0.1.73) 一覧は py の表から作る (where = drive の行)。(settings の名前, [CONFIG] の変数名, 種類, 下限, 上限, 選べる値)。
#   表の種類 'floatnull' は、ここでは 'float_or_none'。各設定の説明は言語ファイル (setting.<キー>.help)。
DRIVE_ASSIST_SETTINGS = [(r[KEY], r[VAR], 'float_or_none' if r[KIND] == 'floatnull' else r[KIND],
                          r[LO], r[HI], r[CHOICES])
                         for r in SETTINGS if r[WHERE] == 'drive']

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
