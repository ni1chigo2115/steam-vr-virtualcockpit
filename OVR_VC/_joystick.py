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
    ログ = vc_log.py、HUD = vc_hud_image / vc_hud_fonts / vc_hud_rows / vc_hud_layout / vc_hud。import の向きは一方向 (下のものが上を読まない)。
    読み込んだときに動く処理は、このファイルの先頭の 3 行 (hud_log_install → vc_single_instance_guard → vc_log_install) だけ。
  設定:
    - ユーザーが変える変数には "# [CONFIG]" を付けてある (後で設定ファイルにまとめる予定)。新しい設定にも必ず付ける。
  詳しい説明 (コンソールのキー・版ごとの変更 (0.1.x)・構成・HUD の信号・座標・テスト) は docs/joystick_説明.md にある
  (2026-12-05 にこのファイルの先頭から移した。ファイルが大きくなりすぎたため。版を上げたら、そちらに変更を書き足す)。

"""
import os
import re
import json
import threading
import math
import time
from collections import deque
from PIL import Image, ImageDraw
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

# (0.1.75) HUD は vc_hud*.py に分けた (vc_hud_image / vc_hud_fonts / vc_hud_rows / vc_hud_layout / vc_hud)
from OVR_VC.vc_hud_fonts import HUD_GLYPH_TOKEN_RE, hud_glyph_token_name, HudFonts
from OVR_VC.vc_hud_rows import hud_indicator_defs, _DPAD_DIR_NAMES, hud_build_notice_rows
from OVR_VC.vc_hud import (hud_cycle_shift_switch_vsync, hud_toggle_shift_vsync_target, hud_toggle_dpad_log, hud_toggle_pose_thread,
                           hud_toggle_fixed_ref, hud_toggle_crosshair, hud_toggle_late_shift, hud_cycle_texture_freeze, hud_toggle_jitter_csv,
                           hud_adjust_predict_extra, hud_tracking_diagnose, _read_head_pose, HudGLContext, HudPlateOverlay)
from OVR_VC.vc_usersettings import _users_dir, load_user_settings, save_user_setting   # (0.1.75) users/ の設定ファイルの読み書きは vc_usersettings.py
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
# クォータニオン数学クラス
# ==============================================================================
class Quaternion:
    def __init__(self, w=1.0, x=0.0, y=0.0, z=0.0):
        self.w = float(w)
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    @classmethod
    def from_matrix(cls, m):
        tr = m[0][0] + m[1][1] + m[2][2]
        if tr > 0:
            S = math.sqrt(tr + 1.0) * 2.0
            qw = 0.25 * S
            qx = (m[2][1] - m[1][2]) / S
            qy = (m[0][2] - m[2][0]) / S
            qz = (m[1][0] - m[0][1]) / S
        elif (m[0][0] > m[1][1]) and (m[0][0] > m[2][2]):
            S = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2.0
            qw = (m[2][1] - m[1][2]) / S
            qx = 0.25 * S
            qy = (m[0][1] + m[1][0]) / S
            qz = (m[0][2] + m[2][0]) / S
        elif m[1][1] > m[2][2]:
            S = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2.0
            qw = (m[0][2] - m[2][0]) / S
            qx = (m[0][1] + m[1][0]) / S
            qy = 0.25 * S
            qz = (m[1][2] + m[2][1]) / S
        else:
            S = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2.0
            qw = (m[1][0] - m[0][1]) / S
            qx = (m[0][2] + m[2][0]) / S
            qy = (m[1][2] + m[2][1]) / S
            qz = 0.25 * S
        return cls(qw, qx, qy, qz)

    @classmethod
    def from_euler(cls, yaw_deg, roll_deg, pitch_deg):
        cy = math.cos(math.radians(yaw_deg * 0.5))
        sy = math.sin(math.radians(yaw_deg * 0.5))
        cr = math.cos(math.radians(roll_deg * 0.5))
        sr = math.sin(math.radians(roll_deg * 0.5))
        cp = math.cos(math.radians(pitch_deg * 0.5))
        sp = math.sin(math.radians(pitch_deg * 0.5))

        qw = cr * cp * cy + sr * sp * sy
        qx = sr * cp * cy - cr * sp * sy
        qy = cr * sp * cy + sr * cp * sy
        qz = cr * cp * sy - sr * sp * cy
        return cls(qw, qx, qy, qz)

    def conjugate(self):
        return Quaternion(self.w, -self.x, -self.y, -self.z)

    def multiply(self, q):
        w1, x1, y1, z1 = self.w, self.x, self.y, self.z
        w2, x2, y2, z2 = q.w, q.x, q.y, q.z
        return Quaternion(
            w1*w2 - x1*x2 - y1*y2 - z1*z2,
            w1*x2 + x1*w2 + y1*z2 - z1*y2,
            w1*y2 - x1*z2 + y1*w2 + z1*x2,
            w1*z2 + x1*y2 - y1*x2 + z1*w2
        )

    def to_axis_angles_deg(self):
        norm = math.sqrt(self.w*self.w + self.x*self.x + self.y*self.y + self.z*self.z)
        if norm == 0:
            return 0.0, 0.0, 0.0

        w = self.w / norm
        x = self.x / norm
        y = self.y / norm
        z = self.z / norm

        if w < 0:
            w = -w
            x = -x
            y = -y
            z = -z

        w = max(-1.0, min(1.0, w))
        angle_rad = 2.0 * math.acos(w)
        angle_deg = math.degrees(angle_rad)

        pitch_deg = angle_deg * x
        roll_deg = angle_deg * y
        yaw_deg = angle_deg * z

        return pitch_deg, roll_deg, yaw_deg

    def to_rotation_vector_deg(self):
        """回転ベクトル(単位軸 × 角度[度])を (x, y, z) で返す。
        ワールド座標: x=右(ピッチ軸) / y=上(ヨー軸) / z=手前(ロール軸)。
        ※ 旧 to_axis_angles_deg は (1) y を roll・z を yaw と呼んでいた (物理的には y=ヨー, z=ロール)、
           (2) 角度に「単位軸」ではなくクォータニオンの x,y,z (= 軸 × sin(θ/2)) を掛けていたため、
               出力が θ·sin(θ/2) ≒ θ²/2 になり、小さい角度でほとんど反応せず、
               他の軸の回転量にも出力が左右された (軸ずれ・感度ムラの原因)。
           ここでは (2) を直し、角度に比例した出力にしている。"""
        norm = math.sqrt(self.w*self.w + self.x*self.x + self.y*self.y + self.z*self.z)
        if norm == 0:
            return 0.0, 0.0, 0.0
        w, x, y, z = self.w / norm, self.x / norm, self.y / norm, self.z / norm
        if w < 0:
            w, x, y, z = -w, -x, -y, -z
        sin_half = math.sqrt(x*x + y*y + z*z)
        if sin_half < 1e-9:
            return 0.0, 0.0, 0.0
        angle_deg = math.degrees(2.0 * math.atan2(sin_half, w))
        if C.JOY_LEGACY_SCALING:
            return angle_deg * x, angle_deg * y, angle_deg * z
        k = angle_deg / sin_half
        return k * x, k * y, k * z


# ==============================================================================
# ユーティリティ関数
# ==============================================================================
def get_controller_quaternion(controller):
    try:
        matrix = None
        if hasattr(controller, 'pose') and controller.pose is not None:
            if hasattr(controller.pose, 'mDeviceToAbsoluteTracking'):
                matrix = controller.pose.mDeviceToAbsoluteTracking

        if matrix is not None:
            return Quaternion.from_matrix(matrix)
    except Exception:
        pass

    yaw = getattr(controller, 'yaw', 0.0)
    roll = getattr(controller, 'roll', 0.0)
    pitch = getattr(controller, 'pitch', 0.0)
    return Quaternion.from_euler(yaw, roll, pitch)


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
        self.cruise_active = False            # (0.1.42) クルーズ中か (Joystick が毎フレーム入れる)。クルーズ中はリミッターを止める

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
                            thr = getattr(self, 'accel_threshold', C.THROTTLE_ACCEL_THRESHOLD)   # 0.1.47: 'throttle.accel_threshold'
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
                        self.bus.set_axis(globals()[args['axis']], 0)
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
        self.bus.set_axis(globals()[args['axis']], int(value * 0x8000))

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


# ==============================================================================
# ブレーキとクルーズ DriveAssist  (0.1.42)
# ==============================================================================


def deadzone_centered(v, dz):
    """(0.1.47) 中央 0.5 の軸 (0〜1) にデッドゾーンをかける (中央から dz 以内は 0.5、その外は端まで引き伸ばす)。"""
    if dz <= 0.0:
        return v
    d = (float(v) - 0.5) * 2.0
    a = abs(d)
    if a <= dz:
        return 0.5
    a = min(1.0, (a - dz) / max(1e-6, 1.0 - dz))
    return 0.5 + (a if d > 0 else -a) / 2.0


def ramp_centered(v, lo, hi):
    """(0.1.49) 中央 0.5 の軸 (0〜1) に出力ランプをかける。中央から lo 以内は 0.5、hi で端、その間はまっすぐ。"""
    if lo <= 0.0 and hi >= 1.0:
        return v
    d = (float(v) - 0.5) * 2.0
    a = abs(d)
    if a <= lo:
        return 0.5
    a = min(1.0, (a - lo) / max(1e-6, hi - lo))
    return 0.5 + (a if d > 0 else -a) / 2.0


def anti_deadzone_centered(v, adz, buf):
    """(0.1.45) 中央 0.5 の軸 (0〜1) にアンチデッドゾーンをかける。"""
    if adz <= 0.0:
        return v
    d = (float(v) - 0.5) * 2.0
    a = abs(d)
    if a <= buf:
        return 0.5
    a = adz + (1.0 - adz) * min(1.0, (a - buf) / max(1e-6, 1.0 - buf))
    return 0.5 + (a if d > 0 else -a) / 2.0


def anti_deadzone_one_sided(v, adz, buf):
    """(0.1.45) 0 から 1 の軸 (スロットル) にアンチデッドゾーンをかける。"""
    if adz <= 0.0:
        return v
    v = float(v)
    if v <= buf:
        return 0.0
    return adz + (1.0 - adz) * min(1.0, (v - buf) / max(1e-6, 1.0 - buf))


VIEW_REFS = ('hud', 'room')
VIEW_DOUBLES = ('button', 'key', 'off')
THROTTLE_MODES = ('A', 'B')
BRAKE_METHODS = ('pseudo', 'axis', 'button')
BRAKE_AXES = ('HID_USAGE_X', 'HID_USAGE_Y', 'HID_USAGE_Z', 'HID_USAGE_RX', 'HID_USAGE_RY', 'HID_USAGE_RZ', 'HID_USAGE_SL0', 'HID_USAGE_SL1')
CRUISE_ACTIONS = ('toggle', 'on', 'off', 'center')
CRUISE_ADJUSTS = ('temporary', 'set', 'locked')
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
                print("[Config] 出入りの操作を取り消し。左右を一度中央に戻すとパネルが動く")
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
                 'stick.max_angle_x': 'ANG ROLL', 'stick.max_angle_y': 'ANG PITCH', 'stick.max_angle_z': 'ANG YAW',   # 0.1.50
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
            '7': {'label': 'PIVOT', 'act': 'cmd', 'cmd': 'pivot_calibration'},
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
            print("[Config] InputLayer が無いのでコンフィグモードに入れません")
            return
        inp.release_panel_buttons()
        inp.release_all()
        inp.config_mode = True
        self.active = True
        self._build_left(keep=True)
        self._trg = {'left': True, 'right': True}   # 入ったときに押していたトリガーは、一度離すまで使わない
        self._tilt = {}
        print("[Config] コンフィグモードに入りました (ゲームへの出力を止めます。両スティックを上に {:.1f} 秒で戻る)".format(C.CONFIG_GESTURE_SEC))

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
        print("[Config] ゲームのパネルに戻りました")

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
                print("[Config] HUD MODE を {} にできません".format(config_value_text(key, v)))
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
            print("[Config] HUD HEIGHT {} → {}{}".format(config_value_text(key, old), config_value_text(key, v), ' (既定)' if reset else ''))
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
                    print("[Config] Warning: プロファイルを読んでいないので、スロットルの方式は保存も切り替えもできません")
            elif js.assist is not None:
                js.assist.cfg[key] = v
                js.assist._item_cache = {}
                js.assist.brake_cfg = js.assist.cfg
        print("[Config] {} {} → {}{} ({})".format(CONFIG_LABELS.get(key, key), config_value_text(key, old), config_value_text(key, v),
                                                   ' (既定)' if reset else '',
                                                   ('{} に保存'.format(os.path.relpath(path, os.path.dirname(_users_dir())))) if path else '保存できなかった'))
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
            print("[Config] {}: 倒したまま {:.1f} 秒で実行".format(row.get('label'), float(assist_cfg(self.owner, 'config.hold_exec_sec', C.CONFIG_HOLD_EXEC_SEC))))
            return
        key = row.get('cfg')
        act = row.get('act')
        if key in CONFIG_CHOICES:
            ch = CONFIG_CHOICES[key]
            v = self.get_value(key)
            self.set_value(key, ch[(ch.index(v) + 1) % len(ch)] if v in ch else ch[0])
        elif key is not None:
            print("[Config] {}: 右スティックで値を変えます".format(row.get('label')))
        elif act == 'exit':
            self.gesture.wait()
            self.exit()
        elif act == 'cmd':
            print("[Config] 実行 {} ({})".format(row.get('label'), row.get('cmd')))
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
            print("[Config] {}: 倒したまま {:.1f} 秒で実行".format(row.get('label'), float(assist_cfg(self.owner, 'config.hold_exec_sec', C.CONFIG_HOLD_EXEC_SEC))))
            return
        if row is not None and key is not None:
            self._apply_right(row, key)

    def _move(self, ps):
        kind, what = ps.execute()
        if kind == 'enter':
            print("[Config] フォルダ '{}' に入る".format(what))
        elif kind == 'back':
            print("[Config] 戻る (今 '{}')".format(ps.stack[-1]))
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
# メイン Joystick クラス
# ==============================================================================
# ==============================================================================
# パネルの描画 PanelOverlay  (0.1.36、段階 4)
# ==============================================================================
PANEL_BG_SHAPES = ('circle', 'square', 'none')
PANEL_SELECT_SHAPES = ('straight', 'arc')
PANEL_SELECT_MARKS = ('sector', 'arrow', 'both')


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
                print("[Panel] Warning: 矢印の絵 {} を読めません: {}".format(p, e))
                img = None
            break
    if img is None:
        print("[Panel] Warning: パネルの絵 {} が無いので、描きません".format(name))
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
            print("[Panel] Warning: 矢印を描けません: {}".format(e))
    for slot, col in sorted((pings or {}).items()):                      # 0.1.61: 実行中の項目 (クルーズなど)
        if str(slot).isdigit() and 1 <= int(slot) <= n and n > 1:
            try:
                sq = Image.new('RGBA', (S, S), (0, 0, 0, 0))
                _panel_draw_ping(sq, c, r_in, S * float(C.PANEL_PING_SIZE), ang_a((int(slot) - 1) * w), col)
                paste_sq(sq)
            except Exception as e:
                print("[Panel] Warning: ping を描けません: {}".format(e))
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
        self.throttle_z.cruise_active = a.cruise_on
        sens = a.cfg['throttle.sensitivity']               # 0.1.52: クルーズ中は稼働距離を短くできる (標準 / C で別々)
        if a.cruise_on:
            cut = a.cfg['cruise.travel_cut_center'] if a.cruise_center else a.cfg['cruise.travel_cut']
            sens = sens / max(0.1, 1.0 - float(cut) / 100.0)
        self.throttle_z.set_sensitivity(sens)
        self.throttle_z.accel_threshold = a.cfg['throttle.accel_threshold']   # 0.1.47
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
            self.device.set_axis(globals()[axis], self._clamp_vjoy(v * 0x8000))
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