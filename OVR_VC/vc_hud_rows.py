# -*- coding: utf-8 -*-
"""
OVR_VC/vc_hud_rows.py ― HUD の通知の段の定義 (hud_row_* / hud_text_*。段を足すときに書き換える所)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import time

from OVR_VC import vc_config as C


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
        return out, ["hud.indicators は一覧 ([...]) です ({})".format(type(raw).__name__)]
    for i, d in enumerate(raw):
        if not isinstance(d, dict):
            warns.append("hud.indicators の {} 番目は {{...}} ではないので飛ばします".format(i + 1))
            continue
        label = str(d.get('label') or '').replace('\\n', ' ').replace('\n', ' ').strip().upper()
        if not label:
            warns.append("hud.indicators の {} 番目に label が無いので飛ばします".format(i + 1))
            continue
        btns = d.get('buttons', [])
        if isinstance(btns, int) and not isinstance(btns, bool):
            btns = [btns]
        if not isinstance(btns, list):
            btns = []
        btns = [b for b in btns if isinstance(b, int) and not isinstance(b, bool) and 1 <= b <= 128]
        mode = d.get('mode', 'pulse')
        if mode not in HUD_IND_MODES:
            warns.append("hud.indicators の {} の mode は {} のどれか ({!r})。pulse にします".format(label, ' / '.join(HUD_IND_MODES), mode))
            mode = 'pulse'
        try:
            sec = max(0.0, min(60.0, float(d.get('sec', C.HUD_IND_SEC))))
        except (TypeError, ValueError):
            sec = float(C.HUD_IND_SEC)
        key = str(d.get('id') or label).strip().upper()
        out.append({'key': key, 'label': label, 'buttons': btns, 'mode': mode, 'sec': sec})
    if len(out) > int(C.HUD_IND_SLOTS):
        warns.append("hud.indicators は {} 個まで出せます (HUD_IND_SLOTS)。{} 個目からは出ません".format(int(C.HUD_IND_SLOTS), int(C.HUD_IND_SLOTS) + 1))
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


def hud_text_clock(v):
    """現在時刻 (HUD_CLOCK_FORMAT)。秒が変わったときだけ文字が変わるので、描き直しは 1 秒に 1 回増えるだけ。"""
    now = time.time()
    t = time.strftime(C.HUD_CLOCK_FORMAT, time.localtime(now))
    if C.HUD_CLOCK_TENTHS:
        t += '.{}'.format(int((now % 1.0) * 10.0) % 10)
    return t


def hud_row_clock():
    """現在時刻の段 (いつも出す)。幅は '00:00:00' 分で固定。"""
    return {'id': 'clock', 'on': ['sig:always'],
            'parts': [{'text_fn': hud_text_clock, 'reserve': '00:00:00.0' if C.HUD_CLOCK_TENTHS else '00:00:00',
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
