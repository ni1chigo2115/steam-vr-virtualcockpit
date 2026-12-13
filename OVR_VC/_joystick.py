# -*- coding: utf-8 -*-
"""
OVR_VC/_joystick.py ― SteamVR Virtual Cockpit: VR 操縦桿 + スロットル (vJoy 出力) と SACC 風 HUD

■ この説明は、後でこのファイルを触る人 / 他の LLM・チャット向け
  動作環境 (変えないこと):
    - Windows, ポータブル Python 3.5.3 64bit  → f文字列・型注釈・:=・数値の _ 区切り・*args の後ろのカンマは使えない。
      dict は順序が保証されないので、順序が大事な設定はリストにする。
    - pyopenvr 1.0.0701 (同梱の古い版)  → 新しい版と関数の引数が違うものがある (try/except TypeError で両対応している)。
        getDeviceToAbsoluteTrackingPose(universe, predict, count) / getComponentState(name, comp) など。
    - Pillow, glfw, PyOpenGL (HUD 用)。GPU は RTX 3060、ヘッドセットは Quest 3。
    - 呼び出し元: OVR_VC/wheel.py が Joystick() を引数なしで作り、毎フレーム update(left_ctr, right_ctr)。
      self.device (vJoy), self.config は親クラス VirtualPad (_virtualpad.py) が用意する。継承順は変えないこと。
      0.1.19 から、Joystick は self.device を InputBus (出力のバス) で包む。vJoy へは必ず self.device の
      set_button / set_axis / set_cont_pov で出す (self.device._sdk を直接呼ぶと、バスを通らず OR も見張りも効かない)。
      0.1.21 から、コントローラーのボタン・トリガーは InputLayer を通る (生の入力 → 名前つきの入力 → 割り当て → 命令 → バス)。
      新しい入力の出し方は、命令 (InputLayer.COMMANDS) と割り当て (DEFAULT_INPUT_BINDINGS) に足す。生の値を vJoy へ直接書かないこと。
  0.1.75 から、このファイルは本体 (Joystick など) だけ。分けたもの: 設定の変数 = vc_config.py、版 = vc_version.py、users/ の設定 = vc_usersettings.py、
    ログ = vc_log.py、HUD = vc_hud (本体) / vc_hud_parts (下回り)、入力 → 割り当て → vJoy へ出す道 = vc_inout.py。import の向きは一方向 (下のものが上を読まない)。
    読み込んだときに動く処理は、このファイルの先頭の 3 行 (hud_log_install → vc_single_instance_guard → vc_log_install) だけ。
  設定:
    - ユーザーが変える変数には "# [CONFIG]" を付けてある (後で設定ファイルにまとめる予定)。新しい設定にも必ず付ける。
  詳しい説明 (コンソールのキー・版ごとの変更 (0.1.x)・構成・HUD の信号・座標・テスト) は docs/joystick_説明.md にある
  (2026-12-05 にこのファイルの先頭から移した。ファイルが大きくなりすぎたため。版を上げたら、そちらに変更を書き足す)。

"""
import os
import json
import threading
import math
import time
import openvr
try:
    import msvcrt          # Windows: コンソールのキー入力(Cキー)でピボット計測を起動
except ImportError:
    msvcrt = None

from OVR_VC import vc_config as C       # (0.1.74) [CONFIG] の変数はここ。C.名前 で読み書きする (from import は禁止: 値が凍る)
from OVR_VC import vc_paths
from OVR_VC import vc_settings
from OVR_VC.vc_log import HUD_LOG, hud_log_install, vc_log_install, vc_single_instance_guard, console_window_show, vc_gui_alive, VcLink, vc_gui_start   # (0.1.75) ログは vc_log.py

# 読み込んだとき最初にやること。順番はこのとおり (HUD のログの包み → 二重起動の防止 → ログのファイルの包み)。vc_log.py は関数を置くだけで、import しても何も起きない。
hud_log_install()
vc_single_instance_guard()
vc_log_install()

# (0.1.75) HUD は vc_hud.py (本体) と vc_hud_parts.py (GL を使わない下回り) に分けた
from OVR_VC.vc_hud_parts import HudFonts, hud_indicator_defs, hud_build_notice_rows
from OVR_VC.vc_hud import (hud_cycle_shift_switch_vsync, hud_toggle_shift_vsync_target, hud_toggle_dpad_log, hud_toggle_pose_thread,
                           hud_toggle_fixed_ref, hud_toggle_crosshair, hud_toggle_late_shift, hud_cycle_texture_freeze, hud_toggle_jitter_csv,
                           hud_adjust_predict_extra, hud_tracking_diagnose, _read_head_pose, HudGLContext, HudPlateOverlay)
# (0.1.76) 入力 → 割り当て → vJoy へ出す道は vc_inout.py
from OVR_VC.vc_inout import (VirtualDPad, InputBus, INPUT_PROFILE_DIR, startup_profile_file, load_input_profile, list_input_profiles,
                             PanelState, ENGINE_SETTINGS, assist_cfg, InputLayer, vjoy_axis_id,
                             DRIVE_ASSIST_SETTINGS, _assist_setting)
# (0.1.77) 計算だけの道具は vc_math.py
from OVR_VC.vc_math import get_controller_quaternion, deadzone_centered, ramp_centered, anti_deadzone_centered, anti_deadzone_one_sided
# (0.1.77) パネルの描画とコンフィグモードは vc_panel.py
from OVR_VC.vc_panel import ConfigPanelState, CONFIG_LABELS, config_value_text, ConfigMode, panel_bg_shape, draw_panel_image
from OVR_VC.vc_usersettings import load_user_settings, save_user_setting   # (0.1.75) users/ の設定ファイルの読み書きは vc_usersettings.py
from OVR_VC.vc_version import app_version_text   # (0.1.75) 版は vc_version.py
from OVR_VC.pyvjoy.vjoydevice import (
    HID_USAGE_X, HID_USAGE_Y, HID_USAGE_Z,
    HID_USAGE_RX, HID_USAGE_RY, HID_USAGE_RZ,
    HID_USAGE_SL0, HID_USAGE_SL1             # 0.1.21: トリガーの軸 (InputLayer の 'vjoy_axis' が使う)
)
from OVR_VC._virtualpad import VirtualPad, RightTrackpadAxisDisablerMixin, LeftTrackpadAxisDisablerMixin


# ==============================================================================
# HUD-SWAP: 解決済み。原因は軸の「呼び名」の取り違え (下の _stick_outputs を参照)。
# 計算側の名前を直したので、HUDの入れ替えは不要になった (既定 False)。
# ==============================================================================
HUD_SWAP_YAW_ROLL = False


# ==============================================================================
# [CONFIG] HUD ユーザー設定 ― ユーザーが触る変数はここに集めてある ("# [CONFIG]" で検索)
# ==============================================================================
# 後でまとめて設定ファイル(throttle_pivot.json のようなもの)に移す予定の変数には、すべて [CONFIG] を付けてある。
# 座標の約束: x = 右が+ / y = 上が+ / z = 手前が+ (SteamVRのシート座標, 単位はメートル)。
#             位置を (右, 上) で書く変数は、右と上が+、メートルは HUD_SCALE=1.0 のときの値。


C.HUD_NOTICE_ROWS = hud_build_notice_rows()  # (0.1.74) 上から並べる順番。変数は vc_config.py にあり、中身はこの関数で作って入れる


JOY_LOG_CSV = None                  # 例: 'joy_log.csv' を指定すると、出力値を60Hzで記録 (ゲーム画面との比較用)

# ==============================================================================
# [CONFIG] スロットル・アクセラレータ・リミッター (メインスロットル throttle_z 専用)
# ==============================================================================

# ※ スロットルの値に関わらず 50% のクルーズにする「センタークルーズ」のフラグは、仮想ボタンで代用できるかもしれない

# ==============================================================================
# 左コントローラーの「手首ピボット補正」 (スロットルの中心ズレ対策)
# ==============================================================================
# コントローラーの原点は手首より前にあるため、手首を支点に縦回転(ピッチ)させると
# 原点が弧を描き、手は動かしていないのに z が変化してスロットルが動いてしまう。
# 「コントローラー原点 → 手首」のローカル座標オフセット o を使い、
#     手首位置 = 原点位置 + R * o        (R = コントローラーの回転行列)
# を入力にすれば、回転だけでは値が動かなくなる。
# o は機種・持ち方で変わるので、下の値を直接書くか、キャリブレーションで求める:
#     joystick.start_throttle_pivot_calibration()   # 左グリップは離したまま、手首を支点に
#     (約3秒、縦・横・ひねりを大きめに回す)          # 腕自体は動かさない
#     joystick.finish_throttle_pivot_calibration()  # 結果が表示され、そのまま適用される
THROTTLE_PIVOT_OFFSET = (0.0, -0.03, 0.0)   # (x, y, z) メートル。(0,0,0) = 補正なし

# SteamVR のレンダーモデル部品 (コントローラー原点からの各部品の位置) から
# 「握り(handgrip)の中心」を自動取得してオフセットに使う。None = 使わない。
# 優先順位: 計測結果 (設定の throttle.pivot) > レンダーモデル部品 > 上の THROTTLE_PIVOT_OFFSET
THROTTLE_REF_COMPONENT = 'handgrip'
THROTTLE_PIVOT_KEY = 'throttle.pivot'                  # (0.1.70) users/vc_user.json の settings: 計測したオフセット [x, y, z]
THROTTLE_PIVOT_LOCK_KEY = 'throttle.pivot_locked'        # (0.1.70) true = 値を固定する (C キーの計測をしない)。旧い throttle_pivot.json が読み取り専用だった人は移行で true になる
# 旧い置き場所 (0.1.69 まで): パッケージの中の throttle_pivot.json。起動のとき 1 回だけ設定へ移し、ファイルは .migrated に名前を変えて残す
THROTTLE_PIVOT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'throttle_pivot.json')


def pivot_locked():
    """(0.1.70) ピボットの値を固定してあるか (固定 = 計測を始めない)。0.1.69 までの「throttle_pivot.json が読み取り専用」の代わり。"""
    try:
        return load_user_settings(None).get(THROTTLE_PIVOT_LOCK_KEY) is True
    except Exception:
        return False


def _pivot_from_value(v):
    """設定の値 ([x, y, z]) を (x, y, z) の float に。形が違えば None。"""
    try:
        if isinstance(v, (list, tuple)) and len(v) == 3:
            return (float(v[0]), float(v[1]), float(v[2]))
    except Exception:
        pass
    return None


# コンソールで C キー → 3秒後(振動1回)から5秒間計測 → 完了(振動2回)で保存・適用
PIVOT_CAL_DELAY_SEC = 3.0
PIVOT_CAL_RECORD_SEC = 5.0


def _device_index(ctr):
    i = ctr.id
    return int(i.value) if hasattr(i, 'value') else int(i)


def query_component_offset(ctr, comp_name):
    """SteamVR のレンダーモデルから、コントローラー原点→部品(comp_name)の位置(m)を得る。失敗時 None。"""
    try:
        vrsys = openvr.VRSystem()
        rm = openvr.VRRenderModels()
        idx = _device_index(ctr)
        model = vrsys.getStringTrackedDeviceProperty(idx, openvr.Prop_RenderModelName_String)
        # pyopenvr の版でシグネチャが違う:
        #   旧(同梱 1.0.0701): getComponentState(name, comp) -> (ok, controllerState, modeState, componentState)
        #   新(2.x)          : getComponentState(name, comp, controllerState, modeState) -> (ok, componentState)
        try:
            out = rm.getComponentState(model, comp_name)
        except TypeError:
            res = vrsys.getControllerState(idx)
            cstate = res[1] if isinstance(res, tuple) else res
            out = rm.getComponentState(model, comp_name, cstate, openvr.RenderModel_ControllerMode_State_t())
        if isinstance(out, tuple):
            ok, comp = out[0], out[-1]
        else:
            ok, comp = True, out
        if not ok:
            return None
        m = comp.mTrackingToComponentLocal.m
        o = (float(m[0][3]), float(m[1][3]), float(m[2][3]))
        if max(abs(v) for v in o) > 0.3 or max(abs(v) for v in o) < 1e-5:
            return None
        return o
    except Exception as e:
        print("[Throttle] レンダーモデル部品の取得に失敗: {}: {}".format(type(e).__name__, e))
        return None


class PivotCalibrator:
    """pose(回転R, 位置t) の列から、固定点(手首)に最も近づくローカルオフセット o を最小二乗で解く。
    R o - w = -t  (w = 手首の世界座標。未知) を 6 変数(o, w)として解く。"""

    def __init__(self):
        self.samples = []

    def add(self, m):
        R = [[m[i][j] for j in range(3)] for i in range(3)]
        t = [m[i][3] for i in range(3)]
        self.samples.append((R, t))

    def solve(self, ridge=1e-9):
        n = len(self.samples)
        if n < 30:
            return None, "サンプル不足 ({}件)".format(n)
        A = [[0.0] * 6 for _ in range(6)]
        B = [0.0] * 6
        for R, t in self.samples:
            for i in range(3):
                row = [R[i][0], R[i][1], R[i][2], 0.0, 0.0, 0.0]
                row[3 + i] = -1.0
                for a in range(6):
                    B[a] += row[a] * (-t[i])
                    for b in range(6):
                        A[a][b] += row[a] * row[b]
        for a in range(6):
            A[a][a] += ridge * n
        # ガウス消去
        M = [A[i][:] + [B[i]] for i in range(6)]
        for c in range(6):
            piv = max(range(c, 6), key=lambda r: abs(M[r][c]))
            if abs(M[piv][c]) < 1e-12:
                return None, "回転が足りません (特異)"
            M[c], M[piv] = M[piv], M[c]
            for r in range(c + 1, 6):
                f = M[r][c] / M[c][c]
                for k in range(c, 7):
                    M[r][k] -= f * M[c][k]
        x = [0.0] * 6
        for r in range(5, -1, -1):
            x[r] = (M[r][6] - sum(M[r][k] * x[k] for k in range(r + 1, 6))) / M[r][r]
        o = (x[0], x[1], x[2])
        if max(abs(v) for v in o) > 0.4:
            return None, "オフセットが大きすぎます {} (腕も動いた可能性)".format(tuple(round(v, 3) for v in o))
        return o, "ok"


