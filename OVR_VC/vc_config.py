# -*- coding: utf-8 -*-
"""
OVR_VC/vc_config.py ― SteamVR Virtual Cockpit の [CONFIG] 変数 (ユーザーが変える設定) の置き場所 (0.1.74 で _joystick.py から移した)

■ この説明は、後でこのファイルを触る人 / 他の LLM・チャット向け
  - ここは「値を置くだけ」のファイル。処理 (関数・クラス) は書かない。Python 3.5 (f 文字列・型注釈なし)、CRLF。
  - 読む側 (_joystick.py など) は  from OVR_VC import vc_config as C  として、使う場所で C.名前 と書く。
    from OVR_VC.vc_config import 名前  は禁止 (その時点の値のコピーになり、あとから apply_startup_settings などが
    書き換えても、読む側に届かない)。tools/check_stub_import.py がこの通り道を確かめる。
  - 書き換えるときも C.名前 = 値 (または setattr(C, 名前, 値))。_joystick.py の globals() では書かない。
  - 設定の一覧 (vc_settings.py の表) の var 列の名前は、ここにある名前。表と値の食い違いは tools/check_settings.py が見る。
  - HUD_NOTICE_ROWS だけは値を作る関数が _joystick.py にあるので、ここは None。_joystick.py を読むときに入る。
  - 変数の頭の "# [CONFIG]" の印は残してある (ユーザー用の変数の目印)。
"""
import os

from OVR_VC import vc_paths as _P     # (0.1.81) 一時ファイルの置き場 temp/ を決める (os だけを使う一番下の層)

# スティック(右コントローラー)の姿勢の扱い
JOY_LEGACY_SCALING = False          # [CONFIG] True: 旧計算(角度×sin(θ/2))に戻す。新旧の比較用
JOY_ALIGN_TO_GRAB_HEADING = False  # [CONFIG] True: つかんだ瞬間のコントローラーの向きに軸をそろえる (プレイエリアの向きに依存しない)

# --- HUD板(1枚の板)の位置と大きさ -------------------------------------------------
# 基準点 = 下の「操作インジゲータ」「通知インジゲータ」の位置を測る原点。z が板の奥行き位置 (頭からの距離)。
HUD_PLATE_POS = (0.0, -0.13, -0.55)        # [CONFIG] 基準点 (x, y, z) [m]。y を上げると HUD 全体が上へ (前回 -0.225 は低すぎた)
                                           #   0.1.60: x を 0.02 から 0 に (左右の真ん中)。x, y を使うのは HUD_CENTER = 'low' のときだけ。
                                           #   'eye' のときは基準点を基準の目の真正面に置く (z だけ使う)
HUD_CENTER = 'eye'                         # [CONFIG] (0.1.14) HUD の中心の位置。Y キーで切り替え:
                                           #   'eye' (0.1.60 から既定) = 窓の中心 (十字線) を基準の目の真正面に合わせる (SACC と同じ。
                                           #         ユーザーの決定: HUD の基準は目の高さ。基準点・窓の中心・十字線が前後の一直線に並ぶ)
                                           #   'low' = HUD_PLATE_POS のまま (目より下。フラットのゲームの画面にかぶりにくい。オプション)
HUD_RECENTER_ENABLED = False              # [CONFIG] (0.1.61) RECENTER (H キー / コンフィグの POSITION ▸ RECENTER) で、今の頭の位置を基準の目にするか。
                                           #   ユーザーの決定 (2026-12-05): 自動で左右・上下を頭に合わせるのはやめ、手で合わせる (HUD UP / DOWN、
                                           #   VC コンソールの「HUD の上下」)。False のときは保存した基準の目も使わない (シート座標の原点が基準の目)。
                                           #   コンフィグの POSITION の 2 番は POS RESET になる
HUD_CENTER_LOW_ADJUST_M = (0.0, 0.0)       # [CONFIG] 'low' のときの微調整 (右, 上) [m]。, / . キーで探した値をここに書く
HUD_CENTER_EYE_ADJUST_M = (0.0, 0.0)       # [CONFIG] 'eye' のときの微調整 (右, 上) [m]。同上
HUD_PLATE_CENTER_ON_CORE = False           # [CONFIG] (0.1.17) True = 窓を HUD の中心 (十字線) を真ん中にした対称の大きさにする (HUD_PLATE_SIZE_M = None のとき)。False = 中身ぎりぎりの窓 (0.1.16 まで)
HUD_CENTER_CORE_SKIP = ('dbg_', 'font_')   # [CONFIG] (0.1.16) HUD の中心を決めるときに数えない通知の段 (id がこの文字で始まる段。デバッグ用・文字テスト用)
HUD_CENTER_NUDGE_M = 0.005                 # [CONFIG] , / . キー1回で上下に動かす量 [m] (0.55m 先なら約 0.5°)
HUD_SCALE = 0.85                            # [CONFIG] HUD全体の大きさの倍率 (基準点を中心に、部品も間隔もまとめて拡大縮小)
HUD_METERS_PER_PIXEL = 0.12 / 512.0        # [CONFIG] 1px の実寸 [m] (HUD_SCALE=1.0 のとき)
HUD_PLATE_SIZE_M = None                    # [CONFIG] 板(窓)の大きさ (幅, 高さ)[m]。None = 中身に合わせて自動。数値にすると窓の外ははみ出さず切れる
HUD_PLATE_MARGIN_PX = 48                   # [CONFIG] 窓の大きさが自動のとき、中身の周囲に足す余白 [px]。奥行き表示で絵が動ける範囲 (窓の外は切れる)

# --- (0.1.60) 配置表による置き方 ---------------------------------------------------------
# 「基準点から動かない盤の土台」(板) に部品を置く。基準点 = 板の中心 = 覗く窓の中心 = 十字線。
# 部品の位置は度 (HUD_PART_POS_DEG)。板の上の位置は 右 x = d * tan(水平角)、上 y = d * tan(垂直角) (d = 基準の目から板まで、既定 0.55 m)。
# HUD_SCALE を変えても、部品の向き (角度) は変わらない。
# ※ 呼び方 (2026-12-03、ユーザーと確認): 「板」= 0.55 m 先の部品を並べる面 (正方形)。「覗く窓」= 目のすぐ手前の覗く枠
#   (FAR の切り取りの基準)。「遠くの HUD」= 板の絵を 20 m 先にあるように見せたもの (覗いた先の景色)。
#   0.1.59 までは板と窓が同じ四角だった。'table' では板 (大きい) と窓 (今までの大きさ) を分ける。
HUD_LAYOUT = 'table'                       # [CONFIG] 'table' (既定) = 下の HUD_PART_POS_DEG に置き、窓を基準点のまわりで対称にする /
                                           #   'auto' = 0.1.59 までの置き方 (HUD_INDICATOR_OFFSET と HUD_NOTICE_OFFSET から並べ、窓は中身の大きさ)
HUD_BOARD_BASE_M = (0.438, 0.438)          # [CONFIG] 'table' の板 (部品を並べる盤の土台。0.55 m 先の面) の元の大きさ (幅, 高さ) [m、実寸]。
                                           #   Blender の土台の対称スペース (0.536 x 0.463) の幅で正方形 (テクスチャも正方形。ユーザーの決定
                                           #   2026-12-03)。部品と余白 (HUD_PLATE_MARGIN_PX) が入らないときは、対称のまま自動で広げる。
                                           #   覗く窓より小さくはしない。板の大きさは覗く窓に合わせて決まるもので、設定にはしない
                                           #   0.1.60 (実機テストの後): 0.536 → 0.438 (覗く窓の幅の正方形)。0.536 だと板が 4036 x 4036 px になり、
                                           #   描き直しが 0.1.59 より約 4 割重かった (テストキットで計測)。倍率 0.7 で部品は 0.438 に入る
                                           #   (窓を機種に合わせて小さくするときは、板の上の部品の位置を微調整する予定)
HUD_WINDOW_BASE_M = (0.438, 0.391)         # [CONFIG] 'table' の覗く窓の元の大きさ (幅, 高さ) [m、0.55 m 先の面に写した大きさ]。0.1.59 までの窓と同じ。
                                           #   「覗く窓」= ユーザーの言う、目のすぐ手前の覗く枠。'far' / 'fakefar' は、目からこの窓を通して
                                           #   見える範囲だけ遠くの HUD を描く (外は切れる)。頭を動かすと視差で板の別の所が見えるので、
                                           #   窓より大きい板の全体を見渡せる。窓の中心は基準点 (= 十字線) で、上下左右とも対称。
                                           #   コードでは窓を板の面に写して持つ (目から見た角度が同じなので切り取りも同じ)
HUD_WINDOW_SCALE = 1.0                     # [CONFIG] 覗く窓の全体の大きさ (縦横まとめての倍率)。'hud.window_scale' (プロファイル・GUI・コンフィグ POSITION ▸ HUD ▸ WIN SIZE)。ユーザーの決定: 配置で設定にするのは
                                           #   窓の大きさだけで、「全体」と「横」の 2 つに分ける (設計を簡単にするため)。機種に合わせて小さくする用
HUD_WINDOW_WIDTH_SCALE = 1.0               # [CONFIG] 覗く窓の横の大きさ (横幅だけに掛ける倍率。全体の倍率の上に掛ける)。'hud.window_width_scale' (WIN WIDTH)。
                                           #   どちらも実行中にその場で変わる (切り取りの四角とふちの線だけが変わり、板・部品の角度・倍率は変わらない)。
                                           #   起動時の大きさはログに出る
HUD_PART_POS_DEG = {                       # [CONFIG] 'table' の部品の中心の向き (水平角 右+, 垂直角 上+) [度]。基準の目から見た角度。
                                           #   ユーザーの決定 (2026-12-03): 配置は度で書く。板の距離 (HUD_PLATE_POS の z) を変えても角度は保つ。
                                           #   値は配置表 2026-12-03 (確定版) の実寸を atan(実寸 / 0.55 m) で度にしたもの。キーは部品の名前か通知の段の id
    'indicator': (-13.65, -10.50),         #   操作インジゲータ。0.1.60: 実機の写真 (ユーザー 2026-12-03) で外に見えたので、×0.7 の後で 1° 内側へ (表は -15.08)
    'log': (-17.44, 14.30),                #   デバッグログ。大きさは HUD_LOG_SIZE_M
    'clock': (-15.11, -5.05),              #   時計の段。0.1.60: 実機 (ユーザー 2026-12-03 23:07) でインジゲータと時計を SACC に合わせて上へ。×0.7 の後で 2° 上 (表は -7.91 / -13.36)
    'B': (14.24, 1.49),                    #   B の段 (BRAKE / MNVR)。0.1.60: 右の列は ×0.7 の後で 0.5° 内側へ (表は 14.95。写真で SACC のラダーの端より外)
    'cruise': (14.24, -2.53),              #   CRUISE の段 (表は 14.95)
    'cfg': (0.0, -8.6),                    #   コンフィグの段。0.1.60: クロスヘアの真下へ (ユーザー 2026-12-03 の案。HUD_PART_ANGLE_SCALE 0.7 を
                                           #   掛けて約 -6°)。配置表の位置は (15.25, 20.88)。動かすときはこの 1 行だけ書き換える
    'version': (15.68, 18.07),             #   版の表記 (表は 16.39)
    'dbg_top': (0.0, 27.0),                #   0.1.61: デバッグ用の段 (十字キーの数値) の積み始め (いちばん上の段の上端の真ん中)。十字線の上の空き
    'dbg_low': (-5.5, -17.5),              #   0.1.61: デバッグ用の段 (トリガーの区間・パネルの階層・フォントの確かめ) の積み始め。コンフィグの段の下
                                           #   (少し左へ: パネルの階層の段が長く、右の通知の段にかかるため)
}
HUD_BANK_SCALE = True                      # [CONFIG] (0.1.61) クロスヘアの下にバンク角の目盛り (十字線を中心にした弧の上の短い線) を出す。
                                           #   ユーザー 2026-12-05: SACC の目盛り。機体の角度をつかみやすくする目安。指す印 (△) は動かせないので出さない
HUD_BANK_MARKS = [                         # [CONFIG] (0.1.64) 目盛りの表 (角度 [度、左右対称], 長さ 'short'/'mid'/'long', 出す条件 None=常時 / 'wide'=hud.bank_wide のとき)。
    (0, 'long', None),                     #   正本は Muse #172/002 (2026-12-08): 実機の写真の SACC (紫) を測って ±5・±15・±30・±45° の 9 本。
    (5, 'short', None),                    #   線は弧 (半径 = HUD_BANK_RADIUS_DEG) から外向き、弧に垂直。指す印 (▽) は出さない。
    (15, 'mid', None),                     #   0.1.64 までの (10, 20, 30) / (10, 30) / ±10° の 3 本線は SACC と合わなかった (本人 12-08 の実機 3 回)
    (30, 'mid', None),
    (45, 'mid', 'wide'),                   #   45° は右の通知の段と左のインジゲータにかかる → hud.bank_wide のときだけ、操作インジゲータを左下へ
]
HUD_BANK_WIDE = False                      # [CONFIG] (0.1.61) True = 条件 'wide' の目盛り (45°) も出す。プロファイルの 'hud.bank_wide' (HUD REBOOT で効く)
HUD_BANK_TICK_M = {'short': 0.0062, 'mid': 0.0085, 'long': 0.0108}   # [CONFIG] (0.1.61) 線の長さ [m、0.55 m 先の実寸]。0.1.64: 中は写真からの推定 (Muse #172)。
                                           #   0.1.64: 弧と同じく ×0.77 (前は 0.008 / 0.011 / 0.014)。本人 12-09: サイズ感を本家に合わせて小さめに
HUD_BANK_LINE_PX = 4                       # [CONFIG] (0.1.61) 線の太さ [px] (2026-12-06: 景色に埋もれるので 3 → 4)
HUD_BANK_OUTLINE_PX = 2                    # [CONFIG] (0.1.61) 線の裏の暗い縁の太さ [px] (片側)。0 = 縁なし。明るい景色でも線が見えるように
HUD_BANK_OUTLINE_ALPHA = 0.7               # [CONFIG] (0.1.61) 暗い縁の濃さ (0〜1)
HUD_BANK_RADIUS_DEG = 11.8                 # [CONFIG] (0.1.64) 弧の半径 = 十字線から弧のいちばん下までの角度 [度、×HUD_PART_ANGLE_SCALE の前]。'hud.bank_radius_deg' (HUD REBOOT)
                                           #   0.1.61 は -15、0.1.64 で SACC に合わせて ×0.77 = 11.5、本人 12-09 の実機で少し外へ 12.0、自分で詰めた値 11.8 を既定に
HUD_INDICATOR_WIDE_DEG = (-12.7, -10.0)    # [CONFIG] (0.1.64) hud.bank_wide (45°) のときの操作インジゲータの中心 (水平, 垂直) [度、×HUD_PART_ANGLE_SCALE の前]。
                                           #   45° の線をよけて左下へ (ユーザー 12-08: 45° モードのときは動かしてよい)。12-09 実機で内側・上へ (-14.3,-13.2 → -13.8,-12.6)、本人が詰めた値 (-12.7,-10.0) を既定に
HUD_INDICATOR_WIDE_X_DEG = HUD_INDICATOR_WIDE_DEG[0]   # [CONFIG] 'hud.indicator_wide_x_deg' (HUD REBOOT)。設定は横と縦の 2 つの数
HUD_INDICATOR_WIDE_Y_DEG = HUD_INDICATOR_WIDE_DEG[1]   # [CONFIG] 'hud.indicator_wide_y_deg' (HUD REBOOT)
HUD_BANK_CENTER = True                     # [CONFIG] (0.1.61) 'hud.bank_center'。0.1.64: 真ん中 (0・±5°) も SACC の常時の目盛りになったので既定 True。False で真ん中の 3 本を消す
HUD_DEBUG_ROW_PLACE = [                    # [CONFIG] (0.1.61) 'table' でデバッグ用の段を積む場所 (id の頭, HUD_PART_POS_DEG のキー)。上から順に最初に合ったもの。
    ('dbg_trg', 'dbg_low'),                #   通知の列の下に積むと、通知の段 (HUD_IND_SLOTS) を足したぶん板からはみ出した (ユーザー 2026-12-05)ので、
    ('dbg_pnl', 'dbg_low'),                #   空いている十字線の上と下に分けて積む。段の真ん中を積み始めの水平角にそろえる
    ('font_', 'dbg_top'),                  #   フォントの確かめは十字線の上 (下は覗く窓の外に出るため)
    ('dbg_', 'dbg_top'),
]
HUD_PART_ANGLE_SCALE = 0.7                 # [CONFIG] HUD_PART_POS_DEG の角度に一律に掛ける倍率 (部品の密度)。1.0 = 配置表のまま /
                                           #   小さいほど部品が十字線の方へ寄る (大きさは変えない)。ユーザーの実機の所感 (2026-12-03、VRChat の SACC):
                                           #   配置表の ±15° は SACC 自身の部品 (約 ±10°) より外側に見える → 0.7 から試す
