# -*- coding: utf-8 -*-
"""
VC コンソール (vc_gui.py): PC の画面に出す設定とログの窓。別プロセスで動く。

■ これは何か
  - 古い configurator.py (wxPython) を広げた窓。ログ・設定・プロファイル・パネルを 1 つの窓にまとめる。
  - ジョイスティック本体 (_joystick.py の 60 Hz のループ) とは別のプロセス。ここで止まっても本体には触れない。
  - Python 3.5 / wxPython 4.0.x で動く書き方だけを使う (f 文字列・型注釈・:= は使わない)。

■ 起動
  - リポジトリの直下で:  python -m steam_vr_wheel.vc_gui [--profile ファイル名] [--log ログのパス]
  - または:             python vc_gui.py [--profile ファイル名] [--log ログのパス]
  - _joystick.py が pythonw -m steam_vr_wheel.vc_gui で起動する (その部分は _joystick.py 側。[CONFIG] のフラグが True のとき)。
  - 二重起動はしない (wx.SingleInstanceChecker)。もう 1 つ動いていたら、何も言わずに終わる。
  - --profile: プロファイルのタブで最初に選ぶファイル (省略時は default.json)。ファイル名だけの引数も同じ意味 (古い書き方)。
  - --log: 読むログのパス (省略時は <このフォルダ>/media/vc_log.txt)。
  - --status / --cmd / --alive: コクピット本体 (_joystick.py) との受け渡しファイル (下の「コクピットとの受け渡し」)。省略時は <このフォルダ>/media/ の既定の名前。
  - 前の起動のまま開いている窓は、新しい本体にも使い回される。だから pid などを引数から覚えず、状態は毎回 status ファイルから読む。
  - ログは _joystick.py が 1 行ずつ (完全な行、UTF-8、改行は \n) 足す。ジョイスティックの起動時と、8 MB を超えたときに空にされる。

■ タブ (どのタブでも、窓の上にコクピットの状態の 1 行が出る)
  0. コクピット  動いているコクピットの操作 (プロファイルの切り替え・読み直し・コンソールの出し隠し・デバッグ命令)。
  1. ログ       media/vc_log.txt を 250 ms ごとに読み足して出す。絞り込み・一時停止・消す・フォルダを開く。
                0.1.27: タブが裏・最小化の間は読むだけで覚えておき、見えたときに 1 回で出す。
  2. 設定       古い configurator と同じ項目。steam_vr_wheel.PadConfig 経由で読み書きし、変えたらすぐ保存する。
  3. プロファイル  profiles/*.json の "profile" (id / name / note) と "settings" を編集する。書かないキーは書かないまま (= コードの既定)。
                0.1.27: settings は表 (wx.propgrid、SettingsGridTab) で編集する。灰色の行 = 書かない。前の行の形 (SettingsTab) は
                SETTINGS_TAB_STYLE = 'rows' で戻せる。
  4. ボタン     "input" (base / unbind / bindings) の編集 (0.1.4)。左右の X Y A B・グリップ・スティック押し込み・トリガーの割り当ての表と、
                そのほかの割り当ての一覧 (input / command / args)。
  5. パネル     "panels" (left_game / right_game) の木と項目のフォームと丸い見本 (左右 2 つ並べる)。警告の一覧は変えるたびに作り直す。

■ 0.1.28 の足したもの (本人 12-10、連絡箱 #163)
  - 文字と見本の色を組 (GUI_COLOR_PRESETS) にして、GUI_COLOR_PRESET で切り替える。'classic' = 今までの色 (既定)、
    'contrast' = コントラスト 4.5:1 以上に暗くした色。設定のタブの「文字の色」で選べる (users/vc_user.json の
    ui.color_preset、次に開いたときから。本人 12-11)。
  - コクピット 0.1.65 の engine.boot_once の行 (エンジン: 起動の流れは 1 回目だけ)。

■ 0.1.29 の足したもの (Muse #176 の提案を本人がモックアップで確かめた形、12-11)
  - プロファイルの表: 検索の欄 (名前とキー。Enter を押したときに絞る。本人 12-11)、読み込んだとき書いてある値を含む見出しだけ開く、
    書いた行に ● と薄い青の背景 (書かない行も文字は普通の色)、ボタンは「プロファイルに書く」「書かない (既定値)」で選んだ行に合わせて押せる方だけ有効、行の右クリックにも同じ 2 つ。
    説明の帯は状態 (既定値・書いてあるか) を先に、高さは 3 行。真偽はチェックボックスのまま。行を選んだら上下の矢印キーで前後の行へ。
  - 表の文字の大きさ (既定 GRID_FONT_PX = 14 px)。設定のタブの「表の文字の大きさ」で users/vc_user.json の ui.grid_font_px に保存、すぐ効く。
  - 下の欄: 左の列は 見本 → HUD の上下のボタン → 見出し (id / name / note) の順。見本と見出しの欄を細くし、通知の段の列も細く。
    「その他の設定」が空なら 1 行。長い説明は文字の幅を測って折り返す (_wrap_text。wx の Wrap は日本語を折れない)。
  - コクピットへ送ったときの状態バーに値も出す。
  - 動かせる仕切りの下につまみの帯 (SashGrip、横線 3 本、上下に引ける)。閉じたときの窓の大きさ・位置と下の欄の高さを users/vc_user.json の ui.window / ui.profile_lower_h に覚える (本人 12-11)。

■ 0.1.27 の足したもの (本人 12-08〜12-10: 見ていないときの描画と、窓を動かす重さ。Muse #171 / #173)
  - 見えていないものは描かない: ログのタブ (裏・最小化の間は溜めて、見えたら 1 回)、コクピットのタブ (変わったときだけ部品を触る)、
    最小化中の状態の読み (ICONIC_READ_EVERY 回に 1 回。生存の印は毎回)、設定の表の作り直し (タブが見えたときに 1 回)。
    ログは同じ色の行をまとめて 1 回で書く (Freeze / Thaw)。
  - 窓を動かす重さ: Windows では子の窓 (部品) の数に比例して、動かす 1 ステップが重くなる (隠しても効く。1000Hz のマウスで目立つ)。
    設定のタブを表 (wx.propgrid) にして、部品を 1182 → 259 個にした。移動の 1 ステップごとの EVT_MOVE には Python をつながない
    (始めと終わりだけ見る)。切り分け用に MOVE_COUNT_DEBUG (回/秒とタブごとの部品の数をログに出す)。
    作業所の projects/virtual-cockpit/tools/wx_drag_test/ が切り分けの試験。
  - 全コードのチェック (12-10) の直し: 別名で保存したら users/ の見張りを新しい名前に付け替える (前のプロファイルの users/ の値を消さない)。
    読み込みで users/ の値がプロファイルと同じでも覚える (保存で users/ から消し、古い値が後で重ならないように)。
  - 表の数の行 (int / float / floatnull) は文字の行 (StringProperty) で、_num_text が書き _num_parse が読む。本人 12-10: wx の小数の部品
    (FloatProperty) では小数の値が読み込まれなかった (wx 4.0.7)。小数は必ず小数点を出し、0.0005 のような細かい桁も切らない。全角の数字も読む。
  - HUD の上下 (hud.position の中心と上下 [m]) は表の HUD の見出しの先頭の 2 行 (本人 12-10)。下の欄は 2 列にして、仕切りを中身の高さに
    合わせた (スクロールしない。窓が低すぎるときだけ出る)。下の欄の作りの本番は Muse #176 の答えのあと。

■ 0.1.16 の足したもの (_joystick.py v0.1.61 の形に合わせた)
  - 起動時の設定 (_joystick.py の STARTUP_SETTINGS): HUD の見出しに 板の距離・MNVR / BRAKE の表示名・遠さ・部品の密度と大きさ など、
    新しい見出し「実験・デバッグ (次の起動から)」に exp.* (JOY_LEGACY_SCALING / HUD_OPACITY / HUD_RENDER_SCALE など)。
    どれもコクピットを次に起動したときから効く。文字の設定は 'text' の種類 (大文字にする)。
  - プロファイルのタブに「HUD の上下」(hud.position の EYE / LOW の上下 [m]) とリセット。その場でコクピットへ送る。
  - パネルの項目の HUD の印は MNVR / BRAKE と大文字で出す (コクピットはどちらでも受ける)。

■ 0.1.17 の足したもの (ユーザー 2026-12-06: 本当に再起動が要るか)
  - 起動時の設定は再起動しなくてよくなった。毎フレーム読む値 (操作・押し時間・残す秒数など) はその場で効く。
    HUD を作るときに使う値 (文字・段・板の距離・描画) は名前に (HUD REBOOT) を付け、「HUD REBOOT」のボタンで効かせる。
  - 0.1.21: 言語ファイル (lang/vc_japanese.json / vc_english.json、vc_lang.T)。まず窓の名前とタブ。users/vc_user.json の ui.language で選ぶ。
  - 0.1.20: hud.mnvr_buttons (MNVR を光らせる vJoy のボタン。数の個数は自由な 'intlist_or_null')。
  - 0.1.19: 0.1.18 で足した 2 つの数の設定 (config.hold_exec_sec / engine.double_sec) に刻み (step) が無く、
    設定のタブを作るところで落ちて窓が出なかった (pythonw なのでエラーも見えない)。刻みを足し、起動で落ちたら media/vc_gui_crash.txt に書く。
  - EngineStart: パネルの命令 engine_start と、見出し「エンジン」(engine.start_off / reboot_on_start / off_pad / keep_window)。
  - プロファイルのタブの「HUD の上下」の横に「HUD REBOOT」のボタン (コクピットの HUD だけを作り直す。操作は止めない)。

■ 0.1.15 の足したもの (_joystick.py v0.1.61 の形に合わせた)
  - プロファイルのタブに「HUD の通知の段」(settings の hud.indicators): 右の列の CRUISE の下に出す項目 (GEAR / FLARE /
    AUTO PILOT など) を自分で並べる。名前・見張る vJoy のボタン・出し方 (pulse / toggle)・残す秒数。足す / 直す / 消す / 上へ / 下へ。
    変えたらコクピットへその場で送る (保存は保存ボタン)。
  - パネルの項目の「HUD の印 (hud)」で、mnvr / brake のほかに通知の段の名前も選べる。
  - ラベルの文字の検査で、改行 (文字の \n) を「HUD の文字で出せない字」と言わない。

■ 0.1.14 の足したもの (_joystick.py v0.1.61 の形に合わせた)
  - 設定: panel.width_m (パネルの幅) / panel.text_scale (パネルの文字の倍率)。
  - パネルの見本で、項目名の改行 (本当の改行か、文字の \n。3 行まで) をコクピットと同じように描く。
  - 設定: panel.select_mark (選んだ項目の印: 扇形 / 矢印 / 両方) / panel.arrow_scale (矢印の長さ) / panel.inner_ring (中心の円) / panel.stick_dot (スティックの位置の点) / panel.aspect (横長の割合)。
  - プロファイルのタブで、値が変わっていない行の変更は送らない (読み込みのときの wx のイベントが後から届くと、コクピットへ同じ値が
    何本も返って重くなっていた。#159)。

■ 0.1.13 の足したもの (_joystick.py v0.1.60 の形に合わせた)
  - 設定: hud.window_scale / hud.window_width_scale (覗く窓の大きさ。全体と横幅。コクピットではその場で変わる)。

■ 0.1.12 の足したもの (_joystick.py v0.1.55 の形に合わせた)
  - 即時反映 (ユーザー 2026-12-03): プロファイルのタブで値を変えると、そのプロファイルがコクピットの今のものなら、
    命令 {"cmd": "setting", ...} ですぐにコクピットへ送る (コクピットはその場で使うだけ。保存は今まで通り保存ボタン)。
    逆に、コクピットのコンフィグのメニューで変えた値 (users/profiles/<名前>.json) は、1 秒ごとに見て、変わったらその場で表に出す
    (「保存していない変更」の印が付く。保存するとプロファイルに入る)。
  - 設定: hud.mode (プロファイルごとの HUD MODE)、panel.stick_deadzone / panel.stick_release (選び始めと戻り)、
    config.exec / config.flick_return_sec (コンフィグの実行)、panel.select_alpha (選んだ扇形の濃さ)。

■ 0.1.11 の足したもの (_joystick.py v0.1.54 の形に合わせた)
  - 設定: panel.tilt_exec / panel.tilt_exec_min / panel.rearm_margin / panel.slide_exec (右パネルの倒し実行)、
    config.flick_min / config.flick_back (コンフィグの flick)、panel.select_shape (選んだ扇形の辺)。
  - コクピットのコンフィグのメニューで変えた値は、本体が users/profiles/<名前>.json に保存する (プロファイルの JSON とは別のファイル)。
    0.1.10 までの窓はそれを読まなかったので、コクピットで変えた値が窓に出なかった。0.1.11 からは、プロファイルを読むときに重ねて出す。
    窓で保存すると、重ねた値はプロファイルに入り、users/ の同じ値は消す (窓で直した値が、users/ の古い値に負けないように)。

■ 0.1.10 の足したもの (_joystick.py v0.1.52 の形に合わせた)
  - 設定: throttle.sensitivity (スロットルの感度)、cruise.travel_cut / cruise.travel_cut_center (クルーズ中の稼働距離を何 % 短くするか)、
    panel.bg_alpha (パネルの背景の濃さ)、panel.tilt_deg (傾き)、panel.side_offset_m / panel.below_gap_m (置き場所)。

■ 0.1.9 の足したもの (_joystick.py v0.1.51 の形に合わせた)
  - 設定: view.double (button / key / off)、view.double_button (vJoy ボタン)、view.double_key (キー)。
    VIEW のダブルクリックで押すもの。パネルの項目の「ダブルクリック」の欄 (double) を書いた項目は、そちらが優先。

■ 0.1.8 の足したもの (_joystick.py v0.1.50 の形に合わせた)
  - 設定: stick.max_angle_x/y/z (操縦桿の角度の範囲。この角度で出力が端)。

■ 0.1.7 の足したもの (_joystick.py v0.1.49 の形に合わせた)
  - パネルの項目の命令が view のとき「ダブルクリック」の欄 (既定: vJoy ボタン 10 / vJoy ボタン / キーボード / 使わない) と番号・キーの欄。
    項目の "double" に書く。命令を view 以外にすると double は消す。知らない形の double は書き換えない。
  - 設定: stick.ramp_min_x/y、stick.ramp_max_x/y (出力ランプ。ロールとピッチ)。

■ 0.1.6 の足したもの (_joystick.py v0.1.48 の形に合わせた)
  - 設定 cruise.double_click_sec を panel.double_click_sec に改名 (クルーズと VIEW のダブルクリックで使う)。
  - パネルの項目のキー double (VIEW のダブルクリックで押すもの) を、知らないキーとして警告しない。フォームの欄はまだ無い (JSON に書く)。

■ 0.1.5 の足したもの (_joystick.py v0.1.47 の形に合わせた)
  - プロファイルの欄 (選び・再読込・保存) を、どのタブでも窓の上に出す。選ぶと、動いているコクピットにも profile_load を送る
    (SWITCH_COCKPIT_ON_CHOOSE)。起動したときは、動いているコクピットのプロファイルを開く (--profile を書いたときはそちら)。
  - パネルの項目の命令に key (キーボードのキー。欄にキーの名前を書く) と view (押している間、頭の向きを RX / RY へ) を足した。
    割り当ての命令にも key と view を足した。
  - 設定: stick.deadzone_x/y/z (デッドゾーン)、throttle.accel_threshold (黄色の領域に入る押し込み)、throttle.rxry_output、view.*、
    panel.bg_shape (パネルの背景の形)。プロファイルのタブは見出しごとにまとめ、上の「移動」で見出しへ飛べる。
  - コクピットの中でプロファイルを替えたら、上の欄もそれに合わせる (保存していない変更があるときは替えずに知らせる)。

■ 0.1.4 の足したもの (_joystick.py v0.1.46 の形に合わせた)
  - 「ボタン」タブ: 表の 1 行 = 物理の入力 1 つ。選ぶと unbind (既定の割り当てを外す) と bindings (自分の割り当て) を書く。
    unbind は既定の割り当てだけを外し、プロファイルの bindings は外さない。だから「置き換え」= unbind + bindings、「出さない」= unbind だけ。
  - 設定: input.trigger_* と panel.glyph_side / panel.glyph_map。プロファイルのタブ: id / name / note の欄。
  - パネル: 左右ごとの latch。項目の glyph (印)。ラベルの「印…」ボタンで {A} {LB} などのトークンを入れる。見本にも印を出す。
  - 印の字体 media/hotas_sacc/gamepad_xboxone.otf を wx.Font.AddPrivateFont (wx 4.1 以上) で読む。読めなければ名前 ([A] など) で出す。

■ コクピットとの受け渡し (0.1.2。形は _joystick.py v0.1.44 と合わせてある)
  - 読む: media/vc_status.json  本体が約 1 秒ごと (と変わったとき) に書く。
      {"format":"vc-status","format_version":1,"pid","app_version","profile_file","profile_name","profiles":[...],"config_mode","console_hidden","time"}
      time が 5 秒より古い、またはファイルが無いときは「止まっている」とみなす (STATUS_STALE_SEC)。
  - 書く (足す): media/vc_cmd.txt  1 行に JSON 1 つ (UTF-8、\n 終わり)。毎回、追記モードで開く。
      {"cmd":"profile_load","file":"x.json"} / {"cmd":"profile_reload"} / {"cmd":"debug","name":"hud_recenter"} / {"cmd":"console","show":true} / {"cmd":"quit"}
  - 書く (上書き): media/vc_gui_alive.txt  1 秒ごとに str(time.time())。本体はこれが新しい間だけ黒いコンソールを隠す。
      閉じるときは消す (消せなければ 0 を書く)。wx.Timer (TICK_MS) で書く。
  - 保存したプロファイルが本体の今のプロファイルなら、自動で profile_reload を送る。
  - 窓を閉じるとき、コクピットが動いていれば「コクピットも終了する / この窓だけ閉じる / キャンセル」を聞く。

■ ファイルの受け渡し (契約)
  - 読む: <このファイルのフォルダ>/media/vc_log.txt   (UTF-8、_joystick.py が 1 行ずつ足す。ジョイスティックの起動時に空にされる)
  - 読む/書く: <このファイルのフォルダ>/profiles/*.json  (format = 'vc-profile'、format_version = 1)
      保存の前に <名前>.json.bak へ古い中身を写す。知らないキーはそのまま残す。
      キーの順は format, format_version, profile, settings, input, panels、項目は label, glyph, type, folder, command, args, exec, hold, block_a, latch, hud。
      保存した中身は、ジョイスティックがプロファイルを読み直したとき (N キーで切り替え、または再起動) に効く。
  - 読む/書く: media/config.json (PadConfig が管理。古い設定タブだけが触る)
  - ファイルまわりは全部 try/except。失敗しても落とさず、状態バーに 1 行出す。

■ 作りの方針
  - 部品 (読み込み・並べ替え・警告の判定・ログの追いかけ) は wx に頼らない関数とクラスにしてある (テストしやすい)。
  - 警告の文は _joystick.py の load_input_profile / _read_panel_side と同じ決まりで数える (項目の数 n、届かない番号など)。
    _joystick.py の決まりを変えたら、validate_panels() も合わせる。
"""
import collections
import io
import json
import os
import re
import sys
import time

import wx
try:                                       # 0.1.27: 設定のタブの表 (行を描くだけで、行ごとに窓を作らない)
    import wx.propgrid as wxpg
except ImportError:
    wxpg = None

try:                                       # 0.1.21: 言語ファイル (lang/vc_<名前>.json) から表示の文字を引く
    from steam_vr_wheel import vc_lang
except ImportError:                        # python vc_gui.py で直接動かしたとき
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from steam_vr_wheel import vc_lang
T = vc_lang.T

VC_GUI_VERSION = '0.1.29'

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(PACKAGE_DIR, 'media', 'vc_log.txt')
PROFILE_DIR = os.path.join(PACKAGE_DIR, 'profiles')
STATUS_PATH = os.path.join(PACKAGE_DIR, 'media', 'vc_status.json')      # 本体が書く状態
CMD_PATH = os.path.join(PACKAGE_DIR, 'media', 'vc_cmd.txt')             # この窓が足す命令
ALIVE_PATH = os.path.join(PACKAGE_DIR, 'media', 'vc_gui_alive.txt')     # この窓が 1 秒ごとに書く生存の印
DEFAULT_PROFILE_FILE = 'default.json'
USERS_DIRS = [os.path.join(os.path.dirname(PACKAGE_DIR), 'users'),     # 0.1.11: _joystick.py の USERS_DIR と
              os.path.join(PACKAGE_DIR, 'media', 'users')]             #   USERS_DIR_FALLBACK と同じ (コンフィグのメニューで変えた値の置き場)
SWITCH_COCKPIT_ON_CHOOSE = True   # [CONFIG] 0.1.5: 上のプロファイル欄で選んだら、動いているコクピット (VR 内) もそのプロファイルに切り替える

LOG_POLL_MS = 250                       # [CONFIG] ログを読みに行く間隔 (ミリ秒)
LOG_MAX_LINES = 3000                    # [CONFIG] 窓に残す行の数
LOG_FIRST_READ_MAX_BYTES = 512 * 1024   # [CONFIG] 最初に開いたとき、ファイルの終わりからこれだけ読む
LOG_READ_CHUNK_BYTES = 1024 * 1024      # [CONFIG] 1 回の読み込みの上限
STATUS_STALE_SEC = 5.0                  # [CONFIG] status の time がこれより古ければ「止まっている」
TICK_MS = 1000                          # [CONFIG] 生存の印を書く・状態を読む間隔 (ミリ秒)
ICONIC_READ_EVERY = 5                   # [CONFIG] (0.1.27) 最小化している間は、状態を読むのを TICK_MS の何回に 1 回にするか (生存の印は毎回書く)
SETTINGS_TAB_STYLE = 'grid'             # [CONFIG] (0.1.27) プロファイルの設定のタブの形。'grid' = 表 (wx.propgrid、既定) / 'rows' = 前の行の形。
                                        #   本人 12-10 の実測: 部品 (子の窓) が多いほど窓を動かすのが重い (3000 個で 24 回/秒、表なら 3000 行で約 500 回/秒)。
                                        #   'rows' は 1 行に 8〜10 個の窓を作る (131 行で 1000 個を超える)。表で困ったときに戻す用
MOVE_COUNT_DEBUG = False                # [CONFIG] (0.1.27) True = 窓を動かした回数 (EVT_MOVE) を数えて、動かし終えたらログのタブに 1 行出す (切り分け用、Muse #173)。
                                        #   ふだんは False: EVT_MOVE に Python の処理をつなぐと、マウスの 1 ステップごとに代金がかかり、動かすのが重くなるため
WINDOW_SIZE = (1200, 780)               # [CONFIG] 窓の大きさ (0.1.29: 閉じたときの大きさと位置を users/vc_user.json の ui.window に覚え、次はそちら)
PREVIEW_SIZE = 240                      # [CONFIG] パネルの見本の大きさ (画素。左右 2 つ並べる)
LABEL_OK_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 /.-+'   # [CONFIG] HUD の文字で出せるラベルの文字 (外れたら情報を出す)
NEW_ITEM_LABEL = 'NEW'                  # [CONFIG] スロットを足したときのラベル

PANEL_SLOT_MAX = 8                      # 1 つの階層に置けるスロットの数 (_joystick.py の PANEL_SLOTS)
PANEL_BACK_SLOT = '1'                   # 下の階層で「戻る」に予約されている番号
VIEW_DOUBLE_BUTTON_DEFAULT = 10   # 0.1.7: _joystick.py の VIEW_DOUBLE_BUTTON と同じ (項目に double が無いときに押すボタン)
_NO_DOUBLE = object()
_NO_VALUE = object()              # 0.1.11: settings にキーが無い印             # 0.1.7: 項目に double が書かれていない印
ITEM_KEY_ORDER = ['label', 'glyph', 'type', 'folder', 'command', 'args', 'exec', 'hold', 'block_a', 'latch', 'hud', 'double', 'single']   # 0.1.6: double (VIEW のダブルクリック)。0.1.21: single (ENGINE START の 1 回目で出すボタン / キー。今は JSON に書く)
TOP_KEY_ORDER = ['format', 'format_version', 'profile', 'settings', 'input', 'panels']
PANEL_COMMANDS = ['vjoy_button', 'brake', 'cruise', 'config', 'key', 'view', 'engine_start']   # 0.1.17: 'engine_start' = ダブルトリガーでエンジンを かける / 止める
#   # 0.1.1: 'config' = コンフィグモードへ。0.1.5: 'key' = キーボード、'view' = 頭の向きを RX / RY へ
# 0.1.5: 命令 'key' に書けるキーの名前 (_joystick.py の KEY_SCANCODES と同じ。'sc:0x1E' の形も書ける)
KEY_NAMES = ['ESC', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', 'MINUS', 'EQUALS', 'BACKSPACE', 'TAB',
             'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', 'LBRACKET', 'RBRACKET', 'ENTER', 'LCTRL',
             'A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', 'SEMICOLON', 'APOSTROPHE', 'GRAVE', 'LSHIFT', 'BACKSLASH',
             'Z', 'X', 'C', 'V', 'B', 'N', 'M', 'COMMA', 'PERIOD', 'SLASH', 'RSHIFT', 'NUMPAD_MULTIPLY', 'LALT', 'SPACE',
             'CAPSLOCK', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12',
             'NUMPAD7', 'NUMPAD8', 'NUMPAD9', 'NUMPAD_MINUS', 'NUMPAD4', 'NUMPAD5', 'NUMPAD6', 'NUMPAD_PLUS',
             'NUMPAD1', 'NUMPAD2', 'NUMPAD3', 'NUMPAD0', 'NUMPAD_PERIOD', 'NUMPAD_ENTER', 'RCTRL', 'NUMPAD_DIVIDE', 'RALT',
             'HOME', 'UP', 'PGUP', 'LEFT', 'RIGHT', 'END', 'DOWN', 'PGDN', 'INSERT', 'DELETE']


def is_key_name(name):
    """0.1.5: 命令 'key' に書けるキーの名前か。"""
    s = str(name).strip().upper()
    if s.startswith('SC:'):
        try:
            v = int(s[3:], 0)
        except ValueError:
            return False
        return 0 < v <= 0xFF or 0xE000 < v <= 0xE0FF
    return s in KEY_NAMES


def key_args_names(args):
    if isinstance(args.get('keys'), list):
        return [str(k) for k in args['keys']]
    if 'key' in args:
        return [str(args['key'])]
    return []
CRUISE_ACTIONS = ['toggle', 'on', 'off', 'center']
HUD_MARKS = ['MNVR', 'BRAKE']           # 0.1.16: 大文字で書く (コクピットは小文字でも受ける)
IND_KEY = 'hud.indicators'              # 0.1.15: 自分で決める通知の段 (_joystick.py の hud_indicator_defs)
IND_MODES = ['pulse', 'toggle']         # pulse = 押している間 + 秒数 / toggle = 押すたびに出す・消す
IND_MODE_TEXT = [T('gui.ind.mode.pulse'), T('gui.ind.mode.toggle')]
IND_SLOTS = 4                           # _joystick.py の HUD_IND_SLOTS (これより多い分は HUD に出ない)
IND_SEC_DEFAULT = 2.0                   # _joystick.py の HUD_IND_SEC
_CHECK_HUD_MARKS = list(HUD_MARKS)      # validate_panels が今のプロファイルで作り直す (通知の段の名前を足す)


def indicator_list(data):
    """0.1.15: settings の hud.indicators (一覧でなければ空)。"""
    st = data.get('settings') if isinstance(data, dict) else None
    raw = st.get(IND_KEY) if isinstance(st, dict) else None
    return [d for d in raw if isinstance(d, dict)] if isinstance(raw, list) else []


def indicator_keys(data):
    """0.1.15: パネルの項目の hud に書ける通知の段の名前 (id があれば id、無ければ label。大文字)。"""
    out = []
    for d in indicator_list(data):
        k = str(d.get('id') or d.get('label') or '').strip().upper()
        if k and k not in out:
            out.append(k)
    return out


def hud_mark_options(data):
    """0.1.15: 項目の hud の選び (mnvr / brake + 通知の段の名前)。"""
    return list(HUD_MARKS) + indicator_keys(data)


def indicator_text(d):
    """0.1.15: 一覧の 1 行の説明。"""
    btns = d.get('buttons')
    if isinstance(btns, int):
        btns = [btns]
    btn = ', '.join(str(b) for b in btns) if isinstance(btns, list) and btns else '-'
    mode = d.get('mode', 'pulse')
    sec = '' if mode == 'toggle' else '{}s'.format(d.get('sec', IND_SEC_DEFAULT))
    return btn, mode, sec
VJOY_AXES = ['HID_USAGE_X', 'HID_USAGE_Y', 'HID_USAGE_Z', 'HID_USAGE_RX',
             'HID_USAGE_RY', 'HID_USAGE_RZ', 'HID_USAGE_SL0', 'HID_USAGE_SL1']

# ---- パッドの印 (glyph) ----
GLYPH_NAMES = ['A', 'B', 'X', 'Y', 'LB', 'RB', 'LT', 'RT', 'VIEW', 'MENU', 'XBOX', 'LS', 'RS']   # ラベルの {A} などと項目の glyph に書ける名前
GLYPH_CHARS = {'A': 'a', 'B': 'b', 'X': 'x', 'Y': 'y', 'LB': '[', 'RB': ']', 'LT': '{', 'RT': '}',
               'XBOX': 'g', 'MENU': 'm', 'VIEW': 'v', 'LS': '<', 'RS': '>'}                      # 名前 -> 字体の中の文字 (_joystick.py と同じ)
GLYPH_SIDES = ['left', 'right', 'off']
GLYPH_MAP_DEFAULT = collections.OrderedDict([
    ('1', 'A'), ('2', 'B'), ('3', 'X'), ('4', 'Y'), ('5', 'LB'), ('6', 'RB'), ('7', 'VIEW'), ('8', 'MENU'), ('9', 'LS'), ('10', 'RS')])
GLYPH_FONT_PATHS = [os.path.join(PACKAGE_DIR, 'media', 'hotas_sacc', 'gamepad_xboxone.otf'),
                    os.path.join(PACKAGE_DIR, 'media', 'gamepad_xboxone.otf')]   # [CONFIG] 印の字体 (上から探す)
GLYPH_TOKEN_RE = re.compile(r'\{(?:btn:)?([A-Za-z0-9_]+)\}')      # {A} と {btn:A}

# ---- ボタンの割り当て (input) ----
# _joystick.py の DEFAULT_INPUT_BINDINGS と TRIGGER_BUTTON_BINDINGS の写し。あちらを変えたら合わせる。
# (入力の名前, 命令, 引数)。画面に「今の出力」を出すためと、unbind が要るかを知るために使う。
DEFAULT_INPUT_BINDINGS = [
    ('left.grip', 'vjoy_button', {'button': 2}),
    ('left.menu', 'vjoy_button', {'button': 3}),
    ('left.stick_click', 'vjoy_zone_button', {'hand': 'left'}),
    ('left.a', 'vjoy_button', {'button': 17}),
    ('right.grip', 'vjoy_button', {'button': 10}),
    ('right.menu', 'vjoy_button', {'button': 11}),
    ('right.stick_click', 'vjoy_zone_button', {'hand': 'right'}),
    ('right.a', 'vjoy_button', {'button': 18}),
    ('left.trigger_touch', 'vjoy_button', {'button': 31, 'press_needs': 'trigger_pre_press_button'}),
    ('right.trigger_touch', 'vjoy_button', {'button': 32, 'press_needs': 'trigger_pre_press_button'}),
    ('left.trigger_value', 'vjoy_axis', {'axis': 'HID_USAGE_SL0'}),
    ('right.trigger_value', 'vjoy_axis', {'axis': 'HID_USAGE_SL1'}),
    ('left.pov_mode', 'vjoy_dpad', {'pov': 1, 'buttons': [19, 20, 21, 22]}),
    ('right.stick_dir', 'vjoy_dpad', {'pov': 1, 'buttons': [19, 20, 21, 22]}),
]
TRIGGER_BUTTON_BINDINGS = {
    'analog': [('left.trigger_full', 'vjoy_button', {'button': 1, 'press_needs': 'trigger_press_button'}),
               ('right.trigger_full', 'vjoy_button', {'button': 9, 'press_needs': 'trigger_press_button'})],
    'steamvr': [('left.trigger', 'vjoy_button', {'button': 1, 'press_needs': 'trigger_press_button'}),
                ('right.trigger', 'vjoy_button', {'button': 9, 'press_needs': 'trigger_press_button'})],
}
ZONE_DEFAULT_RANGE = {'left': (4, 8), 'right': (12, 16)}      # 区画ボタンの既定の番号 (スティック押し込みを 5 つに割る)
INPUT_PARTS = ['menu', 'grip', 'stick_click', 'trigger', 'a', 'trigger_touch', 'trigger_value',
               'trigger_half', 'trigger_full', 'stick_dir', 'pov_mode']       # 左右それぞれにある入力の名前 (bN は別に数える)
INPUT_ALIASES = {'left.x': 'left.a', 'left.y': 'left.menu', 'right.b': 'right.menu'}   # 別名 -> 中の名前
BIND_COMMANDS = ['vjoy_button', 'vjoy_zone_button', 'vjoy_axis', 'vjoy_dpad', 'panel_execute', 'key', 'view']   # 0.1.5: 'key'、'view'
INPUT_BASES = ['default', 'none']
BIND_TABLE_ROWS = [      # (入力の名前, 画面の名前)。表の 1 行 = 物理の入力 1 つ
    ('left.a', T('gui.input.left.a')), ('left.menu', T('gui.input.left.menu')), ('left.grip', T('gui.input.left.grip')),
    ('left.stick_click', T('gui.input.left.stick_click')),
    ('left.trigger_full', T('gui.input.left.trigger_full')), ('left.trigger_half', T('gui.input.left.trigger_half')),
    ('left.trigger_touch', T('gui.input.left.trigger_touch')), ('left.trigger_value', T('gui.input.left.trigger_value')),
    ('right.a', T('gui.input.right.a')), ('right.menu', T('gui.input.right.menu')), ('right.grip', T('gui.input.right.grip')),
    ('right.stick_click', T('gui.input.right.stick_click')),
    ('right.trigger_full', T('gui.input.right.trigger_full')), ('right.trigger_half', T('gui.input.right.trigger_half')),
    ('right.trigger_touch', T('gui.input.right.trigger_touch')), ('right.trigger_value', T('gui.input.right.trigger_value')),
]
INPUT_KEY_ORDER = ['base', 'unbind', 'bindings']
BINDING_KEY_ORDER = ['input', 'command', 'args']
PROFILE_KEY_ORDER = ['id', 'name', 'note']

DEBUG_COMMANDS = [('hud_recenter', T('gui.debug.hud_recenter')), ('version', T('gui.debug.version')),
                  ('drive_status', 'drive_status'), ('bus_status', 'bus_status')]   # 本体の debug 命令の名前

# (0.1.28 2026-12-10 本人) 窓の文字と見本の色の組。'classic' = 0.1.27 までの色。'contrast' = 背景に対して
#   コントラスト 4.5:1 以上 (WCAG の本文の基準。作業所の ui-ux-pro-max の指針、連絡箱 #163) に暗くした色。
#   比は Windows の既定の窓の地 (240, 240, 240)、表と木の地 (白)、見本の白い文字 (235) に対して計算した。
#   classic で 4.5 に届かないもの: 橙 4.07・緑 4.27・灰 4.47 (地 240)、表の灰色の行 3.4 (白)、
#   見本の白い文字 3.3〜3.9 (フォルダ・戻る・残り・見つからない)。色は再起動で効く。
GUI_COLOR_PRESET = 'classic'            # [CONFIG] 'classic' (今までの色) / 'contrast' (読みやすさ優先で暗くした色)。
                                        #   設定のタブの「文字の色」で選ぶと users/vc_user.json の 'ui.color_preset' に書き、そちらが先
GUI_COLOR_PRESETS = {                   # [CONFIG] 組を足すときは classic と同じキーをすべて書く (足りないキーは classic の色)
    'classic': {
        'gray': (110, 110, 110), 'red': (190, 30, 30), 'orange': (170, 100, 0), 'green': (30, 130, 60),
        'grid_gray': (140, 140, 140), 'desc': (90, 90, 90), 'missing_tree': (200, 40, 190), 'grid_written_bg': (222, 236, 255),
        'pv_item': (70, 110, 170), 'pv_folder': (60, 140, 140), 'pv_none': (95, 95, 95), 'pv_rest': (120, 120, 120),
        'pv_missing': (200, 40, 190), 'pv_back': (70, 140, 80),
    },
    'contrast': {
        'gray': (100, 100, 100), 'red': (190, 30, 30), 'orange': (150, 85, 0), 'green': (25, 115, 50),
        'grid_gray': (115, 115, 115), 'desc': (90, 90, 90), 'missing_tree': (175, 30, 165), 'grid_written_bg': (200, 222, 252),
        'pv_item': (60, 95, 155), 'pv_folder': (35, 110, 110), 'pv_none': (95, 95, 95), 'pv_rest': (100, 100, 100),
        'pv_missing': (170, 30, 160), 'pv_back': (45, 115, 55),
    },
}


def gui_color_preset():
    """(0.1.28) 使う色の組の名前。users/vc_user.json の 'ui.color_preset' (設定のタブで選ぶ) → GUI_COLOR_PRESET の順。"""
    v = vc_lang.user_setting('ui.color_preset')
    return v if isinstance(v, str) and v in GUI_COLOR_PRESETS else GUI_COLOR_PRESET


GUI_COLOR_PRESET_NOW = gui_color_preset()   # 起動のときに 1 回だけ決める (色は再起動で切り替わる。言語と同じ)

GRID_FONT_PX = 14                         # [CONFIG] (0.1.29) プロファイルの設定の表の文字の大きさ [px] (本人 12-11 モックアップで 14)。
                                          #   設定のタブの「表の文字の大きさ」で選ぶと users/vc_user.json の 'ui.grid_font_px' に書き、そちらが先
GRID_FONT_CHOICES = list(range(12, 20))   # [CONFIG] (0.1.29) 「表の文字の大きさ」の選択肢 [px]


def gui_grid_font_px():
    """(0.1.29) 表の文字の大きさ [px]。users/vc_user.json の 'ui.grid_font_px' → GRID_FONT_PX の順。"""
    v = vc_lang.user_setting('ui.grid_font_px')
    return v if isinstance(v, int) and not isinstance(v, bool) and 8 <= v <= 30 else GRID_FONT_PX


def gui_color(key):
    """(0.1.28) 今の色の組 (GUI_COLOR_PRESET_NOW) から key の色 (R, G, B)。組やキーが無ければ classic の色。"""
    base = GUI_COLOR_PRESETS.get('classic', {})
    pal = GUI_COLOR_PRESETS.get(GUI_COLOR_PRESET_NOW, base)
    return tuple(pal.get(key, base.get(key, (110, 110, 110))))


GRAY = gui_color('gray')
RED = gui_color('red')
ORANGE = gui_color('orange')
LOG_BG = (0, 0, 0)                      # [CONFIG] ログの背景 (黒)
LOG_FG = (224, 224, 224)                # [CONFIG] ログの文字
LOG_WARN = (255, 220, 60)               # [CONFIG] 警告の行 (黄)
LOG_ERR = (255, 120, 120)               # [CONFIG] エラーの行 (薄い赤)
BLUE = (30, 80, 170)
GREEN = gui_color('green')


