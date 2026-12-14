# -*- coding: utf-8 -*-
"""
OVR_VC/vc_version.py ― システム名とバージョン (配るたびに APP_VERSION を上げる場所)

(0.1.75) _joystick.py から動かした (中身は変えていない)。配るたびに上げる APP_VERSION はここ。
"""

# ==============================================================================
# システム名とバージョン ― 起動時にコンソール (CMD) へ表示。HUD は起動時に中央へ大きく出して消し (HUD_SPLASH_*)、
#   小さなバージョン表記を通知の段 (Bマーク) の数段上 = HUD の右上の端に常に出す (HUD_VERSION_*)
#   変更を配るたびに APP_VERSION を上げる (他の LLM・チャットで作業したときも上げること)。
#   HUD は Hornet フォント (英数字のみ) で描くので、英数字と記号だけで書く。
# ==============================================================================
APP_NAME = 'SteamVR Virtual Cockpit'       # システム名 (steam-vr-wheel を元にした操縦桿 + スロットル + HUD)。
                                           #   SACC が設計の元。仮想の物理スイッチを押すような仕組みは (今のところ) 無い
APP_VERSION = '0.1.103'                     # このプログラムの版 (変更を配るたびに上げる)
APP_BASE_VERSION = '2.5.4a'                # 元にした steam-vr-wheel の版


def app_version_text():
    """'SteamVR Virtual Cockpit v0.1.0 (steam-vr-wheel 2.5.4a)' のような1行 (コンソール用)。"""
    return '{} v{} (steam-vr-wheel {})'.format(APP_NAME, APP_VERSION, APP_BASE_VERSION)


def app_version_short():
    """'V0.1.1' (HUD の右上の表記用。システム名は起動時の表示にだけ出す)。"""
    return 'V{}'.format(APP_VERSION)