HUD_LOG_SIZE_M = (0.1321, 0.1195)          # [CONFIG] 'table' のデバッグログの大きさ (幅, 高さ) [m、実寸]。行数はこの高さに入る数
HUD_CFG_VERSION_REF = 'abs'                # [CONFIG] 'table' のコンフィグの段と版の表記の置き方 (#145/026 の決定: 絶対角度が主、B 基準は補助):
                                           #   'abs' (既定) = HUD_PART_POS_DEG の位置 (配置表の絶対の角度)
                                           #   'b_top' = B の段の上端から HUD_ABOVE_B_M の間隔で上に置く (B の大きさが変わってもついてくる)
HUD_ABOVE_B_M = {                          # [CONFIG] 'b_top' のときの (B の中心から右へのずれ, B の上端からその部品の下端までの間隔) [m、実寸]
    'version': (0.0149, 0.1485),
    'cfg': (0.0030, 0.1774),
}
HUD_ROW_OWN_PLACE_IDS = ('cfg', 'clock')   # [CONFIG] 'table' で、通知の列 (B → CRUISE → その下に積む段) に数えない段の id。
                                           #   HUD_PART_POS_DEG に無い段 (デバッグ用など) は、列のいちばん下の段の下に左揃えで積む
HUD_LAYOUT_LOG = True                      # [CONFIG] 'table' のとき、起動時に窓の大きさと部品の中心をコンソールに 1 行で出す
# --- 画質 (解像度となめらかさ) ---------------------------------------------------------
# HUD は3段階で描く: 内部の絵 (HUD_RENDER_SCALE 倍の細かさ) → 縮小・拡大して出力テクスチャへ → SteamVR が画面へ。
# 縮小するときはミップマップ (前もって作った 1/2, 1/4... の絵) を使うので、小さく描いてもガビガビ・ちらつきが出にくい。
HUD_RENDER_SCALE = 1.5                     # [CONFIG] 内部の絵の細かさ。1.0 = 以前と同じ / 1.5 / 2.0 = 縦横2倍 (文字や線がなめらか)。
                                           #          上げるほど CPU の仕事が増える (スティックを動かしている間、1フレームあたり
                                           #          1.0 で約2ms / 1.5 で約4ms / 2.0 で約7ms の目安。操縦の反応が重くなったら下げる)
                                           #          px で書く設定 (段の高さなど) は 1.0 のときの値のままでよい (自動で掛ける)
HUD_TEXTURE_SCALE = None                   # [CONFIG] SteamVR に渡すテクスチャの解像度。None = 自動 (ヘッドセットの画素の細かさに合わせる)
                                           #          数値なら 1px(HUD_RENDER_SCALE=1.0 のとき) あたりの倍率 (1.0 = 以前の 1.0 と同じ)
HUD_TEXTURE_OVERSAMPLE = 2.0               # [CONFIG] 自動のときの余裕。必要な画素の何倍にするか。ぼやけて見えるなら上げる (2.0～3.0)
HUD_MIPMAP_MAX_LEVEL = 1                   # [CONFIG] 縮小用の絵を何段まで使うか。1 = 1/2 まで (くっきり) / 2 = 1/4 まで / 0 = 使わない (ガビガビ)
HUD_OPACITY = 0.85                         # [CONFIG] (AC風テスト。元は 0.65) HUD (線・文字・記号) の不透明度。SACC 風に少し透かす。0.8～1.0
                                           #          薄板 (HUD_PANEL_ALPHA) とデバッグ用の縦線は、この値では薄くならない
HUD_SOFTNESS = 0.15                         # [CONFIG] 縮小したときのやわらかさ。0 = いちばんくっきり / 0.25 = 少しやわらか / 0.5 = やわらか
                                           #          (小さく見えるほど自動でなめらかになる。その上に足すぼかしの量)
HUD_WINDOW_EDGE_PX = 8                      # [CONFIG] 板(表示枠)の左右の端に描く縦線の太さ [px]。0 = 描かない
HUD_WINDOW_EDGE_COLOR = (24, 24, 24, 255)   # [CONFIG] その縦線の色 (r, g, b, a) 黒～黒に近い灰色
HUD_WINDOW_EDGE_INNER_COLOR = (96, 96, 96, 255)   # [CONFIG] 縦線のすぐ内側に足す細い線 (太さは半分) の色。None = 描かない
HUD_MAX_FPS = 120.0                        # [CONFIG] HUD を描き直す最大回数 [回/秒] (画面の更新が分からないときの上限)
HUD_OVERLAY_SORT_ORDER = 1000000            # [CONFIG] HUD の描画順の番号。大きいほど他のオーバーレイより上に描かれる。
                                           #          他のオーバーレイに隠れるなら、さらに大きくする (最大 4294967294)
HUD_THREADED = True                        # [CONFIG] True = HUD を専用の処理(スレッド)で、画面の更新(vsync)ごとに1回描く。
                                           #          操縦の処理のタイミングに左右されないので、頭を動かしたときのかくつきが減る
HUD_RENDER_AFTER_VSYNC_SEC = 0.001         # [CONFIG] vsync の何秒後に描き始めるか (専用スレッドのとき)

# --- 色 (下の通知の段でも使うので、先に定義しておく) -------------------------------------
HUD_COLOR_GREEN = (130, 255, 180, 255)      # [CONFIG] 通常のHUDの緑 (AC風テスト: ミント。元は (0, 255, 42, 255))
HUD_COLOR_YELLOW = (221, 204, 52, 255)     # [CONFIG] 黄色 (Bmark.png と同じ色)
HUD_BAR_COLOR_NORMAL = (130, 255, 180)     # [CONFIG] (AC風テスト。元は None) スロットルバーの通常色 (r, g, b)。None = throttlebar_pixel.png の色
HUD_BAR_COLOR_YELLOW = (206, 206, 39)      # [CONFIG] スロットルバーが黄色のときの色 (#CECE27)
HUD_BAR_YELLOW_WHEN = ['sig:cece27', 'sig:throttle_over_limit']   # [CONFIG] バーを黄色にする条件 (信号の名前のリスト。どれか1つで黄色)

# --- 操作インジゲータ (スロットルゲージ + ボックス + 十字 + yaw線) -----------------------
HUD_INDICATOR_OFFSET = (-0.13, -0.035)     # [CONFIG] 中心の位置 (基準点から 右, 上) [m]
HUD_INDICATOR_PANEL_PAD_PX = 12            # [CONFIG] 操作インジゲータの薄板の、部品の周りの余白 [px] (通知の段は HUD_PANEL_MARGIN_PX)

# --- デバッグログ (操作インジゲータの上、左揃え。SACC のログ表示のようなもの) -----------------------
# コンソール (CMD) に print した文字を、そのまま HUD にも出す (コンソールの表示はログとして残る)。
# 新しい行ほど下 (操作インジゲータのすぐ上)。古い行は上へ押し出され、HUD_LOG_HOLD_SEC で消える。
# Hornet フォントは大文字だけで '[' ']' なども無い。Hornet に無い文字は HUD_LOG_FONT_JP で描く。
# 英数字は HUD_LOG_FONT (Hornet)、日本語などは HUD_LOG_FONT_JP (Windows の日本語フォント) で描く。
# コンソールの L キー (コマンド 'hud_log_toggle') でログの行を隠す / 出す。プログラムからは hud_log('文字')。
HUD_LOG_ENABLED = True                     # [CONFIG] HUD にデバッグログを出すか
HUD_LOG_CAPTURE_PRINT = True               # [CONFIG] True = print した文字を全部 HUD にも出す / False = hud_log() で送ったものだけ
HUD_LOG_CAPTURE_STDERR = False             # [CONFIG] エラーの出力 (Python のエラーの詳細など) も HUD に出す
HUD_LOG_LINES = None                       # [CONFIG] 表示する行数。None = 自動 (上端がバージョン表記の高さを越えない数)。
                                           #   この高さの場所を最初から取っておく (行が増えても板の大きさは変わらない)
HUD_LOG_WIDTH_PX = None                    # [CONFIG] ログの幅 [px] (HUD_RENDER_SCALE=1.0 のとき)。長い行はこの幅で折り返す。
                                           #   None = 自動 (左端から通知の列の手前まで)
HUD_LOG_FONT_PX = 30                       # [CONFIG] 文字の大きさ [px] (同)。小さいと実機では読めない (22 は読めなかった)
HUD_LOG_LINE_PITCH = 1.25                  # [CONFIG] 行の間隔 (文字の大きさの何倍)
HUD_LOG_LARGE_SCALE = 1.5                  # [CONFIG] 「大きく」表示 (L キーで 普通 → 大きく → 隠す) の文字の倍率。
                                           #   場所は普通と同じ (行数が減る)。読みたいときだけ大きくする
HUD_LOG_OPACITY = 1.0                      # [CONFIG] ログの文字の不透明度 (HUD_OPACITY の代わり。小さい文字は透かすと読めない)
HUD_LOG_GLOW = False                       # [CONFIG] ログの文字ににじみ (HUD_GLOW_* / HUD_SOFTEN_PX) を付けるか。小さい文字はぼやけるので False
HUD_LOG_PANEL_ALPHA = 0.45                 # [CONFIG] ログの裏の薄板の濃さ (HUD_PANEL_ALPHA の代わり。明るい景色の上でも読めるよう濃いめ)
HUD_LOG_GAP_PX = 10                        # [CONFIG] 操作インジゲータ (の薄板) とのすき間 [px]
HUD_LOG_HOLD_SEC = 15.0                    # [CONFIG] 1行を出しておく秒数。0 = 消さない (新しい行に押し出されるまで残る)
HUD_LOG_WRAP_MAX = 6                       # [CONFIG] 長い1回分の表示を何行まで折り返すか (超えた分は '...' で切る。0.1.12 までは 4)
HUD_LOG_CLIP = False                       # [CONFIG] (0.1.14) False = ログは HUD の窓 (板) の形で切り抜かない (頭を動かしても端で切れない)。
                                           #   遠くに見せる処理 ('fakefar') は HUD と同じ。True = 0.1.13 までと同じく窓で切り抜く
HUD_LOG_OFFSET_PX = (0, 0)                 # [CONFIG] (0.1.14) ログの置き場所を自動の位置から (右, 上) [px] ずらす (HUD_RENDER_SCALE=1.0 のとき)。
                                           #   窓の外へ出すと、窓 (と絵) がそのぶん大きくなる
HUD_LOG_SHORTEN = True                     # [CONFIG] (0.1.13) HUD に出すときだけ、括弧 () （） の中の説明を省いて短くする。コンソールは全文のまま
HUD_LOG_FONT = 'hornet_bold'               # [CONFIG] 英数字のフォント (HUD_FONT_FILES の名前)
HUD_LOG_FONT_JP = 'jp'                     # [CONFIG] 日本語などのフォント (HUD_FONT_FILES の名前)
HUD_LOG_JP_SCALE = 0.95                    # [CONFIG] 日本語の文字の大きさの倍率 (英数字と高さが合わなければ変える)
HUD_LOG_COLOR = (130, 255, 180, 255)        # [CONFIG] 通常の文字の色 (AC風テスト。元は (0, 255, 42, 255))
HUD_LOG_COLOR_RULES = [                    # [CONFIG] この文字を含む行はこの色 (上から順に最初に合ったもの)
    ('Error', (255, 90, 60, 255)),
    ('Warning', (221, 204, 52, 255)),
]
HUD_LOG_PANEL = True                       # [CONFIG] 文字の裏に薄板 (HUD_PANEL_*) を敷く (HUD_PANEL_ENABLED が True のとき)
HUD_LOG_START_MODE = 'normal'              # [CONFIG] 起動時のログの表示: 'normal' (普通) / 'large' (大きく) / 'hidden' (隠す)。L キーで順に切り替え

# --- バージョン表記 (通知の段の数段上 = HUD の右上の端。これより上には今のところ何も置かない) --------------
HUD_VERSION_SHOW = True                    # [CONFIG] 出すか
HUD_VERSION_ROWS_ABOVE = 5.0               # [CONFIG] (実機で 5 に決めた) 通知の1段目 (Bマーク) の上端から、何段ぶん上に置くか (段の高さ + すき間 を1段)
HUD_VERSION_ALIGN = 'right'                # [CONFIG] 'right' = HUD の右端に右揃え (いちばん右まで出ている部品の右端) /
                                           #   'notice' = 通知の列の揃え (HUD_NOTICE_ALIGN) に合わせる
HUD_VERSION_FONT_PX = 34                   # [CONFIG] 文字の大きさ [px] ('V0.1.1' だけなので大きめ)
HUD_VERSION_COLOR = (130, 255, 180, 255)    # [CONFIG] (AC風テスト。元は (0, 255, 42, 255))
HUD_VERSION_PANEL = True                   # [CONFIG] 裏に薄板を敷く

# --- 起動時の表示 (HUD の中央に大きくシステム名とバージョン。しばらくして消える) --------------------------
HUD_SPLASH_SEC = 5.0                       # [CONFIG] 出しておく秒数 (消える時間を含む)。0 = 出さない。コマンド 'hud_splash' でもう一度出せる
HUD_SPLASH_FADE_SEC = 1.0                  # [CONFIG] 最後の何秒で薄くしながら消すか
HUD_SPLASH_OFFSET = None                   # [CONFIG] 中心の位置 (基準点から 右, 上) [m]。None = 自動 (板の左右の真ん中、
                                           #   上下はバージョン表記の下～通知の1段目の上の空き = 他の部品と重ならない所。ログは隠れる)
HUD_SPLASH_TITLE_PX = 84                   # [CONFIG] システム名の大きさ [px]
HUD_SPLASH_SUB_PX = 34                     # [CONFIG] その下のバージョンの行の大きさ [px]
HUD_SPLASH_COLOR = (130, 255, 180, 255)     # [CONFIG] (AC風テスト。元は (0, 255, 42, 255))
HUD_SPLASH_OPACITY = 1.0                   # [CONFIG] 文字の不透明度 (HUD_OPACITY の代わり。見やすさ優先で 1.0)
HUD_SPLASH_PANEL_ALPHA = 0.75              # [CONFIG] 裏の板の濃さ。後ろの HUD の部品や明るい景色を隠して読みやすくする。0 = 板なし
HUD_SPLASH_HIDE_LOG = True                 # [CONFIG] 出している間はデバッグログを隠す (重なるため。ログの行は残っていて、消えた後に出る)
# (0.1.62 2026-12-07 本人の依頼) 起動の流れ (HUD_BOOT_SEQUENCE = True のとき。上の起動時の表示の代わり):
#   ログを流したまま、真ん中に進み具合の横のバーを出す → 途中でロゴ (システム名とバージョン) が出る →
#   バーが満タンになったら、ロゴとバーが消えながら、いつもの HUD (ゲージ・段・十字線) が出る。全体の長さは HUD_SPLASH_SEC。
#   パネルの円と斜線は HUD_BOOT_PANEL_AT から出す (それまでは項目の文字とスティックの点だけ)。エンジンをかけるたびにもう一度。
#   時刻は全体を 0〜1 にした割合で書く。
HUD_BOOT_SEQUENCE = True                   # [CONFIG] False = 0.1.61 までの起動時の表示 (ロゴだけ、ほかの部品と同時に出る)
HUD_BOOT_BAR_FULL = 0.80                   # [CONFIG] バーが満タンになる割合 (ここから、いつもの HUD が出て、ロゴとバーが消えはじめる)
HUD_BOOT_LOGO_IN = (0.25, 0.40)            # [CONFIG] ロゴが出はじめる割合と、濃くなりきる割合
HUD_BOOT_PANEL_AT = 0.50                   # [CONFIG] パネルの円と斜線を出す割合
HUD_BOOT_BAR_W_PX = 520                    # [CONFIG] バーの幅 [px] (ロゴより狭ければロゴの幅)
HUD_BOOT_BAR_H_PX = 14                     # [CONFIG] バーの高さ [px]
HUD_BOOT_BAR_STEPS = 50                    # [CONFIG] バーの伸びの段階 (描き直しの回数)
HUD_BOOT_EASE = (0.23, 1.0, 0.32, 1.0)     # [CONFIG] (0.1.65) ロゴが出るときと、ロゴとバーが消えるときの濃さの曲線 (cubic-bezier の
                                           #   x1, y1, x2, y2)。既定は強めの ease-out (最初の一瞬でほぼ見え、最後はゆっくり落ち着く。
                                           #   作業所の emilkowalski-skills の animate が出入りに挙げる値、本人 12-10)。
                                           #   None = 0.1.64 までの直線。バーの伸びは直線のまま (進み具合は一定の速さが分かりやすい)。
                                           #   見本: workspace の連絡箱 #163 と、このスレッドの「起動の流れ ease-out 見本」

