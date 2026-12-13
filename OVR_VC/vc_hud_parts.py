# -*- coding: utf-8 -*-
"""
OVR_VC/vc_hud_parts.py ― HUD の下回り (GL と OpenVR を使わない部分)。本体は vc_hud.py。

(0.1.75) _joystick.py から動かした (中身は変えていない)。中身の順番 (上のものが下のものを読まない。関数の中で呼ぶだけのものは例外):
  1. 通知の段の定義 (hud_row_* / hud_text_* / hud_build_notice_rows)  ← 段を足すときに書き換える所。"# [CONFIG] 通知の段" で探す
  2. 絵の小道具 (画像の読み込み・にじみ・合成・イージング)
  3. 文字 (HudFonts)
  4. 素材の読み込みと 2D の配置 (HudAssets / HudLayout)
"""
import math
import os
import re
import time

from PIL import Image, ImageDraw, ImageFont

from OVR_VC import vc_config as C
from OVR_VC.vc_version import APP_NAME, APP_VERSION, APP_BASE_VERSION, app_version_short
from OVR_VC.vc_lang import T
from OVR_VC import vc_settings


# ==============================================================================
# [CONFIG] 通知の段 ― 利用者が段を足す・直す所 (この見出しから「1. 通知の段の定義」が始まる)
# ==============================================================================
# 段の書き方の見本 (最小): 段は dict 1 つ。'on' の信号が ON の間だけ出る。書き間違えるとこのファイル全体が読めなくなるので、1 つ足すごとに起動して確かめる。
#   def hud_row_hello():
#       return {'id': 'hello', 'on': ['sig:always'], 'parts': [{'text': 'HELLO'}]}
#   できたら hud_build_notice_rows() の一覧 (下) に hud_row_hello() を足す。詳しいキーは次の「通知の段の定義」の説明を見る。



# 通知の段の定義 ―― 段は1つずつ「段を作る関数」(hud_row_...) で作り、HUD_NOTICE_ROWS に並べた順に上から出す。
#   中身を書き換えるときはその関数だけ直す。並び替えは HUD_NOTICE_ROWS の中の順番を入れ替えるだけ。
#   新しい段を作るときは、下の関数をまねて hud_row_なにか() を作り、HUD_NOTICE_ROWS に足す。
#
# 段 (dict) に書けるキー:
#   'id'          名前 (自由。段ごとに別の名前にする)
#   'on'          この段を出す条件。下の「信号」の名前のリスト (どれか1つでも ON なら出る)
#   'hold_sec'    条件が消えたあとも残す秒数。0 = 押している間だけ。既定 0
#   'color'       通常の色 (文字・recolor画像用)。既定は緑 HUD_COLOR_GREEN
#   'color_rules' 色を変える条件。[{'when': [信号...], 'color': 色}, ...] 上から順に最初に合ったものを使う
#   'panel'       この段に半透明の薄板を付けるか。既定 True (HUD_PANEL_ENABLED が True のとき)
#   'height'      この段だけ高さ [px] を変える (既定 HUD_NOTICE_ROW_HEIGHT_PX)
#   'space_after_px' この段の下に足す空き [px] (段のすき間とは別)。既定 0
#   'parts'       段の中身。左から順に並べる部品のリスト (間は HUD_NOTICE_PART_GAP_PX)。部品に書けるキー:
#       'image'      画像ファイル名 (media/hotas_sacc/ か media/)。'recolor': True で 'color' の色に塗る
#       'text'       文字。{btn:名前} は仮想ボタン記号 (HUD_BUTTON_GLYPHS)。'font' 'size' 'btn_scale' も使える
#       'text_fn'    文字を毎回作る関数 (下の hud_text_... のようなもの)。値の辞書を受け取り、文字列を返す
#       'reserve'    この文字列が入るだけの幅を最初から取っておく (例 '100%')。数字が変わっても幅が増減しない
#       'align'      'reserve' の幅の中での寄せ方: 'right' (既定) / 'left' / 'center'
#       'box'        True で部品全体を □ の枠で囲む (SACC の LIMIT のような表示)
#       'on'         (0.1.42) 信号の名前のリスト。どれかが ON の間だけこの部品を見せる (OFF の間も場所は空けておく。
#                    薄板は見えている部品の幅だけ)。書かなければいつも見せる。段の 'on' には部品の信号も入れておくこと
#   ('parts' を書かずに 'image' や 'text' 'box' を段に直接書くと、部品1つの段になる)
#
# 信号の名前 ('on' や 'color_rules' に書く):
#   'sig:always'           いつも ON
#   'sig:font_test'        HUD_FONT_TEST が True の間 ON (確認用に段を出しておく)
#   'sig:cruise'           クルーズ中 (0.1.42 DriveAssist。0.1.41 までは予約)
#   'sig:mnvr'             (0.1.42) パネルの項目で "hud": "mnvr" のボタンを押している間 (+ HUD_MNVR_HOLD_SEC)
#   'sig:brake'            (0.1.42) ブレーキが効いている間 (+ HUD_BRAKE_HOLD_SEC)、または "hud": "brake" の項目のボタン
#   'vbtn:22'              vJoy の仮想ボタン 22 番が押されている (番号は自由。出力した vJoy ボタンを自動で見張る)
#   'sig:left_app_menu'    左コントローラーのアプリメニュー
#   'sig:pov_mode'         十字キーモード中
#   'sig:cece27'           set_cece27(True) で入る状態
#   'sig:throttle_over_limit' スロットルがリミッターの制限値(80%)を超えている
#   'sig:stick_grab'       右グリップでスティックをつかんでいる
#   'sig:throttle_grab'    左グリップでスロットルをつかんでいる
#   'sig:trigger_zone'     (0.1.26) どちらかのトリガーが戻り (TRIGGER_RELEASE) より引かれている (TRIGGER_HUD)
# 'text_fn' が受け取る値 (Joystick.update() が毎フレーム渡す):
#   'throttle' 0.0～1.0 / 'cruise_power' 0.0～1.0 (クルーズで保つ値。クルーズ中でなければスロットルの値) / 'cruise_center' True/False


def hud_text_cruise_power(v):
    """CRUISE の横に出す値。センタークルーズなら 'C'、それ以外は '55%' のような百分率。"""
    if v.get('cruise_center'):
        return 'C'
    p = v.get('cruise_power')
    if p is None:
        return '--%'
    return '{}%'.format(int(round(max(0.0, min(1.0, float(p))) * 100)))


HUD_IND_MODES = ('pulse', 'toggle')        # (0.1.61) 'pulse' = 押している間 + sec 秒 / 'toggle' = 押すたびに出す・消すを切り替える


def hud_indicator_defs(settings):
    """(0.1.61) 'hud.indicators' (無ければ HUD_INDICATORS) を読み、[{'key', 'label', 'buttons', 'mode', 'sec'}] にする。
    おかしい行は飛ばして警告の文を返す。返り値 = (一覧, 警告のリスト)。key = id か label を大文字にしたもの (パネルの "hud" と比べる)。"""
    raw = (settings or {}).get('hud.indicators', C.HUD_INDICATORS)
    out, warns = [], []
    if raw is None:
        return out, warns
    if not isinstance(raw, list):
        return out, [T('log.ind.not_list', t=type(raw).__name__)]
    for i, d in enumerate(raw):
        if not isinstance(d, dict):
            warns.append(T('log.ind.not_dict', n=i + 1))
            continue
        label = str(d.get('label') or '').replace('\\n', ' ').replace('\n', ' ').strip().upper()
        if not label:
            warns.append(T('log.ind.no_label', n=i + 1))
            continue
        btns = d.get('buttons', [])
        if isinstance(btns, int) and not isinstance(btns, bool):
            btns = [btns]
        if not isinstance(btns, list):
            btns = []
        btns = [b for b in btns if isinstance(b, int) and not isinstance(b, bool) and 1 <= b <= 128]
        mode = d.get('mode', 'pulse')
        if mode not in HUD_IND_MODES:
            warns.append(T('log.ind.mode', label=label, modes=' / '.join(HUD_IND_MODES), mode=mode))
            mode = 'pulse'
        try:
            sec = max(0.0, min(60.0, float(d.get('sec', C.HUD_IND_SEC))))
        except (TypeError, ValueError):
            sec = float(C.HUD_IND_SEC)
        key = str(d.get('id') or label).strip().upper()
        out.append({'key': key, 'label': label, 'buttons': btns, 'mode': mode, 'sec': sec})
    if len(out) > int(C.HUD_IND_SLOTS):
        warns.append(T('log.ind.too_many', n=int(C.HUD_IND_SLOTS), n1=int(C.HUD_IND_SLOTS) + 1))
    return out, warns


def hud_rows_indicators():
    """(0.1.61) 自分で決める通知の段 (ind1 〜)。枠付きの緑の文字。中身は values['ind'] (段ごとの文字)、出すかは 'sig:ind<番号>'。"""
    rows = []
    for k in range(int(C.HUD_IND_SLOTS)):
        rows.append({'id': 'ind{}'.format(k + 1), 'on': ['sig:ind{}'.format(k + 1)], 'panel_fit': True,
                     'parts': [{'text_fn': (lambda v, k=k: ((v.get('ind') or [])[k:k + 1] or [' '])[0] or ' '),
                                'box': True, 'reserve': C.HUD_IND_RESERVE, 'align': 'left'}]})
    return rows


def hud_row_bmark():
    """1段目: 特殊機動 (MNVR) とブレーキ (BRAKE) の印 (01 の 3.7: 別々にオンオフ、パネルから操作したときだけ出す)。
    (0.1.40) HUD_BMARK_TEXT に文字があれば、絵の代わりにその文字を出す (フォントに無い字は出ない。Hornet は英大文字と数字が安全)。
    (0.1.42) MNVR と BRAKE を 1 つの段の 2 つの部品にした。部品の 'on' で別々に出る (出ていない方の場所は空けておく)。
      'sig:mnvr'  パネルの項目で "hud": "mnvr" と書いた項目のボタンを押している間。左パネルが無いプロファイルでは
                  左のアプリメニュー (HUD_BMARK_APP_MENU_FALLBACK)。
      'sig:brake' ブレーキ (DriveAssist) が効いている間、または "hud": "brake" と書いた項目のボタンを押している間。
    消えるまでの残り時間 (HUD_MNVR_HOLD_SEC / HUD_BRAKE_HOLD_SEC) は Joystick.update() が信号に入れる (部品ごとに違うので、段の 'hold_sec' は 0)。
    HUD_BMARK_TEXT = None なら 0.1.39 までの絵 (Bmark.png) を 'sig:mnvr' の間だけ出す。"""
    row = {'id': 'B', 'on': ['sig:mnvr', 'sig:brake'], 'color': C.HUD_BMARK_COLOR,
           'space_after_px': C.HUD_NOTICE_ROW_HEIGHT_PX}      # SACC の BRAKE のように、下の段との間を1段分あける
    if not C.HUD_BMARK_TEXT:
        row['on'] = ['sig:mnvr']
        row['image'] = 'Bmark.png'
        return row
    words = {'mnvr': C.HUD_BMARK_TEXT, 'brake': C.HUD_BRAKE_TEXT}
    parts = []
    for key in C.HUD_BMARK_ORDER:
        if words.get(key):
            parts.append({'text': str(words[key]), 'box': bool(C.HUD_BMARK_BOX), 'on': ['sig:' + key]})
    if not parts:
        parts = [{'text': str(C.HUD_BMARK_TEXT), 'box': bool(C.HUD_BMARK_BOX), 'on': ['sig:mnvr']}]
    row['parts'] = parts
    return row