# ==============================================================================
# コクピット本体との受け渡し (wx に頼らない)
# ==============================================================================
def read_cockpit_status(path, now=None):
    """vc_status.json を読む。動いていれば dict、止まっている (無い・読めない・5 秒より古い) なら None。"""
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            st = json.load(f)
        if not isinstance(st, dict) or st.get('format') != 'vc-status':
            return None
        t = float(st.get('time'))
    except Exception:
        return None
    if now is None:
        now = time.time()
    if now - t > STATUS_STALE_SEC:
        return None
    return st


def send_cockpit_cmd(path, obj):
    """命令を 1 行の JSON にして追記する。返り値 = (成功か, 1 行)。"""
    try:
        line = json.dumps(obj, ensure_ascii=False) + '\n'
        with open(path, 'ab') as f:         # 毎回、追記モードで開く
            f.write(line.encode('utf-8'))
        return True, T('gui.cmd.sent').format(line.strip())
    except Exception as e:
        return False, T('gui.cmd.send_failed').format(e)


def write_alive(path):
    """生存の印 (今の時刻) を上書きする。失敗しても落とさず、成功かどうかだけ返す。"""
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w') as f:        # 途中まで書いた空のファイルを読まれないよう、別名に書いてから差し替える
            f.write(str(time.time()))
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False


def clear_alive(path):
    """閉じるとき: 生存の印を消す。消せなければ 0 を書く。"""
    try:
        if os.path.exists(path):
            os.remove(path)
        return
    except Exception:
        pass
    try:
        with open(path, 'w') as f:
            f.write('0')
    except Exception:
        pass


def same_profile_file(path, profile_file):
    """path が profiles フォルダの profile_file (ファイル名) と同じファイルか。"""
    try:
        if not path or not profile_file:
            return False
        if os.path.basename(path).lower() != os.path.basename(str(profile_file)).lower():
            return False
        return os.path.normcase(os.path.abspath(os.path.dirname(path))) == os.path.normcase(os.path.abspath(PROFILE_DIR))
    except Exception:
        return False


# ==============================================================================
# 設定の部品の定義 (プロファイルの settings と、brake 項目の args の上書きで共有する)
# ==============================================================================
def _spec(key, title, kind, default, help_text, choices=None, lo=None, hi=None, step=None):
    return {'key': key, 'title': title, 'kind': kind, 'default': default, 'help': help_text,
            'choices': choices, 'lo': lo, 'hi': hi, 'step': step}


SETTING_SPECS = [
    _spec('throttle.mode', 'スロットルの方式', 'choice', 'A',
          'A = スロットルを vJoy の RZ に出す。B = ゲームパッド式 (アクセルが SL0、ブレーキが SL1)。', choices=['A', 'B']),
    _spec('throttle.b_center_neutral', 'B: 中央が中立', 'bool', True,
          'B モードで、レバーが 50% より上ならアクセル、下ならブレーキにする。'),
    _spec('brake.method', 'ブレーキの出し方', 'choice', 'pseudo',
          'pseudo = スロットル出力から引く (0 未満にならない)。axis = ブレーキ専用の軸に出す。button = ブレーキ中に vJoy のボタンを押す。',
          choices=['pseudo', 'axis', 'button']),
    _spec('brake.max', 'ブレーキの最大', 'float', 1.0, 'ブレーキの一番強い効き (0〜1)。', lo=0.0, hi=1.0, step=0.05),
    _spec('brake.curve', 'ブレーキの曲線', 'float', 1.0, '1 = 直線。1 より大きいと、引き始めはやわらかく効く (0.2〜5)。', lo=0.2, hi=5.0, step=0.1),
    _spec('brake.smooth_sec', 'ブレーキのなめらかさ', 'float', 0.08, 'トリガーに追いつくまでの時間 (秒)。0 = すぐ追いつく。', lo=0.0, hi=1.0, step=0.01),
    _spec('brake.start', 'ブレーキの効き始め', 'float', 0.10, 'ブレーキが効き始めるトリガーの値 (0〜0.9)。', lo=0.0, hi=0.9, step=0.01),
    _spec('brake.full', 'ブレーキの全開', 'float', 0.95, '全開のブレーキになるトリガーの値 (0.1〜1)。', lo=0.1, hi=1.0, step=0.01),
    _spec('brake.axis', 'ブレーキの軸', 'choice', 'HID_USAGE_SL1', 'method が axis のとき、ブレーキを出す vJoy の軸。', choices=VJOY_AXES),
    _spec('brake.button', 'ブレーキのボタン', 'int', 28, 'method が button のとき、押す vJoy のボタン番号 (1〜128)。', lo=1, hi=128, step=1),
    _spec('brake.button_on', 'ボタンを押す量', 'float', 0.5, 'ボタンを押すブレーキ量 (0〜1)。', lo=0.0, hi=1.0, step=0.05),
    _spec('panel.double_click_sec', 'パネル: 二度引きの間隔', 'float', 0.40,
          'トリガーを 2 回引く間隔がこの秒数以内なら、ダブルクリック。クルーズの入り切りと VIEW のボタン (0.1〜1.5)。旧 cruise.double_click_sec。',
          lo=0.1, hi=1.5, step=0.05),
    _spec('cruise.double_tilt_sec', 'クルーズ: 二度倒しの間隔', 'float', 0.60,
          'CRUISE の方向にスティックを 2 回倒す間隔がこの秒数以内なら、通常 / 中央クルーズの切り替え (0.1〜1.5)。', lo=0.1, hi=1.5, step=0.05),
    _spec('cruise.exit_on_move', 'クルーズ: 動かして終える', 'floatnull', None,
          'null = トリガーの二度引きだけでクルーズを終える。数値 = つかんだレバーがこれだけ動いても終える (0〜1)。', lo=0.0, hi=1.0, step=0.01),
    _spec('cruise.adjust', 'クルーズ: つかんだとき', 'choice', 'temporary',
          'temporary = つかんでいる間だけレバーの値 (離すと戻る)。set = 離したところを新しいクルーズの値にする。locked = 変わらない。',
          choices=['temporary', 'set', 'locked']),
    _spec('cruise.travel_cut', 'クルーズ: 稼働距離を短く (%)', 'float', 0.0,
          'クルーズ中にスロットルをつかんだとき、0〜100% に動かす手の距離を何 % 短くするか (0〜90)。50 = 半分の距離。'
          '感度は throttle.sensitivity ÷ (1 − 割合) になる。', lo=0.0, hi=90.0, step=5.0),
    _spec('cruise.travel_cut_center', 'C クルーズ: 稼働距離を短く (%)', 'float', 0.0,
          'C クルーズ (センター) のときの同じもの (0〜90)。', lo=0.0, hi=90.0, step=5.0),
    _spec('stick.anti_deadzone_x', 'アンチデッドゾーン: 左右 (ロール)', 'float', 0.0,
          '操縦桿の左右 (ロール)。0 から動き始めた瞬間に、出力をこの値から始める (ゲーム側のデッドゾーンを打ち消す。0.20 ≒ Steam の 6500)。',
          lo=0.0, hi=0.5, step=0.01),
    _spec('stick.anti_deadzone_y', 'アンチデッドゾーン: 前後 (ピッチ)', 'float', 0.0,
          '操縦桿の前後 (ピッチ)。0 から動き始めた瞬間に、出力をこの値から始める (0.20 ≒ Steam の 6500)。',
          lo=0.0, hi=0.5, step=0.01),
    _spec('stick.anti_deadzone_z', 'アンチデッドゾーン: ひねり (ヨー)', 'float', 0.0,
          '操縦桿のひねり (ヨー)。0 から動き始めた瞬間に、出力をこの値から始める (0.20 ≒ Steam の 6500)。',
          lo=0.0, hi=0.5, step=0.01),
    _spec('throttle.anti_deadzone', 'アンチデッドゾーン: スロットル', 'float', 0.0,
          'スロットル。0 から動き始めた瞬間に、出力をこの値から始める (0.20 ≒ Steam の 6500)。',
          lo=0.0, hi=0.5, step=0.01),
    _spec('stick.adz_buffer', 'アンチデッドゾーンの無視幅', 'float', 0.02,
          'これより小さい入力は 0 のまま (手のぶれでふらつかないように)。', lo=0.0, hi=0.2, step=0.005),
    _spec('stick.deadzone_x', 'デッドゾーン: 左右 (ロール)', 'float', 0.0,
          '中央からこの量までの倒しは 0 にする。その外は端まで引き伸ばす (アンチデッドゾーンとは逆。先にこちらをかける)。',
          lo=0.0, hi=0.5, step=0.01),
    _spec('stick.deadzone_y', 'デッドゾーン: 前後 (ピッチ)', 'float', 0.0,
          '中央からこの量までの倒しは 0 にする。その外は端まで引き伸ばす。', lo=0.0, hi=0.5, step=0.01),
    _spec('stick.deadzone_z', 'デッドゾーン: ひねり (ヨー)', 'float', 0.0,
          '中央からこの量までのひねりは 0 にする (ヨーがすぐ入ってしまうとき)。その外は端まで引き伸ばす。', lo=0.0, hi=0.5, step=0.01),
    _spec('stick.ramp_min_x', '出力ランプ: 最小 (ロール)', 'float', 0.0,
          'Steam の出力ランプの最小値と同じ考え方。中央からこの量までの倒しは 0 (ドリフト対策。記事のおすすめ 0.03〜0.08)。'
          'デッドゾーンのあと、アンチデッドゾーンの前にかける (0〜0.5)。', lo=0.0, hi=0.5, step=0.01),
    _spec('stick.ramp_min_y', '出力ランプ: 最小 (ピッチ)', 'float', 0.0,
          '中央からこの量までの倒しは 0 (0〜0.5)。', lo=0.0, hi=0.5, step=0.01),
    _spec('stick.ramp_max_x', '出力ランプ: 最大 (ロール)', 'float', 1.0,
          'Steam の出力ランプの最大値と同じ考え方。この量まで倒すと出力が端になる (倒す距離が短くなる。1 = 今まで通り、0.5〜1)。',
          lo=0.5, hi=1.0, step=0.01),
    _spec('stick.ramp_max_y', '出力ランプ: 最大 (ピッチ)', 'float', 1.0,
          'この量まで倒すと出力が端になる (1 = 今まで通り、0.5〜1)。', lo=0.5, hi=1.0, step=0.01),
    _spec('stick.max_angle_x', '角度の範囲: 左右 (ロール)', 'float', 60.0,
          '操縦桿をこの角度 [度] まで傾けると出力が端になる。小さいほど敏感 (Steam の Dead Zone Outer と同じ働き。10〜120)。',
          lo=10.0, hi=120.0, step=1.0),
    _spec('stick.max_angle_y', '角度の範囲: 前後 (ピッチ)', 'float', 60.0,
          'この角度 [度] まで傾けると出力が端になる。小さいほど敏感 (10〜120)。', lo=10.0, hi=120.0, step=1.0),
    _spec('stick.max_angle_z', '角度の範囲: ひねり (ヨー)', 'float', 60.0,
          'この角度 [度] までひねると出力が端になる。ヨーが敏感なら大きくする (10〜120)。', lo=10.0, hi=120.0, step=1.0),
    _spec('throttle.sensitivity', 'スロットル: 感度', 'float', 1.4,
          '手の前後の動き × この値でレバーが動く。大きいほど短い距離で 0〜100% (既定 1.4 ≒ 21 cm。0.3〜5)。', lo=0.3, hi=5.0, step=0.1),
    _spec('throttle.accel_threshold', 'スロットル: 黄色に入る押し込み', 'float', 0.018,
          '約 80% の所で止まったレバーを、この速さ以上で押し込むと黄色の領域 (100% まで) に入る。'
          '1 フレームの動き [m] × 感度。小さいほど入りやすい (0〜0.2)。', lo=0.0, hi=0.2, step=0.002),
    _spec('throttle.rxry_output', 'スロットルの RX / RY を出す', 'bool', True,
          'false = 左手のひねり (RX) と前後 (RY) を vJoy へ出さない (RX / RY は中央)。VIEW で視点に使うとき向け。'),
    _spec('view.ref', 'VIEW: 頭の向きの基準', 'choice', 'hud',
          'VIEW の項目を実行している間、頭の向きを RX / RY に出す。hud = HUD の中心を見た向きが 0。room = ルームの正面 (着座位置のリセットの向き) が 0。',
          choices=['hud', 'room']),
    _spec('view.range_yaw_deg', 'VIEW: 左右の角度', 'float', 90.0, '頭を左右にこの角度 [度] 向けたら RX が端。', lo=10.0, hi=180.0, step=5.0),
    _spec('view.range_pitch_deg', 'VIEW: 上下の角度', 'float', 60.0, '頭を上下にこの角度 [度] 向けたら RY が端。', lo=10.0, hi=90.0, step=5.0),
    _spec('view.deadzone_deg', 'VIEW: 中央の遊び', 'float', 3.0, 'この角度 [度] までの向きは中央 (0) にする。', lo=0.0, hi=30.0, step=0.5),
    _spec('view.invert_x', 'VIEW: 左右を逆に', 'bool', False, 'true = 右を向くと RX が小さくなる。'),
    _spec('view.invert_y', 'VIEW: 上下を逆に', 'bool', False, 'true = 上を向くと RY が小さくなる。'),
    _spec('view.double', 'VIEW: ダブルクリックで押すもの', 'choice', 'button',
          'VIEW の項目を二度引き (スティックの項目は二度倒し) したとき。button = 下の vJoy ボタン、key = 下のキー、off = 使わない。'
          '押している間は VIEW を止め、RX / RY は中央。項目に double を書いたときは、そちらが優先。', choices=['button', 'key', 'off']),
    _spec('view.double_button', 'VIEW: ダブルクリックのボタン', 'int', 10,
          'view.double が button のときの vJoy ボタン番号 (1〜128。10 = Xbox の右スティック押し込みの DirectInput 番号)。', lo=1, hi=128, step=1),
    _spec('view.double_key', 'VIEW: ダブルクリックのキー', 'choice', 'V',
          'view.double が key のときのキーボードのキー。', choices=sorted(KEY_NAMES)),
    _spec('dpad.buttons', '十字キーのボタン', 'intlist4_or_null', None,
          'null = 十字キーは POV だけ。[上, 下, 左, 右] のボタン番号 (1〜128) をカンマで 4 つ書くと、ボタンでも出す。空欄 = null。'),
    _spec('input.trigger_half', 'トリガー: 半押しの深さ', 'float', 0.25,
          'この深さ以上引くと「半押し」とみなす (0〜1)。実機で直す出発点。', lo=0.0, hi=1.0, step=0.01),
    _spec('input.trigger_full', 'トリガー: 引き切りの深さ', 'float', 0.90,
          'この深さ以上引くと「引き切り」とみなす (0〜1)。', lo=0.0, hi=1.0, step=0.01),
    _spec('input.trigger_release', 'トリガー: 戻した深さ', 'float', 0.10,
          'この深さ以下に戻すと「戻した」とみなす。ロックもここで外れる (0〜1)。', lo=0.0, hi=1.0, step=0.01),
    _spec('input.trigger_half_delay', 'トリガー: 半押しを出すまでの待ち (秒)', 'float', 0.15,
          '二段 (both / switch) で、半押しの区間に入ってからこの秒数とどまったら半押しを出す。短いと引き切るときに半押しが先に出やすい。lock では使わない。',
          lo=0.0, hi=1.0, step=0.01),
    _spec('input.trigger_haptic', 'トリガー: 半押しで震える', 'bool', True,
          '半押しが成り立ったとき、そのコントローラーを 1 回短く震わせる。'),
    _spec('input.trigger_mode', 'トリガー: 二段の方式', 'choice', 'lock',
          'lock = 先に成り立った操作だけ (戻すまで他は出ない)。both = 半押しと引き切りが両方出る (引き切っても半押しは残る)。'
          'switch = 引き切ると半押しを外す (戻すまで引き切りだけ)。', choices=['lock', 'both', 'switch']),
    _spec('input.trigger_button_from', 'トリガーのボタンの出し方', 'choice', 'analog',
          'analog = アナログの値の引き切り (trigger_full) でボタン 1 / 9 を押す。steamvr = SteamVR の「押した」イベント (古い出し方)。',
          choices=['analog', 'steamvr']),
    _spec('panel.bg_shape', 'パネル: 背景の形', 'choice', 'circle',
          'パネルの後ろの薄黒い背景。circle = 丸 (既定)、square = 四角、none = 出さない。', choices=['circle', 'square', 'none']),
    _spec('panel.bg_alpha', 'パネル: 背景の濃さ', 'float', 0.43,
          '0 = 透明、1 = 透けない (既定 0.43)。景色が明るくて読みにくいときは大きくする。', lo=0.0, hi=1.0, step=0.05),
    _spec('panel.tilt_deg', 'パネル: 傾き (度)', 'float', 0.0,
          'プラスで上の端が奥へ倒れる (斜面を見上げる形)。パネルの中心を軸に回す (-30〜80)。', lo=-30.0, hi=80.0, step=1.0),
    _spec('panel.side_offset_m', 'パネル: 左右の離れ (m)', 'float', 0.10,
          'HUD の中心から左右のパネルの中心までの横の距離 [m] (0〜0.5)。', lo=0.0, hi=0.5, step=0.005),
    _spec('panel.below_gap_m', 'パネル: HUD からの下がり (m)', 'float', 0.02,
          'HUD の窓の下の端とパネルの上の端の間 [m] (-0.3〜0.5。マイナスで HUD に重なる)。', lo=-0.3, hi=0.5, step=0.005),
    _spec('panel.width_m', 'パネル: 幅 (m)', 'float', 0.16,
          '左右のパネルの幅 [m] (0.05〜0.5)。テクスチャの大きさは変えずに、オーバーレイを大きくする。', lo=0.05, hi=0.5, step=0.01),
    _spec('panel.text_scale', 'パネル: 文字の大きさ', 'float', 1.0,
          '項目と階層の文字の倍率 (0.5〜2.0)。扇形に入らないときは自動で縮む。', lo=0.5, hi=2.0, step=0.05),
    _spec('hud.window_scale', 'HUD: 覗く窓の大きさ (全体)', 'float', 1.0,
          'FAR / FAKEFAR で HUD を切り取る覗く窓の大きさの倍率 (0.3〜1.5)。1.0 = 0.438 x 0.391 m (0.55 m 先)。'
          '板・部品の角度・倍率は変わらない。機種に合わせて小さくする用。', lo=0.3, hi=1.5, step=0.02),
    _spec('hud.window_width_scale', 'HUD: 覗く窓の横幅', 'float', 1.0,
          '覗く窓の横幅だけに掛ける倍率 (0.3〜2.0)。全体の倍率の上に掛ける。横に長く・短くできる。', lo=0.3, hi=2.0, step=0.02),
    _spec('hud.mode', 'HUD の見せ方 (HUD MODE)', 'choice', 'fakefar',
          'このプロファイルの HUD の見せ方。書かなければ、全体の設定 (users/vc_user.json) か既定の fakefar。', choices=['fakefar', 'far', 'plate']),
    _spec('panel.stick_deadzone', 'パネル: 選び始めの倒し量', 'float', 0.60,
          'スティックをこの倒し量 (0.2〜0.95) 以上倒すと、パネルの項目を選ぶ。', lo=0.2, hi=0.95, step=0.01),
    _spec('panel.stick_release', 'パネル: 戻したとみなす倒し量', 'float', 0.45,
          '一度倒したあと、この倒し量 (0.1〜0.9) より内側に戻すと「中央に戻した」とみなす。選び始めより小さく。', lo=0.1, hi=0.9, step=0.01),
    _spec('panel.select_alpha', 'パネル: 選んだ扇形の濃さ', 'float', 0.78,
          '選んだ扇形の塗りの濃さ。0 = 透明、1 = 透けない (既定 0.78)。', lo=0.0, hi=1.0, step=0.05),
    _spec('config.exec', 'コンフィグ: 実行の方式', 'choice', 'flick',
          'flick = 倒しきって素早く戻すと実行 (既定)。hold = 倒したまま少し待つと実行。どちらでも左トリガーの半押しで実行できる。',
          choices=['flick', 'hold']),
    _spec('config.flick_return_sec', 'コンフィグ: flick の戻しの時間 (秒)', 'float', 0.25,
          '倒しきってから、この秒数 (0.05〜1) 以内に戻すと実行する。', lo=0.05, hi=1.0, step=0.01),
    _spec('config.hold_exec_sec', 'コンフィグ: 戻せない操作の長押し (秒)', 'float', 1.5, 'POS RESET と右の DEFAULT は、倒したままこの秒数で実行する (誤って実行しないため)。', lo=0.3, hi=5.0, step=0.1),
    _spec('panel.select_shape', 'パネル: 選んだ扇形の辺', 'choice', 'straight',
          'straight = 外側と内側の辺を直線にする (既定)。arc = 円弧 (0.1.52 まで)。', choices=['straight', 'arc']),
    _spec('panel.select_mark', 'パネル: 選んだ項目の印', 'choice', 'both',
          'sector = 扇形の塗りだけ (0.1.60 まで)。arrow = 中心から項目へ向く矢印だけ。both = 両方 (既定)。', choices=['sector', 'arrow', 'both']),
    _spec('panel.bg_hide_engine_off', 'パネル: エンジン停止中は背景を消す', 'bool', False,
          'true = エンジンを止めている間だけ、左右のパネルの背景を消す (ゲームの字幕にかぶさるとき)。'),   # 0.1.64 (本人 12-08)
    _spec('panel.inner_ring', 'パネル: 中心の円', 'bool', True,
          '中心の円の線を描く (既定 true)。'),
    _spec('panel.stick_dot', 'パネル: スティックの位置の点', 'bool', True,
          'パネルの中心に、スティックの位置を表す点 (◎) を出す (既定 true)。'),
    _spec('panel.aspect', 'パネル: 横長の割合', 'float', 1.15,
          '横 / 縦 (1.0〜2.0、既定 1.15)。項目の間隔と背景だけを横に広げる (文字と中心の円は伸ばさない)。幅は panel.width_m x この値。', lo=1.0, hi=2.0, step=0.05),
    _spec('panel.arrow_scale', 'パネル: 矢印の長さ', 'float', 1.0,
          '矢印の長さの倍率 (0.2〜2.0)。1.0 = 中心から項目の文字の手前まで。', lo=0.2, hi=2.0, step=0.05),
    _spec('panel.tilt_exec', 'パネル: 右の倒し実行の方式', 'choice', 'centre',
          'centre = 中央から倒した瞬間に実行 (今まで通り)。threshold = 倒し量が「実行の閾値」を越えた瞬間に実行し、'
          '「次の実行までの戻し幅」だけ戻すと、また実行できる (中央まで戻さなくてよい)。', choices=['centre', 'threshold']),
    _spec('panel.tilt_exec_min', 'パネル: 実行の閾値', 'float', 0.80,
          'threshold のとき、この倒し量 (0.5〜0.98) を越えた瞬間に実行する。', lo=0.5, hi=0.98, step=0.01),
    _spec('panel.rearm_margin', 'パネル: 次の実行までの戻し幅', 'float', 0.05,
          'threshold のとき、実行の閾値からこれだけ戻すと、また実行できる (0〜0.2)。小さすぎると閾値の付近の揺れで連発し、'
          '大きすぎると押し直すときに角度がずれて隣の項目を選びやすい。', lo=0.0, hi=0.2, step=0.01),
    _spec('panel.slide_exec', 'パネル: 滑り込みで実行', 'bool', False,
          'threshold のとき、閾値を越えたまま隣の項目へ滑り込んでも実行する。false = 一度戻してから越えた項目だけ実行する。'),
    _spec('config.flick_min', 'コンフィグ: flick の倒しきり', 'float', 0.80,
          'コンフィグのパネルで、この倒し量 (0.5〜1) まで倒すと「倒しきり」。', lo=0.5, hi=1.0, step=0.01),
    _spec('config.flick_back', 'コンフィグ: flick の戻し', 'float', 0.75,
          '倒しきった後、0.25 秒以内にこの倒し量より内側へ戻すと実行する (0.3〜0.95。倒しきりより小さく)。', lo=0.3, hi=0.95, step=0.01),
    _spec('panel.glyph_side', 'パネル: 印を出す側', 'choice', 'left',
          'パネルのラベルの横に、割り当てたボタンのパッドの印を自動で出す位置。off = 出さない。', choices=GLYPH_SIDES),
    _spec('panel.glyph_map', 'パネル: ボタン番号と印の対応', 'glyphmap', GLYPH_MAP_DEFAULT,
          '{"vJoy のボタン番号": "印の名前"} の形。印の名前は ' + ' '.join(GLYPH_NAMES) + ' のどれか。書くと既定の表の代わりになる。'),
    # 0.1.16: 起動時の設定 (_joystick.py の STARTUP_SETTINGS)。0.1.17: (HUD REBOOT) の付いたものは HUD REBOOT で、ほかはその場で効く
    _spec('hud.board_dist_m', 'HUD: 板の距離 [m] (HUD REBOOT)', 'float', 0.55,
          '目から板 (HUD の部品を並べる面) までの距離 (0.3〜2.0)。部品の角度と、板・覗く窓の見える大きさは保つ (部品の文字は遠いほど小さく見える。'
          'HUD: 部品の大きさで合わせる)。', lo=0.3, hi=2.0, step=0.01),
    _spec('hud.mnvr_text', 'HUD: MNVR の表示名 (HUD REBOOT)', 'text', 'MNVR',
          'MNVR の印の文字 (英大文字・数字・空白 / . - +)。ゲームに合わせて SNAP などに。'),
    _spec('hud.brake_text', 'HUD: BRAKE の表示名 (HUD REBOOT)', 'text', 'BRAKE', 'BRAKE の印の文字。'),
    _spec('hud.mnvr_hold_sec', 'HUD: MNVR を残す秒数', 'float', 1.5, 'ボタンを離してから MNVR の印を残す秒数。', lo=0.0, hi=10.0, step=0.1),
    _spec('hud.brake_hold_sec', 'HUD: BRAKE を残す秒数', 'float', 0.3, 'ブレーキが 0 に戻ってから BRAKE の印を残す秒数。', lo=0.0, hi=10.0, step=0.1),
    _spec('hud.depth_distance_m', 'HUD: 遠さ [m] (HUD REBOOT)', 'float', 20.0,
          'FAR / FAKEFAR で HUD を見せる遠さ (板の面から奥へ)。0 = 板に貼り付き。', lo=0.0, hi=200.0, step=1.0),
    _spec('hud.fakefar_dist_m', 'HUD: FAKEFAR の置き場所 [m]', 'float', 0.56,
          'FAKEFAR のオーバーレイを板から何 m 奥に置くか。ほかのオーバーレイに隠れない範囲で大きいほど揺れが減る。', lo=0.0, hi=5.0, step=0.01),
    _spec('hud.far_window_clip', 'HUD: FAR で窓の形に切り抜く', 'bool', True, 'true = SACC のようにガラスの形で切り抜く。'),
    _spec('hud.part_angle_scale', 'HUD: 部品の密度 (HUD REBOOT)', 'float', 0.7,
          '配置表の角度に掛ける倍率。小さいほど部品が十字線の方へ寄る (大きさは変えない)。', lo=0.3, hi=1.5, step=0.01),
    _spec('hud.scale', 'HUD: 部品の大きさ (HUD REBOOT)', 'float', 0.85, 'HUD の部品の大きさの倍率 (位置の角度は変えない)。', lo=0.4, hi=1.5, step=0.01),
    _spec('hud.row_bg_alpha', 'HUD: 通知の段の背景の濃さ (HUD REBOOT)', 'float', 0.35, '文字の下の黒い薄板の濃さ (0 = 無し)。', lo=0.0, hi=1.0, step=0.05),
    _spec('hud.clock', 'HUD: 時計を出す (HUD REBOOT)', 'bool', True, '左の時計の段。'),
    _spec('hud.clock_tenths', 'HUD: 時計に 0.1 秒の桁 (HUD REBOOT)', 'bool', True, '動画と見比べる用。false にすると描き直しが減る。'),
    _spec('hud.version_show', 'HUD: 版の表記を出す (HUD REBOOT)', 'bool', True, '右上の版の表記。'),
    _spec('hud.splash_sec', 'HUD: 起動時の表示の秒数 (HUD REBOOT)', 'float', 5.0, '起動時に真ん中に出すシステム名の秒数 (0 = 出さない)。', lo=0.0, hi=30.0, step=0.5),
    _spec('hud.log', 'HUD: デバッグログを出す (HUD REBOOT)', 'bool', True, 'HUD の左上のログ。'),
    _spec('hud.ind_sec', 'HUD: 通知の段を残す秒数', 'float', 2.0, '通知の段 (pulse) を、ボタンを離してから残す秒数の既定 (段ごとの秒数が優先)。', lo=0.0, hi=60.0, step=0.5),
    _spec('hud.bank_scale', 'HUD: バンク角の目盛り (HUD REBOOT)', 'bool', True, 'クロスヘアの下の弧の目盛り (SACC と同じ。指す印は出さない)。'),
    # 0.1.17: EngineStart (パネルの項目 engine_start をダブルトリガー)
    _spec('engine.double_sec', 'エンジン: ダブルトリガーの間 (秒)', 'float', 0.6, 'ENGINE START の 2 回の実行をダブルとみなす間。', lo=0.2, hi=2.0, step=0.05),
    _spec('engine.start_off', 'エンジン: 止めた状態で起動', 'bool', False, 'true = 起動したらエンジンを止めた状態 (HUD なし、ゲームへの出力なし)。パネルの ENGINE START をダブルトリガーでかける。'),
    _spec('engine.reboot_on_start', 'エンジン: かけたら HUD REBOOT', 'bool', False, 'true = エンジンをかけたとき HUD をパネルごと作り直す。false = 隠した HUD を出し直すだけ。'),
    _spec('engine.off_pad', 'エンジン: 止めている間もボタンと十字キー', 'bool', False, 'true = エンジンを止めている間も、ボタンと十字キー (POV) をゲームへ出す (ゲームのメニュー用)。HUD は止まっているので十字の印は出ない。'),
    _spec('engine.keep_window', 'エンジン: 止めている間も窓のふち', 'bool', True, 'true = エンジンを止めている間も、HUD の覗く窓のふち (縦線) は出す (中身だけ消す)。false = HUD ごと隠す。'),
    _spec('engine.boot_once', 'エンジン: 起動の流れは 1 回目だけ', 'bool', False, 'true = 起動の流れ (バーとロゴ) を出すのは 1 回目のエンジン始動だけ。2 回目からはすぐ HUD を出す。false = かけるたびに出す。'),
    _spec('hud.boot_sequence', 'HUD: 起動の流れ (バーとロゴ) (HUD REBOOT)', 'bool', True,
          'true = 起動とエンジン始動のときに、ログ・進み具合のバー・ロゴを出してから HUD を出す。false = ロゴだけ (早く始めたいとき)。'),
    _spec('hud.mnvr_buttons', 'HUD: MNVR を光らせる vJoy のボタン', 'intlist_or_null', None,
          'ここに書いた vJoy のボタン (1〜128、カンマで区切る) が押されている間、HUD の MNVR を光らせる。ボタンの割り当てでもパネルでも、'
          'どちらから出したボタンでも光る。空 = パネルの項目の "hud": "mnvr" だけ。'),
    _spec('hud.bank_wide', 'HUD: バンク角の目盛りを 45° まで (HUD REBOOT)', 'bool', False, 'true = SACC のように広く。45° の線をよけるため、操作インジケーターは左下へ動く。'),
    _spec('hud.bank_center', 'HUD: バンク角の真ん中の 3 本線 (HUD REBOOT)', 'bool', True, '真下の 0° (長) と ±5° (短)。SACC と同じで既定は出す。false で消す。'),
    _spec('hud.bank_radius_deg', 'HUD: バンク角の目盛りの半径 [度] (HUD REBOOT)', 'float', 11.8, '十字線から弧のいちばん下までの角度。大きいほど外 (下) へ。', lo=5.0, hi=25.0, step=0.1),   # 0.1.64 (本人 12-09)
    _spec('hud.indicator_wide_x_deg', 'HUD: 45° のときの操作インジケーター 横 [度] (HUD REBOOT)', 'float', -12.7, 'バンク角を 45° まで出すときの位置。0 に近いほど内側。', lo=-30.0, hi=0.0, step=0.1),
    _spec('hud.indicator_wide_y_deg', 'HUD: 45° のときの操作インジケーター 縦 [度] (HUD REBOOT)', 'float', -10.0, '大きい (0 に近い) ほど上。', lo=-30.0, hi=10.0, step=0.1),
    _spec('hud.debug_crosshair', 'HUD: 基準の十字線', 'bool', True, 'FAKEFAR / FAR で基準の目の真正面に出す十字線 (U キーでも切り替え)。'),
    _spec('hud.crosshair_gap_px', 'HUD: 十字線の真ん中の空き [px]', 'float', 30.0, '中心から腕の始まりまで (0 = 空けない)。その場で効く。', lo=0.0, hi=50.0, step=1.0),   # 0.1.64 (本人 12-09)
    _spec('hud.crosshair_dot', 'HUD: 十字線の真ん中の点', 'bool', True, 'true = 十字線の真ん中に点を描く。その場で効く。'),
    _spec('hud.crosshair_dot_px', 'HUD: 十字線の点の大きさ [px]', 'float', 4.833, '真ん中の点の一辺。', lo=1.0, hi=20.0, step=1.0),
    _spec('exp.cruise', 'クルーズを使う (CRUISE_MODE_ENABLED)', 'bool', True, 'false = パネルの CRUISE の項目を実行しても何もしない。'),
    _spec('exp.panel_press_sec', 'パネル: ボタンを押している時間 (PANEL_PRESS_SEC)', 'float', 0.10, 'パネルの項目でボタンを出すときの押す時間 [秒]。', lo=0.02, hi=1.0, step=0.01),
    _spec('exp.config_gesture_sec', 'コンフィグに入る長さ (CONFIG_GESTURE_SEC)', 'float', 1.5, '両スティックを上に保つ時間 [秒]。', lo=0.5, hi=5.0, step=0.1),
    _spec('exp.joy_legacy_scaling', '操縦桿: 古い計算 (JOY_LEGACY_SCALING)', 'bool', False,
          'true = 角度 x sin(θ/2) の古い計算に戻す (新旧の比較用。第三の入力の検討のために残す)。'),
    _spec('exp.joy_align_to_grab_heading', '操縦桿: つかんだ向きに軸をそろえる (JOY_ALIGN_TO_GRAB_HEADING)', 'bool', True,
          'true = つかんだ瞬間のコントローラーの向きに軸をそろえる (プレイエリアの向きに依存しない)。'),
    _spec('exp.hud_opacity', 'HUD: 不透明度 (HUD_OPACITY) (HUD REBOOT)', 'float', 0.85, '線・文字・記号の不透明度 (0.8〜1.0 が目安)。', lo=0.1, hi=1.0, step=0.05),
    _spec('exp.hud_softness', 'HUD: やわらかさ (HUD_SOFTNESS) (HUD REBOOT)', 'float', 0.15, '縮小したときのやわらかさ。0 = くっきり。', lo=0.0, hi=1.0, step=0.05),
    _spec('exp.hud_render_scale', 'HUD: 内部の絵の細かさ (HUD_RENDER_SCALE) (HUD REBOOT)', 'float', 1.5,
          '1.0 = 以前と同じ、2.0 = 縦横 2 倍 (なめらかだが描き直しが重くなる)。', lo=0.5, hi=3.0, step=0.1),
    _spec('exp.hud_glow_strength', 'HUD: にじむ光の濃さ (HUD_GLOW_STRENGTH) (HUD REBOOT)', 'float', 0.35, '文字と線のまわりの光。', lo=0.0, hi=1.0, step=0.05),
    _spec('exp.hud_font_test', 'HUD: フォント確認の段 (HUD_FONT_TEST) (HUD REBOOT)', 'bool', True,
          'デバッグの段にボタン記号の確認を足す (そろそろ要らない。false で段が減る)。'),
    _spec('exp.throttle_limiter', 'スロットル: リミッター (THROTTLE_ACCELERATOR_LIMITTER)', 'bool', True, 'スロットルを一度止める高さを使う。'),
    _spec('exp.throttle_limit_ratio', 'スロットル: リミッターの高さ (THROTTLE_ACCEL_LIMIT_RATIO)', 'float', 0.8, '止める高さの割合。', lo=0.1, hi=1.0, step=0.01),
    _spec('exp.panel_hide_right_in_pov', 'パネル: 十字キーモードで右パネルを隠す', 'bool', False, 'true = 十字キーモードの間、右パネルを隠す。'),
    _spec('debug.keys', 'コンソールのキー', 'bool', False,
          'コンソールのキー (ショートカット) を使う。false = キーを押しても何もしない (誤爆を防ぐ)。'),
]
SETTING_KEYS = [s['key'] for s in SETTING_SPECS]
# 0.1.5: プロファイルのタブの見出し (キーの頭の部分 → 見出し)。上から順に並べる。どれにも合わないキーは最後の「その他」へ
SETTING_GROUPS = [
    ('スロットル', ['throttle.']),
    ('操縦桿 (デッドゾーン・アンチデッドゾーン)', ['stick.']),
    ('ブレーキ', ['brake.']),
    ('クルーズ', ['cruise.']),
    ('VIEW (頭の向き → RX / RY)', ['view.']),
    ('トリガー', ['input.']),
    ('十字キーとパネル', ['dpad.', 'panel.', 'config.']),
    ('HUD', ['hud.']),
    ('デバッグ', ['debug.']),
    ('エンジン (EngineStart)', ['engine.']),     # 0.1.17
    ('実験・デバッグ', ['exp.']),     # 0.1.16
]



# 0.1.22 (本人 12-07): プロファイルのタブの「よく使うものだけ」(簡易表示) で出すキー。足し引きはここだけ
SIMPLE_SETTING_KEYS = set([
    'throttle.mode', 'throttle.sensitivity',
    'stick.deadzone_x', 'stick.deadzone_y', 'stick.deadzone_z',
    'stick.anti_deadzone_x', 'stick.anti_deadzone_y', 'stick.anti_deadzone_z',
    'stick.max_angle_x', 'stick.max_angle_y', 'stick.max_angle_z',
    'brake.method', 'brake.max', 'cruise.adjust', 'view.ref',
    'panel.width_m', 'panel.text_scale', 'panel.bg_alpha', 'config.exec',
    'hud.mode', 'hud.window_scale', 'hud.scale', 'hud.board_dist_m', 'hud.row_bg_alpha', 'hud.mnvr_buttons',
    'hud.boot_sequence', 'engine.start_off',
    'exp.hud_opacity', 'exp.hud_glow_strength',
    'panel.bg_hide_engine_off',      # 0.1.25: 簡易表示でも出す (本人 12-08: GUI で見つからなかった)
])

# 0.1.24 (本人 12-08): 文字の見え方の設定は HUD の見本 (HudStylePreview) のすぐ下にまとめる (上下にスクロールしなくて済むように)。
#   exp.* のキーでも HUD の見出しに入れ、HUD の見出しの中ではこの順で先頭に並べる。HudStylePreview.KEYS もこれを使う
HUD_STYLE_KEYS = ('hud.row_bg_alpha', 'exp.hud_opacity', 'exp.hud_glow_strength')


def _localize_specs():
    """0.1.22: 設定の名前と説明を言語ファイルから引く (id は setting.<キー>.title / .help)。
    言語ファイルに無ければコードの日本語のまま。見出しは setting.group.<最初の頭> (例: setting.group.throttle)。"""
    for s in SETTING_SPECS:
        s['title'] = vc_lang.get('setting.{}.title'.format(s['key']), s['title'])
        s['help'] = vc_lang.get('setting.{}.help'.format(s['key']), s['help'])
    for i, (title, heads) in enumerate(SETTING_GROUPS):
        SETTING_GROUPS[i] = (vc_lang.get('setting.group.' + heads[0].rstrip('.'), title), heads)