# --- システム通知インジゲータ (一番上の段 = Bマーク。下へ段が増える) ------------------------
HUD_NOTICE_OFFSET = (0.13, 0.035)          # [CONFIG] 1段目(いちばん上)の中心の位置 (基準点から 右, 上) [m]
HUD_NOTICE_ROW_GAP_PX = 10                 # [CONFIG] 段と段のすき間 [px]
HUD_NOTICE_ROW_HEIGHT_PX = 64              # [CONFIG] 通知の段の高さ [px] (Bマークも文字の段もこの高さにそろえる)。段ごとの 'height' で上書きできる
HUD_NOTICE_ALIGN = 'left'                  # [CONFIG] 段の左右の揃え: 'left' (SACC と同じ) / 'center' / 'right'
HUD_NOTICE_PART_GAP_PX = 14                # [CONFIG] 1つの段の中で、部品 (例: 枠付き CRUISE と 55%) の間のすき間 [px]

HUD_BMARK_TEXT = 'MNVR'                     # [CONFIG] (0.1.40) 特殊機動の印の文字 ('MNVR' 'SNAP' など好きな文字列)。None なら元の絵 (Bmark.png) の段 (BRAKE は出ない)
HUD_BMARK_BOX = True                       # [CONFIG] (0.1.40) 文字を枠で囲む (CRUISE と同じ枠)
HUD_BRAKE_TEXT = 'BRAKE'                   # [CONFIG] (0.1.42) ブレーキの印の文字。None = ブレーキの印を出さない
HUD_BMARK_COLOR = HUD_COLOR_YELLOW         # [CONFIG] (0.1.42) MNVR と BRAKE の文字と枠の色 (SACC と同じ黄色。0.1.41 までは緑だった)
HUD_BMARK_ORDER = ['mnvr', 'brake']        # [CONFIG] (0.1.42) 段の中の並び (左から)。'mnvr' / 'brake'
HUD_MNVR_HOLD_SEC = 1.5                    # [CONFIG] (0.1.42) MNVR の印を、ボタンを離してから残す秒数 (0.1.41 までの Bマークと同じ)
HUD_BRAKE_HOLD_SEC = 0.3                   # [CONFIG] (0.1.42) BRAKE の印を、ブレーキが 0 に戻ってから残す秒数
HUD_BMARK_APP_MENU_FALLBACK = True         # [CONFIG] (0.1.42) 左パネルが無いプロファイルでは、0.1.41 までと同じく左のアプリメニュー (Y) を押すと MNVR を出す

HUD_IND_SLOTS = 4                          # [CONFIG] (0.1.61) CRUISE の下に取っておく、自分で決める通知の段の数 (ユーザー 2026-12-04)。
                                           #   中身はプロファイルの 'hud.indicators' (並べた順に上から)。段の数より多い分は出ない。
                                           #   出ていない段も場所は取る (SACC の LIMIT / GEAR DOWN / FLAPS のように場所が決まっている)。
                                           #   デバッグ用の段 (十字キーの数値など) はこの下に積む。0 = 使わない
HUD_IND_RESERVE = 'GEAR DOWN'              # [CONFIG] (0.1.61) 通知の段の幅を決める文字 (長い名前はこれより広がる)
HUD_IND_SEC = 2.0                          # [CONFIG] (0.1.61) 'pulse' の項目を、ボタンを離してから残す秒数 (項目の "sec" が優先)

HUD_INDICATORS = []                        # [CONFIG] (0.1.61) プロファイルに 'hud.indicators' が無いときの一覧。書き方:
                                           #   [{"label": "GEAR", "buttons": [9], "mode": "pulse", "sec": 2.0},
                                           #    {"label": "AUTO PILOT", "buttons": [21], "mode": "toggle"}]
                                           #   label = HUD に出す文字 (英大文字・数字)。buttons = 見張る vJoy のボタンの番号
                                           #   (パネルでもパッドでも、そのボタンが出たら光る)。パネルの項目に "hud": "GEAR" (label か id) と書いても光る。
                                           #   ゲームの状態 (ギアが下りているか) は読めないので、操作をしたという印として出す

HUD_CLOCK_ENABLED = True                   # [CONFIG] 通知の段に現在時刻 (PC の時計、時:分:秒) を出す。動画・CSV・ログと見比べる目印
HUD_CLOCK_FORMAT = '%H:%M:%S'              # [CONFIG] time.strftime の書式。Hornet は大文字・数字・':' '.' '-' は描ける
HUD_CLOCK_TENTHS = False                   # [CONFIG] 秒の後ろに 0.1 秒の桁を出す (動画と CSV を合わせるため)。
                                           #   文字が 1 秒に 10 回変わるので描き直しが 10 回/秒増える。普段使いでは False

# --- Q29-3 調査用: スティックと VirtualDPad の数値の段 (デバッグ版だけ) ---------------------
# 'text_fn' は values['dbg'] (Joystick._dpad_debug_values が作る辞書) を読む。Hornet は < > | # [ ] と小文字が無いので使わない。
DPAD_DEBUG_HUD = False                     # [CONFIG] 起動時に数値の段を出すか (P キー / コンフィグの DEBUG ▸ DPAD で出す / 隠す)。0.1.46 から既定は出さない
DPAD_DEBUG_HUD_HZ = 20.0                   # [CONFIG] 段の数字を書き換える回数 [回/秒]。多いほど細かいが HUD の描き直しが増える
DPAD_DEBUG_LOG = False                     # [CONFIG] VirtualDPad の方向が変わるたびに [DPAD] の1行をログ (コンソール + HUD) に出す (O キー / コマンド 'dpad_log')。0.1.46 から既定は出さない

# --- (0.1.26) トリガーの区間の段: 左右のトリガーが今どの区間 (半押し / 引き切り) にいるかを出す ---------------
# 値は values['trg'] = {'left': (区間, 成り立っている操作), 'right': (...)} (Joystick.update が InputLayer から渡す)。
# 区間 = 'none' / 'half' / 'full'、操作 = None / 'half' / 'full'。成り立っている操作の側には '+' を付ける
# (例 'L HALF+ R FULL' = 左は半押しが成り立っている、右は引き切りの区間にいるが、ロックか割り当てが無くて何も出ていない)。
# id が 'dbg_' で始まるので、HUD の中心を決めるときには数えない (HUD_CENTER_CORE_SKIP)。
TRIGGER_HUD = True                         # [CONFIG] (0.1.26) トリガーが戻り (TRIGGER_RELEASE) より引かれている間、区間の段を出す
TRIGGER_HUD_HOLD_SEC = 0.5                 # [CONFIG] (0.1.26) 戻してから段を残す時間 [秒]

# --- (0.1.31) パネルの段: 左右のパネルの今の階層と選んでいるスロットを出す (パネルのデバッグ用) -----------
PANEL_HUD = True                           # [CONFIG] (0.1.31) パネルが定義されているとき、パネルの段を出す

HUD_FONT_TEST = True                       # [CONFIG] フォント確認用の段を HUD に置く (場所を取る)。0.1.46: 出すかは HUD_DEBUG_ROWS。0.1.96: 出すのは debug.enabled も入のときだけ。
                                           #   False にすると段が無くなり、窓が縮んで十字とパネルの位置が動くので注意
HUD_DEBUG_ROWS = False                     # [CONFIG] (0.1.46) デバッグ用の段 (トリガーの区間 dbg_trg・パネルの階層 dbg_pnl・フォントの確かめ) を出す。
                                           #   出さないときも段の場所は取る (窓の大きさを変えない)。コマンド 'hud_debug_rows' / コンフィグの LOG ▸ HUD DBG で切り替え

# --- 半透明の薄板 (HUD表示部分だけの裏に敷く。ゲーム画面は隠さない) -----------------------
HUD_PANEL_ENABLED = True                   # [CONFIG] 薄板を付けるか
HUD_PANEL_COLOR = (0, 0, 0)                # [CONFIG] 薄板の色 (黒〜灰色。黒以外だと縁の色がずれることがある)
HUD_PANEL_ALPHA = 0.35                     # [CONFIG] 薄板の濃さ 0.0(透明)〜1.0。0.2 では明るい景色で薄すぎたので、
                                           #   ログ (HUD_LOG_PANEL_ALPHA 0.45) とロゴ (HUD_SPLASH_PANEL_ALPHA 0.75) に寄せて 0.35
HUD_PANEL_MARGIN_PX = 3                    # [CONFIG] 表示部分の周囲に足す幅 [px]
HUD_PANEL_KNOCKOUT = True                  # [CONFIG] 線・文字の下だけ薄板をくり抜く (薄板の灰色と線の緑を混ぜない)。
                                           #   半透明の緑を灰色の上に重ねると、明るい景色の上で薄い灰緑になって読みにくいため。
                                           #   線・文字は景色の上に直接、薄板はその周りだけに見える。False = 前と同じ (上に重ねる)

# --- 奥行き表示 (視差) ―― 戦闘機のHUD / ホログラフィックサイトのような見え方 ------------------
# HUD_DEPTH_MODE で見せ方を選ぶ (3種類。実行中もコンソールの F キー / set_mode() で切り替えられる):
#   'fakefar' HUD のオーバーレイを板の少し奥 (HUD_FAKEFAR_DIST_M) に置き、そこから 20m 先に見えるよう描き直す。
#             SteamVR 2.17 以降 + Quest などのストリーミングでは、オーバーレイの重なりが描画順の番号ではなく距離で決まる
#             (SteamVR の不具合)。本当に遠く置くと、それより手前の他のオーバーレイ (ゲームのメニュー画面など) に隠れる。
#             なので隠れない距離まで手前に置く。代わりに、頭を動かしたときの揺れが少し残る。
#   'far'     (最高の見え方) HUD を本当に HUD_DEPTH_DISTANCE_M 奥に置く。記号の位置は SteamVR が景色と同じように合わせるので
#             揺れない (SACC と同じ考え方)。他のオーバーレイに隠されない環境向け (直結のヘッドセット / SteamVR 2.16 以前)。
#   'plate'   (互換) 板に描く絵を毎フレーム描き直して、板の向こうにあるように見せる (最初の方式)。
#   'fakefar' と 'far' で描き直すのは「板(窓)から見える範囲の切り抜き」(SACC のステンシルの代わり) と、'fakefar' の位置合わせ。
#   板の位置には、デバッグ用の縦線だけの小さなオーバーレイを置く。
# 以下は 'plate' のときの説明 ('far' でも見え方は同じ):
#   ・上下左右: 頭を動かすと、奥にあるぶんだけ板の上でずれて見える (20m なら頭とほぼ一緒に動く = 照準器)
#   ・前後    : HUD_DEPTH_KEEP_SIZE = True なら、板に近づいても離れても見た目の大きさは変わらない
#   ・板(窓)の外へ出た部分は切れて見えない (窓の大きさは HUD_PLATE_SIZE_M / HUD_PLATE_MARGIN_PX)
# 基準の目の位置 = HUD_PLATE_POS + HUD_DEPTH_EYE_OFFSET (固定。起動のたびに変わらない)。
#   目がこの位置にあるとき、奥行きの値に関係なく絵は設計どおりの位置・大きさに見える。
#   None (既定) = シート座標の原点 (着座位置をリセットしたときの頭の位置)。HUD_PLATE_POS を動かしても自動で合う。
#   コンソールで Hキー → 今の頭の位置を表示してこのセッションだけ使う (固定するなら値を下に書く)
HUD_DEPTH_ENABLED = True                   # [CONFIG] False = 頭の位置を見ない (絵は板に固定)
HUD_DEPTH_MODE = 'far'                     # [CONFIG] 'far' (既定。最高の見え方) / 'fakefar' (他のオーバーレイに隠れる環境向け) / 'plate' (互換)
HUD_FAKEFAR_DIST_M = 0.56                  # [CONFIG] 'fakefar' のオーバーレイを板から何 m 奥に置くか。他のオーバーレイに隠れない範囲で大きいほど揺れが減る
                                           #   揺れの大きさ (plate = 100%): 0.57m ≒ 48% / 1.0m ≒ 34% / 2.0m ≒ 19% / far = 0%
                                           #   (起動時と切り替え時に、コンソールへ今の割合を表示する)
HUD_FAR_WINDOW_CLIP = True                 # [CONFIG] 'far' で板(窓)の形に切り抜くか。True (既定) = SACC のようにガラスの形で切り抜く
                                           #   (頭の位置は切り抜きにだけ使う。'far' では絵の拡大・ずらしはしない)。
                                           #   False = 切り抜かない (頭の位置を一切使わない。HUD は窓の外にも見える)
HUD_DEPTH_DISTANCE_M = 20.0                # [CONFIG] 奥行きの距離 [m] (板の面から奥へ)。HUD全体で1つ。0 = 板に貼り付き
HUD_DEPTH_KEEP_SIZE = True                 # [CONFIG] ('plate' のみ) True = 前後に動いても見た目の大きさ一定 / False = 近づくと大きく見える
                                           #          ('far' / 'fakefar' の虚像は空間に固定。20m 先なら前後に 20cm 動いても大きさは 1% しか変わらない)
HUD_DEPTH_EYE_OFFSET = None                # [CONFIG] 基準の目の位置 = HUD基準点から (右, 上, 手前) [m]。None = シート座標の原点
HUD_DEPTH_CLAMP_NEAR = False               # [CONFIG] 目が板を越えたとき (板を裏から見たとき):
                                           #   False = 'fakefar' / 'far' は HUD を消す (SACC と同じ)。'plate' は絵を止める
                                           #   True  = 'fakefar' / 'far' は前の絵のまま止める。'plate' は最小距離 15cm に押さえて計算を続ける
HUD_DEPTH_PREDICT_SEC = None               # [CONFIG] 頭の位置の先読み [秒]。None = 自動 (次に画面に出る瞬間の頭の位置を SteamVR に予測させる)
HUD_POSE_SOURCE = 'display'                # [CONFIG] HUD を描くときの頭の位置:
                                           #   'display' = (既定。'fakefar' / 'far' のとき) 'far' (本当に遠くに置く) と同じ見え方を目指す。
                                           #               ゲームの姿勢は使わず、画面の更新 (vsync) ごとに、SteamVR が画面を作る直前
                                           #               (次の vsync の HUD_DISPLAY_RENDER_LEAD_SEC 前) に、最新の頭の位置の予測で描く。
                                           #               ゲームの FPS に引っ張られない。'plate' では 'predict' と同じ
                                           #   'hybrid'  = (既定。'fakefar' / 'far' のとき) 2つの頭の位置を組み合わせる。
                                           #               SteamVR は、ゲームの画面は「ゲームが描いたときの頭の位置」のまま (向きだけ補正) 出すが、
                                           #               オーバーレイは画面を作るたびに「最新の頭の位置」で置き直す (ゲームより速い)。
                                           #               なので HUD の「見える方向」は今画面に出ているゲームのフレームの頭の位置から、
                                           #               「オーバーレイの上のどこに描くか」は最新の頭の位置 (予測) から計算し、
                                           #               画面の更新 (vsync) ごとに描き直す。FPS が低くても、ダッシュボードの下でも、
                                           #               HUD がゲームの画面 (コックピット) と同じように見える。'plate' では 'game' と同じ
                                           #   'game'    = ゲームがその画面を描いたときと同じ頭の位置 (SteamVR の GetLastPoses)。
                                           #               ゲームのフレームが変わるたびに描き直すので、ゲームの FPS が低くても
                                           #               HUD とコックピットがずれにくい (SACC のようにゲームの中で描いたのに近い)
                                           #   'predict' = 次に画面に出る瞬間の頭の位置を予測して、画面の更新ごとに描く (前回まで)
                                           #   'game' で姿勢が取れない・止まっているときは、自動で 'predict' を使う (コンソールに表示)
HUD_DISPLAY_CONTINUOUS = True              # [CONFIG] 'display' のとき: True = vsync を待たず HUD_DISPLAY_INTERVAL_SEC ごとに描いて渡し続ける
                                           #   (SteamVR がいつ画面を作っても、最大その間隔ぶんしか古くない絵が使われる。CPU の仕事は増える)
                                           #   False = vsync ごとに1回、次の vsync の HUD_DISPLAY_RENDER_LEAD_SEC 前に描く
HUD_DISPLAY_PREDICT_SEC = None             # [CONFIG] 描き続けるときの先読み [秒]。vsync には合わせず、常に「今からこの時間先」を予測する
                                           #   (vsync に合わせると、狙う時刻が vsync ごとに跳び、疑似 far の位置合わせが段差になって見えるため)。
                                           #   None = 自動 (1フレームの半分 + vsync から光るまで)。[ / ] キーの調整もこれに足される