def hud_row_cruise():
    """クルーズ表示: 枠付き CRUISE + 枠なしの値 (幅は '100%' 分を確保して右寄せ)"""
    return {'id': 'cruise', 'on': ['sig:cruise', 'sig:font_test'],
            'parts': [{'text': 'CRUISE', 'box': True},
                      {'text_fn': hud_text_cruise_power, 'reserve': '100%', 'align': 'right'}]}


def _clock_tenths_on():
    """(0.1.94) 0.1 秒の桁を出すか。デバッグではなく利用者の設定 (HUD_CLOCK_TENTHS、既定は切)。"""
    return bool(C.HUD_CLOCK_TENTHS)


def font_test_visible():
    """(0.1.96) フォント確認の段を見せるか。段の場所は HUD_FONT_TEST で取る (窓の大きさを変えない)。見せるのは debug.enabled と HUD_DEBUG_ROWS が入のときだけ。
    sig:font_test の判定はここ 1 か所 (_joystick と vc_hud の両方から呼ぶ)。"""
    return bool(C.HUD_FONT_TEST) and vc_settings.debug_enabled() and bool(C.HUD_DEBUG_ROWS)


def hud_text_clock(v):
    """現在時刻 (HUD_CLOCK_FORMAT)。秒が変わったときだけ文字が変わるので、描き直しは 1 秒に 1 回増えるだけ。"""
    now = time.time()
    t = time.strftime(C.HUD_CLOCK_FORMAT, time.localtime(now))
    if _clock_tenths_on():
        t += '.{}'.format(int((now % 1.0) * 10.0) % 10)
    return t


def hud_row_clock():
    """現在時刻の段 (いつも出す)。幅は '00:00:00' 分で固定。"""
    return {'id': 'clock', 'on': ['sig:always'],
            'parts': [{'text_fn': hud_text_clock, 'reserve': '00:00:00.0' if _clock_tenths_on() else '00:00:00',
                       'align': 'left'}]}


def hud_rows_font_test():
    """フォント確認用の段 (HUD_FONT_TEST が True のときだけ出す)。"""
    on = ['sig:font_test']
    btn_h = int(round(C.HUD_NOTICE_ROW_HEIGHT_PX * 1.15))     # 記号は少し大きめ
    return [
        {'id': 'font_text', 'text': 'M 0.00  G 1.0', 'on': on},    # 枠なし文字 (今後使う予定)
        {'id': 'font_btn1', 'box': True, 'on': on, 'height': btn_h,
         'text': '{btn:A}{btn:B}{btn:X}{btn:Y}{btn:LB}{btn:RB}{btn:LT}{btn:RT}{btn:XBOX}{btn:MENU}{btn:VIEW}'},
        {'id': 'font_btn2', 'box': True, 'on': on, 'height': btn_h,
         'text': '{btn:DPAD}{btn:DPAD_UP}{btn:DPAD_RIGHT}{btn:DPAD_DOWN}{btn:DPAD_LEFT}'
                 '{btn:DPAD_UL}{btn:DPAD_UR}{btn:DPAD_DR}{btn:DPAD_DL}'},
        {'id': 'font_btn3', 'box': True, 'on': on, 'height': btn_h,
         'text': '{btn:STICK}{btn:STICK_UP}{btn:STICK_RIGHT}{btn:STICK_DOWN}{btn:STICK_LEFT}'
                 '{btn:STICK_UL}{btn:STICK_UR}{btn:STICK_DR}{btn:STICK_DL}{btn:LS}{btn:RS}',
         'color_rules': [{'when': ['sig:pov_mode'], 'color': C.HUD_COLOR_YELLOW}]},   # 十字キーモード中は黄色 (色ルールの確認)
    ]


_DPAD_DIR_NAMES = {5: 'N', 8: 'U', 9: 'UR', 6: 'R', 3: 'DR', 2: 'D', 1: 'DL', 4: 'L', 7: 'UL'}


def _dbg_f(v, fmt='{:+.2f}'):
    try:
        return fmt.format(float(v))
    except Exception:
        return '--'


def hud_text_dbg_ls(v):
    """左スティックの生の値 (rAxis[0])。R = 中心からの距離。"""
    d = v.get('dbg') or {}
    return 'LS X {} Y {} R {}'.format(_dbg_f(d.get('lx')), _dbg_f(d.get('ly')), _dbg_f(d.get('lr'), '{:.2f}'))


def hud_text_dbg_rs(v):
    """右スティックの生の値 (rAxis[0]。VirtualDPad に入る値)。A = 角度 (右 0、上 +90、左 180、下 -90)。"""
    d = v.get('dbg') or {}
    return 'RS X {} Y {} R {} A {}'.format(_dbg_f(d.get('rx')), _dbg_f(d.get('ry')), _dbg_f(d.get('rr'), '{:.2f}'),
                                          _dbg_f(d.get('ra'), '{:+04.0f}'))


def hud_text_dbg_avg(v):
    """VirtualDPad が判定に使う 3 回平均の距離と角度。E = いちばん近い区画の境目までの角度。"""
    d = v.get('dbg') or {}
    return 'AVG R {} A {} E {}'.format(_dbg_f(d.get('dist'), '{:.2f}'), _dbg_f(d.get('ang'), '{:+06.1f}'),
                                       _dbg_f(d.get('edge'), '{:04.1f}'))


def hud_text_dbg_dir(v):
    """判定結果。TH = 今使っているしきい値 (中立なら入る 0.60、方向中なら出る 0.45)。POV / BTN = 出力の方式。"""
    d = v.get('dbg') or {}
    di = d.get('dir', 5)
    return 'DIR {} {} TH {} {} {}'.format(di, _DPAD_DIR_NAMES.get(di, '-'), _dbg_f(d.get('th'), '{:.2f}'),
                                          d.get('mode', '-'), d.get('out', '-'))


def hud_text_dbg_chg(v):
    """方向が変わった回数 (中立を含む) と、今の方向になってからの時間 [ms]。"""
    d = v.get('dbg') or {}
    return 'CHG {:04d} MS {:05d}'.format(int(d.get('chg', 0)) % 10000, min(99999, int(d.get('ms', 0))))


def hud_rows_dpad_debug():
    """数値の段 (左寄せ、幅は最大の文字列で固定)。'sig:dpad_debug' の間だけ出す。"""
    on = ['sig:dpad_debug']
    return [
        {'id': 'dbg_ls', 'on': on, 'parts': [{'text_fn': hud_text_dbg_ls, 'reserve': 'LS X -0.00 Y -0.00 R 0.00', 'align': 'left'}]},
        {'id': 'dbg_rs', 'on': on, 'parts': [{'text_fn': hud_text_dbg_rs, 'reserve': 'RS X -0.00 Y -0.00 R 0.00 A -180', 'align': 'left'}]},
        {'id': 'dbg_avg', 'on': on, 'parts': [{'text_fn': hud_text_dbg_avg, 'reserve': 'AVG R 0.00 A -180.0 E 22.5', 'align': 'left'}]},
        {'id': 'dbg_dir', 'on': on, 'parts': [{'text_fn': hud_text_dbg_dir, 'reserve': 'DIR 5 UR TH 0.00 POV 31500', 'align': 'left'}]},
        {'id': 'dbg_chg', 'on': on, 'parts': [{'text_fn': hud_text_dbg_chg, 'reserve': 'CHG 0000 MS 00000', 'align': 'left'}]},
    ]


_TRG_ZONE_WORDS = {'none': '----', 'half': 'HALF', 'full': 'FULL'}


def hud_text_trigger(v):
    t = v.get('trg') or {}
    out = []
    for hand, mark in (('left', 'L'), ('right', 'R')):
        zone, fired = t.get(hand, ('none', None))
        out.append('{} {}{}'.format(mark, _TRG_ZONE_WORDS.get(zone, '----'), '+' if fired else ''))
    return ' '.join(out)


def hud_row_trigger():
    """(0.1.26) トリガーの区間の段。'sig:trigger_zone' (どちらかのトリガーが引かれている) の間だけ出す。"""
    return {'id': 'dbg_trg', 'on': ['sig:trigger_zone'], 'hold_sec': C.TRIGGER_HUD_HOLD_SEC,
            'parts': [{'text_fn': hud_text_trigger, 'reserve': 'L HALF+ R HALF+', 'align': 'left'}]}


def hud_text_panel(v):
    p = v.get('pnl') or {}
    return 'L {}   R {}'.format(p.get('L', '-'), p.get('R', '-'))


def hud_row_panel():
    """(0.1.31) パネルの段。'sig:panel' (プロファイルに panels がある) の間だけ出す。"""
    return {'id': 'dbg_pnl', 'on': ['sig:panel'],
            'parts': [{'text_fn': hud_text_panel, 'reserve': 'L main/cruise sel 8   R main sel 8', 'align': 'left'}]}


def hud_text_config(v):
    return v.get('cfg') or ''


def hud_row_config():
    """(0.1.43) コンフィグの段。出入りの操作の間は進み具合 (黄色)、コンフィグ中は今の項目と値。
    (0.1.60) クロスヘアの下に置く (HUD_PART_POS_DEG['cfg'])。文字は段の真ん中にそろえる。コンフィグ中は頭の 'CONFIG' を外して
    幅を詰めた (ユーザー 2026-12-03: 場所でコンフィグ中だと分かる)。項目を選んでいないときだけ 'CONFIG' を出す。"""
    return {'id': 'cfg', 'on': ['sig:config', 'sig:config_gesture'],
            'color_rules': [{'when': ['sig:config_gesture'], 'color': C.HUD_COLOR_YELLOW}],
            'parts': [{'text_fn': hud_text_config, 'reserve': 'BRAKE SMOOTH 0.00S', 'align': 'center'}]}


def hud_build_notice_rows():
    """(0.1.61) 通知の段の並び (上から)。起動時の設定 (apply_startup_settings) で文字や出す段が変わったら作り直す。"""
    return [
        hud_row_bmark(),
        hud_row_cruise(),
    ] + hud_rows_indicators() + [          # 0.1.61: 自分で決める通知の段 (CRUISE のすぐ下)
        hud_row_config(),
    ] + ([hud_row_clock()] if C.HUD_CLOCK_ENABLED else []) + ([hud_row_trigger()] if C.TRIGGER_HUD else []) + ([hud_row_panel()] if C.PANEL_HUD else []) + hud_rows_dpad_debug() + (hud_rows_font_test() if C.HUD_FONT_TEST else [])   # 数値の段をアイコンの段より上に (DPAD2)