_localize_specs()
SETTING_GROUP_OTHER = T('setting.group.other')

def setting_group_index(key):
    if key in HUD_STYLE_KEYS:                       # 0.1.24: 見本の下へ (HUD の見出し)
        key = 'hud.' + key
    for i, (_, heads) in enumerate(SETTING_GROUPS):
        if any(key.startswith(h) for h in heads):
            return i
    return len(SETTING_GROUPS)


BRAKE_ARG_SPECS = [s for s in SETTING_SPECS if s['key'].startswith('brake.')]
KNOWN_BRAKE_ARGS = [s['key'][len('brake.'):] for s in BRAKE_ARG_SPECS]


# ==============================================================================
# wx に頼らない部品: プロファイルの読み書き・並べ替え
# ==============================================================================
def read_json_ordered(path):
    """JSON を OrderedDict で読む (キーの順を保つ)。失敗したら例外。"""
    with io.open(path, 'r', encoding='utf-8') as f:
        return json.load(f, object_pairs_hook=collections.OrderedDict)


def _slot_sort_key(slot):
    s = str(slot)
    if s.isdigit():
        return (0, int(s), s)
    return (1, 0, s)


def order_item(item):
    """項目 (dict) のキーを決まった順に並べる。知らないキーは後ろにそのまま。"""
    if not isinstance(item, dict):
        return item
    out = collections.OrderedDict()
    for k in ITEM_KEY_ORDER:
        if k in item:
            out[k] = item[k]
    for k in item:
        if k not in out:
            out[k] = item[k]
    return out


def _order_table(table):
    if not isinstance(table, dict):
        return table
    out = collections.OrderedDict()
    for slot in sorted(table.keys(), key=_slot_sort_key):
        out[slot] = order_item(table[slot])
    return out


def _order_side(side, is_left):
    if not isinstance(side, dict):
        return side
    out = collections.OrderedDict()
    if is_left:
        if 'root' in side:
            out['root'] = side['root']
        if 'folders' in side:
            folders = side['folders']
            if isinstance(folders, dict):
                nf = collections.OrderedDict()
                for fname in folders:
                    nf[fname] = _order_table(folders[fname])
                out['folders'] = nf
            else:
                out['folders'] = folders
    else:
        if 'items' in side:
            out['items'] = _order_table(side['items'])
    for k in side:
        if k not in out:
            out[k] = side[k]
    return out


def _order_keys(d, order):
    """dict のキーを order の順にし、知らないキーは後ろにそのまま。"""
    if not isinstance(d, dict):
        return d
    out = collections.OrderedDict()
    for k in order:
        if k in d:
            out[k] = d[k]
    for k in d:
        if k not in out:
            out[k] = d[k]
    return out


def _order_input(inp):
    """input の中を base, unbind, bindings の順に。bindings の行は input, command, args の順。"""
    if not isinstance(inp, dict):
        return inp
    out = _order_keys(inp, INPUT_KEY_ORDER)
    if isinstance(out.get('bindings'), list):
        out['bindings'] = [_order_keys(r, BINDING_KEY_ORDER) for r in out['bindings']]
    return out


def order_profile(data):
    """保存用に、プロファイル全体のキーを決まった順に並べた OrderedDict を返す。"""
    if not isinstance(data, dict):
        return data
    out = collections.OrderedDict()
    for k in TOP_KEY_ORDER:
        if k not in data:
            continue
        if k == 'panels' and isinstance(data[k], dict):
            p = data[k]
            np_ = collections.OrderedDict()
            if 'left_game' in p:
                np_['left_game'] = _order_side(p['left_game'], True)
            if 'right_game' in p:
                np_['right_game'] = _order_side(p['right_game'], False)
            for pk in p:
                if pk not in np_:
                    np_[pk] = p[pk]
            out[k] = np_
        elif k == 'input':
            out[k] = _order_input(data[k])
        elif k == 'profile':
            out[k] = _order_keys(data[k], PROFILE_KEY_ORDER)
        else:
            out[k] = data[k]
    for k in data:
        if k not in out:
            out[k] = data[k]
    return out


def write_profile_file(path, data):
    """data を整えて UTF-8 の JSON で書く。書く前に古いファイルを <path>.bak へ写す。
    返り値 = バックアップを作ったか。失敗したら例外。"""
    text = json.dumps(order_profile(data), ensure_ascii=False, indent=2) + '\n'
    made_bak = False
    if os.path.exists(path):
        with open(path, 'rb') as f:
            old = f.read()
        with open(path + '.bak', 'wb') as f:
            f.write(old)
        made_bak = True
    tmp = path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(tmp, path)
    return made_bak


def list_profile_files():
    """PROFILE_DIR の *.json のファイル名を名前順で返す。"""
    try:
        return sorted(n for n in os.listdir(PROFILE_DIR) if n.lower().endswith('.json'))
    except Exception:
        return []


# ------------------------------------------------------------------------------
# パッドの印 (glyph): ラベルの {A} などと自動の印 (wx に頼らない)
# ------------------------------------------------------------------------------
def split_label_tokens(text):
    """ラベルを [(種類, 値)] に分ける。種類 = 't' (ふつうの字) / 'g' (知っている印。値 = 名前) / 'u' (知らない印。値 = 書いたまま)。
    {A} も {btn:A} も印。知らない名前の {FOO} は字として描かれる ('u')。"""
    text = str(text)
    out = []
    pos = 0
    for m in GLYPH_TOKEN_RE.finditer(text):
        if m.start() > pos:
            out.append(('t', text[pos:m.start()]))
        if m.group(1) in GLYPH_NAMES:
            out.append(('g', m.group(1)))
        else:
            out.append(('u', m.group(0)))
        pos = m.end()
    if pos < len(text):
        out.append(('t', text[pos:]))
    return out


def label_plain_chars(text):
    """HUD の文字の検査に回す字 (知っている印は取り除く)。"""
    text = str(text).replace('\\n', '').replace('\\N', '').replace('\n', '')   # 0.1.15: 改行 (本当の改行か文字の \n) は検査しない
    return ''.join(v for k, v in split_label_tokens(text) if k != 'g')


def glyph_settings(data):
    """(panel.glyph_side, panel.glyph_map)。書いてなければ既定。"""
    st = data.get('settings') if isinstance(data, dict) else None
    st = st if isinstance(st, dict) else {}
    side = st.get('panel.glyph_side', 'left')
    if side not in GLYPH_SIDES:
        side = 'left'
    gmap = st.get('panel.glyph_map')
    try:
        check_glyph_map(gmap)
    except Exception:
        gmap = GLYPH_MAP_DEFAULT
    return side, gmap


def auto_glyph_name(row, gmap):
    """項目に自動で付く印の名前。無ければ None。glyph が false なら None、名前なら強制、無ければ vjoy_button の番号から引く。"""
    g = row.get('glyph')
    if g is False:
        return None
    if isinstance(g, str) and g in GLYPH_NAMES:
        return g
    if row.get('command') != 'vjoy_button':
        return None
    args = row.get('args') if isinstance(row.get('args'), dict) else {}
    num = args.get('button')
    if num is None and isinstance(args.get('buttons'), list) and args['buttons']:
        num = args['buttons'][0]
    if not _is_int(num):
        return None
    name = gmap.get(str(num))
    return name if name in GLYPH_NAMES else None


def label_parts(label, row, side, gmap):
    """見本に描く [(種類, 値)] を作る。ラベルに印のトークンがあれば自動の印は付けない。"""
    parts = split_label_tokens(label)
    if side == 'off' or any(k == 'g' for k, _ in parts):
        return parts
    name = auto_glyph_name(row, gmap)
    if name is None:
        return parts
    if side == 'right':
        return parts + [('t', ' '), ('g', name)]
    return [('g', name), ('t', ' ')] + parts


def trim_parts(parts, maxlen):
    """見本の字数に収める (印は 2 字ぶん)。収まらなければ最後を '..' にする。字だけなら昔の見本と同じ切り方。"""
    total = sum(2 if k == 'g' else len(v) for k, v in parts)
    if total <= maxlen:
        return parts
    lens, cur = [], 0                                   # 0.1.14: 改行があれば、いちばん長い行で比べる
    for k, v in parts:
        if k == 'g':
            cur += 2
            continue
        segs = v.replace('\\n', '\n').replace('\\N', '\n').split('\n')
        for j, seg in enumerate(segs):
            if j > 0:
                lens.append(cur)
                cur = 0
            cur += len(seg)
    lens.append(cur)
    if len(lens) > 1 and max(lens) <= maxlen:
        return parts
    out = []
    left = maxlen - 1
    for k, v in parts:
        w = 2 if k == 'g' else len(v)
        if w <= left:
            out.append((k, v))
            left -= w
        else:
            if k != 'g' and left > 0:
                out.append((k, v[:left]))
            break
    out.append(('t', '..'))
    return out


def check_glyph_map(v):
    """panel.glyph_map の値が正しいか。正しくなければ ValueError。"""
    if not isinstance(v, dict):
        raise ValueError(v)
    for k, g in v.items():
        if not (isinstance(k, str) and k.isdigit() and 1 <= int(k) <= 128):
            raise ValueError(T('gui.glyphmap.bad_number').format(k))
        if not isinstance(g, str) or g not in GLYPH_NAMES:
            raise ValueError(T('gui.glyphmap.bad_name').format(g))


def parse_glyph_map(text):
    """JSON の文字から panel.glyph_map を読む。形が違えば ValueError。"""
    v = json.loads(str(text), object_pairs_hook=collections.OrderedDict)
    check_glyph_map(v)
    return v


def _font_family_name(path):
    """otf / ttf の name 表から字体の名前 (family) を読む。読めなければ None。"""
    import struct
    with open(path, 'rb') as f:
        b = f.read()
    n = struct.unpack('>H', b[4:6])[0]
    for i in range(n):
        tag, _cs, off, _ln = struct.unpack('>4sIII', b[12 + 16 * i:28 + 16 * i])
        if tag != b'name':
            continue
        cnt, so = struct.unpack('>HH', b[off + 2:off + 6])
        best = None
        for j in range(cnt):
            p, _e, _l, nid, ln2, o = struct.unpack('>HHHHHH', b[off + 6 + 12 * j:off + 18 + 12 * j])
            if nid != 1:
                continue
            raw = b[off + so + o:off + so + o + ln2]
            text = raw.decode('utf-16-be') if p in (0, 3) else raw.decode('latin-1')
            if p == 3 or best is None:
                best = text
        return best
    return None


# ------------------------------------------------------------------------------
# ボタンの割り当て (input) を読み書きする道具 (wx に頼らない)
# ------------------------------------------------------------------------------
def normalize_input_name(name):
    """別名 (left.x など) を中の名前にする。"""
    name = str(name).strip()
    return INPUT_ALIASES.get(name, name)


def known_input_names():
    """左右の入力の名前 (別名は含めない)。"""
    return ['{}.{}'.format(h, p) for h in ('left', 'right') for p in INPUT_PARTS]


def is_known_input(name):
    n = normalize_input_name(name)
    return n in known_input_names() or re.match(r'^(left|right)\.b\d+$', n) is not None


def _button_from(data):
    st = data.get('settings') if isinstance(data, dict) else None
    v = st.get('input.trigger_button_from', 'analog') if isinstance(st, dict) else 'analog'
    return 'steamvr' if v == 'steamvr' else 'analog'


def _input_base(data):
    inp = data.get('input') if isinstance(data, dict) else None
    return 'none' if isinstance(inp, dict) and inp.get('base') == 'none' else 'default'


def default_binding_map(base, button_from):
    """既定の割り当て {入力の名前: (命令, 引数)}。base が none なら空。"""
    out = collections.OrderedDict()
    if base == 'none':
        return out
    rows = list(TRIGGER_BUTTON_BINDINGS.get(button_from, TRIGGER_BUTTON_BINDINGS['analog'])) + list(DEFAULT_INPUT_BINDINGS)
    for name, cmd, args in rows:
        out[name] = (cmd, args)
    return out


def managed_input_name(key, button_from):
    """表の入力が実際に指す名前。steamvr 方式のときの「引き切り」は <手>.trigger。"""
    if button_from == 'steamvr' and key.endswith('.trigger_full'):
        return key[:-len('_full')]
    return key


def managed_names(data):
    bf = _button_from(data)
    return set(managed_input_name(k, bf) for k, _ in BIND_TABLE_ROWS)


def _list_of(d, key):
    v = d.get(key) if isinstance(d, dict) else None
    return v if isinstance(v, list) else []


def describe_binding(cmd, args):
    """割り当て 1 つを短い文にする。"""
    args = args if isinstance(args, dict) else {}
    if cmd == 'vjoy_button':
        if _is_int(args.get('button')):
            return T('gui.bind.button').format(args['button'])
        if isinstance(args.get('buttons'), list):
            return T('gui.bind.button').format('+'.join(str(b) for b in args['buttons']))
    elif cmd == 'vjoy_axis' and isinstance(args.get('axis'), str):
        return T('gui.bind.axis').format(args['axis'].replace('HID_USAGE_', ''))
    elif cmd == 'panel_execute':
        return T('gui.bind.panel').format(args.get('panel'))
    elif cmd == 'vjoy_dpad':
        return T('gui.bind.dpad')
    elif cmd == 'key' and key_args_names(args):
        return T('gui.bind.key').format('+'.join(key_args_names(args)))
    elif cmd == 'view':
        return T('gui.bind.view')
    elif cmd == 'vjoy_zone_button':
        b = args.get('buttons')
        if isinstance(b, list) and len(b) == 5:
            return T('gui.bind.zone').format(','.join(str(x) for x in b))
        lo, hi = ZONE_DEFAULT_RANGE.get(args.get('hand'), (0, 0))
        return T('gui.bind.zone_range').format(lo, hi)
    return '{} {}'.format(cmd, json.dumps(args, ensure_ascii=False))


def read_binding_state(data, key):
    """表の 1 行ぶんの今の状態。返り値 dict: name / mode / button / axis / panel / buttons / changed / text。
    mode = default / none / button / axis / panel / zone / custom (複数や特殊で、表では 1 つに決められない)。"""
    bf = _button_from(data)
    name = managed_input_name(key, bf)
    default = default_binding_map(_input_base(data), bf).get(name)
    inp = data.get('input') if isinstance(data.get('input'), dict) else {}
    unbind = [normalize_input_name(n) for n in _list_of(inp, 'unbind')]
    rows = [r for r in _list_of(inp, 'bindings') if isinstance(r, dict) and normalize_input_name(r.get('input', '')) == name]
    st = {'name': name, 'mode': 'default', 'button': None, 'axis': None, 'panel': None, 'buttons': None,
          'changed': False, 'text': '', 'hud': None, 'hud_choices': binding_hud_choices(data)}
    if rows:
        st['changed'] = True
        text = ' + '.join(describe_binding(r.get('command'), r.get('args')) for r in rows)
        keeps_default = default is not None and name not in unbind
        if keeps_default:
            text += T('gui.bind.plus_default').format(describe_binding(default[0], default[1]))
        st['text'] = text
        st['mode'] = 'custom'
        if len(rows) == 1 and not keeps_default:
            cmd = rows[0].get('command')
            args = rows[0].get('args') if isinstance(rows[0].get('args'), dict) else {}
            if args.get('hud') is not None:                    # 0.1.21: 押している間に光らせる HUD の段
                st['hud'] = str(args['hud'])
                args = dict((k, v) for k, v in args.items() if k != 'hud')
            if cmd == 'vjoy_button' and set(args) == set(['button']) and _is_int(args['button']):
                st['mode'], st['button'] = 'button', args['button']
            elif cmd == 'vjoy_axis' and set(args) == set(['axis']) and args['axis'] in VJOY_AXES:
                st['mode'], st['axis'] = 'axis', args['axis']
            elif cmd == 'panel_execute' and set(args) == set(['panel']) and args['panel'] in ('left_game', 'right_game'):
                st['mode'], st['panel'] = 'panel', args['panel']
            elif (cmd == 'vjoy_zone_button' and set(args) <= set(['hand', 'buttons']) and isinstance(args.get('buttons'), list)
                  and len(args['buttons']) == 5 and all(_is_int(x) for x in args['buttons'])):
                st['mode'], st['buttons'] = 'zone', list(args['buttons'])
    elif name in unbind:
        st['changed'] = True
        st['mode'] = 'none'
        st['text'] = T('gui.bind.nothing')
    elif default is not None:
        st['text'] = T('gui.bind.is_default').format(describe_binding(default[0], default[1]))
    else:
        st['text'] = T('gui.bind.nothing')
        if _input_base(data) == 'none':
            st['text'] = T('gui.bind.nothing_base')
    return st


def binding_hud_choices(data):
    """0.1.21: 割り当てで光らせられる HUD の段の名前: MNVR、BRAKE と、プロファイルの通知の段 (hud.indicators) の名前。"""
    out = ['MNVR', 'BRAKE']
    st = data.get('settings') if isinstance(data.get('settings'), dict) else {}
    for d in (st.get('hud.indicators') or []):
        if isinstance(d, dict) and d.get('label'):
            name = str(d.get('id') or d.get('label')).strip().upper()
            if name not in out:
                out.append(name)
    return out


def apply_binding_choice(data, key, choice):
    """表の入力 1 つの割り当てを書き換える。choice = {'mode': default/none/button/axis/panel/zone, 'button', 'axis', 'panel', 'buttons'}。
    この入力の unbind と bindings の行だけを入れ替え、ほかの行・ほかの unbind は触らない。形が悪ければ ValueError。"""
    bf = _button_from(data)
    name = managed_input_name(key, bf)
    mode = choice.get('mode', 'default')
    if mode == 'zone' and not choice.get('buttons'):
        mode = 'default'                  # 番号を決めない区画ボタン = 既定
    inp = data.get('input')
    if not isinstance(inp, dict):
        if inp is not None:
            raise ValueError(T('gui.bind.input_bad'))
        if mode == 'default':
            return
        inp = collections.OrderedDict()
        inp['base'] = 'default'
        data['input'] = inp
    if inp.get('unbind') is not None and not isinstance(inp.get('unbind'), list):
        raise ValueError(T('gui.bind.unbind_bad'))
    if inp.get('bindings') is not None and not isinstance(inp.get('bindings'), list):
        raise ValueError(T('gui.bind.bindings_bad'))
    unbind = [n for n in _list_of(inp, 'unbind') if normalize_input_name(n) != name]
    rows = [r for r in _list_of(inp, 'bindings')
            if not (isinstance(r, dict) and normalize_input_name(r.get('input', '')) == name)]
    if mode != 'default' and name in default_binding_map('default', bf):
        unbind.append(name)                # 既定の割り当てがある入力だけ unbind が要る
    args = collections.OrderedDict()
    cmd = None
    if mode == 'button':
        cmd = 'vjoy_button'
        args['button'] = int(choice['button'])
        rest = name.split('.', 1)[-1]          # トリガーは既定と同じ条件 (ロック・触れてから) を付ける (_joystick.py の既定の割り当てと同じ)
        if rest in ('trigger_full', 'trigger'):
            args['press_needs'] = 'trigger_press_button'
        elif rest == 'trigger_touch':
            args['press_needs'] = 'trigger_pre_press_button'
    elif mode == 'axis':
        cmd = 'vjoy_axis'
        args['axis'] = choice['axis']
    elif mode == 'panel':
        cmd = 'panel_execute'
        args['panel'] = choice['panel']
    elif mode == 'zone':
        cmd = 'vjoy_zone_button'
        args['hand'] = name.split('.')[0]
        args['buttons'] = [int(x) for x in choice['buttons']]
    if cmd is not None and choice.get('hud'):
        args['hud'] = str(choice['hud'])      # 0.1.21: 押している間に光らせる HUD の段
    if cmd is not None:
        row = collections.OrderedDict()
        row['input'] = name
        row['command'] = cmd
        row['args'] = args
        rows.append(row)
    if unbind:
        inp['unbind'] = unbind
    else:
        inp.pop('unbind', None)
    if rows:
        inp['bindings'] = rows
    else:
        inp.pop('bindings', None)


def set_input_base(data, base):
    """input.base を書く。input が無くて default にするなら何も書かない。"""
    inp = data.get('input')
    if not isinstance(inp, dict):
        if inp is not None:
            raise ValueError(T('gui.bind.input_bad'))
        if base == 'default':
            return
        inp = collections.OrderedDict()
        data['input'] = inp
    inp['base'] = base


def other_binding_rows(data):
    """表で扱わない bindings の行 [(bindings の中の番号, 行)]。"""
    inp = data.get('input')
    managed = managed_names(data)
    out = []
    for i, r in enumerate(_list_of(inp, 'bindings')):
        if isinstance(r, dict) and normalize_input_name(r.get('input', '')) in managed:
            continue
        out.append((i, r))
    return out


def store_other_binding(data, index, row):
    """index の行を row にする。index が None なら足す。"""
    inp = data.get('input')
    if not isinstance(inp, dict):
        if inp is not None:
            raise ValueError(T('gui.bind.input_bad'))
        inp = collections.OrderedDict()
        inp['base'] = 'default'
        data['input'] = inp
    rows = inp.get('bindings')
    if rows is None:
        rows = []
        inp['bindings'] = rows
    if not isinstance(rows, list):
        raise ValueError(T('gui.bind.bindings_bad'))
    if index is None:
        rows.append(row)
    else:
        rows[index] = row


def delete_other_binding(data, index):
    inp = data.get('input')
    rows = _list_of(inp, 'bindings')
    if 0 <= index < len(rows):
        del rows[index]
        if not rows:
            inp.pop('bindings', None)


def validate_binding_row(input_name, command, args_text):
    """割り当ての行を調べる。返り値 = (止める問題, 警告, args の dict か None)。知らない入力名は警告、知らない命令と壊れた JSON は止める。"""
    errors, warnings, args = [], [], None
    name = str(input_name).strip()
    if not name:
        errors.append(T('gui.bind.v.no_input'))
    elif not is_known_input(name):
        warnings.append(T('gui.bind.v.unknown_input').format(name))
    if command not in BIND_COMMANDS:
        errors.append(T('gui.bind.v.unknown_command').format(command, ', '.join(BIND_COMMANDS)))
    t = str(args_text).strip()
    if not t:
        args = collections.OrderedDict()
    else:
        try:
            args = json.loads(t, object_pairs_hook=collections.OrderedDict)
        except ValueError as e:
            errors.append(T('gui.bind.v.args_not_json').format(e))
            args = None
        else:
            if not isinstance(args, dict):
                errors.append(T('gui.bind.v.args_not_object'))
                args = None
    if args is not None and not errors:
        if command == 'vjoy_button' and not (_is_int(args.get('button')) and 1 <= args['button'] <= 128) \
                and not isinstance(args.get('buttons'), list):
            warnings.append(T('gui.bind.v.need_button'))
        if command == 'vjoy_axis' and args.get('axis') not in VJOY_AXES:
            warnings.append(T('gui.bind.v.bad_axis').format(', '.join(VJOY_AXES)))
        if command == 'panel_execute' and args.get('panel') not in ('left_game', 'right_game'):
            warnings.append(T('gui.bind.v.bad_panel'))
        if command == 'key':
            names = key_args_names(args)
            if not names:
                warnings.append(T('gui.bind.v.need_key'))
            for k in names:
                if not is_key_name(k):
                    warnings.append(T('gui.bind.v.unknown_key').format(k))
    return errors, warnings, args


def _mtime(path):
    """0.1.12: ファイルの更新時刻。無い・読めないときは None。"""
    try:
        return os.path.getmtime(path) if path else None
    except Exception:
        return None


def cockpit_override_path(profile_path):
    """0.1.11: コクピットのコンフィグのメニューで変えた値のファイル (users/profiles/<名前>.json)。無ければ None。"""
    if not profile_path:
        return None
    for d in USERS_DIRS:
        p = os.path.join(d, 'profiles', os.path.basename(profile_path))
        if os.path.exists(p):
            return p
    return None


def read_cockpit_overrides(profile_path):
    """0.1.11: (ファイル, settings の dict) を返す。無い・読めないときは (None, {})。"""
    p = cockpit_override_path(profile_path)
    if p is None:
        return None, {}
    try:
        with io.open(p, 'r', encoding='utf-8') as f:
            data = json.load(f)
        st = data.get('settings') if isinstance(data, dict) else None
        if isinstance(st, dict):
            return p, st
    except Exception:
        pass
    return None, {}


def drop_cockpit_overrides(path, values):
    """0.1.11: users/ のファイルから、values (キー → 窓が重ねたときの値) と同じ値のキーを消す。
    窓で読んだ後にコクピットで変えた値は残す。返り値 = 消したキーの数。形は _joystick.py の _write_user_json と同じ。"""
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        st = data.get('settings') if isinstance(data, dict) else None
        if not isinstance(st, dict):
            return 0
        gone = [k for k, v in values.items() if k in st and st[k] == v]
        if not gone:
            return 0
        for k in gone:
            st.pop(k)
        tmp = path + '.tmp'
        with io.open(tmp, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'format': 'vc-user-settings', 'format_version': 1, 'settings': st},
                               ensure_ascii=False, indent=2, sort_keys=True))
        os.remove(path)
        os.rename(tmp, path)
        return len(gone)
    except Exception:
        return 0


class ProfileModel(object):
    """今開いているプロファイル (data) とファイルの場所 (path)。2 つのタブ (プロファイル・パネル) が共有する。"""

    def __init__(self):
        self.path = None
        self.data = collections.OrderedDict()
        self.dirty = False
        self.override_path = None     # 0.1.11: 重ねた users/ のファイル
        self.overrides = {}           # 0.1.11: 重ねた値 (キー → 値)
        self.override_mtime = None    # 0.1.12: users/ のファイルの更新時刻 (変わったら読み直す)
        self.override_seen = {}       # 0.1.12: 前に見た users/ の中身 (コクピットが新しく変えた値だけを拾う)

    def load(self, path):
        """読む。返り値 = (成功か, 状態バーに出す 1 行)。失敗したら今の中身は変えない。"""
        try:
            data = read_json_ordered(path)
        except Exception as e:
            return False, T('gui.model.read_failed').format(os.path.basename(path), e)
        if not isinstance(data, collections.OrderedDict):
            return False, T('gui.model.not_object').format(os.path.basename(path))
        self.path = path
        self.data = data
        self.dirty = False
        note = ''
        if data.get('format') != 'vc-profile' or data.get('format_version') != 1:
            note = T('gui.model.not_vc_profile')
        self.override_path, over = read_cockpit_overrides(path)       # 0.1.11: コクピットで変えた値を重ねる
        self.overrides = {}
        self.override_seen = dict(over)                               # 0.1.12
        self.override_mtime = _mtime(cockpit_override_path(path))
        st = self.settings(create=bool(over))
        if over and st is not None:
            changed = []
            for k, v in over.items():
                if st.get(k, _NO_VALUE) != v:
                    st[k] = v
                    changed.append(k)
                # 0.1.27 (全コードのチェック): プロファイルと同じ値も覚える。覚えないと保存で users/ から消えず、
                # 後で窓で値を変えて保存しても、コクピットは users/ の古い値を重ねてしまう
                self.overrides[k] = v
            if changed:
                note += T('gui.model.users_overlay').format(len(changed), ', '.join(sorted(changed)))
        return True, T('gui.model.loaded').format(os.path.basename(path), note)

    def save(self, path=None):
        """書く。返り値 = (成功か, 1 行)。"""
        path = path or self.path
        if not path:
            return False, T('gui.model.no_path')
        try:
            bak = write_profile_file(path, self.data)
        except Exception as e:
            return False, T('gui.model.save_failed').format(os.path.basename(path), e)
        dropped = 0
        if self.overrides and self.override_path and os.path.basename(path) == os.path.basename(self.path or ''):
            dropped = drop_cockpit_overrides(self.override_path, self.overrides)   # 0.1.11: プロファイルに入れたので users/ から消す
            self.overrides = {}
        if os.path.basename(path) != os.path.basename(self.path or ''):
            # 0.1.27 (全コードのチェック): 別名で保存したら、users/ の見張りも新しい名前のファイルに付け替える。
            # 前の名前のままだと、次の保存で前のプロファイルの users/ の値を消してしまう (前のプロファイルの値が抜ける)
            self.override_path, over = read_cockpit_overrides(path)
            self.overrides = {}
            self.override_seen = dict(over)
            self.override_mtime = _mtime(cockpit_override_path(path))
        self.path = path
        self.dirty = False
        return True, T('gui.model.saved').format(
            os.path.basename(path), T('gui.model.bak') if bak else '',
            T('gui.model.users_merged').format(dropped) if dropped else '')

    def poll_overrides(self):
        """0.1.12: users/ のファイルが変わっていたら、コクピットが新しく変えた値を settings に重ねる。
        返り値 = 変わったキーの一覧 (変わらなければ空)。"""
        if not self.path:
            return []
        p = cockpit_override_path(self.path)
        m = _mtime(p)
        if m == self.override_mtime:
            return []
        self.override_mtime = m
        _, over = read_cockpit_overrides(self.path)
        changed = []
        st = self.settings(create=bool(over))
        if st is not None:
            for k, v in over.items():
                if self.override_seen.get(k, _NO_VALUE) == v:
                    continue                   # 前に見たのと同じ (窓で直した値を、古い users/ の値で戻さない)
                if st.get(k, _NO_VALUE) != v:
                    st[k] = v
                    changed.append(k)
                self.overrides[k] = v
        self.override_seen = dict(over)
        if p:
            self.override_path = p
        return changed

    def settings(self, create=False):
        """settings の dict を返す。無ければ create=True で作る。dict でなければ None。"""
        s = self.data.get('settings')
        if isinstance(s, dict):
            return s
        if s is None and create:
            s = collections.OrderedDict()
            self.data['settings'] = s
            return s
        return None


# ------------------------------------------------------------------------------
# パネルの表を触る道具 (data['panels'] の中を探す)
# ------------------------------------------------------------------------------
def panel_root_name(data):
    p = data.get('panels')
    if isinstance(p, dict) and isinstance(p.get('left_game'), dict):
        return str(p['left_game'].get('root', 'main'))
    return 'main'


def get_side(data, side, create=False):
    """side = 'left' か 'right'。そのパネルの dict を返す。create=True なら無いときに作る。"""
    panels = data.get('panels')
    if not isinstance(panels, dict):
        if not create:
            return None
        panels = collections.OrderedDict()
        data['panels'] = panels
    key = 'left_game' if side == 'left' else 'right_game'
    sd = panels.get(key)
    if not isinstance(sd, dict):
        if not create:
            return None
        sd = collections.OrderedDict()
        if side == 'left':
            sd['root'] = 'main'
            sd['folders'] = collections.OrderedDict()
            sd['folders']['main'] = collections.OrderedDict()
        else:
            sd['items'] = collections.OrderedDict()
        panels[key] = sd
    return sd


def get_folders(data, create=False):
    """左パネルの folders (dict) を返す。"""
    sd = get_side(data, 'left', create)
    if sd is None:
        return None
    f = sd.get('folders')
    if not isinstance(f, dict):
        if not create:
            return None
        f = collections.OrderedDict()
        sd['folders'] = f
    return f


def get_table(data, side, fname, create=False):
    """階層 1 つ分の {スロット: 項目} を返す。右は fname を見ない。"""
    if side == 'left':
        folders = get_folders(data, create)
        if folders is None:
            return None
        t = folders.get(fname)
        if not isinstance(t, dict):
            if not create:
                return None
            t = collections.OrderedDict()
            folders[fname] = t
        return t
    sd = get_side(data, 'right', create)
    if sd is None:
        return None
    t = sd.get('items')
    if not isinstance(t, dict):
        if not create:
            return None
        t = collections.OrderedDict()
        sd['items'] = t
    return t


def is_root_level(data, side, fname):
    return side == 'right' or fname == panel_root_name(data)


def valid_slots(table, is_root):
    """_joystick.py が捨てずに残す番号 (1〜8、下の階層の 1 は除く) を数字順で返す。"""
    out = []
    for slot in table:
        s = str(slot)
        if s not in [str(i) for i in range(1, PANEL_SLOT_MAX + 1)]:
            continue
        if not is_root and s == PANEL_BACK_SLOT:
            continue
        if not isinstance(table[slot], dict):
            continue
        out.append(s)
    return sorted(out, key=_slot_sort_key)


def level_entries(data, side, fname, with_parts=False):
    """見本用: その階層の 1〜n 番を [(文字, 種類)] で返す。種類 = item/folder/none/rest/missing/back。
    with_parts=True なら [(文字, 種類, 印つきの部品の並び)] (0.1.4。印は label_parts を見る)。"""
    table = get_table(data, side, fname)
    if table is None:
        return []
    root = is_root_level(data, side, fname)
    vs = valid_slots(table, root)
    n = len(vs) + (0 if root else 1)
    out = []
    gside, gmap = glyph_settings(data)

    def add(text, kind, row):
        if with_parts:
            out.append((text, kind, label_parts(text, row, gside, gmap) if row is not None else [('t', text)]))
        else:
            out.append((text, kind))

    for k in range(1, n + 1):
        if not root and k == 1:
            add('BACK', 'back', None)
            continue
        row = table.get(str(k))
        if not isinstance(row, dict):
            add('', 'missing', None)
            continue
        t = row.get('type')
        if t == 'NONE':
            kind = 'none'
        elif t == 'REST':
            kind = 'rest'
        elif row.get('folder') is not None:
            kind = 'folder'
        else:
            kind = 'item'
        add(str(row.get('label', '')), kind, row)
    return out


# ------------------------------------------------------------------------------
# 警告の判定 (load_input_profile / _read_panel_side と同じ決まり)
# ------------------------------------------------------------------------------
def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_item(where, row, is_left, out):
    known = set(ITEM_KEY_ORDER)
    for k in row:
        if k not in known:
            out.append(('warn', where, T('gui.check.unknown_key').format(k)))
    t = row.get('type')
    if t is not None and t not in ('NONE', 'REST'):
        out.append(('warn', where, T('gui.check.type').format(t)))
    label = row.get('label')
    if label is not None:
        bad = sorted(set(c for c in label_plain_chars(label) if c not in LABEL_OK_CHARS))
        if bad:
            out.append(('info', where, T('gui.check.label_chars').format(' '.join(bad)[:20])))
        for kind, val in split_label_tokens(label):
            if kind == 'u':
                out.append(('warn', where, T('gui.check.unknown_glyph').format(val, ' '.join(GLYPH_NAMES))))
    if 'glyph' in row and row['glyph'] is not False and not (isinstance(row['glyph'], str) and row['glyph'] in GLYPH_NAMES):
        out.append(('warn', where, T('gui.check.glyph').format(' '.join(GLYPH_NAMES), row['glyph'])))
    if 'folder' in row and not is_left:
        out.append(('warn', where, T('gui.check.right_folder')))
    if 'exec' in row:
        if is_left:
            out.append(('warn', where, T('gui.check.exec_left')))
        elif row['exec'] not in ('tilt', 'trigger'):
            out.append(('warn', where, T('gui.check.exec').format(row['exec'])))
    for k in ('hold', 'block_a', 'latch'):
        if k in row and not isinstance(row[k], bool):
            out.append(('warn', where, T('gui.check.bool').format(k, row[k])))
    if 'hud' in row and str(row['hud']).strip().upper() not in _CHECK_HUD_MARKS:
        out.append(('warn', where, T('gui.check.hud').format(
            ' / '.join(_CHECK_HUD_MARKS[len(HUD_MARKS):]) or T('gui.check.hud.rows'), row['hud'])))
    cmd = row.get('command')
    args = row.get('args')
    if args is not None and not isinstance(args, dict):
        out.append(('warn', where, T('gui.bind.v.args_not_object')))
        args = None
    args = args or {}
    if cmd is None:
        if args:
            out.append(('info', where, T('gui.check.args_unused')))
        return
    if cmd not in PANEL_COMMANDS:
        out.append(('warn', where, T('gui.check.command').format(', '.join(PANEL_COMMANDS), cmd)))
        return
    if cmd == 'vjoy_button':
        nums = None
        if isinstance(args.get('buttons'), list):
            nums = args['buttons']
        elif 'button' in args:
            nums = [args['button']]
        if not nums:
            out.append(('warn', where, T('gui.check.need_button')))
        else:
            for b in nums:
                if not _is_int(b) or b < 1 or b > 128:
                    out.append(('warn', where, T('gui.check.button_range').format(b)))
    elif cmd == 'brake':
        for k in args:
            if k not in KNOWN_BRAKE_ARGS:
                out.append(('warn', where, T('gui.check.brake_key').format(k)))
        for s in BRAKE_ARG_SPECS:
            k = s['key'][len('brake.'):]
            if k not in args:
                continue
            v = args[k]
            if s['kind'] == 'choice':
                if v not in s['choices']:
                    out.append(('warn', where, T('gui.check.choice').format(k, '/'.join(s['choices']), v)))
            elif not _is_num(v) or v < s['lo'] or v > s['hi']:
                out.append(('warn', where, T('gui.check.range').format(k, s['lo'], s['hi'], v)))
    elif cmd == 'cruise':
        act = args.get('action', 'toggle')
        if act not in CRUISE_ACTIONS:
            out.append(('warn', where, T('gui.check.cruise').format(', '.join(CRUISE_ACTIONS), act)))
    elif cmd == 'key':
        names = key_args_names(args)
        if not names:
            out.append(('warn', where, T('gui.check.need_key')))
        for k in names:
            if not is_key_name(k):
                out.append(('warn', where, T('gui.check.unknown_keyname').format(k)))


def _check_table(side_label, fname, table, root, is_left, out):
    """階層 1 つ分。_read_panel_side と同じ決まりで、捨てられる行と届かない番号を数える。"""
    kept = []
    for slot in table:
        s = str(slot)
        where = '{} {}/{}'.format(side_label, fname, s)
        if s == '0':
            out.append(('warn', where, T('gui.check.slot0')))
            continue
        if s not in [str(i) for i in range(1, PANEL_SLOT_MAX + 1)]:
            out.append(('warn', where, T('gui.check.slot_range').format(s, PANEL_SLOT_MAX)))
            continue
        if not root and s == PANEL_BACK_SLOT:
            out.append(('warn', where, T('gui.check.slot1')))
            continue
        row = table[slot]
        if not isinstance(row, dict):
            out.append(('warn', where, T('gui.check.item_object')))
            continue
        kept.append(s)
        _check_item(where, row, is_left, out)
    n = len(kept) + (0 if root else 1)
    for s in sorted(kept, key=_slot_sort_key):
        if int(s) > n:
            out.append(('warn', '{} {}/{}'.format(side_label, fname, s),
                        T('gui.check.unreachable').format(n, n)))
    return kept