HUD_DISPLAY_LATENCY_COMP = False           # [CONFIG] 描き続けるとき、「頭の位置を読んでから SteamVR に渡し終わるまで」の実際の時間を測り、
                                           #   そのぶん先読みを長くする。高負荷では遅れが大きくばらつき、先読みが伸びて揺れが増えたので既定は False。
                                           #   HUD_LATE_SHIFT が効いているときは使わない (遅れはずらしで直すため)
HUD_LATE_SHIFT = True                      # [CONFIG] 'fakefar' で描き続けるとき、GPU 待ちで絵が遅れても、絵を作ったときの頭の位置と最新の予測の差だけ
                                           #   遠いオーバーレイを上下左右にずらして合わせる (位置の変更だけなので GPU を使わず、ゲームの負荷に引っ張られない)。
                                           #   GPU を待つ間も約 1ms ごとにずらし直す。前後 (拡大縮小) は絵のまま。おかしければ False
HUD_LATE_SHIFT_WAIT_COPY = True            # [CONFIG] 新しい絵を渡したあと、SteamVR へのコピーが GPU で終わるまで、ずらしの基準を前の絵のままにする。
                                           #   (すぐ切り替えると、まだ前の絵が見えている間に新しい絵用のずらしになり、渡すたびに小さく跳ぶ。高負荷ほど目立つ)
HUD_LATE_SHIFT_SWITCH_VSYNC = 0            # [CONFIG] コピーが終わってから、さらに何回 vsync を待ってずらしの基準を切り替えるか (0/1/2/3)。
                                           #   SteamVR が新しい絵を使い始めるのが、コピー完了より遅いときに合わせる。
                                           #   Quest 3 + Virtual Desktop の実機では 0 が最も揺れにくい (3 は頭を止めた後ゆっくり戻る = 待ちすぎ)。
                                           #   実行中はコンソールの V キーで 0→1→2→3→0 と切り替えて揺れの少ない値を探す
HUD_LATE_SHIFT_VSYNC_TARGET = True         # [CONFIG] ずらしの頭の位置の予測を「SteamVR が次に合成する画面が光る時刻」に合わせる。
                                           #   位置 (ずらし) は毎フレーム SteamVR が最新の値を読むので、絵と違って vsync に合わせても段差にならない。
                                           #   False = 絵と同じ「常に一定時間先」。実行中はコンソールの T キーで切り替え
HUD_LATE_SHIFT_RUNNING_START_SEC = 0.003   # [CONFIG] SteamVR が vsync の何秒前に合成を始めるか (この時刻を過ぎたら、その次の画面を狙う)
HUD_LATE_SHIFT_MAX_M = 0.05                # [CONFIG] ずらす量の上限 [m] (予測が飛んだときに HUD が大きく跳ばないため)
HUD_FIXED_REF = False                      # [CONFIG] (検証用 0.1.13) True = 'fakefar' の絵を基準の目 E0 から見た形 (設計どおり) で描き、
                                           #   頭の動きはすべてずらしで直す (絵に頭の位置を焼き込まない)。B キーで切り替え。
                                           #   ずらし (HUD_LATE_SHIFT) が入のときだけ効く。窓の切り抜きも基準の目のまま (端が少しずれて見える)
HUD_FIXED_REF_SHIFT_MAX_M = 0.30           # [CONFIG] HUD_FIXED_REF のときのずらす量の上限 [m] (頭が基準の目から離れたぶんだけずらすので大きめ)
HUD_FIXED_REF_FOLLOW_Z = True              # [CONFIG] HUD_FIXED_REF のとき、頭の前後の動きに合わせてオーバーレイも前後に動かす
                                           #   (見た目の大きさが変わらない = 20m 先の物と同じ)。板より手前には出さない
HUD_CROSSHAIR = True                 # [CONFIG] (0.1.13、0.1.97 で DEBUG を外した名前) 'fakefar' / 'far' で、基準の目の真正面 (HUD の中心) に十字線を描く。U キーで切り替え
HUD_CROSSHAIR_AT = 'window'          # [CONFIG] 十字線の場所: 'window' (既定、0.1.18) = 窓 (板) の真ん中 / 'center' = HUD の中心 (ふだん見える部品のまとまりの真ん中。HUD_CENTER = 'low' なら下げた位置、
                                           #   'eye' なら目の真正面と同じ点) / 'eye' = 基準の目の真正面 (SACC の照準と同じ) /
                                           #   'plate' = HUD の基準点 (HUD_PLATE_POS。部品の並びの原点)
HUD_CROSSHAIR_COLOR = None           # [CONFIG] 十字線の色。None = HUD の文字と同じ色 (HUD_TEXT_COLOR)
HUD_CROSSHAIR_PX = 60                # [CONFIG] 十字線の腕の長さ [px] (HUD_RENDER_SCALE=1.0 のとき)
HUD_CROSSHAIR_WIDTH_PX = 3           # [CONFIG] 十字線の太さ [px] (同)
HUD_CROSSHAIR_GAP_PX = 30                  # [CONFIG] (0.1.64) 十字線の真ん中の空き [px] (中心から腕の始まりまで、HUD_RENDER_SCALE=1.0 のとき)。0 = 空けない。
                                           #   本人 2026-12-09: SACC の見た目に合わせて真ん中を空けられるように。'hud.crosshair_gap_px' (その場で効く)
HUD_CROSSHAIR_DOT = True                   # [CONFIG] (0.1.64) 十字線の真ん中に点を描く。'hud.crosshair_dot' (その場で効く)
HUD_CROSSHAIR_DOT_PX = 4.833               # [CONFIG] (0.1.64) 真ん中の点の大きさ (一辺) [px]。'hud.crosshair_dot_px'
# --- HUD 揺れ調査用 (JIT1、デバッグ版だけ) ---
HUD_TEXTURE_FREEZE_HZ = 0.0                # [CONFIG] 0 = 通常。>0 = 'fakefar' の絵の描き直しをこの回数 [回/秒] までに絞る (ずらしはそのまま)。X キーで切り替え
HUD_TEXTURE_FREEZE_STEPS = [0.0, 240.0, 120.0, 80.0, 60.0, 40.0, 20.0, 10.0, 5.0, 1.0]   # [CONFIG] X キーで順に切り替える値
HUD_TEXTURE_FREEZE_SHIFT_MAX_M = 0.30      # [CONFIG] 絞っている間のずらす量の上限 [m] (絵が古いぶん、ずらす量が大きくなるため)
HUD_POSE_THREAD = False                    # [CONFIG] (検証用) 位置の計算を別スレッド ('hud_pose') で約 1ms ごとに回す。G キーで 切 → 姿勢だけ → 全部。
                                           #   False = 描く側で計算 (通常) / True ('姿勢だけ') = 頭の姿勢の予測だけ別スレッド /
                                           #   'full' ('全部') = 写し方 (視差・拡大縮小) とずらしも別スレッド。描く側は代入された値を読むだけ
HUD_POSE_THREAD_INTERVAL_SEC = 0.001       # [CONFIG] 別スレッドで計算する間隔 [秒]
HUD_POSE_THREAD_MAX_AGE_SEC = 0.02         # [CONFIG] これより古い計算結果は使わず、その場で読む (別スレッドが止まったときの保険)
HUD_JITTER_CSV_DIR = None                  # [CONFIG] 調査用 CSV を置くフォルダ。None = temp/ (0.1.81 まではこの .py と同じフォルダ)。J キーで記録の開始 / 停止
HUD_JITTER_CSV_FLUSH_SEC = 0.5             # [CONFIG] CSV をファイルに書き出す間隔 [秒] (毎回書くと HUD の描画が遅れるため、ためてまとめて書く)
DEBUG_KEYS_ENABLED = False                 # [CONFIG] (0.1.45) コンソールのキー (下の DEBUG_KEYMAP) を使う。False = キーを押しても何もしない (誤爆を防ぐ)。
                                           #   users/vc_user.json の 'debug.keys' (コンフィグの LOG ▸ KEYS で変える) があれば、そちらが優先
DEBUG_ENABLED = False                      # [CONFIG] (0.1.86) 調査用・入力系のデバッグ命令 (キー・コンフィグの DEBUG の項目・VC コンソールのボタン・HUD のデバッグ段) を使う。
                                           #   False = 隠す (version・pivot_calibration・button_log の 3 つは常に使える)。users/vc_user.json の 'debug.enabled' があればそちらが優先。変えたら再起動で効く
DEBUG_KEYMAP = [                           # [CONFIG] コンソールのキー → デバッグコマンド (Joystick.debug_command の名前)。
    ('n', 'input_profile_next'),           #   (0.1.25) 入力の仮想化: 次のプロファイルに切り替える
    ('r', 'trigger_test'),                 #   (0.1.23) 入力の仮想化: トリガーの半押し・引き切りの確かめ ([TRG] のログ)
    ('i', 'bus_status'),                   #   (0.1.19) 入力の仮想化: 出力のバスの状態を 1 回表示
    ('h', 'hud_recenter'),                 #   大文字・小文字は区別しない。コマンドの一覧は vc_settings.py の DEBUG_COMMANDS
    ('f', 'hud_cycle_mode'),
    ('s', 'hud_stats'),
    ('d', 'hud_diagnose'),
    ('v', 'hud_shift_switch_vsync'),
    ('t', 'hud_shift_vsync_target'),
    ('[', 'hud_predict_down'),
    (']', 'hud_predict_up'),
    ('\\', 'hud_predict_reset'),
    ('c', 'pivot_calibration'),
    ('l', 'hud_log_cycle'),
    ('p', 'dpad_debug'),                   # Q29-3 調査用 (デバッグ版だけ)
    ('o', 'dpad_log'),                     # Q29-3 調査用: [DPAD] の1行ログを出す / 止める
    ('k', 'hud_late_shift_toggle'),        # HUD 揺れ調査用 (JIT1)
    ('x', 'hud_texture_freeze'),           # HUD 揺れ調査用 (JIT1)
    ('j', 'hud_jitter_csv'),               # HUD 揺れ調査用 (JIT1)
    ('g', 'hud_pose_thread'),              # 検証用 (0.1.9)
    ('b', 'hud_fixed_ref'),                # 検証用 (0.1.13)
    ('u', 'hud_crosshair'),                # 検証用 (0.1.13)
    ('y', 'hud_center_toggle'),            # 0.1.14: HUD の中心 低い位置 ⇔ 目の真正面
    (',', 'hud_center_down'),              # 0.1.14: HUD を少し下へ (0.1.47 から users/vc_user.json に保存)
    ('.', 'hud_center_up'),                # 0.1.14: HUD を少し上へ (同上)
]
HUD_GFX_BACKEND = 'opengl'                 # [CONFIG] 描画の裏方。今は 'opengl' だけ (D3D11 は予定。HudGfx を継承して足す)
HUD_THREAD_HIGH_PRIORITY = True            # [CONFIG] HUD の描画スレッドの優先度を上げる (Windows)。ワールド読み込みなど CPU が重いときの遅れ・跳びを減らす。
                                           #   さらに Python のスレッド切り替え間隔を 1ms にする (既定 5ms)。操縦の反応がおかしければ False
HUD_DISPLAY_INTERVAL_SEC = 0.002           # [CONFIG] 描き続けるときの間隔 [秒]。操縦の反応が重くなったら 0.003～0.004 に
HUD_OUTPUT_DOUBLE_BUFFER = True            # [CONFIG] 出力テクスチャを2枚にして交互に描いて渡す (SteamVR が読んでいる最中に描き換えないため)。
                                           #   GL エラーが出る・表示がおかしいときは False
HUD_DISPLAY_RENDER_LEAD_SEC = 0.004        # [CONFIG] 'display' のとき、次の vsync の何秒前に描くか。小さいほど新しい姿勢で描けるが、
                                           #   描画が間に合わないと1つ前の絵が出る (統計の「vsync 直前」が増えたら大きくする)。0.003～0.006
HUD_GAME_POSE_POLL_SEC = 0.002             # [CONFIG] 'game' のとき、ゲームの新しいフレームを確かめる間隔 [秒]
HUD_GAME_SYNC = True                       # [CONFIG] 'game' のとき、HUD を「そのゲームのフレームが画面に出るのと同じ vsync」に出す。
                                           #   HUD はすぐ描いておき、SteamVR に渡すのを、ゲームのフレームが出る直前の vsync の後まで待つ。
                                           #   (すぐ渡すと、まだ前のゲームの画面と一緒に出てしまうことがあり、それが揺れになる)
HUD_GAME_SYNC_DELAY_VSYNC = None           # [CONFIG] 待つ vsync の数。None = 自動 (ゲームの FPS から決める) / 0 = 待たない / 1, 2 ... = 手動
                                           #   自動で揺れが残るとき、統計の「待った vsync」を見て 1 か 2 を試す
HUD_GAME_SYNC_AFTER_VSYNC_SEC = 0.001      # [CONFIG] vsync の何秒後に渡すか
HUD_GAME_SYNC_RENDER_MARGIN_SEC = 0.002    # [CONFIG] 自動のとき: ゲームの1フレームの時間からこれを引いて、画面に出る vsync を見積もる
HUD_STATS_SEC = 0.0                        # [CONFIG] 描き直しが間に合っているかの統計を、この秒数ごとにコンソールへ表示。0 = 表示しない
                                           #          (実行中はコンソールの S キーで 5 秒ごとの表示を入/切できる)
HUD_STATS_LATE_MARGIN_SEC = 0.003          # [CONFIG] 統計: HUD を渡したのが次の vsync のこの秒数前より後なら「ぎりぎり」と数える
HUD_GAME_POSE_STALE_SEC = 2.0              # [CONFIG] ゲームの姿勢がこの秒数変わらなければ、ゲームがないとみなして予測に切り替える
HUD_DEPTH_PREDICT_EXTRA_SEC = 0.012        # [CONFIG] 自動の先読みに足す秒数。頭を振ると HUD が遅れてついて来るなら 0.011 (1フレーム) ずつ増やす。
                                           #          (Quest 3 + Virtual Desktop の実機で 0.012 に決めた。[ / ] キーで調整できる)
                                           #          逆に先へ行きすぎて揺れるなら減らす (マイナスも可)

# --- 左右の目で別々の絵 (立体視) ----------------------------------------------------------
# 左目用・右目用の絵を横に並べた1枚のテクスチャを作り、SteamVR に「左半分を左目、右半分を右目」で表示させる
# (オーバーレイの SideBySide_Parallel)。これで目の寄り具合も HUD_DEPTH_DISTANCE_M の距離に合い、本当に遠くに見える。
HUD_STEREO = True                          # [CONFIG] False = 両目に同じ絵 (以前の表示)
HUD_STEREO_IPD_M = None                    # [CONFIG] 目の間隔 [m]。None = SteamVR から取得 (取れなければ 0.063)
HUD_STEREO_SWAP = False                    # [CONFIG] 奥ではなく手前に飛び出して見える (左右が逆) なら True
HUD_STEREO_TEXEL_ASPECT = None             # [CONFIG] 立体視にしたとき HUD の縦横比がおかしい (縦につぶれる/伸びる) なら 2.0 か 0.5 を試す

# --- にじみ (発光・ぼかし) ―― くっきりしすぎを和らげ、光って見せる ----------------------------
HUD_GLOW_RADIUS_PX = 5.0                   # [CONFIG] (AC風テスト。元は 3.0) 周りににじむ光の広がり [px]。0 = なし
HUD_GLOW_STRENGTH = 0.35                   # [CONFIG] (AC風テスト。元は 0.5) にじむ光の濃さ 0.0～1.0
HUD_SOFTEN_PX = 0.3                        # [CONFIG] (AC風テスト。元は 0.6) 線そのもののぼかし [px]。0 = くっきり (0.5～1.0 がおすすめ)