# HUD 1枚板方式 ― 構成
#   HudAssets       素材(画像・フォント)の読込
#   HudLayout       2Dレイアウト専用。部品の大きさと位置[px]だけを決める (奥行きもOpenVRも知らない)
#   HudDepth        奥行き(視差)専用。HUD全体で1つの距離と頭の位置から「オーバーレイを置く位置と幅」だけを返す (画像は触らない)
#   HudNoticeBoard  システム通知インジゲータ専用。段の構造・仮想ボタン番号のトリガー・色ルール (描画を知らない)
#   HudPlateOverlay 上の4つを使って1枚の動的テクスチャに描き、SteamVRへ送る (GL/OpenVRはここだけ)
# 設定は上の [CONFIG] ブロック。Python 3.5 で動く書き方 (f文字列などを使わない) にしてある。
# ==============================================================================
class _Bag(object):
    """属性を自由に持たせるだけの入れ物"""
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _hud_media_dirs():
    this_dir = os.path.abspath(os.path.dirname(__file__))
    return [os.path.join(this_dir, 'media', 'hotas_sacc'), os.path.join(this_dir, 'media')]


def hud_load_image(filename, crop=True, quiet=False):
    """media/hotas_sacc/ → media/ の順に探して読む。crop=True は透明な余白を切り詰める。"""
    for d in _hud_media_dirs():
        path = os.path.join(d, filename)
        if os.path.exists(path):
            try:
                img = Image.open(path).convert('RGBA')
                if crop:
                    bbox = img.getchannel('A').getbbox()
                    if bbox is not None:
                        img = img.crop(bbox)
                return img
            except Exception as e:
                print(T('log.hudparts.hudwarning.01', filename=filename, e=e))
                return None
    if not quiet:
        print(T('log.hudparts.hudwarning.02', filename=filename))
    return None


def _hud_scaled(img, mult):
    if img is None or abs(mult - 1.0) < 1e-6:
        return img
    w = max(1, int(round(img.width * mult)))
    h = max(1, int(round(img.height * mult)))
    return img.resize((w, h), Image.LANCZOS)


def _hud_main_color(img):
    """画像の見えている部分の平均色 (にじみの色に使う)。"""
    from PIL import ImageStat
    a = img.getchannel('A')
    if a.getbbox() is None:
        return (0, 255, 42)
    st = ImageStat.Stat(img.convert('RGB'), mask=a.point(lambda v: 255 if v > 64 else 0))
    if not st.count or st.count[0] == 0:
        return (0, 255, 42)
    return tuple(int(round(v)) for v in st.mean[:3])


def hud_ss():
    """内部の絵の細かさの倍率 (HUD_RENDER_SCALE)。px で書いた設定はこれを掛けて使う。"""
    return max(0.5, min(4.0, float(C.HUD_RENDER_SCALE)))


def hud_glow_pad():
    """にじみで絵が広がる幅 [px]。"""
    r = max(0.0, float(C.HUD_GLOW_RADIUS_PX)) * hud_ss()
    s = max(0.0, float(C.HUD_SOFTEN_PX)) * hud_ss()
    if r <= 0.0 and s <= 0.0:
        return 0
    return int(math.ceil(2.5 * max(r, s))) + 1


def hud_glow(img, opacity=None):
    """
    にじみを付けた絵を返す (上下左右に hud_glow_pad() だけ大きくなる)。
      ・HUD_SOFTEN_PX    : 線そのものの輪郭を少しぼかす
      ・HUD_GLOW_RADIUS_PX / HUD_GLOW_STRENGTH : 同じ色の光を周りににじませる (下に敷く)
    """
    from PIL import ImageFilter
    pad = hud_glow_pad()
    if img is None:
        return img
    if pad == 0:
        return hud_fade(img, opacity)
    color = _hud_main_color(img)
    w, h = img.width + 2 * pad, img.height + 2 * pad
    a = Image.new('L', (w, h), 0)
    a.paste(img.getchannel('A'), (pad, pad))
    # 透明部分の色を主な色で埋めておく (ぼかしたときに縁が黒ずまないように)
    rgb = Image.new('RGB', (w, h), color)
    rgb.paste(img.convert('RGB'), (pad, pad), img.getchannel('A').point(lambda v: 255 if v > 0 else 0))
    soft = max(0.0, float(C.HUD_SOFTEN_PX)) * hud_ss()
    if soft > 0.0:
        a = a.filter(ImageFilter.GaussianBlur(soft))
    body = rgb.convert('RGBA')
    body.putalpha(a)
    radius = max(0.0, float(C.HUD_GLOW_RADIUS_PX)) * hud_ss()
    strength = _hud_clamp(C.HUD_GLOW_STRENGTH, 0.0, 1.0)
    if radius <= 0.0 or strength <= 0.0:
        return hud_fade(body, opacity)
    ga = a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: int(min(255, v * strength * 1.6)))
    out = Image.new('RGBA', (w, h), tuple(color) + (0,))
    out.putalpha(ga)
    out.alpha_composite(body)
    return hud_fade(out, opacity)


def hud_fade(img, opacity=None):
    """HUD_OPACITY (opacity を渡せばその値) だけ透かす (線・文字・記号用。薄板や縦線には使わない)。"""
    op = _hud_clamp(C.HUD_OPACITY if opacity is None else opacity, 0.0, 1.0)
    if img is None or op >= 0.999:
        return img
    if img.mode != 'RGBA':
        img = img.convert('RGBA')
    out = img.copy()
    out.putalpha(img.getchannel('A').point(lambda v: int(v * op + 0.5)))
    return out


def hud_fade_by(img, a):
    """絵全体を a (0～1) 倍の濃さにする (起動時の表示を消すとき)。"""
    out = img.copy()
    out.putalpha(img.getchannel('A').point(lambda v: int(v * a + 0.5)))
    return out


def _hud_recolor(img, rgb):
    """画像の形(アルファ)はそのままで、色だけ rgb に塗り替える。"""
    solid = Image.new('RGBA', img.size, tuple(rgb[:3]) + (255,))
    solid.putalpha(img.getchannel('A'))
    return solid