def validate_panels(data):
    """プロファイルの panels を調べて [(重さ, 場所, 文)] を返す。重さ = 'error' / 'warn' / 'info'。"""
    global _CHECK_HUD_MARKS
    out = []
    if not isinstance(data, dict):
        return [('error', T('gui.check.where.all'), T('gui.check.profile_object'))]
    _CHECK_HUD_MARKS = hud_mark_options(data)          # 0.1.15: 通知の段の名前も hud に書ける
    if len(indicator_list(data)) > IND_SLOTS:
        out.append(('warn', IND_KEY, T('gui.check.ind_max').format(IND_SLOTS, IND_SLOTS + 1)))
    panels = data.get('panels')
    if panels is None:
        return [('info', 'panels', T('gui.check.no_panels'))]
    if not isinstance(panels, dict):
        return [('error', 'panels', T('gui.check.panels_shape'))]
    for k in panels:
        if k not in ('left_game', 'right_game'):
            out.append(('warn', 'panels', T('gui.check.unknown_key').format(k)))
    if 'left_game' in panels:
        side = panels['left_game']
        if not isinstance(side, dict):
            out.append(('error', 'left_game', T('gui.check.panel_object')))
        else:
            for k in side:
                if k not in ('root', 'folders', 'latch'):
                    out.append(('warn', 'left_game', T('gui.check.unknown_key_plain').format(k)))
            if 'latch' in side and not isinstance(side['latch'], bool):
                out.append(('warn', 'left_game', T('gui.check.latch').format(side['latch'])))
            root = str(side.get('root', 'main'))
            folders = side.get('folders') or {}
            if not isinstance(folders, dict):
                out.append(('error', 'left_game', T('gui.check.folders_shape')))
            else:
                if root not in folders:
                    out.append(('warn', 'left_game', T('gui.check.no_root').format(root)))
                tables = {}
                for fname in folders:
                    if not isinstance(folders[fname], dict):
                        out.append(('warn', 'left ' + str(fname), T('gui.check.folder_shape')))
                        continue
                    kept = _check_table('left', fname, folders[fname], fname == root, True, out)
                    tables[fname] = dict((s, folders[fname][s]) for s in kept)
                _check_folder_links(root, tables, out)
    if 'right_game' in panels:
        side = panels['right_game']
        if not isinstance(side, dict):
            out.append(('error', 'right_game', T('gui.check.panel_object')))
        else:
            for k in side:
                if k not in ('items', 'latch'):
                    out.append(('warn', 'right_game', T('gui.check.unknown_key_extra').format(
                        k, T('gui.check.right_no_folders') if k == 'folders' else '')))
            if 'latch' in side and not isinstance(side['latch'], bool):
                out.append(('warn', 'right_game', T('gui.check.latch').format(side['latch'])))
            items = side.get('items') or {}
            if not isinstance(items, dict):
                out.append(('error', 'right_game', T('gui.check.items_shape')))
            else:
                _check_table('right', 'items', items, True, False, out)
    return out


def _check_folder_links(root, tables, out):
    """folder の指す先が無い・循環している・ルートから届かないフォルダを調べる。"""
    seen = set([root])

    def visit(name, path):
        for slot in sorted(tables.get(name, {}).keys(), key=_slot_sort_key):
            row = tables[name][slot]
            target = row.get('folder')
            if target is None:
                continue
            target = str(target)
            where = 'left {}/{}'.format(name, slot)
            if target not in tables:
                out.append(('warn', where, T('gui.check.folder_missing').format(target)))
            elif target in path:
                out.append(('warn', where, T('gui.check.folder_loop').format(target)))
            else:
                seen.add(target)
                visit(target, path + [target])

    visit(root, [root])
    for fname in tables:
        if fname not in seen:
            out.append(('info', 'left ' + str(fname), T('gui.check.folder_unreachable')))


# ------------------------------------------------------------------------------
# ログの追いかけ (wx に頼らない)
# ------------------------------------------------------------------------------
class LogTail(object):
    """ファイルの終わりを追いかけて、足された行を返す。縮んだら (= ジョイスティックの再起動) 先頭から読み直す。"""

    def __init__(self, path):
        self.path = path
        self.pos = 0
        self.partial = b''
        self.started = False
        self.skip_first = False
        self.had_file = False

    def poll(self):
        """返り値 = (ファイルがあるか, 最初から読み直したか, 新しい行のリスト)。ファイルの読み書きの失敗は例外のまま返す。"""
        try:
            size = os.path.getsize(self.path)
        except OSError:
            reset = self.had_file
            self.had_file = False
            self.pos = 0
            self.partial = b''
            self.started = False
            return False, reset, []
        self.had_file = True
        reset = False
        if not self.started:
            self.started = True
            if size > LOG_FIRST_READ_MAX_BYTES:
                self.pos = size - LOG_FIRST_READ_MAX_BYTES
                self.skip_first = True
            else:
                self.pos = 0
        elif size < self.pos:
            reset = True
            self.pos = 0
            self.partial = b''
            self.skip_first = False
        if size == self.pos:
            return True, reset, []
        with open(self.path, 'rb') as f:
            f.seek(self.pos)
            chunk = f.read(min(size - self.pos, LOG_READ_CHUNK_BYTES))
        self.pos += len(chunk)
        parts = (self.partial + chunk).split(b'\n')
        self.partial = parts.pop()
        if self.skip_first:
            if parts:
                parts.pop(0)
                self.skip_first = False
            else:
                self.partial = b''
        lines = [p.decode('utf-8', 'replace').rstrip('\r') for p in parts]
        return True, reset, lines


# ==============================================================================
# wx の部品
# ==============================================================================
def _gray(st):
    st.SetForegroundColour(wx.Colour(*GRAY))
    return st


def _bold(st):
    f = st.GetFont()
    f.SetWeight(wx.FONTWEIGHT_BOLD)
    st.SetFont(f)
    return st


def parse_intlistn(text, n):
    """'1,2,3' -> [1, 2, 3]。空欄は None。形が違えば ValueError (各 1〜128 の整数 n 個)。"""
    raw = str(text).replace('、', ',').replace(',', ' ').replace('[', ' ').replace(']', ' ').split()
    if not raw:
        return None
    nums = [int(x) for x in raw]
    if (n is not None and len(nums) != n) or any(x < 1 or x > 128 for x in nums):   # 0.1.19: n = None は何個でも
        raise ValueError(text)
    return nums


def parse_intlist4(text):
    """'1,2,3,4' -> [1, 2, 3, 4]。空欄は None。形が違えば ValueError (各 1〜128 の整数 4 つ)。"""
    return parse_intlistn(text, 4)


_PAD_FONT = {'tried': False, 'face': None}


def load_pad_font():
    """印の字体を読んで、字体の名前を返す。読めなければ None (そのとき印は [A] のような名前で出す)。1 回だけ試す。
    wx.Font.AddPrivateFont は wx 4.1 以上。無ければ AttributeError なので、その旨を 1 行出して名前の表示にする。"""
    if _PAD_FONT['tried']:
        return _PAD_FONT['face']
    _PAD_FONT['tried'] = True
    for path in GLYPH_FONT_PATHS:
        if not os.path.exists(path):
            continue
        try:
            ok = wx.Font.AddPrivateFont(path)
            fam = _font_family_name(path)
            if ok is False or not fam:
                print('[VC] 印の字体を登録できません: {}'.format(path))
                continue
            f = wx.Font(10, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, fam)
            if f.IsOk() and f.GetFaceName().lower() == fam.lower():
                _PAD_FONT['face'] = fam
                return fam
            print('[VC] 印の字体が使えません (名前が合わない): {}'.format(fam))
        except Exception as e:
            print('[VC] 印の字体を読めません (wx 4.1 以上が要ります): {}'.format(e))
    return None


def make_pad_font(size):
    """印の字体の wx.Font。読めていなければ None。"""
    face = load_pad_font()
    if not face:
        return None
    try:
        return wx.Font(size, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL, False, face)
    except Exception:
        return None


def _wrap_text(win, text, width):
    """(0.1.29) text を、win の文字で width [px] に収まるよう改行する (日本語のように空白の無い文も折る)。
    空白があればそこで折るのを優先する。元の改行は残す。"""
    out = []
    for para in text.split('\n'):
        line = ''
        for ch in para:
            if line and win.GetTextExtent(line + ch)[0] > width:
                cut = line.rfind(' ')
                if cut > len(line) // 2:                    # 空白が後ろの方にあれば、そこで折る (英語)
                    out.append(line[:cut])
                    line = line[cut + 1:] + ch
                else:
                    out.append(line)
                    line = ch
            else:
                line += ch
        out.append(line)
    return '\n'.join(out)