# --- 操作インジゲータの細かい設定 ----------------------------------------------------
HUD_FRAME_FILES = ('input_hud_mint.png', 'input_hud.png', 'throttle_box.png')   # [CONFIG] ゲージ+ボックスの一体画像 (先に見つかったもの)
HUD_YAWLINE_FILE = 'yawline_mint.png'      # [CONFIG] (AC風テスト。元は 'yawline.png'。make_mint_png.py で作る)
HUD_CROSS_FILE = 'cross_mint.png'          # [CONFIG] (AC風テスト。元は 'cross.png')
HUD_POV_FILE = 'cross_pov_aa_mint.png'     # [CONFIG] 十字キーモードのアイコン (AC風。ほかの HUD の色に合わせたミント版。元は 'cross_pov_aa.png')
HUD_BAR_MARGIN_TOP = 4                     # [CONFIG] バーと枠線の内側とのすき間 (上) [px]
HUD_BAR_MARGIN_BOTTOM = 4                  # [CONFIG] 同 (下) [px]
HUD_BAR_MARGIN_X = 4                       # [CONFIG] 同 (左右) [px]
HUD_EDGE_INSET_PX = None                   # [CONFIG] 十字/yaw線の中心が届く位置。None = ボックス枠線の中央
HUD_POV_ICON_SIZE = None                   # [CONFIG] 十字キーアイコンの大きさ [px]。None = ゲージ上端までの空きに収まる最大
HUD_POV_ICON_FALLBACK = 48                 # [CONFIG] 自動で決められないときの大きさ [px]
HUD_POV_GAP = 4                            # [CONFIG] アイコンとボックス上端の間隔 [px]
HUD_PITCH_SIGN = -1.0                      # [CONFIG] 動きが逆なら符号を反転
HUD_ROLL_SIGN = 1.0                        # [CONFIG]
HUD_YAW_SIGN = 1.0                         # [CONFIG]

# 前へ押していくと THROTTLE_ACCEL_LIMIT_RATIO の位置で一度止まる。そこから勢いよく押し込むと(速度が閾値以上)
# 止まらずにそのまま手の位置どおり進み、制限値以下(緑の領域)に戻るまでは自由に上下できる。超えている間はバーが黄色になる。
THROTTLE_ACCELERATOR_LIMITTER = True   # [CONFIG] リミッターを使うか
THROTTLE_ACCEL_LIMIT_RATIO = 0.8       # [CONFIG] 止める高さの割合 (約80%)
THROTTLE_ACCEL_THRESHOLD = 0.018       # [CONFIG] 100%へ突破するのに必要な押し込みの速さ (1フレームあたりの移動量[m]×感度)。
                                       #   (0.1.47) プロファイルの settings 'throttle.accel_threshold' が優先 (VC コンソールのプロファイルのタブで変えられる。
                                       #   コンフィグメニューは THROTTLE の 2〜7 が埋まっているので入れていない)

# 【将来の作業用準備】クルーズモード (指定スロットルに固定し、前後させても戻すモード)
# オンの間はリミッターが干渉しない。
CRUISE_MODE_ENABLED = True             # [CONFIG] (0.1.42) クルーズを使う (False = パネルの CRUISE の項目を実行しても入らない)。0.1.41 までは予約 (False)
CRUISE_MODE_Power = None               # [CONFIG] (0.1.42) クルーズで保つスロットルの値 0〜1 を固定する。None = 入ったときのスロットルの値 (センターなら 0.5)

# フォントはインストール不要。media/hotas_sacc/ (無ければ media/) のファイルを直接読み込む。
# ファイル名のリストにすると、先に見つかったものを使う。探す場所は media/hotas_sacc/ → media/ → Windows のフォントの場所。
# フルパスで書いてもよい。
HUD_FONT_FILES = {                         # [CONFIG]
    'hornet': 'HornetDisplay-Regular.ttf',
    'hornet_bold': 'HornetDisplay-Bold.ttf',
    'gamepad': 'gamepad_xboxone.otf',        # ボタン記号用フォント
    'jp': ['BIZ-UDGothicB.ttc', 'BIZ-UDGothicR.ttc', 'YuGothB.ttc', 'meiryob.ttc', 'meiryo.ttc', 'msgothic.ttc'],   # デバッグログの日本語用
}
HUD_TEXT_FONT = 'hornet_bold'              # [CONFIG] HUD の文字の標準フォント ('font' を書かない段・部品はこれ)。細い方は 'hornet'
HUD_TEXT_BOLDEN_PX = 0.0                   # [CONFIG] 文字をさらに太らせる幅 [px] (縁取りで太らせる)。0 = フォントのまま / 1.0～2.0 で太字よりさらに太く
                                           #          ボタン記号 (gamepad フォント) には効かない

# 仮想ボタン表記: 文字中の {btn:名前} を gamepad フォントの1文字に置き換えて描く。
# 名前 → gamepad フォント内の文字。コードは font_dump.py で作る一覧画像を見て決める。
# 例: HUD_BUTTON_GLYPHS = {'A': u'', 'B': u''}
# 未登録の名前は "[名前]" と普通の文字で描く。ゲームごとに表記を変えたいときはここを書き換える。
# gamepad_xboxone.otf の文字コード (ユーザー提供の一覧画像より)。名前は自由に足してよい。
# 十字キー/スティックの向きはキーボード配置 (QWE/ASD/ZXC, テンキー 789/456/123) になっている。
HUD_BUTTON_GLYPHS = {                      # [CONFIG]
    'A': u'\x61', 'B': u'\x62', 'X': u'\x78', 'Y': u'\x79',
    'LB': u'\x5b', 'RB': u'\x5d', 'LT': u'\x7b', 'RT': u'\x7d',
    'XBOX': u'\x67', 'MENU': u'\x6d', 'VIEW': u'\x76',
    'LS': u'\x3c', 'RS': u'\x3e',                     # スティック押し込み (L / R の印)
    # スティックの倒れ方 (テンキーの並び: 8=上, 2=下, 4=左, 6=右, 5=中立)
    'STICK': u'\x35', 'STICK_UP': u'\x38', 'STICK_DOWN': u'\x32', 'STICK_LEFT': u'\x34', 'STICK_RIGHT': u'\x36',
    'STICK_UL': u'\x37', 'STICK_UR': u'\x39', 'STICK_DL': u'\x31', 'STICK_DR': u'\x33',
    # 十字キー (キーボード配置: W=上, X=下, A=左, D=右, S=何も押していない) ※向きは画像からの推定。違えば入れ替える
    'DPAD': u'\x53', 'DPAD_UP': u'\x57', 'DPAD_DOWN': u'\x58', 'DPAD_LEFT': u'\x41', 'DPAD_RIGHT': u'\x44',
    'DPAD_UL': u'\x51', 'DPAD_UR': u'\x45', 'DPAD_DL': u'\x5a', 'DPAD_DR': u'\x43',
}

# HUD に出す文字。pos = 固まりの中心からの (右, 上) メートル、文字の中心がそこに来る。
# 例:
# HUD_TEXT_ITEMS = [
#     {'text': 'HUD', 'font': 'hornet_bold', 'size': 18, 'pos': (0.0, 0.07)},
#     {'text': 'BRAKE {btn:B}', 'font': 'hornet_bold', 'size': 14, 'pos': (0.12, 0.0),
#      'color': (206, 206, 39, 255), 'btn_scale': 1.2},
# ]
HUD_TEXT_ITEMS = []                        # [CONFIG]
HUD_TEXT_COLOR = (130, 255, 180, 255)       # [CONFIG] (AC風テスト。元は (0, 255, 42, 255))

# --- (0.1.42) ログのファイルと VC コンソール --------------------------------------------------------------
# コンソールに出た行を 1 行ずつ VC_LOG_FILE にも書く。PC の画面の窓 VC コンソール (vc_gui.py、別のプロセス) がこれを読んで出す。
# 起動のたびに空から書き、VC_LOG_FILE_MAX_BYTES を超えたら空にし直す。書けなくなったら黙って止める (操作には影響させない)。
VC_LOG_FILE = _P.temp_path('vc_log.txt')   # [CONFIG] (0.1.42) ログを書くファイル (temp/vc_log.txt)。None = 書かない。起動のとき前回分を vc_log.prev.txt に残す (0.1.81)
VC_LOG_FILE_MAX_BYTES = 8 * 1024 * 1024    # [CONFIG] (0.1.42) この大きさを超えたら空にし直す [バイト]
VC_GUI_AUTOSTART = True                    # [CONFIG] (0.1.42) Joystick を作るときに VC コンソール (vc_gui.py) を別のプロセスで開く。
                                           #   False = 開かない (手で開くときは OVR_VC の 1 つ上のフォルダで python -m OVR_VC.vc_gui)

# --- (0.1.67) 二重起動の防止 ----------------------------------------------------------------------------
# 本人 12-11: コクピットが 2 つ動くと混乱するので、新しく起動した方を閉じる (先に動いている方はそのまま)。
# ログのファイルを空にする前 (= このモジュールを読んだ時点。SteamVR につなぐ前) に調べる。先に動いている方のログを壊さないため。
# Windows = 名前つきの mutex (プロセスが終われば OS が放す)、それ以外 = ロックファイル (fcntl)。調べられないときは起動を止めない。
VC_SINGLE_INSTANCE = True                  # [CONFIG] (0.1.67) True = 二重起動したら新しい方を閉じる。False = 調べない
VC_SINGLE_INSTANCE_WAIT_SEC = 5.0          # [CONFIG] (0.1.67) 閉じる前に、メッセージを読めるよう待つ秒数 (窓がすぐ消えないように)

# --- (0.1.44) VC コンソールとのつなぎ -----------------------------------------------------------------------
# ファイル 3 つ (どれも temp/ の中 = users/ と同じ階層。0.1.80 までは media/。git には入れない):
#   VC_STATUS_FILE     本体が書く。JSON 1 つ: {"format": "vc-status", "pid", "app_version", "profile_file", "profile_name",
#                      "profiles": [ファイル名...], "config_mode", "console_hidden", "time"}。変わったときと VC_STATUS_EVERY_SEC ごと。
#   VC_CMD_FILE        VC コンソールが 1 行に 1 つの JSON を書き足す。本体は起動時に空にし、読んだところから先を読む。
#                      {"cmd": "profile_load", "file": "x.json"} / {"cmd": "profile_reload"} / {"cmd": "debug", "name": "..."} /
#                      {"cmd": "console", "show": true か false} / {"cmd": "quit"} /
#                      {"cmd": "setting", "file": "x.json", "key": "...", "value": 値, "remove": false} (0.1.55: その場で使う。保存はしない)
#   VC_GUI_ALIVE_FILE  VC コンソールが 1 秒ごとに今の時刻 (time.time() の数) を書く。本体は VC_GUI_ALIVE_SEC より古ければ「いない」とみなす。
VC_STATUS_FILE = _P.temp_path('vc_status.json')   # [CONFIG] (0.1.44)
VC_CMD_FILE = _P.temp_path('vc_cmd.txt')          # [CONFIG] (0.1.44)
VC_GUI_ALIVE_FILE = _P.temp_path('vc_gui_alive.txt')   # [CONFIG] (0.1.44)
VC_GUI_ALIVE_SEC = 5.0                     # [CONFIG] (0.1.44) VC コンソールの生存の印がこれより古ければ、いないとみなす [秒]
VC_STATUS_EVERY_SEC = 1.0                  # [CONFIG] (0.1.44) 状態のファイルを書き直す間隔 [秒] (変わったときはすぐ)
VC_CMD_POLL_SEC = 0.25                     # [CONFIG] (0.1.44) 命令のファイルを見る間隔 [秒]
VC_HIDE_CONSOLE = True                     # [CONFIG] (0.1.44) VC コンソールが生きている間、黒いコンソールの窓を隠す (Windows だけ)。
                                           #   False = 隠さない。VC コンソールが閉じたら、隠していた窓は出し直す

# ■ 役目 (他の LLM 向け)
#   vJoy へ出す値を 1 か所に集める。入力の仮想化の層 (生の入力 → 名前つきの操作 → 命令 → 出力) の、いちばん出口側。
#   0.1.18 までは各所が VJoyDevice.set_button / set_axis を直接呼び、後から書いた値が残るだけだった。
#   InputBus は VJoyDevice と同じメソッド名を持つので、Joystick.__init__ で self.device と差し替えて使う
#   (知らない属性は元の VJoyDevice へそのまま渡す)。_virtualpad.py は変えなくてよい。
# ■ 決まり
#   - ボタン: 入力経路 (source、文字列) ごとに押下を持ち、どれか 1 つでも押していればオン (OR)。
#     source を書かない呼び出しは 'main' 経路。経路が 1 つだけなら 0.1.18 までと同じ動き (最後に書いた値)。
#   - 軸と POV: まだ経路を分けない (最後に書いた値)。軸のまとめ方 (深いほう など) は段階 4 で足す。
#   - vJoy へ書くのは値が変わったときだけ。書き込みは呼ばれたその場で行う (ボタンのイベントを遅らせない)。
#   - INPUT_BUS_REFRESH_SEC ごとに、今の値を全部書き直す (vJoy 側が外から初期化されたときの保険)。tick() が行う。
#   - self.buttons (番号 -> オンか) は OR 済みの値。HUD の通知 'vbtn:番号' はこれを読む (前は set_button の見張り)。
#   - スレッド: 書くのは Joystick.update() と同じスレッドだけ (wheel.py のイベントも同じスレッド)。HUD のスレッドは buttons を読むだけ。
INPUT_BUS_ENABLED = True                   # [CONFIG] True = vJoy への出力を InputBus 経由にする / False = 0.1.18 までの直接書き込み (比べる用)
INPUT_BUS_REFRESH_SEC = 1.0                # [CONFIG] この秒数ごとに、今の値を全部 vJoy に書き直す。0 = 書き直さない
INPUT_BUS_SKIP_SAME = True                 # [CONFIG] (0.1.20) True = 前に書いた値と同じなら vJoy に書かない / False = 呼ばれるたびに書く (0.1.18 までと同じ。切り分け用)

# ■ 役目 (他の LLM 向け)
#   コントローラーの生の入力 (SteamVR のボタンのイベント、トリガーの値) を、名前つきの入力に変える。
#   名前つきの入力が変わったら、割り当て (DEFAULT_INPUT_BINDINGS) にある命令を呼び、命令がバス (InputBus) へ出す。
#   「生の値を軸として出す」も命令の 1 つ ('vjoy_axis')。割り当てに無い入力は、どこにも出ない。
#   0.1.20 までは VirtualPad (_virtualpad.py) が vJoy へ直接書いていた。その出力を、割り当ての既定値で同じに作る。
# ■ 名前つきの入力 (段階 2a で作るもの)
#   '<手>.<ボタン>'       押しているか (True / False)。<手> = left / right、<ボタン> = RAW_BUTTON_NAMES の名前
#   '<手>.trigger_touch'  トリガーに触れているか (wheel.py の set_trigger_touch_* から)
#   '<手>.trigger_value'  トリガーの値 0.0〜1.0 (Controller.axis、毎フレーム)
#   'right.stick_dir'     (0.1.22) 右スティックの方向。VirtualDPad.update の結果 (テンキーの並び 1〜9、5 = 中立)
#   'left.pov_mode'       (0.1.22) 十字キーを POV で出すか (左のメニューに触れている / 押しているなど。Joystick._update_pad_and_pov)
#   '<手>.trigger_half'   (0.1.23) トリガーの半押しの操作が成り立っているか (TriggerState のロックの決まりを通したもの)
#   '<手>.trigger_full'   (0.1.23) トリガーの引き切りの操作が成り立っているか (同上)
#   RAW_BUTTON_NAMES に無い SteamVR のボタンは '<手>.b<番号>' になる (割り当てが無いので何も出ない。0.1.20 までと同じ)
# ■ 割り当て (DEFAULT_INPUT_BINDINGS) の 1 行 = (入力の名前, 命令の名前, 引数の dict)。並び順 = 呼ぶ順。
#   段階 5 でプロファイル JSON から読む予定 (形は 01 の 3.3、命令は「命令名 + 引数」)。今はハードコード。
#   0.1.24 から、トリガーのボタン (1 / 9) の行は TRIGGER_BUTTON_BINDINGS にあり、default_input_bindings() が足す。
# ■ 命令 (InputLayer.COMMANDS)
#   'vjoy_button'      入力が True の間 vJoy のボタン args['button'] を押す。args['press_needs'] = 設定の名前 (config の属性) を
#                      書くと、その設定がオフのときは押さない (離すのはいつでも)。0.1.20 までの trigger_press_button などと同じ。
#   'vjoy_zone_button' スティックの押し込み。押した瞬間のスティックの位置の区画 (VirtualPad.get_trackpad_zone) のボタンを押す。
#                      離したら、その手の区画のボタン (左 4〜8 / 右 12〜16) を全部離す。args['hand'] = 'left' / 'right'
#   'vjoy_axis'        入力の値 (0.0〜1.0) を vJoy の軸 args['axis'] (HID_USAGE_* の名前) に出す。0x8000 倍して int
#   'vjoy_dpad'        (0.1.22) 'right.stick_dir' と 'left.pov_mode' から、POV args['pov'] か ボタン args['buttons'] (上 下 左 右) を出す。
#                      中身は Joystick._dpad_output (0.1.21 までの十字キーの出し方そのまま)。2 つの入力の両方に同じ行を割り当てる
#   'key'              (0.1.47) 入力が True の間、キーボードのキー args['key'] (KEY_SCANCODES の名前、または 'sc:0x1E' の形) を押す。
#                      args['keys'] = [...] なら同時押し (書いた順に押して、逆の順に離す)。Windows の SendInput にスキャンコードで送る
#                      (DirectInput で読むゲームにも届く)。ゲームの窓が前にないと届かない。AC8 の武器の直接選択用 (HOTAS の割り当てが無いので)。
#   'view'             (0.1.47) 入力が True の間、頭の向きを vJoy の RX / RY に出す (Joystick._view_rxry。基準は 'view.ref')。args は無し。
#   どの命令も、バスへの経路の名前は 'in:' + 入力の名前 (bus_status で見える)。
INPUT_BINDINGS_ENABLED = True              # [CONFIG] (0.1.21) True = 生の入力を InputLayer に通す / False = 0.1.20 まで (VirtualPad が vJoy へ書く。比べる用)