# ==============================================================================
# スロットル制御クラス ( sensitivity 変数を追加 )
# ==============================================================================
class Throttle():

    def __init__(self, size=0.2, inverted=False, starting=0, sensitivity=1.0, enable_limiter=False):
        self.throttle_z = starting
        self.throttle_z_raw = starting 
        self.throttle_real_world_z = 0
        self.throttle_at_real_world_z = 0
        self.throttle_relative_zeroed = False
        self.throttle_grabbed = False
        self.invertion = -1 if inverted else 1
        self.size = size
        self.throttle_sensitivity = 1.4 # コンフィグ用感度設定変数
        self._last_delta = 0.0
        self.enable_limiter = enable_limiter  # スロットル専用リミッターを有効にするか
        self._limiter_bypassed = False        # リミッター超過後、緑に戻るまで自由操作にするフラグ
        self.accel_threshold = None           # (0.1.76) None = C.THROTTLE_ACCEL_THRESHOLD (使うときに読む)。入れるのは set_accel_threshold
        self.cruise_active = False            # (0.1.42) クルーズ中か (Joystick が毎フレーム set_cruise_active で入れる)。クルーズ中はリミッターを止める

    def set_cruise_active(self, on):
        """(0.1.76) クルーズ中か。Joystick が毎フレーム入れる (外から属性を直接書かない)。"""
        self.cruise_active = bool(on)

    def set_accel_threshold(self, v):
        """(0.1.76) 加速の判定の敷居 ('throttle.accel_threshold')。Joystick が毎フレーム入れる。"""
        self.accel_threshold = v

    @property
    def x(self):
        if self.size == 0:
            return 0
        val = self.throttle_z / self.size
        return max(0.0, min(1.0, val))

    def set_sensitivity(self, s):
        """(0.1.52) 感度を変える。変わったら、つかんでいる手の今の位置から測り直す (感度が変わった瞬間に出力が跳ばないように)。"""
        s = float(s)
        if s != self.throttle_sensitivity:
            self.throttle_sensitivity = s
            self.throttle_relative_zeroed = False
            self._last_delta = 0.0

    def grabbed(self):
        self.throttle_grabbed = True

    def ungrabbed(self):
        self.throttle_grabbed = False

    def reset_to_center(self):
        self.throttle_z = self.size * 0.5
        self.throttle_relative_zeroed = False

    def update(self, value):
        if self.throttle_grabbed:
            val_inv = value * self.invertion
            if not self.throttle_relative_zeroed:
                self.throttle_real_world_z = val_inv
                self.throttle_at_real_world_z = self.throttle_z
                self.throttle_relative_zeroed = True
            else:
                # 【修正】差分 (delta) に対して感度を乗算する
                delta = (val_inv - self.throttle_real_world_z) * self.throttle_sensitivity
                new_z = self.throttle_at_real_world_z + delta

                # ==============================================================
                # 【アクセラレータ・リミッターシステム】 (スロットル専用)
                # ==============================================================
                target_limit = self.size * C.THROTTLE_ACCEL_LIMIT_RATIO
                if self.enable_limiter and C.THROTTLE_ACCELERATOR_LIMITTER and not self.cruise_active:   # 0.1.42: 予約の CRUISE_MODE_ENABLED から
                    # スロットルが再び制限値以下（緑の領域）に戻ったらバイパスを解除
                    if self.throttle_z <= target_limit:
                        self._limiter_bypassed = False

                    if self._limiter_bypassed:
                        # すでにリミッターを超えており、まだ緑に戻っていない場合は自由に上下可能
                        self._last_delta = delta
                    else:
                        velocity = delta - self._last_delta
                        self._last_delta = delta

                        if new_z > target_limit:
                            thr = self.accel_threshold if self.accel_threshold is not None else C.THROTTLE_ACCEL_THRESHOLD   # 0.1.47: 'throttle.accel_threshold'
                            if velocity < thr and self.throttle_z <= target_limit + 0.001:
                                new_z = target_limit
                            else:
                                # 勢いが足りているので、100%に飛ばさずアナログ操作のまま突破させる (緑に戻るまで自由)
                                self._limiter_bypassed = True
                else:
                    self._last_delta = delta

                self.throttle_z = new_z

                if self.throttle_z < 0:
                    self.throttle_z = 0
                elif self.throttle_z > self.size:
                    self.throttle_z = self.size
        else:
            self.throttle_relative_zeroed = False
            self._last_delta = 0.0


# ==============================================================================


# --- (0.1.61) 起動時の設定 ---------------------------------------------------------------------------
# HUD を作る前に、起動するプロファイルの settings から [CONFIG] の変数を上書きする (ユーザー 2026-12-05: プログラムにしか無い
# 変数を GUI からも変えたい)。2026-12-06: 再起動は要らない。STARTUP_LIVE_KEYS はその場で、ほかは HUD REBOOT (HUD だけ作り直す) で効く。
# (settings の名前, 変数の名前, 種類 'bool' / 'float' / 'text', 下限, 上限)。'hud.board_dist_m' は HUD_PLATE_POS の z (奥行き)。
# 'exp.' は実験・デバッグ用 (VC コンソールの「実験・デバッグ」の見出し)。
# (0.1.73) 一覧は vc_settings.py の表から作る (where が startup / startup_live の行)。(設定の名前, [CONFIG] の変数名, 種類, 下限, 上限)。
#   各設定の説明は言語ファイル (setting.<キー>.help)。HUD REBOOT で効くものと、その場で効くもの (STARTUP_LIVE_KEYS) がある。
STARTUP_SETTINGS = [(r[vc_settings.KEY], r[vc_settings.VAR], r[vc_settings.KIND], r[vc_settings.LO], r[vc_settings.HI])
                    for r in vc_settings.SETTINGS if r[vc_settings.WHERE] in ('startup', 'startup_live')]
HUD_TEXT_OK_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 /.-+'   # (0.1.61) HUD の文字 (Hornet) で安全に描ける字
# (0.1.61 2026-12-06) その場で効く起動時の設定 (毎フレーム読む値)。ほかは HUD を作るときに使うので、HUD REBOOT
# (コンフィグの POSITION ▸ HUD ▸ HUD REBOOT、VC コンソールのボタン、コマンド hud_reboot) で効く。プログラムの再起動は要らない。
STARTUP_LIVE_KEYS = tuple(vc_settings.keys_where('startup_live'))   # (0.1.73) 表の where = startup_live の行
_STARTUP_BASE = {}                         # 起動時の設定を入れる前の [CONFIG] の値 (設定を消したときに戻す。2 回目に掛け算しない)


def apply_startup_live(key, value):
    """(0.1.61 2026-12-06) STARTUP_LIVE_KEYS の 1 つを、その場で [CONFIG] の変数に入れる (ほかの変数には触らない)。
    value が None なら [CONFIG] の値に戻す。入れた値の表示の文字を返す。使えない値なら None。"""
    for k, name, kind, lo, hi in STARTUP_SETTINGS:
        if k != key:
            continue
        if name not in _STARTUP_BASE:
            _STARTUP_BASE[name] = getattr(C, name)
        if value is None:
            setattr(C, name, _STARTUP_BASE[name])
            return '既定'
        if kind == 'bool' and isinstance(value, bool):
            setattr(C, name, value)
        elif kind == 'float' and isinstance(value, (int, float)) and not isinstance(value, bool):
            setattr(C, name, max(float(lo), min(float(hi), float(value))))
        else:
            print("[Settings] Warning: {} の値 {!r} は使えません ({})".format(key, value, kind))
            return None
        return config_value_text(key, getattr(C, name))
    return None


def startup_settings_sig(settings):
    """(0.1.62) HUD を作るときに使う起動時の設定 (STARTUP_LIVE_KEYS 以外) の値の組。HUD を作ったときと違えば HUD REBOOT が要る。"""
    st = settings if isinstance(settings, dict) else {}
    return tuple((k, repr(st.get(k))) for k, _n, _t, _lo, _hi in STARTUP_SETTINGS if k not in STARTUP_LIVE_KEYS)


def apply_startup_settings(settings):
    """(0.1.61) STARTUP_SETTINGS を settings から [CONFIG] の変数に入れる。おかしい値は使わない。変えた名前のリストを返す。
    文字や段に関わる変数が変わったら、通知の段 (HUD_NOTICE_ROWS) を作り直す。HUD を作る前に呼ぶ。"""
    for n in set(r[1] for r in STARTUP_SETTINGS) | set(['HUD_BOARD_BASE_M', 'HUD_WINDOW_BASE_M']):
        _STARTUP_BASE.setdefault(n, getattr(C, n))
    for n, v0 in _STARTUP_BASE.items():          # 2026-12-06: 何度呼んでも同じ結果 (HUD REBOOT で呼び直す)
        setattr(C, n, v0)
    done = []
    for key, name, kind, lo, hi in STARTUP_SETTINGS:
        if not isinstance(settings, dict) or key not in settings:
            continue
        v = settings[key]
        try:
            if kind == 'bool':
                if not isinstance(v, bool):
                    raise ValueError
            elif kind == 'float':
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    raise ValueError
                v = max(float(lo), min(float(hi), float(v)))
            elif kind == 'text':                 # 空 = None (MNVR は元の絵 Bmark.png、BRAKE は出さない)
                v = str(v if v is not None else '').strip().upper() or None
                if v is not None and any(c not in HUD_TEXT_OK_CHARS for c in v):
                    raise ValueError
        except ValueError:
            print("[Settings] Warning: {} の値 {!r} は使えません ({})。[CONFIG] の値のままにします".format(key, settings[key], kind))
            continue
        if key == 'hud.board_dist_m':
            k = float(v) / max(0.05, abs(float(C.HUD_PLATE_POS[2])))     # 板と覗く窓の実寸も同じ割合で (見える角度を保つ。[CONFIG] の値から)
            C.HUD_PLATE_POS = (C.HUD_PLATE_POS[0], C.HUD_PLATE_POS[1], -float(v))
            C.HUD_BOARD_BASE_M = tuple(float(x) * k for x in C.HUD_BOARD_BASE_M)
            C.HUD_WINDOW_BASE_M = tuple(float(x) * k for x in C.HUD_WINDOW_BASE_M)
        else:
            setattr(C, name, v)
        done.append('{} = {}'.format(key, v))
    C.HUD_NOTICE_ROWS = hud_build_notice_rows()
    if done:
        print("[Settings] 起動時の設定: {}".format(', '.join(done)))
    return done


def _axis_short(axis):
    return str(axis).replace('HID_USAGE_', '')


class DriveAssist(object):
    """(0.1.42) ブレーキとクルーズとスロットルの A / B モード (上の説明)。Joystick が 1 つ持ち、プロファイルを読むたびに作り直す。
    vJoy には書かない。brake_frame() でブレーキの量を進め、throttle_outputs() が「どの軸に何を出すか」を返す。
    クルーズを切ったときにスロットルを合わせてほしい値は pop_events() で Joystick が受け取る。"""

    def __init__(self, settings=None):
        settings = settings or {}
        if 'cruise.double_click_sec' in settings and 'panel.double_click_sec' not in settings:   # 0.1.48: 改名した。古いプロファイルも読む
            settings = dict(settings)
            settings['panel.double_click_sec'] = settings['cruise.double_click_sec']
            print("[Assist] 'cruise.double_click_sec' は 'panel.double_click_sec' に名前が変わりました。今の値をそのまま使います (プロファイルの名前を直すと、この行は出なくなる)")
        self.cfg = {}
        for key, cname, kind, lo, hi, choices in DRIVE_ASSIST_SETTINGS:
            self.cfg[key] = _assist_setting(settings, key, getattr(C, cname), kind, lo, hi, choices)
        if self.cfg['brake.start'] >= self.cfg['brake.full']:
            print("[Assist] Warning: brake.start ({}) は brake.full ({}) より小さくしてください。[CONFIG] の値を使います".format(
                self.cfg['brake.start'], self.cfg['brake.full']))
            self.cfg['brake.start'], self.cfg['brake.full'] = C.BRAKE_START, C.BRAKE_FULL
        self.brake = 0.0             # なめらかにしたブレーキの量 0〜1 (brake.max を掛ける前)
        self.brake_out = 0.0         # brake.max を掛けた量 = 出すブレーキ
        self.brake_peak = 0.0        # 今回の引きでいちばん強かった量 (0 に戻ったときのログ用)
        self.brake_cfg = self.cfg    # 今のブレーキの設定 (項目の args で上書きしたもの)
        self._item_cache = {}
        self._btn = None             # 'button' の方式で押している vJoy ボタン (無ければ None)
        self._last_t = None
        self.cruise_on = False
        self.cruise_center = False
        self.cruise_value = None     # 標準のクルーズで保つ値 (入ったときのスロットルの値)
        self._lever_at_on = None     # 入ったときのレバーの値 (cruise.exit_on_move 用)
        self._last_click = None      # 1 回目の半押しの時刻 (ダブルクリック待ち)
        self._last_tilt = None       # (時刻, 項目) 1 回目の倒し
        self._events = []

    # --- 設定 ---
    def _item_cfg(self, args):
        """ブレーキの項目の args で上書きした設定。同じ args は使い回す (毎フレーム警告を出さないため)。"""
        if not args:
            return self.cfg
        key = repr(sorted((str(k), repr(v)) for k, v in args.items()))
        cfg = self._item_cache.get(key)
        if cfg is None:
            sub = {}
            for k, v in args.items():
                sub['brake.' + str(k)] = v
            cfg = dict(self.cfg)
            for k, cname, kind, lo, hi, choices in DRIVE_ASSIST_SETTINGS:
                if k.startswith('brake.') and k in sub:
                    cfg[k] = _assist_setting(sub, k, self.cfg[k], kind, lo, hi, choices, where='ブレーキの項目の args')
            if cfg['brake.start'] >= cfg['brake.full']:
                cfg['brake.start'], cfg['brake.full'] = self.cfg['brake.start'], self.cfg['brake.full']
            self._item_cache[key] = cfg
        return cfg

    def summary(self):
        c = self.cfg
        if c['throttle.mode'] == 'B':
            thr = 'B (アクセル SL0 / ブレーキ SL1{})'.format('、レバーの真ん中がニュートラル' if c['throttle.b_center_neutral'] else '')
        else:
            thr = 'A (RZ)'
        return "[Assist] スロットル {}、ブレーキ {} (最大 {:.0f}%、曲がり {:.1f}、なめらか {:.2f} 秒、{:.2f}〜{:.2f})、クルーズ {} (ダブルクリック {:.2f} 秒)".format(
            thr, self._method_text(c), c['brake.max'] * 100, c['brake.curve'], c['brake.smooth_sec'], c['brake.start'], c['brake.full'],
            '使う' if C.CRUISE_MODE_ENABLED else '使わない', c['panel.double_click_sec'])

    def _method_text(self, cfg):
        if self.cfg['throttle.mode'] == 'B':
            return 'SL1'
        m = cfg['brake.method']
        if m == 'pseudo':
            return '疑似 (RZ から引く)'
        if m == 'axis':
            return '軸 {}'.format(_axis_short(cfg['brake.axis']))
        return 'ボタン {} ({:.0f}% 以上)'.format(cfg['brake.button'], cfg['brake.button_on'] * 100)

    def throttle_axes_text(self):
        return 'SL0 / SL1' if self.cfg['throttle.mode'] == 'B' else 'RZ'

    def brake_text(self, args, side):
        """BRAKE の項目を実行したときの [Panel] の行の後ろの文。"""
        cfg = self._item_cfg(args)
        hand = '左' if side == 'left_game' else '右'
        m = cfg['brake.method']
        if self.cfg['throttle.mode'] == 'B':
            dest = 'vJoy SL1 に出す (B モード)'
        elif m == 'pseudo':
            dest = 'vJoy RZ (スロットル) から引く'
        elif m == 'axis':
            dest = 'vJoy {} に出す'.format(_axis_short(cfg['brake.axis']))
        else:
            dest = '{:.0f}% 以上で vJoy ボタン {} を押す'.format(cfg['brake.button_on'] * 100, cfg['brake.button'])
        return 'ブレーキ: {}トリガーの引き具合を {} (選んでいる間ずっと)'.format(hand, dest)

    # --- ブレーキ ---
    def brake_frame(self, value, active, args, now):
        """毎フレーム。active = ブレーキの項目を選んでいるか、value = その側のトリガーの値 0〜1。返り値 = 出すブレーキの量 0〜1。"""
        cfg = self._item_cfg(args) if active else self.brake_cfg
        dt = 0.0 if self._last_t is None else max(0.0, min(0.1, now - self._last_t))
        self._last_t = now
        target = 0.0
        if active and value is not None:
            x = (float(value) - cfg['brake.start']) / (cfg['brake.full'] - cfg['brake.start'])
            x = max(0.0, min(1.0, x))
            target = x ** cfg['brake.curve'] if x > 0.0 else 0.0
        sm = cfg['brake.smooth_sec']
        if sm <= 0.0:
            self.brake = target
        elif dt > 0.0:
            self.brake += (target - self.brake) * (1.0 - math.exp(-dt / sm))
        if target == 0.0 and self.brake < 0.002:
            self.brake = 0.0
        self.brake_cfg = cfg
        was = self.brake_out
        self.brake_out = self.brake * cfg['brake.max']
        if self.brake_out > 0.0:
            self.brake_peak = max(self.brake_peak, self.brake_out)
        elif was > 0.0:
            print("[Brake] 0 に戻った (いちばん強いとき {:.0f}%)".format(self.brake_peak * 100))
            self.brake_peak = 0.0
        return self.brake_out

    # --- クルーズ ---
    def cruise_target(self):
        """クルーズで保つスロットルの値 0〜1。"""
        if C.CRUISE_MODE_Power is not None:
            try:
                return max(0.0, min(1.0, float(C.CRUISE_MODE_Power)))
            except Exception:
                pass
        if self.cruise_center:
            return 0.5
        return 0.5 if self.cruise_value is None else self.cruise_value

    def _pct(self, v):
        return '{:.0f}%'.format(max(0.0, min(1.0, v)) * 100)

    def cruise_command(self, action, lever, now):
        """CRUISE の項目をトリガーで実行した (半押しが成り立った)。返り値 = ログの文。"""
        if not C.CRUISE_MODE_ENABLED:
            return 'vJoy へは出さない (CRUISE_MODE_ENABLED = False)'
        if action == 'toggle':
            last = self._last_click
            if last is None or now - last > self.cfg['panel.double_click_sec']:
                self._last_click = now
                return 'もう一度すぐ引くとクルーズを{} (まだ vJoy へは出さない)'.format('切る' if self.cruise_on else '入れる')
            self._last_click = None
            action = 'off' if self.cruise_on else 'on'
        if action == 'on':
            if self.cruise_on:
                return 'もうクルーズ中 (vJoy {} は {} のまま)'.format(self.throttle_axes_text(), self._pct(self.cruise_target()))
            self.cruise_on = True
            self.cruise_value = float(lever)
            self._lever_at_on = float(lever)
            return 'クルーズに入る: vJoy {} を {} に保つ{}'.format(
                self.throttle_axes_text(), self._pct(self.cruise_target()), ' (センター)' if self.cruise_center else '')
        if action == 'off':
            return self.cruise_off('トリガー')
        return self.toggle_center()

    def cruise_off(self, why):
        if not self.cruise_on:
            return 'クルーズ中ではない (vJoy へは出さない)'
        v = self.cruise_target()
        self.cruise_on = False
        self._events.append(('lever_to', v))
        return 'クルーズを切る ({}): vJoy {} はスロットルに戻す ({} から続ける)'.format(why, self.throttle_axes_text(), self._pct(v))

    def toggle_center(self):
        self.cruise_center = not self.cruise_center
        mode = 'センター (50%、CRUISE C)' if self.cruise_center else '標準 (入ったときの値を保つ)'
        if self.cruise_on:
            return 'クルーズを{}に切り替え: vJoy {} を {} に'.format(mode, self.throttle_axes_text(), self._pct(self.cruise_target()))
        return '次のクルーズは{} (vJoy へはまだ出さない)'.format(mode)

    def cruise_tilt(self, now, key):
        """CRUISE ('toggle') の項目へスティックを倒した。2 回目なら標準 / センターを切り替えて、ログの文を返す。"""
        last = self._last_tilt
        if last is not None and last[1] == key and now - last[0] <= self.cfg['cruise.double_tilt_sec']:
            self._last_tilt = None
            return self.toggle_center()
        self._last_tilt = (now, key)
        return None

    def check_move(self, lever, grabbed):
        """cruise.exit_on_move: つかんだスロットルを入ったときから大きく動かしたらクルーズを切る。切ったらログの文。"""
        lim = self.cfg['cruise.exit_on_move']
        if not self.cruise_on or lim is None or not grabbed or self._lever_at_on is None:
            return None
        if abs(float(lever) - self._lever_at_on) < lim:
            return None
        self.cruise_on = False
        return 'スロットルを動かしたのでクルーズを切る: vJoy {} はスロットルの値 ({}) に戻す'.format(self.throttle_axes_text(), self._pct(lever))

    def pop_events(self):
        ev, self._events = self._events, []
        return ev

    # --- 出力 ---
    def adjust_grab(self, grabbed):
        """(0.1.43) クルーズ中にスロットルをつかんだ / 離した。返り値 = レバーを合わせてほしい値 (無ければ None) とログの文。
        つかんだ瞬間: レバーをクルーズの値に合わせる (出力が跳ばない)。離した瞬間: 'set' ならそこを新しいクルーズの値にする。"""
        mode = self.cfg['cruise.adjust']
        was = getattr(self, '_adjusting', False)
        if not self.cruise_on or mode == 'locked':
            self._adjusting = False
            return None, None
        if grabbed and not was:
            self._adjusting = True
            self._lever_at_on = self.cruise_target()
            return self.cruise_target(), None
        if not grabbed and was:
            self._adjusting = False
            if mode == 'set':
                return ('set', None)
            return self.cruise_target(), 'スロットルを離したのでクルーズの値 ({}) に戻す'.format(self._pct(self.cruise_target()))
        return None, None

    def adjust_set(self, lever):
        """(0.1.43) 'set': 離したレバーの値を新しいクルーズの値にする (センターは外す)。"""
        self.cruise_value = float(lever)
        self.cruise_center = False
        return 'クルーズの値を {} にした (スロットルを離したところ)'.format(self._pct(lever))

    def throttle_outputs(self, lever):
        """今のレバーの値から、vJoy に出す値を返す: {'rz': 0〜1, 'sl0': 0〜1 か None, 'sl1': 0〜1 か None,
        'axis': (軸の名前, 0〜1) か None, 'buttons': [(番号, 押す / 離す), ...] (変わったときだけ), 'hud_throttle': HUD のバーの値}。
        (0.1.43) クルーズ中でも、つかんで一時調整している間はレバーの値。"""
        thr = self.cruise_target() if (self.cruise_on and not getattr(self, '_adjusting', False)) else float(lever)
        out = {'rz': thr, 'sl0': None, 'sl1': None, 'axis': None, 'buttons': [], 'hud_throttle': thr}
        b = self.brake_out
        cfg = self.brake_cfg
        want = None
        if self.cfg['throttle.mode'] == 'B':
            if self.cfg['throttle.b_center_neutral']:
                acc = max(0.0, (thr - 0.5) * 2.0)
                lever_brake = max(0.0, (0.5 - thr) * 2.0)
            else:
                acc, lever_brake = thr, 0.0
            out['sl0'] = acc
            out['sl1'] = max(lever_brake, b)
        else:
            m = cfg['brake.method']
            if m == 'pseudo':
                out['rz'] = max(0.0, thr - b)
                out['hud_throttle'] = out['rz']
            elif m == 'axis':
                out['axis'] = (cfg['brake.axis'], b)
            else:
                th = cfg['brake.button_on']
                num = int(cfg['brake.button'])
                on = (b >= th * 0.8) if self._btn == num else (b >= th)
                want = num if (on and b > 0.0) else None
        if want != self._btn:
            if self._btn is not None:
                out['buttons'].append((self._btn, False))
            if want is not None:
                out['buttons'].append((want, True))
            self._btn = want
        return out

    def release(self):
        """押しているブレーキのボタンを離す指示 (プロファイルの切り替えの前)。返り値 = [(番号, False)]。"""
        if self._btn is None:
            return []
        b, self._btn = self._btn, None
        return [(b, False)]

    def status_lines(self):
        lines = [self.summary()]
        lines.append("[Assist] ブレーキ {:.0f}% (方式 {})、クルーズ {}{}".format(
            self.brake_out * 100, self._method_text(self.brake_cfg),
            ('中 ' + self._pct(self.cruise_target())) if self.cruise_on else 'なし',
            '、センター' if self.cruise_center else ''))
        return lines