def _fmt_default(v):
    if v is None:
        return 'null'
    if isinstance(v, list):
        return json.dumps(v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if v is True:
        return 'true'
    if v is False:
        return 'false'
    return str(v)


class ParamRow(wx.Panel):
    """設定 1 つぶんの行: [書く] キー名 / 部品 / 既定値 / 1 行の説明。
    書くのチェックを外すと、部品は灰色で既定値を見せるだけ (= ファイルにキーを書かない)。"""

    def __init__(self, parent, spec, on_change, write_label=T('gui.row.write'), strip_prefix=''):
        wx.Panel.__init__(self, parent)
        self.spec = spec
        self.on_change = on_change
        self.loading = False
        shown = spec['key'][len(strip_prefix):] if strip_prefix and spec['key'].startswith(strip_prefix) else spec['key']
        self.chk = wx.CheckBox(self, label=write_label)
        title = _bold(wx.StaticText(self, label='{}   {}'.format(shown, spec['title'])))
        self.ctrl = self._make_ctrl(spec)
        self.nullchk = None
        if spec['kind'] == 'floatnull':
            self.nullchk = wx.CheckBox(self, label=T('gui.row.use_number'))
        self.state = _gray(wx.StaticText(self, label=''))
        help_st = _gray(wx.StaticText(self, label=spec['help']))
        top = wx.BoxSizer(wx.HORIZONTAL)
        top.Add(self.chk, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        top.Add(title, 0, wx.ALIGN_CENTER_VERTICAL)
        mid = wx.BoxSizer(wx.HORIZONTAL)
        mid.AddSpacer(24)
        if self.nullchk is not None:
            mid.Add(self.nullchk, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        mid.Add(self.ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        mid.Add(self.state, 0, wx.ALIGN_CENTER_VERTICAL)
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(top, 0, wx.TOP, 4)
        v.Add(mid, 0, wx.TOP, 2)
        v.Add(help_st, 0, wx.LEFT | wx.TOP, 24)
        self.SetSizer(v)
        self.chk.Bind(wx.EVT_CHECKBOX, self._on_event)
        if self.nullchk is not None:
            self.nullchk.Bind(wx.EVT_CHECKBOX, self._on_event)
        kind = spec['kind']
        if kind == 'choice':
            self.ctrl.Bind(wx.EVT_CHOICE, self._on_event)
        elif kind == 'bool':
            self.ctrl.Bind(wx.EVT_CHECKBOX, self._on_event)
        elif kind == 'int':
            self.ctrl.Bind(wx.EVT_SPINCTRL, self._on_event)
            self.ctrl.Bind(wx.EVT_TEXT, self._on_event)
        elif kind in ('intlist4_or_null', 'intlist_or_null', 'glyphmap', 'text'):
            self.ctrl.Bind(wx.EVT_TEXT, self._on_event)
        else:
            self.ctrl.Bind(wx.EVT_SPINCTRLDOUBLE, self._on_event)
            self.ctrl.Bind(wx.EVT_TEXT, self._on_event)

    def _make_ctrl(self, spec):
        kind = spec['kind']
        if kind in ('intlist4_or_null', 'intlist_or_null'):
            self.last_list = None
            return wx.TextCtrl(self, size=(160, -1))
        if kind == 'glyphmap':
            self.last_list = spec['default']
            return wx.TextCtrl(self, size=(560, -1))
        if kind == 'choice':
            return wx.Choice(self, choices=list(spec['choices']))
        if kind == 'text':                                   # 0.1.16: HUD に出す文字 (大文字にする)
            return wx.TextCtrl(self, size=(200, -1))
        if kind == 'bool':
            return wx.CheckBox(self, label='true')
        if kind == 'int':
            return wx.SpinCtrl(self, min=int(spec['lo']), max=int(spec['hi']), initial=int(spec['default']), size=(120, -1))
        c = wx.SpinCtrlDouble(self, min=spec['lo'], max=spec['hi'], initial=0.0, inc=spec['step'] or 0.1, size=(130, -1))   # 0.1.19: step の無い設定で落ちて窓が出なかった
        c.SetDigits(3)
        return c

    def get_value(self):
        kind = self.spec['kind']
        if kind == 'choice':
            i = self.ctrl.GetSelection()
            return self.ctrl.GetString(i) if i != wx.NOT_FOUND else self.spec['default']
        if kind == 'bool':
            return bool(self.ctrl.GetValue())
        if kind == 'text':
            v = self.ctrl.GetValue().strip().upper()
            return v if v and all(c in LABEL_OK_CHARS for c in v) else self.spec['default']
        if kind == 'int':
            return int(self.ctrl.GetValue())
        if kind in ('intlist4_or_null', 'intlist_or_null'):
            try:
                self.last_list = parse_intlistn(self.ctrl.GetValue(), 4 if kind == 'intlist4_or_null' else None)
            except Exception:
                pass                # 形が悪い間は、最後に正しかった値のまま
            return self.last_list
        if kind == 'glyphmap':
            try:
                self.last_list = parse_glyph_map(self.ctrl.GetValue())
            except Exception:
                pass                # 形が悪い間は、最後に正しかった値のまま
            return self.last_list
        if kind == 'floatnull' and not self.nullchk.GetValue():
            return None
        return float(round(self.ctrl.GetValue(), 4))

    def set_value(self, v):
        kind = self.spec['kind']
        if kind == 'choice':
            i = self.ctrl.FindString(str(v))
            if i == wx.NOT_FOUND:
                raise ValueError(v)
            self.ctrl.SetSelection(i)
        elif kind == 'bool':
            if not isinstance(v, bool):
                raise ValueError(v)
            self.ctrl.SetValue(v)
        elif kind == 'text':
            if not isinstance(v, str):
                raise ValueError(v)
            self.ctrl.ChangeValue(v)
        elif kind == 'int':
            if not _is_int(v):
                raise ValueError(v)
            self.ctrl.SetValue(v)
        elif kind in ('intlist4_or_null', 'intlist_or_null'):
            if v is None:
                self.ctrl.ChangeValue('')
            else:
                if (not isinstance(v, list) or (kind == 'intlist4_or_null' and len(v) != 4)
                        or not all(_is_int(n) and 1 <= n <= 128 for n in v)):
                    raise ValueError(v)
                self.ctrl.ChangeValue(', '.join(str(n) for n in v))
            self.last_list = v
        elif kind == 'glyphmap':
            check_glyph_map(v)
            self.ctrl.ChangeValue(json.dumps(v, ensure_ascii=False))
            self.last_list = v
        else:
            if kind == 'floatnull':
                self.nullchk.SetValue(v is not None)
                if v is None:
                    self.ctrl.SetValue(0.0)
                    return
            if not _is_num(v):
                raise ValueError(v)
            self.ctrl.SetValue(float(v))

    def load(self, present, value):
        """ファイルの状態を出す。present = キーが書いてあるか。値が型に合わなければ既定値を見せる。"""
        self.loading = True
        try:
            ok = False
            if present:
                try:
                    self.set_value(value)
                    ok = True
                except Exception:
                    ok = False
            if not ok:
                self.set_value(self.spec['default'])
            self.chk.SetValue(bool(present))
            self._refresh()
        finally:
            self.loading = False

    def _refresh(self):
        on = self.chk.GetValue() and self.IsEnabled()
        self.ctrl.Enable(on)
        if self.nullchk is not None:
            self.nullchk.Enable(on)
            if self.spec['kind'] == 'floatnull':
                self.ctrl.Enable(on and self.nullchk.GetValue())
        d = _fmt_default(self.spec['default'])
        if self.spec['kind'] in ('intlist4_or_null', 'intlist_or_null'):
            n4 = self.spec['kind'] == 'intlist4_or_null'
            try:
                parse_intlistn(self.ctrl.GetValue(), 4 if n4 else None)
            except Exception:
                d = T('gui.row.bad_intlist').format(d, T('gui.row.bad_intlist.four') if n4 else T('gui.row.bad_intlist.list'))
        if self.spec['kind'] == 'glyphmap':
            try:
                parse_glyph_map(self.ctrl.GetValue())
            except Exception:
                d = T('gui.row.bad_glyphmap').format(d, ' '.join(GLYPH_NAMES))
        if self.chk.GetValue():
            self.state.SetLabel(T('gui.row.default').format(d))
        else:
            self.state.SetLabel(T('gui.row.default_unset').format(d))
        self.Layout()

    def set_active(self, flag):
        """行ごと使えなくする / 戻す。"""
        self.Enable(flag)
        self.chk.Enable(flag)
        self._refresh()

    def _on_event(self, event):
        event.Skip()
        if self.loading:
            return
        self._refresh()
        self.on_change(self)


# ------------------------------------------------------------------------------
# タブ 1: ログ
# ------------------------------------------------------------------------------
class LogTab(wx.Panel):
    def __init__(self, parent, frame, log_path=None):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.tail = LogTail(log_path or LOG_PATH)
        self.log_path = log_path or LOG_PATH
        self.lines = []
        self.paused = False
        self.exists = None
        self.flt = ''
        self.stale = False              # 0.1.27: 見えていない間に行が増えた (見えたときに 1 回だけ描き直す)

        self.txt = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP | wx.TE_RICH2)
        self.txt.SetFont(wx.Font(10, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        try:                            # 黒い背景に明るい文字 (警告は黄、エラーは薄い赤)
            self.txt.SetBackgroundColour(wx.Colour(*LOG_BG))
            self.txt.SetForegroundColour(wx.Colour(*LOG_FG))
            self._set_log_colour(LOG_FG)
        except Exception:
            pass
        self.hint = _gray(wx.StaticText(self, label=T('gui.log.empty')))
        self.filter_box = wx.TextCtrl(self, size=(200, -1))
        self.btn_pause = wx.ToggleButton(self, label=T('gui.log.pause'))
        self.btn_clear = wx.Button(self, label=T('gui.log.clear'))
        self.btn_open = wx.Button(self, label=T('gui.log.open_folder'))

        bar = wx.BoxSizer(wx.HORIZONTAL)
        bar.Add(wx.StaticText(self, label=T('gui.log.filter')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        bar.Add(self.filter_box, 0, wx.RIGHT, 12)
        bar.Add(self.btn_pause, 0, wx.RIGHT, 6)
        bar.Add(self.btn_clear, 0, wx.RIGHT, 6)
        bar.Add(self.btn_open, 0, wx.RIGHT, 12)
        bar.Add(_gray(wx.StaticText(self, label=T('gui.log.filter.hint'))), 0, wx.ALIGN_CENTER_VERTICAL)
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(bar, 0, wx.ALL, 8)
        v.Add(self.hint, 0, wx.LEFT | wx.BOTTOM, 10)
        v.Add(self.txt, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.SetSizer(v)

        self.filter_box.Bind(wx.EVT_TEXT, self.on_filter)
        self.btn_pause.Bind(wx.EVT_TOGGLEBUTTON, self.on_pause)
        self.btn_clear.Bind(wx.EVT_BUTTON, self.on_clear)
        self.btn_open.Bind(wx.EVT_BUTTON, self.on_open)
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.on_timer, self.timer)
        self.timer.Start(LOG_POLL_MS)

    def stop(self):
        try:
            self.timer.Stop()
        except Exception:
            pass

    def add_note(self, text):
        """この窓からの 1 行を、ログの表示に足す (ファイルには書かない)。"""
        try:
            line = '[VC-GUI] ' + text
            self.lines.append(line)
            if not self.frame.page_visible(self):
                self.stale = True               # 0.1.27: 見えていない間は覚えておくだけ
            elif not self.paused and (not self.flt or self.flt.lower() in line.lower()):
                self._append_lines([line])
        except Exception:
            pass

    def _set_log_colour(self, rgb):
        self.txt.SetDefaultStyle(wx.TextAttr(wx.Colour(*rgb), wx.Colour(*LOG_BG)))

    @staticmethod
    def _line_colour(line):
        low = line.lower()
        if 'error' in low or 'exception' in low or 'traceback' in low or 'エラー' in line:
            return LOG_ERR
        if 'warn' in low or '警告' in line:
            return LOG_WARN
        return LOG_FG

    def _append_lines(self, lines):
        """行を足す。警告・エラーの行は色を変える。
        0.1.27 (Muse #171): 同じ色が続く行はまとめて 1 回の AppendText にし、2 行以上なら Freeze/Thaw で挟む
        (1 行ずつ書くと、行の数だけ描き直しと色の切り替えが起きて重い)。"""
        if not lines:
            return
        runs = []                               # [(色, [行...]), ...]
        for line in lines:
            rgb = self._line_colour(line)
            if runs and runs[-1][0] == rgb:
                runs[-1][1].append(line)
            else:
                runs.append((rgb, [line]))
        many = len(lines) > 1
        if many:
            self.txt.Freeze()
        try:
            for rgb, chunk in runs:
                try:
                    self._set_log_colour(rgb)
                except Exception:
                    pass
                self.txt.AppendText('\n'.join(chunk) + '\n')
            try:
                self._set_log_colour(LOG_FG)
            except Exception:
                pass
        finally:
            if many:
                self.txt.Thaw()
        self.txt.ShowPosition(self.txt.GetLastPosition())

    def _visible_lines(self, lines):
        if not self.flt:
            return lines
        f = self.flt.lower()
        return [l for l in lines if f in l.lower()]

    def refresh_view(self):
        self.stale = False
        shown = self._visible_lines(self.lines)
        self.txt.Freeze()
        try:
            self.txt.SetValue('')
            self._append_lines(shown)
        finally:
            self.txt.Thaw()

    def on_visible(self):
        """(0.1.27) タブが前に出た・窓が最小化から戻ったとき: 見えていない間に増えた行を 1 回で出す。"""
        if self.stale and not self.paused:
            self.refresh_view()

    def on_timer(self, event):
        if self.frame.is_moving():
            return                              # 0.1.23: 窓を動かしている間は読まない (動かし終えたら続きから読む)
        try:
            exists, reset, new_lines = self.tail.poll()
        except Exception as e:
            self.frame.set_status(T('gui.log.read_failed').format(e))
            return
        if exists != self.exists:
            self.exists = exists
            self.hint.Show(not exists)
            self.Layout()
        visible = self.frame.page_visible(self)    # 0.1.27: 読むのは今まで通り (ファイルの位置を進める)。出すのは見えているときだけ
        if reset:
            self.lines = []
            if not visible:
                self.stale = True
            elif not self.paused:
                self.refresh_view()
            self.frame.set_status(T('gui.log.emptied'))
        if not new_lines:
            return
        self.lines.extend(new_lines)
        over = len(self.lines) > LOG_MAX_LINES + 200
        if over:
            self.lines = self.lines[-LOG_MAX_LINES:]
        if not visible:
            self.stale = True
            return
        if self.paused:
            return
        if over or self.stale:                  # 0.1.27: 見えていない間に溜めた分があれば、足さずに描き直す
            self.refresh_view()
            return
        shown = self._visible_lines(new_lines)
        if shown:
            self._append_lines(shown)

    def on_filter(self, event):
        self.flt = self.filter_box.GetValue().strip()
        if not self.paused:
            self.refresh_view()

    def on_pause(self, event):
        self.paused = self.btn_pause.GetValue()
        self.btn_pause.SetLabel(T('gui.log.resume') if self.paused else T('gui.log.pause'))
        if not self.paused:
            self.refresh_view()
        self.frame.set_status(T('gui.log.paused') if self.paused else T('gui.log.resumed'))

    def on_clear(self, event):
        self.lines = []
        self.txt.SetValue('')
        self.frame.set_status(T('gui.log.cleared'))

    def on_open(self, event):
        folder = os.path.dirname(self.log_path)
        try:
            if sys.platform == 'win32':
                os.startfile(folder)
            else:
                self.frame.set_status(T('gui.log.folder_windows_only').format(folder))
        except Exception as e:
            self.frame.set_status(T('gui.log.folder_failed').format(e))


# ------------------------------------------------------------------------------
# タブ 2: 設定 (古い configurator.py と同じ項目。PadConfig 経由)
# ------------------------------------------------------------------------------
CONFIG_ITEMS = [
    # (PadConfig の属性名, 種類, 英語の元の文, 日本語)
    ('trigger_pre_press_button', 'bool', 'Triggers pre press button', 'トリガーを軽く押したときのボタン'),
    ('trigger_press_button', 'bool', 'Triggers press button', 'トリガーを引き切ったときのボタン'),
    ('multibutton_trackpad', 'bool', '5 Button touchpad', 'タッチパッドを 5 つのボタンにする'),
    ('multibutton_trackpad_center_haptic', 'bool', 'Haptic feedback for trackpad button zones', 'タッチパッドの区画で振動させる'),
    ('touchpad_always_updates', 'bool', 'Touchpad mapping to axis while untouched (axis move to center when released)',
     '触っていないときも軸に出す (離すと軸が中央に戻る)'),
    ('vertical_wheel', 'bool', 'Steering wheel is vertical', 'ハンドルを縦に置く'),
    ('joystick_updates_only_when_grabbed', 'bool', 'Joystick moves only when grabbed (by right grip)', 'つかんでいる間だけスティックが動く (右グリップ)'),
    ('joystick_grabbing_switch', 'bool', 'Joystick grab is a switch', 'つかむ操作をスイッチにする'),
    ('edit_mode', 'bool', 'Layout edit mode', '配置の編集モード'),
    ('wheel_grabbed_by_grip', 'bool', 'Manual wheel grabbing', 'ハンドルを手でつかむ'),
    ('wheel_grabbed_by_grip_toggle', 'bool', 'Continuous (index, checked) or toggle (vive) wheel gripping',
     '握り続ける (index、チェックあり) / 切り替え (vive)'),
    ('wheel_show_wheel', 'bool', 'Show Wheel Overlay', 'ハンドルのオーバーレイを出す'),
    ('wheel_show_hands', 'bool', 'Show Hands Overlay', '手のオーバーレイを出す'),
    ('wheel_degrees', 'int', 'Wheel Degrees', 'ハンドルの回る角度 (度)'),
    ('wheel_centerforce', 'int', 'Center Force', '中央に戻す力'),
]
CONFIG_INT_MAX = {'wheel_degrees': 10000, 'wheel_centerforce': 100}


def config_item_label(jp, en):
    """0.1.23 (本人 12-08: 設定タブが英語になりきっていない): 日本語のときは「日本語   [元の英語]」、ほかの言語では元の英語だけ。"""
    return '{}   [{}]'.format(jp, en) if vc_lang.current() == vc_lang.BASE_LANGUAGE else en


class ConfigTab(wx.Panel):
    def on_language(self, evt):
        """0.1.21: 言語を選んだ。users/vc_user.json に書く (VC コンソールとコクピットは次に開いたときから)。"""
        i = self.lang_choice.GetSelection()
        if 0 <= i < len(self.lang_names):
            path = vc_lang.save_user_language(self.lang_names[i])
            self.msg.SetLabel(T('gui.language.saved', path=path) if path else T('gui.language.failed'))

    def on_color_preset(self, evt):
        """0.1.28: 文字の色の組を選んだ。users/vc_user.json の ui.color_preset に書く (VC コンソールを次に開いたときから)。"""
        i = self.color_choice.GetSelection()
        if 0 <= i < len(self.color_names):
            path = vc_lang.save_user_setting('ui.color_preset', self.color_names[i])
            self.msg.SetLabel(T('gui.color_preset.saved', path=path) if path else T('gui.color_preset.failed'))

    def on_grid_font(self, evt):
        """0.1.29: 表の文字の大きさを選んだ。users/vc_user.json の ui.grid_font_px に書き、プロファイルの表にすぐ効かせる。"""
        i = self.font_choice.GetSelection()
        if 0 <= i < len(GRID_FONT_CHOICES):
            px = GRID_FONT_CHOICES[i]
            path = vc_lang.save_user_setting('ui.grid_font_px', px)
            self.msg.SetLabel(T('gui.grid_font.saved', path=path) if path else T('gui.grid_font.failed'))
            tab = getattr(self.frame, 'settings_tab', None)
            if tab is not None and hasattr(tab, 'apply_grid_font'):
                tab.apply_grid_font(px)

    def __init__(self, parent, frame):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.config = None
        self.ctrls = collections.OrderedDict()
        self.loading = False
        v = wx.BoxSizer(wx.VERTICAL)
        self.msg = _gray(wx.StaticText(self, label=''))
        v.Add(self.msg, 0, wx.ALL, 8)
        # 0.1.21: 言語 (lang/vc_<名前>.json)。users/vc_user.json の ui.language に書き、次に開いたときから効く
        lrow = wx.BoxSizer(wx.HORIZONTAL)
        lrow.Add(wx.StaticText(self, label=T('gui.language')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.lang_names = vc_lang.available()
        self.lang_choice = wx.Choice(self, choices=[vc_lang.language_title(n) for n in self.lang_names])
        if vc_lang.current() in self.lang_names:
            self.lang_choice.SetSelection(self.lang_names.index(vc_lang.current()))
        self.lang_choice.Bind(wx.EVT_CHOICE, self.on_language)
        lrow.Add(self.lang_choice, 0)
        # 0.1.28: 文字の色の組 (GUI_COLOR_PRESETS)。言語と同じ行に並べ、同じく次に開いたときから効く
        lrow.Add(wx.StaticText(self, label=T('gui.color_preset')), 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)
        self.color_names = sorted(GUI_COLOR_PRESETS.keys(), key=lambda n: (n != 'classic', n))
        self.color_choice = wx.Choice(self, choices=[T('gui.color_preset.' + n) if n in ('classic', 'contrast') else n
                                                     for n in self.color_names])
        if GUI_COLOR_PRESET_NOW in self.color_names:
            self.color_choice.SetSelection(self.color_names.index(GUI_COLOR_PRESET_NOW))
        self.color_choice.Bind(wx.EVT_CHOICE, self.on_color_preset)
        lrow.Add(self.color_choice, 0)
        # 0.1.29: プロファイルの表の文字の大きさ [px]。その場で効く (表が作られていれば)
        lrow.Add(wx.StaticText(self, label=T('gui.grid_font')), 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)
        self.font_choice = wx.Choice(self, choices=['{} px'.format(n) for n in GRID_FONT_CHOICES])
        if gui_grid_font_px() in GRID_FONT_CHOICES:
            self.font_choice.SetSelection(GRID_FONT_CHOICES.index(gui_grid_font_px()))
        self.font_choice.Bind(wx.EVT_CHOICE, self.on_grid_font)
        lrow.Add(self.font_choice, 0)
        v.Add(lrow, 0, wx.ALL, 8)
        box = wx.StaticBox(self, label=T('gui.config.head'))
        bs = wx.StaticBoxSizer(box, wx.VERTICAL)
        for key, kind, en, jp in CONFIG_ITEMS:
            if kind == 'bool':
                c = wx.CheckBox(self, label=config_item_label(jp, en))
                c.Bind(wx.EVT_CHECKBOX, lambda e, k=key: self.on_change(k))
                bs.Add(c, 0, wx.ALL, 3)
            else:
                c = wx.SpinCtrl(self, min=0, max=CONFIG_INT_MAX.get(key, 100), size=(120, -1))
                c.Bind(wx.EVT_SPINCTRL, lambda e, k=key: self.on_change(k))
                c.Bind(wx.EVT_TEXT_ENTER, lambda e, k=key: self.on_change(k))
                row = wx.BoxSizer(wx.HORIZONTAL)
                row.Add(c, 0, wx.RIGHT, 8)
                row.Add(wx.StaticText(self, label=config_item_label(jp, en)), 0, wx.ALIGN_CENTER_VERTICAL)
                bs.Add(row, 0, wx.ALL, 3)
            self.ctrls[key] = c
        v.Add(bs, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.btn_reload = wx.Button(self, label=T('gui.config.reload'))
        self.btn_reload.Bind(wx.EVT_BUTTON, lambda e: self.read_config(ask=False))
        v.Add(self.btn_reload, 0, wx.ALL, 8)
        self.SetSizer(v)
        self.read_config(ask=True)

    def _set_enabled(self, flag):
        for c in self.ctrls.values():
            c.Enable(flag)

    def read_config(self, ask=True):
        """PadConfig を作って値を出す。壊れていたら古い configurator と同じく、既定値で作り直すかを聞く。"""
        if self.config is None:
            try:
                from steam_vr_wheel import PadConfig, ConfigException
            except Exception as e:
                self.msg.SetLabel(T('gui.config.import_failed').format(e))
                self._set_enabled(False)
                return
            try:
                self.config = PadConfig()
            except ConfigException as e:
                if not ask:
                    self.msg.SetLabel(T('gui.config.file_error').format(e))
                    self._set_enabled(False)
                    return
                msg = T('gui.config.file_error.rebuild').format(e)
                if wx.MessageBox(msg, 'Config Error', wx.YES_NO | wx.ICON_QUESTION) == wx.YES:
                    try:
                        self.config = PadConfig(load_defaults=True)
                    except Exception as e2:
                        self.msg.SetLabel(T('gui.config.rebuild_failed').format(e2))
                        self._set_enabled(False)
                        return
                else:
                    self.msg.SetLabel(T('gui.config.unusable'))
                    self._set_enabled(False)
                    return
            except Exception as e:
                self.msg.SetLabel(T('gui.config.read_failed').format(e))
                self._set_enabled(False)
                return
        self.msg.SetLabel('')
        self._set_enabled(True)
        self.loading = True
        try:
            for key, c in self.ctrls.items():
                try:
                    c.SetValue(getattr(self.config, key))
                except Exception as e:
                    self.frame.set_status(T('gui.config.key_read_failed').format(key, e))
        finally:
            self.loading = False

    def on_change(self, key):
        if self.loading or self.config is None:
            return
        try:
            setattr(self.config, key, self.ctrls[key].GetValue())
            self.frame.set_status(T('gui.config.saved').format(key))
        except Exception as e:
            self.frame.set_status(T('gui.config.save_failed').format(key, e))


# ------------------------------------------------------------------------------
# タブ 3: プロファイル (settings)
# ------------------------------------------------------------------------------
class SettingsTab(wx.Panel):
    GRID_FORM = False                       # 0.1.27: 表の形 (SettingsGridTab) なら True。説明の文を形で選ぶ

    def __init__(self, parent, frame):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.model = frame.model
        self.rows = []
        self.style_preview = None
        sc = wx.ScrolledWindow(self)
        sc.SetScrollRate(0, 12)
        v = wx.BoxSizer(wx.VERTICAL)
        self._build_head(sc, v)
        # 0.1.5: 見出しごとにまとめて並べ、上の「移動」で見出しへ飛ぶ (項目が増えて長くなったため)
        # 0.1.22 (本人 12-07): 「移動」はスクロールの外 (タブの一番上) に固定し、いつでも飛べるようにする。
        #   「よく使うものだけ」で SIMPLE_SETTING_KEYS の項目だけにする (簡易表示)。
        bar = wx.Panel(self)
        jump = wx.BoxSizer(wx.HORIZONTAL)
        jump.Add(wx.StaticText(bar, label=T('gui.profile.jump')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.ch_jump = wx.Choice(bar, choices=[])
        jump.Add(self.ch_jump, 0, wx.RIGHT, 16)
        self.chk_simple = wx.CheckBox(bar, label=T('gui.profile.simple'))
        self.chk_simple.SetToolTip(T('gui.profile.simple.tip'))
        jump.Add(self.chk_simple, 0, wx.ALIGN_CENTER_VERTICAL)
        bar.SetSizer(jump)
        self.ch_jump.Bind(wx.EVT_CHOICE, self.on_jump)
        self.chk_simple.Bind(wx.EVT_CHECKBOX, lambda e: self.apply_simple())
        self.group_heads = {}
        self.jump_targets = []      # [(見出しの文字, 見出しの部品)]。「移動」の並び
        self.row_lines = {}         # ParamRow → その下の区切り線 (簡易表示で一緒に隠す)
        # sorted は安定 (同じ見出しの中は元の順)。0.1.24: HUD の見出しでは見本に効く HUD_STYLE_KEYS を先頭に (見本のすぐ下)
        specs = sorted(SETTING_SPECS, key=lambda s: (setting_group_index(s['key']),
                                                     HUD_STYLE_KEYS.index(s['key']) if s['key'] in HUD_STYLE_KEYS else len(HUD_STYLE_KEYS)))
        last_group = None
        for spec in specs:
            gi = setting_group_index(spec['key'])
            if gi != last_group:
                last_group = gi
                title = SETTING_GROUPS[gi][0] if gi < len(SETTING_GROUPS) else SETTING_GROUP_OTHER
                head = _bold(wx.StaticText(sc, label='■ ' + title))
                self.group_heads[gi] = head
                self.jump_targets.append((title, head))
                v.Add(head, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)
                if gi < len(SETTING_GROUPS) and SETTING_GROUPS[gi][1][0] == 'hud.':
                    self.style_preview = HudStylePreview(sc, self)     # 0.1.22: HUD の文字の見え方の見本
                    v.Add(self.style_preview, 0, wx.LEFT | wx.BOTTOM, 8)
            row = ParamRow(sc, spec, self.on_row_change)
            self.rows.append(row)
            v.Add(row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
            line = wx.StaticLine(sc)
            self.row_lines[row] = line
            v.Add(line, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)
        self._build_sections(sc, v)
        sc.SetSizer(v)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(bar, 0, wx.EXPAND | wx.ALL, 6)
        outer.Add(wx.StaticLine(self), 0, wx.EXPAND)
        outer.Add(sc, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.sc = sc
        self.vsizer = v
        self._fill_jump()

    def _build_head(self, sc, v):
        """(0.1.27) プロファイルの名前と見出し (id / name / note) の欄。行の形でも表の形でも使う。"""
        self.name_st = _bold(wx.StaticText(sc, label=''))
        v.Add(self.name_st, 0, wx.ALL, 8)
        # プロファイルの見出し (profile の id / name / note)。空にしたらキーごと消す
        self.loading_head = False
        self.head_ctrls = {}
        self.head_box = wx.Panel(sc)
        gs = wx.FlexGridSizer(3, 2, 4, 8)
        hw = 300 if self.GRID_FORM else 700           # 0.1.27: 表の形では下の欄を 2 列にするので細く
        for key, title, style, size in (('id', T('gui.profile.head.id'), 0, (hw, -1)),
                                         ('name', T('gui.profile.head.name'), 0, (hw, -1)),
                                         ('note', T('gui.profile.head.note'), wx.TE_MULTILINE, (hw, 56 if self.GRID_FORM else 70))):
            gs.Add(wx.StaticText(self.head_box, label=title), 0, wx.ALIGN_TOP | wx.TOP, 4)
            c = wx.TextCtrl(self.head_box, style=style, size=size)
            gs.Add(c, 0)
            c.Bind(wx.EVT_TEXT, lambda e, k=key: self.on_head_text(e, k))
            self.head_ctrls[key] = c
        self.head_box.SetSizer(gs)
        v.Add(self.head_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        v.Add(self._wrap(_gray(wx.StaticText(sc, label=T('gui.profile.write.help.grid' if self.GRID_FORM else 'gui.profile.write.help')))),
              0, wx.LEFT | wx.BOTTOM, 8)

    def _wrap(self, st, width=460):
        """0.1.27: 表の形では下の欄を 2 列にするので、長い説明は折り返す (行の形はそのまま)。
        0.1.29: wx の Wrap は空白でしか折らず、日本語の文は折れなかった → 文字の幅を測って自分で改行を入れる。"""
        if self.GRID_FORM:
            try:
                st.SetLabel(_wrap_text(st, st.GetLabel(), width))
            except Exception:
                pass
        return st

    def _build_sections(self, sc, v, v2=None):
        """(0.1.27) 設定の一覧の後ろの欄 (HUD の上下、通知の段、一覧に無い設定)。行の形でも表の形でも使う。
        表の形: HUD の上下の「中心」「上下」は表の行 (SettingsGridTab._add_pos_rows)。ここはボタンだけ。通知の段と一覧に無い設定は v2 (右の列) へ。"""
        v2 = v if v2 is None else v2
        # 0.1.16: HUD の上下 (hud.position の adjust)。基本は 窓の中心 → 板の中心 の軸。軸を上下に動かす (RECENTER は使わない)
        head = _bold(wx.StaticText(sc, label='■ ' + T('gui.profile.section.position')))
        self.jump_targets.append((T('gui.profile.section.position'), head))
        v.Add(head, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)
        ph = wx.BoxSizer(wx.HORIZONTAL)
        if self.GRID_FORM:
            v.Add(self._wrap(_gray(wx.StaticText(sc, label=T('gui.profile.grid.pos.help')))), 0, wx.LEFT | wx.BOTTOM, 8)
        else:
            v.Add(_gray(wx.StaticText(sc, label=T('gui.profile.position.help'))), 0, wx.LEFT | wx.BOTTOM, 8)
            ph.Add(wx.StaticText(sc, label=T('gui.profile.position.center')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
            self.pos_center = wx.Choice(sc, choices=[T('gui.profile.position.eye'), T('gui.profile.position.low')])
            ph.Add(self.pos_center, 0, wx.RIGHT, 12)
            ph.Add(wx.StaticText(sc, label=T('gui.profile.position.up')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
            self.pos_up = wx.SpinCtrlDouble(sc, min=-0.3, max=0.3, initial=0.0, inc=0.001, size=(120, -1))
            self.pos_up.SetDigits(3)
            ph.Add(self.pos_up, 0, wx.RIGHT, 12)
        self.pos_reset = wx.Button(sc, label=T('gui.profile.position.reset'))
        ph.Add(self.pos_reset, 0, wx.RIGHT, 12)
        self.pos_clear = wx.Button(sc, label='POS RESET')      # 0.1.18 (#164 のお願い 3): コクピットのコンフィグの POS RESET と同じ
        self.pos_clear.SetToolTip(T('gui.profile.position.clear.tip'))
        ph.Add(self.pos_clear, 0, wx.RIGHT, 12)
        self.hud_reboot = wx.Button(sc, label='HUD REBOOT')     # 0.1.17: HUD だけ作り直す ((HUD REBOOT) の設定を効かせる)
        self.hud_reboot.SetToolTip(T('gui.profile.hud_reboot.tip'))
        ph.Add(self.hud_reboot, 0)
        v.Add(ph, 0, wx.LEFT | wx.BOTTOM, 8)
        self.pos_loading = False
        if not self.GRID_FORM:
            self.pos_center.Bind(wx.EVT_CHOICE, lambda e: self.on_pos(False))
            self.pos_up.Bind(wx.EVT_SPINCTRLDOUBLE, lambda e: self.on_pos(False))
        self.pos_reset.Bind(wx.EVT_BUTTON, lambda e: self.on_pos(True))
        self.pos_clear.Bind(wx.EVT_BUTTON, lambda e: self.on_pos_clear())
        self.hud_reboot.Bind(wx.EVT_BUTTON, lambda e: self.frame.send_cmd({'cmd': 'debug', 'name': 'hud_reboot'}))
        # 0.1.15: HUD の通知の段 (hud.indicators)
        head = _bold(wx.StaticText(sc, label='■ ' + T('gui.profile.section.indicators')))
        self.jump_targets.append((T('gui.profile.section.indicators'), head))
        v2.Add(head, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)
        v2.Add(self._wrap(_gray(wx.StaticText(sc, label=T('gui.profile.indicators.help').format(IND_SLOTS))), 380), 0, wx.LEFT | wx.BOTTOM, 8)
        self.ind_lst = wx.ListCtrl(sc, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 130 if self.GRID_FORM else 150))
        widths = (40, 120, 90, 70, 70, 60) if self.GRID_FORM else (50, 200, 140, 90, 90, 120)   # 0.1.29: 表の形は右の列が狭い (Muse #176)
        for i, (t, w) in enumerate(((T('gui.profile.indicators.col.row'), widths[0]), (T('gui.profile.indicators.col.label'), widths[1]), (T('gui.profile.indicators.col.buttons'), widths[2]), (T('gui.profile.indicators.col.mode'), widths[3]), (T('gui.profile.indicators.col.sec'), widths[4]), ('id', widths[5]))):
            self.ind_lst.InsertColumn(i, t, width=w)
        v2.Add(self.ind_lst, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        ih = wx.BoxSizer(wx.HORIZONTAL)
        self.ind_btns = {}
        for key, label in (('add', T('gui.add')), ('edit', T('gui.edit')), ('del', T('gui.delete')), ('up', T('gui.up')), ('down', T('gui.down'))):
            b = wx.Button(sc, label=label, style=wx.BU_EXACTFIT if self.GRID_FORM else 0)
            b.Bind(wx.EVT_BUTTON, lambda e, k=key: self.on_ind(k))
            ih.Add(b, 0, wx.RIGHT, 6)
            self.ind_btns[key] = b
        v2.Add(ih, 0, wx.ALL, 8)
        self.ind_lst.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self.on_ind('edit'))
        head = _bold(wx.StaticText(sc, label=T('gui.profile.section.extra')))
        self.jump_targets.append((T('gui.profile.section.extra'), head))
        v2.Add(head, 0, wx.ALL, 8)
        self.extra = wx.TextCtrl(sc, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP, size=(-1, 70 if self.GRID_FORM else 120))
        v2.Add(self.extra, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

    def _fill_jump(self):
        """0.1.22: 「移動」の選択肢を、いま見えている見出しだけで作り直す。"""
        self.jump_shown = [(t, h) for t, h in self.jump_targets if h.IsShown()]
        self.ch_jump.Set([t for t, _ in self.jump_shown])

    def apply_simple(self):
        """0.1.22: 「よく使うものだけ」の入り切り。SIMPLE_SETTING_KEYS に無い項目と、中身が空になった見出しを隠す。"""
        simple = self.chk_simple.GetValue()
        seen = set()
        for row in self.rows:
            on = (not simple) or row.spec['key'] in SIMPLE_SETTING_KEYS
            row.Show(on)
            self.row_lines[row].Show(on)
            if on:
                seen.add(setting_group_index(row.spec['key']))
        for gi, head in self.group_heads.items():
            head.Show(gi in seen)
        self.vsizer.Layout()
        self.sc.FitInside()
        self._fill_jump()

    def on_jump(self, event):
        """0.1.5: 選んだ見出しまで巻き戻す。"""
        i = self.ch_jump.GetSelection()
        head = self.jump_shown[i][1] if 0 <= i < len(self.jump_shown) else None
        if head is None:
            return
        try:
            y = self.sc.CalcUnscrolledPosition(head.GetPosition())[1]
            self.sc.Scroll(0, max(0, y // 12))
        except Exception as e:
            self.frame.set_status(T('gui.profile.jump_failed').format(e))

    def on_model_loaded(self):
        settings = self.model.settings()
        prof = self.model.data.get('profile')
        name = prof.get('name') if isinstance(prof, dict) else None
        self.name_st.SetLabel(T('gui.profile.title').format(name or os.path.basename(self.model.path or '')))
        self.loading_head = True
        try:
            head_ok = prof is None or isinstance(prof, dict)
            for key, c in self.head_ctrls.items():
                val = prof.get(key) if isinstance(prof, dict) else None
                c.ChangeValue('' if val is None else str(val))
                c.Enable(head_ok)
        finally:
            self.loading_head = False
        usable = settings is not None or self.model.data.get('settings') is None
        for row in self.rows:
            key = row.spec['key']
            present = bool(settings) and key in settings
            row.load(present, settings[key] if present else None)
            row.set_active(usable)
        if self.style_preview is not None:
            self.style_preview.Refresh()
        extra_lines = []
        if settings:
            for k in settings:
                if k not in SETTING_KEYS and k not in (IND_KEY, 'hud.position'):   # 0.1.15 / 0.1.16: 上の一覧と HUD の上下で
                    extra_lines.append('{} = {}'.format(k, json.dumps(settings[k], ensure_ascii=False)))
        if not usable:
            extra_lines.append(T('gui.profile.settings_bad'))
        self.extra.SetValue('\n'.join(extra_lines) if extra_lines else T('gui.none'))
        self._ind_fill()
        self._pos_fill()
        for b in self.ind_btns.values():
            b.Enable(usable)
        self.sc.Layout()
        self.sc.FitInside()

    def _pos_state(self):
        """0.1.16: settings の hud.position (無ければ既定の形)。"""
        st = (self.model.settings() or {}).get('hud.position')
        st = dict(st) if isinstance(st, dict) else {}
        adj = st.get('adjust') if isinstance(st.get('adjust'), dict) else {}
        adj = dict((k, list(adj[k]) if isinstance(adj.get(k), list) and len(adj[k]) == 2 else [0.0, 0.0]) for k in ('low', 'eye'))
        st['adjust'] = adj
        if st.get('center') not in ('eye', 'low'):
            st['center'] = 'eye'
        return st

    def _pos_fill(self):
        self.pos_loading = True
        try:
            st = self._pos_state()
            self.pos_center.SetSelection(0 if st['center'] == 'eye' else 1)
            try:
                self.pos_up.SetValue(float(st['adjust'][st['center']][1]))
            except (TypeError, ValueError):
                self.pos_up.SetValue(0.0)
        finally:
            self.pos_loading = False

    def on_pos_clear(self):
        """0.1.18: POS RESET。プロファイルの hud.position を消し、コクピットへ None を送る (コクピットは users/ の保存も消して既定に戻す)。"""
        settings = self.model.settings(create=False)
        if settings is not None and 'hud.position' in settings:
            settings.pop('hud.position')
            self.frame.mark_dirty()
        self._pos_fill()
        self.frame.send_setting_live('hud.position', None, False)   # remove=False: users/ の値に戻さず、コクピットで reset_position

    def on_pos(self, reset):
        """0.1.16: HUD の上下を settings の hud.position に書き、コクピットへその場で送る。リセット = 今の中心の上下を 0 に。"""
        if self.pos_loading:
            return
        settings = self.model.settings(create=True)
        if settings is None:
            return
        st = self._pos_state()
        center = 'eye' if self.pos_center.GetSelection() <= 0 else 'low'
        if center != st['center'] and not reset:
            st['center'] = center                    # 中心を変えたら、その中心の上下を見せる (値は変えない)
            settings['hud.position'] = st
            self._pos_fill()
        else:
            up = 0.0 if reset else round(float(self.pos_up.GetValue()), 4)
            st['adjust'][center][1] = up
            st['center'] = center
            if reset:
                st['adjust'][center][0] = 0.0
            settings['hud.position'] = st
            if reset:
                self._pos_fill()
        self.frame.mark_dirty()
        self.frame.send_setting_live('hud.position', settings['hud.position'], False)

    def _ind_fill(self, select=None):
        """0.1.15: 通知の段の一覧を作り直す。"""
        self.ind_lst.DeleteAllItems()
        for i, d in enumerate(indicator_list(self.model.data)):
            btn, mode, sec = indicator_text(d)
            n = self.ind_lst.InsertItem(i, str(i + 1) if i < IND_SLOTS else T('gui.profile.indicators.hidden'))
            for col, val in ((1, str(d.get('label', ''))), (2, btn), (3, mode), (4, sec), (5, str(d.get('id', '')))):
                self.ind_lst.SetItem(n, col, val)
        if select is not None and 0 <= select < self.ind_lst.GetItemCount():
            self.ind_lst.Select(select)
            self.ind_lst.EnsureVisible(select)

    def on_ind(self, what):
        """0.1.15: 通知の段の 足す / 直す / 消す / 上へ / 下へ。settings の hud.indicators を書き換えて、コクピットへその場で送る。"""
        settings = self.model.settings(create=True)
        if settings is None:
            return
        raw = settings.get(IND_KEY)
        lst = list(raw) if isinstance(raw, list) else []
        i = self.ind_lst.GetFirstSelected()
        sel = None
        if what in ('edit', 'del', 'up', 'down') and not (0 <= i < len(lst)):
            self.frame.set_status(T('gui.pick_row'))
            return
        if what in ('add', 'edit'):
            dlg = IndicatorDialog(self, lst[i] if what == 'edit' and isinstance(lst[i], dict) else None)
            try:
                if dlg.ShowModal() != wx.ID_OK:
                    return
                d = dlg.get_value()
            finally:
                dlg.Destroy()
            if what == 'add':
                lst.append(d)
                sel = len(lst) - 1
            else:
                lst[i] = d
                sel = i
        elif what == 'del':
            del lst[i]
            sel = min(i, len(lst) - 1)
        elif what == 'up' and i > 0:
            lst[i - 1], lst[i] = lst[i], lst[i - 1]
            sel = i - 1
        elif what == 'down' and i < len(lst) - 1:
            lst[i + 1], lst[i] = lst[i], lst[i + 1]
            sel = i + 1
        else:
            return
        if lst:
            settings[IND_KEY] = lst
        else:
            settings.pop(IND_KEY, None)
        self._ind_fill(sel)
        self.frame.mark_dirty()
        self.frame.send_setting_live(IND_KEY, settings.get(IND_KEY), IND_KEY not in settings)

    def on_head_text(self, event, key):
        event.Skip()
        if self.loading_head:
            return
        data = self.model.data
        prof = data.get('profile')
        text = self.head_ctrls[key].GetValue()
        if prof is None:
            if text == '':
                return
            prof = collections.OrderedDict()
            data['profile'] = prof
        if not isinstance(prof, dict):
            return
        if text == '':
            prof.pop(key, None)     # 空ならキーを書かない (名前は id → ファイル名の順に代わりが使われる)
        else:
            prof[key] = text
        if key == 'name':
            self.name_st.SetLabel(T('gui.profile.title').format(text or os.path.basename(self.model.path or '')))
        self.frame.mark_dirty()

    def style_value(self, key):
        """見本 (HudStylePreview) に使う値 (0〜1)。書かない行は既定値。"""
        for row in self.rows:
            if row.spec['key'] == key:
                try:
                    v = row.get_value() if row.chk.GetValue() else row.spec['default']
                    return max(0.0, min(1.0, float(v)))
                except Exception:
                    return float(row.spec['default'])
        return 0.0

    def on_row_change(self, row):
        key = row.spec['key']
        settings = self.model.settings(create=True)
        if settings is None:
            return
        on = row.chk.GetValue()
        if on and key in settings and _same_setting_value(settings[key], row.get_value()):
            return      # 0.1.14: 値が変わっていない (読み込みのときの wx のイベントが後から届いたもの)。送らない (#159、コクピットが重くなる)
        if not on and key not in settings:
            return
        if self.style_preview is not None and key in HudStylePreview.KEYS:
            self.style_preview.Refresh()
        if on:
            settings[key] = row.get_value()
        elif key in settings:
            del settings[key]
        self.frame.mark_dirty()
        self.frame.send_setting_live(key, settings.get(key), not row.chk.GetValue())   # 0.1.12: その場でコクピットへ


def _num_text(v, kind):
    """(0.1.27) 数の設定を表に出す文字にする。小数は必ず小数点を出し、0.0005 のような細かい桁も切らない (10 桁まで)。
    本人 12-10: wx の小数の部品 (FloatProperty) では小数の値が全部読み込まれていなかった → 数の行は文字の行にして、ここで書く。"""
    if kind == 'int':
        return str(int(v))
    t = '{:.10f}'.format(float(v)).rstrip('0')
    if t.endswith('.'):
        t += '0'
    return '0.0' if t == '-0.0' else t


def _num_parse(raw):
    """(0.1.27) 表の文字を数にする。全角の数字・小数点・マイナスも受ける (_NUM_WIDE)。読めなければ ValueError。"""
    return float(str(raw).translate(_NUM_WIDE).strip())


_NUM_WIDE = dict((0xFF10 + i, ord('0') + i) for i in range(10))     # 全角の 0〜9 → 半角
_NUM_WIDE.update({0xFF0E: ord('.'), 0xFF0D: ord('-'), 0x2212: ord('-'), 0xFF0B: ord('+'), 0x3000: ord(' ')})


class SashGrip(wx.Panel):
    """(0.1.29、本人 12-11) 上下の仕切りの「つまみ」の帯。Windows の仕切りは細くて見えにくいので、下の欄の上に
    つまみの印 (横線 3 本) を描いた帯を置き、ここをつかんで上下に引くと仕切りが動く (カーソルは上下の矢印)。"""
    H = 12

    def __init__(self, parent, split):
        wx.Panel.__init__(self, parent, size=(-1, self.H))
        self.split = split
        self.SetMinSize((-1, self.H))
        self.SetCursor(wx.Cursor(wx.CURSOR_SIZENS))
        try:
            self.SetToolTip(T('gui.profile.grid.sash.tip'))
        except Exception:
            pass
        self._grab = None
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_LEFT_DOWN, self.on_down)
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_MOUSE_CAPTURE_LOST, lambda e: setattr(self, '_grab', None))

    def on_paint(self, event):
        dc = wx.PaintDC(self)
        w, h = self.GetClientSize()
        face = wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE)
        dc.SetBackground(wx.Brush(face.ChangeLightness(88)))          # 地より少し暗い帯
        dc.Clear()
        dc.SetPen(wx.Pen(face.ChangeLightness(60)))
        dc.DrawLine(0, 0, w, 0)
        dc.DrawLine(0, h - 1, w, h - 1)
        dc.SetPen(wx.Pen(face.ChangeLightness(40), 1))
        cx = w // 2
        for y in (h // 2 - 3, h // 2, h // 2 + 3):                      # つまみの印 (横線 3 本)
            dc.DrawLine(cx - 30, y, cx + 30, y)

    def on_down(self, event):
        self._grab = (wx.GetMousePosition()[1], self.split.GetSashPosition())
        if not self.HasCapture():
            self.CaptureMouse()

    def on_up(self, event):
        self._grab = None
        if self.HasCapture():
            self.ReleaseMouse()

    def on_motion(self, event):
        if self._grab is None or not event.Dragging():
            return
        y0, pos0 = self._grab
        self.split.SetSashPosition(pos0 + wx.GetMousePosition()[1] - y0)


class SettingsGridTab(SettingsTab):
    """(0.1.27) プロファイルの設定のタブの表の形 (SETTINGS_TAB_STYLE = 'grid')。
    本人 12-10 の実測 (Muse #173): Windows では子の窓の数に比例して、窓を動かす 1 ステップが重くなる (隠しても効く)。
    前の行の形 (SettingsTab) は 1 行に 8〜10 個の窓を作るので、131 行で 1000 個を超えていた。
    ここでは wx.propgrid で行を描くだけにし、編集する行にだけ入力の部品を出す (表全体で窓は数個)。
    設定の扱いは前と同じ: 灰色の行 = プロファイルに書かない (既定値を見せるだけ)、値を変えると書いてその場でコクピットへ送る。
    「書かない」に戻すのは上の「既定に戻す」(選んだ行)。見出し・HUD の上下・通知の段・一覧に無い設定は下の欄 (前と同じ作り)。"""

    WRITTEN_BG = gui_color('grid_written_bg')   # 0.1.29: 書いた行の背景 (本人 12-11: 書かない行を灰色の文字にすると読みにくい → 文字は全部普通の色)
    GRID_FORM = True

    def __init__(self, parent, frame):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.model = frame.model
        self.rows = []                      # 行の形の名残 (使わない)
        self.style_preview = None
        self.loading = False
        self.props = {}                     # 設定の名前 → 表の行
        self.prop_spec = {}                 # 表の行の名前 ('p<番号>') → spec
        self.group_cats = {}                # 見出しの番号 → 表の見出し行
        self.group_heads = {}
        self.jump_targets = []              # [(見出しの文字, 表の見出し行 または 下の欄の見出しの部品)]
        bar = wx.Panel(self)
        hb = wx.BoxSizer(wx.HORIZONTAL)
        hb.Add(wx.StaticText(bar, label=T('gui.profile.jump')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.ch_jump = wx.Choice(bar, choices=[], size=(220, -1))     # 0.1.29: 幅を決める (見出しの名前が長く、上の帯からボタンがはみ出た)
        hb.Add(self.ch_jump, 0, wx.RIGHT, 16)
        # 0.1.29 (Muse #176): 名前とキーで絞る検索の欄。本人 12-11: 打ち終わって Enter (か虫めがね) を押したときだけ絞る。
        # 欄を空にしたときは、すぐ全部に戻す
        self.search = wx.SearchCtrl(bar, size=(170, -1), style=wx.TE_PROCESS_ENTER)
        try:
            self.search.ShowCancelButton(True)
            self.search.SetDescriptiveText(T('gui.profile.grid.search'))
        except Exception:
            pass
        hb.Add(self.search, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        self._searched = False              # 今、検索の文字で絞っているか
        self.chk_simple = wx.CheckBox(bar, label=T('gui.profile.simple'))
        self.chk_simple.SetToolTip(T('gui.profile.simple.tip'))
        hb.Add(self.chk_simple, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        self.btn_write = wx.Button(bar, label=T('gui.profile.grid.write'))
        self.btn_write.SetToolTip(T('gui.profile.grid.write.tip'))
        hb.Add(self.btn_write, 0, wx.RIGHT, 6)
        self.btn_unset = wx.Button(bar, label=T('gui.profile.grid.unset'))
        self.btn_unset.SetToolTip(T('gui.profile.grid.unset.tip'))
        hb.Add(self.btn_unset, 0)
        bar.SetSizer(hb)
        self.ch_jump.Bind(wx.EVT_CHOICE, self.on_jump)
        self.chk_simple.Bind(wx.EVT_CHECKBOX, lambda e: self.apply_simple())
        self.search.Bind(wx.EVT_TEXT, self.on_search_text)
        self.search.Bind(wx.EVT_SEARCHCTRL_CANCEL_BTN, lambda e: self.search.SetValue(''))
        self.search.Bind(wx.EVT_TEXT_ENTER, lambda e: self.apply_simple())
        self.search.Bind(wx.EVT_SEARCHCTRL_SEARCH_BTN, lambda e: self.apply_simple())
        self.btn_write.Bind(wx.EVT_BUTTON, lambda e: self.on_write_selected(True))
        self.btn_unset.Bind(wx.EVT_BUTTON, lambda e: self.on_write_selected(False))

        # 0.1.29 (本人 12-11): 動かせる仕切りだと分かるように、普通の立体の仕切り (SP_3D = 盛り上がった帯) にする
        split = wx.SplitterWindow(self, style=wx.SP_LIVE_UPDATE | wx.SP_3D)
        try:
            split.SetToolTip(T('gui.profile.grid.sash.tip'))
        except Exception:
            pass
        top = wx.Panel(split)
        self.pg = wxpg.PropertyGrid(top, style=wxpg.PG_SPLITTER_AUTO_CENTER)
        # 選んだ行の説明 (読むだけ)。12-10 本人: 空だと入力欄に見える → 枠なし・パネルの地の色・最初から案内を出す
        self.desc = wx.TextCtrl(top, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_NO_VSCROLL | wx.BORDER_NONE, size=(-1, 80))
        try:
            self.desc.SetBackgroundColour(top.GetBackgroundColour())     # 文字は普通の黒 (0.1.29 本人 12-11: 薄い色は読みにくい)
        except Exception:
            pass
        tv = wx.BoxSizer(wx.VERTICAL)
        tv.Add(self.pg, 1, wx.EXPAND)
        tv.Add(self.desc, 0, wx.EXPAND | wx.TOP, 2)
        top.SetSizer(tv)
        # 下の欄: 左の列 = 見出し・文字の見本・HUD の上下のボタン、右の列 = 通知の段・一覧に無い設定。
        # 12-10 本人: 下の段はスクロールしない方が操作しやすい → 2 列にして背を低くし、仕切りを中身の高さに合わせる
        # (窓が低すぎるときだけスクロールが出る)
        low = wx.Panel(split)                       # 下の欄 = つまみの帯 + スクロールする中身
        self.grip = SashGrip(low, split)              # 0.1.29 (本人 12-11): 仕切りが細くて見えない → つかめる帯
        sc = wx.ScrolledWindow(low)
        lv = wx.BoxSizer(wx.VERTICAL)
        lv.Add(self.grip, 0, wx.EXPAND)
        lv.Add(sc, 1, wx.EXPAND)
        low.SetSizer(lv)
        sc.SetScrollRate(0, 12)
        v = wx.BoxSizer(wx.VERTICAL)
        v2 = wx.BoxSizer(wx.VERTICAL)
        vh = wx.BoxSizer(wx.VERTICAL)
        # 0.1.29 (Muse #176): 左の列は 操作するもの (見本・HUD の上下のボタン) を先に、たまに触る見出し (id / name / note) を後に
        self.style_preview = HudStylePreview(sc, self)          # HUD の文字の見え方の見本 (前は HUD の見出しの下)
        v.Add(self.style_preview, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)
        self._build_head(sc, vh)
        self.hud_gi = setting_group_index('hud.scale')
        self.pos_props = {}
        self.base_label = {}                # 表の行の名前 → 印の無いラベル (書いた行に ● を付けるため)
        self.prop_order = []                # 表の行 (見出しを除く) を上からの順に (矢印キーで移るため)
        self.group_keys = {}                # 見出しの番号 → その見出しの設定の名前
        self._open_sig = None               # 見出しの開き方を決めたプロファイル (読み直しのたびに閉じ直さない)
        specs = sorted(SETTING_SPECS, key=lambda s: (setting_group_index(s['key']),
                                                     HUD_STYLE_KEYS.index(s['key']) if s['key'] in HUD_STYLE_KEYS else len(HUD_STYLE_KEYS)))
        last_group = None
        for i, spec in enumerate(specs):
            gi = setting_group_index(spec['key'])
            if gi != last_group:
                last_group = gi
                title = SETTING_GROUPS[gi][0] if gi < len(SETTING_GROUPS) else SETTING_GROUP_OTHER
                cat = self.pg.Append(wxpg.PropertyCategory(title, 'cat{}'.format(gi)))
                self.group_cats[gi] = cat
                self.jump_targets.append((title, cat))
                if gi == self.hud_gi:
                    self._add_pos_rows()
            p = self.pg.Append(self._make_prop(spec, 'p{}'.format(i)))
            self.prop_order.append(p)
            self.base_label[p.GetName()] = p.GetLabel()
            self.group_keys.setdefault(gi, []).append(spec['key'])
            self._prop_attrs(p, spec)
            self.props[spec['key']] = p
            self.prop_spec[p.GetName()] = spec
        self._build_sections(sc, v, v2)
        v.Add(vh, 0)
        cols = wx.BoxSizer(wx.HORIZONTAL)
        cols.Add(v, 0, wx.RIGHT, 8)
        cols.Add(v2, 1, wx.EXPAND)
        sc.SetSizer(cols)
        split.SetMinimumPaneSize(80)
        split.SetSashGravity(1.0)
        low_h = cols.GetMinSize()[1] + 6 + SashGrip.H
        saved = vc_lang.user_setting('ui.profile_lower_h')          # 0.1.29: 前に閉じたときの下の欄の高さ
        if isinstance(saved, int) and not isinstance(saved, bool) and 80 <= saved <= 2000:
            low_h = saved
        split.SplitHorizontally(top, low, -low_h)
        self.split = split
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(bar, 0, wx.EXPAND | wx.ALL, 6)
        outer.Add(wx.StaticLine(self), 0, wx.EXPAND)
        outer.Add(split, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.sc = sc
        self.vsizer = v
        self.pg.Bind(wxpg.EVT_PG_CHANGED, self.on_prop_changed)
        self.pg.Bind(wxpg.EVT_PG_SELECTED, lambda e: (self._show_desc(e.GetProperty()), self._update_buttons(), e.Skip()))
        self.pg.Bind(wxpg.EVT_PG_RIGHT_CLICK, self.on_right_click)   # 0.1.29: 行の右クリックでも 書く / 書かない
        self.Bind(wx.EVT_CHAR_HOOK, self.on_key_hook)                 # 0.1.29: 上下の矢印で行を移る
        self.apply_grid_font(gui_grid_font_px())
        self._update_buttons()
        self._fill_jump()
        self._show_desc(None)

    # ---- 表の行 ----
    @staticmethod
    def _make_prop(spec, name):
        label = '{}   {}'.format(spec['key'], spec['title'])
        kind = spec['kind']
        if kind == 'bool':
            return wxpg.BoolProperty(label, name, False)
        if kind == 'choice':
            ch = [str(c) for c in spec['choices']]
            return wxpg.EnumProperty(label, name, ch, list(range(len(ch))), 0)
        # 数 (int / float / floatnull) も intlist / glyphmap / text も文字の行で書く (形は読むときに確かめる)。
        # wx の数の部品 (IntProperty / FloatProperty) は使わない: 本人の wx 4.0.7 で小数の値が読み込まれなかった (12-10)
        return wxpg.StringProperty(label, name, '')

    def _add_pos_rows(self):
        """0.1.27 (本人 12-10): HUD の上下 (hud.position の中心と、その中心の上下 [m]) を表の HUD の見出しの先頭に出す。
        値の形は前と同じ (_pos_state)。変えるとその場でコクピットへ送る。リセット・POS RESET・HUD REBOOT は下の欄のボタン。"""
        c = wxpg.EnumProperty('hud.position   ' + T('gui.profile.grid.pos_center'), 'pos_center',
                              [T('gui.profile.position.eye'), T('gui.profile.position.low')], [0, 1], 0)
        u = wxpg.StringProperty('hud.position   ' + T('gui.profile.grid.pos_up'), 'pos_up', '0.0')
        self.pos_props['pos_center'] = self.pg.Append(c)
        self.pos_props['pos_up'] = self.pg.Append(u)
        self.prop_order.extend([self.pos_props['pos_center'], self.pos_props['pos_up']])
        for p in self.pos_props.values():
            self.base_label[p.GetName()] = p.GetLabel()

    def _prop_attrs(self, p, spec):
        # 範囲 (Min / Max) は表に持たせない: 範囲の外を打つと propgrid が受け付けずに止まる (窓が出ることもある)。
        # 範囲は _get_prop で丸めて、丸めた値を表に出し直す (前の行の形の SpinCtrl と同じ振る舞い)
        try:
            if spec['kind'] == 'bool':
                self.pg.SetPropertyAttribute(p, 'UseCheckbox', True)
        except Exception:
            pass

    def _set_prop(self, p, spec, v):
        """値を表の行に出す (イベントは出ない)。型が合わなければ ValueError。"""
        kind = spec['kind']
        if kind == 'bool':
            if not isinstance(v, bool):
                raise ValueError(v)
            shown = v
        elif kind == 'choice':
            ch = [str(c) for c in spec['choices']]
            if str(v) not in ch:
                raise ValueError(v)
            shown = ch.index(str(v))
        elif kind == 'int':
            if not _is_int(v):
                raise ValueError(v)
            shown = _num_text(v, 'int')
        elif kind == 'float':
            if not _is_num(v):
                raise ValueError(v)
            shown = _num_text(v, 'float')
        elif kind == 'floatnull':
            if v is not None and not _is_num(v):
                raise ValueError(v)
            shown = '' if v is None else _num_text(v, 'float')
        elif kind in ('intlist4_or_null', 'intlist_or_null'):
            if v is None:
                shown = ''
            else:
                if (not isinstance(v, list) or (kind == 'intlist4_or_null' and len(v) != 4)
                        or not all(_is_int(n) and 1 <= n <= 128 for n in v)):
                    raise ValueError(v)
                shown = ', '.join(str(n) for n in v)
        elif kind == 'glyphmap':
            check_glyph_map(v)
            shown = json.dumps(v, ensure_ascii=False)
        else:                                           # text
            if not isinstance(v, str):
                raise ValueError(v)
            shown = v
        self.pg.SetPropertyValue(p, shown)

    def _get_prop(self, p, spec):
        """表の行の値を設定の値にする。形が悪ければ ValueError。"""
        kind = spec['kind']
        raw = self.pg.GetPropertyValue(p)
        if kind == 'bool':
            return bool(raw)
        if kind == 'choice':
            ch = [str(c) for c in spec['choices']]
            i = int(raw)
            if not 0 <= i < len(ch):
                raise ValueError(raw)
            return ch[i]
        if kind in ('int', 'float', 'floatnull'):
            if kind == 'floatnull':
                t = str(raw).strip()
                if t == '' or t.lower() == 'null':
                    return None
            x = _num_parse(raw)
            if x != x or x in (float('inf'), float('-inf')):
                raise ValueError(raw)
            if spec['lo'] is not None:
                x = max(float(spec['lo']), x)
            if spec['hi'] is not None:
                x = min(float(spec['hi']), x)
            return int(round(x)) if kind == 'int' else float(round(x, 10))
        if kind in ('intlist4_or_null', 'intlist_or_null'):
            return parse_intlistn(str(raw), 4 if kind == 'intlist4_or_null' else None)
        if kind == 'glyphmap':
            return parse_glyph_map(str(raw))
        t = str(raw).strip().upper()                    # text: HUD に出す文字 (大文字)
        if not t or not all(c in LABEL_OK_CHARS for c in t):
            raise ValueError(raw)
        return t

    def _mark(self, p, present):
        """書いた行と書かない行 (既定値を見せるだけ) の見分け。0.1.29 (本人 12-11): 文字を薄く (灰色) すると読みにくいので、
        文字はどちらも普通の色。書いた行に ● と薄い色の背景 (WRITTEN_BG) を付ける。"""
        base = self.base_label.get(p.GetName())
        if base is not None:
            try:
                self.pg.SetPropertyLabel(p, (u'\u25cf ' if present else u'\u3000 ') + base)
            except Exception:
                pass
        try:
            self.pg.SetPropertyColoursToDefault(p)
            if present:
                self.pg.SetPropertyBackgroundColour(p, wx.Colour(*self.WRITTEN_BG), wxpg.PG_DONT_RECURSE)
        except Exception:
            pass

    def _show_desc(self, p):
        if p is not None and p.GetName() in self.pos_props:
            state = T('gui.profile.grid.pos.written') if 'hud.position' in (self.model.settings() or {}) else T('gui.profile.grid.pos.unset')
            self.desc.SetValue('{}\n{} (hud.position): {}'.format(state, T('gui.profile.section.position'),
                                                                 T('gui.profile.position.help').replace('\n', ' ')))
            return
        spec = self.prop_spec.get(p.GetName()) if p is not None else None
        if spec is None:
            self.desc.SetValue(T('gui.profile.grid.desc.hint'))
            return
        settings = self.model.settings() or {}
        d = _fmt_default(spec['default'])
        state = T('gui.row.default').format(d) if spec['key'] in settings else T('gui.row.default_unset').format(d)
        self.desc.SetValue('{}\n{} ({}): {}'.format(state, spec['title'], spec['key'], spec['help']))   # 0.1.29: 状態を先に (Muse #176)

    def _selected_spec(self):
        """選んでいる行と spec。隠れた行 (よく使うものだけ) は「選んでいない」と同じに扱う (spec = None)。"""
        p = self.pg.GetSelection()
        spec = self.prop_spec.get(p.GetName()) if p is not None else None
        if spec is not None and not self._target_shown(p):
            spec = None
        return p, spec

    # ---- 読み込み・変更 ----
    def on_model_loaded(self):
        settings = self.model.settings()
        prof = self.model.data.get('profile')
        name = prof.get('name') if isinstance(prof, dict) else None
        self.name_st.SetLabel(T('gui.profile.title').format(name or os.path.basename(self.model.path or '')))
        self.loading_head = True
        try:
            head_ok = prof is None or isinstance(prof, dict)
            for key, c in self.head_ctrls.items():
                val = prof.get(key) if isinstance(prof, dict) else None
                c.ChangeValue('' if val is None else str(val))
                c.Enable(head_ok)
        finally:
            self.loading_head = False
        usable = settings is not None or self.model.data.get('settings') is None
        self.loading = True
        self.pg.Freeze()
        try:
            for key, p in self.props.items():
                spec = self.prop_spec[p.GetName()]
                present = bool(settings) and key in settings
                ok = False
                if present:
                    try:
                        self._set_prop(p, spec, settings[key])
                        ok = True
                    except Exception as e:
                        print('[VC-GUI] {}: プロファイルの値 {!r} を表に出せません ({!r})。既定値を出します'.format(key, settings[key], e))
                        ok = False
                if not ok:
                    try:
                        self._set_prop(p, spec, spec['default'])
                    except Exception as e:
                        print('[VC-GUI] {}: 既定値を表に出せません ({})'.format(key, e))
                self._mark(p, present)
        finally:
            self.pg.Thaw()
            self.loading = False
        self.pg.Enable(usable)
        self.usable = usable
        if self.style_preview is not None:
            self.style_preview.Refresh()
        extra_lines = []
        if settings:
            for k in settings:
                if k not in SETTING_KEYS and k not in (IND_KEY, 'hud.position'):
                    extra_lines.append('{} = {}'.format(k, json.dumps(settings[k], ensure_ascii=False)))
        if not usable:
            extra_lines.append(T('gui.profile.settings_bad'))
        self.extra.SetValue('\n'.join(extra_lines) if extra_lines else T('gui.none'))
        try:                                            # 0.1.29 (Muse #176): 空のときは 1 行に縮める (表を広く)
            one = self.extra.GetCharHeight() + wx.SystemSettings.GetMetric(wx.SYS_HSCROLL_Y) + 10   # 横のスクロールバーがあっても 1 行は見える
            self.extra.SetMinSize((-1, max(70, one) if extra_lines else one))
        except Exception:
            pass
        self._ind_fill()
        self._pos_fill()
        for b in self.ind_btns.values():
            b.Enable(usable)
        self._open_groups()
        self._show_desc(self.pg.GetSelection())
        self._update_buttons()
        self.sc.Layout()
        self.sc.FitInside()

    def _open_groups(self, force=False):
        """0.1.29 (Muse #176、本人がモックアップで確かめた): 読み込んだとき、書いてある値を含む見出しだけ開く
        (そのプロファイルが何を設定しているか一目で分かる)。同じプロファイルの読み直し (コクピットの変更を重ねたとき) では閉じ直さない。"""
        sig = (self.model.path, id(self.model.data))
        if sig == self._open_sig and not force:
            return
        self._open_sig = sig
        settings = self.model.settings() or {}
        self.pg.Freeze()
        try:
            for gi, cat in self.group_cats.items():
                keys = self.group_keys.get(gi, [])
                written = any(k in settings for k in keys) or (gi == self.hud_gi and 'hud.position' in settings)
                if written:
                    self.pg.Expand(cat)
                else:
                    self.pg.Collapse(cat)
        finally:
            self.pg.Thaw()

    def _update_buttons(self):
        """0.1.29 (Muse #176): 上のボタンを選んだ行の状態に合わせる。灰色の行 = 「プロファイルに書く」だけ、
        書いてある行 = 「書かない」だけ、選んでいない・隠れた行 = どちらも押せない。"""
        p = self.pg.GetSelection()
        settings = self.model.settings() or {}
        written = None
        if p is not None and self._target_shown(p) and getattr(self, 'usable', True):
            if p.GetName() in self.pos_props:
                written = 'hud.position' in settings
            else:
                spec = self.prop_spec.get(p.GetName())
                if spec is not None:
                    written = spec['key'] in settings
        self.btn_write.Enable(written is False)
        self.btn_unset.Enable(written is True)

    def on_right_click(self, event):
        """0.1.29 (Muse #176): 行の右クリックのメニューにも 書く / 書かない (上のボタンは効く行から遠いので)。"""
        p = event.GetProperty()
        if p is None or p.IsCategory():
            return
        self.pg.SelectProperty(p, False)
        self._show_desc(p)
        self._update_buttons()
        menu = wx.Menu()
        iw = menu.Append(wx.ID_ANY, T('gui.profile.grid.write'))
        iu = menu.Append(wx.ID_ANY, T('gui.profile.grid.unset'))
        iw.Enable(self.btn_write.IsEnabled())
        iu.Enable(self.btn_unset.IsEnabled())
        self.Bind(wx.EVT_MENU, lambda e: self.on_write_selected(True), iw)
        self.Bind(wx.EVT_MENU, lambda e: self.on_write_selected(False), iu)
        try:
            self.PopupMenu(menu)
        finally:
            menu.Destroy()

    def apply_grid_font(self, px):
        """0.1.29 (本人 12-11、モックアップで 14 px): 表と説明の帯の文字の大きさ [px]。"""
        try:
            px = max(10, min(24, int(px)))
            f = wx.Font(self.pg.GetFont())
            f.SetPointSize(max(6, int(round(px * 0.75))))     # 1 px = 0.75 pt (96 dpi)。14 px → 11 pt (wx 4.0 は小数の pt を持てない)
            self.pg.SetFont(f)
            self.desc.SetFont(f)
            self._fit_desc()
            self.pg.Refresh()
            self.Layout()
        except Exception as e:
            print('[VC-GUI] 表の文字の大きさを変えられません: {!r}'.format(e))

    def _fit_desc(self):
        """0.1.29 (本人 12-11): 説明の帯は 3 行の高さ (状態 1 行 + 説明 2 行)。文字の大きさに合わせる。"""
        try:
            lh = self.desc.GetCharHeight()
            self.desc.SetMinSize((-1, lh * 3 + 8))
            self.desc.GetParent().Layout()
        except Exception:
            pass

    def on_key_hook(self, event):
        """0.1.29 (本人 12-11): 表の行を選んでいる間は、キーボードの上下の矢印で前後の行へ移る
        (編集の欄やドロップダウンに入っていても。値は移る前に確定する)。閉じた見出しの中と隠れた行は飛ばす。"""
        key = event.GetKeyCode()
        if key not in (wx.WXK_UP, wx.WXK_DOWN) or event.HasModifiers():
            event.Skip()
            return
        w = wx.Window.FindFocus()
        inside = False
        while w is not None:
            if w is self.pg:
                inside = True
                break
            w = w.GetParent()
        cur = self.pg.GetSelection()
        if not inside or cur is None:
            event.Skip()
            return
        rows = [p for p in self.prop_order if self._row_reachable(p)]
        if cur not in rows:
            event.Skip()
            return
        i = rows.index(cur) + (1 if key == wx.WXK_DOWN else -1)
        if not 0 <= i < len(rows):
            return
        try:
            self.pg.CommitChangesFromEditor()
        except Exception:
            pass
        nxt = rows[i]
        self.pg.SelectProperty(nxt, False)
        self.pg.EnsureVisible(nxt)
        self.pg.SetFocus()
        self._show_desc(nxt)
        self._update_buttons()

    def _row_reachable(self, p):
        if not self._target_shown(p):
            return False
        par = p.GetParent()
        try:
            return par is None or par.IsRoot() or par.IsExpanded()
        except Exception:
            return True

    def on_search_text(self, event):
        """0.1.29: 検索の欄。打つたびには絞らない (本人 12-11: Enter を押したときだけ)。空にしたときだけ、すぐ全部に戻す。"""
        if not self.search.GetValue().strip() and self._searched:
            self.apply_simple()

    def _restore(self, p, spec):
        """形の悪い値を入れられたとき: ファイルの値 (無ければ既定値) に表示を戻す。"""
        settings = self.model.settings() or {}
        self.loading = True
        try:
            try:
                self._set_prop(p, spec, settings[spec['key']] if spec['key'] in settings else spec['default'])
            except Exception:
                self._set_prop(p, spec, spec['default'])
        finally:
            self.loading = False

    def on_prop_changed(self, event):
        event.Skip()
        if self.loading:
            return
        p = event.GetProperty()
        if p is not None and p.GetName() in self.pos_props:
            self.on_pos(False)
            return
        spec = self.prop_spec.get(p.GetName()) if p is not None else None
        if spec is None:
            return
        try:
            value = self._get_prop(p, spec)
        except Exception:
            self._restore(p, spec)
            self.frame.set_status(T('gui.profile.grid.bad_value').format(spec['key']))
            return
        self._write(p, spec, value)

    def _write(self, p, spec, value):
        key = spec['key']
        settings = self.model.settings(create=True)
        if settings is None:
            return
        if key in settings and _same_setting_value(settings[key], value):
            self.loading = True
            try:
                self._set_prop(p, spec, settings[key])  # 表の文字もファイルの値にそろえる (丸めて同じ値になったとき)
            except Exception:
                pass
            finally:
                self.loading = False
            self._mark(p, True)
            return                                  # 0.1.14 と同じ: 値が変わっていなければ送らない (#159)
        settings[key] = value
        self.loading = True
        try:
            self._set_prop(p, spec, value)          # 丸めた値・大文字にした文字を表にも出す
        finally:
            self.loading = False
        self._mark(p, True)
        if self.style_preview is not None and key in HudStylePreview.KEYS:
            self.style_preview.Refresh()
        self._show_desc(p)
        self._update_buttons()
        self.frame.mark_dirty()
        self.frame.send_setting_live(key, value, False)

    def on_write_selected(self, write):
        """上のボタン: 選んだ行を「書く」(今の値をプロファイルに書く) / 「既定に戻す」(書かない)。"""
        sel = self.pg.GetSelection()
        if sel is not None and sel.GetName() in self.pos_props and self._target_shown(sel):
            if write:
                self.on_pos(False)                  # HUD の上下: 今の値を書く
            else:
                self.on_pos_clear()                 # HUD の上下: 書かない = POS RESET と同じ (コクピットも既定に戻す)
            self._show_desc(sel)
            self._update_buttons()
            return
        p, spec = self._selected_spec()
        if spec is None:
            self.frame.set_status(T('gui.pick_row'))
            return
        if write:
            try:
                value = self._get_prop(p, spec)
            except Exception:
                self._restore(p, spec)
                self.frame.set_status(T('gui.profile.grid.bad_value').format(spec['key']))
                return
            self._write(p, spec, value)
            return
        settings = self.model.settings(create=False)
        key = spec['key']
        if settings is None or key not in settings:
            return
        del settings[key]
        self.loading = True
        try:
            self._set_prop(p, spec, spec['default'])
        finally:
            self.loading = False
        self._mark(p, False)
        if self.style_preview is not None and key in HudStylePreview.KEYS:
            self.style_preview.Refresh()
        self._show_desc(p)
        self._update_buttons()
        self.frame.mark_dirty()
        self.frame.send_setting_live(key, None, True)

    # ---- HUD の上下 (表の 2 行) ----
    def _pos_fill(self):
        st = self._pos_state()
        self.loading = True
        try:
            self.pg.SetPropertyValue(self.pos_props['pos_center'], 0 if st['center'] == 'eye' else 1)
            try:
                up = float(st['adjust'][st['center']][1])
            except (TypeError, ValueError):
                up = 0.0
            self.pg.SetPropertyValue(self.pos_props['pos_up'], _num_text(up, 'float'))
        finally:
            self.loading = False
        present = 'hud.position' in (self.model.settings() or {})
        for p in self.pos_props.values():
            self._mark(p, present)
        self._update_buttons()

    def on_pos(self, reset):
        """表の HUD の上下の行 (と下の欄のリセット) から hud.position を書き、コクピットへその場で送る。形は行の形の on_pos と同じ。"""
        if self.loading:
            return
        settings = self.model.settings(create=True)
        if settings is None:
            return
        st = self._pos_state()
        center = 'eye' if int(self.pg.GetPropertyValue(self.pos_props['pos_center']) or 0) <= 0 else 'low'
        if center != st['center'] and not reset:
            st['center'] = center                    # 中心を変えたら、その中心の上下を見せる (値は変えない)
        else:
            if reset:
                up = 0.0
                st['adjust'][center][0] = 0.0
            else:
                try:
                    up = _num_parse(self.pg.GetPropertyValue(self.pos_props['pos_up']))
                    if up != up:
                        raise ValueError(up)
                except Exception:
                    self._pos_fill()
                    self.frame.set_status(T('gui.profile.grid.bad_value').format('hud.position'))
                    return
                up = round(max(-0.3, min(0.3, up)), 4)
            st['adjust'][center][1] = up
            st['center'] = center
        settings['hud.position'] = st
        self._pos_fill()
        self._show_desc(self.pg.GetSelection())
        self.frame.mark_dirty()
        self.frame.send_setting_live('hud.position', st, False)

    def style_value(self, key):
        p = self.props.get(key)
        if p is None:
            return 0.0
        spec = self.prop_spec[p.GetName()]
        settings = self.model.settings() or {}
        v = settings.get(key, spec['default'])
        try:
            return max(0.0, min(1.0, float(v)))
        except Exception:
            return float(spec['default'])

    # ---- 簡易表示と「移動」 ----
    def apply_simple(self):
        """「よく使うものだけ」と検索の欄 (0.1.29) で行を絞る。検索の文字はキーと日本語名の両方から探す (大文字小文字は見ない)。"""
        simple = self.chk_simple.GetValue()
        q = self.search.GetValue().strip().lower()
        self._searched = bool(q)
        seen = set()
        self.pg.Freeze()
        try:
            for key, p in self.props.items():
                spec = self.prop_spec[p.GetName()]
                on = ((not simple) or key in SIMPLE_SETTING_KEYS) and (not q or q in key.lower() or q in spec['title'].lower())
                self.pg.HideProperty(p, not on)
                if on:
                    seen.add(setting_group_index(key))
            pos_on = not q or q in 'hud.position' or any(q in self.base_label.get(pp.GetName(), '').lower() for pp in self.pos_props.values())
            for pp in self.pos_props.values():
                self.pg.HideProperty(pp, not pos_on)
            if pos_on:
                seen.add(self.hud_gi)                    # HUD の上下の行は「よく使うものだけ」でも出す
            for gi, cat in self.group_cats.items():
                self.pg.HideProperty(cat, gi not in seen, wxpg.PG_DONT_RECURSE)
                if q and gi in seen:
                    self.pg.Expand(cat)                  # 検索で見つかった行は、閉じた見出しの中でも見えるように
            p = self.pg.GetSelection()
            if p is not None and not self._target_shown(p):      # 隠れた行を選んだままにしない (上のボタンが見えない行に効かないように)
                self.pg.ClearSelection()
                self._show_desc(None)
        finally:
            self.pg.Thaw()
        self._fill_jump()
        self._update_buttons()

    def _target_shown(self, h):
        if isinstance(h, wx.Window):
            return h.IsShown()
        try:
            return not h.HasFlag(wxpg.PG_PROP_HIDDEN)
        except Exception:
            return True

    def _fill_jump(self):
        self.jump_shown = [(t, h) for t, h in self.jump_targets if self._target_shown(h)]
        self.ch_jump.Set([t for t, _ in self.jump_shown])

    def on_jump(self, event):
        i = self.ch_jump.GetSelection()
        target = self.jump_shown[i][1] if 0 <= i < len(self.jump_shown) else None
        if target is None:
            return
        try:
            if isinstance(target, wx.Window):          # 下の欄 (HUD の上下・通知の段など)
                y = self.sc.CalcUnscrolledPosition(target.GetPosition())[1]
                self.sc.Scroll(0, max(0, y // 12))
            else:
                self.pg.EnsureVisible(target)
                self.pg.SelectProperty(target, False)
        except Exception as e:
            self.frame.set_status(T('gui.profile.jump_failed').format(e))


def _same_setting_value(a, b):
    """0.1.14: 設定の値が同じか。数は小数 4 桁の差まで同じとみなす (送るときに丸めるため、#159)。"""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b or a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 5e-5
    return a == b


class HudStylePreview(wx.Panel):
    """0.1.22 (本人 12-07): HUD の文字の見え方の見本。通知の段の背景の濃さ・不透明度・にじむ光を、明るい空 / 夕方 /
    暗い空 / 雲の上に描く。VR に入らずに読みやすさを比べる用 (色と光は近い形。実物は PIL で描くので少し違う)。
    値はプロファイルのタブの行 (書かない行は既定値) から読む。これらの設定は HUD を作るときに絵に焼くので、VR へは HUD REBOOT で効く。
    0.1.23 (本人 12-08 実機: うまく出ない): 丸いメニューの見本 (PreviewPanel) と同じく、ビットマップに描いてから貼る形にした
    (AutoBufferedPaintDC とグラデーションをやめた)。描けないときは理由を字で出す。"""
    KEYS = HUD_STYLE_KEYS
    GREEN = (130, 255, 180)                    # _joystick.py の HUD_COLOR_GREEN と同じ
    SKIES = ((165, 200, 235), (230, 150, 90), (25, 32, 48), (232, 232, 232))
    W, H = 640, 96

    def __init__(self, parent, tab):
        if getattr(tab, 'GRID_FORM', False):
            self.W = 440                          # 0.1.29: 表の形は下の欄が 2 列なので細く (Muse #176: 右の列が狭すぎた)
        wx.Panel.__init__(self, parent, size=(self.W, self.H))
        self.tab = tab
        self.SetMinSize((self.W, self.H))
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)
        self.SetToolTip(T('gui.hud_preview.tip.grid' if getattr(tab, 'GRID_FORM', False) else 'gui.hud_preview.tip'))

    def _value(self, key):
        return self.tab.style_value(key)        # 0.1.27: 行の形でも表の形でも、タブから読む

    def on_paint(self, event):
        pdc = wx.PaintDC(self)          # 必ず作る (作らないと描き直しが続く)
        try:
            w, h = self.GetClientSize()
            if w < 2 or h < 2:
                return
            bmp = wx.Bitmap(w, h)
            dc = wx.MemoryDC(bmp)
            try:
                dc.SetBackground(wx.Brush(wx.Colour(30, 32, 36)))
                dc.Clear()
                try:
                    self._draw(dc, w, h)
                except Exception as e:
                    dc.SetTextForeground(wx.Colour(235, 235, 235))
                    dc.DrawText(T('gui.preview.failed').format(e), 6, 6)
            finally:
                dc.SelectObject(wx.NullBitmap)
            pdc.DrawBitmap(bmp, 0, 0)
        except Exception:
            pass

    def _draw(self, dc, w, h):
        plate = self._value('hud.row_bg_alpha')
        op = self._value('exp.hud_opacity')
        glow = self._value('exp.hud_glow_strength')
        n = len(self.SKIES)
        cw = w // n
        for i, sky in enumerate(self.SKIES):
            dc.SetPen(wx.TRANSPARENT_PEN)
            dc.SetBrush(wx.Brush(wx.Colour(*sky)))
            dc.DrawRectangle(i * cw, 0, cw if i < n - 1 else w - i * cw, h)
        gc = wx.GraphicsContext.Create(dc)
        if gc is None:
            raise RuntimeError('GraphicsContext')
        font = wx.Font(13, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        g = self.GREEN
        for i in range(n):
            x0 = i * cw
            for j, word in enumerate(('CRUISE', 'GEAR', '350')):
                y = 12 + j * 26
                gc.SetFont(font, wx.Colour(g[0], g[1], g[2]))
                ext = gc.GetTextExtent(word)
                tw, th = float(ext[0]), float(ext[1])
                tx = x0 + (cw - tw) / 2.0
                if plate > 0:
                    gc.SetPen(wx.TRANSPARENT_PEN)
                    gc.SetBrush(wx.Brush(wx.Colour(0, 0, 0, int(255 * plate))))
                    gc.DrawRectangle(tx - 6, y - 2, tw + 12, th + 4)
                if glow > 0:                         # にじむ光: 少しずらした薄い文字を重ねる (近い形)
                    gc.SetFont(font, wx.Colour(g[0], g[1], g[2], int(90 * glow * op)))
                    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                        gc.DrawText(word, tx + dx, y + dy)
                gc.SetFont(font, wx.Colour(g[0], g[1], g[2], int(255 * op)))
                gc.DrawText(word, tx, y)
        del gc


# ------------------------------------------------------------------------------
# パネルの見本 (丸いメニュー)
# ------------------------------------------------------------------------------
class PreviewPanel(wx.Panel):
    COLORS = dict((k, gui_color('pv_' + k)) for k in ('item', 'folder', 'none', 'rest', 'missing', 'back'))   # 0.1.28: 色の組から

    def __init__(self, parent):
        self.entries = []
        self.caption = ''
        self.highlight = None       # 光らせるスロットの添字 (0 始まり。無ければ None)
        self.font_text = None       # 描くときに作る (ふつうの字の字体 / 印の字体)
        self.font_pad = None
        # wx 4.0 では、最初に描く前に BG_STYLE_PAINT を決めておく (作る前に決めて、作る)
        wx.Panel.__init__(self)
        try:
            self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        except Exception:
            pass
        self.Create(parent, size=(PREVIEW_SIZE, PREVIEW_SIZE))
        try:
            self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        except Exception:
            pass
        self.SetMinSize((PREVIEW_SIZE, PREVIEW_SIZE))
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)
        self.Bind(wx.EVT_SIZE, self.on_size)

    def on_size(self, event):
        self.Refresh()
        event.Skip()

    def set_level(self, entries, caption='', highlight=None):
        self.entries = entries
        self.caption = caption
        self.highlight = highlight
        self.Refresh()

    def on_paint(self, event):
        pdc = wx.PaintDC(self)          # 必ず作る (作らないと描き直しが続く)
        try:
            w, h = self.GetClientSize()
            if w < 2 or h < 2:
                return                  # 0 x 0 のときは描かない
            bmp = wx.Bitmap(w, h)
            dc = wx.MemoryDC(bmp)
            try:
                dc.SetBackground(wx.Brush(wx.Colour(30, 32, 36)))
                dc.Clear()
                try:
                    self._draw(dc, w, h)
                except Exception as e:
                    dc.SetTextForeground(wx.Colour(235, 235, 235))
                    dc.DrawText(T('gui.preview.failed').format(e), 6, 6)
            finally:
                dc.SelectObject(wx.NullBitmap)
            pdc.DrawBitmap(bmp, 0, 0)
        except Exception:
            pass

    def _draw_parts(self, gc, parts, mx, my):
        """字と印を横に並べて、(mx, my) を中心に描く。印は字体が読めていればその字体、無ければ [A] のような字。"""
        if self.font_text is None:
            self.font_text = wx.Font(8, wx.FONTFAMILY_SWISS, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL)
            self.font_pad = make_pad_font(9)
        col = wx.Colour(235, 235, 235)
        lines = [[]]                                   # 0.1.14: 改行 (本当の改行か、文字の \n) で行を分ける (3 行まで。コクピットと同じ)
        for kind, val in parts:
            if kind == 'g':
                if self.font_pad is not None and val in GLYPH_CHARS:
                    lines[-1].append((GLYPH_CHARS[val], self.font_pad))
                else:
                    lines[-1].append(('[{}]'.format(val), self.font_text))
            else:
                segs = str(val).replace('\\n', '\n').replace('\\N', '\n').split('\n')
                for j, seg in enumerate(segs):
                    if j > 0:
                        lines.append([])
                    if seg.strip():
                        lines[-1].append((seg.strip() if len(segs) > 1 else seg, self.font_text))
        lines = lines[:3]
        measured = []
        for pieces in lines:
            sizes = []
            for t, f in pieces:
                gc.SetFont(f, col)
                sizes.append(gc.GetTextExtent(t)[:2])
            measured.append((pieces, sizes, max([sz[1] for sz in sizes] + [1])))
        pitch = max(m[2] for m in measured) * 1.05
        for k, (pieces, sizes, height) in enumerate(measured):
            ly = my + (k - (len(measured) - 1) / 2.0) * pitch
            x = mx - sum(sz[0] for sz in sizes) / 2.0
            for (t, f), (tw, th) in zip(pieces, sizes):
                gc.SetFont(f, col)
                gc.DrawText(t, x, ly - th / 2.0)
                x += tw
        gc.SetFont(self.font_text, col)

    def _draw(self, dc, w, h):
        import math
        gc = wx.GraphicsContext.Create(dc)
        if gc is None:
            dc.SetTextForeground(wx.Colour(235, 235, 235))
            dc.DrawText(self.caption, 6, 3)
            return
        cx, cy = w / 2.0, h / 2.0 + 6
        big = min(w, h / 1.0) / 2.0 - 14
        small = big * 0.26
        gc.SetFont(wx.Font(8, wx.FONTFAMILY_SWISS, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL), wx.Colour(235, 235, 235))
        gc.DrawText(self.caption, 6, 3)
        n = len(self.entries)
        if n == 0:
            gc.DrawText(T('gui.preview.no_slots'), cx - 50, cy)
            return

        def pt(a, r):
            return cx + r * math.sin(a), cy - r * math.cos(a)

        steps = 12
        hl_path = None
        for i, entry in enumerate(self.entries):
            text, kind = entry[0], entry[1]
            a0 = (i - 0.5) * 2 * math.pi / n
            a1 = (i + 0.5) * 2 * math.pi / n
            path = gc.CreatePath()
            x, y = pt(a0, big)
            path.MoveToPoint(x, y)
            for s in range(1, steps + 1):
                x, y = pt(a0 + (a1 - a0) * s / float(steps), big)
                path.AddLineToPoint(x, y)
            for s in range(steps, -1, -1):
                x, y = pt(a0 + (a1 - a0) * s / float(steps), small)
                path.AddLineToPoint(x, y)
            path.CloseSubpath()
            gc.SetBrush(wx.Brush(wx.Colour(*self.COLORS.get(kind, (70, 110, 170)))))
            gc.SetPen(wx.Pen(wx.Colour(20, 20, 24), 2))
            gc.DrawPath(path)
            if i == self.highlight:
                hl_path = path
            parts = entry[2] if len(entry) > 2 else [('t', text)]
            parts = [('t', '{} '.format(i + 1))] + trim_parts(parts, 9)
            mx, my = pt((a0 + a1) / 2.0, (big + small) / 2.0)
            self._draw_parts(gc, parts, mx, my)
        gc.SetBrush(wx.Brush(wx.Colour(30, 32, 36)))
        gc.SetPen(wx.Pen(wx.Colour(20, 20, 24), 2))
        gc.DrawEllipse(cx - small, cy - small, small * 2, small * 2)
        if hl_path is not None:     # 編集中のスロットは、黄色の太い縁で囲む
            gc.SetPen(wx.Pen(wx.Colour(255, 215, 0), 4))
            gc.StrokePath(hl_path)


# ------------------------------------------------------------------------------
# タブ 0: コクピット (動いている本体の操作)
# ------------------------------------------------------------------------------
class CockpitTab(wx.Panel):
    def __init__(self, parent, frame):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.shown_profiles = None      # 選び欄に今入れている一覧 (変わったときだけ作り直す)
        self.shown_file = None
        self.ctrls = []                 # 止まっているときに無効にする部品

        self.info = _bold(wx.StaticText(self, label=''))
        self.ch = wx.Choice(self, size=(260, -1))
        self.btn_switch = wx.Button(self, label=T('gui.cockpit.switch'))
        self.btn_reload = wx.Button(self, label=T('gui.cockpit.reload'))
        self.btn_show = wx.Button(self, label=T('gui.cockpit.console_show'))
        self.btn_hide = wx.Button(self, label=T('gui.cockpit.console_hide'))
        self.dbg_btns = []
        for name, text in DEBUG_COMMANDS:
            b = wx.Button(self, label=text)
            b.dbg_name = name
            self.dbg_btns.append(b)
        self.ctrls = [self.ch, self.btn_switch, self.btn_reload, self.btn_show, self.btn_hide] + self.dbg_btns

        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(self.info, 0, wx.ALL, 10)
        v.Add(_bold(wx.StaticText(self, label=T('gui.cockpit.running_profile'))), 0, wx.LEFT | wx.TOP, 10)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(self.ch, 0, wx.RIGHT, 6)
        row.Add(self.btn_switch, 0, wx.RIGHT, 6)
        row.Add(self.btn_reload, 0)
        v.Add(row, 0, wx.ALL, 10)
        v.Add(_gray(wx.StaticText(self, label=T('gui.cockpit.switch.help'))), 0, wx.LEFT, 10)
        v.Add(_bold(wx.StaticText(self, label=T('gui.cockpit.console'))), 0, wx.LEFT | wx.TOP, 18)
        row2 = wx.BoxSizer(wx.HORIZONTAL)
        row2.Add(self.btn_show, 0, wx.RIGHT, 6)
        row2.Add(self.btn_hide, 0)
        v.Add(row2, 0, wx.ALL, 10)
        v.Add(_gray(wx.StaticText(self, label=T('gui.cockpit.console.help'))), 0, wx.LEFT, 10)
        v.Add(_bold(wx.StaticText(self, label=T('gui.cockpit.debug'))), 0, wx.LEFT | wx.TOP, 18)
        row3 = wx.BoxSizer(wx.HORIZONTAL)
        for b in self.dbg_btns:
            row3.Add(b, 0, wx.RIGHT, 6)
        v.Add(row3, 0, wx.ALL, 10)
        self.SetSizer(v)

        self.btn_switch.Bind(wx.EVT_BUTTON, self.on_switch)
        self.btn_reload.Bind(wx.EVT_BUTTON, lambda e: self.frame.send_cmd({'cmd': 'profile_reload'}))
        self.btn_show.Bind(wx.EVT_BUTTON, lambda e: self.frame.send_cmd({'cmd': 'console', 'show': True}))
        self.btn_hide.Bind(wx.EVT_BUTTON, lambda e: self.frame.send_cmd({'cmd': 'console', 'show': False}))
        for b in self.dbg_btns:
            b.Bind(wx.EVT_BUTTON, self.on_debug)
        self.update_status(None)

    def update_status(self, st):
        """status (動いていれば dict、止まっていれば None) を画面に反映する。1 秒ごとに呼ばれる。
        0.1.27: 前と同じなら部品に触らない (毎秒の Enable と SetLabel をやめる)。"""
        running = st is not None
        if running != getattr(self, '_shown_running', None):
            self._shown_running = running
            for c in self.ctrls:
                try:
                    c.Enable(running)
                except Exception:
                    pass
        text = cockpit_summary(st) if running else T('gui.cockpit.stopped')
        if self.info.GetLabel() != text:
            self.info.SetLabel(text)
        if not running:
            return
        profiles = st.get('profiles')
        profiles = [str(p) for p in profiles] if isinstance(profiles, list) else []
        cur = st.get('profile_file')
        if profiles != self.shown_profiles or cur != self.shown_file:
            # 一覧か今のプロファイルが変わったときだけ選び直す (選んでいる最中の選択を壊さない)
            self.shown_profiles = profiles
            self.shown_file = cur
            self.ch.Clear()
            for p in profiles:
                self.ch.Append(p)
            if cur in profiles:
                self.ch.SetSelection(profiles.index(cur))

    def on_switch(self, event):
        i = self.ch.GetSelection()
        if i == wx.NOT_FOUND:
            self.frame.set_status(T('gui.cockpit.pick_profile'))
            return
        self.frame.send_cmd({'cmd': 'profile_load', 'file': self.ch.GetString(i)})

    def on_debug(self, event):
        self.frame.send_cmd({'cmd': 'debug', 'name': event.GetEventObject().dbg_name})


def cockpit_summary(st):
    """状態の 1 行 (窓の上の帯と、コクピットのタブで使う)。st が None なら止まっている。"""
    if st is None:
        return T('gui.summary.stopped')
    name = st.get('profile_name')
    fname = st.get('profile_file')
    text = T('gui.summary.running').format(
        st.get('app_version', '?'), name if name else '-', fname if fname else T('gui.summary.no_file'))
    if st.get('config_mode'):
        text += T('gui.summary.config')
    return text


class CloseChoiceDialog(wx.Dialog):
    """閉じるときの 3 択。choice = 'quit' / 'close' / 'cancel'。"""

    def __init__(self, parent):
        wx.Dialog.__init__(self, parent, title=T('gui.close.title'))
        self.choice = 'cancel'
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(wx.StaticText(self, label=T('gui.close.question')), 0, wx.ALL, 14)
        h = wx.BoxSizer(wx.HORIZONTAL)
        for key, text in (('quit', T('gui.close.quit')), ('close', T('gui.close.window_only')), ('cancel', T('gui.cancel'))):
            b = wx.Button(self, label=text)
            b.choice_key = key
            b.Bind(wx.EVT_BUTTON, self.on_btn)
            h.Add(b, 0, wx.RIGHT, 8)
            if key == 'cancel':
                b.SetDefault()
        v.Add(h, 0, wx.ALL, 14)
        v.Add(_gray(wx.StaticText(self, label=T('gui.close.help'))), 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 14)
        self.SetSizerAndFit(v)
        self.CentreOnParent()

    def on_btn(self, event):
        self.choice = event.GetEventObject().choice_key
        self.EndModal(wx.ID_OK if self.choice != 'cancel' else wx.ID_CANCEL)


def ask_close_choice(parent):
    dlg = CloseChoiceDialog(parent)
    try:
        dlg.ShowModal()
        return dlg.choice       # X で閉じたときは 'cancel' のまま
    finally:
        dlg.Destroy()


# ------------------------------------------------------------------------------
# 印の一覧 (ラベルの「印…」で出る小さな窓)
# ------------------------------------------------------------------------------
class GlyphPopup(wx.PopupTransientWindow):
    """13 個の印をボタンで並べる。押すと on_pick(名前) を呼んで閉じる。
    印の字体が読めていれば本物の印、読めなければ名前をボタンに出す。外を押しても閉じる。"""

    def __init__(self, parent, on_pick):
        wx.PopupTransientWindow.__init__(self, parent, wx.SIMPLE_BORDER)
        self.on_pick = on_pick
        panel = wx.Panel(self)
        pad = make_pad_font(16)
        grid = wx.GridSizer(0, 5, 4, 4)
        for name in GLYPH_NAMES:
            cell = wx.BoxSizer(wx.VERTICAL)
            if pad is not None:
                b = wx.Button(panel, label=GLYPH_CHARS[name], size=(48, 42))
                b.SetFont(pad)
            else:
                b = wx.Button(panel, label=name, size=(56, 34))
            b.SetToolTip('{' + name + '}')
            b.Bind(wx.EVT_BUTTON, lambda e, n=name: self._pick(n))
            cell.Add(b, 0, wx.ALIGN_CENTER)
            if pad is not None:
                cell.Add(_gray(wx.StaticText(panel, label=name)), 0, wx.ALIGN_CENTER)
            grid.Add(cell, 0, wx.ALIGN_CENTER)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(grid, 0, wx.ALL, 6)
        panel.SetSizerAndFit(outer)
        self.SetClientSize(panel.GetSize())

    def _pick(self, name):
        self.Dismiss()
        wx.CallAfter(self.on_pick, name)        # 閉じ終わってから入れる (入れる側が字の欄に戻るため)


# ------------------------------------------------------------------------------
# タブ 4: ボタン (input)
# ------------------------------------------------------------------------------
BIND_MODES = [('default', T('gui.bindmode.default')), ('none', T('gui.bindmode.none')), ('button', T('gui.bindmode.button')), ('axis', T('gui.bindmode.axis')),
              ('panel_left', T('gui.bindmode.panel_left')), ('panel_right', T('gui.bindmode.panel_right'))]
BIND_MODE_ZONE = ('zone', T('gui.bindmode.zone'))


class IndicatorDialog(wx.Dialog):
    """0.1.15: 通知の段 1 つ (hud.indicators の 1 行) の編集。"""

    def __init__(self, parent, d):
        wx.Dialog.__init__(self, parent, title=T('gui.ind.title'))
        d = d or {}
        self.orig = d
        v = wx.BoxSizer(wx.VERTICAL)
        grid = wx.FlexGridSizer(5, 2, 6, 8)
        self.txt_label = wx.TextCtrl(self, size=(220, -1), value=str(d.get('label', '')))
        btns = d.get('buttons')
        if isinstance(btns, int):
            btns = [btns]
        self.txt_btns = wx.TextCtrl(self, size=(220, -1), value=', '.join(str(b) for b in btns) if isinstance(btns, list) else '')
        self.ch_mode = wx.Choice(self, choices=IND_MODE_TEXT)
        self.ch_mode.SetSelection(IND_MODES.index(d.get('mode')) if d.get('mode') in IND_MODES else 0)
        self.spin_sec = wx.SpinCtrlDouble(self, min=0.0, max=60.0, inc=0.5, initial=float(d.get('sec', IND_SEC_DEFAULT)) if _is_num(d.get('sec', IND_SEC_DEFAULT)) else IND_SEC_DEFAULT, size=(100, -1))
        self.spin_sec.SetDigits(1)
        self.txt_id = wx.TextCtrl(self, size=(220, -1), value=str(d.get('id', '')))
        for title, ctrl in ((T('gui.ind.label'), self.txt_label),
                            (T('gui.ind.buttons'), self.txt_btns),
                            (T('gui.ind.mode'), self.ch_mode),
                            (T('gui.ind.sec'), self.spin_sec),
                            (T('gui.ind.id'), self.txt_id)):
            grid.Add(wx.StaticText(self, label=title), 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(ctrl, 0)
        v.Add(grid, 0, wx.ALL, 8)
        v.Add(_gray(wx.StaticText(self, label=T('gui.ind.example'))), 0, wx.LEFT | wx.RIGHT, 8)
        v.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        self.SetSizerAndFit(v)
        self.ch_mode.Bind(wx.EVT_CHOICE, lambda e: self.spin_sec.Enable(self.ch_mode.GetSelection() == 0))
        self.spin_sec.Enable(self.ch_mode.GetSelection() == 0)
        self.Bind(wx.EVT_BUTTON, self.on_ok, id=wx.ID_OK)

    def get_value(self):
        """形を調べて dict を返す (元の行の知らないキーは残す)。悪ければ ValueError。"""
        label = self.txt_label.GetValue().strip().upper()
        if not label:
            raise ValueError(T('gui.ind.need_label'))
        bad = sorted(set(c for c in label if c not in LABEL_OK_CHARS))
        if bad:
            raise ValueError(T('gui.ind.bad_chars').format(' '.join(bad)))
        text = self.txt_btns.GetValue().replace('、', ',').strip()
        btns = []
        if text:
            for t in text.split(','):
                t = t.strip()
                if not t:
                    continue
                if not t.isdigit() or not (1 <= int(t) <= 128):
                    raise ValueError(T('gui.ind.bad_buttons').format(t))
                btns.append(int(t))
        d = collections.OrderedDict()
        d['label'] = label
        idv = self.txt_id.GetValue().strip()
        if idv:
            d['id'] = idv
        if btns:
            d['buttons'] = btns
        mode = IND_MODES[max(0, self.ch_mode.GetSelection())]
        d['mode'] = mode
        if mode == 'pulse':
            d['sec'] = round(float(self.spin_sec.GetValue()), 2)
        for k, val in self.orig.items():
            if k not in ('label', 'id', 'buttons', 'mode', 'sec'):
                d[k] = val
        return d

    def on_ok(self, event):
        try:
            self.get_value()
        except ValueError as e:
            wx.MessageBox(str(e), T('gui.fix_input'), wx.OK | wx.ICON_WARNING)
            return
        event.Skip()


class BindingDialog(wx.Dialog):
    """表の入力 1 つの出力を選ぶ。OK を押したときに形を調べ、get_choice() で選びを返す。"""

    def __init__(self, parent, label, key, state):
        wx.Dialog.__init__(self, parent, title=T('gui.bdlg.title').format(label.split('  (')[0]))
        self.key = key
        self.modes = list(BIND_MODES) + ([BIND_MODE_ZONE] if key.endswith('.stick_click') else [])
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(_gray(wx.StaticText(self, label=T('gui.bdlg.current').format(state['text']))), 0, wx.ALL, 8)
        if state['mode'] == 'custom':
            v.Add(wx.StaticText(self, label=T('gui.bdlg.custom')), 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.ch_mode = wx.Choice(self, choices=[t for _, t in self.modes])
        v.Add(self.ch_mode, 0, wx.LEFT | wx.RIGHT, 8)
        self.spin = wx.SpinCtrl(self, min=1, max=128, initial=1, size=(100, -1))
        self.ch_axis = wx.Choice(self, choices=VJOY_AXES)
        self.ch_axis.SetSelection(0)
        self.txt_zone = wx.TextCtrl(self, size=(220, -1))
        lo, hi = ZONE_DEFAULT_RANGE.get(key.split('.')[0], (4, 8))
        self.txt_zone.ChangeValue(','.join(str(n) for n in range(lo, hi + 1)))
        self.hud_names = [None] + list(state.get('hud_choices') or [])     # 0.1.21: 押している間に光らせる HUD の段
        if state.get('hud') and state['hud'].upper() not in [str(n).upper() for n in self.hud_names[1:]]:
            self.hud_names.append(state['hud'])
        self.ch_hud = wx.Choice(self, choices=[T('gui.bdlg.hud_none')] + [str(n) for n in self.hud_names[1:]])
        up = [str(n).upper() if n else None for n in self.hud_names]
        self.ch_hud.SetSelection(up.index(state['hud'].upper()) if state.get('hud') and state['hud'].upper() in up else 0)
        grid = wx.FlexGridSizer(4, 2, 6, 8)
        for title, ctrl in ((T('gui.bdlg.button'), self.spin), (T('gui.bdlg.axis'), self.ch_axis), (T('gui.bdlg.zone'), self.txt_zone),
                            (T('gui.bdlg.hud'), self.ch_hud)):
            grid.Add(wx.StaticText(self, label=title), 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(ctrl, 0)
        v.Add(grid, 0, wx.ALL, 8)
        v.Add(_gray(wx.StaticText(self, label=T('gui.bdlg.help'))), 0, wx.LEFT | wx.RIGHT, 8)
        v.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        self.SetSizerAndFit(v)
        mode = state['mode']
        if mode == 'panel':
            mode = 'panel_left' if state['panel'] == 'left_game' else 'panel_right'
        names = [m for m, _ in self.modes]
        self.ch_mode.SetSelection(names.index(mode) if mode in names else 0)
        if state['button'] is not None and 1 <= state['button'] <= 128:
            self.spin.SetValue(state['button'])
        if state['axis'] in VJOY_AXES:
            self.ch_axis.SetSelection(VJOY_AXES.index(state['axis']))
        if state['buttons']:
            self.txt_zone.ChangeValue(','.join(str(n) for n in state['buttons']))
        self.ch_mode.Bind(wx.EVT_CHOICE, lambda e: self._refresh())
        self.Bind(wx.EVT_BUTTON, self.on_ok, id=wx.ID_OK)
        self._refresh()

    def _refresh(self):
        mode = self.modes[self.ch_mode.GetSelection()][0]
        self.spin.Enable(mode == 'button')
        self.ch_axis.Enable(mode == 'axis')
        self.txt_zone.Enable(mode == 'zone')

    def get_choice(self):
        """選びを dict で返す。区画の番号が悪ければ ValueError。"""
        mode = self.modes[self.ch_mode.GetSelection()][0]
        c = {'mode': mode}
        if mode == 'button':
            c['button'] = int(self.spin.GetValue())
        elif mode == 'axis':
            c['axis'] = VJOY_AXES[max(0, self.ch_axis.GetSelection())]
        elif mode in ('panel_left', 'panel_right'):
            c['mode'] = 'panel'
            c['panel'] = 'left_game' if mode == 'panel_left' else 'right_game'
        elif mode == 'zone':
            c['buttons'] = parse_intlistn(self.txt_zone.GetValue(), 5)
        i = self.ch_hud.GetSelection()
        if 0 < i < len(self.hud_names):
            c['hud'] = self.hud_names[i]                   # 0.1.21
        return c

    def on_ok(self, event):
        try:
            self.get_choice()
        except Exception:
            wx.MessageBox(T('gui.bdlg.bad_zone'), T('gui.fix_input'), wx.OK | wx.ICON_WARNING)
            return
        event.Skip()


class RawBindingDialog(wx.Dialog):
    """そのほかの割り当て 1 行 (input / command / args) の編集。OK で調べる: 知らない入力名は聞く、知らない命令と壊れた JSON は止める。"""

    def __init__(self, parent, row=None):
        wx.Dialog.__init__(self, parent, title=T('gui.rawdlg.title'))
        row = row if isinstance(row, dict) else {}
        self.result = None
        cmd = str(row.get('command', BIND_COMMANDS[0]))
        cmds = list(BIND_COMMANDS) + ([cmd] if cmd not in BIND_COMMANDS else [])
        self.cb_input = wx.ComboBox(self, value=str(row.get('input', '')), choices=known_input_names(), size=(260, -1))
        self.ch_cmd = wx.Choice(self, choices=cmds)
        self.ch_cmd.SetSelection(cmds.index(cmd))
        args = row.get('args')
        self.txt_args = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(380, 110),
                                    value=json.dumps(args, ensure_ascii=False) if isinstance(args, dict) and args else '')
        grid = wx.FlexGridSizer(3, 2, 6, 8)
        for title, ctrl in ((T('gui.rawdlg.input'), self.cb_input), (T('gui.rawdlg.command'), self.ch_cmd), (T('gui.rawdlg.args'), self.txt_args)):
            grid.Add(wx.StaticText(self, label=title), 0, wx.ALIGN_TOP | wx.TOP, 4)
            grid.Add(ctrl, 0)
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(grid, 0, wx.ALL, 8)
        v.Add(_gray(wx.StaticText(self, label=T('gui.rawdlg.example'))), 0, wx.LEFT | wx.RIGHT, 8)
        v.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        self.SetSizerAndFit(v)
        self.Bind(wx.EVT_BUTTON, self.on_ok, id=wx.ID_OK)

    def on_ok(self, event):
        name = self.cb_input.GetValue().strip()
        command = self.ch_cmd.GetString(self.ch_cmd.GetSelection())
        errors, warnings, args = validate_binding_row(name, command, self.txt_args.GetValue())
        if errors:
            wx.MessageBox('\n'.join(errors), T('gui.fix_input'), wx.OK | wx.ICON_WARNING)
            return
        if warnings and wx.MessageBox('\n'.join(warnings) + T('gui.rawdlg.use_anyway'), T('gui.confirm'), wx.YES_NO | wx.ICON_QUESTION) != wx.YES:
            return
        row = collections.OrderedDict()
        row['input'] = name
        row['command'] = command
        row['args'] = args
        self.result = row
        event.Skip()


class ButtonTab(wx.Panel):
    """プロファイルの "input" を編集する。表 = 物理の入力ごとの出力 / 下の一覧 = そのほかの割り当ての行。
    書き換えは apply_binding_choice などの関数で行い、保存は上のバー (プロファイルとパネルのタブと同じ) で行う。"""

    def __init__(self, parent, frame):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.model = frame.model
        self.loading = False
        self.other_index = []       # 下の一覧の行 -> bindings の中の番号
        sc = wx.ScrolledWindow(self)
        sc.SetScrollRate(0, 12)
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(_bold(wx.StaticText(sc, label=T('gui.buttons.head'))), 0, wx.ALL, 8)
        v.Add(_gray(wx.StaticText(sc, label=T('gui.buttons.note'))), 0, wx.LEFT | wx.BOTTOM, 8)
        self.ch_base = wx.Choice(sc, choices=[T('gui.buttons.base.default'), T('gui.buttons.base.none')])
        bh = wx.BoxSizer(wx.HORIZONTAL)
        bh.Add(wx.StaticText(sc, label=T('gui.buttons.base')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        bh.Add(self.ch_base, 0, wx.RIGHT, 10)
        self.base_st = _gray(wx.StaticText(sc, label=''))
        bh.Add(self.base_st, 0, wx.ALIGN_CENTER_VERTICAL)
        v.Add(bh, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.lst = wx.ListCtrl(sc, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 390))
        self.lst.InsertColumn(0, T('gui.buttons.col.input'), width=330)
        self.lst.InsertColumn(1, T('gui.buttons.col.output'), width=460)
        self.lst.InsertColumn(2, T('gui.buttons.col.changed'), width=90)
        v.Add(self.lst, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.btn_edit = wx.Button(sc, label=T('gui.buttons.change'))
        v.Add(self.btn_edit, 0, wx.ALL, 8)
        v.Add(_gray(wx.StaticText(sc, label=T('gui.buttons.help'))), 0, wx.LEFT | wx.BOTTOM, 8)
        v.Add(_bold(wx.StaticText(sc, label=T('gui.buttons.other'))), 0, wx.ALL, 8)
        self.lst_other = wx.ListCtrl(sc, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 160))
        self.lst_other.InsertColumn(0, T('gui.buttons.col.input'), width=200)
        self.lst_other.InsertColumn(1, T('gui.buttons.col.command'), width=150)
        self.lst_other.InsertColumn(2, 'args', width=500)
        v.Add(self.lst_other, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        oh = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_add = wx.Button(sc, label=T('gui.add'))
        self.btn_oedit = wx.Button(sc, label=T('gui.edit'))
        self.btn_odel = wx.Button(sc, label=T('gui.delete'))
        for b in (self.btn_add, self.btn_oedit, self.btn_odel):
            oh.Add(b, 0, wx.RIGHT, 6)
        v.Add(oh, 0, wx.ALL, 8)
        self.warn_st = wx.StaticText(sc, label='')
        self.warn_st.SetForegroundColour(wx.Colour(*ORANGE))
        v.Add(self.warn_st, 0, wx.LEFT | wx.BOTTOM, 8)
        sc.SetSizer(v)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(sc, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.sc = sc
        self.ch_base.Bind(wx.EVT_CHOICE, self.on_base)
        self.btn_edit.Bind(wx.EVT_BUTTON, self.on_edit_row)
        self.lst.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.on_edit_row)
        self.btn_add.Bind(wx.EVT_BUTTON, lambda e: self.on_other_edit(True))
        self.btn_oedit.Bind(wx.EVT_BUTTON, lambda e: self.on_other_edit(False))
        self.lst_other.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self.on_other_edit(False))
        self.btn_odel.Bind(wx.EVT_BUTTON, self.on_other_delete)

    def on_model_loaded(self):
        self.refresh()

    def refresh(self):
        """表と一覧を、今のプロファイルから作り直す (settings の trigger_button_from が変わっていることもあるので、タブを開くたびに呼ぶ)。"""
        data = self.model.data
        inp = data.get('input')
        usable = inp is None or isinstance(inp, dict)
        sel = self.lst.GetFirstSelected()
        sel_o = self.lst_other.GetFirstSelected()
        self.loading = True
        try:
            self.ch_base.SetSelection(1 if _input_base(data) == 'none' else 0)
            raw_base = inp.get('base') if isinstance(inp, dict) else None
            self.base_st.SetLabel(T('gui.buttons.base_unknown').format(raw_base)
                                  if raw_base is not None and raw_base not in INPUT_BASES else
                                  (T('gui.buttons.trigger_from').format(_button_from(data))))
            self.ch_base.Enable(usable)
            self.btn_edit.Enable(usable)
            self.btn_add.Enable(usable)
            self.lst.Freeze()
            try:
                self.lst.DeleteAllItems()
                for i, (key, label) in enumerate(BIND_TABLE_ROWS):
                    st = read_binding_state(data, key) if usable else {'text': T('gui.buttons.input_bad'), 'changed': False}
                    self.lst.InsertItem(i, label)
                    self.lst.SetItem(i, 1, st['text'])
                    self.lst.SetItem(i, 2, T('gui.buttons.changed') if st['changed'] else T('gui.buttons.default'))
            finally:
                self.lst.Thaw()
            if 0 <= sel < len(BIND_TABLE_ROWS):
                self.lst.Select(sel)
            self.lst_other.Freeze()
            try:
                self.lst_other.DeleteAllItems()
                self.other_index = []
                for n, (idx, row) in enumerate(other_binding_rows(data) if usable else []):
                    self.other_index.append(idx)
                    if isinstance(row, dict):
                        args = row.get('args')
                        cells = (str(row.get('input', '')), str(row.get('command', '')),
                                 json.dumps(args, ensure_ascii=False) if args is not None else '')
                    else:
                        cells = ('?', '', T('gui.buttons.bad_row').format(json.dumps(row, ensure_ascii=False)))
                    self.lst_other.InsertItem(n, cells[0])
                    self.lst_other.SetItem(n, 1, cells[1])
                    self.lst_other.SetItem(n, 2, cells[2])
            finally:
                self.lst_other.Thaw()
            if 0 <= sel_o < len(self.other_index):
                self.lst_other.Select(sel_o)
            self.warn_st.SetLabel('' if usable else T('gui.buttons.cannot_edit'))
        finally:
            self.loading = False
        self.sc.Layout()
        self.sc.FitInside()

    def _changed(self, msg=None):
        self.frame.mark_dirty()
        if msg:
            self.frame.set_status(msg)
        self.refresh()

    def on_base(self, event):
        if self.loading:
            return
        base = INPUT_BASES[max(0, self.ch_base.GetSelection())]
        try:
            set_input_base(self.model.data, base)
        except ValueError as e:
            self.frame.set_status(T('gui.buttons.base_write_failed').format(e))
            return
        self._changed()

    def on_edit_row(self, event):
        i = self.lst.GetFirstSelected()
        if i < 0 or i >= len(BIND_TABLE_ROWS):
            self.frame.set_status(T('gui.buttons.pick_table_row'))
            return
        key, label = BIND_TABLE_ROWS[i]
        state = read_binding_state(self.model.data, key)
        dlg = BindingDialog(self, label, key, state)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            choice = dlg.get_choice()
        finally:
            dlg.Destroy()
        try:
            apply_binding_choice(self.model.data, key, choice)
        except Exception as e:
            self.frame.set_status(T('gui.buttons.write_failed').format(e))
            return
        self._changed(T('gui.buttons.changed_msg').format(label.split('  (')[0]))

    def on_other_edit(self, is_new):
        pos = -1 if is_new else self.lst_other.GetFirstSelected()
        index = None
        row = None
        if not is_new:
            if pos < 0 or pos >= len(self.other_index):
                self.frame.set_status(T('gui.buttons.pick_list_row'))
                return
            index = self.other_index[pos]
            row = _list_of(self.model.data.get('input'), 'bindings')[index]
        dlg = RawBindingDialog(self, row)
        try:
            if dlg.ShowModal() != wx.ID_OK or dlg.result is None:
                return
            result = dlg.result
        finally:
            dlg.Destroy()
        try:
            store_other_binding(self.model.data, index, result)
        except Exception as e:
            self.frame.set_status(T('gui.buttons.write_failed').format(e))
            return
        self._changed(T('gui.buttons.row_done').format(T('gui.buttons.row_done.added') if is_new else T('gui.buttons.row_done.edited')))

    def on_other_delete(self, event):
        pos = self.lst_other.GetFirstSelected()
        if pos < 0 or pos >= len(self.other_index):
            self.frame.set_status(T('gui.buttons.pick_list_row'))
            return
        delete_other_binding(self.model.data, self.other_index[pos])
        self._changed(T('gui.buttons.row_deleted'))


# ------------------------------------------------------------------------------
# タブ 5: パネル
# ------------------------------------------------------------------------------
KIND_ITEM, KIND_FOLDER, KIND_NONE, KIND_REST, KIND_EMPTY = T('gui.panels.kind.item'), T('gui.panels.kind.folder'), 'NONE', 'REST', T('gui.panels.kind.empty')


class PanelTab(wx.Panel):
    def __init__(self, parent, frame):
        wx.Panel.__init__(self, parent)
        self.frame = frame
        self.model = frame.model
        self.cur = None            # 選んでいる木の印 (タプル)
        self.cur_item = None       # 選んでいる項目の dict (空きなら None)
        self.loading = False
        self.rebuilding = False
        self.last_problems = None
        self.node_of = {}
        self.brake_rows = []
        self.left_fname = None     # 左の見本に出している階層 (右を選んでいる間も覚えておく)
        self._build()

    # ---- 画面の組み立て ----
    def _build(self):
        self.tree = wx.TreeCtrl(self, size=(290, -1), style=wx.TR_HAS_BUTTONS | wx.TR_HIDE_ROOT | wx.TR_SINGLE)
        self.btn_add = wx.Button(self, label=T('gui.panels.add_slot'))
        self.btn_del = wx.Button(self, label=T('gui.delete'))
        self.btn_folder = wx.Button(self, label=T('gui.panels.add_folder'))
        self.btn_up = wx.Button(self, label=T('gui.up'))
        self.btn_down = wx.Button(self, label=T('gui.down'))
        grid = wx.FlexGridSizer(3, 2, 4, 4)
        for b in (self.btn_add, self.btn_del, self.btn_folder, self.btn_up, self.btn_down):
            grid.Add(b, 0, wx.EXPAND)
        left = wx.BoxSizer(wx.VERTICAL)
        left.Add(self.tree, 1, wx.EXPAND | wx.BOTTOM, 6)
        left.Add(grid, 0, wx.EXPAND)

        self.form = wx.ScrolledWindow(self)
        self.form.SetScrollRate(0, 12)
        fv = wx.BoxSizer(wx.VERTICAL)
        self.info = _gray(wx.StaticText(self.form, label=T('gui.panels.pick')))
        fv.Add(self.info, 0, wx.ALL, 8)
        self.box_folder = self._build_folder_box(self.form)
        fv.Add(self.box_folder, 0, wx.EXPAND | wx.ALL, 4)
        self.box_slot = self._build_slot_box(self.form)
        fv.Add(self.box_slot, 0, wx.EXPAND | wx.ALL, 4)
        self.box_side = self._build_side_box(self.form)
        fv.Add(self.box_side, 0, wx.EXPAND | wx.ALL, 4)
        self.form.SetSizer(fv)

        self.preview_l = PreviewPanel(self)
        self.preview_r = PreviewPanel(self)
        pair = wx.BoxSizer(wx.HORIZONTAL)
        pair.Add(self.preview_l, 0, wx.RIGHT, 6)
        pair.Add(self.preview_r, 0)
        right = wx.BoxSizer(wx.VERTICAL)
        right.Add(pair, 0)
        right.Add(_gray(wx.StaticText(self, label=T('gui.panels.preview.help'))), 0, wx.TOP, 6)

        top = wx.BoxSizer(wx.HORIZONTAL)
        top.Add(left, 0, wx.EXPAND | wx.ALL, 6)
        top.Add(self.form, 1, wx.EXPAND | wx.TOP | wx.BOTTOM, 6)
        top.Add(right, 0, wx.ALL, 6)

        self.val = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 140))
        self.val.InsertColumn(0, T('gui.panels.col.kind'), width=60)
        self.val.InsertColumn(1, T('gui.panels.col.where'), width=170)
        self.val.InsertColumn(2, T('gui.panels.col.text'), width=800)
        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(top, 1, wx.EXPAND)
        v.Add(_bold(wx.StaticText(self, label=T('gui.panels.warnings'))), 0, wx.LEFT, 8)
        v.Add(self.val, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(v)

        self.tree.Bind(wx.EVT_TREE_SEL_CHANGED, self.on_tree_sel)
        self.Bind(wx.EVT_SHOW, self.on_show_event)
        self.btn_add.Bind(wx.EVT_BUTTON, self.on_add_slot)
        self.btn_del.Bind(wx.EVT_BUTTON, self.on_delete)
        self.btn_folder.Bind(wx.EVT_BUTTON, self.on_add_folder)
        self.btn_up.Bind(wx.EVT_BUTTON, lambda e: self.on_move(-1))
        self.btn_down.Bind(wx.EVT_BUTTON, lambda e: self.on_move(1))

    def on_show_event(self, event):
        event.Skip()
        if event.IsShown():
            self.on_shown()

    def _mk_row(self, parent, text, make_ctrl, expand=False):
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.HORIZONTAL)
        st = wx.StaticText(p, label=text, size=(120, -1))
        ctrl = make_ctrl(p)
        s.Add(st, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        s.Add(ctrl, 1 if expand else 0, wx.ALIGN_CENTER_VERTICAL)
        p.SetSizer(s)
        return p, ctrl

    def _build_folder_box(self, parent):
        p = wx.Panel(parent)
        v = wx.BoxSizer(wx.VERTICAL)
        self.folder_title = _bold(wx.StaticText(p, label=''))
        v.Add(self.folder_title, 0, wx.ALL, 4)
        self.txt_fname = wx.TextCtrl(p, size=(220, -1), style=wx.TE_PROCESS_ENTER)
        self.btn_rename = wx.Button(p, label=T('gui.panels.rename'))
        self.btn_root = wx.Button(p, label=T('gui.panels.make_root'))
        r = wx.BoxSizer(wx.HORIZONTAL)
        r.Add(self.txt_fname, 0, wx.RIGHT, 6)
        r.Add(self.btn_rename, 0, wx.RIGHT, 6)
        r.Add(self.btn_root, 0)
        v.Add(r, 0, wx.ALL, 4)
        v.Add(_gray(wx.StaticText(p, label=T('gui.panels.rename.help'))), 0, wx.ALL, 4)
        p.SetSizer(v)
        self.btn_rename.Bind(wx.EVT_BUTTON, self.on_rename)
        self.txt_fname.Bind(wx.EVT_TEXT_ENTER, self.on_rename)
        self.btn_root.Bind(wx.EVT_BUTTON, self.on_make_root)
        return p

    def _build_side_box(self, parent):
        """左右のパネル全体の設定 (今は latch だけ)。"""
        p = wx.Panel(parent)
        v = wx.BoxSizer(wx.VERTICAL)
        self.chk_latch = wx.CheckBox(p, label=T('gui.panels.latch'))
        v.Add(self.chk_latch, 0, wx.ALL, 4)
        v.Add(_gray(wx.StaticText(p, label=T('gui.panels.latch.help'))),
              0, wx.LEFT | wx.BOTTOM, 4)
        p.SetSizer(v)
        self.chk_latch.Bind(wx.EVT_CHECKBOX, self.on_side_latch)
        return p

    def on_side_latch(self, event):
        if self.loading or self.cur is None or self.cur[0] != 'side':
            return
        sd = get_side(self.model.data, self.cur[1], create=True)
        if self.chk_latch.GetValue():
            sd.pop('latch', None)       # 既定 (true) に戻す = キーを書かない
        else:
            sd['latch'] = False
        self.model_changed(rebuild=False)

    def _build_slot_box(self, parent):
        p = wx.Panel(parent)
        v = wx.BoxSizer(wx.VERTICAL)
        self.slot_title = _bold(wx.StaticText(p, label=''))
        v.Add(self.slot_title, 0, wx.ALL, 4)

        self.row_kind, self.ch_kind = self._mk_row(p, T('gui.panels.kind'), lambda q: wx.Choice(q, choices=[KIND_ITEM]))
        self.row_label, self.txt_label = self._mk_row(p, T('gui.panels.label'), lambda q: wx.TextCtrl(q, size=(170, -1)))
        self.btn_glyph = wx.Button(self.row_label, label=T('gui.panels.glyph_btn'), size=(46, -1))
        self.btn_glyph.SetToolTip(T('gui.panels.glyph_btn.tip'))
        self.row_label.GetSizer().Add(self.btn_glyph, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 6)
        self.lbl_hint = _gray(wx.StaticText(p, label=''))
        self.row_glyph, self.ch_glyph = self._mk_row(
            p, T('gui.panels.glyph'), lambda q: wx.Choice(q, choices=[T('gui.panels.glyph.auto'), T('gui.panels.glyph.off')] + GLYPH_NAMES))
        self.lbl_glyph = _gray(wx.StaticText(p, label=T('gui.panels.glyph.help')))
        self.row_folder, self.ch_folder = self._mk_row(p, T('gui.panels.folder'), lambda q: wx.Choice(q, choices=['']))
        self.row_cmd, self.ch_cmd = self._mk_row(
            p, T('gui.panels.command'), lambda q: wx.Choice(q, choices=[T('gui.none')] + PANEL_COMMANDS))
        for r in (self.row_kind, self.row_label):
            v.Add(r, 0, wx.EXPAND | wx.ALL, 2)
        v.Add(self.lbl_hint, 0, wx.LEFT, 130)
        v.Add(self.row_glyph, 0, wx.EXPAND | wx.ALL, 2)
        v.Add(self.lbl_glyph, 0, wx.LEFT, 130)
        v.Add(self.row_folder, 0, wx.EXPAND | wx.ALL, 2)
        v.Add(self.row_cmd, 0, wx.EXPAND | wx.ALL, 2)

        # args: vjoy_button
        self.pnl_vjoy, self.txt_buttons = self._mk_row(p, T('gui.panels.button'), lambda q: wx.TextCtrl(q, size=(160, -1)))
        vj = wx.BoxSizer(wx.VERTICAL)
        vj.Add(self.pnl_vjoy, 0, wx.EXPAND | wx.ALL, 2)
        self.lbl_vjoy = _gray(wx.StaticText(p, label=T('gui.panels.button.help')))
        v.Add(vj, 0, wx.EXPAND)
        v.Add(self.lbl_vjoy, 0, wx.LEFT, 130)
        # args: key (0.1.5)
        self.pnl_key, self.txt_keys = self._mk_row(p, T('gui.panels.key'), lambda q: wx.TextCtrl(q, size=(160, -1)))
        v.Add(self.pnl_key, 0, wx.EXPAND | wx.ALL, 2)
        self.lbl_key = _gray(wx.StaticText(p, label=T('gui.panels.key.help')))
        v.Add(self.lbl_key, 0, wx.LEFT, 130)
        # args: brake
        self.pnl_brake = wx.Panel(p)
        bv = wx.BoxSizer(wx.VERTICAL)
        bv.Add(_gray(wx.StaticText(self.pnl_brake, label=T('gui.panels.brake.head'))), 0, wx.ALL, 2)
        for spec in BRAKE_ARG_SPECS:
            row = ParamRow(self.pnl_brake, spec, self.on_brake_row, write_label=T('gui.panels.brake.override'), strip_prefix='brake.')
            self.brake_rows.append(row)
            bv.Add(row, 0, wx.EXPAND)
        self.pnl_brake.SetSizer(bv)
        v.Add(self.pnl_brake, 0, wx.EXPAND | wx.LEFT, 10)
        # args: cruise
        self.pnl_cruise, self.ch_action = self._mk_row(
            p, T('gui.panels.cruise'), lambda q: wx.Choice(q, choices=[T('gui.panels.cruise.default')] + CRUISE_ACTIONS))
        v.Add(self.pnl_cruise, 0, wx.EXPAND | wx.ALL, 2)
        self.lbl_cruise = _gray(wx.StaticText(p, label=T('gui.panels.cruise.help')))
        v.Add(self.lbl_cruise, 0, wx.LEFT, 130)
        # 0.1.7: VIEW のダブルクリック (項目の "double")
        self.pnl_dbl, self.ch_dbl = self._mk_row(
            p, T('gui.panels.double'), lambda q: wx.Choice(q, choices=[T('gui.panels.double.default').format(VIEW_DOUBLE_BUTTON_DEFAULT),
                                                              T('gui.panels.double.button'), T('gui.panels.double.key'), T('gui.panels.double.off')]))
        v.Add(self.pnl_dbl, 0, wx.EXPAND | wx.ALL, 2)
        self.pnl_dbl_val, self.txt_dbl = self._mk_row(p, T('gui.panels.double.value'), lambda q: wx.TextCtrl(q, size=(160, -1)))
        v.Add(self.pnl_dbl_val, 0, wx.EXPAND | wx.ALL, 2)
        self.lbl_dbl = _gray(wx.StaticText(
            p, label=T('gui.panels.double.help')))
        v.Add(self.lbl_dbl, 0, wx.LEFT, 130)
        self._dbl_unknown = False

        self.row_exec, self.ch_exec = self._mk_row(p, T('gui.panels.exec'), lambda q: wx.Choice(q, choices=[T('gui.panels.exec.default'), 'tilt', 'trigger']))
        self.row_hold, self.ch_hold = self._mk_row(p, T('gui.panels.hold'), lambda q: wx.Choice(q, choices=[T('gui.panels.default'), 'true', 'false']))
        self.row_blocka, self.ch_blocka = self._mk_row(p, T('gui.panels.block_a'), lambda q: wx.Choice(q, choices=[T('gui.panels.default'), 'true', 'false']))
        self.row_latch, self.ch_latch = self._mk_row(p, T('gui.panels.item_latch'), lambda q: wx.Choice(q, choices=[T('gui.panels.default'), 'true', 'false']))
        self.row_hud, self.ch_hud = self._mk_row(p, T('gui.panels.hud'), lambda q: wx.Choice(q, choices=[T('gui.none')] + HUD_MARKS))
        for r in (self.row_exec, self.row_hold, self.row_blocka, self.row_latch, self.row_hud):
            v.Add(r, 0, wx.EXPAND | wx.ALL, 2)
        self.lbl_misc = _gray(wx.StaticText(
            p, label=T('gui.panels.options.help')))
        v.Add(self.lbl_misc, 0, wx.LEFT | wx.TOP, 6)
        p.SetSizer(v)

        self.ch_kind.Bind(wx.EVT_CHOICE, self.on_kind)
        self.txt_label.Bind(wx.EVT_TEXT, self.on_form)
        self.btn_glyph.Bind(wx.EVT_BUTTON, self.on_glyph_button)
        self.ch_glyph.Bind(wx.EVT_CHOICE, self.on_form)
        self.ch_folder.Bind(wx.EVT_CHOICE, self.on_form)
        self.ch_cmd.Bind(wx.EVT_CHOICE, self.on_command)
        self.txt_buttons.Bind(wx.EVT_TEXT, self.on_form)
        self.txt_keys.Bind(wx.EVT_TEXT, self.on_form)
        self.ch_action.Bind(wx.EVT_CHOICE, self.on_form)
        self.ch_dbl.Bind(wx.EVT_CHOICE, self.on_form)       # 0.1.7
        self.txt_dbl.Bind(wx.EVT_TEXT, self.on_form)
        for c in (self.ch_exec, self.ch_hold, self.ch_blocka, self.ch_latch, self.ch_hud):
            c.Bind(wx.EVT_CHOICE, self.on_form)
        return p

    # ---- モデルが読み込まれたとき ----
    def on_model_loaded(self):
        self.cur = None
        self.cur_item = None
        self.rebuild_tree(None)
        self.refresh_all_views()
        self.refresh_previews_later()

    def refresh_previews_later(self):
        """見本を今すぐ描き直し、画面ができたあとにもう一度描き直す。"""
        self._force_previews()
        try:
            wx.CallAfter(self._force_previews)
        except Exception:
            pass

    def _force_previews(self):
        for pv in (self.preview_l, self.preview_r):
            try:
                pv.Refresh()
                pv.Update()
            except Exception:
                pass

    def on_shown(self):
        """タブが前に出たとき: 配置を整えて、見本を描く。"""
        try:
            self.Layout()
            self.refresh_preview()
        except Exception:
            pass
        self.refresh_previews_later()

    # ---- 木 ----
    def _slot_range(self, table, root):
        """木に出す番号を数字順で返す: (番号, 書いてあるか)。隙間は空きとして出す。下の階層は 2 から。"""
        start = 1 if root else 2
        written = [s for s in valid_slots(table, root)]
        top = max([int(s) for s in written] + [start - 1])
        return [(str(i), str(i) in written) for i in range(start, top + 1)]

    def _item_text(self, slot, row):
        label = str(row.get('label', ''))
        t = row.get('type')
        extra = ''
        if t in ('NONE', 'REST'):
            extra = '  [{}]'.format(t)
        elif row.get('folder') is not None:
            extra = '  → {}'.format(row.get('folder'))
        elif row.get('command'):
            extra = '  ({})'.format(row.get('command'))
        return '{}: {}{}'.format(slot, label, extra)

    def rebuild_tree(self, select):
        """木を作り直す。select = 選び直したい印。見つからなければ近い親を選ぶ。"""
        self.rebuilding = True
        old_first = None
        try:                            # 作り直す前に、画面の一番上に見えている印を覚える
            it = self.tree.GetFirstVisibleItem()
            if it.IsOk():
                old_first = self.tree.GetItemData(it)
        except Exception:
            old_first = None
        self.tree.Freeze()
        try:
            self.tree.DeleteAllItems()
            self.node_of = {}
            root = self.tree.AddRoot('panels')
            data = self.model.data
            # 左
            lnode = self.tree.AppendItem(root, T('gui.panels.tree.left'))
            self.tree.SetItemData(lnode, ('side', 'left'))
            self.node_of[('side', 'left')] = lnode
            folders = get_folders(data)
            rootname = panel_root_name(data)
            if folders:
                names = [rootname] if rootname in folders else []
                names += [n for n in folders if n != rootname]
                for fname in names:
                    key = ('folder', 'left', fname)
                    fnode = self.tree.AppendItem(lnode, '{}{}'.format(fname, T('gui.panels.root') if fname == rootname else ''))
                    self.tree.SetItemData(fnode, key)
                    self.node_of[key] = fnode
                    table = folders[fname]
                    if isinstance(table, dict):
                        self._add_slot_nodes(fnode, 'left', fname, table, fname == rootname)
            # 右
            rnode = self.tree.AppendItem(root, T('gui.panels.tree.right'))
            self.tree.SetItemData(rnode, ('side', 'right'))
            self.node_of[('side', 'right')] = rnode
            rtable = get_table(data, 'right', 'items')
            if rtable is not None:
                self._add_slot_nodes(rnode, 'right', 'items', rtable, True)
            self.tree.ExpandAll()
        finally:
            self.tree.Thaw()
            self.rebuilding = False
        target = select if select in self.node_of else None
        if target is None and select is not None:
            if select[0] == 'slot':
                fk = ('folder', 'left', select[2]) if select[1] == 'left' else ('side', 'right')
                target = fk if fk in self.node_of else None
        if target is None:
            target = ('side', 'left')
        self.tree.SelectItem(self.node_of[target])
        try:                            # 位置をできるだけ元に戻し、選んだ行は必ず見えるようにする
            if old_first is not None and old_first in self.node_of:
                self.tree.ScrollTo(self.node_of[old_first])
            self.tree.EnsureVisible(self.node_of[target])
            self.tree.Refresh()
        except Exception:
            pass
        self.on_selection(target)

    def _add_slot_nodes(self, parent, side, fname, table, root):
        if not root:
            key = ('back', side, fname)
            n = self.tree.AppendItem(parent, T('gui.panels.slot1_back'))
            self.tree.SetItemData(n, key)
            self.tree.SetItemTextColour(n, wx.Colour(*GRAY))
        for slot, written in self._slot_range(table, root):
            key = ('slot', side, fname, slot)
            if written:
                n = self.tree.AppendItem(parent, self._item_text(slot, table[slot]))
            else:
                n = self.tree.AppendItem(parent, T('gui.panels.slot_empty').format(slot))
                self.tree.SetItemTextColour(n, wx.Colour(*gui_color('missing_tree')))
            self.tree.SetItemData(n, key)
            self.node_of[key] = n
        for slot in sorted(table.keys(), key=_slot_sort_key):
            if slot in [s for s, w in self._slot_range(table, root)]:
                continue
            key = ('slot', side, fname, slot)
            row = table[slot]
            text = self._item_text(slot, row) if isinstance(row, dict) else '{}: ?'.format(slot)
            n = self.tree.AppendItem(parent, '!' + text)
            self.tree.SetItemData(n, key)
            self.tree.SetItemTextColour(n, wx.Colour(*RED))
            self.node_of[key] = n

    def on_tree_sel(self, event):
        if self.rebuilding:
            return
        item = event.GetItem()
        if not item.IsOk():
            return
        self.on_selection(self.tree.GetItemData(item))

    def on_selection(self, key):
        self.cur = key
        self.cur_item = None
        if key is not None and key[0] == 'slot':
            table = get_table(self.model.data, key[1], key[2])
            row = table.get(key[3]) if table is not None else None
            self.cur_item = row if isinstance(row, dict) else None
        self.show_form()
        self.refresh_all_views()

    # ---- フォーム ----
    def show_form(self):
        key = self.cur
        self.loading = True
        try:
            kind = key[0] if key else None
            self.info.Show(kind not in ('folder', 'slot'))
            self.box_folder.Show(kind == 'folder')
            self.box_slot.Show(kind == 'slot')
            self.box_side.Show(kind == 'side')
            if kind == 'side':
                sd = get_side(self.model.data, key[1])
                self.chk_latch.SetValue(not (isinstance(sd, dict) and sd.get('latch') is False))
            if kind == 'side':
                self.info.SetLabel(T('gui.panels.info.left')
                                   if key[1] == 'left' else
                                   T('gui.panels.info.right'))
            elif kind == 'back':
                self.info.SetLabel(T('gui.panels.info.slot1'))
            elif key is None:
                self.info.SetLabel(T('gui.panels.pick'))
            if kind == 'folder':
                rootname = panel_root_name(self.model.data)
                self.folder_title.SetLabel(T('gui.panels.folder_title').format(key[2], T('gui.panels.root') if key[2] == rootname else ''))
                self.txt_fname.ChangeValue(key[2])
                self.btn_root.Enable(key[2] != rootname)
            if kind == 'slot':
                self.load_slot_form()
        finally:
            self.loading = False
        self.form.Layout()
        self.form.FitInside()

    def load_slot_form(self):
        _, side, fname, slot = self.cur
        item = self.cur_item
        is_left = side == 'left'
        self.slot_title.SetLabel(T('gui.panels.slot_title').format(T('gui.panels.side.left') if is_left else T('gui.panels.side.right'), fname if is_left else '', slot).replace(' /  /', ' /'))
        kinds = [KIND_ITEM] + ([KIND_FOLDER] if is_left else []) + [KIND_NONE, KIND_REST, KIND_EMPTY]
        self.ch_kind.Clear()
        for k in kinds:
            self.ch_kind.Append(k)
        if item is None:
            kind = KIND_EMPTY
        elif item.get('type') == 'NONE':
            kind = KIND_NONE
        elif item.get('type') == 'REST':
            kind = KIND_REST
        elif item.get('folder') is not None and is_left:
            kind = KIND_FOLDER
        else:
            kind = KIND_ITEM
        self.ch_kind.SetSelection(kinds.index(kind))
        has = item is not None
        self.txt_label.ChangeValue(str(item.get('label', '')) if has else '')
        self.txt_label.Enable(has)
        self.btn_glyph.Enable(has)
        self._update_label_hint()
        self.row_glyph.Show(has)
        self.lbl_glyph.Show(has)
        self._load_glyph_choice(item.get('glyph') if has else None)
        # フォルダ
        self.ch_folder.Clear()
        names = [n for n in (get_folders(self.model.data) or {})]
        for n in names:
            self.ch_folder.Append(str(n))
        if has and item.get('folder') is not None:
            i = self.ch_folder.FindString(str(item['folder']))
            if i == wx.NOT_FOUND:
                i = self.ch_folder.Append(str(item['folder']))
            self.ch_folder.SetSelection(i)
        show_folder = is_left and kind == KIND_FOLDER
        self.row_folder.Show(show_folder)
        # 命令
        show_cmd = has and kind == KIND_ITEM
        self.row_cmd.Show(show_cmd)
        cmd = item.get('command') if has else None
        self.ch_cmd.Clear()
        for c in [T('gui.none')] + PANEL_COMMANDS:
            self.ch_cmd.Append(c)
        if cmd is None:
            self.ch_cmd.SetSelection(0)
        else:
            i = self.ch_cmd.FindString(str(cmd))
            if i == wx.NOT_FOUND:
                i = self.ch_cmd.Append(str(cmd))
            self.ch_cmd.SetSelection(i)
        args = item.get('args') if has and isinstance(item.get('args'), dict) else {}
        # args の部品
        self.pnl_vjoy.Show(show_cmd and cmd == 'vjoy_button')
        self.lbl_vjoy.Show(show_cmd and cmd == 'vjoy_button')
        self.pnl_key.Show(show_cmd and cmd == 'key')
        self.lbl_key.Show(show_cmd and cmd == 'key')
        self.txt_keys.ChangeValue(','.join(key_args_names(args)))
        self.pnl_brake.Show(show_cmd and cmd == 'brake')
        self.pnl_cruise.Show(show_cmd and cmd == 'cruise')
        self.lbl_cruise.Show(show_cmd and cmd == 'cruise')
        is_view = show_cmd and cmd == 'view'                # 0.1.7: VIEW のダブルクリック
        self.pnl_dbl.Show(is_view)
        self.pnl_dbl_val.Show(is_view)
        self.lbl_dbl.Show(is_view)
        self._load_double(item.get('double', _NO_DOUBLE) if has else _NO_DOUBLE)
        if isinstance(args.get('buttons'), list):
            self.txt_buttons.ChangeValue(','.join(str(b) for b in args['buttons']))
        elif 'button' in args:
            self.txt_buttons.ChangeValue(str(args['button']))
        else:
            self.txt_buttons.ChangeValue('')
        for row in self.brake_rows:
            k = row.spec['key'][len('brake.'):]
            row.load(k in args, args.get(k))
        act = args.get('action')
        i = self.ch_action.FindString(str(act)) if act is not None else 0
        self.ch_action.SetSelection(i if i != wx.NOT_FOUND else 0)
        # その他
        self.row_exec.Show(has and not is_left)
        self.row_hold.Show(has)
        self.row_blocka.Show(has)
        self.row_latch.Show(has)
        self.row_hud.Show(has)
        self.lbl_misc.Show(has)
        self._set_choice(self.ch_exec, item.get('exec') if has else None, ['tilt', 'trigger'], 1)
        self._set_tri(self.ch_hold, item.get('hold') if has else None)
        self._set_tri(self.ch_blocka, item.get('block_a') if has else None)
        self._set_tri(self.ch_latch, item.get('latch') if has else None)
        self._hud_opts = hud_mark_options(self.model.data)          # 0.1.15: 通知の段の名前も
        cur = item.get('hud') if has else None
        if cur is not None and cur not in self._hud_opts and str(cur).strip().upper() in self._hud_opts:
            cur = str(cur).strip().upper()
        if cur is not None and cur not in self._hud_opts:
            self._hud_opts.append(cur)                                  # 知らない値もそのまま残す
        self.ch_hud.SetItems([T('gui.none')] + [str(o) for o in self._hud_opts])
        self._set_choice(self.ch_hud, cur, self._hud_opts, 1)
        self.box_slot.Layout()

    def _load_glyph_choice(self, value):
        """glyph の選び: 0 = 自動 (キー無し)、1 = false、2 以降 = 印の名前。知らない値はそのまま残す行を足す。"""
        ch = self.ch_glyph
        while ch.GetCount() > 2 + len(GLYPH_NAMES):
            ch.Delete(ch.GetCount() - 1)
        if value is None:
            ch.SetSelection(0)
        elif value is False:
            ch.SetSelection(1)
        elif isinstance(value, str) and value in GLYPH_NAMES:
            ch.SetSelection(2 + GLYPH_NAMES.index(value))
        else:
            ch.SetSelection(ch.Append(T('gui.panels.unknown').format(json.dumps(value, ensure_ascii=False))))

    def on_glyph_button(self, event):
        """ラベルの横の「印…」: 印の一覧を出し、選んだ印を {A} の形でカーソルの位置に入れる。"""
        if self.cur_item is None:
            return
        try:
            pos = self.txt_label.GetInsertionPoint()
            pop = GlyphPopup(self, lambda name: self._insert_glyph(name, pos))
            h = self.btn_glyph.GetSize()[1]
            pop.Position(self.btn_glyph.ClientToScreen((0, h)), (0, 0))
            pop.Popup()
            self._glyph_popup = pop
        except Exception as e:
            print('[VC] 印の一覧を開けません: {}'.format(e))
            self.frame.set_status(T('gui.panels.glyph_list_failed').format(e))

    def _insert_glyph(self, name, pos):
        if self.cur_item is None:
            return
        try:
            self.txt_label.SetInsertionPoint(min(pos, self.txt_label.GetLastPosition()))
            self.txt_label.WriteText('{' + name + '}')      # 文字が変わるので on_form が項目に書き戻す
            self.txt_label.SetFocus()
        except Exception as e:
            print('[VC] 印を入れられません: {}'.format(e))

    @staticmethod
    def _set_choice(ch, value, options, offset):
        if value is None:
            ch.SetSelection(0)
        elif value in options:
            ch.SetSelection(options.index(value) + offset)
        else:
            ch.SetSelection(0)

    @staticmethod
    def _set_tri(ch, value):
        ch.SetSelection(1 if value is True else (2 if value is False else 0))

    @staticmethod
    def _get_tri(ch):
        return (None, True, False)[ch.GetSelection()]

    def _update_label_hint(self):
        text = self.txt_label.GetValue()
        bad = sorted(set(c for c in label_plain_chars(text) if c not in LABEL_OK_CHARS))
        unknown = [v for k, v in split_label_tokens(text) if k == 'u']
        self.lbl_hint.SetLabel(T('gui.panels.label.bad_chars').format(' '.join(bad)[:30]) if bad else
                               T('gui.panels.label.ok_chars'))
        if unknown:
            self.lbl_hint.SetLabel(T('gui.panels.label.unknown_glyph').format(' '.join(unknown)[:40]))

    # ---- フォームの変更 ----
    def on_kind(self, event):
        if self.loading or self.cur is None or self.cur[0] != 'slot':
            return
        _, side, fname, slot = self.cur
        kind = self.ch_kind.GetString(self.ch_kind.GetSelection())
        table = get_table(self.model.data, side, fname, create=True)
        if kind == KIND_EMPTY:
            if slot in table:
                del table[slot]
            self.model_changed(rebuild=True)
            return
        item = table.get(slot)
        if not isinstance(item, dict):
            item = collections.OrderedDict()
            item['label'] = NEW_ITEM_LABEL
            table[slot] = item
        if kind == KIND_FOLDER:
            others = [n for n in (get_folders(self.model.data) or {}) if n != fname]
            if not others:
                self.frame.set_status(T('gui.panels.no_folder'))
                self.model_changed(rebuild=True)
                return
            item.pop('type', None)
            item['folder'] = others[0]
        elif kind in (KIND_NONE, KIND_REST):
            item.pop('folder', None)
            item['type'] = kind
        else:
            item.pop('folder', None)
            if item.get('type') in ('NONE', 'REST'):
                del item['type']
        self.model_changed(rebuild=True)

    def on_command(self, event):
        if self.loading or self.cur_item is None:
            return
        sel = self.ch_cmd.GetString(self.ch_cmd.GetSelection())
        item = self.cur_item
        if sel == T('gui.none'):
            item.pop('command', None)
        else:
            item['command'] = sel
        item.pop('args', None)
        self.model_changed(rebuild=False, reload_form=True)

    def on_brake_row(self, row):
        self.on_form(None)

    def on_form(self, event):
        """フォームの値を項目 (dict) に書き戻す。kind / command を変えるときは on_kind / on_command が先に直す。"""
        if event is not None:
            event.Skip()
        if self.loading or self.cur_item is None:
            return
        item = self.cur_item
        text = self.txt_label.GetValue()
        if text != '' or 'label' in item:
            item['label'] = text
        self._update_label_hint()
        kind = self.ch_kind.GetString(self.ch_kind.GetSelection())
        if kind == KIND_FOLDER and self.ch_folder.GetSelection() != wx.NOT_FOUND:
            item['folder'] = self.ch_folder.GetString(self.ch_folder.GetSelection())
        side = self.cur[1]
        if side == 'right':
            i = self.ch_exec.GetSelection()
            if i <= 0:
                item.pop('exec', None)
            else:
                item['exec'] = ('tilt', 'trigger')[i - 1]
        for key, ch in (('hold', self.ch_hold), ('block_a', self.ch_blocka), ('latch', self.ch_latch)):
            v = self._get_tri(ch)
            if v is None:
                item.pop(key, None)
            else:
                item[key] = v
        i = self.ch_glyph.GetSelection()
        if i == 0:
            item.pop('glyph', None)
        elif i == 1:
            item['glyph'] = False
        elif i < 2 + len(GLYPH_NAMES):
            item['glyph'] = GLYPH_NAMES[i - 2]      # 「(不明)」の行 (それより後ろ) のときは、書いてある値をそのまま残す
        i = self.ch_hud.GetSelection()
        opts = getattr(self, '_hud_opts', None) or list(HUD_MARKS)
        if i <= 0 or i - 1 >= len(opts):
            item.pop('hud', None)
        else:
            item['hud'] = opts[i - 1]
        if kind == KIND_ITEM:
            self._write_args(item)
            self._write_double(item)                        # 0.1.7
        self.model_changed(rebuild=False)

    def _load_double(self, d):
        """(0.1.7) 項目の double をダブルクリックの欄に出す。知らない形なら (既定) を見せて、保存のときに書き換えない。"""
        self._dbl_unknown = False
        sel, text = 0, ''
        if d is _NO_DOUBLE:
            pass
        elif d is None or d is False:
            sel = 3
        elif isinstance(d, dict) and d.get('command') == 'vjoy_button' and isinstance((d.get('args') or {}).get('button'), int):
            sel, text = 1, str(d['args']['button'])
        elif isinstance(d, dict) and d.get('command') == 'key' and key_args_names(d.get('args') or {}):
            sel, text = 2, ','.join(key_args_names(d['args']))
        else:
            self._dbl_unknown = True
        self.ch_dbl.SetSelection(sel)
        self.txt_dbl.ChangeValue(text)

    def _write_double(self, item):
        """(0.1.7) ダブルクリックの欄を項目の double に書く。命令が view でなければ double を消す。"""
        if item.get('command') != 'view':
            item.pop('double', None)
            return
        if self._dbl_unknown:
            return                                          # 手で書いた知らない形は残す
        i = self.ch_dbl.GetSelection()
        raw = self.txt_dbl.GetValue().replace('、', ',').replace(' ', '')
        if i <= 0:
            item.pop('double', None)
        elif i == 3:
            item['double'] = None
        elif i == 1:
            if raw.isdigit() and 1 <= int(raw) <= 128:
                item['double'] = collections.OrderedDict([('command', 'vjoy_button'),
                                                          ('args', collections.OrderedDict([('button', int(raw))]))])
            else:
                self.frame.set_status(T('gui.panels.double.bad_button'))
        else:
            names = [k.upper() for k in raw.split(',') if k]
            bad = [k for k in names if not is_key_name(k)]
            if not names or bad:
                self.frame.set_status(T('gui.panels.double.need_key').format(', '.join(bad) or T('gui.empty')))
            else:
                args = collections.OrderedDict([('key', names[0])] if len(names) == 1 else [('keys', names)])
                item['double'] = collections.OrderedDict([('command', 'key'), ('args', args)])

    def _write_args(self, item):
        cmd = item.get('command')
        args = item.get('args')
        if not isinstance(args, dict):
            args = collections.OrderedDict()
        if cmd == 'vjoy_button':
            raw = self.txt_buttons.GetValue().replace('、', ',').replace(' ', '')
            nums = []
            ok = True
            if raw:
                for p in raw.split(','):
                    if p == '':
                        continue
                    if p.isdigit() and 1 <= int(p) <= 128:
                        nums.append(int(p))
                    else:
                        ok = False
            if not ok:
                self.frame.set_status(T('gui.panels.bad_buttons'))
            else:
                args.pop('button', None)
                args.pop('buttons', None)
                if len(nums) == 1:
                    args['button'] = nums[0]
                elif len(nums) > 1:
                    args['buttons'] = nums
        elif cmd == 'key':
            names = [p.strip().upper() for p in self.txt_keys.GetValue().replace('、', ',').split(',') if p.strip()]
            bad = [k for k in names if not is_key_name(k)]
            if bad:
                self.frame.set_status(T('gui.panels.unknown_key').format(', '.join(bad)))
            else:
                args.pop('key', None)
                args.pop('keys', None)
                if len(names) == 1:
                    args['key'] = names[0]
                elif len(names) > 1:
                    args['keys'] = names
        elif cmd == 'brake':
            for row in self.brake_rows:
                k = row.spec['key'][len('brake.'):]
                if row.chk.GetValue():
                    args[k] = row.get_value()
                else:
                    args.pop(k, None)
        elif cmd == 'cruise':
            i = self.ch_action.GetSelection()
            if i <= 0:
                args.pop('action', None)
            else:
                args['action'] = CRUISE_ACTIONS[i - 1]
        else:
            return
        if args:
            item['args'] = args
        else:
            item.pop('args', None)

    # ---- 追加・削除・移動 ----
    def _context(self):
        """今の選びから (side, fname) を決める。何も無ければ左のルート。"""
        key = self.cur
        data = self.model.data
        if key is None or key[0] == 'side':
            side = key[1] if key else 'left'
            return side, (panel_root_name(data) if side == 'left' else 'items')
        if key[0] == 'folder':
            return 'left', key[2]
        return key[1], key[2]

    def on_add_slot(self, event):
        side, fname = self._context()
        data = self.model.data
        table = get_table(data, side, fname, create=True)
        root = is_root_level(data, side, fname)
        free = None
        for i in range(1 if root else 2, PANEL_SLOT_MAX + 1):
            if str(i) not in table:
                free = str(i)
                break
        if free is None:
            self.frame.set_status(T('gui.panels.level_full').format(PANEL_SLOT_MAX))
            return
        item = collections.OrderedDict()
        item['label'] = NEW_ITEM_LABEL
        table[free] = item
        self.model_changed(rebuild=True, select=('slot', side, fname, free))

    def on_delete(self, event):
        key = self.cur
        data = self.model.data
        if key is None:
            return
        if key[0] == 'slot':
            table = get_table(data, key[1], key[2])
            if table is not None and key[3] in table:
                del table[key[3]]
                self.model_changed(rebuild=True)
        elif key[0] == 'folder':
            if key[2] == panel_root_name(data):
                self.frame.set_status(T('gui.panels.root_undeletable'))
                return
            if wx.MessageBox(T('gui.panels.delete_folder').format(key[2]), T('gui.confirm'), wx.YES_NO | wx.ICON_QUESTION) != wx.YES:
                return
            folders = get_folders(data)
            if folders is not None and key[2] in folders:
                del folders[key[2]]
                self.model_changed(rebuild=True)
        else:
            self.frame.set_status(T('gui.panels.delete_only'))

    def on_add_folder(self, event):
        dlg = wx.TextEntryDialog(self, T('gui.panels.folder_name'), T('gui.panels.add_folder'), 'sub')
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            name = dlg.GetValue().strip()
        finally:
            dlg.Destroy()
        if not name:
            return
        folders = get_folders(self.model.data, create=True)
        if name in folders:
            self.frame.set_status(T('gui.panels.folder_exists').format(name))
            return
        folders[name] = collections.OrderedDict()
        self.model_changed(rebuild=True, select=('folder', 'left', name))

    def on_move(self, delta):
        key = self.cur
        if key is None or key[0] != 'slot':
            return
        _, side, fname, slot = key
        data = self.model.data
        if not slot.isdigit():
            return
        new = int(slot) + delta
        root = is_root_level(data, side, fname)
        if new < (1 if root else 2) or new > PANEL_SLOT_MAX:
            self.frame.set_status(T('gui.panels.cannot_move'))
            return
        table = get_table(data, side, fname)
        if table is None or slot not in table:
            return
        new_s = str(new)
        a = table[slot]
        b = table.get(new_s)
        table[new_s] = a
        if b is not None:
            table[slot] = b
        else:
            del table[slot]
        self.model_changed(rebuild=True, select=('slot', side, fname, new_s))

    def on_rename(self, event):
        key = self.cur
        if key is None or key[0] != 'folder':
            return
        old = key[2]
        new = self.txt_fname.GetValue().strip()
        folders = get_folders(self.model.data)
        if not new or new == old or folders is None:
            return
        if new in folders:
            self.frame.set_status(T('gui.panels.folder_exists').format(new))
            return
        renamed = collections.OrderedDict()
        for n in folders:
            renamed[new if n == old else n] = folders[n]
        sd = get_side(self.model.data, 'left')
        sd['folders'] = renamed
        if str(sd.get('root', 'main')) == old:
            sd['root'] = new
        for n in renamed:
            t = renamed[n]
            if isinstance(t, dict):
                for slot in t:
                    row = t[slot]
                    if isinstance(row, dict) and row.get('folder') == old:
                        row['folder'] = new
        self.model_changed(rebuild=True, select=('folder', 'left', new))

    def on_make_root(self, event):
        key = self.cur
        if key is None or key[0] != 'folder':
            return
        sd = get_side(self.model.data, 'left', create=True)
        sd['root'] = key[2]
        self.model_changed(rebuild=True, select=key)

    # ---- 変更のあとの片づけ ----
    def model_changed(self, rebuild=False, select=None, reload_form=False):
        self.frame.mark_dirty()
        if rebuild:
            self.rebuild_tree(select if select is not None else self.cur)
            return
        if self.cur is not None and self.cur[0] == 'slot' and self.cur_item is not None and self.cur in self.node_of:
            node = self.node_of[self.cur]
            text = self._item_text(self.cur[3], self.cur_item)
            try:
                if self.tree.GetItemText(node) != text:     # 変わったときだけ。その行だけ書き換える
                    self.tree.SetItemText(node, text)
                    self.tree.RefreshRect(self.tree.GetClientRect())
            except Exception:
                pass
        if reload_form:
            self.loading = True
            try:
                self.load_slot_form()
            finally:
                self.loading = False
            self.form.Layout()
            self.form.FitInside()
        self.refresh_all_views()

    def refresh_all_views(self):
        self.refresh_preview()
        self.refresh_validation()

    def refresh_preview(self):
        """左右 2 つの見本を作り直す。左 = 今の階層 (右を選んでいる間は最後に見た左の階層。無ければルート)。"""
        key = self.cur
        data = self.model.data
        root = panel_root_name(data)
        if key is not None:
            side, fname = self._context()
            if side == 'left':
                self.left_fname = fname
        folders = get_folders(data)
        if self.left_fname is None or not folders or self.left_fname not in folders:
            self.left_fname = root
        lname = self.left_fname
        hl_l = hl_r = None
        if key is not None and key[0] == 'slot':
            try:
                idx = int(key[3]) - 1
            except Exception:
                idx = None
            if idx is not None and idx >= 0:
                if key[1] == 'left' and key[2] == lname:
                    hl_l = idx
                elif key[1] == 'right':
                    hl_r = idx
        self.preview_l.set_level(level_entries(data, 'left', lname, True), T('gui.panels.preview.left') + lname, hl_l)
        self.preview_r.set_level(level_entries(data, 'right', 'items', True), T('gui.panels.preview.right'), hl_r)

    def refresh_validation(self):
        problems = validate_panels(self.model.data)
        if self.last_problems is not None and self.last_problems == problems:
            return                      # 変わっていなければ作り直さない (ちらつきと黒い行を避ける)
        self.last_problems = [tuple(p) for p in problems]
        bg = self.val.GetBackgroundColour()
        self.val.Freeze()
        try:
            self._fill_validation(problems, bg)
        finally:
            self.val.Thaw()

    def _fill_validation(self, problems, bg):
        self.val.DeleteAllItems()
        label = {'error': T('gui.level.error'), 'warn': T('gui.level.warn'), 'info': T('gui.level.info')}
        colour = {'error': RED, 'warn': ORANGE, 'info': GRAY}
        if not problems:
            problems = [('info', '', T('gui.panels.no_warnings'))]
        for i, (lv, where, msg) in enumerate(problems):
            self.val.InsertItem(i, label.get(lv, lv))
            self.val.SetItem(i, 1, where)
            self.val.SetItem(i, 2, msg)
            self.val.SetItemTextColour(i, wx.Colour(*colour.get(lv, GRAY)))
            try:                        # 文字色だけ決めると行の背景が黒くなる環境があるので、背景も明示する
                self.val.SetItemBackgroundColour(i, bg)
            except Exception:
                pass


# ==============================================================================
# 窓
# ==============================================================================
def _count_windows(w):
    """(0.1.27) w の下の子の窓 (部品) の数 (w 自身は数えない)。切り分け用。"""
    n = 0
    for c in w.GetChildren():
        n += 1 + _count_windows(c)
    return n


class MainFrame(wx.Frame):
    def __init__(self, first_profile=None, log_path=None, status_path=None, cmd_path=None, alive_path=None):
        wx.Frame.__init__(self, None, title=T('gui.title', version=VC_GUI_VERSION), size=WINDOW_SIZE)
        self.status_path = status_path or STATUS_PATH
        self.cmd_path = cmd_path or CMD_PATH
        self.alive_path = alive_path or ALIVE_PATH
        self.cockpit_status = None      # 最後に読んだ状態 (止まっていれば None)
        self.model = ProfileModel()
        self.profile_paths = []
        self._move_n = 0
        self._move_t0 = 0.0
        self._tick_n = 0
        self._settings_stale = False    # 0.1.27 (G6): 設定のタブが見えていない間にコクピットの値が変わった
        load_pad_font()                 # 印の字体を先に登録する (読めなくても落とさない)
        self.CreateStatusBar()
        self.SetMinSize((900, 600))

        root = wx.Panel(self)
        # コクピットの状態の帯 (どのタブでも出す)
        self.head_st = _bold(wx.StaticText(root, label=cockpit_summary(None)))
        # プロファイルの選び (0.1.5: どのタブでも出す。選ぶと VR 内のプロファイルも切り替える (SWITCH_COCKPIT_ON_CHOOSE))
        self.bar = wx.Panel(root)
        bh = wx.BoxSizer(wx.HORIZONTAL)
        bh.Add(wx.StaticText(self.bar, label=T('gui.main.profile')), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.ch_profile = wx.Choice(self.bar, size=(240, -1))
        bh.Add(self.ch_profile, 0, wx.RIGHT, 6)
        self.btn_reload = wx.Button(self.bar, label=T('gui.main.revert'))
        self.btn_save = wx.Button(self.bar, label=T('gui.main.save'))
        self.btn_saveas = wx.Button(self.bar, label=T('gui.main.save_as'))
        for b in (self.btn_reload, self.btn_save, self.btn_saveas):
            bh.Add(b, 0, wx.RIGHT, 6)
        self.dirty_st = _bold(wx.StaticText(self.bar, label=''))
        bh.Add(self.dirty_st, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        self.bar.SetSizer(bh)

        self.nb = wx.Notebook(root)
        self.cockpit_tab = CockpitTab(self.nb, self)
        self.log_tab = LogTab(self.nb, self, log_path)
        self.config_tab = ConfigTab(self.nb, self)
        self.settings_tab = None
        if SETTINGS_TAB_STYLE == 'grid' and wxpg is not None:          # 0.1.27: 表の形 (窓を動かす重さ、Muse #173)
            try:
                self.settings_tab = SettingsGridTab(self.nb, self)
            except Exception as e:                                  # 表が作れなくても窓は開く (前の行の形に戻す)
                print('[VC-GUI] 設定のタブの表が作れないので、行の形にします: {}'.format(e))
                self.settings_tab = None
        if self.settings_tab is None:
            self.settings_tab = SettingsTab(self.nb, self)
        self.button_tab = ButtonTab(self.nb, self)
        self.panel_tab = PanelTab(self.nb, self)
        self.nb.AddPage(self.cockpit_tab, T('gui.tab.cockpit'))     # 0.1.21: 言語ファイルから
        self.nb.AddPage(self.log_tab, T('gui.tab.log'))
        self.nb.AddPage(self.config_tab, T('gui.tab.config'))
        self.nb.AddPage(self.settings_tab, T('gui.tab.profile'))
        self.nb.AddPage(self.button_tab, T('gui.tab.buttons'))
        self.nb.AddPage(self.panel_tab, T('gui.tab.panels'))

        v = wx.BoxSizer(wx.VERTICAL)
        v.Add(self.head_st, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
        v.Add(self.bar, 0, wx.ALL, 6)
        v.Add(self.nb, 1, wx.EXPAND)
        root.SetSizer(v)

        self.ch_profile.Bind(wx.EVT_CHOICE, self.on_choose_profile)
        self.btn_reload.Bind(wx.EVT_BUTTON, self.on_reload)
        self.btn_save.Bind(wx.EVT_BUTTON, self.on_save)
        self.btn_saveas.Bind(wx.EVT_BUTTON, self.on_save_as)
        self.nb.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self.on_page)
        self.Bind(wx.EVT_CLOSE, self.on_close)

        if not first_profile:                       # 0.1.5: 動いているコクピットのプロファイルから始める
            try:
                st0 = read_cockpit_status(self.status_path)
                if st0 and st0.get('profile_file'):
                    first_profile = os.path.basename(str(st0['profile_file']))
            except Exception:
                pass
        self.fill_profile_choice(select_name=first_profile or DEFAULT_PROFILE_FILE)
        self.load_selected(ask=False)
        root.Layout()

        # 1 秒ごとに、生存の印を書き、本体の状態を読む
        self.tick_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.on_tick, self.tick_timer)
        self.on_tick(None)
        self.tick_timer.Start(TICK_MS)
        # 0.1.23 (本人 12-08: 窓を動かすと慣性がついたように重い): 窓を動かしている間はログの読み込みと状態の読み込みを休む
        # (どちらも主スレッドで動くので、動かす処理を待たせていた)。動かし終えたら追いつく。
        self.moving = False
        try:
            self.Bind(wx.EVT_MOVE_START, self.on_move_start)
            self.Bind(wx.EVT_MOVE_END, self.on_move_end)
        except Exception:
            pass
        # 0.1.27 (Muse #173/002): 動かしている間の 1 ステップごとの EVT_MOVE には、ふだん Python の処理をつながない
        # (1000Hz のマウスでは最大 1000 回/秒。1 回ごとの呼び出しの代金が積み重なって、窓が遅れてついてくる)。
        # 始めと終わり (MOVE_START / END) だけ見る。数えるのは MOVE_COUNT_DEBUG のときだけ。
        if MOVE_COUNT_DEBUG:
            self.Bind(wx.EVT_MOVE, self.on_move_count)
        self.Bind(wx.EVT_ICONIZE, self.on_iconize)

    # ---- 共通 ----
    def set_status(self, text):
        try:
            self.SetStatusText(text)
        except Exception:
            pass

    def mark_dirty(self):
        self.model.dirty = True
        self.update_dirty_label()

    def update_dirty_label(self):
        self.dirty_st.SetLabel(T('gui.main.unsaved') if self.model.dirty else '')
        self.bar.Layout()

    def on_move_start(self, event):
        self.moving = True
        self._move_n = 0
        self._move_t0 = time.time()
        event.Skip()

    def on_move_end(self, event):
        self.moving = False
        if MOVE_COUNT_DEBUG:
            try:
                dt = max(0.001, time.time() - self._move_t0)
                self.log_tab.add_note(T('gui.main.move_count').format(self._move_n, dt, self._move_n / dt))
                if not getattr(self, '_parts_noted', False):      # 1 回だけ: タブごとの部品 (子の窓) の数 (12-10: 数に比例して重い)
                    self._parts_noted = True
                    parts = ['{} {}'.format(self.nb.GetPageText(i), _count_windows(self.nb.GetPage(i))) for i in range(self.nb.GetPageCount())]
                    self.log_tab.add_note(T('gui.main.parts_count').format(_count_windows(self), ', '.join(parts)))
            except Exception:
                pass
        event.Skip()

    def on_move_count(self, event):
        self._move_n = getattr(self, '_move_n', 0) + 1     # MOVE_COUNT_DEBUG のときだけ (切り分け用)
        event.Skip()

    def is_moving(self):
        """(0.1.27) 窓を動かしている最中か (EVT_MOVE_START から EVT_MOVE_END まで)。"""
        return bool(getattr(self, 'moving', False))

    def page_visible(self, page):
        """(0.1.27) そのタブが今見えているか (最小化していない、かつ前に出ているタブ)。
        見えていない間は、読むだけ読んで画面に出すのは見えたときに 1 回 (本人 12-08 の依頼、作業所の GUI_見ていないときの描画.md)。"""
        try:
            if self.IsIconized():
                return False
            return self.nb.GetCurrentPage() is page
        except Exception:
            return True

    def on_iconize(self, event):
        try:
            if not event.IsIconized():
                self.on_tick(None)              # 戻ったら、間引いていた状態の読みをすぐに 1 回
                self._show_page(self.nb.GetCurrentPage())
        except Exception as e:
            self.set_status(T('gui.main.status_failed').format(e))
        event.Skip()

    def _show_page(self, page):
        """(0.1.27) タブが見えるようになったとき: 見えていない間に溜めた分を出す。"""
        if page is self.log_tab:
            self.log_tab.on_visible()
        elif page is self.settings_tab and self._settings_stale:
            self._settings_stale = False
            self.settings_tab.on_model_loaded()

    def on_tick(self, event):
        """1 秒ごと: 生存の印を書く → 状態を読んで帯とコクピットのタブに出す。"""
        if not write_alive(self.alive_path):
            self.set_status(T('gui.main.alive_failed').format(self.alive_path))
        try:
            if self.is_moving():
                return                          # 0.1.23: 窓を動かしている間は生存の印だけ
            self._tick_n += 1
            if event is not None and self.IsIconized() and self._tick_n % max(1, int(ICONIC_READ_EVERY)) != 0:
                return                          # 0.1.27 (G3): 最小化中は読む回数を落とす (生存の印は上で毎回書いた)
            st = read_cockpit_status(self.status_path)
            self.cockpit_status = st
            text = cockpit_summary(st)
            if self.head_st.GetLabel() != text:
                self.head_st.SetLabel(text)
                self.head_st.SetForegroundColour(wx.Colour(*(GREEN if st else GRAY)))
                self.head_st.GetParent().Layout()
            self.cockpit_tab.update_status(st)
            self.follow_cockpit_profile(st)
            self.poll_cockpit_overrides()       # 0.1.12
        except Exception as e:
            self.set_status(T('gui.main.status_failed').format(e))

    def follow_cockpit_profile(self, st):
        """0.1.5: コクピットの中 (VR のコンフィグや N キー) でプロファイルが替わったら、上の欄も合わせる。
        保存していない変更があるときは替えず、状態バーとログのタブに知らせるだけ。"""
        cur = os.path.basename(str(st.get('profile_file'))) if st and st.get('profile_file') else None
        last = getattr(self, '_cockpit_profile_seen', None)
        self._cockpit_profile_seen = cur
        if cur is None or cur == last or last is None:
            return                          # 止まっている / 変わっていない / 最初の 1 回 (起動時は __init__ で合わせた)
        if self.model.path and same_profile_file(self.model.path, cur):
            return
        if self.model.dirty:
            msg = T('gui.main.cockpit_profile_changed_kept').format(cur)
            self.set_status(msg)
            self.log_tab.add_note(msg)
            return
        names = list_profile_files()
        if cur not in names:
            return
        self.model.path = None              # fill_profile_choice が今のファイルを優先しないように
        self.fill_profile_choice(select_name=cur)
        self.load_selected(ask=False)
        msg = T('gui.main.cockpit_profile_followed').format(cur)
        self.set_status(msg)
        self.log_tab.add_note(msg)

    def send_setting_live(self, key, value, remove):
        """0.1.12: 窓で変えた設定 1 つを、すぐにコクピットへ送る (コクピットの今のプロファイルを開いているときだけ)。
        コクピットはその場で使うだけで、保存はしない (保存はこの窓の保存ボタン)。"""
        try:
            st = self.cockpit_status
            if st is None or not self.model.path or not same_profile_file(self.model.path, st.get('profile_file')):
                return
            ok, msg = send_cockpit_cmd(self.cmd_path, {'cmd': 'setting', 'file': os.path.basename(self.model.path),
                                                       'key': key, 'value': value, 'remove': bool(remove)})
            if ok:
                self.set_status(T('gui.main.sent_live').format(key if remove else '{} = {}'.format(key, json.dumps(value, ensure_ascii=False))))   # 0.1.29: 値も出す (Muse #176)
            else:
                self.set_status(msg)
        except Exception as e:
            self.set_status(T('gui.main.send_failed').format(e))

    def poll_cockpit_overrides(self):
        """0.1.12: コクピットのコンフィグのメニューで変えた値 (users/) を、その場で表に出す。"""
        try:
            changed = self.model.poll_overrides()
        except Exception as e:
            self.set_status(T('gui.main.users_read_failed').format(e))
            return
        if not changed:
            return
        if self.page_visible(self.settings_tab):
            self._settings_stale = False        # 見えているので今作り直す (戻ったときに 2 回作らない)
            self.settings_tab.on_model_loaded()
        else:
            self._settings_stale = True         # 0.1.27 (G6, Muse #171): 表の作り直しは、設定のタブが見えたときに 1 回
        self.mark_dirty()
        msg = T('gui.main.cockpit_settings_shown').format(', '.join(sorted(changed)))
        self.set_status(msg)
        self.log_tab.add_note(msg)

    def send_cmd(self, obj):
        """コクピットへ命令を 1 行足す。結果を状態バーに出す。"""
        ok, msg = send_cockpit_cmd(self.cmd_path, obj)
        self.set_status(msg)
        return ok

    def auto_reload_if_current(self, path):
        """保存したファイルがコクピットの今のプロファイルなら、profile_reload を送る。"""
        try:
            st = self.cockpit_status
            if st is None or not same_profile_file(path, st.get('profile_file')):
                return
            if self.send_cmd({'cmd': 'profile_reload'}):
                msg = T('gui.main.saved_reload_sent').format(os.path.basename(path))
                self.set_status(msg)
                self.log_tab.add_note(msg)
        except Exception as e:
            self.set_status(T('gui.main.auto_reload_failed').format(e))

    def on_page(self, event):
        page = self.nb.GetCurrentPage()      # 0.1.5: プロファイルの欄はどのタブでも出したまま
        try:
            self._show_page(page)               # 0.1.27: 見えていない間に溜めた分 (ログ・設定の表)
        except Exception as e:
            self.set_status(T('gui.main.status_failed').format(e))
        if page is self.button_tab:
            try:
                self.button_tab.refresh()       # プロファイルのタブで settings を変えたあとに合わせる
            except Exception as e:
                self.set_status(T('gui.main.buttons_rebuild_failed').format(e))
        if page is self.panel_tab:
            try:
                self.panel_tab.on_shown()
            except Exception as e:
                self.set_status(T('gui.main.preview_failed').format(e))
        event.Skip()

    # ---- プロファイルの選び ----
    def fill_profile_choice(self, select_name=None):
        names = list_profile_files()
        self.profile_paths = [os.path.join(PROFILE_DIR, n) for n in names]
        labels = list(names)
        if self.model.path and os.path.abspath(os.path.dirname(self.model.path)) != os.path.abspath(PROFILE_DIR):
            self.profile_paths.append(self.model.path)
            labels.append(self.model.path)
        self.ch_profile.Clear()
        for t in labels:
            self.ch_profile.Append(t)
        want = None
        if self.model.path and self.model.path in self.profile_paths:
            want = self.profile_paths.index(self.model.path)
        elif select_name and select_name in names:
            want = names.index(select_name)
        elif names:
            want = 0
        if want is not None:
            self.ch_profile.SetSelection(want)
        else:
            self.set_status(T('gui.main.no_profiles').format(PROFILE_DIR))

    def confirm_discard(self):
        if not self.model.dirty:
            return True
        return wx.MessageBox(T('gui.main.discard'), T('gui.confirm'), wx.YES_NO | wx.ICON_QUESTION) == wx.YES

    def load_selected(self, ask=True):
        i = self.ch_profile.GetSelection()
        if i == wx.NOT_FOUND or i >= len(self.profile_paths):
            self.model.path = None
            self.model.data = collections.OrderedDict()
            self.model.dirty = False
            self.after_model_load()
            return
        ok, msg = self.model.load(self.profile_paths[i])
        self.set_status(msg)
        self.after_model_load()

    def after_model_load(self):
        self.update_dirty_label()
        self._settings_stale = False
        self.settings_tab.on_model_loaded()
        self.button_tab.on_model_loaded()
        self.panel_tab.on_model_loaded()

    def on_choose_profile(self, event):
        if not self.confirm_discard():
            if self.model.path in self.profile_paths:
                self.ch_profile.SetSelection(self.profile_paths.index(self.model.path))
            return
        self.load_selected()
        self.switch_cockpit_to_model()

    def switch_cockpit_to_model(self):
        """0.1.5: 開いたプロファイルを、動いているコクピット (VR 内) でも使う (profiles フォルダのファイルのときだけ)。"""
        if not SWITCH_COCKPIT_ON_CHOOSE or not self.model.path:
            return
        st = self.cockpit_status
        if st is None:
            return
        if os.path.normcase(os.path.abspath(os.path.dirname(self.model.path))) != os.path.normcase(os.path.abspath(PROFILE_DIR)):
            return
        if same_profile_file(self.model.path, st.get('profile_file')):
            return
        name = os.path.basename(self.model.path)
        if self.send_cmd({'cmd': 'profile_load', 'file': name}):
            msg = T('gui.main.cockpit_switched').format(name)
            self.set_status(msg)
            self.log_tab.add_note(msg)

    def on_reload(self, event):
        if not self.confirm_discard():
            return
        self.fill_profile_choice()
        self.load_selected()

    def on_save(self, event):
        if not self.model.path:
            self.on_save_as(event)
            return
        ok, msg = self.model.save()
        self.set_status(msg)
        self.update_dirty_label()
        if ok:
            self.auto_reload_if_current(self.model.path)

    def on_save_as(self, event):
        dlg = wx.FileDialog(self, T('gui.main.save_as'), defaultDir=PROFILE_DIR, defaultFile=os.path.basename(self.model.path or 'new_profile.json'),
                            wildcard=T('gui.main.profile_filter'), style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            path = dlg.GetPath()
        finally:
            dlg.Destroy()
        st = self.cockpit_status
        was_running = st is not None and bool(self.model.path) and same_profile_file(self.model.path, st.get('profile_file'))
        ok, msg = self.model.save(path)
        self.set_status(msg)
        if ok:
            self.fill_profile_choice()
            if was_running and not same_profile_file(path, st.get('profile_file')) and same_profile_file(path, os.path.basename(path)):
                # 0.1.22 (本人 12-08 実機): 別名で保存したのに、コクピットは前の名前のまま → この窓がコクピットに合わせて
                # 前のプロファイルへ戻ることがあった。コクピットが前の名前を動かしていたなら、新しい名前を読み込ませる。
                name = os.path.basename(path)
                self._cockpit_profile_seen = name
                if self.send_cmd({'cmd': 'profile_load', 'file': name}):
                    msg2 = T('gui.main.cockpit_switched').format(name)
                    self.set_status(msg2)
                    self.log_tab.add_note(msg2)
            else:
                self.auto_reload_if_current(self.model.path)
        self.update_dirty_label()

    def on_close(self, event):
        if self.model.dirty and event.CanVeto():
            if wx.MessageBox(T('gui.main.discard_close'), T('gui.confirm'), wx.YES_NO | wx.ICON_QUESTION) != wx.YES:
                event.Veto()
                return
        try:
            if event.CanVeto():
                # 窓を閉じる前に、コクピットが動いていれば 3 択で聞く (今の状態を読み直して決める)
                if read_cockpit_status(self.status_path) is not None:
                    choice = ask_close_choice(self)
                    if choice == 'cancel':
                        event.Veto()
                        return
                    if choice == 'quit':
                        self.send_cmd({'cmd': 'quit'})
        except Exception as e:
            self.set_status(T('gui.main.close_check_failed').format(e))
        try:
            self.tick_timer.Stop()
        except Exception:
            pass
        self.save_window_state()
        self.log_tab.stop()
        clear_alive(self.alive_path)
        event.Skip()

    def save_window_state(self):
        """0.1.29 (本人 12-11): 窓の大きさ・位置 (最大化か) と、プロファイルのタブの下の欄の高さを users/vc_user.json に覚える。"""
        try:
            maxed = self.IsMaximized()
            if not maxed and not self.IsIconized():
                x, y = self.GetPosition()
                w, h = self.GetSize()
                vc_lang.save_user_setting('ui.window', [int(x), int(y), int(w), int(h), False])
            elif maxed:
                old = vc_lang.user_setting('ui.window')
                if isinstance(old, list) and len(old) == 5:
                    vc_lang.save_user_setting('ui.window', old[:4] + [True])
            sp = getattr(self.settings_tab, 'split', None)
            if sp is not None and sp.IsSplit():
                vc_lang.save_user_setting('ui.profile_lower_h', int(sp.GetSize()[1] - sp.GetSashPosition()))
        except Exception as e:
            print('[VC-GUI] 窓の大きさを覚えられません: {!r}'.format(e))

    def restore_window_state(self):
        """0.1.29: 前に閉じたときの窓の大きさと位置に戻す。その位置がどの画面にも入らなければ (画面を外した等) 大きさだけ使う。"""
        try:
            st = vc_lang.user_setting('ui.window')
            if not (isinstance(st, list) and len(st) == 5 and all(isinstance(n, int) for n in st[:4])):
                return
            x, y, w, h = st[:4]
            mw, mh = self.GetMinSize()
            self.SetSize((max(w, mw), max(h, mh)))
            if wx.Display.GetFromPoint(wx.Point(x + 60, y + 20)) != wx.NOT_FOUND:
                self.SetPosition((x, y))
            else:
                self.Centre()
            if st[4] is True:
                self.Maximize(True)
        except Exception as e:
            print('[VC-GUI] 窓の大きさを戻せません: {!r}'.format(e))


def parse_args(argv):
    """コマンドラインを読む。返り値 = argparse の Namespace (profile, log, status, cmd, alive)。知らない引数は無視する。"""
    import argparse
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('--profile', default=None)
    ap.add_argument('--log', default=None)
    ap.add_argument('--status', default=STATUS_PATH)
    ap.add_argument('--cmd', default=CMD_PATH)
    ap.add_argument('--alive', default=ALIVE_PATH)
    ap.add_argument('profile_pos', nargs='?', default=None)     # 古い書き方: ファイル名だけ
    try:
        ns, _unknown = ap.parse_known_args(list(argv[1:]))
    except SystemExit:
        ns = ap.parse_args([])      # 引数が壊れていたときは既定で起動する
    if ns.profile is None:
        ns.profile = ns.profile_pos
    return ns


def _write_crash(path):
    """0.1.19: 起動中に落ちたら、その内容をファイルに残す (pythonw.exe で開くと、エラーがどこにも出ないので)。"""
    import traceback
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' VC コンソール ' + VC_GUI_VERSION + '\n')
            f.write(traceback.format_exc())
    except Exception:
        pass


CRASH_PATH = os.path.join(PACKAGE_DIR, 'media', 'vc_gui_crash.txt')   # 0.1.19: 起動で落ちたときの記録


def run(argv=None):
    try:
        _run(argv)
    except Exception:
        _write_crash(CRASH_PATH)
        raise


def _run(argv=None):
    argv = sys.argv if argv is None else argv
    args = parse_args(argv)
    app = wx.App(False)
    checker = None
    try:
        checker = wx.SingleInstanceChecker('VCConsole-{}'.format(os.environ.get('USERNAME') or os.environ.get('USER') or 'user'))
        if checker.IsAnotherRunning():
            return      # もう動いている。何も言わずに終わる
    except Exception:
        checker = None  # 調べられないときは、そのまま起動する
    frame = MainFrame(first_profile=args.profile, log_path=args.log, status_path=args.status,
                      cmd_path=args.cmd, alive_path=args.alive)
    frame.restore_window_state()           # 0.1.29: 前に閉じたときの大きさと位置
    frame.Show(True)
    app.MainLoop()
    del checker


if __name__ == '__main__':
    # python vc_gui.py で起動したときも steam_vr_wheel を読めるように、親フォルダを探す道に足す
    _parent = os.path.dirname(PACKAGE_DIR)
    if _parent not in sys.path:
        sys.path.insert(0, _parent)
    run()