TRIGGER_BUTTON_FROM = 'analog'             # [CONFIG] (0.1.24) トリガーのボタン 1 / 9 の出し方: 'analog' = アナログの値の引き切り ('<手>.trigger_full') /
                                           #   'steamvr' = SteamVR の「押した」イベント (0.1.23 まで。比べる用)

DEFAULT_INPUT_BINDINGS = [                 # [CONFIG] 割り当ての既定値 (入力の名前, 命令, 引数)。トリガーのボタンは TRIGGER_BUTTON_FROM で下の 2 組から選ぶ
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
    ('left.pov_mode', 'vjoy_dpad', {'pov': 1, 'buttons': [19, 20, 21, 22]}),     # 0.1.22: 十字キー (モードが変わったとき)
    ('right.stick_dir', 'vjoy_dpad', {'pov': 1, 'buttons': [19, 20, 21, 22]}),   # 0.1.22: 十字キー (方向が変わったとき)
]

INPUT_PROFILE_FILE = 'default.json'        # [CONFIG] (0.1.25) 起動時に読むプロファイル (INPUT_PROFILE_DIR の中のファイル名、またはフルパス)。None = 読まずにコードの既定
INPUT_PROFILE_CONTINUE_LAST = True         # [CONFIG] (0.1.47) True = 前回最後に使ったプロファイル (users/vc_user.json の 'profile.last') を起動時に読む。
                                           #   そのファイルが profiles/ に無いときは INPUT_PROFILE_FILE。False = 0.1.46 まで (いつも INPUT_PROFILE_FILE)

DPAD_BUTTONS = None                        # [CONFIG] (0.1.45) None = 十字キーは POV だけ。[上, 下, 左, 右] = 十字キーモードでないとき
                                           #   (右パネルが無いとき) 右スティックの向きでこのボタンを押す (0.1.44 までは [19, 20, 21, 22])。
                                           #   プロファイルの 'dpad.buttons' が優先
INPUT_ALIASES = {                          # [CONFIG] (0.1.45) プロファイルに書ける別名 → 中の名前。ABXY は Touch 系のコントローラーの並び
    'left.x': 'left.a',                    #   (A・X = SteamVR の A ボタン、B・Y = アプリのメニューのボタン)。ほかのコントローラーでは
    'left.y': 'left.menu',                 #   違うかもしれないので、コンフィグの LOG ▸ BTN LOG の [BTN] の行で確かめる
    'right.b': 'right.menu',
}

PANEL_STICK_DEADZONE = 0.60  # [CONFIG] (0.1.30) 倒した量 (0〜1) がこれ以上になったら選ぶ (それ未満では選びを変えない。選んだ項目は残る)。'panel.stick_deadzone' (0.1.55)
PANEL_STICK_RELEASE = 0.45   # [CONFIG] (0.1.35) 一度倒したあと、これ未満に戻るまでは倒したままとみなす (01 の Q19、VirtualDPad と同じ)。'panel.stick_release' (0.1.55)
PANEL_TILT_EXEC = 'centre'   # [CONFIG] (0.1.53) 右パネルの「倒して実行する項目」の決め方 (連絡箱 #154/006)。'panel.tilt_exec' (0.1.54)
                             #   'centre' = 0.1.52 まで (中央から倒した瞬間と、倒したまま隣の項目へ滑ったときに実行。PANEL_STICK_RELEASE 未満まで戻すと次を実行できる)
                             #   'threshold' = 倒し量が PANEL_TILT_EXEC_MIN を越えた瞬間に実行。PANEL_TILT_EXEC_MIN - PANEL_TILT_REARM_MARGIN を下回ったら
                             #   再装填 (中央まで戻さなくてよい。決定 B、ユーザー 2026-12-01)
PANEL_TILT_EXEC_MIN = 0.80   # [CONFIG] (0.1.53) 'threshold': 実行の閾値 T (倒し量 0〜1)。'panel.tilt_exec_min' (0.1.54)
PANEL_TILT_REARM_MARGIN = 0.05   # [CONFIG] (0.1.53) 'threshold': T からこれだけ戻したら再装填する幅 (T ちょうどで揺れて実行が連発しないため)。'panel.rearm_margin'
                                 #   大きくしすぎない: 戻しが大きいと、押し直すときに角度がずれて隣の項目を選ぶ (ユーザーの体験、#154/006)
PANEL_TILT_SLIDE_EXEC = False    # [CONFIG] (0.1.53) 'threshold': True = T を越えたまま隣の項目へ滑り込んでも実行する / False = しない。'panel.slide_exec'
                                 #   (一度 T - 幅 を下回ってから越えた項目だけ実行)。決定 B とは別の選択肢 (#154/006)
PANEL_PRESS_SEC = 0.10       # [CONFIG] (0.1.34) パネルの項目でボタンを出すとき、押している時間 [秒] (0.1.41: 押しっぱなしのときは、これが最短の時間)

PANEL_ITEM_HOLD = True       # [CONFIG] (0.1.41) True = 実行した操作 (トリガーの半押し / スティックを倒したまま) を続けている間、項目のボタンを押したままにする。
                             #   False = 0.1.40 まで (PANEL_PRESS_SEC だけ押して離す)。項目ごとに "hold": true / false でも決められる

# (0.1.62 2026-12-06) EngineStart。パネルの項目 "command": "engine_start" をダブルトリガー (ENGINE_DOUBLE_SEC 以内に 2 回実行) で
# エンジンを かける / 止める。止めている間 (Joystick.engine_on = False):
#   - HUD を隠す。パネルは ENGINE START の項目・それを含むフォルダ・CONFIG だけ見せる (ほかは空き、選べない)。
#   - ゲームへの出力を止める: 操縦桿は中立、スロットルは 0 (自動で発艦しないように。かけたときも 0 から)、クルーズは切る。
#     割り当ての命令はパネルの実行 (panel_execute) だけ通す。'engine.off_pad' = true なら、ボタンと十字キー (POV) もゲームへ出す
#     (ゲームのメニューを操作するため)。
#   - かけたとき: 'engine.reboot_on_start' = true なら HUD REBOOT (パネルも描き直す)、false なら HUD を出し直す。
#   - (0.1.63) 項目に "single": {"command": "vjoy_button" / "key", "args": {...}} を書くと、1 回目の実行でそのボタン / キーも出す
#     (ゲーム側のエンジン始動などを同じ項目に載せる)。2 回目 (ダブル) はエンジンの切り替えだけ。
#   - 起動時: 'engine.start_off' = true なら止めた状態から始まる。プロファイルを読み込んだときも、その値に合わせる (0.1.62)。
#   - 'engine.keep_window' = true (既定) なら、HUD の中身だけ消して、覗く窓のふち (HUD_WINDOW_EDGE_PX の縦線) は残す。
ENGINE_DOUBLE_SEC = 0.6                    # [CONFIG] (0.1.62) ENGINE START の 2 回の実行をダブルとみなす間 [秒]

# ■ 決まり (正本は非公開の作業メモの「01 の 3.6 トリガーのロック」。ここはそれをコードにしたもの)
#   - 判定はアナログの値 (Controller.axis) だけで行う。SteamVR の「押した」イベントは混ぜない。平均も取らない。
#   - 区間 (ヒステリシス): 値が TRIGGER_HALF 以上で「半押しの区間」、TRIGGER_FULL 以上で「引き切りの区間」に入る。
#     どちらも、値が TRIGGER_RELEASE 以下に戻るまで出ない (その間の小さな揺れでは出入りしない)。
#   - ロック: 割り当てのある操作のうち、先に成り立ったものをすぐ実行する。トリガーが TRIGGER_RELEASE 以下に戻るまで、
#     同じトリガーの別の操作は成り立たない。半押しに割り当てがあれば、引き切っても引き切りは成り立たない
#     (例: 右パネルで GEAR を選んでいる間は GUN が出ない)。半押しに割り当てが無ければ、引き切ったときに引き切りが成り立つ。
#     同じ更新で両方の区間に入ったら半押しを先にする。
#   - 解除の直後: 戻ったと決まった更新では、新しい操作を成り立たせない (受付は次の更新から)。
#   - 長押しの続き (機銃など) は、成り立った操作の側の決まりに任せる。ここは「どれが成り立っているか」だけを持つ。
#   - (0.1.26 / 0.1.28) 二段: TRIGGER_MODE (プロファイルでは settings の 'input.trigger_mode') で選ぶ。
#       'lock'   上のロック (既定)。
#       'both'   半押しと引き切りがそれぞれ成り立つ。引き切っている間も半押しは成り立ったまま (A を押したまま 9 番も)。
#       'switch' 切り替わる二段。引き切りが成り立ったら半押しを外す (A を離して 9 番だけ)。戻るまで引き切りのまま。
#     二段 ('both' / 'switch') の半押しは、すぐには出さない: 値が TRIGGER_HALF_DELAY_SEC の間、半押しの区間にとどまったら出す。
#     その前に引き切りの区間に入ったら、その引き (戻るまで) では半押しを出さない (引き切りたいときに A が先に一瞬出るのを避ける)。
#     待ちの間に TRIGGER_RELEASE 以下へ戻したら、半押しを TRIGGER_TAP_HOLD_SEC だけ出す (軽く叩いたときも半押しとして効く)。
#     どちらも TRIGGER_RELEASE 以下に戻ると外れる。今はプロファイル全体で 1 つ。パネルの項目ごとに変えるのは、
#     パネルの項目の JSON を決めるときに足す。
#   - (0.1.26) 振動: TRIGGER_HAPTIC = True (プロファイルでは 'input.trigger_haptic') なら、半押しが成り立ったとき、
#     または半押しに割り当てがあるトリガーで引き切りが成り立ったときに、そのコントローラーを 1 回短く震わせる。
#     引き切りだけの割り当て (ふつうの射撃) では震わせない (トリガーの底の手応えで分かるため)。
#     ゲーム側の振動を拾う仕組みを作るときに、この振動と混ぜるかどうかを決める (今は別々)。
TRIGGER_HALF = 0.25                        # [CONFIG] (0.1.23) 半押しの区間に入る値 (出発点の例。実機で直す)
TRIGGER_FULL = 0.90                        # [CONFIG] (0.1.23) 引き切りの区間に入る値 (出発点の例)
TRIGGER_RELEASE = 0.10                     # [CONFIG] (0.1.23) 戻ったと見なす値。ロックもここで外れる (クルーズのダブルクリックのしやすさにも効く)
TRIGGER_MODE = 'lock'                      # [CONFIG] (0.1.28) 'lock' / 'both' / 'switch' (上の説明)。プロファイルの 'input.trigger_mode' が優先
TRIGGER_HALF_DELAY_SEC = 0.15              # [CONFIG] (0.1.28) 二段で半押しを出すまでの待ち [秒]。短いと引き切るときに A が出やすく、長いと半押しが遅れる。
                                           #   プロファイルの 'input.trigger_half_delay' が優先。'lock' では使わない (ロックの決まりを変えないため)
TRIGGER_TAP_HOLD_SEC = 0.08                # [CONFIG] (0.1.28) 二段で、待ちの間に戻したときに半押しを出しておく時間 [秒]

TRIGGER_HAPTIC = True                      # [CONFIG] (0.1.26) 半押しが成り立ったときに震わせるか (上の説明)。プロファイルの 'input.trigger_haptic' が優先
TRIGGER_HAPTIC_STRENGTH = 3999             # [CONFIG] (0.1.26) 1 回のパルスの長さ [マイクロ秒] (triggerHapticPulse に渡す値。最大 3999。区画の振動は 1000)。
                                           #   0.1.27: 1500 では弱すぎた (実機) ので最大に
TRIGGER_HAPTIC_PULSES = 4                  # [CONFIG] (0.1.27) 1 回の合図で続けて出すパルスの数 (多いほど長く強く感じる)。1 = 0.1.26 と同じ短さ
TRIGGER_HAPTIC_INTERVAL_SEC = 0.012        # [CONFIG] (0.1.27) パルスの間隔 [秒] (タイマーで出すので 60Hz のループは止めない)

# --- (0.1.47) キーボードへの出力 (命令 'key') -----------------------------------------------------------------
# ゲームによっては、HOTAS (vJoy) に割り当てられない操作がキーボードにだけある (AC8 の武器の直接選択、ユーザーの試験 2026-11-26)。
# そのため、パネルの項目や割り当てから、キーボードのキーを押せるようにした。Windows の SendInput に、仮想キーでなくスキャンコードで送る。
# 押しているキーは KeyboardOut が数えていて、同じキーを 2 か所から押しても、両方が離すまで離さない。release_all で全部離す。
KEY_SCANCODES = {   # [CONFIG] (0.1.47) キーの名前 → (スキャンコード, 拡張キーか)。名前は大文字・小文字を区別しない
    'ESC': (0x01, False), '1': (0x02, False), '2': (0x03, False), '3': (0x04, False), '4': (0x05, False),
    '5': (0x06, False), '6': (0x07, False), '7': (0x08, False), '8': (0x09, False), '9': (0x0A, False), '0': (0x0B, False),
    'MINUS': (0x0C, False), 'EQUALS': (0x0D, False), 'BACKSPACE': (0x0E, False), 'TAB': (0x0F, False),
    'Q': (0x10, False), 'W': (0x11, False), 'E': (0x12, False), 'R': (0x13, False), 'T': (0x14, False), 'Y': (0x15, False),
    'U': (0x16, False), 'I': (0x17, False), 'O': (0x18, False), 'P': (0x19, False), 'LBRACKET': (0x1A, False), 'RBRACKET': (0x1B, False),
    'ENTER': (0x1C, False), 'LCTRL': (0x1D, False), 'A': (0x1E, False), 'S': (0x1F, False), 'D': (0x20, False), 'F': (0x21, False),
    'G': (0x22, False), 'H': (0x23, False), 'J': (0x24, False), 'K': (0x25, False), 'L': (0x26, False), 'SEMICOLON': (0x27, False),
    'APOSTROPHE': (0x28, False), 'GRAVE': (0x29, False), 'LSHIFT': (0x2A, False), 'BACKSLASH': (0x2B, False),
    'Z': (0x2C, False), 'X': (0x2D, False), 'C': (0x2E, False), 'V': (0x2F, False), 'B': (0x30, False), 'N': (0x31, False),
    'M': (0x32, False), 'COMMA': (0x33, False), 'PERIOD': (0x34, False), 'SLASH': (0x35, False), 'RSHIFT': (0x36, False),
    'NUMPAD_MULTIPLY': (0x37, False), 'LALT': (0x38, False), 'SPACE': (0x39, False), 'CAPSLOCK': (0x3A, False),
    'F1': (0x3B, False), 'F2': (0x3C, False), 'F3': (0x3D, False), 'F4': (0x3E, False), 'F5': (0x3F, False), 'F6': (0x40, False),
    'F7': (0x41, False), 'F8': (0x42, False), 'F9': (0x43, False), 'F10': (0x44, False), 'F11': (0x57, False), 'F12': (0x58, False),
    'NUMPAD7': (0x47, False), 'NUMPAD8': (0x48, False), 'NUMPAD9': (0x49, False), 'NUMPAD_MINUS': (0x4A, False),
    'NUMPAD4': (0x4B, False), 'NUMPAD5': (0x4C, False), 'NUMPAD6': (0x4D, False), 'NUMPAD_PLUS': (0x4E, False),
    'NUMPAD1': (0x4F, False), 'NUMPAD2': (0x50, False), 'NUMPAD3': (0x51, False), 'NUMPAD0': (0x52, False), 'NUMPAD_PERIOD': (0x53, False),
    'NUMPAD_ENTER': (0x1C, True), 'RCTRL': (0x1D, True), 'NUMPAD_DIVIDE': (0x35, True), 'RALT': (0x38, True),
    'HOME': (0x47, True), 'UP': (0x48, True), 'PGUP': (0x49, True), 'LEFT': (0x4B, True), 'RIGHT': (0x4D, True),
    'END': (0x4F, True), 'DOWN': (0x50, True), 'PGDN': (0x51, True), 'INSERT': (0x52, True), 'DELETE': (0x53, True),
}