# ==============================================================================
# メイン Joystick クラス
# ==============================================================================


class Joystick(RightTrackpadAxisDisablerMixin, LeftTrackpadAxisDisablerMixin, VirtualPad):
    def __init__(self):
        print("=== {} ===".format(app_version_text()))
        self.amplification = 1
        super().__init__()
        self.x = 0
        self.y = 0
        self._vbtn_state = {}          # vJoy ボタン番号 -> 押されているか (通知インジゲータ用)
        self.bus = None                # InputBus (INPUT_BUS_ENABLED = False か、作れなかったときは None)
        self.inputs = None             # InputLayer (0.1.21。INPUT_BINDINGS_ENABLED = False か、バスが無いときは None)
        self.cruise_center = False     # センタークルーズ中か (0.1.42 から DriveAssist.cruise_center を毎フレーム写す。HUD は 'C' と表示)
        self._hook_vjoy_buttons()
        self._make_input_layer()

        # Throttle に感度 (sensitivity) を設定可能 (例: 1.0 = 標準感度)
        # メインスロットル(throttle_z)のみリミッターを有効化 (enable_limiter=True)
        self.throttle_z = Throttle(size=0.3, inverted=True, sensitivity=1.0, enable_limiter=True)
        self.throttle_y = Throttle(size=0.2, sensitivity=1.0, enable_limiter=False)
        self.throttle_x = Throttle(size=90, sensitivity=1.0, enable_limiter=False)

        self.vclink = None
        try:
            self.vclink = VcLink(self, list_input_profiles)     # 0.1.44: VC コンソールとのつなぎ (状態・命令・コンソールの窓)
        except Exception as e:
            print("[GUI] Warning: VC コンソールとつなげません: {}".format(e))
        if C.VC_GUI_AUTOSTART and not vc_gui_alive():
            vc_gui_start()             # 0.1.42: PC の画面の窓 (ログ・設定・パネルの編集)。0.1.44: もう開いていれば、それを使う
        self.cfgmode = ConfigMode(self)  # 0.1.43: コンフィグモード
        self._config_request = False   # 0.1.43: パネルの項目 'config' で入る
        self._user_applied = False     # 0.1.43: users/vc_user.json を HUD に効かせたか
        self.assist = None             # 0.1.42: ブレーキとクルーズ (DriveAssist)。プロファイルを読むたびに作り直す
        self._hud_holds = {}           # 0.1.42: HUD の印を消すまでの時刻 (_hud_hold)
        self._make_drive_assist()

        self.grabbable_x = Throttle(size=1, starting=0.5)
        self.grabbable_y = Throttle(size=1, starting=0.5)
        self.grabbable_z = Throttle(size=1, starting=0.5)

        self._joystick_grabbed = False
        self.grab_base_q = None

        self.max_angle_range = 60
        # 軸ごとの最大角度[度]。小さいほど敏感。ラダー(yaw)が敏感なら max_angle_yaw を大きくする
        # (0.1.50) 既定は STICK_MAX_ANGLE_*。プロファイルの 'stick.max_angle_x/y/z' があればそちら (_stick_outputs で読む)
        self.max_angle_pitch = C.STICK_MAX_ANGLE_Y
        self.max_angle_roll = C.STICK_MAX_ANGLE_X
        self.max_angle_yaw = C.STICK_MAX_ANGLE_Z
        self.grab_heading = 0.0
        self._log_fp = None

        self.povytouchtoggle = False
        self.joysticknotouchpov = False
        self.left_app_menu_pressed = False

        self.left_touchpad_touched = False
        self.right_touchpad_touched = False
        self.left_touched_buttons = set()
        self.right_touched_buttons = set()

        self.left_touch_mask = 0
        self.right_touch_mask = 0

        self.pov_touch_ids = [32]

        self.dpad = VirtualDPad()
        self.pov_buttons = [19, 20, 21, 22]
        self.dpad_debug_hud = bool(C.DPAD_DEBUG_HUD)   # Q29-3 調査用
        self.hud_debug_rows = bool(C.HUD_DEBUG_ROWS)   # 0.1.46: デバッグ用の段を出すか
        self._dpad_dbg_out = '-'                     # 最後に vJoy に出したもの (POV の角度 / ボタン番号)
        self._dpad_dbg_vals = {}
        self._dpad_dbg_time = 0.0

        self.enable_oneshot_mode = False

        self._hud_axes = (0.5, 0.5, 0.5)
        self.is_cece27_active = False
        self.is_pov_mode = False          # 十字キーモード中か (HUDの十字アイコン表示用)
        PanelState.ALLOW_ALL[0] = lambda: self.engine_setting('engine.off_allow_all')   # 0.1.67
        self.engine_on = True             # 0.1.61: EngineStart (False = ゲームへの出力を止め、HUD を隠す)
        self._boot_shown = False          # 0.1.65: エンジンが動いている状態で起動の流れを出したか (engine.boot_once)
        self._engine_init = False         # 0.1.61: 'engine.start_off' を見たか
        self.throttle_pivot_offset = THROTTLE_PIVOT_OFFSET
        self._pivot_source = 'constant'
        self._pivot_cal = None
        self._cal_phase = None        # None / 'wait' / 'record'
        self._cal_t = 0.0
        self._component_tried = False
        self._load_pivot_file()
        print("[Throttle] Cキー(コンソール)で手首ピボット計測 (3秒後に開始/振動1回→5秒回す→振動2回で完了)")
        self.hud_swap_yaw_roll = HUD_SWAP_YAW_ROLL

        # --- HUD 初期化 --- (位置・大きさは [CONFIG] HUD_PLATE_POS ほか。失敗しても操作は続けられる)
        prof0 = None
        try:                                       # 0.1.61: 起動するプロファイルの起動時の設定 (STARTUP_SETTINGS) を先に入れる
            prof0 = load_input_profile(startup_profile_file())
            apply_startup_settings((prof0 or {}).get('settings') or {})
            self._hud_startup_sig = startup_settings_sig((prof0 or {}).get('settings') or {})   # 0.1.62
        except Exception as e:
            print("[Settings] Warning: 起動時の設定を読めません: {}: {}".format(type(e).__name__, e))
        self.hud = HudPlateOverlay(debug=False)
        if not self.hud.initialized:
            self.hud = None
        try:                                       # 0.1.63: 止めて起動するプロファイルなら、最初の描画の前に中身を隠す
            st0 = (prof0 or {}).get('settings') or {}   # (最初のフレームで止めるまでの一瞬、HUD が映った。本人 12-07)
            if self.hud is not None and st0.get('engine.start_off') is True:
                self.hud.hide(keep_window=st0.get('engine.keep_window', ENGINE_SETTINGS['engine.keep_window']) is not False)
        except Exception as e:
            print("[Engine] Warning: 起動時に HUD を隠せません: {}: {}".format(type(e).__name__, e))

    def _hook_vjoy_buttons(self):
        """vJoy へ出すボタンの状態を見張り、HUD の通知 ('vbtn:番号') に使えるようにする。

        0.1.19: INPUT_BUS_ENABLED なら self.device を InputBus で包み、その OR 済みのボタンの状態 (bus.buttons) を
        そのまま通知に使う。VirtualPad (_virtualpad.py) の書き込みも self.device 経由なので、全部バスを通る。
        False か、作れなかったときは、0.1.18 までと同じく set_button に見張りを付ける。"""
        if C.INPUT_BUS_ENABLED:
            try:
                self.bus = InputBus(self.device)
                self.device = self.bus
                self._vbtn_state = self.bus.buttons
                print("[Bus] vJoy への出力を InputBus 経由にしました (INPUT_BUS_ENABLED)")
                return
            except Exception as e:
                self.bus = None
                print("[Bus] Warning: InputBus を作れません。直接書き込みで続けます: {}".format(e))
        try:
            dev = self.device
            orig = dev.set_button
            state = self._vbtn_state

            def hooked(b_id, value, *a, **k):
                state[b_id] = bool(value)
                return orig(b_id, value, *a, **k)
            dev.set_button = hooked
        except Exception as e:
            print("[HUD Warning] vJoyボタンの監視を付けられません: {}".format(e))

    def _make_input_layer(self):
        """0.1.21: InputLayer を作る (INPUT_BINDINGS_ENABLED かつバスがあるとき)。作れなければ 0.1.20 の道で続ける。"""
        if not C.INPUT_BINDINGS_ENABLED or self.bus is None:
            return
        try:
            self.inputs = InputLayer(self, self.bus, profile=load_input_profile(startup_profile_file()))   # 0.1.47: 前回のものを引き継ぐ
            # 割り当ての既定値が _virtualpad.py の BUTTONS と食い違っていないか (どちらかを直したとき用)
            try:
                from OVR_VC._virtualpad import BUTTONS as _vp_buttons
                for hand in ('left', 'right'):
                    for button, b_id in _vp_buttons[hand].items():
                        want = 'vjoy_zone_button' if b_id in (-1, -2) else 'vjoy_button'
                        in_name = self.inputs.button_name(hand, button)
                        if button == openvr.k_EButton_SteamVR_Trigger and self.inputs.trigger_button_from == 'analog':
                            in_name = hand + '.trigger_full'      # 0.1.24: トリガーのボタンはアナログの引き切りから
                        got = self.inputs._bind.get(in_name, [])
                        ok = any(c == want and (want != 'vjoy_button' or a.get('button') == b_id) for c, a in got)
                        if not ok:
                            print("[Input] Warning: 割り当ての既定値が _virtualpad.BUTTONS と違います: {} -> {}".format(
                                in_name, b_id))
            except Exception as e:
                print("[Input] Warning: BUTTONS との照合をできません: {}".format(e))
            if self.trackpad_left_enabled or self.trackpad_right_enabled:
                print("[Input] Warning: スティックの軸の出力 (trackpad_*_enabled) は InputLayer にまだ無いので出ません")
            self._print_input_layer()
        except Exception as e:
            self.inputs = None
            print("[Input] Warning: InputLayer を作れません。0.1.20 の道で続けます: {}".format(e))

    def _print_input_layer(self):
        inp = self.inputs
        print("[Input] 生の入力を InputLayer 経由にしました (INPUT_BINDINGS_ENABLED)。プロファイル: {}。トリガーのボタン: {}".format(
            inp.profile_name,
            'アナログの引き切り ({:.2f} で押す / {:.2f} で離す)'.format(inp.thresholds[1], inp.thresholds[2])
            if inp.trigger_button_from != 'steamvr' else 'SteamVR の「押した」'))

    def input_profile_next(self):
        """(0.1.25) コマンド 'input_profile_next': profiles/ の中の次のプロファイルに切り替える。
        押しているボタンを全部離してから、新しい InputLayer を作る (トリガーのロックなどの状態は始めから)。"""
        if self.inputs is None:
            print("[Input] InputLayer を使っていないので切り替えられません (INPUT_BINDINGS_ENABLED = False)")
            return
        names = list_input_profiles()
        if not names:
            print("[Input] プロファイルがありません ({} と {})".format(vc_paths.panel_dir(), INPUT_PROFILE_DIR))
            return
        cur = os.path.basename(self.inputs.profile_path) if self.inputs.profile_path else None
        nxt = names[(names.index(cur) + 1) % len(names)] if cur in names else names[0]
        self.input_profile_load(nxt)

    def input_profile_load(self, name, keep_prev=False, engine=True):
        """(0.1.43) プロファイル name (profiles/ の中のファイル名) を読んで切り替える (N キーとコンフィグメニューが使う)。
        前のプロファイルを「直前の 1 件」として覚える (PREV。keep_prev = True なら覚え直さない = 同じものの読み直し)。
        (0.1.62) engine = True: 読んだプロファイルの engine.start_off に合わせて、エンジンを止める / かける (本人 12-06)。
        設定を変えたための内部の読み直し (throttle.mode) は engine = False で、エンジンはそのまま。"""
        if self.inputs is None:
            return False
        prof = load_input_profile(name)
        if prof is None:
            print("[Input] {} を読めなかったので、今のプロファイルのままにします".format(name))
            return False
        old = self.inputs
        cur = os.path.basename(old.profile_path) if old.profile_path else None
        old.release_panel_buttons()
        old.release_all()
        self.inputs = InputLayer(self, self.bus, profile=prof)
        self.inputs.trigger_test = old.trigger_test
        if not keep_prev and cur and cur != name:
            self.cfgmode.prev_profile = cur
        print("[Input] プロファイルを切り替えました: {} ({})".format(prof['name'], name))
        if not keep_prev:
            save_user_setting('profile.last', os.path.basename(name), None)   # 0.1.47: 次の起動でこれを読む
        self._print_input_layer()
        self._make_drive_assist()          # 0.1.42: ブレーキとクルーズも新しい settings で作り直す (クルーズは切れる)
        self._apply_profile_hud_mode('プロファイルの切り替え')   # 0.1.55
        self._apply_profile_hud_position('プロファイルの切り替え')   # 0.1.56
        if engine:
            self.engine_set(not self.engine_setting('engine.start_off'), 'プロファイルの読み込み')   # 0.1.62
        # 0.1.62: 起動時の設定もプロファイルに合わせる (本人 12-07: 切り替えと HUD REBOOT を繰り返すと視差や段がずれた。
        # 読み込みだけでは HUD を作るときの値が前のプロファイルのまま残り、いつ REBOOT したかで見え方が変わっていた)。
        st = self.inputs.settings if self.inputs is not None else {}
        for k in STARTUP_LIVE_KEYS:
            apply_startup_live(k, st.get(k))          # その場で効く値 (無ければ [CONFIG] に戻す)
        if self.hud is not None and getattr(self, '_hud_startup_sig', None) != startup_settings_sig(st):
            print("[HUD] プロファイルの起動時の設定が今の HUD と違うので、HUD REBOOT します")
            self.hud_reboot()
        return True

    def engine_setting(self, key):
        """(0.1.61) EngineStart の設定 (プロファイルの settings、無ければ ENGINE_SETTINGS の既定)。"""
        st = self.inputs.settings if self.inputs is not None else {}
        v = st.get(key, ENGINE_SETTINGS[key])
        return v if isinstance(v, bool) else ENGINE_SETTINGS[key]

    def engine_set(self, on, why):
        """(0.1.61) エンジンを かける (on = True) / 止める。どちらでもスロットルは 0 から (自動で発艦しないように)。"""
        if on == self.engine_on:
            return
        a = getattr(self, 'assist', None)
        if a is not None and a.cruise_on:
            print("[Cruise] " + a.cruise_off('ENGINE'))
        if not on and self.inputs is not None:
            self.inputs.release_all()             # 押しているボタンとキーを離してから止める
            self.inputs.release_panel_buttons()
            if not self.engine_setting('engine.off_pad'):
                self.inputs.neutral_analog()      # 0.1.66: 軸 (トリガー) と POV も中立に (止めている間は出さないので、最後の値が残っていた)
        self._throttle_lever_to(0.0)
        self.engine_on = bool(on)
        PanelState.ENGINE_OFF = not self.engine_on
        self._panel_sent = {}                     # パネルを描き直す (見せる項目が変わる)
        if self.inputs is not None:
            for ps in (self.inputs.panels or {}).values():
                if ps.selected is not None and not ps.selectable(ps.selected):
                    ps.select('0')
        if on:
            print("[Engine] ENGINE START ({})".format(why))
            skip = bool(self.engine_setting('engine.boot_once') and self._boot_shown)   # 0.1.65: 2 回目以降は省く
            if self.engine_setting('engine.reboot_on_start'):
                self.hud_reboot()                 # 新しい HUD は最初の描画で起動の表示 (splash) を出す
                if skip and self.hud is not None and hasattr(self.hud, 'skip_boot'):
                    self.hud.skip_boot()
            elif self.hud is not None:
                self.hud.show()
                if skip and hasattr(self.hud, 'skip_boot'):
                    self.hud.skip_boot()
                elif hasattr(self.hud, 'show_splash'):
                    self.hud.show_splash()        # 0.1.62: かけるたびに起動の表示をもう一度 (本人 12-06)
            if skip:
                print("[Engine] 起動の流れは省きます (engine.boot_once)")
            self._boot_shown = True
        else:
            print("[Engine] ENGINE STOP ({}): ゲームへの出力を止める{}".format(
                why, '' if not self.engine_setting('engine.off_pad') else '。ボタンと十字キーは出す'))
            self._update_joystick_normal(0.5, 0.5, 0.5)   # 操縦桿は中立
            if self.hud is not None:
                self.hud.hide(keep_window=self.engine_setting('engine.keep_window'))

    def hud_reboot(self):
        """(0.1.61 2026-12-06) HUD だけを作り直す。今のプロファイルの起動時の設定 (STARTUP_SETTINGS) を入れてから作るので、
        HUD の段・文字・板の距離・描画の細かさが、プログラムを再起動せずに効く。操作・vJoy・パネルの状態は止めない。
        メインのループ (コマンド、コンフィグ、VC コンソール) から呼ぶ。描画のスレッドは close() で止まる。"""
        print("[HUD] HUD REBOOT: HUD を作り直します")
        # 0.1.62: GL の環境 (glfw の見えないウィンドウ) は作り直さずに使い続ける。最後の release で glfw.terminate すると、
        # SteamVR がこのプロセスで覚えている GL の受け渡し (テクスチャの共有) が古い環境を指したままになり、
        # 新しい HUD の描画が GL エラー 1282 (glBindFramebuffer / glBindTexture) になった (本人 12-06 実機)。
        # 作り直しの間だけ利用者を 1 つ足して、環境が片付けられないようにする。
        pin = HudGLContext._shared
        if pin is not None:
            pin.users += 1
        try:
            old, self.hud = self.hud, None
            if old is not None:
                try:
                    old.close()
                except Exception as e:
                    print("[HUD] Warning: 前の HUD を閉じられません: {}: {}".format(type(e).__name__, e))
            try:
                apply_startup_settings(self.inputs.settings if self.inputs is not None else {})
                self._hud_startup_sig = startup_settings_sig(self.inputs.settings if self.inputs is not None else {})   # 0.1.62
            except Exception as e:
                print("[Settings] Warning: 起動時の設定を入れられません: {}: {}".format(type(e).__name__, e))
            hud = HudPlateOverlay(debug=False)
        finally:
            if pin is not None:
                pin.release()
        self.hud = hud if hud.initialized else None
        if self.hud is not None and not self.engine_on:
            self.hud.hide(keep_window=self.engine_setting('engine.keep_window'))   # 0.1.61: エンジンを止めている間は隠したまま
        self._panel_sent = {}             # パネルの絵を新しい HUD に送り直す
        self._user_applied = False        # HUD MODE と位置を次のフレームで入れ直す
        print("[HUD] HUD REBOOT: {}".format("できました" if self.hud is not None else "HUD を作れませんでした (操作は続けられます)"))

    def _apply_profile_hud_position(self, why):
        """(0.1.56) HUD の位置をプロファイルごとに。プロファイルの 'hud.position' (users/ の保存を含む) → users/vc_user.json の
        'hud.position' (0.1.55 までの全体の保存) → [CONFIG] の値の順に使う。以後の保存は今のプロファイルへ。"""
        hud = self.hud
        if hud is None or not getattr(hud, 'initialized', False) or not hasattr(hud, 'apply_position'):
            return
        inp = self.inputs
        hud.position_profile = inp.profile_path if inp is not None else None
        prof_name = os.path.basename(hud.position_profile) if hud.position_profile else None
        st = load_user_settings(hud.position_profile).get('hud.position') if hud.position_profile else None
        if not isinstance(st, dict) and inp is not None:
            st = inp.settings.get('hud.position')            # プロファイルの JSON に直接書いた位置
        if isinstance(st, dict):
            hud.apply_position(st, 'プロファイル {}'.format(prof_name))
            return
        g = load_user_settings(None).get('hud.position')
        if isinstance(g, dict):
            hud.apply_position(g, '全体の users/vc_user.json')
            return
        hud.default_position()
        print("[HUD] HUD の位置は [CONFIG] の値です ({}、{} に保存なし)".format(why, prof_name or '-'))
        if hasattr(hud, 'log_base_eye'):
            hud.log_base_eye(why)

    def _apply_profile_hud_mode(self, why):
        """(0.1.55) HUD MODE をプロファイルごとに。プロファイルの 'hud.mode' (users/ の上書きを含む) → users/vc_user.json の
        'hud.mode' → HUD_DEPTH_MODE の順に使う。今と同じなら何もしない。HUD がまだ無ければ何もしない (起動時に呼び直す)。"""
        hud = self.hud
        if hud is None or not getattr(hud, 'initialized', False):
            return
        modes = getattr(hud, 'MODES', ())
        s = self.inputs.settings if self.inputs is not None else {}
        mode, src = s.get('hud.mode'), 'プロファイル'
        if mode not in modes:
            mode, src = load_user_settings(None).get('hud.mode'), 'users/vc_user.json'
        if mode not in modes:
            mode, src = C.HUD_DEPTH_MODE, '既定'
        if getattr(hud, 'mode', None) != mode:
            print("[Config] HUD MODE {} ({}、{})".format(str(mode).upper(), src, why))
            hud.set_mode(mode)

    def gui_setting(self, c):
        """(0.1.55) VC コンソールで変えた設定 1 つを、その場で使う (保存はしない。VC コンソールの保存ボタンでプロファイルに入る)。
        c = {"file", "key", "value", "remove"}。今のプロファイルと違うファイルの命令は捨てる。
        remove = True (VC コンソールで「プロファイルに書く」を外した) なら、users/ の値か [CONFIG] の値に戻す。"""
        inp = self.inputs
        cur = os.path.basename(inp.profile_path) if (inp is not None and inp.profile_path) else None
        f = os.path.basename(str(c.get('file') or ''))
        key = str(c.get('key') or '')
        if not cur or f.lower() != cur.lower():
            print("[GUI] VC コンソールの設定 {} は、今のプロファイル ({}) のものではないので使いません".format(key, cur or '-'))
            return
        remove = bool(c.get('remove'))
        value = c.get('value')
        if key == 'hud.mode':
            now_v = getattr(self.hud, 'mode', None) if self.hud is not None else None
        else:
            now_v = self.assist.cfg.get(key) if (self.assist is not None and key != 'throttle.mode') else None
        same = now_v == value
        if not same and isinstance(now_v, (int, float)) and isinstance(value, (int, float)) \
                and not isinstance(now_v, bool) and not isinstance(value, bool):
            same = abs(float(now_v) - float(value)) < 5e-5     # 0.1.61: VC コンソールは小数 4 桁に丸めて送る (#159)
        if not remove and now_v is not None and same:
            inp.settings[key] = value
            return      # 0.1.60: 今と同じ値は捨てる (print もしない)。コクピットが users/ に書く → VC コンソールが全部の行を入れ直す →
                        #   wx のイベントが後から届いて同じ値が何十本も返ってくると、そのたびに HUD のログを描き直して重くなる (見立て、#159)
        if remove:
            over = load_user_settings(inp.profile_path)
            if key in over:
                value = over[key]
                inp.settings[key] = value
            else:
                value = None
                inp.settings.pop(key, None)
        else:
            inp.settings[key] = value
        spec = [r for r in DRIVE_ASSIST_SETTINGS if r[0] == key]
        if key == 'hud.mode':
            self._apply_profile_hud_mode('VC コンソール')
            what = str(getattr(self.hud, 'mode', '-')).upper() if self.hud is not None else '-'
        elif key == 'hud.position':                       # 0.1.61: VC コンソールの「HUD の上下」(その場で効く。保存は VC コンソール)
            if self.hud is None:
                return
            if isinstance(value, dict):
                self.hud.apply_position(value, 'VC コンソール')
                self.hud.save_position()     # users/ の保存もそろえる (起動時は users/ がプロファイルより先に効くため。レビュー 2026-12-05)
            else:
                self.hud.reset_position()    # users/ の保存も消す
            what = '{} {:+.3f} M'.format(str(self.hud.center).upper(), self.hud._center_adj[self.hud.center][1])
        elif key == 'hud.indicators':                    # 0.1.61: 自分で決める通知の段。次のフレームから効く
            what = '{} 個'.format(len(hud_indicator_defs(inp.settings)[0]))
        elif any(r[0] == key for r in STARTUP_SETTINGS):   # 0.1.61: 起動時の設定
            if value is None:
                inp.settings.pop(key, None)
            else:
                inp.settings[key] = value
            if key in STARTUP_LIVE_KEYS:                    # 2026-12-06: 毎フレーム読む値はその場で (この 1 つだけ入れる)
                what = apply_startup_live(key, value)
                if what is None:
                    return
            else:
                print("[GUI] VC コンソールから: {} は HUD REBOOT で効きます".format(key))
                return
        elif spec and key != 'throttle.mode' and self.assist is not None:
            k, cname, kind, lo, hi, choices = spec[0]
            src = {k: value} if value is not None else {}
            self.assist.cfg[k] = _assist_setting(src, k, getattr(C, cname), kind, lo, hi, choices, where='VC コンソール')
            self.assist._item_cache = {}
            self.assist.brake_cfg = self.assist.cfg
            what = config_value_text(k, self.assist.cfg[k])
        else:
            print("[GUI] VC コンソールから: {} はその場では変えられません。保存すると読み直して効きます".format(key))
            return
        print("[GUI] VC コンソールから: {} → {} (その場で使う。保存はまだ)".format(CONFIG_LABELS.get(key, key), what))
        if self.cfgmode.active:
            try:
                self.cfgmode._sync_right()         # 0.1.57: コンフィグ中なら、右の補助のパネルの今の値を作り直す
            except Exception as e:
                print("[Config] Warning: 補助のパネルを作り直せません: {}".format(e))

    def _make_drive_assist(self):
        """(0.1.42) DriveAssist をプロファイルの settings から作る。前のものがクルーズ中なら切って、スロットルをその値から続ける。
        B モードなら SL0 / SL1 の元の割り当てを外す。作れなければ設定なし ([CONFIG] の値) で作る。"""
        old = self.assist
        if old is not None:
            if old.cruise_on:
                print("[Cruise] プロファイルを切り替えたのでクルーズを切ります")
                self._throttle_lever_to(old.cruise_target())
            self._drive_buttons(old.release())
        settings = self.inputs.settings if self.inputs is not None else {}
        try:
            self.assist = DriveAssist(settings)
        except Exception as e:
            print("[Assist] Warning: プロファイルの設定でブレーキとクルーズを作れません。[CONFIG] の値で作ります: {}".format(e))
            self.assist = DriveAssist({})
        self._claimed_axes = set()
        if self.assist.cfg['throttle.mode'] == 'B':
            self._claim_axes(['HID_USAGE_SL0', 'HID_USAGE_SL1'], 'スロットル B モード')
        print(self.assist.summary())

    def _claim_axes(self, axes, why):
        """(0.1.42) DriveAssist が書く軸の、元の 'vjoy_axis' の割り当てを外す (1 つの軸につき 1 回)。"""
        new = [a for a in axes if a not in self._claimed_axes]
        if not new:
            return
        self._claimed_axes.update(new)
        if self.inputs is not None:
            self.inputs.drop_axis_bindings(new, why)

    def _throttle_lever_to(self, value):
        """(0.1.42) スロットルの値を value (0〜1) にして、つかみ直しの基準も合わせる (クルーズを切ったときに出力が跳ばないように)。"""
        t = getattr(self, 'throttle_z', None)
        if t is None:
            return
        t.throttle_z = max(0.0, min(1.0, float(value))) * t.size
        t.throttle_relative_zeroed = False          # 次の更新で、今の手の位置を基準にし直す
        t._last_delta = 0.0
        t._limiter_bypassed = t.throttle_z > t.size * C.THROTTLE_ACCEL_LIMIT_RATIO   # リミッターの所で止めない

    def _panel_and_config_frame(self, left_ctr, right_ctr):
        """(0.1.43) 両スティックの出入りの操作、コンフィグモード、ゲームのパネルの選びを、この順に進める。"""
        if self.inputs is None:
            return
        lx, ly = float(getattr(left_ctr, 'trackpadX', 0.0)), float(getattr(left_ctr, 'trackpadY', 0.0))
        rx, ry = float(getattr(right_ctr, 'trackpadX', 0.0)), float(getattr(right_ctr, 'trackpadY', 0.0))
        self._panel_stick_xy = {'left_game': (lx, ly), 'right_game': (rx, ry)}     # 0.1.61: パネルの点 (◎) 用
        now = time.time()
        if not self._user_applied and self.hud is not None and getattr(self.hud, 'initialized', False):
            self._user_applied = True
            us = load_user_settings(None)
            self._apply_profile_hud_mode('起動時')          # 0.1.55: プロファイル → vc_user.json → 既定
            self._apply_profile_hud_position('起動時')      # 0.1.56: 位置も同じ順
        if not self._engine_init:
            self._engine_init = True
            if self.engine_setting('engine.start_off'):
                self.engine_set(False, '起動時 engine.start_off')
            else:
                self._boot_shown = True   # 0.1.65: 起動したときの流れを 1 回目と数える (engine.boot_once)
        g = self.cfgmode.gesture.frame(lx, ly, rx, ry, now, allowed=not self.is_pov_mode)
        if g == 'toggle' or (self._config_request and not self.cfgmode.active):
            if self._config_request:
                self.cfgmode.gesture.wait()      # トリガーで入ったときも、スティックを戻すまで選ばない
            self._config_request = False
            self.cfgmode.toggle()
        self._config_request = False
        frozen = self.cfgmode.gesture.frozen
        self.inputs.panel_frozen = frozen
        if self.cfgmode.active:
            if not frozen:
                self.cfgmode.frame(lx, ly, rx, ry, now)
            else:
                self.cfgmode.reset_tilt()                 # 0.1.45
            return
        right_ok = not self.is_pov_mode                               # 0.1.33: 十字キーモードの間、右パネルは動かない
        if C.RIGHT_PANEL_BLOCKED_BY_LEFT and math.hypot(lx, ly) >= float(assist_cfg(self, 'panel.stick_deadzone', C.PANEL_STICK_DEADZONE)):
            right_ok = False                                          # 0.1.43: 左スティックを倒している間は右パネルを動かさない (01 の 3.4)
        self.inputs.update_panel_selection(lx, ly, rx, ry, right_enabled=right_ok)

    def _drive_buttons(self, changes):
        for num, on in changes:
            try:
                if self.bus is not None:
                    self.bus.set_button(num, on, 'brake')
                else:
                    self.device.set_button(num, on)
            except Exception as e:
                print("[Brake] Warning: vJoy ボタン {} を{}せん: {}".format(num, '押せま' if on else '離せま', e))

    def _drive_frame(self, lever):
        """(0.1.42) 毎フレーム: ブレーキの量を進め、クルーズとブレーキを入れたスロットルの出力を vJoy に書く。
        返り値 = DriveAssist.throttle_outputs() の結果 (HUD の値に使う)。"""
        a = self.assist
        now = time.time()
        value, active, args = None, False, None
        if self.inputs is not None:
            side, row = self.inputs.panel_brake_item()
            if row is not None:
                hand = 'left' if side == 'left_game' else 'right'
                value = self.inputs.values.get(hand + '.trigger_value')
                active = True
                args = row.get('args')
        if getattr(self, 'cfgmode', None) is not None and self.cfgmode.active:
            value, active, args = None, False, None   # 0.1.43: コンフィグ中はブレーキを効かせない (トリガーはメニューに使う)
        a.brake_frame(value, active, args, now)
        to, text = a.adjust_grab(self.throttle_z.throttle_grabbed)   # 0.1.43: クルーズ中の一時調整
        if to == 'set':
            print("[Cruise] " + a.adjust_set(self.throttle_z.x))
        elif to is not None:
            self._throttle_lever_to(to)
            if text:
                print("[Cruise] " + text)
        msg = a.check_move(self.throttle_z.x, self.throttle_z.throttle_grabbed)
        if msg:
            print("[Cruise] " + msg)
        for ev in a.pop_events():
            if ev[0] == 'lever_to':
                self._throttle_lever_to(ev[1])
        self.throttle_z.set_cruise_active(a.cruise_on)
        sens = a.cfg['throttle.sensitivity']               # 0.1.52: クルーズ中は稼働距離を短くできる (標準 / C で別々)
        if a.cruise_on:
            cut = a.cfg['cruise.travel_cut_center'] if a.cruise_center else a.cfg['cruise.travel_cut']
            sens = sens / max(0.1, 1.0 - float(cut) / 100.0)
        self.throttle_z.set_sensitivity(sens)
        self.throttle_z.set_accel_threshold(a.cfg['throttle.accel_threshold'])   # 0.1.47
        self.cruise_center = a.cruise_center
        out = a.throttle_outputs(self.throttle_z.x)
        tadz, tbuf = a.cfg['throttle.anti_deadzone'], a.cfg['stick.adz_buffer']
        if tadz > 0.0:                                  # 0.1.45: スロットルのアンチデッドゾーン (RZ と B モードのアクセル)
            out['rz'] = anti_deadzone_one_sided(out['rz'], tadz, tbuf)
            if out['sl0'] is not None:
                out['sl0'] = anti_deadzone_one_sided(out['sl0'], tadz, tbuf)
        self.device.set_axis(HID_USAGE_RZ, self._clamp_vjoy(out['rz'] * 0x8000))
        if out['sl0'] is not None:
            self.device.set_axis(HID_USAGE_SL0, self._clamp_vjoy(out['sl0'] * 0x8000))
        if out['sl1'] is not None:
            self.device.set_axis(HID_USAGE_SL1, self._clamp_vjoy(out['sl1'] * 0x8000))
        if out['axis'] is not None:
            axis, v = out['axis']
            self._claim_axes([axis], 'ブレーキの軸')
            self.device.set_axis(vjoy_axis_id(axis), self._clamp_vjoy(v * 0x8000))
        self._drive_buttons(out['buttons'])
        return out

    def _hud_indicators_frame(self, now):
        """(0.1.61) 自分で決める通知の段 ('hud.indicators') の (文字のリスト, 出すかのリスト)。
        見張るもの: 項目の buttons (vJoy に出したボタン) と、パネルの項目の "hud" (label か id)。
        'pulse' = 押している間 + sec 秒、'toggle' = 押すたびに切り替え。一覧が変わったら状態を最初から。"""
        settings = self.inputs.settings if self.inputs is not None else {}
        raw = settings.get('hud.indicators', C.HUD_INDICATORS)
        sig = repr(raw)
        if getattr(self, '_ind_sig', None) != sig:
            self._ind_sig = sig
            self._ind_defs, warns = hud_indicator_defs(settings)
            self._ind_defs = self._ind_defs[:int(C.HUD_IND_SLOTS)]
            self._ind_state = [{'prev': False, 'until': 0.0, 'on': False} for _ in self._ind_defs]
            for w in warns:
                print("[HUD] Warning: {}".format(w))
            if self._ind_defs:
                print("[HUD] 通知の段: {}".format(' / '.join('{} ({})'.format(d['label'], d['mode']) for d in self._ind_defs)))
        labels, shown = [], []
        btn = self._vbtn_state or {}
        for d, st in zip(self._ind_defs, self._ind_state):
            pressed = any(btn.get(b) for b in d['buttons'])
            if not pressed and self.inputs is not None:
                pressed = self.inputs.hud_mark('ind:' + d['key'], now)
            if d['mode'] == 'toggle':
                if pressed and not st['prev']:
                    st['on'] = not st['on']
            else:
                if pressed:
                    st['until'] = now + d['sec']
                st['on'] = pressed or now < st['until']
            st['prev'] = pressed
            labels.append(d['label'])
            shown.append(st['on'])
        return labels, shown

    def _hud_hold(self, key, on, sec, now):
        """(0.1.42) HUD の印を、on が消えてから sec 秒残す。"""
        if on:
            self._hud_holds[key] = now + sec
            return True
        return now < self._hud_holds.get(key, 0.0)

    def _input_frame(self, left_ctr, right_ctr):
        """毎フレームの生の入力。InputLayer があればそこへ、無ければ 0.1.20 まで (VirtualPad.update が vJoy へ書く)。"""
        if self.inputs is None:
            return super().update(left_ctr, right_ctr)
        self._pad_feedback(left_ctr, right_ctr)
        self.inputs.frame(left_ctr, right_ctr)

    def _pad_feedback(self, left_ctr, right_ctr):
        """VirtualPad.update の vJoy に書かない部分 (スティックの位置を覚える、区画が変わったときの振動) を同じ順で行う。"""
        self.trackpadLX = left_ctr.trackpadX
        self.trackpadLY = left_ctr.trackpadY
        haptic_pulse_strength = 1000
        left_zone = self._get_zone(self.trackpadLX, self.trackpadLY)
        crossed = self._check_zone_change(left_zone, self.previous_left_zone)
        self.previous_left_zone = left_zone
        if crossed:
            openvr.VRSystem().triggerHapticPulse(left_ctr.id, 0, haptic_pulse_strength)
        self.trackpadRX = right_ctr.trackpadX
        self.trackpadRY = right_ctr.trackpadY
        right_zone = self._get_zone(self.trackpadRX, self.trackpadRY)
        crossed = self._check_zone_change(right_zone, self.previous_right_zone)
        self.previous_right_zone = right_zone
        if crossed:
            openvr.VRSystem().triggerHapticPulse(right_ctr.id, 0, haptic_pulse_strength)

    def set_trigger_touch_left(self):
        if self.inputs is None:
            return super().set_trigger_touch_left()
        self.inputs.set('left.trigger_touch', True)

    def set_trigger_touch_right(self):
        if self.inputs is None:
            return super().set_trigger_touch_right()
        self.inputs.set('right.trigger_touch', True)

    def set_trigger_untouch_left(self):
        if self.inputs is None:
            return super().set_trigger_untouch_left()
        self.inputs.set('left.trigger_touch', False)

    def set_trigger_untouch_right(self):
        if self.inputs is None:
            return super().set_trigger_untouch_right()
        self.inputs.set('right.trigger_touch', False)

    def set_cece27(self, state):
        self.is_cece27_active = bool(state)

    def set_hud_swap_yaw_roll(self, state):
        self.hud_swap_yaw_roll = bool(state)

    def _clamp_vjoy(self, value):
        return max(0, min(0x8000, int(value)))

    @property
    def joystick_grabbed(self):
        try:
            return self._joystick_grabbed
        except AttributeError:
            return False

    @joystick_grabbed.setter
    def joystick_grabbed(self, x):
        self._joystick_grabbed = bool(x)
        if x:
            self.grabbable_x.grabbed()
            self.grabbable_y.grabbed()
            self.grabbable_z.grabbed()
        else:
            self.grabbable_x.ungrabbed()
            self.grabbable_y.ungrabbed()
            self.grabbable_z.ungrabbed()

            self.grabbable_x.reset_to_center()
            self.grabbable_y.reset_to_center()
            self.grabbable_z.reset_to_center()
            self.grab_base_q = None

    def set_trackpad_touch_left(self):
        self.left_touchpad_touched = True

    def set_trackpad_untouch_left(self):
        self.left_touchpad_touched = False

    def set_trackpad_touch_right(self):
        self.right_touchpad_touched = True

    def set_trackpad_untouch_right(self):
        self.right_touchpad_touched = False

    def set_button_touch(self, button, hand):
        if hand == 'left':
            self.left_touched_buttons.add(button)
        elif hand == 'right':
            self.right_touched_buttons.add(button)

    def set_button_untouch(self, button, hand):
        if hand == 'left':
            self.left_touched_buttons.discard(button)
        elif hand == 'right':
            self.right_touched_buttons.discard(button)

    def set_touch_mask(self, hand, mask):
        if hand == 'left':
            self.left_touch_mask = int(mask)
        elif hand == 'right':
            self.right_touch_mask = int(mask)

    def _is_left_touched(self, button_id):
        if button_id in self.left_touched_buttons:
            return True
        return bool((self.left_touch_mask >> button_id) & 1)

    def set_button_press(self, button, hand):
        if self.inputs is not None:
            self.inputs.button_event(hand, button, True)
        else:
            super().set_button_press(button, hand)
        if hand == 'left':
            if button == openvr.k_EButton_Grip:
                self.throttle_z.grabbed()
                self.throttle_x.grabbed()
                self.throttle_y.grabbed()
            elif button == openvr.k_EButton_ApplicationMenu:
                self.left_app_menu_pressed = True

        if hand == 'right' and button == openvr.k_EButton_Grip:
            if self.config.joystick_grabbing_switch:
                self.joystick_grabbed = not self.joystick_grabbed
            else:
                self.joystick_grabbed = True

    def set_button_unpress(self, button, hand):
        if self.inputs is not None:
            self.inputs.button_event(hand, button, False)
        else:
            super().set_button_unpress(button, hand)
        if hand == 'left':
            if button == openvr.k_EButton_Grip:
                self.throttle_z.ungrabbed()
                self.throttle_x.ungrabbed()
                self.throttle_y.ungrabbed()
            elif button == openvr.k_EButton_ApplicationMenu:
                self.left_app_menu_pressed = False

        if hand == 'right' and button == openvr.k_EButton_Grip and (not self.config.joystick_grabbing_switch):
            self.joystick_grabbed = False

    def _view_rxry(self, thr_x, thr_y):
        """(0.1.47) vJoy の RX / RY に出す値 (0〜1)。VIEW (命令 'view') の間は頭の向き、それ以外はスロットル
        ('throttle.rxry_output' が false なら中央 0.5)。頭の向きが取れないフレームは、最後に取れた値を使う。"""
        a = getattr(self, 'assist', None)
        c = a.cfg if a is not None else {}
        if c.get('throttle.rxry_output', C.THROTTLE_RXRY_OUTPUT):
            rx, ry = thr_x, thr_y
        else:
            rx, ry = 0.5, 0.5
        if getattr(self, '_view_center_holders', None):
            self._view_last = None
            return 0.5, 0.5                              # 0.1.48: VIEW のダブルクリックのボタンを押している間は中央
        if not getattr(self, '_view_holders', None):
            self._view_last = None
            return rx, ry
        ang = self._view_angles(c.get('view.ref', C.VIEW_REF))
        if ang is None:
            ang = getattr(self, '_view_last', None)
            if ang is None:
                return 0.5, 0.5
        self._view_last = ang
        dz = float(c.get('view.deadzone_deg', C.VIEW_DEADZONE_DEG))

        def axis(deg, rng, inv):
            a_ = abs(deg)
            if a_ <= dz:
                return 0.5
            v = min(1.0, (a_ - dz) / max(1e-6, float(rng) - dz))
            v = v if deg > 0 else -v
            return 0.5 + (-v if inv else v) / 2.0

        return (axis(ang[0], c.get('view.range_yaw_deg', C.VIEW_RANGE_YAW_DEG), c.get('view.invert_x', C.VIEW_INVERT_X)),
                axis(ang[1], c.get('view.range_pitch_deg', C.VIEW_RANGE_PITCH_DEG), c.get('view.invert_y', C.VIEW_INVERT_Y)))

    def _view_angles(self, ref):
        """(0.1.47) 頭の向きの (左右, 上下) [度] (右 +、上 +)。ref = 'room' はルームの正面 (シート座標の -Z) から、
        'hud' は基準の目から HUD の中心 (部品のまとまりの真ん中) を見た向きから。取れなければ None。"""
        try:
            p = _read_head_pose(0.0)
        except Exception as e:
            if not getattr(self, '_view_warned', False):
                self._view_warned = True
                print("[View] Warning: 頭の向きを読めません: {}".format(e))
            return None
        if p is None:
            return None
        rot = p[1]
        fx, fy, fz = -rot[0][2], -rot[1][2], -rot[2][2]           # 頭の正面 (頭の座標の -Z) をシート座標で
        yaw = math.degrees(math.atan2(fx, -fz))
        pitch = math.degrees(math.atan2(fy, math.hypot(fx, fz)))
        hud = self.hud
        if ref == 'hud' and hud is not None:
            try:
                e0 = hud._base_eye()
                lay = hud.layout
                wc = getattr(lay, 'core_center', None) or lay.window_center
                cx, cy, cz = hud.x + wc[0] * hud.mpp, hud.y - wc[1] * hud.mpp, hud.z
                dx, dy, dz_ = cx - e0[0], cy - e0[1], cz - e0[2]
                yaw -= math.degrees(math.atan2(dx, -dz_))
                pitch -= math.degrees(math.atan2(dy, math.hypot(dx, dz_)))
            except Exception as e:
                if not getattr(self, '_view_hud_warned', False):
                    self._view_hud_warned = True
                    print("[View] Warning: HUD の中心の向きが取れないので、ルームの正面を基準にします: {}".format(e))
        yaw = (yaw + 180.0) % 360.0 - 180.0
        return (yaw, pitch)

    def _adz_axes(self, x, y, z):
        """(0.1.45) 操縦桿の 3 軸にアンチデッドゾーンをかける (DriveAssist の設定。無ければそのまま)。
        (0.1.47) その前にデッドゾーン (stick.deadzone_x/y/z) をかける。(0.1.49) デッドゾーンのあとに出力ランプ (stick.ramp_*)。
        どれも軸ごとに別々 (他の軸の倒し方によらない)。"""
        a = getattr(self, 'assist', None)
        if a is None:
            return x, y, z
        c = a.cfg
        x = deadzone_centered(x, c['stick.deadzone_x'])
        y = deadzone_centered(y, c['stick.deadzone_y'])
        z = deadzone_centered(z, c['stick.deadzone_z'])
        x = ramp_centered(x, c['stick.ramp_min_x'], c['stick.ramp_max_x'])   # 0.1.49: 出力ランプ (ロールとピッチ)
        y = ramp_centered(y, c['stick.ramp_min_y'], c['stick.ramp_max_y'])
        buf = c['stick.adz_buffer']
        return (anti_deadzone_centered(x, c['stick.anti_deadzone_x'], buf),
                anti_deadzone_centered(y, c['stick.anti_deadzone_y'], buf),
                anti_deadzone_centered(z, c['stick.anti_deadzone_z'], buf))

    def _update_joystick_normal(self, axisX, axisY, axisZ):
        axisX, axisY, axisZ = self._adz_axes(axisX, axisY, axisZ)   # 0.1.45
        vx = self._clamp_vjoy(axisX * 0x8000)
        vy = self._clamp_vjoy(axisY * 0x8000)
        vz = self._clamp_vjoy(axisZ * 0x8000)
        self.device.set_axis(HID_USAGE_X, vx)
        self.device.set_axis(HID_USAGE_Y, vy)
        self.device.set_axis(HID_USAGE_Z, vz)
        return vx / float(0x8000), vy / float(0x8000), vz / float(0x8000)

    def _update_grabbable_joystick(self, axisX, axisY, axisZ):
        self.grabbable_x.update(axisX)
        self.grabbable_y.update(axisY)
        self.grabbable_z.update(axisZ)

        ox, oy, oz = self._adz_axes(self.grabbable_x.x, self.grabbable_y.x, self.grabbable_z.x)   # 0.1.45
        self.device.set_axis(HID_USAGE_X, self._clamp_vjoy(ox * 0x8000))
        self.device.set_axis(HID_USAGE_Y, self._clamp_vjoy(oy * 0x8000))
        self.device.set_axis(HID_USAGE_Z, self._clamp_vjoy(oz * 0x8000))
        return ox, oy, oz

    def _out_button(self, b_id, value, source):
        """経路 source の名前を付けて vJoy のボタンを出す (バスが無いときは 0.1.18 までと同じ直接書き込み)。"""
        if self.bus is not None:
            return self.bus.set_button(b_id, value, source)
        return self.device.set_button(b_id, value)

    def _set_pov(self, value, pov_id=1):
        if hasattr(self.device, 'set_cont_pov'):
            self.device.set_cont_pov(value, pov_id)
        elif hasattr(self.device, '_sdk') and hasattr(self.device._sdk, 'SetContPov'):
            self.device._sdk.SetContPov(int(value), self.device.rID, int(pov_id))

    def _update_pad_and_pov(self, left_ctr, right_ctr):
        if C.POV_MODE_NEEDS_EXTRA_TOUCH:
            # (0.1.40) 左スティックのタッチ + Y ボタンのタッチ の両方で十字キーモード (スティックのタッチだけでは入らない)
            stick_touch = self.left_touchpad_touched or any(self._is_left_touched(i) for i in self.pov_touch_ids)
            extra_touch = any(self._is_left_touched(i) for i in C.POV_MODE_EXTRA_TOUCH_IDS)
            povtouchfind = bool(stick_touch and extra_touch)
        else:
            povtouchfind = (
                self.left_app_menu_pressed
                or (openvr.k_EButton_ApplicationMenu in self.left_touched_buttons)
                or self.left_touchpad_touched
                or any(self._is_left_touched(i) for i in self.pov_touch_ids)
            )

        is_pov_mode = (povtouchfind != self.joysticknotouchpov)
        self.is_pov_mode = is_pov_mode
        rx = getattr(right_ctr, 'trackpadX', 0.0)
        ry = getattr(right_ctr, 'trackpadY', 0.0)
        direction = self.dpad.update(rx, ry)

        if self.inputs is not None:
            # 0.1.22: 名前つきの入力にして、割り当て ('vjoy_dpad') から出す。変わったときだけ命令が呼ばれる
            self.inputs.set('left.pov_mode', bool(is_pov_mode))
            self.inputs.set('right.stick_dir', direction)
            return
        self._dpad_output(is_pov_mode, direction, 'dpad')

    def _dpad_output(self, is_pov_mode, direction, source, pov_buttons=None, pov_id=1):
        if pov_buttons is not None and len(pov_buttons) == 0:   # 0.1.45: ボタンを出さない設定 (POV だけ)
            angle = {8: 0, 9: 4500, 6: 9000, 3: 13500, 2: 18000, 1: 22500, 4: 27000, 7: 31500}.get(direction, -1)
            if direction == 5 or not is_pov_mode:
                angle = -1
            self._dpad_dbg_out = str(angle) if angle >= 0 else '-'
            self._set_pov(angle, pov_id)
            return
        """十字キーを vJoy に出す (0.1.21 までの _update_pad_and_pov の後半そのまま)。
        direction はテンキーの並び (5 = 中立)。POV モードなら POV pov_id に角度、違えば pov_buttons (上 下 左 右) を押す。
        0.1.22 から InputLayer の命令 'vjoy_dpad' が呼ぶ (InputLayer が無いときは毎フレーム 'dpad' 経路で呼ぶ)。"""
        if pov_buttons is None:
            pov_buttons = self.pov_buttons
        if direction == 5:
            self._dpad_dbg_out = '-'
            for b_id in pov_buttons:
                self._out_button(b_id, False, source)
            self._set_pov(-1, pov_id)
            return

        if is_pov_mode:
            for b_id in pov_buttons:
                self._out_button(b_id, False, source)

            pov_angle_map = {
                8: 0, 9: 4500, 6: 9000, 3: 13500,
                2: 18000, 1: 22500, 4: 27000, 7: 31500,
            }
            angle = pov_angle_map.get(direction, -1)
            self._dpad_dbg_out = str(angle)
            self._set_pov(angle, pov_id)
        else:
            self._set_pov(-1, pov_id)
            btn_up, btn_down, btn_left, btn_right = pov_buttons
            button_map = {
                8: [btn_up],
                6: [btn_right],
                2: [btn_down],
                4: [btn_left],
            }
            active_buttons = button_map.get(direction, [])
            self._dpad_dbg_out = ' '.join(str(b) for b in active_buttons) if active_buttons else 'NONE'
            for b_id in pov_buttons:
                self._out_button(b_id, b_id in active_buttons, source)

    def _load_pivot_file(self):
        """(0.1.70) ピボットの計測値を設定 (users/vc_user.json の throttle.pivot) から読む。無くて旧い throttle_pivot.json があれば、
        設定へ移す (読み取り専用だったら固定の印も付ける) → ファイルは .migrated に名前を変えて残す。"""
        try:
            o = _pivot_from_value(load_user_settings(None).get(THROTTLE_PIVOT_KEY))
            if o is None and os.path.exists(THROTTLE_PIVOT_FILE):
                with open(THROTTLE_PIVOT_FILE, 'r', encoding='utf-8') as f:
                    o = _pivot_from_value(json.load(f)['offset'])
                if o is not None:
                    fixed = not os.access(THROTTLE_PIVOT_FILE, os.W_OK)
                    ok = save_user_setting(THROTTLE_PIVOT_KEY, list(o)) is not None
                    if ok and fixed:
                        save_user_setting(THROTTLE_PIVOT_LOCK_KEY, True)
                    if ok:
                        print("[Throttle] throttle_pivot.json の値を設定 ({}) へ移しました{}".format(THROTTLE_PIVOT_KEY, ' (読み取り専用だったので固定)' if fixed else ''))
                        try:
                            os.rename(THROTTLE_PIVOT_FILE, THROTTLE_PIVOT_FILE + '.migrated')
                        except Exception as e:
                            print("[Throttle] Warning: throttle_pivot.json の名前を変えられません (値は移し済みで、以後は設定が優先): {}".format(e))
            if o is not None:
                self.throttle_pivot_offset = o
                self._pivot_source = 'file'
                print("[Throttle] 計測済みオフセットを読込: {}".format(self.throttle_pivot_offset))
        except Exception as e:
            print("[Throttle] ピボットの計測値の読込に失敗: {}".format(e))

    def _save_pivot_file(self):
        """(0.1.70) 計測値を設定 (throttle.pivot) へ書く。"""
        if save_user_setting(THROTTLE_PIVOT_KEY, list(self.throttle_pivot_offset)) is None:
            print("[Throttle] Warning: 計測値を保存できませんでした ({})".format(THROTTLE_PIVOT_KEY))

    def _haptic_pulse(self, ctr, strength, pulses=1, interval=0.012):
        """(0.1.26) トリガーの半押しの合図の振動。0.1.27: pulses 回続けて出す (2 回目以降はタイマー)。失敗しても止めない。"""
        try:
            idx = _device_index(ctr)
            us = int(max(0, min(3999, strength)))
            openvr.VRSystem().triggerHapticPulse(idx, 0, us)
            for n in range(1, int(pulses)):
                threading.Timer(interval * n, self._haptic_pulse_later, (idx, us)).start()
        except Exception as e:
            if not getattr(self, '_haptic_pulse_warned', False):
                self._haptic_pulse_warned = True
                print("[Input] Warning: トリガーの振動に失敗しました (以後は出しません): {}".format(e))

    def _haptic_pulse_later(self, idx, us):
        try:
            openvr.VRSystem().triggerHapticPulse(idx, 0, us)
        except Exception:
            pass

    def _haptic(self, ctr, times=1):
        """振動パルス。2回目以降はタイマーで遅らせ、60Hzのループを止めない。"""
        try:
            idx = _device_index(ctr)
            for n in range(times):
                if n == 0:
                    openvr.VRSystem().triggerHapticPulse(idx, 0, 3000)
                else:
                    threading.Timer(0.25 * n, lambda: openvr.VRSystem().triggerHapticPulse(idx, 0, 3000)).start()
        except Exception:
            pass

    # ---------------------------------------------------------------- デバッグコマンド
    # キーボード以外 (SteamVR Wheel のメニューやコントローラーの操作など) からも同じ名前で呼べるようにしてある:
    #     joystick.debug_command('hud_stats')
    # 呼ぶのは Joystick.update() と同じスレッドから (今はキー入力もそこで処理している)。
    DEBUG_COMMANDS = [   # (名前, 説明)。並び順 = 一覧の表示順
        ('hud_recenter', "HUD 奥行き表示の基準の目の位置を今の頭の位置にする (0.1.47 から users/vc_user.json に保存。0.1.61: HUD_RECENTER_ENABLED が True のときだけ)"),
        ('hud_cycle_mode', "HUD の見せ方を 'fakefar' → 'far' → 'plate' の順に切り替える"),
        ('hud_stats', "HUD の統計を 5 秒ごとに表示 / やめる"),
        ('hud_diagnose', "頭の姿勢の届き方を 3 秒測る"),
        ('hud_shift_switch_vsync', "'fakefar' のずらしの切り替えを、コピー完了から 0→1→2→3 vsync 後に"),
        ('hud_shift_vsync_target', "'fakefar' のずらしの予測を「次に合成される画面が光る時刻」/「一定時間先」で切り替え"),
        ('hud_predict_down', "頭の位置の予測に足す時間を -2ms"),
        ('hud_predict_up', "頭の位置の予測に足す時間を +2ms"),
        ('hud_predict_reset', "頭の位置の予測に足す時間を 0 に戻す"),
        ('pivot_calibration', "左手首のピボット計測を予約 / 取り消し (設定 throttle.pivot に保存)"),
        ('hud_log_cycle', "HUD のデバッグログ (操作インジゲータの上) を 普通 → 大きく → 隠す の順に切り替える"),
        ('hud_log_toggle', "HUD のデバッグログを隠す / 出す (出すときは隠す前の大きさ)"),
        ('hud_log_clear', "HUD のデバッグログを消す (コンソールの表示はそのまま)"),
        ('version', "システム名とバージョンを表示する (コンソール + HUD の中央に大きく)"),
        ('input_profile_next', "入力の仮想化: profiles/ の中の次のプロファイル (割り当てとトリガーの設定) に切り替える"),
        ('trigger_test', "入力の仮想化: トリガーの確かめ用の仮の割り当てを なし → 引き切りだけ → 半押しと引き切り の順に (ゲームへは出さない。[TRG] のログ)"),
        ('bus_status', "入力の仮想化: 出力のバス (InputBus) と InputLayer の今の状態を 1 回表示する (押下中のボタンと経路、軸、POV、書き込み回数、押している入力)"),
        ('drive_status', "(0.1.42) ブレーキとクルーズとスロットルの出し方 (DriveAssist) の今の設定と状態を 1 回表示する"),
        ('button_log', "(0.1.45) コントローラーのボタンを押すたびに [BTN] の行 (SteamVR の番号と入力の名前) を出す / やめる"),
        ('dpad_debug', "Q29-3 調査用: スティックと VirtualDPad の数値の段を出す / 隠す"),
        ('dpad_log', "Q29-3 調査用: VirtualDPad の方向が変わるたびの [DPAD] の1行ログを出す / 止める"),
        ('hud_late_shift_toggle', "HUD 揺れ調査用: 'fakefar' のずらし (HUD_LATE_SHIFT) を入 / 切"),
        ('hud_texture_freeze', "HUD 揺れ調査用: 'fakefar' の絵の描き直しを 通常 → 240 → 120 → 80 → 60 → 40 → 20 → 10 → 5 → 1 回/秒 に絞る (ずらしはそのまま)"),
        ('hud_jitter_csv', "HUD 揺れ調査用: 1枚ごとの時刻とずらし量の CSV の記録を始める / 止める"),
        ('hud_pose_thread', "検証用: 位置の計算を別スレッドで 切 → 姿勢だけ → 全部 (写し方・拡大縮小・ずらしも。描く側は読むだけ)"),
        ('hud_fixed_ref', "検証用: 'fakefar' の絵を基準の目の形で描き、頭の動きはずらしで直す (入 / 切)"),
        ('hud_crosshair', "検証用: 基準の目の真正面 (HUD の中心) の十字線を出す / 隠す"),
        ('hud_center_toggle', "HUD の中心を 低い位置 (フラットのゲーム向け) ⇔ 目の真正面 (SACC と同じ) に切り替える"),
        ('hud_center_down', "HUD を少し下へ (HUD_CENTER_NUDGE_M。0.1.47 から users/vc_user.json に保存)"),
        ('hud_center_up', "HUD を少し上へ (同上)"),
        ('hud_reboot', "(0.1.61) HUD だけを作り直す (起動時の設定を効かせる。操作は止めない)"),
        ('hud_position_reset', "(0.1.47) 保存した HUD の位置 (上下・中心・RECENTER の目) を消して [CONFIG] の値に戻す"),
    ]

    def debug_command(self, name):
        """
        デバッグコマンドを名前で実行する。知っている名前なら True、知らなければ False (一覧を表示)。
        キーボード (DEBUG_KEYMAP) も、将来の SteamVR Wheel からの操作も、ここを通す。
        """
        hud = self.hud
        if name == 'hud_recenter' and not C.HUD_RECENTER_ENABLED:
            print("[HUD] RECENTER は使わない設定です (HUD_RECENTER_ENABLED)。上下は HUD UP / DOWN か VC コンソールで合わせてください")
        elif name == 'hud_recenter':
            if hud is not None and hasattr(hud, 'recenter_depth'):
                hud.recenter_depth()
                print("[HUD] 視差の基準を今の頭の位置にしました")
        elif name == 'hud_cycle_mode':
            if hud is not None:
                hud.cycle_mode()
        elif name == 'hud_stats':
            if hud is not None:
                hud.toggle_stats()
        elif name == 'hud_diagnose':
            hud_tracking_diagnose()
        elif name == 'hud_shift_switch_vsync':
            hud_cycle_shift_switch_vsync()
        elif name == 'hud_shift_vsync_target':
            hud_toggle_shift_vsync_target()
        elif name == 'hud_predict_down':
            hud_adjust_predict_extra(-0.002)
        elif name == 'hud_predict_up':
            hud_adjust_predict_extra(0.002)
        elif name == 'hud_predict_reset':
            hud_adjust_predict_extra(None)
        elif name == 'pivot_calibration':
            if self._cal_phase is None and pivot_locked():
                print("[Throttle] ピボットの値は固定してあります ({} = true)。計測はしません".format(THROTTLE_PIVOT_LOCK_KEY))   # 2026-12-06 ユーザーの依頼
            elif self._cal_phase is None:
                self._cal_phase = 'wait'
                self._cal_t = time.time()
                print("[Throttle] ピボット計測: {:.0f} 秒後に開始".format(PIVOT_CAL_DELAY_SEC))
                print("[Throttle] 左コントローラーを持って待つ")
            else:
                self._cal_phase = None
                self._pivot_cal = None
                print("[Throttle] 計測をキャンセルしました")
        elif name == 'hud_log_cycle':
            m = HUD_LOG.cycle()
            print("[HUD] デバッグログ: {}".format({'normal': "普通", 'large': "大きく", 'hidden': "隠す"}.get(m, m)))
        elif name == 'hud_log_toggle':
            on = HUD_LOG.toggle()
            print("[HUD] デバッグログ: {}".format("出す" if on else "隠す"))
        elif name == 'hud_log_clear':
            HUD_LOG.clear()
        elif name == 'hud_debug_rows':                   # 0.1.46
            self.hud_debug_rows = not self.hud_debug_rows
            print("[HUD] デバッグ用の段: {}".format("出す" if self.hud_debug_rows else "隠す"))
        elif name == 'dpad_debug':
            self.dpad_debug_hud = not self.dpad_debug_hud
            print("[DPAD] 数値の段: {}".format("出す" if self.dpad_debug_hud else "隠す"))
        elif name == 'dpad_log':
            hud_toggle_dpad_log()
        elif name == 'hud_late_shift_toggle':
            hud_toggle_late_shift()
        elif name == 'hud_texture_freeze':
            hud_cycle_texture_freeze()
        elif name == 'hud_jitter_csv':
            hud_toggle_jitter_csv()
        elif name == 'hud_pose_thread':
            hud_toggle_pose_thread()
        elif name == 'hud_fixed_ref':
            hud_toggle_fixed_ref()
        elif name == 'hud_crosshair':
            hud_toggle_crosshair()
        elif name == 'hud_reboot':
            self.hud_reboot()
        elif name == 'hud_position_reset':
            if hud is not None and hasattr(hud, 'reset_position'):
                hud.reset_position()
        elif name == 'hud_center_toggle':
            if hud is not None and hasattr(hud, 'set_center'):
                hud.set_center('eye' if hud.center == 'low' else 'low')
        elif name in ('hud_center_down', 'hud_center_up'):
            if hud is not None and hasattr(hud, 'nudge_center'):
                hud.nudge_center(float(C.HUD_CENTER_NUDGE_M) * (1.0 if name == 'hud_center_up' else -1.0))
        elif name == 'input_profile_next':
            self.input_profile_next()
        elif name == 'trigger_test':
            if self.inputs is None:
                print("[TRG] InputLayer を使っていないので確かめられません (INPUT_BINDINGS_ENABLED = False)")
            else:
                self.inputs.cycle_trigger_test()
        elif name == 'drive_status':
            for line in self.assist.status_lines():
                print(line)
        elif name == 'bus_status':
            if self.bus is None:
                print("[Bus] InputBus は使っていません (INPUT_BUS_ENABLED = False)。直接書き込みです")
            else:
                for line in self.bus.status_lines():
                    print(line)
            if self.inputs is None:
                print("[Input] InputLayer は使っていません (INPUT_BINDINGS_ENABLED = False か、バスが無い)")
            else:
                for line in self.inputs.status_lines():
                    print(line)
        elif name == 'button_log':
            self._button_log = not getattr(self, '_button_log', False)
            print("[Debug] ボタンのログ ([BTN]): {}".format('オン (押すと番号と名前を出す)' if self._button_log else 'オフ'))
        elif name == 'version':
            print(app_version_text())
            if hud is not None and hasattr(hud, 'show_splash'):
                hud.show_splash()
        else:
            print("[Debug] 知らないコマンド '{}'。使えるもの: {}".format(
                name, ', '.join(n for n, _ in self.DEBUG_COMMANDS)))
            return False
        return True

    def vc_quit(self):
        """(0.1.44) VC コンソールの「終了」: 押しているボタンを離し、コンソールの窓を出してから、プロセスを終える。"""
        print("[GUI] VC コンソールから終了の命令。ボタンを離して終了します")
        try:
            if self.inputs is not None:
                self.inputs.release_panel_buttons()
                self.inputs.config_mode = False
                self.inputs.release_all()
            if self.assist is not None:
                self._drive_buttons(self.assist.release())
        except Exception as e:
            print("[GUI] Warning: 離すときに失敗: {}".format(e))
        console_window_show(True)
        try:
            openvr.shutdown()
        except Exception:
            pass
        import sys
        try:
            sys.stdout.flush()
        except Exception:
            pass
        os._exit(0)

    def debug_keys_on(self):
        """(0.1.45) コンソールのキーを使うか (users/vc_user.json の 'debug.keys'、無ければ DEBUG_KEYS_ENABLED)。"""
        v = getattr(self, '_debug_keys', None)
        if v is None:
            v = load_user_settings(None).get('debug.keys', C.DEBUG_KEYS_ENABLED)
            self._debug_keys = bool(v)
        return self._debug_keys

    def _poll_calibration_key(self):
        """コンソールのキーを DEBUG_KEYMAP でデバッグコマンドに変えて実行する (Windows のみ)。"""
        if msvcrt is None:
            return
        try:
            keymap = dict((str(k).lower(), c) for k, c in C.DEBUG_KEYMAP)
            on = self.debug_keys_on()
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                cmd = keymap.get(ch.lower())
                if cmd and on:
                    self.debug_command(cmd)
                elif cmd and not getattr(self, '_keys_off_said', False):
                    self._keys_off_said = True      # 0.1.45: 1 回だけ知らせる
                    print("[Debug] コンソールのキーは無効です (コンフィグの LOG ▸ KEYS か DEBUG_KEYS_ENABLED でオン)")
        except Exception as e:
            print("[Debug] キー入力の処理に失敗: {}: {}".format(type(e).__name__, e))

    def _tick_calibration(self, left_ctr):
        if self._cal_phase is None:
            return
        now = time.time()
        if self._cal_phase == 'wait' and now - self._cal_t >= PIVOT_CAL_DELAY_SEC:
            self._cal_phase = 'record'
            self._cal_t = now
            self.start_throttle_pivot_calibration()
            self._haptic(left_ctr, 1)
        elif self._cal_phase == 'record' and now - self._cal_t >= PIVOT_CAL_RECORD_SEC:
            self._cal_phase = None
            o = self.finish_throttle_pivot_calibration()
            if o is not None:
                self._pivot_source = 'file'
                self._save_pivot_file()
            self._haptic(left_ctr, 2)

    @staticmethod
    def _pose_matrix(ctr):
        try:
            return ctr.pose.mDeviceToAbsoluteTracking
        except Exception:
            return None

    def _left_throttle_inputs(self, left_ctr):
        """手首ピボット補正した (y, z)。行列が取れない/オフセット0なら従来どおり left_ctr.y / .z。"""
        y, z = left_ctr.y, left_ctr.z
        self._poll_calibration_key()
        self._tick_calibration(left_ctr)
        if self._pivot_source == 'constant' and THROTTLE_REF_COMPONENT and not self._component_tried:
            self._component_tried = True
            o = query_component_offset(left_ctr, THROTTLE_REF_COMPONENT)
            if o is not None:
                self.throttle_pivot_offset = o
                self._pivot_source = 'component'
                print("[Throttle] レンダーモデル部品 '{}' の位置をオフセットに採用: ({:.4f}, {:.4f}, {:.4f}) m".format(
                    THROTTLE_REF_COMPONENT, *o))
            else:
                print("[Throttle] 部品 '{}' を取得できないため、THROTTLE_PIVOT_OFFSET を使用します".format(THROTTLE_REF_COMPONENT))
        m = self._pose_matrix(left_ctr)
        if m is None:
            return y, z
        if self._pivot_cal is not None:
            self._pivot_cal.add(m)
        ox, oy, oz = self.throttle_pivot_offset
        if ox == 0.0 and oy == 0.0 and oz == 0.0:
            return y, z
        y += m[1][0] * ox + m[1][1] * oy + m[1][2] * oz
        z += m[2][0] * ox + m[2][1] * oy + m[2][2] * oz
        return y, z

    def start_throttle_pivot_calibration(self):
        self._pivot_cal = PivotCalibrator()
        print("[Throttle] ピボット計測開始 ({:.0f} 秒)".format(PIVOT_CAL_RECORD_SEC))      # 2026-12-06: HUD のログで崩れないよう短い行に
        print("[Throttle] 手首を支点に、縦・横・ひねりを大きく")
        print("[Throttle] 腕は動かさない")

    def finish_throttle_pivot_calibration(self, apply=True):
        cal, self._pivot_cal = self._pivot_cal, None
        if cal is None:
            print("[Throttle] 計測は開始されていません")
            return None
        o, msg = cal.solve()
        if o is None:
            print("[Throttle] ピボット計測失敗: {}".format(msg))
            return None
        print("[Throttle] ピボット計測完了: ({:.4f}, {:.4f}, {:.4f}) m".format(*o))
        if apply:
            self.throttle_pivot_offset = o
        return o

    @staticmethod
    def _controller_heading(ctr):
        """コントローラーのローカルx軸(右側)を水平面に落とした向き[rad]。
        どんな持ち方でも右側の軸はおおむね水平なので、持ち方に依らない基準になる。"""
        m = Joystick._pose_matrix(ctr)
        if m is None:
            return 0.0
        try:
            return math.atan2(-m[2][0], m[0][0])
        except Exception:
            return 0.0

    def _stick_outputs(self, q_curr):
        """つかんだ姿勢からの回転を (pitch, roll, yaw) の 0..1 出力にする。
        ワールド座標の回転ベクトルは x=右(ピッチ) / y=上(ヨー) / z=手前(ロール)。
        以前は y を「roll」、z を「yaw」と呼んでいたが、実際は逆だった (出力先の振り分けは結果的に正しかった)。"""
        q_rel = q_curr.multiply(self.grab_base_q.conjugate())
        rx, ry, rz = q_rel.to_rotation_vector_deg()
        if C.JOY_ALIGN_TO_GRAB_HEADING:
            c, s = math.cos(self.grab_heading), math.sin(self.grab_heading)
            rx, rz = rx * c - rz * s, rx * s + rz * c      # 縦軸まわりに -heading 回して軸をそろえる
        a = getattr(self, 'assist', None)                   # 0.1.50: 角度の範囲は設定 stick.max_angle_x/y/z (無ければ属性)
        c = a.cfg if a is not None else {}
        mp = float(c.get('stick.max_angle_y', self.max_angle_pitch))
        mr = float(c.get('stick.max_angle_x', self.max_angle_roll))
        my = float(c.get('stick.max_angle_z', self.max_angle_yaw))
        pitch = max(0.0, min(1.0, 0.5 + rx / (2.0 * mp)))
        roll = max(0.0, min(1.0, 0.5 + rz / (2.0 * mr)))
        yaw = max(0.0, min(1.0, 0.5 + ry / (2.0 * my)))
        return pitch, roll, yaw

    def _log_row(self):
        if not JOY_LOG_CSV:
            return
        try:
            if self._log_fp is None:
                self._log_fp = open(JOY_LOG_CSV, 'w', encoding='utf-8')
                self._log_fp.write('t,axisX_roll,axisY_pitch,axisZ_yaw,throttle,pov_mode,bmark\n')
            ax, ay, az = self._hud_axes
            self._log_fp.write('{:.3f},{:.4f},{:.4f},{:.4f},{:.4f},{},{}\n'.format(
                time.time(), ax, ay, az, self.throttle_z.x, int(self.is_pov_mode), int(self.left_app_menu_pressed)))
        except Exception:
            pass

    def _dpad_debug_values(self, left_ctr, right_ctr):
        """Q29-3 調査用: 数値の段に渡す辞書。DPAD_DEBUG_HUD_HZ の回数だけ作り直す (それ以外は前の辞書 = 描き直さない)。"""
        now = time.time()
        if self._dpad_dbg_vals and now - self._dpad_dbg_time < 1.0 / max(1.0, float(C.DPAD_DEBUG_HUD_HZ)):
            return self._dpad_dbg_vals
        self._dpad_dbg_time = now
        try:
            lx = float(getattr(left_ctr, 'trackpadX', 0.0))
            ly = float(getattr(left_ctr, 'trackpadY', 0.0))
            rx = float(getattr(right_ctr, 'trackpadX', 0.0))
            ry = float(getattr(right_ctr, 'trackpadY', 0.0))
            dp = self.dpad
            ang = dp.dbg_angle
            edge = abs(((ang - 22.5) % 45.0) - 22.5)    # 8 区画の境目 (22.5 + 45n) までの角度
            edge = 22.5 - edge
            self._dpad_dbg_vals = {
                'lx': lx, 'ly': ly, 'lr': math.sqrt(lx * lx + ly * ly),
                'rx': rx, 'ry': ry, 'rr': math.sqrt(rx * rx + ry * ry), 'ra': math.degrees(math.atan2(ry, rx)),
                'dist': dp.dbg_dist, 'ang': ang, 'edge': edge, 'th': dp.dbg_threshold,
                'dir': dp.current_dir, 'mode': 'POV' if self.is_pov_mode else 'BTN', 'out': self._dpad_dbg_out,
                'chg': dp.dbg_changes, 'ms': (now - dp.dbg_change_time) * 1000.0,
            }
        except Exception as e:
            print("[DPAD] Warning: 数値を作れませんでした: {}".format(e))
        return self._dpad_dbg_vals

    def _panel_pos(self, side):
        """(0.1.37) パネルの中心の位置 [m]。PANEL_OVERLAY_POS が無ければ、HUD の窓の下の端から決める。"""
        if C.PANEL_OVERLAY_POS:
            return tuple(C.PANEL_OVERLAY_POS[side])
        cx, cy, cz = self.hud.plate_center()
        bottom = cy - self.hud.plate_h * self.hud.mpp / 2.0
        c = self.assist.cfg if getattr(self, 'assist', None) is not None else {}    # 0.1.52: プロファイル / コンフィグで変えられる
        y = bottom - float(c.get('panel.below_gap_m', C.PANEL_BELOW_HUD_GAP_M)) - float(c.get('panel.width_m', C.PANEL_OVERLAY_WIDTH_M)) / 2.0   # 0.1.61
        dx = float(c.get('panel.side_offset_m', C.PANEL_SIDE_OFFSET_M))
        return (cx - dx if side == 'left_game' else cx + dx, y, cz)

    def _hud_window_frame(self):
        """(0.1.60) 'hud.window_scale' / 'hud.window_width_scale' (プロファイル・GUI・コンフィグ) が変わったら覗く窓に渡す。"""
        hud = getattr(self, 'hud', None)
        if hud is None or not getattr(hud, 'initialized', False):
            return
        c = self.assist.cfg if getattr(self, 'assist', None) is not None else {}
        try:
            v = (float(c.get('hud.window_scale', C.HUD_WINDOW_SCALE)), float(c.get('hud.window_width_scale', C.HUD_WINDOW_WIDTH_SCALE)))
        except (TypeError, ValueError):
            return
        if v != getattr(self, '_hud_window_sent', None):
            if getattr(self, '_hud_window_sent', None) is not None or v != (float(C.HUD_WINDOW_SCALE), float(C.HUD_WINDOW_WIDTH_SCALE)):
                hud.set_window_scale(v[0], v[1])
            self._hud_window_sent = v

    def _panel_pings(self, ps):
        """(0.1.61) ping (台形) を出す項目 {スロット: 色}。今はクルーズとエンジン始動: 'command': 'cruise' の項目に、クルーズが入っている間
        (標準 = PANEL_PING_COLOR、センター = PANEL_PING_COLOR_CENTER)。ほかの命令のオン / オフは、まだ持っていない。
        0.1.67 (本人 12-11): エンジンが動いている間は 'command': 'engine_start' の項目にも (標準の色)。クルーズと同じ、トグルの状態の印。"""
        a = getattr(self, 'assist', None)
        if isinstance(ps, ConfigPanelState):
            return {}
        cruise = a is not None and bool(getattr(a, 'cruise_on', False))
        engine = bool(self.engine_on)
        if not cruise and not engine:
            return {}
        col = tuple(C.PANEL_PING_COLOR_CENTER if getattr(a, 'cruise_center', False) else C.PANEL_PING_COLOR)
        out = {}
        try:
            for slot, row in (ps.table() or {}).items():
                if not isinstance(row, dict):
                    continue
                if cruise and row.get('command') == 'cruise':
                    out[str(slot)] = col
                elif engine and row.get('command') == 'engine_start':
                    out[str(slot)] = tuple(C.PANEL_PING_COLOR)
        except Exception:
            return {}
        return out

    def _panel_draw_frame(self):
        """(0.1.36) 左右のパネルを、パネルの今の状態に合わせる。プロファイルに無いパネルは隠す。
        (0.1.37) 絵は PIL で描いて HUD に渡す (HUD の描画スレッドが GL のテクスチャに上げる)。変わったときだけ。"""
        if not C.PANEL_DRAW_ENABLED or self.hud is None or not getattr(self.hud, 'initialized', False):
            return
        if not hasattr(self, '_panel_sent'):
            self._panel_sent = {}
        if getattr(self, '_panel_fonts', None) is None:
            self._panel_fonts = HudFonts()      # 0.1.62: engine_set が先に _panel_sent を作ると、フォントが作られずパネルが描けなかった (本人 12-07 のログ)
        panels = (self.inputs.panels if self.inputs is not None else None) or {}
        if self.cfgmode.active:
            panels = self.cfgmode.panels()                  # 0.1.43: コンフィグ中はコンフィグのパネル
        cfg0 = self.assist.cfg if getattr(self, 'assist', None) is not None else {}
        dot_on = bool(cfg0.get('panel.stick_dot', C.PANEL_STICK_DOT))
        for side in ('left_game', 'right_game'):
            ps = panels.get(side)
            hide = ps is None or (side == 'right_game' and C.PANEL_HIDE_RIGHT_IN_POV and self.is_pov_mode)
            sx, sy = (getattr(self, '_panel_stick_xy', None) or {}).get(side, (0.0, 0.0))
            self.hud.panel_stick(side, sx, sy, dot_on and not hide)         # 0.1.61: 点 (◎) は毎フレーム
            if hide:
                if self._panel_sent.get(side) is not None:
                    self.hud.panel_request(side, None)
                    self._panel_sent[side] = None
                continue
            try:
                pos = self._panel_pos(side)
                c = self.assist.cfg if getattr(self, 'assist', None) is not None else {}   # 0.1.52: コンフィグでも変わるので assist.cfg から
                shape = panel_bg_shape(c)                                                   # 0.1.47
                alpha = float(c.get('panel.bg_alpha', C.PANEL_BG_ALPHA))
                if ps.engine_filter and PanelState.ENGINE_OFF and bool(c.get('panel.bg_hide_engine_off', C.PANEL_BG_HIDE_ENGINE_OFF)):
                    alpha = 0.0                                                             # 0.1.64: 停止中だけ背景を消す (字幕にかぶさる)
                tilt = float(c.get('panel.tilt_deg', C.PANEL_TILT_DEG))
                sel_shape = c.get('panel.select_shape', C.PANEL_SELECT_SHAPE)                 # 0.1.54
                sel_alpha = float(c.get('panel.select_alpha', C.PANEL_SELECT_ALPHA))          # 0.1.55
                width = float(c.get('panel.width_m', C.PANEL_OVERLAY_WIDTH_M))                # 0.1.61
                tscale = float(c.get('panel.text_scale', C.PANEL_TEXT_SCALE))
                smark = c.get('panel.select_mark', C.PANEL_SELECT_MARK)
                ascale = float(c.get('panel.arrow_scale', C.PANEL_ARROW_SCALE))
                iring = bool(c.get('panel.inner_ring', C.PANEL_INNER_RING))
                asp = max(1.0, min(2.0, float(c.get('panel.aspect', C.PANEL_ASPECT))))       # 0.1.61
                pings = self._panel_pings(ps)                                               # 0.1.61
                cruise_c = bool(getattr(getattr(self, 'assist', None), 'cruise_center', False))   # 0.1.61: CRUISE の下に C
                bp = self.hud.boot_progress() if hasattr(self.hud, 'boot_progress') else None
                minimal = bool(ps.engine_filter and (PanelState.ENGINE_OFF or (bp is not None and bp < float(C.HUD_BOOT_PANEL_AT))))   # 0.1.62
                sig = (id(ps), tuple(ps.stack), ps.selected, pos, ps.root, shape, alpha, tilt, sel_shape, sel_alpha, width, tscale,
                       smark, ascale, iring, tuple(sorted(pings.items())), asp, PanelState.ENGINE_OFF, cruise_c, minimal)
                if sig == self._panel_sent.get(side):
                    continue
                self.hud.panel_request(side, draw_panel_image(ps, self._panel_fonts, bg_shape=shape, bg_alpha=alpha, select_shape=sel_shape,
                                                        select_alpha=sel_alpha, text_scale=tscale, select_mark=smark,
                                                        arrow_scale=ascale, inner_ring=iring, pings=pings, aspect=asp,
                                                        cruise_c=cruise_c,
                                                        minimal=minimal), pos,
                                       width * asp, tilt, texel_aspect=asp)
                self._panel_sent[side] = sig
                self.__dict__.get('_panel_err_said', {}).pop(side, None)
            except Exception as e:
                # 0.1.66 (全コードのチェック): 同じエラーは 1 回だけ出す (前は 'error' を覚えても毎フレーム描き直して、秒 60 行出ていた)
                msg = "[Panel Warning] パネル {} を描けません: {}: {}".format(side, type(e).__name__, e)
                said = self.__dict__.setdefault('_panel_err_said', {})
                if said.get(side) != msg:
                    said[side] = msg
                    print(msg)
                self._panel_sent[side] = 'error'

    def update(self, left_ctr, right_ctr):
        if self.vclink is not None:
            self.vclink.frame(time.time())         # 0.1.44 (0.1.57: スロットルの入力の中から移した。コンフィグ中も命令を読む)
        self._input_frame(left_ctr, right_ctr)     # 0.1.21: 生の入力は InputLayer へ (無ければ VirtualPad.update)

        if self.joystick_grabbed:
            q_curr = get_controller_quaternion(right_ctr)
            if self.grab_base_q is None:
                self.grab_base_q = q_curr
                self.grab_heading = self._controller_heading(right_ctr)

            pitch_output, roll_output, yaw_output = self._stick_outputs(q_curr)

            axisX = 1.0 - roll_output    # vJoy X = エルロン(ロール)
            axisY = pitch_output         # vJoy Y = エレベーター(ピッチ)
            axisZ = 1.0 - yaw_output     # vJoy Z = ラダー(ヨー)
        else:
            axisX = 0.5
            axisY = 0.5
            axisZ = 0.5

        hold_axes = (self.cfgmode.active and C.CONFIG_HOLD_AXES) or not self.engine_on   # 0.1.43 / 0.1.61: コンフィグ中とエンジンを止めている間は軸を動かさない
        if hold_axes:
            pass
        elif self.config.joystick_updates_only_when_grabbed:
            self._hud_axes = self._update_grabbable_joystick(axisX, axisY, axisZ)
        else:
            self._hud_axes = self._update_joystick_normal(axisX, axisY, axisZ)

        self._update_pad_and_pov(left_ctr, right_ctr)
        self._panel_and_config_frame(left_ctr, right_ctr)            # 0.1.32 / 0.1.43: パネルとコンフィグモード
        self._panel_draw_frame()                                      # 0.1.36: パネルを描く (変わったときだけ)
        self._hud_window_frame()                                      # 0.1.60: 覗く窓の大きさ (変わったときだけ)

        if not hold_axes:
            thr_y, thr_z = self._left_throttle_inputs(left_ctr)
            self.throttle_z.update(thr_z)
            self.throttle_y.update(thr_y)
            self.throttle_x.update(left_ctr.yaw)

        drive = self._drive_frame(self.throttle_z.x)                   # 0.1.42: RZ (と B モードの SL0 / SL1) はクルーズとブレーキを入れて書く
        out_rx, out_ry = self._view_rxry(self.throttle_x.x, self.throttle_y.x)   # 0.1.47: VIEW の間は頭の向き。スロットルの RX / RY は切れる
        self.device.set_axis(HID_USAGE_RY, self._clamp_vjoy(out_ry * 0x8000))
        self.device.set_axis(HID_USAGE_RX, self._clamp_vjoy(out_rx * 0x8000))

        if self.bus is not None:
            self.bus.tick()            # INPUT_BUS_REFRESH_SEC ごとに今の値を全部書き直す

        self._log_row()

        # リミッターの制限値（80%）を超えている間だけ、スロットルバーを黄色(#CECE27)にする
        # (信号 'sig:throttle_over_limit'。HUD_BAR_YELLOW_WHEN に入っている)
        is_over_limit = C.THROTTLE_ACCELERATOR_LIMITTER and (self.throttle_z.x > C.THROTTLE_ACCEL_LIMIT_RATIO)

        if self.hud:
            ax, ay, az = self._hud_axes
            if self.inputs is not None and C.TRIGGER_HUD:
                trg_values, trg_active = self.inputs.trigger_hud_values()     # 0.1.26: トリガーの区間の段
            else:
                trg_values, trg_active = None, False
            hud_roll = (ax - 0.5) * 2.0
            pnl_values = self.inputs.panel_hud_values() if (self.inputs is not None and C.PANEL_HUD) else None   # 0.1.31
            hud_yaw = (az - 0.5) * 2.0
            if self.hud_swap_yaw_roll:
                hud_yaw, hud_roll = hud_roll, hud_yaw
            now = time.time()
            has_left = self.inputs is not None and 'left_game' in (self.inputs.panels or {})
            mnvr_on = self._hud_hold('mnvr_app_menu', C.HUD_BMARK_APP_MENU_FALLBACK and not has_left and self.left_app_menu_pressed,
                                     C.HUD_MNVR_HOLD_SEC, now)
            if self.inputs is not None:
                mnvr_on = self.inputs.hud_mark('mnvr', now) or mnvr_on
                mb = self.inputs.settings.get('hud.mnvr_buttons')    # 0.1.63: 見張る vJoy のボタン (割り当てとパネルの両方。本人 12-07)
                if isinstance(mb, list) and mb:
                    vb = self._vbtn_state or {}
                    mnvr_on = self._hud_hold('mnvr_buttons', any(vb.get(b) for b in mb if isinstance(b, int)),
                                             C.HUD_MNVR_HOLD_SEC, now) or mnvr_on
            brake_on = self._hud_hold('brake', self.assist.brake_out > 0.01,
                                      C.HUD_BRAKE_HOLD_SEC, now) or (self.inputs is not None and self.inputs.hud_mark('brake', now))
            ind_labels, ind_shown = self._hud_indicators_frame(now)          # 0.1.61: 自分で決める通知の段
            ind_sigs = dict(('sig:ind{}'.format(k + 1), k < len(ind_shown) and bool(ind_shown[k])) for k in range(int(C.HUD_IND_SLOTS)))
            self.hud.update_hud_state(
                throttle_val=drive['hud_throttle'],                        # 0.1.42: ゲームへ出す値 (クルーズ・疑似ブレーキの後)
                pitch_val=(ay - 0.5) * 2.0,
                roll_val=hud_roll,
                yaw_val=hud_yaw,
                bmark_pressed=self.left_app_menu_pressed,
                cece27_toggle=self.is_cece27_active,
                pov_mode=self.is_pov_mode,
                signals=dict({'sig:throttle_over_limit': is_over_limit,
                         'sig:stick_grab': self._joystick_grabbed,
                         'sig:throttle_grab': self.throttle_z.throttle_grabbed,
                         'sig:cruise': bool(self.assist.cruise_on),
                         'sig:mnvr': mnvr_on,
                         'sig:config': self.cfgmode.active,                       # 0.1.43
                         'sig:config_gesture': self.cfgmode.gesture.state == 'hold',
                         'sig:brake': brake_on,
                         'sig:dpad_debug': self.dpad_debug_hud,
                         'sig:trigger_zone': trg_active and self.hud_debug_rows,          # 0.1.46: デバッグ用の段は HUD_DEBUG_ROWS のときだけ
                         'sig:panel': pnl_values is not None and self.hud_debug_rows,
                         'sig:font_test': bool(C.HUD_FONT_TEST) and self.hud_debug_rows}, **ind_sigs),
                buttons=self._vbtn_state,
                values={'throttle': self.throttle_z.x,
                        'cruise_power': drive['hud_throttle'] if self.assist.cruise_on else self.throttle_z.x,
                        'cruise_center': self.assist.cruise_center,
                        'cfg': self.cfgmode.hud_text(now),
                        'dbg': self._dpad_debug_values(left_ctr, right_ctr) if self.dpad_debug_hud else None,
                        'trg': trg_values, 'pnl': pnl_values, 'ind': ind_labels}
            )