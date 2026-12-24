# -*- coding: utf-8 -*-
"""
OVR_VC/vc_math.py ― 計算だけの道具 (クォータニオン、デッドゾーン)。math と vc_config 以外は読まない

(0.1.77) _joystick.py から動かした (中身は変えていない)。
"""
import math
from OVR_VC import vc_config as C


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
# デッドゾーンなど軸の値の整え方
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


def stick_angles_sacc(q, heading=0.0, align=True):
    """(0.9.1) 操縦桿の角度を SACC と同じ式で求める (stick.angle_mode = 'sacc')。返り値 = (pitch, roll, yaw) の度。
    q = つかんだ姿勢からの回転 (Quaternion)。align のときは、q の (x, z) を heading で回す (回転ベクトルの式の rx, rz と同じ回し方)。
    回した q で上 u = (0, 1, 0) と前 f = (0, 0, -1) を回し、pitch = asin(u.z)、roll = -asin(u.x)、yaw = -asin(f.x)。
    SACC の SaccAirVehicle.cs 1056〜1071 行の式 (作業所 構想メモ/操縦桿の軸ズレ_2026-12-22.md)。"""
    n = math.sqrt(q.w * q.w + q.x * q.x + q.y * q.y + q.z * q.z)
    if n < 1e-9:
        return 0.0, 0.0, 0.0
    w, x, y, z = q.w / n, q.x / n, q.y / n, q.z / n
    if align:
        c, s = math.cos(heading), math.sin(heading)
        x, z = x * c - z * s, x * s + z * c
    ux = 2.0 * (x * y - w * z)
    uz = 2.0 * (y * z + w * x)
    fx = -2.0 * (x * z + w * y)

    def _asin_deg(v):
        return math.degrees(math.asin(max(-1.0, min(1.0, v))))
    return _asin_deg(uz), -_asin_deg(ux), -_asin_deg(fx)