# ■ 決まり (正本は非公開の作業メモの「01 の 3.7 スロットル A/B モード、ブレーキ」と「3.8 クルーズ」。ここはそれをコードにしたもの)
#   - ブレーキ: パネルの項目 "command": "brake" を選んでいる間だけ、そのパネルの側のトリガーのアナログ値 ('<手>.trigger_value') を読む
#     (左パネル = 左トリガー)。生の値を読む命令はブレーキの項目にだけあるので、他の項目でトリガーを引いてもブレーキにならない (3.6)。
#     BRAKE の項目をトリガーで「実行」してもボタンは出さない (項目の実行 = アナログブレーキ、Q26 の R4)。ログに 1 行出すだけ。
#     計算: トリガーの値 → brake.start〜brake.full を 0〜1 に → brake.curve 乗 → brake.smooth_sec でなめらかに → brake.max 倍。
#     方式 brake.method (A モード): 'pseudo' = スロットルの出力から引く (0 未満にしない。ゲームにブレーキが無いとき) /
#       'axis' = brake.axis の軸に出す (その軸の元の割り当ては外す) / 'button' = 量が brake.button_on 以上で brake.button を押す
#       (離すのはその 8 割未満。ばたつき防止)。B モードでは方式によらず SL1 に出す。
#   - クルーズ: "command": "cruise"、"args": {"action": ...}
#       'toggle' (既定) 選んだだけでは何もしない。トリガーのダブルクリック (panel.double_click_sec 以内に 2 回半押し。0.1.47 までは cruise.double_click_sec) で入る / 切る (Q13)。
#                その項目へスティックを 2 回倒す (cruise.double_tilt_sec 以内) と、標準とセンターを切り替える。選ぶために倒した 1 回目も数える。
#       'on' / 'off' / 'center'  1 回のトリガーで入る / 切る / 標準とセンターを切り替える (確かめ用。メニューにも使える)。
#     入ったとき: 標準 = そのときのスロットルの値を保つ / センター = 50% (HUD は CRUISE C)。CRUISE_MODE_Power が数値ならその値。
#     (0.1.43) クルーズの間にスロットルをつかむと、つかんだ瞬間にレバーをクルーズの値に合わせ、つかんでいる間はレバーの値を出す
#     (cruise.adjust = 'temporary': 離すとクルーズの値に戻る / 'set': 離したところが新しいクルーズの値 / 'locked': 0.1.42 と同じく変わらない)。
#     cruise.exit_on_move が数値なら、つかんだスロットルをつかんだときからそれ以上動かすと切れる。
#     切ったとき、スロットルはクルーズの値から続く (Joystick がつかみ直しの基準を合わせるので跳ばない)。
#     クルーズ中はスロットルのリミッターを止める。プロファイルを切り替えるとクルーズは切れる (DriveAssist を作り直す)。
#   - スロットルの出し方 throttle.mode:
#       'A' (既定) スロットル = RZ (今まで通り)。
#       'B' ゲームパッド向け (AC8 の互換モードなど)。throttle.b_center_neutral = true (既定) なら、レバーの 50% より前 = アクセル (SL0)、
#           後ろ = ブレーキ (SL1)。ブレーキの項目の量と比べて大きい方を SL1 に出す (両方同時に入ることもある。AC8 のハイ G ターン)。
#           false なら SL0 = レバーの値そのまま、SL1 = ブレーキの項目の量。RZ にも今まで通りスロットルを出す (使わないゲームは割り当てない)。
#           SL0 / SL1 に出していた元のトリガーの軸の割り当て ('vjoy_axis') は外す (同じ軸を 2 つが書くと揺れるため)。
#   - 設定はプロファイルの settings (下の DRIVE_ASSIST_SETTINGS の名前) が優先、無ければ [CONFIG]。ブレーキの項目の args に
#     'brake.' を除いた名前 (例 {"method": "axis", "max": 0.6}) を書くと、その項目だけ変わる。おかしい値は警告して [CONFIG] の値。
#   - vJoy へは書かない。書くのは Joystick._drive_frame (throttle_outputs() の結果を書く)。HUD の値も Joystick が渡す。
THROTTLE_MODE = 'A'                        # [CONFIG] (0.1.42) スロットルの出し方 'A' (RZ) / 'B' (アクセル SL0 + ブレーキ SL1)。'throttle.mode' が優先
THROTTLE_B_CENTER_NEUTRAL = True           # [CONFIG] (0.1.42) B モードで、レバーの真ん中をニュートラルにする (前 = アクセル、後ろ = ブレーキ)。'throttle.b_center_neutral'
BRAKE_METHOD = 'pseudo'                    # [CONFIG] (0.1.42) ブレーキの方式 'pseudo' / 'axis' / 'button' (A モード)。'brake.method'
BRAKE_MAX = 1.0                            # [CONFIG] (0.1.42) 効きの最大値 0〜1 (疑似ブレーキならスロットルから引く最大の量)。'brake.max'
BRAKE_CURVE = 1.0                          # [CONFIG] (0.1.42) 引き具合の曲がり方 (1 = まっすぐ、2 = 引き始めがゆるい、0.5 = 引き始めから強い)。'brake.curve'
BRAKE_SMOOTH_SEC = 0.08                    # [CONFIG] (0.1.42) トリガーにブレーキが追いつくまでの時間 [秒] (0 = すぐ。大きいほどなめらか)。'brake.smooth_sec'
BRAKE_START = 0.10                         # [CONFIG] (0.1.42) ブレーキが効き始めるトリガーの値 (TRIGGER_RELEASE と同じにしてある)。'brake.start'
BRAKE_FULL = 0.95                          # [CONFIG] (0.1.42) ブレーキが最大になるトリガーの値。'brake.full'
BRAKE_AXIS = 'HID_USAGE_SL1'               # [CONFIG] (0.1.42) 'axis' のときの軸 (BRAKE_AXES のどれか)。'brake.axis'
BRAKE_BUTTON = 28                          # [CONFIG] (0.1.42) 'button' のときの vJoy ボタン (仮の番号)。'brake.button'
BRAKE_BUTTON_ON = 0.5                      # [CONFIG] (0.1.42) 'button' のとき、ボタンを押すブレーキの量 (0〜1)。'brake.button_on'
PANEL_DOUBLE_CLICK_SEC = 0.40              # [CONFIG] (0.1.42) トリガーの 2 回の半押しの間がこれ以内ならダブルクリック [秒]。クルーズと VIEW (0.1.48) で使う。
                                           #   'panel.double_click_sec' (0.1.48 で cruise.double_click_sec から改名。古い名前も読む)
CRUISE_DOUBLE_TILT_SEC = 0.60              # [CONFIG] (0.1.42) スティックの 2 回の倒しの間がこれ以内なら、標準 / センターを切り替える [秒]。'cruise.double_tilt_sec'
CRUISE_EXIT_ON_MOVE = None                 # [CONFIG] (0.1.42) None = ダブルクリックだけで切れる。数値 (0〜1) = つかんだスロットルをこれ以上動かしたら切れる。'cruise.exit_on_move'
# (0.1.45) アンチデッドゾーン: ゲーム側に変えられないデッドゾーン (AC7・AC8 は約 20%) があるとき、出力を 0 から始めずこの値から始めて打ち消す。
#   0.20 ≒ Steam のコントローラー設定のアンチデッドゾーン 6500 (32767 を 100% とした値)。中央のある軸は左右 (前後) それぞれに、
#   スロットルは 0 からの片側にかける。軸ごとに別々 (Steam の「四角」と同じ考え方)。0 = かけない (0.1.44 までと同じ)。
#   STICK_ADZ_BUFFER より小さい入力は 0 のまま (手のぶれでふらつかないように)。アンチデッドゾーンが 0 の軸には、この幅もかけない。
STICK_ANTI_DEADZONE_X = 0.0                # [CONFIG] (0.1.45) 操縦桿の左右 (ロール、vJoy X)。'stick.anti_deadzone_x'
STICK_ANTI_DEADZONE_Y = 0.0                # [CONFIG] (0.1.45) 操縦桿の前後 (ピッチ、vJoy Y)。'stick.anti_deadzone_y'
STICK_ANTI_DEADZONE_Z = 0.0                # [CONFIG] (0.1.45) 操縦桿のひねり (ヨー、vJoy Z)。'stick.anti_deadzone_z'
THROTTLE_ANTI_DEADZONE = 0.0               # [CONFIG] (0.1.45) スロットル (vJoy RZ、B モードのアクセル SL0)。'throttle.anti_deadzone'
STICK_ADZ_BUFFER = 0.02                    # [CONFIG] (0.1.45) これより小さい入力は 0 のまま (0〜0.2)。'stick.adz_buffer'
# (0.1.47) デッドゾーン: こちら側で、中央付近の小さな倒し (ひねり) を 0 にする。残りは 0 から 1 に引き伸ばす (端の値は変わらない)。
#   アンチデッドゾーンとは逆の働き。AC8 で MOD を入れないとヨーがすぐ入ってしまったため (ユーザーの試験 2026-11-26)。
#   アンチデッドゾーンと両方かけたときは、先にデッドゾーン、そのあとアンチデッドゾーン。カーブはかけない (ユーザー: 今は要らない)。
STICK_DEADZONE_X = 0.0                     # [CONFIG] (0.1.47) 操縦桿の左右 (ロール、vJoy X)。0〜0.5。'stick.deadzone_x'
STICK_DEADZONE_Y = 0.0                     # [CONFIG] (0.1.47) 操縦桿の前後 (ピッチ、vJoy Y)。'stick.deadzone_y'
STICK_DEADZONE_Z = 0.0                     # [CONFIG] (0.1.47) 操縦桿のひねり (ヨー、vJoy Z)。'stick.deadzone_z'
# (0.1.49) 出力ランプ: Steam の入力の設定の「出力ランプ」の最小値 / 最大値にならう (ロールとピッチだけ。ユーザーの指示 2026-11-29)。
#   最小値 = 中央からこの量までの倒しは 0 (ドリフト対策。記事のおすすめは 3〜8%)。最大値 = この量まで倒すと出力が端 (倒す距離を短くする)。
#   間はまっすぐ引き伸ばす。デッドゾーンのあと、アンチデッドゾーンの前にかける。軸ごとに別々 (他の軸の倒し方によらない)。
STICK_RAMP_MIN_X = 0.0                     # [CONFIG] (0.1.49) ロール (vJoy X) の出力ランプの最小値 0〜0.5。'stick.ramp_min_x'
STICK_RAMP_MIN_Y = 0.0                     # [CONFIG] (0.1.49) ピッチ (vJoy Y) の出力ランプの最小値 0〜0.5。'stick.ramp_min_y'
STICK_RAMP_MAX_X = 1.0                     # [CONFIG] (0.1.49) ロールの出力ランプの最大値 0.5〜1 (1 = 端まで倒して端)。'stick.ramp_max_x'
STICK_MAX_ANGLE_X = 45.0                   # [CONFIG] (0.1.50) ロール: この角度 [度] まで傾けると vJoy X が端。小さいほど敏感。'stick.max_angle_x'
STICK_MAX_ANGLE_Y = 45.0                   # [CONFIG] (0.1.50) ピッチ: この角度まで傾けると vJoy Y が端。'stick.max_angle_y'
STICK_ANGLE_MODE = 'sacc'                  # [CONFIG] (0.9.1) 操縦桿の角度の計算: 'sacc' (既定) = SACC と同じ式 / 'rotvec' = 回転ベクトル (0.9.0 まで)。sacc は上と前の向きから角度を出す。'stick.angle_mode'
STICK_MAX_ANGLE_Z = 45.0                   # [CONFIG] (0.1.50) ヨー (ひねり): この角度まで傾けると vJoy Z が端 (ヨーが敏感なら大きく)。'stick.max_angle_z'
STICK_RAMP_MAX_Y = 1.0                     # [CONFIG] (0.1.49) ピッチの出力ランプの最大値 0.5〜1。'stick.ramp_max_y'

# (0.1.47) VIEW: パネルの項目 (命令 'view') を実行している間 (押しっぱなしの間)、頭の向きを vJoy の RX / RY に出す (視点の移動)。
#   AC8 のカットシーンなどで、アナログスティックの視点移動が効かないときの代わり (ユーザーの案 2026-11-26)。離すと RX / RY は元に戻る。
#   スロットルの RX (左手のひねり) / RY (左手の前後) は、THROTTLE_RXRY_OUTPUT = False で出さなくできる (そのとき RX / RY は中央)。
#   スロットルの角度を使うアクションは「気が向いたら」(ユーザー)。今は作っていない。
THROTTLE_RXRY_OUTPUT = True                # [CONFIG] (0.1.47) スロットルの RX / RY を vJoy へ出すか (0.1.46 までは常に出していた)。'throttle.rxry_output'

VIEW_REF = 'hud'                           # [CONFIG] (0.1.47) 頭の向きの基準: 'hud' = 基準の目から HUD の中心を見た向きが 0 /
                                           #   'room' = ルームの正面 (SteamVR の着座位置のリセットで決まる向き) が 0。'view.ref'
VIEW_RANGE_YAW_DEG = 90.0                  # [CONFIG] (0.1.47) 頭を左右にこの角度向けたら RX が端 (0 か 1)。'view.range_yaw_deg'
VIEW_RANGE_PITCH_DEG = 60.0                # [CONFIG] (0.1.47) 頭を上下にこの角度向けたら RY が端。'view.range_pitch_deg'
VIEW_DEADZONE_DEG = 3.0                    # [CONFIG] (0.1.47) この角度までの向きは 0 (中央) にする。'view.deadzone_deg'
VIEW_INVERT_X = False                      # [CONFIG] (0.1.47) True = 右を向くと RX が小さくなる。'view.invert_x'
VIEW_INVERT_Y = False                      # [CONFIG] (0.1.47) True = 上を向くと RY が小さくなる (既定は上で大きくなる)。'view.invert_y'
VIEW_DOUBLE_BUTTON = 10                    # [CONFIG] (0.1.48) VIEW の項目をダブルクリックしたときに押す vJoy ボタン (項目に "double" が無いとき)。'view.double_button'
                                           #   10 = Xbox パッドの右スティック押し込みを DirectInput にしたときの番号 (ユーザー)。
VIEW_DOUBLE = 'button'                     # [CONFIG] (0.1.51) ダブルクリックで押すもの: 'button' = VIEW_DOUBLE_BUTTON / 'key' = VIEW_DOUBLE_KEY / 'off' = 使わない。'view.double'
VIEW_DOUBLE_KEY = 'V'                      # [CONFIG] (0.1.51) 'key' のときのキー (KEY_SCANCODES の名前)。'view.double_key'

THROTTLE_SENSITIVITY = 1.4                 # [CONFIG] (0.1.52) スロットルの感度 (手の動き × これ)。大きいほど短い距離で 0〜100%。'throttle.sensitivity'
CRUISE_TRAVEL_CUT = 0.0                    # [CONFIG] (0.1.52) クルーズ中につかんだとき、稼働距離を何 % 短くするか (0〜90)。'cruise.travel_cut'
CRUISE_TRAVEL_CUT_CENTER = 0.0             # [CONFIG] (0.1.52) C クルーズ (センター) のときの同じもの。'cruise.travel_cut_center'
PANEL_BG_HIDE_ENGINE_OFF = False           # [CONFIG] (0.1.64) True = エンジンを止めている間だけ、左右のパネルの背景を消す (文字・選び・◎ は残す)。
                                           #   ユーザー 2026-12-08: 停止中のパネルの背景がゲームの字幕にかぶさる。'panel.bg_hide_engine_off'
PANEL_BG_ALPHA = 0.43                      # [CONFIG] (0.1.52) パネルの背景の濃さ 0 (透明)〜1 (透けない)。0.43 ≒ 0.1.51 までの 110 / 255。'panel.bg_alpha'
PANEL_TEXT_SCALE = 1.0                     # [CONFIG] (0.1.61) パネルの文字 (項目と階層) の大きさの倍率 (0.5〜2.0)。扇形に入らないときは今までどおり縮める。'panel.text_scale'
PANEL_TILT_DEG = 0.0                       # [CONFIG] (0.1.52) パネルの傾き [度]。プラスで上の端が奥へ倒れる (斜面を見上げる形)。'panel.tilt_deg'
CRUISE_ADJUST = 'temporary'                # [CONFIG] (0.1.43) クルーズ中にスロットルをつかんで動かしたとき: 'temporary' = つかんでいる間だけレバーの値
                                           #   (離すとクルーズの値に戻る) / 'set' = 離したところを新しいクルーズの値にする / 'locked' = 動かしても変わらない。'cruise.adjust'