def _hud_blit(canvas, img, pos):
    """アルファ合成。キャンバスの外へはみ出してもクリップする。"""
    x, y = int(pos[0]), int(pos[1])
    cw, ch = canvas.size
    sx0 = max(0, -x)
    sy0 = max(0, -y)
    sx1 = min(img.width, cw - x)
    sy1 = min(img.height, ch - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    canvas.alpha_composite(img.crop((sx0, sy0, sx1, sy1)), dest=(x + sx0, y + sy0))


def _hud_knockout_lut(top):
    """
    絵の不透明度 a → 下の薄板を抜く割合 (0～255)。top = その絵の線の本体の不透明度 (いちばん濃いところ)。
    本体 (a が top の 9 割以上) は全部抜き、薄いにじみ (top の 45% 以下) は抜かない。間はなめらかに。
    """
    top = max(1, int(top))
    lo, hi = 0.45 * top, 0.9 * top
    return [0 if v <= lo else (255 if v >= hi else int(255 * (v - lo) / (hi - lo))) for v in range(256)]


def _hud_blit_ko(canvas, img, pos):
    """
    _hud_blit と同じだが、先に canvas (下の薄板) の、img の線・文字の形の所だけ透明にする (HUD_PANEL_KNOCKOUT)。
    薄板の灰色と線の色が混ざらず、線は景色の上に直接重なる。薄板が無い所には何も起きない。
    """
    if C.HUD_PANEL_KNOCKOUT and img is not None:
        from PIL import ImageChops
        x, y = int(pos[0]), int(pos[1])
        cw, ch = canvas.size
        sx0, sy0 = max(0, -x), max(0, -y)
        sx1, sy1 = min(img.width, cw - x), min(img.height, ch - y)
        if sx1 > sx0 and sy1 > sy0:
            a = img.getchannel('A').crop((sx0, sy0, sx1, sy1))
            top = a.getextrema()[1]
            if top > 0:
                k = a.point(_hud_knockout_lut(top))
                box = (x + sx0, y + sy0, x + sx1, y + sy1)
                region = canvas.crop(box)
                region.putalpha(ImageChops.multiply(region.getchannel('A'), ImageChops.invert(k)))
                canvas.paste(region, box)
    _hud_blit(canvas, img, pos)


def _hud_clamp(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    if v != v or v in (float('inf'), float('-inf')):
        return 0.0
    return max(lo, min(hi, v))


def hud_ease(x, curve=None):
    """(0.1.65) 0〜1 の x を、HUD_BOOT_EASE の曲線 (cubic-bezier の x1, y1, x2, y2) で 0〜1 に写す。
    curve が None か形が違うときは直線 (x のまま)。CSS の cubic-bezier と同じ意味 (始点 (0, 0)、終点 (1, 1))。
    x から曲線の媒介変数 t を二分法で求める (単調なので 30 回で十分。60 Hz の描画でも軽い)。"""
    x = 0.0 if x < 0.0 else (1.0 if x > 1.0 else float(x))
    if curve is None:
        return x
    try:
        x1, y1, x2, y2 = [float(v) for v in curve]
    except Exception:
        return x
    if x <= 0.0 or x >= 1.0:
        return x
    cx = 3.0 * x1
    bx = 3.0 * (x2 - x1) - cx
    ax = 1.0 - cx - bx
    cy = 3.0 * y1
    by = 3.0 * (y2 - y1) - cy
    ay = 1.0 - cy - by
    lo, hi, t = 0.0, 1.0, x
    for _ in range(30):
        t = (lo + hi) * 0.5
        if ((ax * t + bx) * t + cx) * t < x:
            lo = t
        else:
            hi = t
    return max(0.0, min(1.0, ((ay * t + by) * t + cy) * t))


def _hud_split_frame(frame):
    """ゲージ+ボックス一体画像から、ゲージ(左)とボックス(右)の矩形 (l,t,r,b) と枠線の太さを求める。"""
    a = frame.getchannel('A')
    filled = [a.crop((x, 0, x + 1, frame.height)).getbbox() is not None for x in range(frame.width)]
    runs = []
    start = None
    for x, on in enumerate(filled + [False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            runs.append((start, x))
            start = None
    if len(runs) < 2:
        cut = max(1, int(frame.width * 0.17))
        runs = [(0, cut), (cut, frame.width)]
    rects = []
    for x0, x1 in (runs[0], runs[-1]):
        l, t, r, b = a.crop((x0, 0, x1, frame.height)).getbbox() or (0, 0, x1 - x0, frame.height)
        rects.append((x0 + l, t, x0 + r, b))

    def border(rect):
        l, t, r, b = rect
        y = t + (b - t) // 4      # 中央の十字仕切りを避ける
        n = 0
        for x in range(l, r):
            if a.getpixel((x, y)) > 0:
                n += 1
            else:
                break
        return max(1, n)

    return rects[0], rects[1], border(rects[0]), border(rects[1])



# HUD の文字 ― フォント読込と文字アイテム (ユーザーが編集する設定)
# ==============================================================================


HUD_GLYPH_TOKEN_RE = r'(\{[Bb][Tt][Nn]:[^}]*\}|\{[A-Za-z_]+\})'   # (0.1.46) 印の書き方: {btn:A} (前から) と {A} (短い書き方)


def hud_glyph_token_name(part):
    """(0.1.46) '{btn:A}' / '{A}' なら印の名前 ('A'、大文字にする)、印の書き方でなければ None。
    短い書き方 {A} は HUD_BUTTON_GLYPHS にある名前だけを印とみなす (知らない {FOO} は普通の文字)。"""
    m = re.match(r'^\{[Bb][Tt][Nn]:([^}]*)\}$', part)
    if m:
        return m.group(1).strip().upper()
    m = re.match(r'^\{([A-Za-z_]+)\}$', part)
    if m and m.group(1).upper() in C.HUD_BUTTON_GLYPHS:
        return m.group(1).upper()
    return None


def _text_size(font, text):
    """文字列の大きさ (描画原点(0,0)から右下まで)。Pillow の版による API の違いを吸収。"""
    if not text:
        return 0, 0
    if hasattr(font, 'getbbox'):
        l, t, r, b = font.getbbox(text)
        return int(r), int(b)
    return font.getsize(text)


class HudFonts:
    BOX_LINE = 1.0 / 14.0     # 枠線の太さ (文字の高さに対する割合)
    BOX_PAD = 0.22            # 文字と枠のすき間 (同)
    BOX_HEIGHT_RATIO = 1.0 + 2.0 * (BOX_PAD + BOX_LINE)   # 枠全体の高さ / 文字の高さ
    def __init__(self):
        this_dir = os.path.abspath(os.path.dirname(__file__))
        self._dirs = [os.path.join(this_dir, 'media', 'hotas_sacc'), os.path.join(this_dir, 'media'),
                      os.path.join(os.environ.get('WINDIR', 'C:\\Windows'), 'Fonts')]
        self._cache = {}
        self.missing = set()
        self._glyph_fonts = set()    # ボタン記号のフォント (太らせない)
        self._cw = {}                # (フォント, 文字) -> 幅 [px] (ログの折り返し用)

    def _find(self, filename):
        """filename はファイル名かフルパス、またはそのリスト (先に見つかったもの)。"""
        names = filename if isinstance(filename, (list, tuple)) else [filename]
        for n in names:
            if os.path.isabs(n) and os.path.exists(n):
                return n
            for d in self._dirs:
                p = os.path.join(d, n)
                if os.path.exists(p):
                    return p
        return None

    def get(self, name, size):
        size = max(1, int(round(size)))
        key = (name, size)
        if key in self._cache:
            return self._cache[key]
        font = None
        path = self._find(C.HUD_FONT_FILES.get(name, name))
        if path is not None:
            try:
                font = ImageFont.truetype(path, size)
            except Exception as e:
                print(T('log.hudparts.hudwarning.03', path=path, e=e))
        if font is None:
            if name not in self.missing:
                print(T('log.hudparts.hudwarning.04', name=name))
            self.missing.add(name)
            font = ImageFont.load_default()
        self._cache[key] = font
        if name == 'gamepad':
            self._glyph_fonts.add(id(font))
        return font

    def _runs(self, item):
        """文字列を (文字列, フォント) の並びにする。{btn:名前} は gamepad フォントの記号。"""
        size = item.get('size', 16)
        base_font = self.get(item.get('font', C.HUD_TEXT_FONT), size)
        btn_font = self.get('gamepad', size * item.get('btn_scale', 1.0))
        runs = []
        for part in re.split(HUD_GLYPH_TOKEN_RE, str(item.get('text', ''))):
            if not part:
                continue
            name = hud_glyph_token_name(part)
            if name is None:
                runs.append((part, base_font))
                continue
            glyph = C.HUD_BUTTON_GLYPHS.get(name)
            if glyph:
                runs.append((glyph, btn_font))
            elif part[:5].lower() == '{btn:':
                runs.append(('[' + name + ']', base_font))
            else:
                runs.append((part, base_font))          # 0.1.46: {名前} の短い書き方で、知らない名前はそのままの文字
        return runs

    def render(self, item):
        """
        文字アイテム(dict)を RGBA 画像にして返す。{btn:名前} は gamepad フォントの記号にする。
        item['box'] = True なら全体を □ の枠で囲む。
        """
        color = tuple(item.get('color', C.HUD_TEXT_COLOR))
        runs = item['_runs'] if '_runs' in item else self._runs(item)
        if item.get('box'):
            return self._render_boxed(runs, color)
        sizes = [_text_size(f, t) for t, f in runs]
        sw = int(round(max(0.0, float(C.HUD_TEXT_BOLDEN_PX)) * hud_ss()))     # 太らせる幅 (内部の細かさに合わせる)
        w = max(1, sum(s[0] for s in sizes)) + 2 * sw
        h = max([s[1] for s in sizes] + [1]) + 2 * sw
        img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x = sw
        for (t, f), (tw, th) in zip(runs, sizes):
            pos = (x, (h - th) // 2)
            if sw > 0 and id(f) not in self._glyph_fonts:
                try:
                    d.text(pos, t, font=f, fill=color, stroke_width=sw, stroke_fill=color)   # Pillow 6.2 以降
                except TypeError:
                    for ox in range(-sw, sw + 1):                                              # 古い Pillow: ずらして重ね描き
                        for oy in range(-sw, sw + 1):
                            d.text((pos[0] + ox, pos[1] + oy), t, font=f, fill=color)
            else:
                d.text(pos, t, font=f, fill=color)
            x += tw
        bbox = img.getchannel('A').getbbox()          # 上下の空白を切る (高さをそろえやすくする)
        if bbox is not None:
            img = img.crop((0, bbox[1], w, bbox[3]))
        return img

    def _render_boxed(self, runs, color):
        """段(単語)全体を □ の枠で囲む。枠の太さと余白は文字の高さに合わせる。"""
        inner = self.render({'_runs': runs, 'color': color})
        h = inner.height
        lw = max(2, int(round(h * self.BOX_LINE)))     # 枠線の太さ
        pad = max(3, int(round(h * self.BOX_PAD)))     # 文字と枠のすき間
        w2, h2 = inner.width + 2 * (pad + lw), h + 2 * (pad + lw)
        img = Image.new('RGBA', (w2, h2), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for k in range(lw):
            d.rectangle([k, k, w2 - 1 - k, h2 - 1 - k], outline=color)
        img.alpha_composite(inner, dest=(pad + lw, pad + lw))
        return img

    # ---- デバッグログの1行 (英数字 = HUD_LOG_FONT、それ以外 = HUD_LOG_FONT_JP。高さと文字の並ぶ線をそろえる) ----
    def has_glyph(self, font, ch):
        """フォントにその文字の形があるか (Hornet は '[' ']' などが空白になる)。"""
        if ch == ' ':
            return True
        key = (id(font), ch, 'g')
        r = self._cw.get(key)
        if r is None:
            try:
                r = font.getmask(ch).getbbox() is not None
            except Exception:
                r = False
            self._cw[key] = r
        return r

    def font_for_char(self, ch, size):
        """ログの1文字に使うフォント: 英数字のフォントに形があればそれ、無ければ日本語のフォント。"""
        base = self.get(C.HUD_LOG_FONT, size)
        if ord(ch) < 128 and self.has_glyph(base, ch):
            return base
        return self.get(C.HUD_LOG_FONT_JP, size * float(C.HUD_LOG_JP_SCALE))

    def line_runs(self, text, size):
        """文字列を (文字列, フォント) の並びにする (font_for_char で文字ごとに選ぶ)。"""
        runs = []
        for ch in text:
            f = self.font_for_char(ch, size)
            if runs and runs[-1][1] is f:
                runs[-1][0] += ch
            else:
                runs.append([ch, f])
        return [(t, f) for t, f in runs]

    @staticmethod
    def _advance(font, text):
        if hasattr(font, 'getlength'):
            return float(font.getlength(text))
        return float(font.getsize(text)[0])

    def char_width(self, ch, size):
        f = self.font_for_char(ch, size)
        key = (id(f), ch)
        w = self._cw.get(key)
        if w is None:
            try:
                w = self._advance(f, ch)
            except Exception:
                w = float(size) * 0.6
            if len(self._cw) > 4096:
                self._cw.clear()
            self._cw[key] = w
        return w

    def wrap_line(self, text, size, width, max_lines):
        """幅 width [px] に収まるよう折り返した行のリスト。max_lines を超えたら最後の行を '...' で切る。"""
        out = []
        cur = []
        cw = 0.0
        for ch in text:
            w = self.char_width(ch, size)
            if cur and cw + w > width:
                sp = -1
                for k in range(len(cur) - 1, 0, -1):         # なるべく空白で切る
                    if cur[k] == ' ':
                        sp = k
                        break
                if sp > 0 and sp >= len(cur) // 3:
                    out.append(''.join(cur[:sp]).rstrip())
                    cur = cur[sp + 1:]
                else:
                    out.append(''.join(cur))
                    cur = []
                cw = sum(self.char_width(c, size) for c in cur)
                if len(out) > max_lines:
                    break
            cur.append(ch)
            cw += w
        if cur and len(out) <= max_lines:
            out.append(''.join(cur))
        out = out or ['']
        if len(out) > max_lines:
            out = out[:max_lines]
            last = out[-1]
            dots = '...'
            limit = width - sum(self.char_width(c, size) for c in dots)
            while last and sum(self.char_width(c, size) for c in last) > limit:
                last = last[:-1]
            out[-1] = last.rstrip() + dots
        return out

    def render_line(self, text, color, size, height):
        """1行を、高さ height [px] の画像にする (英数字と日本語の、文字の並ぶ線をそろえる)。"""
        runs = self.line_runs(text, size)
        base = self.get(C.HUD_LOG_FONT, size)

        def metrics(f):
            try:
                a, d = f.getmetrics()
                return int(a), int(d)
            except Exception:
                return int(size), 0
        ab, db = metrics(base)
        baseline = (height - (ab + db)) // 2 + ab
        widths = []
        for t, f in runs:
            try:
                widths.append(int(math.ceil(self._advance(f, t))))
            except Exception:
                widths.append(int(size * 0.6 * len(t)))
        img = Image.new('RGBA', (max(1, sum(widths) + 2), int(height)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x = 0
        for (t, f), w in zip(runs, widths):
            d.text((int(x), int(baseline - metrics(f)[0])), t, font=f, fill=tuple(color))
            x += w
        return img



_HUD_PART_KEYS = ('image', 'text', 'text_fn', 'reserve', 'align', 'box', 'font', 'size', 'btn_scale', 'recolor')
HUD_PART_HIDDEN = '\x00hidden'             # (0.1.42) hud_row_texts の印: この部品は今は見せない (場所だけ空ける)


def hud_normalize_notice_rows(rows):
    """HUD_NOTICE_ROWS の各段に既定値を補い、中身を 'parts' (部品のリスト) の形にそろえる。"""
    out = []
    for i, r in enumerate(rows):
        row = dict(r)
        row.setdefault('id', 'row{}'.format(i))
        row['on'] = list(row.get('on', []))
        row['hold_sec'] = max(0.0, float(row.get('hold_sec', 0.0)))
        row['color'] = tuple(row.get('color', C.HUD_COLOR_GREEN))
        rules = []
        for rule in row.get('color_rules', []):
            rules.append({'when': list(rule.get('when', [])), 'color': tuple(rule['color'])})
        row['color_rules'] = rules
        row['panel'] = bool(row.get('panel', True))
        if 'parts' in row:
            parts = [dict(pt) for pt in row['parts']]
        else:
            parts = [dict((k, row[k]) for k in _HUD_PART_KEYS if k in row)]
        for pt in parts:
            pt['box'] = bool(pt.get('box', False))
            pt['recolor'] = bool(pt.get('recolor', False))
            pt.setdefault('font', C.HUD_TEXT_FONT)
            pt.setdefault('align', 'right')
            if not pt.get('image') and not pt.get('text_fn') and not pt.get('text'):
                pt['text'] = '[{}]'.format(row['id'])
            pt['on'] = list(pt['on'] or []) if pt.get('on') is not None else None     # 0.1.42: 部品ごとの 'on'
        row['parts'] = parts
        # 色が見た目に効くのは「文字」か「recolor する画像」だけ
        row['uses_color'] = any((not pt.get('image')) or pt['recolor'] for pt in parts)
        # (0.1.42) 部品ごとの 'on' があるか (あれば、信号で部品の見せ方が変わる)
        row['part_on'] = any(pt['on'] is not None for pt in parts)
        # 毎回文字を作る部品があるか (あれば、その文字が変わったときだけ描き直す)
        row['dynamic'] = any(callable(pt.get('text_fn')) for pt in parts) or row['part_on']
        out.append(row)
    return out


def hud_row_texts(row, values, sig=None):
    """'text_fn' を持つ部品の文字を作る (その他の部品は None)。関数が失敗したら '?'。
    (0.1.42) 部品の 'on' の信号がどれも OFF なら HUD_PART_HIDDEN (sig = {信号: bool}。None なら全部 OFF)。"""
    texts = []
    for pt in row['parts']:
        if pt.get('on') is not None and not any((sig or {}).get(n) for n in pt['on']):
            texts.append(HUD_PART_HIDDEN)
            continue
        fn = pt.get('text_fn')
        if callable(fn):
            try:
                texts.append(str(fn(values)))
            except Exception:
                texts.append('?')
        else:
            texts.append(None)
    return tuple(texts)


class HudAssets(object):
    """素材の読込。画像は起動時に1回だけ読む。"""

    def __init__(self):
        green = C.HUD_COLOR_GREEN
        self.fonts = HudFonts()
        self._raw = {}
        self._row_cache = {}
        self._part_cache = {}     # 部品ごとの文字の大きさ・確保する幅

        self.frame = None
        for fname in C.HUD_FRAME_FILES:
            self.frame = hud_load_image(fname, quiet=True)
            if self.frame is not None:
                break
        if self.frame is None:
            self.frame = self._fallback_frame()
        self.yawline = hud_load_image(C.HUD_YAWLINE_FILE)
        if self.yawline is None:
            self.yawline = Image.new('RGBA', (5, 152), green)
        self.cross = hud_load_image(C.HUD_CROSS_FILE)
        if self.cross is None:
            self.cross = Image.new('RGBA', (20, 20), (0, 0, 0, 0))
            d = ImageDraw.Draw(self.cross)
            d.line([(0, 0), (19, 19)], fill=green, width=2)
            d.line([(0, 19), (19, 0)], fill=green, width=2)
        self.pov = hud_load_image(C.HUD_POV_FILE)

        self.bar_color = C.HUD_BAR_COLOR_NORMAL
        if self.bar_color is None:
            px = None
            pixel = hud_load_image('throttlebar_pixel.png', quiet=True)
            if pixel is not None:
                px = pixel.getpixel((pixel.width // 2, pixel.height // 2))
            if px is None or px[3] == 0:
                px = self.frame.getpixel((0, self.frame.height // 2))
            self.bar_color = (px[0], px[1], px[2]) if px[3] > 0 else (0, 255, 42)

    def _fallback_frame(self):
        green = (0, 255, 0, 255)
        g = Image.new('RGBA', (30, 221), (0, 0, 0, 0))
        ImageDraw.Draw(g).rectangle([0, 0, 29, 220], outline=green, width=4)
        b = Image.new('RGBA', (152, 152), (0, 0, 0, 0))
        d = ImageDraw.Draw(b)
        d.rectangle([0, 0, 151, 151], outline=green, width=4)
        d.line([(75, 0), (75, 151)], fill=green, width=4)
        d.line([(0, 75), (151, 75)], fill=green, width=4)
        f = Image.new('RGBA', (30 + 24 + 152, 221), (0, 0, 0, 0))
        f.alpha_composite(g, dest=(0, 0))
        f.alpha_composite(b, dest=(54, 221 - 152))
        return f

    def raw_image(self, name):
        if name not in self._raw:
            self._raw[name] = hud_load_image(name)
        return self._raw[name]

    def row_art(self, row, color, mult, texts=None):
        """
        通知の段1つ分の絵を color で作る。部品 ('parts') を左から並べ、高さの真ん中をそろえる。
        texts = 'text_fn' の部品に入れる文字 (hud_row_texts の結果)。None なら 'reserve' の文字で作る (レイアウト用)。
        同じ組み合わせは使い回す。
        """
        key = (row['id'], tuple(color) if color else None, mult, texts)
        img = self._row_cache.get(key)
        if img is not None:
            return img
        c = tuple(color) if color else tuple(row['color'])
        height = max(4, int(round(row.get('height', C.HUD_NOTICE_ROW_HEIGHT_PX) * mult)))   # 段の高さ [px]
        arts = []
        for i, pt in enumerate(row['parts']):
            text = texts[i] if (texts is not None and texts[i] is not None) else None
            arts.append(self._part_art(row, i, pt, c, height, mult, text))
        gap = int(round(C.HUD_NOTICE_PART_GAP_PX * mult)) if len(arts) > 1 else 0
        w = sum(a.width for a in arts) + gap * (len(arts) - 1)
        h = max(a.height for a in arts)
        img = Image.new('RGBA', (max(1, w), max(1, h)), (0, 0, 0, 0))
        x = 0
        for a in arts:
            img.alpha_composite(a, dest=(x, (h - a.height) // 2))
            x += a.width + gap
        img = hud_glow(img)
        if len(self._row_cache) > 512:
            self._row_cache.clear()
        self._row_cache[key] = img
        return img

    def _part_art(self, row, i, pt, c, height, mult, text):
        """段の中の部品1つ (にじみ前)。(0.1.42) text が HUD_PART_HIDDEN なら、見せるときと同じ大きさの透明な絵 (場所だけ空ける)。"""
        if text == HUD_PART_HIDDEN:
            shown = self._part_art_shown(row, i, pt, c, height, mult, None)
            return Image.new('RGBA', shown.size, (0, 0, 0, 0))
        return self._part_art_shown(row, i, pt, c, height, mult, text)

    def _part_art_shown(self, row, i, pt, c, height, mult, text):
        """段の中の部品1つを見せるときの絵 (にじみ前)。"""
        if pt.get('image'):
            raw = self.raw_image(pt['image'])
            if raw is not None:
                img = raw.resize((max(1, int(round(raw.width * height / float(raw.height)))), height), Image.LANCZOS)
                return _hud_recolor(img, c) if pt['recolor'] else img
            text = '[{}]'.format(pt['image'])
        if text is None:
            text = pt.get('text') or pt.get('reserve') or ''
        item = {'text': text, 'font': pt['font'], 'color': c,
                'btn_scale': pt.get('btn_scale', 1.0), 'box': pt['box'],
                'size': self._part_size(row, i, pt, height, mult)}
        img = self.fonts.render(item)
        reserve = pt.get('reserve')
        if reserve:
            # 'reserve' の文字が入る幅を確保し、その中で寄せる (数字が変わっても段の幅が変わらない)
            rkey = (row['id'], i, mult, 'w')
            rw = self._part_cache.get(rkey)
            if rw is None:
                rw = self.fonts.render(dict(item, text=reserve)).width
                self._part_cache[rkey] = rw
            if img.width < rw:
                canvas = Image.new('RGBA', (rw, img.height), (0, 0, 0, 0))
                al = pt.get('align', 'right')
                x = rw - img.width if al == 'right' else ((rw - img.width) // 2 if al == 'center' else 0)
                canvas.alpha_composite(img, dest=(x, 0))
                img = canvas
        return img

    def _part_size(self, row, i, pt, height, mult):
        """
        文字の大きさ (フォントの size)。部品ごとに1回だけ決めて覚える (値が変わっても大きさは変わらない)。
        枠付きは「枠の外側」、枠なしは「文字」を目標の高さにする (枠なしの文字は、枠付きの中の文字と同じ大きさ)。
        """
        if 'size' in pt:
            return pt['size'] * mult
        skey = (row['id'], i, mult, 's')
        size = self._part_cache.get(skey)
        if size is not None:
            return size
        target = height if pt['box'] else max(4, int(round(height / HudFonts.BOX_HEIGHT_RATIO)))
        probe = {'text': pt.get('reserve') or pt.get('text') or 'H0', 'font': pt['font'], 'color': (255, 255, 255, 255),
                 'btn_scale': pt.get('btn_scale', 1.0), 'box': pt['box'], 'size': float(height)}
        for _ in range(2):          # 2回補正すればほぼぴったり
            h = self.fonts.render(probe).height
            if h <= 0 or abs(h - target) <= 1:
                break
            probe['size'] = max(4.0, probe['size'] * target / float(h))
        self._part_cache[skey] = probe['size']
        return probe['size']


class HudLayout(object):
    """
    2Dレイアウト専用。部品の「大きさ」と「位置」をピクセルで決めるだけで、奥行き(視差)も OpenVR も知らない。
    座標はすべて 基準点(HUD_PLATE_POS) を原点とした px (右+, 下+)。板(窓)の左上を原点にした位置が base。
    """

    def __init__(self, assets, rows, mpp, size_mult=None, extra_margin_x=0):
        self.assets = assets
        self.rows = rows
        self.extra_margin_x = max(0, int(extra_margin_x))   # 立体視で左右の目の絵がずれる分 (窓を横に広げる)
        self.mult = size_mult or {}        # 部品ごとの大きさの倍率 (内部用。既定はすべて 1.0)
        self.mpp = float(mpp)
        # 0.1.60: 'table' の置き方。HUD_LOG_SIZE_M などの実寸 [m] は、HUD_SCALE を掛けた 1px の実寸で px にする (部品の位置は度)
        self.table = str(C.HUD_LAYOUT) == 'table'
        self.mpp_real = self.mpp * float(C.HUD_SCALE)
        eo = C.HUD_DEPTH_EYE_OFFSET
        self.view_d = max(0.05, float(eo[2]) if eo is not None else abs(float(C.HUD_PLATE_POS[2])))   # 基準の目 → 板 [m] (度を板の位置にする)
        self.b_geo = None                  # 'table': B の段の (中心 x, 上端 y) [px]。コンフィグの段と版の表記の基準
        self.panel_on = bool(C.HUD_PANEL_ENABLED)
        self.ss = hud_ss()
        self.panel_m = max(0, int(round(C.HUD_PANEL_MARGIN_PX * self.ss))) if self.panel_on else 0
        a = int(round(255 * _hud_clamp(C.HUD_PANEL_ALPHA, 0.0, 1.0)))
        self.panel_rgba = tuple(C.HUD_PANEL_COLOR[:3]) + (a,)
        self._build_indicator()
        self._build_texts()
        self._build_rows()
        self._build_version()
        self._build_log()
        self.splash = None
        self.bootbar = None
        self._build_window()          # 起動時の表示の位置 (自動) は、ほかの部品で決まる窓から決める
        self._build_splash()
        self._build_window()
        if self.table and C.HUD_LAYOUT_LOG:
            self._print_table()

    # ---- 0.1.60: 'table' の置き方の道具 ----
    def _m2px(self, xy):
        """実寸 (右, 上) [m] → 基準点からの px (右+, 下+)。"""
        return (float(xy[0]) / self.mpp_real, -float(xy[1]) / self.mpp_real)

    def _deg2px(self, hv):
        """0.1.60: 向き (水平角 右+, 垂直角 上+) [度] → 基準点からの px。板の上の実寸 = 距離 * tan(角度)。"""
        d = self.view_d
        k = float(C.HUD_PART_ANGLE_SCALE)                    # 部品の密度 (角度に一律の倍率)
        return self._m2px((d * math.tan(math.radians(float(hv[0]) * k)), d * math.tan(math.radians(float(hv[1]) * k))))

    def set_clip(self, ws, wws):
        """0.1.60: 覗く窓の大きさを 全体の倍率 ws と横の倍率 wws から決める ('table' のみ。板・部品は変えない)。"""
        ws = _hud_clamp(float(ws), 0.1, 3.0)
        wws = _hud_clamp(float(wws), 0.1, 3.0)
        cw = float(C.HUD_WINDOW_BASE_M[0]) * ws * wws / self.mpp_real
        ch = float(C.HUD_WINDOW_BASE_M[1]) * ws / self.mpp_real
        self.clip_w, self.clip_h = max(8, int(round(cw))), max(8, int(round(ch)))

    def _px2m(self, cx, cy):
        return (cx * self.mpp_real, -cy * self.mpp_real)

    def _above_b(self, name, w, h):
        """'table' で、B の段を基準にした部品 (name = 'cfg' / 'version') の中心 [px]。B が無い・'abs' のときは HUD_PART_POS_DEG。"""
        ab = C.HUD_ABOVE_B_M.get(name) if isinstance(C.HUD_ABOVE_B_M, dict) else None
        if str(C.HUD_CFG_VERSION_REF) == 'b_top' and ab is not None and self.b_geo is not None:
            bcx, btop = self.b_geo
            bottom = btop - float(ab[1]) / self.mpp_real
            return (bcx + float(ab[0]) / self.mpp_real, bottom - h / 2.0)
        if name in C.HUD_PART_POS_DEG:
            return self._deg2px(C.HUD_PART_POS_DEG[name])
        return None

    def _print_table(self):
        """起動時に 1 行: 板と覗く窓の大きさ [m] と、部品の中心の向き [度] (HUD_PART_POS_DEG と同じ書き方)。ずれを確かめる手がかり。"""
        try:
            items = []

            def add(name, g):
                if g is None:
                    return
                x, y = self._px2m(g.topleft[0] + g.size[0] / 2.0, g.topleft[1] + g.size[1] / 2.0)
                d = self.view_d
                items.append('{} ({:+.2f}, {:+.2f})'.format(name, math.degrees(math.atan(x / d)), math.degrees(math.atan(y / d))))
            add('IND', self.ind)
            add('LOG', self.log)
            for i, g in enumerate(self.row_geo):
                rid = str(self.rows[i].get('id', '')) if i < len(self.rows) else ''
                if rid.startswith(tuple(str(v) for v in (C.HUD_CENTER_CORE_SKIP or ()))):
                    continue
                add(rid, g)
            add('VER', self.version)
            wl, wt, wr, wb = self.window
            print(T('log.hudparts.hud.01', v1=(wr - wl) * self.mpp_real, v2=(wb - wt) * self.mpp_real, v3=self.clip_w * self.mpp_real, v4=self.clip_h * self.mpp_real, v5=', '.join(items)))
        except Exception as e:
            print(T('log.hudparts.hudwarning.05', e=e))

    # ---- 操作インジゲータ ----
    def _build_indicator(self):
        mult = self.mult.get('indicator', 1.0)
        a = self.assets
        frame = _hud_scaled(a.frame, mult)
        gauge, box, g_bd, b_bd = _hud_split_frame(frame)
        fw, fh = frame.size
        rects = [(0, 0, fw, fh)]
        gap = max(1, int(round(C.HUD_POV_GAP * mult)))
        pov = None
        pov_xy = None
        if a.pov is not None:
            if C.HUD_POV_ICON_SIZE is not None:
                size = int(round(C.HUD_POV_ICON_SIZE * mult))
            else:
                avail = box[1] - gauge[1] - gap          # ゲージ上端～ボックス上端の空き
                size = min(avail, box[2] - box[0]) if avail >= 8 else int(round(C.HUD_POV_ICON_FALLBACK * mult))
            size = max(1, size)
            pov = a.pov.resize((size, max(1, int(round(a.pov.height * size / float(a.pov.width))))),
                               Image.LANCZOS)
            pov_xy = (box[0], box[1] - gap - pov.height)
            rects.append((pov_xy[0], pov_xy[1], pov_xy[0] + pov.width, pov_xy[1] + pov.height))
        minx = min(r[0] for r in rects)
        miny = min(r[1] for r in rects)
        maxx = max(r[2] for r in rects)
        maxy = max(r[3] for r in rects)
        bw, bh = maxx - minx, maxy - miny

        yaw = _hud_scaled(a.yawline, mult)
        cross = _hud_scaled(a.cross, mult)
        m = max(self.panel_m, int(round(C.HUD_INDICATOR_PANEL_PAD_PX * mult))) if self.panel_on else 0
        gp = hud_glow_pad()
        pad = max(m, (cross.width + 1) // 2, (cross.height + 1) // 2, (yaw.width + 1) // 2) + 1 + gp
        ox, oy = pad - minx, pad - miny              # 一体画像の座標 → 層の内側の座標

        def sc(v):
            return max(0, int(round(v * mult)))

        gl, gt, gr, gb = gauge[0] + ox, gauge[1] + oy, gauge[2] + ox, gauge[3] + oy
        bar_x0 = gl + g_bd + sc(C.HUD_BAR_MARGIN_X)
        bar_x1 = gr - g_bd - sc(C.HUD_BAR_MARGIN_X)
        bar_y0 = gt + g_bd + sc(C.HUD_BAR_MARGIN_TOP)
        bar_y1 = gb - g_bd - sc(C.HUD_BAR_MARGIN_BOTTOM)
        if bar_x1 <= bar_x0:
            bar_x1 = bar_x0 + 1
        if bar_y1 <= bar_y0:
            bar_y1 = bar_y0 + 1

        inset = (b_bd / 2.0) if C.HUD_EDGE_INSET_PX is None else float(C.HUD_EDGE_INSET_PX) * mult
        bl, bt, br, bb = box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy

        g = _Bag()
        g.frame, g.pov, g.yaw, g.cross = frame, pov, yaw, cross
        # にじみ付きの絵 (位置は元の絵の左上から glow_pad だけ左上へずらして描く)
        g.glow_pad = gp
        g.frame_g = hud_glow(frame)
        g.pov_g = hud_glow(pov) if pov is not None else None
        g.yaw_g = hud_glow(yaw)
        g.cross_g = hud_glow(cross)
        g.frame_xy = (ox, oy)
        g.pov_xy = (pov_xy[0] + ox, pov_xy[1] + oy) if pov is not None else None
        g.size = (bw + 2 * pad, bh + 2 * pad)
        g.content_pad = pad          # 層の左上から、部品 (一体画像とアイコン) の左上まで [px]
        g.panel_m = m                # 薄板が部品からはみ出す幅 [px]
        if self.panel_on:
            g.panel_img = Image.new('RGBA', (bw + 2 * m, bh + 2 * m), self.panel_rgba)
            g.panel_xy = (pad - m, pad - m)
        else:
            g.panel_img = None
            g.panel_xy = (0, 0)
        g.bar_x0, g.bar_x1, g.bar_y0, g.bar_y1 = bar_x0, bar_x1, bar_y0, bar_y1
        g.bar_w = bar_x1 - bar_x0
        g.bar_inner_h = bar_y1 - bar_y0
        g.box_cx, g.box_cy = (bl + br) / 2.0, (bt + bb) / 2.0
        g.travel_x = max(0.0, (br - bl) / 2.0 - inset)
        g.travel_y = max(0.0, (bb - bt) / 2.0 - inset)
        g.center = (C.HUD_INDICATOR_OFFSET[0] / self.mpp, -C.HUD_INDICATOR_OFFSET[1] / self.mpp)
        if self.table and 'indicator' in C.HUD_PART_POS_DEG:
            key = 'indicator'
            pos = C.HUD_PART_POS_DEG[key]
            if C.HUD_BANK_SCALE and C.HUD_BANK_WIDE:                         # 0.1.64: 45° の線をよける (設定 hud.indicator_wide_x/y_deg)
                pos = (float(C.HUD_INDICATOR_WIDE_X_DEG), float(C.HUD_INDICATOR_WIDE_Y_DEG))
            g.center = self._deg2px(pos)                                 # 0.1.60
        g.topleft = (int(round(g.center[0] - g.size[0] / 2.0)), int(round(g.center[1] - g.size[1] / 2.0)))
        self.ind = g

    # ---- 文字 (HUD_TEXT_ITEMS) ----
    def _build_texts(self):
        self.texts = []
        mult = self.mult.get('text', 1.0)
        for item in C.HUD_TEXT_ITEMS:
            try:
                it = dict(item)
                it['size'] = it.get('size', 16) * mult
                art = hud_glow(self.assets.fonts.render(it))
            except Exception as e:
                print(T('log.hudparts.hudwarning.06', item=item, e=e))
                continue
            panel = self.panel_on and bool(item.get('panel', False))
            m = self.panel_m if panel else 0
            img = Image.new('RGBA', (art.width + 2 * m, art.height + 2 * m), (0, 0, 0, 0))
            if panel:
                img.alpha_composite(Image.new('RGBA', img.size, self.panel_rgba))
            _hud_blit_ko(img, art, (m, m))
            dx, dy = item.get('pos', (0.0, 0.0))
            cx = self.ind.center[0] + dx / self.mpp
            cy = self.ind.center[1] - dy / self.mpp
            self.texts.append(_Bag(img=img, size=img.size,
                                   topleft=(int(round(cx - img.width / 2.0)), int(round(cy - img.height / 2.0)))))
        if self.table and C.HUD_BANK_SCALE:
            try:
                self.texts.append(self._build_bank())       # 0.1.61: バンク角の目盛り (動かない絵)
            except Exception as e:
                print(T('log.hudparts.hudwarning.07', e=e))

    def _build_bank(self):
        """(0.1.61) バンク角の目盛り。十字線 (基準点 = px の原点) を中心に、半径 = HUD_BANK_RADIUS_DEG (下向き) の弧に、
        HUD_BANK_MARKS の角度で外向きの線を引く (左右対称)。指す印は出さない。"""
        R = abs(self._deg2px((0.0, -abs(float(C.HUD_BANK_RADIUS_DEG))))[1])   # 0.1.64: 設定 hud.bank_radius_deg
        lens = dict((k, float(v) / self.mpp_real) for k, v in C.HUD_BANK_TICK_M.items())
        lw = max(1, int(round(float(C.HUD_BANK_LINE_PX) * self.ss)))
        pad = int(max(lens.values()) + lw * 2 + 4)
        segs = []
        for deg, size, cond in C.HUD_BANK_MARKS:              # 0.1.64: 表 HUD_BANK_MARKS (Muse #172)
            if cond == 'wide' and not C.HUD_BANK_WIDE:
                continue
            if abs(float(deg)) <= 5.0 and not C.HUD_BANK_CENTER:
                continue                                    # 真ん中の 3 本 (0・±5°) を消す設定
            L = lens.get(size, lens['short'])
            for a in ((0.0,) if float(deg) == 0.0 else (-float(deg), float(deg))):
                t = math.radians(a)
                ux, uy = math.sin(t), math.cos(t)          # 中心から真下を 0° として外向き (y は下 +)
                segs.append(((R * ux, R * uy), ((R + L) * ux, (R + L) * uy)))
        if not segs:
            raise ValueError('no bank ticks')
        ol = max(0, int(round(float(C.HUD_BANK_OUTLINE_PX) * self.ss)))
        pad += ol
        xs = [p[0] for sg in segs for p in sg]
        ys = [p[1] for sg in segs for p in sg]
        x0, y0 = min(xs) - pad, min(ys) - pad
        w, h = int(max(xs) - x0 + pad) + 1, int(max(ys) - y0 + pad) + 1
        img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        col = tuple(C.HUD_COLOR_GREEN)
        if ol > 0:                                             # 2026-12-06: 先に暗い縁 (太い線) を引き、その上に緑の線
            dark = (0, 0, 0, int(255 * max(0.0, min(1.0, float(C.HUD_BANK_OUTLINE_ALPHA)))))
            for (ax, ay), (bx, by) in segs:
                ex, ey = (bx - ax), (by - ay)
                n = math.hypot(ex, ey) or 1.0
                ex, ey = ex / n * ol, ey / n * ol            # 線の端も縁で包む
                d.line([ax - ex - x0, ay - ey - y0, bx + ex - x0, by + ey - y0], fill=dark, width=lw + 2 * ol)
        for (ax, ay), (bx, by) in segs:
            d.line([ax - x0, ay - y0, bx - x0, by - y0], fill=col, width=lw)
        img = hud_glow(img)
        gp = hud_glow_pad()
        return _Bag(img=img, size=img.size, topleft=(int(round(x0 - gp)), int(round(y0 - gp))))

    # ---- 通知の段 ----
    def _build_rows(self):
        self.row_geo = []
        mult = self.mult.get('notice', 1.0)
        sizes = []
        for row in self.rows:
            art = self.assets.row_art(row, row['color'], mult)
            m = self.panel_m if (self.panel_on and row['panel']) else 0
            sizes.append((art.width + 2 * m, art.height + 2 * m, m))
        colw = max([s[0] for s in sizes] or [0])
        ax = C.HUD_NOTICE_OFFSET[0] / self.mpp
        ay = -C.HUD_NOTICE_OFFSET[1] / self.mpp
        self.notice_col = (ax, colw)        # 通知の列の中心 x と幅 (バージョン表記の位置合わせに使う)
        if self.table:
            self._build_rows_table(sizes, colw)
            return
        prev_cy = None
        prev_h = 0
        prev_space = 0.0
        for i, (w, h, m) in enumerate(sizes):
            cy = ay if i == 0 else prev_cy + prev_h / 2.0 + C.HUD_NOTICE_ROW_GAP_PX * self.ss + prev_space + h / 2.0
            if C.HUD_NOTICE_ALIGN == 'left':
                cx = ax - colw / 2.0 + w / 2.0
            elif C.HUD_NOTICE_ALIGN == 'right':
                cx = ax + colw / 2.0 - w / 2.0
            else:
                cx = ax
            self.row_geo.append(_Bag(size=(w, h), margin=m,
                                     topleft=(int(round(cx - w / 2.0)), int(round(cy - h / 2.0)))))
            prev_cy, prev_h = cy, h
            prev_space = float(self.rows[i].get('space_after_px', 0)) * mult

    def _build_rows_table(self, sizes, colw):
        """
        0.1.60 'table': 段を HUD_PART_POS_DEG の位置 (中心) に置く。コンフィグの段は B の段の上端が基準 (HUD_CFG_VERSION_REF)。
        位置の無い段は、通知の列 (HUD_ROW_OWN_PLACE_IDS に無い段) のいちばん下の段の下に、左端をそろえて積む。
        段の順番 (HUD_NOTICE_ROWS) は B が先なので、B を置いてからコンフィグの段を置ける。
        """
        own = tuple(str(v) for v in (C.HUD_ROW_OWN_PLACE_IDS or ()))
        gap = C.HUD_NOTICE_ROW_GAP_PX * self.ss
        cur = None                            # 通知の列のいちばん下の段: (左端, 中心 y, 高さ, 後ろの空き)
        dbg_bottom = {}                       # 0.1.61: デバッグ用の段の積み場所ごとの、いちばん下の段の下端 y
        for i, (w, h, m) in enumerate(sizes):
            row = self.rows[i]
            rid = str(row.get('id', ''))
            c = None
            anchor = None
            for head, key in (C.HUD_DEBUG_ROW_PLACE or []):
                if rid.startswith(head) and key in C.HUD_PART_POS_DEG:
                    anchor = key
                    break
            if anchor is not None:                       # 0.1.61: デバッグ用の段は決まった場所から下へ積む (通知の列に数えない)
                ax0, ay0 = self._deg2px(C.HUD_PART_POS_DEG[anchor])
                top = dbg_bottom[anchor] + gap if anchor in dbg_bottom else ay0
                dbg_bottom[anchor] = top + h
                geo = _Bag(size=(w, h), margin=m, topleft=(int(round(ax0 - w / 2.0)), int(round(top))))
                self.row_geo.append(geo)
                continue
            if rid == 'cfg':
                c = self._above_b('cfg', w, h)
            elif rid in C.HUD_PART_POS_DEG:
                c = self._deg2px(C.HUD_PART_POS_DEG[rid])
            if c is None:
                if cur is None:
                    left = C.HUD_NOTICE_OFFSET[0] / self.mpp - colw / 2.0
                    cy = -C.HUD_NOTICE_OFFSET[1] / self.mpp
                else:
                    left = cur[0]
                    cy = cur[1] + cur[2] / 2.0 + gap + cur[3] + h / 2.0
                cx = left + w / 2.0
            else:
                cx, cy = c
            geo = _Bag(size=(w, h), margin=m, topleft=(int(round(cx - w / 2.0)), int(round(cy - h / 2.0))))
            self.row_geo.append(geo)
            if rid == 'B':
                self.b_geo = (cx, geo.topleft[1])
                self.notice_col = (cx, colw)
            if rid not in own:
                cur = (geo.topleft[0], cy, h, float(row.get('space_after_px', 0)) * self.mult.get('notice', 1.0))

    def _static_text(self, text, size, color, panel, opacity=None):
        """にじみ + (必要なら) 薄板付きの文字の絵。"""
        art = hud_glow(self.assets.fonts.render({'text': text, 'font': C.HUD_TEXT_FONT, 'size': size, 'color': color}),
                       opacity)
        m = self.panel_m if (self.panel_on and panel) else 0
        img = Image.new('RGBA', (art.width + 2 * m, art.height + 2 * m), (0, 0, 0, 0))
        if m:
            img.alpha_composite(Image.new('RGBA', img.size, self.panel_rgba))
        _hud_blit_ko(img, art, (m, m))
        return img, m

    # ---- バージョン表記 (通知の段の数段上 = 右上の端) ----
    def _build_version(self):
        self.version = None
        if not C.HUD_VERSION_SHOW:
            return
        mult = self.mult.get('notice', 1.0)
        img, m = self._static_text(app_version_short(), float(C.HUD_VERSION_FONT_PX) * mult,
                                   tuple(C.HUD_VERSION_COLOR), C.HUD_VERSION_PANEL)
        if self.table:
            c = self._above_b('version', img.width, img.height)      # 0.1.60
            if c is not None:
                self.version = _Bag(img=img, size=img.size,
                                    topleft=(int(round(c[0] - img.width / 2.0)), int(round(c[1] - img.height / 2.0))))
                return
        ax, colw = self.notice_col
        top0 = self.row_geo[0].topleft[1] if self.row_geo else int(round(-C.HUD_NOTICE_OFFSET[1] / self.mpp))
        step = (C.HUD_NOTICE_ROW_HEIGHT_PX + C.HUD_NOTICE_ROW_GAP_PX) * mult
        bottom = top0 - float(C.HUD_VERSION_ROWS_ABOVE) * step
        w = img.width
        gp = hud_glow_pad()
        if C.HUD_VERSION_ALIGN == 'right':
            # HUD の右端 (いちばん右まで出ている部品の右端。窓の余白 HUD_PLATE_MARGIN_PX の内側) に右揃え
            rights = [g.topleft[0] + g.size[0] for g in [self.ind] + self.texts + self.row_geo]
            x = max(rights) - w
        elif C.HUD_NOTICE_ALIGN == 'left':
            x = ax - colw / 2.0 - gp          # 文字の左端を通知の列の左端 (段の薄板の左端) にそろえる
        elif C.HUD_NOTICE_ALIGN == 'right':
            x = ax + colw / 2.0 - w + gp
        else:
            x = ax - w / 2.0
        self.version = _Bag(img=img, size=img.size, topleft=(int(round(x)), int(round(bottom - img.height))))

    # ---- 起動時の表示 (中央に大きくシステム名とバージョン) ----
    def _build_splash(self):
        self.splash = None
        if not C.HUD_SPLASH_SEC or float(C.HUD_SPLASH_SEC) <= 0:
            return
        mult = self.mult.get('notice', 1.0)
        c = tuple(C.HUD_SPLASH_COLOR)
        op = C.HUD_SPLASH_OPACITY
        title, _ = self._static_text(APP_NAME, float(C.HUD_SPLASH_TITLE_PX) * mult, c, False, op)
        sub, _ = self._static_text('VERSION {}   (BASE: STEAM-VR-WHEEL {})'.format(APP_VERSION, APP_BASE_VERSION),
                                   float(C.HUD_SPLASH_SUB_PX) * mult, c, False, op)
        gap = int(round(C.HUD_SPLASH_SUB_PX * 0.6 * mult))
        pa = _hud_clamp(C.HUD_SPLASH_PANEL_ALPHA, 0.0, 1.0)
        m = int(round(C.HUD_SPLASH_SUB_PX * 0.8 * mult)) if pa > 0 else 0       # 文字の周りの板の余白
        w = max(title.width, sub.width) + 2 * m
        h = title.height + gap + sub.height + 2 * m
        img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        if pa > 0:
            # 後ろの HUD の部品 (この層の下に描かれる) や明るい景色を隠す濃い板
            img.alpha_composite(Image.new('RGBA', img.size, tuple(C.HUD_PANEL_COLOR[:3]) + (int(round(255 * pa)),)))
        _hud_blit_ko(img, title, ((w - title.width) // 2, m))
        _hud_blit_ko(img, sub, ((w - sub.width) // 2, m + title.height + gap))
        if C.HUD_SPLASH_OFFSET is not None:
            cx = C.HUD_SPLASH_OFFSET[0] / self.mpp
            cy = -C.HUD_SPLASH_OFFSET[1] / self.mpp
        else:
            # 自動: 左右は窓の真ん中、上下はバージョン表記の下端～通知の1段目の上端の真ん中 (他の部品と重ならない空き)
            wl, wt, wr, wb = self.window
            cx = (wl + wr) / 2.0
            top = (self.version.topleft[1] + self.version.size[1]) if self.version is not None else wt
            low = min(r.topleft[1] for r in self.row_geo) if self.row_geo else 0
            cy = (top + low) / 2.0 if low - top >= h else (wt + wb) / 2.0
            if self.table:
                cx, cy = 0.0, 0.0             # 0.1.60: 窓の真ん中 (十字線の上。起動の数秒だけ)
        self.splash = _Bag(img=img, size=img.size, topleft=(int(round(cx - w / 2.0)), int(round(cy - h / 2.0))))
        self.bootbar = None
        if C.HUD_BOOT_SEQUENCE:                 # 0.1.62: 起動の流れのバー (ロゴのすぐ下。絵は HudPlateOverlay._render_bootbar)
            bw = int(round(max(float(C.HUD_BOOT_BAR_W_PX) * mult, w)))
            bh = max(4, int(round(float(C.HUD_BOOT_BAR_H_PX) * mult)))
            self.bootbar = _Bag(size=(bw, bh), topleft=(int(round(cx - bw / 2.0)), int(round(cy + h / 2.0 + gap))))

    # ---- デバッグログ (操作インジゲータの上、左揃え) ----
    def _build_log(self):
        """
        ログの場所を取る。普通 (self.log) と大きく (self.log_large) の2つ。どちらも同じ場所に重ねて取り、片方だけ出す。
        行数ぶんの高さを最初から確保し (行が増えても板の大きさは変わらない)、
        文字の左端を操作インジゲータの部品の左端 (ゲージの枠線) にそろえ、下端をインジゲータの薄板の上に置く。
        HUD_LOG_LINES = None なら、上端がバージョン表記 (右上の端) の高さを越えない行数にする (大きくは行数が減る)。
        幅は HUD_LOG_WIDTH_PX (None = 通知の列の手前まで)。
        """
        self.log = None
        self.log_large = None
        self.logs = []
        if not C.HUD_LOG_ENABLED:
            return
        mult = self.mult.get('log', 1.0)
        ind = self.ind
        left = ind.topleft[0] + ind.content_pad
        ind_top = ind.topleft[1] + ind.content_pad - ind.panel_m      # インジゲータの薄板の上端
        panel_m = max(self.panel_m, int(round(4 * mult))) if (self.panel_on and C.HUD_LOG_PANEL) else 0
        glow_pad = hud_glow_pad() if C.HUD_LOG_GLOW else 0
        p = panel_m + glow_pad + 1
        gap = int(round(float(C.HUD_LOG_GAP_PX) * mult))
        bottom = ind_top - gap - panel_m
        # 自動の幅: 通知の列 (段の薄板) の左端の手前まで
        if self.row_geo:
            notice_left = min(r.topleft[0] for r in self.row_geo)
        else:
            notice_left = int(round((C.HUD_NOTICE_OFFSET[0]) / self.mpp))
        auto_w = notice_left - gap * 2 - panel_m - left
        if C.HUD_LOG_WIDTH_PX is None:
            text_w = auto_w
        else:
            text_w = int(round(float(C.HUD_LOG_WIDTH_PX) * mult))
        text_w = max(64, text_w)
        if self.version is not None:
            top_limit = self.version.topleft[1] + hud_glow_pad()       # バージョン表記の文字の上端あたり
        else:
            top_limit = None
        try:
            self.assets.fonts.font_for_char(u'\u3042', float(C.HUD_LOG_FONT_PX) * mult)    # 日本語のフォントを先に読んでおく
        except Exception:
            pass
        tbl = None
        if self.table and 'log' in C.HUD_PART_POS_DEG:
            # 0.1.60: 置き場所と大きさは配置表 (HUD_PART_POS_DEG['log'] が中心、HUD_LOG_SIZE_M が外形)
            tcx, tcy = self._deg2px(C.HUD_PART_POS_DEG['log'])
            tbl = (tcx, tcy, float(C.HUD_LOG_SIZE_M[0]) / self.mpp_real, float(C.HUD_LOG_SIZE_M[1]) / self.mpp_real)
        for scale in (1.0, max(0.5, float(C.HUD_LOG_LARGE_SCALE))):
            g = _Bag()
            g.font_px = max(4.0, float(C.HUD_LOG_FONT_PX) * mult * scale)
            g.pitch = max(4, int(round(g.font_px * float(C.HUD_LOG_LINE_PITCH))))
            g.text_w = text_w
            g.panel_m = panel_m
            g.glow_pad = glow_pad
            g.text_xy = (p, p)                    # 層の中で、1行目の左上
            if C.HUD_LOG_LINES is not None:
                n = int(round(int(C.HUD_LOG_LINES) / scale))
            elif top_limit is not None:
                n = int((bottom - top_limit + glow_pad) // g.pitch)
            else:
                n = int(8 / scale)
            g.n_lines = max(2, n)
            g.size = (g.text_w + 2 * p, g.n_lines * g.pitch + 2 * p)
            off = [float(v) for v in C.HUD_LOG_OFFSET_PX][:2]
            g.topleft = (int(left - p + round(off[0] * mult)), int(bottom - g.n_lines * g.pitch - p - round(off[1] * mult)))
            if tbl is not None:
                g.text_w = max(64, int(tbl[2] - 2 * p))
                n = int(C.HUD_LOG_LINES / scale) if C.HUD_LOG_LINES is not None else int((tbl[3] - 2 * p) // g.pitch)
                g.n_lines = max(2, n)
                g.size = (g.text_w + 2 * p, g.n_lines * g.pitch + 2 * p)
                g.topleft = (int(round(tbl[0] - g.size[0] / 2.0 + off[0] * mult)),
                             int(round(tbl[1] - g.size[1] / 2.0 - off[1] * mult)))
            self.logs.append(g)
        self.log, self.log_large = self.logs[0], self.logs[1]

    # ---- 板(窓) ----
    def _geos(self):
        extra = [x for x in [self.version] + list(self.logs) + [self.splash, getattr(self, 'bootbar', None)] if x is not None]
        return [self.ind] + self.texts + self.row_geo + extra

    def _build_window(self):
        rects = []
        for geo in self._geos():
            tl = geo.topleft
            sz = geo.size
            rects.append((tl[0], tl[1], tl[0] + sz[0], tl[1] + sz[1]))
        # 0.1.16: HUD の中心 = ふだん見える部品 (操作インジゲータ・ログ・デバッグ用でない通知の段) をまとめた四角の真ん中
        skip = tuple(str(v) for v in (C.HUD_CENTER_CORE_SKIP or ()))
        core = [self.ind] + list(self.logs)
        for i, g in enumerate(self.row_geo):
            rid = str(self.rows[i].get('id', '')) if i < len(self.rows) else ''
            if not (skip and rid.startswith(skip)):
                core.append(g)
        cr = [(g.topleft[0], g.topleft[1], g.topleft[0] + g.size[0], g.topleft[1] + g.size[1]) for g in core if g is not None]
        core_center = None
        if cr:
            core_center = ((min(r[0] for r in cr) + max(r[2] for r in cr)) / 2.0,
                           (min(r[1] for r in cr) + max(r[3] for r in cr)) / 2.0)
        if self.table:
            # 0.1.60: 板 (部品を並べる面) は基準点 (= 十字線) のまわりで上下左右とも対称 (ユーザーの前提)。
            # HUD_BOARD_BASE_M (と覗く窓) を最小に、部品 + 余白 (HUD_PLATE_MARGIN_PX) が入るまで広げる。HUD の中心も基準点。
            # 覗く窓 (clip_w x clip_h) は板の中心に置き、'far' / 'fakefar' の切り取りに使う (HudPlateOverlay._far_clip)。
            # デバッグ用・文字テスト用の段 (HUD_CENTER_CORE_SKIP) は板の大きさに数えない (数えると板が下と右へ大きく広がる)。
            # 出したときは CRUISE の下に積まれ、板からはみ出す分は切れる
            rects = [(g.topleft[0], g.topleft[1], g.topleft[0] + g.size[0], g.topleft[1] + g.size[1]) for g in core if g is not None]
            rects += [(g.topleft[0], g.topleft[1], g.topleft[0] + g.size[0], g.topleft[1] + g.size[1])
                      for g in [self.version, self.splash] + list(self.texts) if g is not None]
            mg = max(0, int(round(C.HUD_PLATE_MARGIN_PX * self.ss)))
            ws = float(C.HUD_WINDOW_SCALE)
            self.set_clip(ws, float(C.HUD_WINDOW_WIDTH_SCALE))
            hw = max(float(C.HUD_BOARD_BASE_M[0]) / 2.0 / self.mpp_real, self.clip_w / 2.0,
                     max(max(-r[0], r[2]) for r in rects) + mg)
            hh = max(float(C.HUD_BOARD_BASE_M[1]) / 2.0 / self.mpp_real, self.clip_h / 2.0,
                     max(max(-r[1], r[3]) for r in rects) + mg)
            hw, hh = int(math.ceil(hw)), int(math.ceil(hh))
            wl, wr, wt, wb = -hw, hw, -hh, hh
            core_center = (0.0, 0.0)
        elif C.HUD_PLATE_SIZE_M is None:
            mg = max(0, int(round(C.HUD_PLATE_MARGIN_PX * self.ss)))
            mx = mg + self.extra_margin_x
            wl = min(r[0] for r in rects) - mx
            wt = min(r[1] for r in rects) - mg
            wr = max(r[2] for r in rects) + mx
            wb = max(r[3] for r in rects) + mg
            if C.HUD_PLATE_CENTER_ON_CORE and core_center is not None:
                # 0.1.17: 窓を十字線 (HUD の中心) のまわりに対称に広げる。部品の位置は変えない
                ccx, ccy = int(round(core_center[0])), int(round(core_center[1]))
                hw = max(ccx - wl, wr - ccx)
                hh = max(ccy - wt, wb - ccy)
                wl, wr = ccx - hw, ccx + hw
                wt, wb = ccy - hh, ccy + hh
                core_center = (float(ccx), float(ccy))
        else:
            pw = max(8, int(round(C.HUD_PLATE_SIZE_M[0] / self.mpp)))
            ph = max(8, int(round(C.HUD_PLATE_SIZE_M[1] / self.mpp)))
            wl, wt = -(pw // 2), -(ph // 2)
            wr, wb = wl + pw, wt + ph
        self.window = (wl, wt, wr, wb)
        self.plate_w = wr - wl
        self.plate_h = wb - wt
        if not self.table:
            self.clip_w, self.clip_h = self.plate_w, self.plate_h      # 0.1.59 まで: 覗く窓 = 板
        self.window_center = ((wl + wr) / 2.0, (wt + wb) / 2.0)
        self.core_center = core_center if core_center is not None else self.window_center
        for geo in self._geos():
            geo.base = (geo.topleft[0] - wl, geo.topleft[1] - wt)