# ■ 決まり (正本は非公開の作業メモの「01 の 3.2・3.4・3.5」と「04 の 2 章」。ここはそれをコードにしたもの)
#   - 出入り: 両スティックを上 (真上から CONFIG_GESTURE_ANGLE_DEG 以内、倒し量 CONFIG_GESTURE_MIN 以上) に CONFIG_GESTURE_SEC 保つ (Q6)。
#     両方が上になった時点で候補にし、その間は左右のパネルの選び・移動・実行をまとめて止める (R2)。HUD の段に進み具合を出す。
#     途中でどちらかが外れたら取り消し。出入りしたあとも取り消したあとも、両スティックが中央に戻るまで普通の入力に戻さない。
#     十字キーモードの間は入れない。ゲームのパネルの項目 "command": "config" でも入れる。
#   - 入ったとき: パネルの項目で押しているボタンと、押している入力を全部離す。その後は割り当ての命令を呼ばない (ゲームへ出さない)。
#     CONFIG_HOLD_AXES なら、操縦桿とスロットルの軸は入ったときの値のまま (クルーズも続く)。ブレーキは効かせない。
#   - 出たとき: ゲームのパネルの階層と選びはそのまま。スロットルのつかみ直しの基準を合わせ直す (跳ばないように)。
#   - 左 = コンフィグメニュー (8 項目固定。ルートの 1 は何もしない予約、下の階層の 1 は戻る)。スティックで選ぶと選びは残る。
#     フォルダと「戻る」は、倒したまま CONFIG_TILT_CONFIRM_SEC たつと動く (トリガー不要。出入りの操作とぶつからないよう少し待つ)。
#     項目は左トリガーの半押しで実行する (選択肢の項目は次の値へ、動作の項目は実行、プロファイルは切り替え)。
#   - 右 = 補助: 左で設定の項目を選んでいる間、その値の変え方を出す。選択肢 = 1〜n に値 / 数値 = 1 +小 2 -小 3 +大 4 -大 5 既定 6 元に戻す。
#     倒したまま CONFIG_TILT_CONFIRM_SEC で 1 回実行 (中央に戻してまた倒すと、もう 1 回)。選びは戻すと消える。
#   - 変えた値はすぐ効かせ、users/ のファイルに自動で保存する (プロファイルの settings は users/Config/、HUD の見せ方は users/vc_user.json)。
#     throttle.mode を変えたら、同じプロファイルを読み直す (元のトリガーの軸の割り当てを戻すため)。
#   - プロファイルの一覧は自動で作る (2〜7 番、あふれたら 8 番 = 次へ)。切り替えたら PREV (直前の 1 件に戻す) が先頭に出る (Q26)。
CONFIG_GESTURE_SEC = 1.5                   # [CONFIG] (0.1.43) 両スティックを上に保つ時間 [秒] (01 の 3.4 は 1〜2 秒)
CONFIG_GESTURE_ANGLE_DEG = 30.0            # [CONFIG] (0.1.43) 真上からこの角度以内なら「上」
CONFIG_GESTURE_MIN = 0.70                  # [CONFIG] (0.1.43) 「上」とみなす倒し量 (R2 の確かめの道具と同じ 0.7)
CONFIG_TILT_CONFIRM_SEC = 0.25             # [CONFIG] (0.1.43) CONFIG_EXEC = 'hold' のとき、倒しただけで動く項目の待ち [秒]

CONFIG_EXEC = 'flick'                      # [CONFIG] (0.1.45) 'config.exec' (0.1.55)。コンフィグのパネルの実行: 'flick' = 倒しきって素早く中央に戻したとき (VRChat の
                                           #   アクションメニュー風。倒したままでは何も起きない) / 'hold' = 倒したまま CONFIG_TILT_CONFIRM_SEC (0.1.44 まで)。
                                           #   どちらでも、左トリガーの半押しで左の選んでいる項目を実行できる
CONFIG_FLICK_MIN = 0.80                    # [CONFIG] (0.1.45) 'flick': 倒しきったとみなす倒し量 (0.1.53: 0.85 → 0.80、ユーザー案「80% を行き戻り」)。'config.flick_min' (0.1.54)
CONFIG_FLICK_BACK = 0.75                   # [CONFIG] (0.1.53) 'flick': 倒しきった後、これ未満に戻したら実行 (0.1.52 までは PANEL_STICK_RELEASE 未満 = 中央まで)。'config.flick_back' (0.1.54)。
                                           #   戻しを小さくして、押し直すときに角度がずれて隣を選ぶのを防ぐ (#154/006)。実行したら、もう一度倒しきるまで実行しない
CONFIG_FLICK_RETURN_SEC = 0.25             # [CONFIG] (0.1.45) 'flick': 倒しきった所から戻し (CONFIG_FLICK_BACK 未満) までをこの時間以内にしたら実行。'config.flick_return_sec' (0.1.55)
CONFIG_FLICK_REARM_GAP = 0.15             # [CONFIG] (0.1.62) 'flick' で実行したあと、CONFIG_FLICK_BACK よりこれだけ内側まで戻すまでは、次の倒しきりを数えない
CONFIG_FLICK_REPEAT_SEC = 0.35             # [CONFIG] (0.1.62) 'flick' の同じ手の実行の最短の間 [秒]。境目にスティックを保つと実行が続き、
                                           #   保存と描き直しでパネルが固まった (#164、2026-12-06)。この 2 つで連続の実行を止める
CONFIG_HOLD_EXEC_SEC = 1.5                 # [CONFIG] (0.1.62) 'hold_exec' の付いた項目 (POS RESET、右の DEFAULT など戻せない操作) は、
                                           #   倒したままこの秒数で実行する (素早く戻す・トリガーでは実行しない)。誤って実行しないため (ユーザー 2026-12-06)
CONFIG_HOLD_AXES = True                    # [CONFIG] (0.1.43) コンフィグ中、操縦桿とスロットルの軸を入ったときの値のままにする (False = 動かせる)
RIGHT_PANEL_BLOCKED_BY_LEFT = True         # [CONFIG] (0.1.43) 左スティックを倒している間は右パネルを動かさない (01 の 3.4。出入りの操作と右パネルの 1 番がぶつからないように)

# ■ 決まり (正本は非公開の作業メモの「01 の 3.1・3.2」)
#   - 左右のパネルは、HUD とは別のオーバーレイ。奥行き表示 (fakefar) なしで単純に描く (01 の 3.1)。
#     置き場所は HUD と同じ座席の空間 (TrackingUniverseSeated) で、HUD の窓の下 (自動)。位置と大きさは [CONFIG]。
#   - 絵は主スレッドが PIL で描き、変わったとき (階層・選び・十字キーモード・位置) だけ HUD に渡す。
#     (0.1.37) HUD の描画スレッドが GL のテクスチャに上げて setOverlayTexture で渡す (HudPlateOverlay.panel_request)。
#     HUD が無いとき (HUD を作れなかったとき) はパネルも出ない。
#   - 配置は Q19: n 等分、1 番が真上、時計回り。境目の線の長さ・中心の円・文字までの距離は n によらず固定 (Q23)。
#   - (0.1.47) 丸い線は描かず (PANEL_RINGS)、境目の斜線は両端を少し削る (PANEL_DIVIDER_TRIM)。選んでいる扇形は暗い緑で塗る。
#   - 選んでいる項目の扇形を薄く塗る。書いていない番号 (エラーの NONE) は赤紫、NONE と REST は薄い色 (Q25、Q29-1)。
#   - 上に今の階層 (パンくず) を出す。オンの項目の短いバー (Q23) は、項目のオン / オフをまだ持っていないので後で。
#   - 十字キーモードの間、右パネルは動かない。隠すかは PANEL_HIDE_RIGHT_IN_POV (0.1.40 から既定は隠さない)。
PANEL_DRAW_ENABLED = True                  # [CONFIG] (0.1.36) パネルを描く (False = 描かない。HUD の dbg_pnl の段だけ)
PANEL_OVERLAY_POS = None                   # [CONFIG] (0.1.36) パネルの中心 {'left_game': (x, y, z), 'right_game': (x, y, z)} [m]。
                                           #          HUD_PLATE_POS と同じ座席の空間。None = HUD の窓の下の端から自動 (0.1.37)
PANEL_BELOW_HUD_GAP_M = 0.02               # [CONFIG] (0.1.37) 自動の位置: HUD の窓の下の端とパネルの上の端の間 [m]
PANEL_SIDE_OFFSET_M = 0.10                 # [CONFIG] (0.1.37) 自動の位置: HUD の窓の中心から左右のパネルの中心までの横の距離 [m]
PANEL_OVERLAY_WIDTH_M = 0.16               # [CONFIG] (0.1.36) パネルの幅 [m]
PANEL_TEX_PX = 512                         # [CONFIG] (0.1.36) パネルの絵の大きさ [px] (正方形)
PANEL_BG = (0, 0, 0, 110)                  # [CONFIG] (0.1.36) 背景の円の色 (R, G, B, 不透明度)。None = 背景なし (01 の Q22)
PANEL_COLOR = HUD_COLOR_GREEN              # [CONFIG] (0.1.36) 線と文字の色
PANEL_COLOR_DIM = (130, 255, 180, 110)     # [CONFIG] (0.1.36) NONE / REST の文字の色
PANEL_COLOR_ERROR = (255, 0, 255, 255)     # [CONFIG] (0.1.36) エラーの NONE (書いていない番号) の色 (赤紫、Q29-1)
PANEL_COLOR_SELECT = (0, 45, 25, 200)      # [CONFIG] (0.1.36) 選んでいる扇形の塗り。(0.1.47) 明るい緑 (130, 255, 180, 70) だと文字が読みにくいので、
                                           #   暗い緑にした (ユーザー 2026-11-26)。色を付けない暗さだけなら (0, 0, 0, 200)
PANEL_SELECT_ALPHA = round(PANEL_COLOR_SELECT[3] / 255.0, 2)   # [CONFIG] (0.1.55) 選んでいる扇形の塗りの濃さ 0 (透明)〜1。既定は上の 4 つ目の値 (200)。'panel.select_alpha'

PANEL_BG_SHAPE = 'circle'                  # [CONFIG] (0.1.47) 背景 (PANEL_BG の色) の形: 'circle' = 丸 (0.1.46 まで) / 'square' = 四角 / 'none' = 出さない。
                                           #   プロファイルの 'panel.bg_shape' が優先 (VC コンソールで選べる。ユーザー 2026-11-26)
PANEL_RINGS = False                        # [CONFIG] (0.1.47) 外と中心の丸い線を描く (0.1.46 までは描いていた)。SACC にならって消した (ユーザー 2026-11-26)
PANEL_SELECT_SHAPE = 'straight'            # [CONFIG] (0.1.54) 選んでいる扇形の外側と内側の辺: 'straight' = 直線 (ユーザー #145/018、0.1.53 は外側だけ) /
                                           #   'arc' = 円弧 (0.1.52 まで)。'panel.select_shape'

PANEL_SELECT_MARK = 'both'                 # [CONFIG] (0.1.61) 選んでいる項目の印: 'sector' = 扇形の塗りだけ (0.1.60 まで) / 'arrow' = 中心から項目へ向く矢印だけ /
                                           #   'both' = 両方。矢印の絵は media/hotas_sacc/selectdiaglam_arrow.png (ユーザーの素材 2026-12-01)。'panel.select_mark'

PANEL_ARROW_SCALE = 1.0                    # [CONFIG] (0.1.61) 矢印の長さの倍率 (1.0 = 中心から文字の手前まで。素材は左右対称なので大きさだけ)。'panel.arrow_scale'
PANEL_INNER_RING = True                    # [CONFIG] (0.1.61) 中心の円 (内側の円の線) を描く。ユーザーの作例 (2026-12-04、SACC の形)。'panel.inner_ring'
                                           #   (PANEL_RINGS = True のときは外の円といっしょに 0.1.46 までの形で描く)
PANEL_PING_FILE = 'selectdiaglam_ping.png' # [CONFIG] (0.1.61) 実行中の項目の印 (台形、ping)。中心の円のすぐ外に、項目の向きに置く (細い方が中心)
PANEL_PING_SIZE = 0.075                    # [CONFIG] (0.1.61) ping の幅 (パネルの絵の幅に対する割合)
PANEL_PING_INSET = 0.5                     # [CONFIG] (0.1.61) ping の長さのうち、中心の円の線より内側に入れる割合。0 = 線のすぐ外から、
                                           #   0.5 = 線をまたいで半分ずつ (SACC の見た目。ユーザー 2026-12-04「外に寄りすぎ」)
PANEL_PING_COLOR = (130, 255, 80, 255)     # [CONFIG] (0.1.61) クルーズ (標準) が入っているときの ping の色 (素材の明るい緑)
PANEL_PING_COLOR_CENTER = (80, 200, 255, 255)   # [CONFIG] (0.1.61) クルーズ (センター、CRUISE C) のときの ping の色 (色分け。ユーザー案 2026-12-04)
PANEL_STICK_DOT = True                     # [CONFIG] (0.1.61) パネルの中心にスティックの位置の点 (◎) を出す。'panel.stick_dot'
                                           #   描画スレッドが、パネルの絵 (作り直さない) と点を出力のテクスチャに重ねて描く (HudPlateOverlay._panel_compose。
                                           #   ユーザー 2026-12-04「HUD のような描画形式」。別のオーバーレイだと矢印がちらついた)
PANEL_STICK_DOT_SIZE = 0.09                # [CONFIG] (0.1.61) 点の直径 (パネルの高さに対する割合)
PANEL_STICK_DOT_RANGE = 1.0                # [CONFIG] (0.1.61) スティックを倒しきったときの点の位置 (1.0 = 中心の円のふち)
PANEL_STICK_DOT_COLOR = (130, 255, 180, 255)   # [CONFIG] (0.1.61) 点の色 (外の輪は同じ色、中は塗る = ◎)
PANEL_ASPECT = 1.15                        # [CONFIG] (0.1.61) パネルの横長の割合 (横 / 縦、1.0〜2.0)。項目の間隔と背景だけを横に広げ、文字・中心の円・
                                           #   矢印は伸ばさない。SACC のパネルは横長 (ユーザー 2026-12-04)。'panel.aspect'。パネルの高さは panel.width_m、
                                           #   幅は panel.width_m x この値
PANEL_ARROW_FILE = 'selectdiaglam_arrow.png'   # [CONFIG] (0.1.61) 矢印の絵。下の端の真ん中 = 中心、上 = 矢の先 として回す
PANEL_DIVIDER_TRIM = 0.10                  # [CONFIG] (0.1.47) 境目の斜線の両端を、線の長さのこの割合ずつ削る (0 = 中心の円から外の円まで)
POV_MODE_NEEDS_EXTRA_TOUCH = True          # [CONFIG] (0.1.40) 十字キーモードに入るのは「左スティックのタッチ + POV_MODE_EXTRA_TOUCH_IDS (Y) のタッチ」のときだけ。False = 0.1.39 までと同じ (スティックのタッチかアプリメニューだけで入る)
POV_MODE_EXTRA_TOUCH_IDS = [1]             # [CONFIG] (0.1.40) 一緒に触れているボタンの番号 (openvr の EVRButtonId)。0.1.41: 1 = k_EButton_ApplicationMenu = 左 Y ボタン (実機で確かめた。7 = X)
PANEL_HIDE_RIGHT_IN_POV = False            # [CONFIG] (0.1.36) 十字キーモードの間、右パネルを隠す (0.1.40: 既定は隠さない。にいちごさんの決定)
PANEL_GLYPH_SIDE = 'left'                  # [CONFIG] (0.1.46) 項目のボタン番号から自動で出すパッドの印を、ラベルの 'left' (左) / 'right' (右) に出す。
                                           #   'off' = 自動では出さない (ラベルに書いた {A} と、項目の "glyph" に書いた印だけ)。プロファイルの 'panel.glyph_side' が優先
PANEL_GLYPH_MAP = {                        # [CONFIG] (0.1.46) vJoy のボタン番号 → パッドの印の名前 (HUD_BUTTON_GLYPHS)。プロファイルの 'panel.glyph_map' が優先 (全部を置き換える)
    '1': 'A', '2': 'B', '3': 'X', '4': 'Y', '5': 'LB', '6': 'RB',   #   既定は DirectInput の Xbox のパッドの並び
    '7': 'VIEW', '8': 'MENU', '9': 'LS', '10': 'RS',                #   (作業資料室/パッド_DirectInputのボタン番号_XboxOne.jpg)
}
PANEL_GLYPH_GAP = 0.25                     # [CONFIG] (0.1.46) 印とラベルの間 (文字の大きさに対する割合)

HUD_NOTICE_ROWS = None  # [CONFIG] 上から並べる順番 (中身は _joystick.py の hud_build_notice_rows。ここは None、_joystick.py を読むときに入る)
