# -*- coding: utf-8 -*-
"""
OVR_VC/vc_hud.py ― HUD の本体 (合成・姿勢・奥行き・GL・HudPlateOverlay)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import atexit
import math
import os
import threading
import time
from collections import deque

import openvr
from PIL import Image, ImageDraw

from OVR_VC import vc_config as C
from OVR_VC import vc_paths
from OVR_VC import vc_settings
from OVR_VC.vc_log import HUD_LOG
from OVR_VC.vc_settings import load_user_settings, save_user_setting
from OVR_VC.vc_hud_parts import (font_test_visible, hud_ss, hud_glow, hud_fade, hud_fade_by, _hud_blit_ko, _hud_clamp, hud_ease,
                                 hud_normalize_notice_rows, hud_row_texts, HudAssets, HudLayout)
from OVR_VC.vc_lang import T


def _hud_vrsystem():
    try:
        return _hud_vrsystem.vrsys
    except AttributeError:
        _hud_vrsystem.vrsys = openvr.VRSystem()
        return _hud_vrsystem.vrsys


class _HudCompositorWatch(object):
    """
    SteamVR の合成 (コンポジター) 自身が vsync に間に合っているかを見る (統計用)。
    合成が遅れる・作り直せないと、ゲームもオーバーレイも (HUD も板の縦線も) まとめてカクつく = こちらでは直せない。
    GetFrameTiming(1 フレーム前 = 確定した値) を描画スレッドのループごとに読み、新しいフレームだけ数える。
    """
    def __init__(self):
        self.ok = True
        self.last_index = None
        self.reset()

    def reset(self):
        self.frames = 0
        self.mispresented = 0        # 遅れて出した (vsync に間に合わなかった) 回数
        self.dropped = 0             # 新しい画面を作れず、前の画面をもう一度出した回数
        self.gpu_sum = 0.0           # 合成の GPU 時間 [ms]
        self.total_gpu_sum = 0.0     # ゲーム + 合成の GPU 時間 [ms]

    def poll(self):
        if not self.ok:
            return
        try:
            ft = self._fn
        except AttributeError:
            try:
                comp = openvr.VRCompositor()
                self._fn = comp.function_table.getFrameTiming
                self._t = openvr.Compositor_FrameTiming()
                self._t.m_nSize = openvr.sizeof(openvr.Compositor_FrameTiming)
            except Exception as e:
                self.ok = False
                print(T('log.hud.hudinfo.01', exc=type(e).__name__, e=e))
                return
            ft = self._fn
        try:
            if not ft(openvr.byref(self._t), 1):
                return
        except Exception:
            self.ok = False
            return
        t = self._t
        idx = int(t.m_nFrameIndex)
        if idx == self.last_index:
            return
        self.last_index = idx
        self.frames += 1
        self.mispresented += 1 if int(t.m_nNumMisPresented) > 0 else 0
        self.dropped += 1 if int(t.m_nNumDroppedFrames) > 0 else 0
        self.gpu_sum += float(t.m_flCompositorRenderGpuMs)
        self.total_gpu_sum += float(t.m_flTotalRenderGpuMs)

    def text(self, dt):
        if not self.ok or self.frames <= 0:
            return ""
        n = float(self.frames)
        return T('log.w.comp_watch').format(
            n / dt, self.mispresented / dt, self.dropped / dt, self.total_gpu_sum / n, self.gpu_sum / n)


def _hud_vsync_count():
    """SteamVR の vsync の通し番号 (分からなければ None)。"""
    try:
        r = _hud_vrsystem().getTimeSinceLastVsync()
        if isinstance(r, tuple) and len(r) >= 3 and r[0]:
            return int(r[2])
    except Exception:
        pass
    return None


def hud_cycle_shift_switch_vsync():
    """HUD_LATE_SHIFT_SWITCH_VSYNC を 0→1→2→3→0 と変える (コンソールの V キー)。"""
    C.HUD_LATE_SHIFT_SWITCH_VSYNC = (int(C.HUD_LATE_SHIFT_SWITCH_VSYNC) + 1) % 4
    print(T('log.hud.hud.01', hud_late_shift_switch_vsync=C.HUD_LATE_SHIFT_SWITCH_VSYNC, hud_late_shift_switch_vsync_=C.HUD_LATE_SHIFT_SWITCH_VSYNC))


def hud_toggle_shift_vsync_target():
    """HUD_LATE_SHIFT_VSYNC_TARGET を入/切 (コンソールの T キー)。"""
    C.HUD_LATE_SHIFT_VSYNC_TARGET = not C.HUD_LATE_SHIFT_VSYNC_TARGET
    print(T('log.hud.hud.02', v1=T('log.w.hud.01') if C.HUD_LATE_SHIFT_VSYNC_TARGET else T('log.w.hud.02'), hud_late_shift_vsync_target=C.HUD_LATE_SHIFT_VSYNC_TARGET))


def hud_toggle_dpad_log():
    """DPAD_DEBUG_LOG ([DPAD] の1行ログ) を入/切 (コンソールの O キー。JIT1)。VirtualDPad はこの変数を毎回見る。"""
    C.DPAD_DEBUG_LOG = not C.DPAD_DEBUG_LOG
    print(T('log.hud.dpad.01', v1=T('log.w.hud.03') if C.DPAD_DEBUG_LOG else T('log.w.hud.04')))


def hud_toggle_pose_thread():
    """HUD_POSE_THREAD を 切 → 姿勢だけ (True) → 全部 ('full') → 切 (コンソールの G キー。0.1.9 / 0.1.11)。"""
    C.HUD_POSE_THREAD = True if not C.HUD_POSE_THREAD else ('full' if C.HUD_POSE_THREAD != 'full' else False)
    print(T('log.hud.hud.03', v1={
        False: T('log.w.hud.05'),
        True: T('log.w.hud.06'),
        'full': T('log.w.hud.07')}[C.HUD_POSE_THREAD]))


def hud_toggle_fixed_ref():
    """HUD_FIXED_REF を入/切 (コンソールの B キー。0.1.13)。"""
    C.HUD_FIXED_REF = not C.HUD_FIXED_REF
    print(T('log.hud.hud.04', v1=T('log.w.hud.08') if C.HUD_FIXED_REF else T('log.w.hud.09')))


def hud_toggle_crosshair():
    """HUD_CROSSHAIR を入/切 (コンソールの U キー。0.1.13)。"""
    C.HUD_CROSSHAIR = not C.HUD_CROSSHAIR
    print(T('log.hud.hud.05', v1=T('log.w.hud.10') if C.HUD_CROSSHAIR else T('log.w.hud.11')))


def hud_toggle_late_shift():
    """HUD_LATE_SHIFT を入/切 (コンソールの K キー。JIT1)。切ると次の描画で遠いオーバーレイは元の位置に戻る。"""
    C.HUD_LATE_SHIFT = not C.HUD_LATE_SHIFT
    print(T('log.hud.hud.06', v1=T('log.w.hud.12') if C.HUD_LATE_SHIFT else T('log.w.hud.13')))


def hud_cycle_texture_freeze():
    """HUD_TEXTURE_FREEZE_HZ を HUD_TEXTURE_FREEZE_STEPS の順に変える (コンソールの X キー。JIT1)。"""
    steps = [float(v) for v in C.HUD_TEXTURE_FREEZE_STEPS] or [0.0]
    cur = float(C.HUD_TEXTURE_FREEZE_HZ or 0.0)
    i = steps.index(cur) if cur in steps else -1
    C.HUD_TEXTURE_FREEZE_HZ = steps[(i + 1) % len(steps)]
    if C.HUD_TEXTURE_FREEZE_HZ > 0.0:
        print(T('log.hud.hud.07', hud_texture_freeze_hz=C.HUD_TEXTURE_FREEZE_HZ))
    else:
        print(T('log.hud.hud.08'))


class _HudJitterCsv(object):
    """
    HUD 揺れ調査用の CSV (JIT1)。HUD の描画スレッドから row() で1行ずつためて、HUD_JITTER_CSV_FLUSH_SEC ごとにまとめて書く。
    start/stop はキーの処理 (Joystick.update のスレッド) から呼ばれるので、ためる所は lock で守る。
    """
    COLUMNS = ['t_ms', 'clock', 'event', 'vsync', 'pose_age_ms', 'gpu_wait_ms', 'since_submit_ms',
               'ref_x_mm', 'ref_y_mm', 'eye_x_mm', 'eye_y_mm', 'dx_mm', 'dy_mm', 'lead_ms']

    def __init__(self):
        self._lock = threading.Lock()
        self._f = None
        self._buf = []
        self._t0 = 0.0
        self._t_flush = 0.0
        self._atexit_set = False
        self.path = None

    @property
    def on(self):
        return self._f is not None

    def start(self):
        if self._f is not None:
            return
        try:
            d = C.HUD_JITTER_CSV_DIR or vc_paths.temp_dir()
            self.path = os.path.join(d, time.strftime('hud_jitter_%Y%m%d_%H%M%S.csv'))
            f = open(self.path, 'w')
            f.write(','.join(self.COLUMNS) + '\n')
            with self._lock:
                self._buf = []
                self._t0 = time.time()
                self._t_flush = self._t0
                self._f = f
            if not self._atexit_set:
                self._atexit_set = True
                atexit.register(self.stop)     # (0.1.75) import したときではなく、記録を始めるときに登録する
            print(T('log.hud.hud.09', path=self.path))
        except Exception as e:
            self._f = None
            print(T('log.hud.huderror.01', exc=type(e).__name__, e=e))

    def stop(self):
        with self._lock:
            f, self._f = self._f, None
            buf, self._buf = self._buf, []
        if f is None:
            return
        try:
            f.write(''.join(buf))
            f.close()
            print(T('log.hud.hud.10', path=self.path))
        except Exception as e:
            print(T('log.hud.huderror.02', exc=type(e).__name__, e=e))

    def row(self, event, **kw):
        """1行ためる。kw の名前は COLUMNS の名前 (無いものは空欄)。数値は小数3桁。"""
        if self._f is None:
            return
        now = time.time()
        kw['t_ms'] = (now - self._t0) * 1000.0
        kw['clock'] = time.strftime('%H:%M:%S', time.localtime(now)) + '.{:03d}'.format(int((now % 1.0) * 1000.0))
        kw['event'] = event
        if 'vsync' not in kw:
            kw['vsync'] = _hud_vsync_count()
        cells = []
        for c in self.COLUMNS:
            v = kw.get(c)
            if v is None:
                cells.append('')
            elif isinstance(v, float):
                cells.append('{:.3f}'.format(v))
            else:
                cells.append(str(v))
        line = ','.join(cells) + '\n'
        with self._lock:
            if self._f is None:
                return
            self._buf.append(line)
            if now - self._t_flush < float(C.HUD_JITTER_CSV_FLUSH_SEC):
                return
            self._t_flush = now
            buf, self._buf = self._buf, []
            try:
                self._f.write(''.join(buf))
            except Exception as e:
                print(T('log.hud.huderror.03', exc=type(e).__name__, e=e))


HUD_JITTER_CSV = _HudJitterCsv()


def hud_toggle_jitter_csv():
    """調査用 CSV の記録を始める / 止める (コンソールの J キー。JIT1)。"""
    if HUD_JITTER_CSV.on:
        HUD_JITTER_CSV.stop()
    else:
        HUD_JITTER_CSV.start()


def _hud_display_timing():
    """(1フレームの秒数, vsync から光るまでの秒数)。1回だけ SteamVR に聞いて覚える。"""
    try:
        return _hud_display_timing.cache
    except AttributeError:
        pass
    vrsys = _hud_vrsystem()

    def prop(p, default):
        try:
            r = vrsys.getFloatTrackedDeviceProperty(openvr.k_unTrackedDeviceIndex_Hmd, p)
            v = r[0] if isinstance(r, tuple) else r          # 旧版は (値, エラー) を返す
            v = float(v)
            return v if v > 0 else default
        except Exception:
            return default
    hz = prop(openvr.Prop_DisplayFrequency_Float, 90.0)
    photons = prop(openvr.Prop_SecondsFromVsyncToPhotons_Float, 0.011)
    _hud_display_timing.cache = (1.0 / max(30.0, hz), min(0.05, photons))
    return _hud_display_timing.cache


def hud_auto_predict_sec():
    """
    「今描いた HUD が実際に目に見える瞬間」までの秒数。その瞬間の頭の位置で描けば、頭を振っても HUD が遅れて見えにくい。
    = (次の vsync まで) + (vsync から光るまで) + HUD_DEPTH_PREDICT_EXTRA_SEC
    """
    frame, photons = _hud_display_timing()
    since = 0.0
    try:
        r = _hud_vrsystem().getTimeSinceLastVsync()
        if isinstance(r, tuple) and r[0]:
            since = float(r[1])
    except Exception:
        pass
    to_vsync = frame - (since % frame)
    return max(0.0, min(0.1, to_vsync + photons + float(C.HUD_DEPTH_PREDICT_EXTRA_SEC)))


def _hud_fine_timer():
    """Windows の sleep を 1ms 単位にする (既定だと最大 15ms ずれ、描くタイミングがばらつく)。"""
    try:
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass


def _hud_raise_thread_priority():
    """今のスレッドの優先度を上げ (Windows: THREAD_PRIORITY_HIGHEST)、Python のスレッド切り替えを 1ms ごとにする。"""
    import sys
    try:
        if sys.getswitchinterval() > 0.001:
            sys.setswitchinterval(0.001)
    except Exception:
        pass
    if os.name != 'nt':
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.SetThreadPriority(k32.GetCurrentThread(), 2)
        print(T('log.hud.hud.11'))
    except Exception as e:
        print(T('log.hud.hudwarning.01', exc=type(e).__name__, e=e))


def _hud_wait_next_frame():
    """次の vsync の少し後まで待つ。画面の更新1回につき HUD を1回描くため。分からなければ HUD_MAX_FPS で待つ。"""
    try:
        frame, _ = _hud_display_timing()
        r = _hud_vrsystem().getTimeSinceLastVsync()
        if isinstance(r, tuple) and r[0]:
            since = float(r[1]) % frame
            wait = frame - since + float(C.HUD_RENDER_AFTER_VSYNC_SEC)
            if wait > frame:
                wait -= frame
            time.sleep(max(0.0005, wait))
            return
    except Exception:
        pass
    time.sleep(1.0 / max(10.0, float(C.HUD_MAX_FPS)))


def _hud_pose_from_matrix(m):
    pos = (m[0][3], m[1][3], m[2][3])
    rot = tuple(tuple(m[i][j] for j in range(3)) for i in range(3))
    return pos, rot


def _hud_m34(m):
    """HmdMatrix34_t → ((r00..r22), (tx, ty, tz)) の Python の値。"""
    return (tuple(tuple(float(m[i][j]) for j in range(3)) for i in range(3)),
            (float(m[0][3]), float(m[1][3]), float(m[2][3])))


def _hud_apply_inv(tf, pos, rot):
    """剛体変換 tf = (R, t) の逆を、姿勢 (pos, rot) に掛ける: R^T (pos - t), R^T rot。"""
    R, tr = tf
    d = [pos[i] - tr[i] for i in range(3)]
    p2 = tuple(sum(R[k][i] * d[k] for k in range(3)) for i in range(3))
    r2 = tuple(tuple(sum(R[k][i] * rot[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    return p2, r2


def _hud_apply(tf, pos, rot):
    """剛体変換 tf = (R, t) を姿勢 (pos, rot) に掛ける: R pos + t, R rot。"""
    R, tr = tf
    p2 = tuple(sum(R[i][k] * pos[k] for k in range(3)) + tr[i] for i in range(3))
    r2 = tuple(tuple(sum(R[i][k] * rot[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    return p2, r2


class _HudPoseReader(object):
    """
    頭の位置を読む。HUD_POSE_SOURCE = 'game' なら、ゲーム (シーンアプリ) が今描いている画面の頭の位置
    (IVRCompositor::GetLastPoseForTrackedDeviceIndex の描画用の姿勢) を使う。
    ゲームの FPS が低いと、景色は「ゲームが描いたときの頭の位置」で見え、SteamVR / Virtual Desktop は向きしか補正しない。
    HUD もそれと同じ頭の位置で描けば、景色 (コックピット) と HUD がずれない。
    取れない・0.25 秒以上変わらない (ゲームが止まっている) ときは予測した位置を使う。
    """
    MAX_DIFF_M = 0.5         # 予測した位置とこれ以上離れていたら、変換がおかしいとみなす
    BAD_FRAMES = 30          # その状態がゲームのフレームでこれだけ続いたら予測に切り替える
    XFORM_REFRESH_SEC = 0.0  # 座標の変換を取り直す間隔。0 = 毎回 (プレイスペースムーバーなどで動き続けるため)

    def __init__(self):
        self.comp = None
        self.comp_failed = False
        self._xf = None
        self._xf_time = -1e9
        self._bad_reported = False
        self._bad = 0
        self.frames = 0
        self.last_key = None
        self.last_change = 0.0
        self.source = None        # 実際に使っている方 ('game' / 'predict')

    def _game(self):
        if self.comp_failed:
            return None
        try:
            if self.comp is None:
                self.comp = openvr.VRCompositor()
            r = self.comp.getLastPoseForTrackedDeviceIndex(openvr.k_unTrackedDeviceIndex_Hmd)
            if len(r) == 3:
                result, pose = r[0], r[1]          # 同梱の旧版 (1.0.0701): (結果, 描画用の姿勢, ゲーム用の姿勢)
            else:
                result, pose = 0, r[0]             # 新しい版 (2.x): (描画用の姿勢, ゲーム用の姿勢)。失敗は例外
            if result != 0 or not pose.bPoseIsValid:
                return None
            pos, rot = _hud_pose_from_matrix(pose.mDeviceToAbsoluteTracking.m)
            out = self._to_seated(pos, rot)
            self._fails = 0
            return out
        except Exception as e:
            self._fails = getattr(self, '_fails', 0) + 1
            self._xf = None
            if self._fails >= 5:          # 続けて失敗するなら、あきらめて予測だけを使う
                self.comp_failed = True
                print(T('log.hud.hudwarning.02', exc=type(e).__name__, e=e))
            return None

    def _to_seated(self, pos, rot):
        """
        ゲームの姿勢は、ゲームが使う座標 (VRChat なら立って使う座標 = 床が基準) で返ってくる。
        HUD は座って使う座標 (着座位置が基準) なので変換する。
        """
        now = time.time()
        if self._xf is None or now - self._xf_time > self.XFORM_REFRESH_SEC:
            self._xf_time = now
            vrsys = _hud_vrsystem()
            space = int(self.comp.getTrackingSpace())
            seated = _hud_m34(vrsys.getSeatedZeroPoseToStandingAbsoluteTrackingPose().m)   # 着座 → 立ち
            raw = None
            if space == int(openvr.TrackingUniverseRawAndUncalibrated):
                raw = _hud_m34(vrsys.getRawZeroPoseToStandingAbsoluteTrackingPose().m)      # 生 → 立ち
            self._xf = (space, seated, raw)
        space, seated, raw = self._xf
        if space == int(openvr.TrackingUniverseSeated):
            return pos, rot
        if raw is not None:
            pos, rot = _hud_apply(raw, pos, rot)          # 生 → 立ち
        return _hud_apply_inv(seated, pos, rot)          # 立ち → 着座

    def read(self, predict_sec):
        """
        'game' のときは、取れる限りゲームの姿勢を使い続ける (予測との行き来は、そのたびに HUD が跳ぶので避ける)。
        ゲームが止まっていても (読み込み中など)、画面もその姿勢のまま止まっているので、同じ姿勢で描くのが正しい。
        予測に切り替えるのは、姿勢が取れない・HUD_GAME_POSE_STALE_SEC 以上変わらない (ゲームがない)・
        座標の変換が明らかにおかしい状態が続いたとき だけ。
        """
        if str(C.HUD_POSE_SOURCE) in ('game', 'hybrid'):
            g = self._game()
            now = time.time()
            if g is not None:
                key = g[0] + g[1][0]
                if key != self.last_key:
                    self.last_key = key
                    self.last_change = now
                    self.frames += 1          # 気づいたゲームのフレームの数 (統計用)
                    # 念のため: 予測した位置と大きく離れた状態が続くなら (座標の変換がおかしい) 使わない
                    #   (新しいフレームのときだけ確かめる。一瞬の食い違いでは切り替えない)
                    try:
                        p = _read_head_pose(predict_sec)
                        diff = math.sqrt(sum((g[0][i] - p[0][i]) ** 2 for i in range(3))) if p else 0.0
                    except Exception:
                        diff = 0.0
                    self._bad = self._bad + 1 if diff > self.MAX_DIFF_M else 0
                    if self._bad == self.BAD_FRAMES and not self._bad_reported:
                        self._bad_reported = True
                        print(T('log.hud.hudwarning.03', diff=diff))
                if self._bad < self.BAD_FRAMES and now - self.last_change < float(C.HUD_GAME_POSE_STALE_SEC):
                    self._report('game')
                    return g
        self._report('display' if str(C.HUD_POSE_SOURCE) == 'display' else 'predict')
        return _read_head_pose(predict_sec)

    def _report(self, src):
        if src != self.source:
            self.source = src
            print(T('log.hud.hud.12', v1={
                'game': T('log.w.hud.19'),
                'display': T('log.w.hud.20'),
            }.get(src, T('log.w.hud.18'))))


_HUD_POSE = _HudPoseReader()


def hud_adjust_predict_extra(delta):
    """
    HUD_DEPTH_PREDICT_EXTRA_SEC を実行中に変える (コンソールの [ / ] キーで 2ms ずつ、\\ キーで 0 に戻す)。
    SteamVR が HUD の絵を読む時刻が想定とずれていると、頭を動かしたとき仮想 far の位置合わせが
    vsync ごとに段差になって見える。そのときは、揺れが一番小さくなる値を探して [CONFIG] に書く。
    """
    if delta is None:
        C.HUD_DEPTH_PREDICT_EXTRA_SEC = 0.0
    else:
        C.HUD_DEPTH_PREDICT_EXTRA_SEC = round(float(C.HUD_DEPTH_PREDICT_EXTRA_SEC) + delta, 4)
    try:
        frame, _ = _hud_display_timing()
        fr = T('log.w.one_frame').format(frame * 1000.0)
    except Exception:
        fr = ""
    print(T('log.hud.hud.13', hud_depth_predict_extra_sec=C.HUD_DEPTH_PREDICT_EXTRA_SEC, fr=fr))
    if C.HUD_DISPLAY_CONTINUOUS and str(C.HUD_POSE_SOURCE) == 'display':
        try:
            frame, photons = _hud_display_timing()
            base = float(C.HUD_DISPLAY_PREDICT_SEC) if C.HUD_DISPLAY_PREDICT_SEC is not None else 0.5 * frame + photons
            print(T('log.hud.hud.14', v1=1000.0 * max(0.0, base + C.HUD_DEPTH_PREDICT_EXTRA_SEC)))
        except Exception:
            pass


def hud_tracking_diagnose(seconds=3.0):
    """
    頭の姿勢がどう届いているかを測ってコンソールに出す (コンソールの D キー。別スレッドで動く)。
      ・ドライバーから新しい姿勢が届く回数 [回/秒] (先読みなしで読んだ値が変わった回数)
      ・ドライバーが送ってくる速度の大きさ (0 なら先読みが効かない)
      ・先読み 50ms と 0ms の位置の差 (頭を動かしているのに 0 なら先読みが効いていない)
    測っている間は、頭をゆっくり左右に動かし続けること。
    """
    def run():
        try:
            vrsys = _hud_vrsystem()

            def pose(pred):
                try:
                    ps = vrsys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseSeated, pred, 1)
                except TypeError:
                    ps = (openvr.TrackedDevicePose_t * 1)()
                    vrsys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseSeated, pred, ps)
                return ps[0]
            print(T('log.hud.misc.01', seconds=seconds))
            t0 = time.time()
            last = None
            changes = 0
            reads = 0
            vel_sum = 0.0
            diff_sum = 0.0
            moving = 0.0
            while time.time() - t0 < seconds:
                p0 = pose(0.0)
                p50 = pose(0.05)
                m0 = p0.mDeviceToAbsoluteTracking.m
                pos0 = (m0[0][3], m0[1][3], m0[2][3])
                m5 = p50.mDeviceToAbsoluteTracking.m
                pos5 = (m5[0][3], m5[1][3], m5[2][3])
                v = p0.vVelocity.v
                vel = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
                reads += 1
                if last is not None and pos0 != last:
                    changes += 1
                    moving += math.sqrt(sum((pos0[i] - last[i]) ** 2 for i in range(3)))
                last = pos0
                vel_sum += vel
                diff_sum += math.sqrt(sum((pos5[i] - pos0[i]) ** 2 for i in range(3)))
                time.sleep(0.0005)
            dt = time.time() - t0
            n = max(1, reads)
            print(T('log.hud.misc.02', v1=changes / dt, v2=reads / dt, moving=moving))
            print(T('log.hud.misc.03', v1=vel_sum / n, v2=1000.0 * diff_sum / n))
            if moving > 0.01 and diff_sum / n < 0.0005:
                print(T('log.hud.misc.04'))
        except Exception as e:
            print(T('log.hud.misc.05', exc=type(e).__name__, e=e))
    th = threading.Thread(target=run, name='hud_diag')
    th.daemon = True
    th.start()


def _read_head_pose(predict_sec=0.0):
    """
    頭(HMD)の 位置 (x, y, z) [m] と 向き (3x3 行列) をシート座標で返す。取れなければ None。
    predict_sec = None なら hud_auto_predict_sec() で先読みする。
    """
    vrsys = _hud_vrsystem()
    if predict_sec is None:
        predict_sec = hud_auto_predict_sec()
    try:
        poses = vrsys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseSeated, predict_sec, 1)    # 同梱の旧版 (1.0.0701)
    except TypeError:
        poses = (openvr.TrackedDevicePose_t * 1)()                                                       # 新しい版 (2.x)
        vrsys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseSeated, predict_sec, poses)
    pose = poses[0]
    if not pose.bPoseIsValid:
        return None
    m = pose.mDeviceToAbsoluteTracking.m
    pos = (m[0][3], m[1][3], m[2][3])
    rot = tuple(tuple(m[i][j] for j in range(3)) for i in range(3))
    return pos, rot


def _read_eye_offsets():
    """頭の中心から 左目・右目 までのずれ (頭の座標, [m])。"""
    vrsys = _hud_vrsystem()
    out = []
    for eye in (openvr.Eye_Left, openvr.Eye_Right):
        m = vrsys.getEyeToHeadTransform(eye).m
        out.append((m[0][3], m[1][3], m[2][3]))
    return out


class HudDepth(object):
    """
    奥行き(視差)専用の計算。描画も OpenVR の表示も知らない。板(オーバーレイ)は動かさず、
    「板の上で HUD の絵をどれだけ拡大し、どこへずらして描くか」= 写し方 (s, ox, oy) を目ごとに返す。
        板の上の点 c (シート座標 x, y [m])  →  s * c + (ox, oy)  に描く

    考え方 (光学照準器 / SACC の HUD と同じ。SACC は HUD の記号を本当に遠くに置き、
            ガラス面のステンシルで切り抜いている。ここでは同じ見え方を、目ごとの描き直しで作る):
      ・HUD の絵は、基準の目 E0 から見て板とぴったり重なる「虚像」として、板より distance 奥にある。
      ・目 E (左目・右目それぞれ) と虚像を結ぶ線が板を通る点に描く。左右の目で描く位置が違うので
        両目の寄り具合も虚像の距離に合い、本当に遠くに見える (HUD_STEREO)。
      ・keep_size=True : 虚像は頭から前後に一定の距離を保つ → 近づいても離れても見た目の大きさは一定。
                          左右上下は空間に固定なので、頭を動かすと視差が出る。
        keep_size=False: 虚像は空間に固定 (普通の物体と同じ)。
      ・E0 は「HUD の基準点 (HUD_PLATE_POS) + HUD_DEPTH_EYE_OFFSET」で固定 (両目の真ん中)。
      ・目が板を越えたら、clamp_near=False なら前の絵のまま止める。True なら最小距離に押さえる。
    """
    NEAR_LIMIT = 0.05       # 目と板の距離がこれ未満なら「板を越えた」とみなす [m]
    CLAMP_DIST = 0.15       # clamp_near=True のときに押さえる最小距離 [m]
    DEFAULT_IPD = 0.063
    EYE_REFRESH_SEC = 2.0   # 目の間隔 (IPD) を取り直す間隔

    def __init__(self, enabled, distance_m, keep_size, eye_offset, clamp_near=False, predict_sec=0.0,
                 head_getter=None, eye_getter=None, ipd=None):
        self.enabled = bool(enabled)
        self.distance = max(0.0, float(distance_m))
        self.keep_size = bool(keep_size)
        self.eye_offset = tuple(float(v) for v in eye_offset)
        self.clamp_near = bool(clamp_near)
        self.predict = None if predict_sec is None else float(predict_sec)   # None = 自動
        self._get = head_getter or (lambda: _HUD_POSE.read(self.predict))
        self._get_eyes = eye_getter or _read_eye_offsets
        self.ipd = ipd
        self.head = None
        self.rot = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        self.eye_local = [(-self.DEFAULT_IPD / 2.0, 0.0, 0.0), (self.DEFAULT_IPD / 2.0, 0.0, 0.0)]
        self._eye_time = -1e9
        self._fails = 0
        self._dead = False

    def is_active(self):
        return self.enabled and not self._dead

    def set_distance(self, meters):
        self.distance = max(0.0, float(meters))

    def update(self):
        """頭の位置・向きを読む。5回続けて失敗したら奥行き表示を止める (HUD 自体は表示を続ける)。"""
        if not self.is_active():
            return
        try:
            p = self._get()
            self._fails = 0
        except Exception as e:
            p = None
            self._fails += 1
            if self._fails == 5:
                print(T('log.hud.hudwarning.04', exc=type(e).__name__, e=e))
                self._dead = True
        if p is None:
            return
        if len(p) == 2:
            pos, rot = p
        else:
            pos, rot = p, None                           # 位置だけ (テスト用)
        if all(v == v and abs(v) < 1e6 for v in pos):
            self.head = (float(pos[0]), float(pos[1]), float(pos[2]))
            if rot is not None:
                self.rot = rot
        self._refresh_eyes()

    def _refresh_eyes(self):
        now = time.time()
        if now - self._eye_time < self.EYE_REFRESH_SEC:
            return
        self._eye_time = now
        if self.ipd is not None:
            h = float(self.ipd) / 2.0
            self.eye_local = [(-h, 0.0, 0.0), (h, 0.0, 0.0)]
            return
        try:
            eyes = self._get_eyes()
            if eyes and 0.04 < abs(eyes[1][0] - eyes[0][0]) < 0.09:
                self.eye_local = [tuple(float(v) for v in e) for e in eyes]
        except Exception:
            pass

    def eye_positions(self, stereo):
        """目の位置 (シート座標)。stereo=True なら [左目, 右目]、False なら [頭の中心]。"""
        if self.head is None:
            return None
        return self.eyes_from(self.head, self.rot, stereo)

    def eyes_from(self, head, rot, stereo):
        """頭の位置・向きから目の位置を出す (eye_positions と同じ計算を、好きな姿勢で)。"""
        if not stereo:
            return [tuple(head)]
        R, h = rot, head
        out = []
        for e in self.eye_local:
            out.append(tuple(h[i] + R[i][0] * e[0] + R[i][1] * e[1] + R[i][2] * e[2] for i in range(3)))
        return out

    def ipd_now(self):
        e = self.eye_local
        return math.sqrt(sum((e[1][i] - e[0][i]) ** 2 for i in range(3)))

    def offset_from(self, ref_point):
        """今の頭の位置を、HUD の基準点からの (右, 上, 手前) [m] で返す (HUD_DEPTH_EYE_OFFSET に書く値)。"""
        if self.head is None:
            return None
        return tuple(self.head[i] - ref_point[i] for i in range(3))

    def mapping(self, ref_point, eye):
        """
        目 eye から見た写し方 (s, ox, oy) を返す。None = 目が板を越えたので前の絵のまま。
        ref_point = HUD の基準点 (x, y, z) [m]。板の面は z = ref_point[2]。
        """
        rx, ry, pz = ref_point
        e0x, e0y = rx + self.eye_offset[0], ry + self.eye_offset[1]
        ez0 = max(self.eye_offset[2], self.NEAR_LIMIT)          # 基準の目から板まで
        ex, ey, ez_abs = eye
        ez = ez_abs - pz                                         # この目から板まで
        if ez < self.NEAR_LIMIT:
            if not self.clamp_near:
                return None
            ez = self.CLAMP_DIST
        big_d = ez0 + self.distance                              # 基準の目から虚像まで
        to_virtual = big_d if self.keep_size else ez + self.distance   # この目から虚像までの前後の距離
        f = ez / to_virtual                                      # 虚像 → 板 への縮め方
        s = f * big_d / ez0
        ox = ex * (1.0 - f) + f * e0x - s * e0x
        oy = ey * (1.0 - f) + f * e0y - s * e0y
        return (s, ox, oy)


class HudNoticeBoard(object):
    """
    システム通知インジゲータ専用 (描画を知らない)。段(row)ごとに
      ・どの信号 ('vbtn:22' など) が押されたら出すか ('on')
      ・消えるまでの残り時間 ('hold_sec')
      ・どんな状況で色を変えるか ('color_rules')
    を持ち、update() で「どの段が・何色で出ているか」を返す。信号は set_signals() で外から渡す。
    """

    def __init__(self, rows):
        self.rows = rows
        self._sig = {}
        n = len(rows)
        self._active = [False] * n
        self._until = [0.0] * n
        self._color = [None] * n

    def set_signals(self, mapping):
        for k, v in mapping.items():
            self._sig[k] = bool(v)

    def is_any(self, names):
        for n in names:
            if self._sig.get(n, False):
                return True
        return False

    def _resolve_color(self, row):
        if not row['uses_color']:
            return None
        for rule in row['color_rules']:
            if self.is_any(rule['when']):
                return rule['color']
        return row['color']

    def update(self, now):
        key = []
        for i, row in enumerate(self.rows):
            if self.is_any(row['on']):
                self._active[i] = True
                self._until[i] = now + row['hold_sec']
                self._color[i] = self._resolve_color(row)
            elif self._active[i] and now >= self._until[i]:
                self._active[i] = False
            key.append((self._active[i], self._color[i] if self._active[i] else None))
        return tuple(key)


class _HudLayer(object):
    """板の中の1つの部品(層)。絵と位置を覚えておき、変わったところだけ書き直す。"""

    def __init__(self, kind, size, base, index=None, static_img=None):
        self.kind = kind                 # 'indicator' / 'text' / 'row' / 'log'
        self.size = size
        self.base = base                 # 板の中での基準位置 (視差のずれを足す前)
        self.index = index
        self.static_img = static_img
        self.img = None
        self.rect = None                 # 今、板に描いている範囲
        self.state = None


class HudGLContext(object):
    """
    HUD 用の OpenGL 環境 (見えない glfw ウィンドウ1つ)。オーバーレイを何枚作っても共有する。
    使う側は acquire() で受け取り、終わったら release()。最後の release で片付ける。
    """
    _shared = None

    def __init__(self):
        import ctypes
        import glfw
        from OpenGL import GL
        self.ct, self.glfw, self.GL = ctypes, glfw, GL
        self.users = 0
        if not glfw.init():
            raise RuntimeError("glfw.init() failed")
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        self.win = glfw.create_window(64, 64, "hud_gl", None, None)
        if not self.win:
            glfw.terminate()
            raise RuntimeError("could not create GL context")
        glfw.make_context_current(self.win)

    @classmethod
    def acquire(cls):
        if cls._shared is None:
            cls._shared = HudGLContext()
        cls._shared.users += 1
        return cls._shared

    def make_current(self):
        self.glfw.make_context_current(self.win)

    def release(self):
        self.users -= 1
        if self.users <= 0 and HudGLContext._shared is self:
            HudGLContext._shared = None
            try:
                self.glfw.destroy_window(self.win)
                self.glfw.terminate()
            except Exception:
                pass


class HudGfx(object):
    """
    描画の裏方 (バックエンド) の決まりごと。HudPlateOverlay は GPU をこのメソッドだけで使う
    (OpenGL の関数を直接呼ばない)。D3D11 などを足すときは、これを継承したクラスを作り、
    HUD_GFX_BACKEND で選べるようにする (_hud_make_gfx)。

    座標の約束 (バックエンドによらない):
      - 画像 (PIL, RGBA, 上が先頭の行) をそのまま upload に渡す。上下の並べ替えはバックエンドの仕事。
      - 出力への描画座標は「板の px」(左上が原点、右+、下+、0..coord_w / 0..coord_h)。
      - 切り抜き (clip) は「その目の出力テクスチャの px」(左上原点) の (x0, y0, x1, y1)。
      - 出力テクスチャは目の数だけ横に並ぶ (左目 = 左半分)。set_eye(i) で描く目を選ぶ。
    テクスチャ・出力・フェンスは中身の分からない値 (ハンドル) として扱う。
    """
    name = 'base'
    texture_type = None            # openvr.TextureType_xxx (SteamVR に渡すときの種類)

    def make_current(self):
        """描くスレッドで使えるようにする (スレッドを移るとき)。"""

    def detach(self):
        """このスレッドから外す (別のスレッドに渡す前)。"""

    def close(self):
        raise NotImplementedError

    def new_texture(self, w, h, mipmap=False, lod_bias=None):
        """空の RGBA テクスチャ。mipmap=True なら縮小用の段 (HUD_MIPMAP_MAX_LEVEL まで)。lod_bias = 段を粗い側へ寄せる量。"""
        raise NotImplementedError

    def set_mipmap(self, tex, on):
        raise NotImplementedError

    def upload(self, tex, img, px, py, tex_h):
        """テクスチャ (高さ tex_h) の (px, py) [左上] に PIL 画像 img を書き込む。"""
        raise NotImplementedError

    def gen_mipmap(self, tex):
        raise NotImplementedError

    def delete_texture(self, tex):
        raise NotImplementedError

    def new_output(self, w, h):
        """描き込み先 (出力テクスチャ)。作れなければ例外。"""
        raise NotImplementedError

    def output_texture(self, out):
        """出力の、SteamVR に渡すテクスチャのハンドル (Texture_t.handle にする値)。"""
        raise NotImplementedError

    def delete_output(self, out):
        raise NotImplementedError

    def begin_output(self, out, coord_w, coord_h, pix_w, pix_h, n_eyes):
        """out に描き始める (透明で消す)。coord = 板の px の広さ、pix = 1つの目の出力の px。"""
        raise NotImplementedError

    def set_eye(self, i):
        raise NotImplementedError

    def draw_textured(self, tex, x0, y0, x1, y1, clip=None, blend=False):
        """tex 全体を板の px の四角 (x0, y0)-(x1, y1) に描く (混ぜずに上書き)。clip = 目の出力 px の切り抜き。
        (0.1.61) blend=True なら tex の不透明度で今の中身の上に重ねる (パネルにスティックの点 ◎ を重ねるため)。"""
        raise NotImplementedError

    def fill_rect(self, color, x0, y0, x1, y1):
        """color (0..255 の RGBA) で板の px の四角を塗る。"""
        raise NotImplementedError

    def end_output(self, out):
        """描き終わり (出力のミップマップもここで作る)。"""
        raise NotImplementedError

    def fence(self):
        """ここまでの GPU の仕事の後ろに目印を置き、GPU に送る。使えなければ None。"""
        return None

    def fence_done(self, token):
        """目印まで GPU が終わったか (待たない)。失敗も True (待ち続けないため)。"""
        return True

    def fence_delete(self, token):
        pass

    def finish(self):
        """GPU が全部終わるまで待つ。"""
        raise NotImplementedError

    def drain_errors(self):
        """溜まっているエラーの番号のリスト (SteamVR がこちらの環境で出したものを取り除く)。"""
        return []

    def submit(self, fn_texture, handle, texture_struct):
        """SteamVR の SetOverlayTexture を呼ぶ (ctypes の参照渡しはバックエンドの環境で)。"""
        return fn_texture(handle, openvr.byref(texture_struct))


class HudGfxOpenGL(HudGfx):
    """
    OpenGL (glfw の見えないウィンドウ + 固定機能の glBegin/glEnd)。今の既定。
    SteamVR へは TextureType_OpenGL で渡す。OpenGL の慣習どおりメモリの1行目 = 絵の下端 (FLIP_Y)。
    """
    name = 'opengl'
    FLIP_Y = True               # 表示が上下逆さまなら False にする

    def __init__(self):
        self.ctx = HudGLContext.acquire()
        self.GL = self.ctx.GL
        self.ctx.make_current()
        self.GL.glPixelStorei(self.GL.GL_UNPACK_ALIGNMENT, 1)
        self.texture_type = openvr.TextureType_OpenGL
        self._fence_ok = True
        self._cur = None             # 描いている出力 (fbo, tex, eye_w, eye_h)

    def make_current(self):
        self.ctx.make_current()

    def detach(self):
        self.ctx.glfw.make_context_current(None)

    def close(self):
        if self.ctx is not None:
            self.ctx.release()
            self.ctx = None

    def new_texture(self, w, h, mipmap=False, lod_bias=None):
        GL = self.GL
        tex = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        mipmap = mipmap and int(C.HUD_MIPMAP_MAX_LEVEL) > 0
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER,
                           GL.GL_LINEAR_MIPMAP_LINEAR if mipmap else GL.GL_LINEAR)
        if mipmap:
            # 縮小しすぎてぼやけないよう、使う段の上限を決める
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAX_LEVEL, int(C.HUD_MIPMAP_MAX_LEVEL))
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        if lod_bias is not None:
            try:
                GL.glTexParameterf(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_LOD_BIAS, float(lod_bias))
            except Exception:
                pass
        return tex

    def set_mipmap(self, tex, on):
        GL = self.GL
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER,
                           GL.GL_LINEAR_MIPMAP_LINEAR if on else GL.GL_LINEAR)

    def upload(self, tex, img, px, py, tex_h):
        GL = self.GL
        w, h = img.size
        if self.FLIP_Y:
            img = img.transpose(Image.FLIP_TOP_BOTTOM)
            py = tex_h - (py + h)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexSubImage2D(GL.GL_TEXTURE_2D, 0, int(px), int(py), w, h,
                           GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, img.tobytes())

    def gen_mipmap(self, tex):
        GL = self.GL
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glGenerateMipmap(GL.GL_TEXTURE_2D)

    def delete_texture(self, tex):
        if tex is not None:
            self.GL.glDeleteTextures([tex])

    def new_output(self, w, h):
        GL = self.GL
        tex = self.new_texture(w, h, mipmap=True)
        fbo = GL.glGenFramebuffers(1)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, tex, 0)
        status = GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        if status != GL.GL_FRAMEBUFFER_COMPLETE:
            try:
                GL.glDeleteFramebuffers(1, [fbo])
                GL.glDeleteTextures([tex])
            except Exception:
                pass
            raise RuntimeError("framebuffer status {}".format(status))
        return (fbo, tex)

    def output_texture(self, out):
        return out[1]

    def delete_output(self, out):
        if out is None:
            return
        self.GL.glDeleteFramebuffers(1, [out[0]])
        self.GL.glDeleteTextures([out[1]])

    def begin_output(self, out, coord_w, coord_h, pix_w, pix_h, n_eyes):
        GL = self.GL
        self._cur = (out, pix_w, pix_h)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, out[0])
        GL.glViewport(0, 0, pix_w * n_eyes, pix_h)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glClearColor(0.0, 0.0, 0.0, 0.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glLoadIdentity()
        if self.FLIP_Y:
            GL.glOrtho(0, coord_w, coord_h, 0, -1, 1)     # 上から数える px。メモリの1行目が絵の下 (素材と同じ並び)
        else:
            GL.glOrtho(0, coord_w, 0, coord_h, -1, 1)
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glLoadIdentity()

    def set_eye(self, i):
        _, pw, ph = self._cur
        self._eye = i
        self.GL.glViewport(i * pw, 0, pw, ph)

    def draw_textured(self, tex, x0, y0, x1, y1, clip=None, blend=False):
        GL = self.GL
        _, pw, ph = self._cur
        if blend:                                   # 0.1.61: 不透明度で重ねる (出力の不透明度も足し合わせる)
            GL.glEnable(GL.GL_BLEND)
            try:
                GL.glBlendFuncSeparate(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA, GL.GL_ONE, GL.GL_ONE_MINUS_SRC_ALPHA)
            except Exception:
                GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        if clip is not None:
            cx0, cy0, cx1, cy1 = clip
            if cx1 <= cx0 or cy1 <= cy0:
                return
            gy = (ph - cy1) if self.FLIP_Y else cy0
            GL.glEnable(GL.GL_SCISSOR_TEST)
            GL.glScissor(self._eye * pw + cx0, gy, cx1 - cx0, cy1 - cy0)
        vt, vb = (1.0, 0.0) if self.FLIP_Y else (0.0, 1.0)     # 絵の上端/下端のテクスチャ座標
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE, GL.GL_REPLACE)
        GL.glBegin(GL.GL_QUADS)
        GL.glTexCoord2f(0.0, vt)
        GL.glVertex2f(x0, y0)
        GL.glTexCoord2f(1.0, vt)
        GL.glVertex2f(x1, y0)
        GL.glTexCoord2f(1.0, vb)
        GL.glVertex2f(x1, y1)
        GL.glTexCoord2f(0.0, vb)
        GL.glVertex2f(x0, y1)
        GL.glEnd()
        GL.glDisable(GL.GL_TEXTURE_2D)
        if blend:
            GL.glDisable(GL.GL_BLEND)
        if clip is not None:
            GL.glDisable(GL.GL_SCISSOR_TEST)

    def fill_rect(self, color, x0, y0, x1, y1):
        GL = self.GL
        c = [v / 255.0 for v in color]
        GL.glColor4f(c[0], c[1], c[2], c[3] if len(c) > 3 else 1.0)
        GL.glBegin(GL.GL_QUADS)
        GL.glVertex2f(x0, y0)
        GL.glVertex2f(x1, y0)
        GL.glVertex2f(x1, y1)
        GL.glVertex2f(x0, y1)
        GL.glEnd()
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)

    def end_output(self, out):
        GL = self.GL
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        self._cur = None
        # 出力テクスチャにもミップマップを付ける (SteamVR が縮小して表示するときに荒れにくくする)
        if int(C.HUD_MIPMAP_MAX_LEVEL) > 0:
            self.gen_mipmap(out[1])

    def fence(self):
        if not self._fence_ok:
            return None
        GL = self.GL
        try:
            f = GL.glFenceSync(GL.GL_SYNC_GPU_COMMANDS_COMPLETE, 0)
            GL.glFlush()
            return f or None
        except Exception:
            self._fence_ok = False
            return None

    def fence_done(self, token):
        GL = self.GL
        try:
            r = int(GL.glClientWaitSync(token, 0, 0))
            return r in (GL.GL_ALREADY_SIGNALED, GL.GL_CONDITION_SATISFIED, GL.GL_WAIT_FAILED)
        except Exception:
            return True

    def fence_delete(self, token):
        try:
            self.GL.glDeleteSync(token)
        except Exception:
            pass

    def finish(self):
        self.GL.glFinish()

    def drain_errors(self):
        codes = []
        for _ in range(8):
            try:
                c = self.GL.glGetError()
            except Exception:
                break
            if not c:
                break
            codes.append(int(c))
        return codes

    def submit(self, fn_texture, handle, texture_struct):
        err = fn_texture(handle, self.ctx.ct.byref(texture_struct))
        # 0.1.63 (本人 12-08 実機): SteamVR はテクスチャを受け取るとき、こちらの GL の環境で GL エラー (1281 など) を残すことがある。
        # 残ったままだと、次のこちらの GL 呼び出し (glBindTexture / glBindFramebuffer) の失敗に見えて、描画の 1 回分や
        # 見せ方の切り替え (fakefar → far) が途中で止まり、左右の視差がずれた。パネルの受け渡しのあとは取っていなかった。
        # ここで必ず取り除き、番号は self.submit_errors に貯める (表示は _clear_gl_errors で 1 回だけ)。
        codes = self.drain_errors()
        if codes:
            self.submit_errors = (getattr(self, 'submit_errors', None) or []) + codes
        return err


def _hud_make_gfx():
    """
    HUD_GFX_BACKEND の描画の裏方を作る。今は 'opengl' だけ (D3D11 を足すときはここに分岐を足す)。
    D3D11 を作るときのメモ (他の LLM 向け):
      - 目的: ゲームが GPU を使い切っていても HUD の描画が順番待ちしないよう、GPU の優先度を上げる
        (IDXGIDevice::SetGPUThreadPriority。OpenGL からは使えない)。効くかは実機で統計の「GPU 待ち」を見て確かめる。
      - SteamVR へは Texture_t.eType = TextureType_DirectX, handle = ID3D11Texture2D* (ctypes / comtypes で呼ぶ)。
      - 上下の並び: D3D は左上原点なので upload で反転しない。draw_textured/fill_rect は板の px (左上原点) のまま使える。
      - フェンス: ID3D11Query (D3D11_QUERY_EVENT) を End して Flush、GetData(DONOTFLUSH) で終わったか見る。
      - ミップマップ: GenerateMips (D3D11_RESOURCE_MISC_GENERATE_MIPS + RENDER_TARGET)。切り抜きは RSSetScissorRects。
      - 描く仕組み: 頂点4つの四角 + テクスチャ1枚のシェーダー (混ぜずに上書き) と、単色の四角のシェーダー。
      - 確かめ方: テストキットの g1 (出力 = 素材) / g3 の絵が OpenGL 版と1ピクセルも違わないこと。
    """
    name = str(C.HUD_GFX_BACKEND).lower()
    if name != 'opengl':
        print(T('log.hud.hudwarning.05', hud_gfx_backend=C.HUD_GFX_BACKEND))
    return HudGfxOpenGL()


class HudPlateOverlay(object):
    """
    1枚板のHUD (OpenGL 動的テクスチャ + SteamVR オーバーレイ1枚)。
    描画は2段階:
      1) 素材テクスチャ (tex_src, 板と同じ px): 部品(層)を PIL で合成し、変わった範囲だけ書き込む。
      2) 出力テクスチャ (tex_out, FBO): tex_src を「奥行きの写し方」(拡大・ずらし) で描き直し、
         デバッグ用の縦線を足す。SteamVR に渡すのはこちら。解像度は HUD_TEXTURE_SCALE 倍。
    板(オーバーレイ)の位置は動かさない。視差は 2) の描き直しだけで作る (他のオーバーレイに隠れない)。
    FBO が使えない環境では 1) をそのまま渡す (奥行き・解像度変更・縦線なし)。
    """
    MODES = ('fakefar', 'far', 'plate')     # 見せ方 (F キーはこの順に切り替える)
    PREMULTIPLY_ALPHA = False   # 透明部分の縁が暗い/明るい場合は True を試す

    def __init__(self, debug=False, head_getter=None, eye_getter=None):
        self.vroverlay = None
        self.debug = debug
        self.initialized = False
        self.x, self.y, self.z = (float(v) for v in C.HUD_PLATE_POS)
        self.center = 'eye' if str(C.HUD_CENTER) == 'eye' else 'low'          # 0.1.14: HUD の中心の位置
        self._center_adj = {'low': [float(v) for v in C.HUD_CENTER_LOW_ADJUST_M][:2],
                            'eye': [float(v) for v in C.HUD_CENTER_EYE_ADJUST_M][:2]}
        self._eye_fixed = None          # 0.1.47: H (RECENTER) で決めた基準の目 E0 (シート座標)。None = HUD_DEPTH_EYE_OFFSET のとおり
        self.position_profile = None    # 0.1.56: 位置を保存するプロファイルのパス (None = 全体の users/vc_user.json)
        self.ss = hud_ss()
        self.mpp_base = float(C.HUD_METERS_PER_PIXEL) / self.ss      # 内部の絵の 1px の実寸
        self.mpp = self.mpp_base * float(C.HUD_SCALE)       # 1px の実寸 (拡大縮小込み)
        # オーバーレイは役割ごとに分け、1つのオーバーレイには常に同じテクスチャだけを渡す
        # (途中で大きさの違うテクスチャに替えると、SteamVR が受け取るときに GL エラーになるため)
        self._h_frame = None            # 'plate' の HUD (板の位置。出力テクスチャ)
        self._h_edge = None             # 'far' のとき: 板の位置の縦線だけ (縦線テクスチャ)
        self._h_far = None              # 'far' のとき: 遠くに置く HUD (出力テクスチャ)
        self._h_main = None             # いま出力テクスチャを渡す先 (_h_far か _h_frame)
        self._gl_err_reported = False
        self._tex_edge = None           # 'far' のとき: 板の位置に出す縦線だけのテクスチャ
        self._gfx = None                # 描画の裏方 (HudGfx)。GPU はこれだけを通して使う
        self._tex = None
        self._tex_out = None
        self._fbo = None
        self._visible = True
        self._last_apply_time = 0.0
        self._last_debug_time = 0.0
        self._apply_count = 0
        self._error_count = 0
        self._min_interval = 1.0 / max(10.0, float(C.HUD_MAX_FPS))
        self._values = {}
        self._thread = None
        self._lock = threading.Lock()
        self._pending = None
        self._pending_force = False
        self._sync_frame = None         # 最後に見たゲームのフレーム (HUD_GAME_SYNC)
        self._pend = deque()            # 予約: (渡す時刻, 写し方, 気づいた時刻, 待つ vsync の数)
        self._shown_key = None          # いま画面に出ている (はずの) ゲームのフレームの写し方
        self._shown_dir = None          # 'hybrid': いま画面に出ているゲームのフレームの目の位置 (見える方向に使う)
        self._t_pose = None             # 頭の位置を読んだ時刻 (display)
        self._t_submitted = 0.0
        self._t_finish = 0.0
        self._lat_ema = None            # 頭の位置を読んでから渡し終わるまで (なめらかにした値)
        self._shift_ref = None          # HUD_LATE_SHIFT: 今見えている絵を作った目 (両目の真ん中)
        self._shift_ref_next = None     # 描いたがまだ渡していない絵の目
        self._shift_now = None          # 今ずらしている量 (dx, dy) [m]。None = ずらしていない
        self._shift_t = None            # 最後にずらしを更新した時刻
        self._comp_watch = None         # _HudCompositorWatch (統計を出している間だけ使う)
        self._shift_pend = deque()      # ずらしの基準の待ち行列 (SteamVR へのコピーと vsync を待っている絵)
        self._next_tick = 0.0
        self._game_dt = None            # ゲームの1フレームの時間 (なめらかにした値)
        self._last_detect = None
        self._stats_sec = float(C.HUD_STATS_SEC)
        self._stats_reset(time.time())
        self._mode_req = False          # F キー: 'far' と 'plate' の切り替えの予約 (描画スレッドで行う)
        self._row_img = {}
        self._bar_cache = {}
        self._log_wrap = {}             # ログの通し番号 -> 折り返した (行, 色) のリスト
        self._log_art = {}              # (行, 色) -> にじみ付きの絵
        self._splash_t0 = None          # 起動時の表示を始めた時刻 (最初の描画のとき)。show_splash() で出し直す
        self._map_key = None            # 前回 FBO に描いたときの写し方

        rows = list(C.HUD_NOTICE_ROWS)
        self.rows = hud_normalize_notice_rows(rows)
        self._eye_auto = C.HUD_DEPTH_EYE_OFFSET is None
        self.depth = HudDepth(C.HUD_DEPTH_ENABLED, C.HUD_DEPTH_DISTANCE_M, C.HUD_DEPTH_KEEP_SIZE, self._default_eye_offset(),
                              C.HUD_DEPTH_CLAMP_NEAR, C.HUD_DEPTH_PREDICT_SEC, head_getter, eye_getter, C.HUD_STEREO_IPD_M)
        self.stereo = bool(C.HUD_STEREO) and self.depth.enabled
        mode = str(C.HUD_DEPTH_MODE)
        if mode not in self.MODES:
            print(T('log.hud.hudwarning.06', mode=mode))
            mode = 'fakefar'
        if mode != 'plate' and not (self.depth.enabled and self.depth.distance > 0):
            mode = 'plate'
        self.mode = mode
        self.far = mode != 'plate'          # 'far' と 'fakefar' は同じ仕組み (オーバーレイを置く距離だけが違う)
        self.assets = HudAssets()
        ss = self.ss
        self.layout = HudLayout(self.assets, self.rows, self.mpp_base,
                                size_mult={'indicator': ss, 'notice': ss, 'text': ss, 'log': ss},
                                extra_margin_x=self._stereo_margin_px())
        self.board = HudNoticeBoard(self.rows)
        self.plate_w = self.layout.plate_w
        self.plate_h = self.layout.plate_h
        ts = self._output_scale()
        self.out_w = max(8, int(round(self.plate_w * ts)))
        self.out_h = max(8, int(round(self.plate_h * ts)))
        self._src_dirty = True          # 素材テクスチャが変わった (ミップマップを作り直す)
        self._layers = self._make_layers()
        self._init_overlay()
        if self.initialized:
            self.update_hud_state(force=True)
            if C.HUD_THREADED:
                try:
                    self._start_thread()
                except Exception as e:
                    print(T('log.hud.hudwarning.07', e=e))
                    self._thread = None
                    self._gfx.make_current()

    def _output_scale(self):
        """
        出力テクスチャ / 内部の絵 の倍率。
        自動 (HUD_TEXTURE_SCALE = None) のときは、基準の目から見た板の幅がヘッドセットの画面で何 px になるかを計算し、
        その HUD_TEXTURE_OVERSAMPLE 倍にする。必要以上に大きいと SteamVR が縮小するときに荒れ、小さいとぼやける。
        """
        if C.HUD_TEXTURE_SCALE is not None:
            return _hud_clamp(float(C.HUD_TEXTURE_SCALE) / self.ss, 0.05, 2.0)
        try:
            vrsys = _hud_vrsystem()
            rw = vrsys.getRecommendedRenderTargetSize()[0]
            l, r, tp, bt = vrsys.getProjectionRaw(openvr.Eye_Left)
            px_per_tan = rw / float(abs(r - l))                    # 画面の中心付近で、tan 1 あたりの画素
            ez = max(0.2, self.depth.eye_offset[2])
            need = self.plate_w * self.mpp / ez * px_per_tan * float(C.HUD_TEXTURE_OVERSAMPLE)
            scale = _hud_clamp(need / float(self.plate_w), 0.1, 1.0)
            print(T('log.hud.hudinfo.02', v1=int(px_per_tan), v2=need / float(C.HUD_TEXTURE_OVERSAMPLE), scale=scale))
            return scale
        except Exception as e:
            print(T('log.hud.hudwarning.08', e=e))
            return 1.0 / self.ss

    def _default_eye_offset(self):
        """基準の目の位置 (HUD 基準点から)。HUD_DEPTH_EYE_OFFSET = None ならシート座標の原点。"""
        if C.HUD_DEPTH_EYE_OFFSET is None:
            return (-self.x, -self.y, -self.z)
        return tuple(float(v) for v in C.HUD_DEPTH_EYE_OFFSET)

    def _stereo_margin_px(self):
        """立体視で左右の目の絵が横へずれる量 [px] (窓をこの分だけ横に広げる)。"""
        if not self.stereo:
            return 0
        ipd = C.HUD_STEREO_IPD_M if C.HUD_STEREO_IPD_M else 0.068
        ez0 = max(self.depth.eye_offset[2], 0.05)
        d = max(0.0, float(C.HUD_DEPTH_DISTANCE_M))
        return int(math.ceil(ipd / 2.0 * d / (ez0 + d) / self.mpp))

    def _make_layers(self):
        lay = self.layout
        layers = [_HudLayer('indicator', lay.ind.size, lay.ind.base)]
        for t in lay.texts:
            layers.append(_HudLayer('text', t.size, t.base, static_img=t.img))
        for i, g in enumerate(lay.row_geo):
            layers.append(_HudLayer('row', g.size, g.base, index=i))
        if lay.version is not None:
            layers.append(_HudLayer('text', lay.version.size, lay.version.base, static_img=lay.version.img))
        for i, lg in enumerate(lay.logs):                 # 0 = 普通, 1 = 大きく (どちらか1つだけ出す)
            layers.append(_HudLayer('log', lg.size, lg.base, index=i))
        if lay.splash is not None:
            layers.append(_HudLayer('splash', lay.splash.size, lay.splash.base, static_img=lay.splash.img))
        if getattr(lay, 'bootbar', None) is not None:
            layers.append(_HudLayer('bootbar', lay.bootbar.size, lay.bootbar.base))   # 0.1.62
        return layers

    # ---------------------------------------------------------------- OpenGL / OpenVR の準備
    def _init_fbo(self):
        """出力 (描き込み先) を作る。失敗したら self._fbo = None のまま (素材テクスチャを直接渡す)。"""
        gfx = self._gfx
        try:
            out = gfx.new_output(self.out_w * self._n_eyes(), self.out_h)
            self._outs = [out]
            if C.HUD_OUTPUT_DOUBLE_BUFFER:
                # 2枚目 (同じ大きさ)。交互に描いて渡す
                try:
                    self._outs.append(gfx.new_output(self.out_w * self._n_eyes(), self.out_h))
                except Exception as e2:
                    print(T('log.hud.hudwarning.09', e2=e2))
            self._out_i = 0
            self._fbo = self._outs[0]                       # 「出力がある」印 (中身はバックエンドの値)
            self._tex_out = gfx.output_texture(self._fbo)
        except Exception as e:
            print(T('log.hud.hudwarning.10', exc=type(e).__name__, e=e))
            self._fbo = None
            self._tex_out = None
            self._outs = []
            self.depth.enabled = False
            self.stereo = False      # 出力テクスチャがないので、立体視も 'far' も使えない
            self.far = False
            self.mode = 'plate'
            try:      # 素材テクスチャを直接渡すので、ミップマップなしの設定に戻す
                gfx.set_mipmap(self._tex, False)
            except Exception:
                pass

    def _init_overlay(self):
        try:
            self._gfx = _hud_make_gfx()
            # 縮小したときのやわらかさ (ミップマップの段を少し粗い側へ寄せる)
            self._tex = self._gfx.new_texture(self.plate_w, self.plate_h, mipmap=True,
                                              lod_bias=max(0.0, float(C.HUD_SOFTNESS)))
            # 中身が未初期化のままにならないよう、まず全面を透明で埋める
            self._upload_region(Image.new('RGBA', (self.plate_w, self.plate_h), (0, 0, 0, 0)), 0, 0)
            self._init_fbo()

            self.vroverlay = openvr.IVROverlay()
            self._fn_transform = self.vroverlay.function_table.setOverlayTransformAbsolute
            self._fn_texture = self.vroverlay.function_table.setOverlayTexture
            self._tex_struct = openvr.Texture_t()
            self._tex_struct.handle = int(self._tex_out if self._fbo is not None else self._tex)
            self._tex_struct.eType = self._gfx.texture_type
            self._tex_struct.eColorSpace = openvr.ColorSpace_Auto

            result, h = self.vroverlay.createOverlay(b'steam_vr_joystick_hud_plate', b'HUD plate')
            if result != 0:
                raise RuntimeError("createOverlay(plate) failed with code {}".format(result))
            self._h_frame = h
            self._setup_hud_overlay(h, int(C.HUD_OVERLAY_SORT_ORDER))
            self._place()
            if self.far:
                self._init_far()
                self._h_main = self._h_far
            else:
                self._h_main = self._h_frame
            self._show_for_mode()

            self.initialized = True
            atexit.register(self.close)
            if self.center != 'low' or any(self._center_adj['low']):
                self.set_center(self.center, quiet=True)
            print(T('log.hud.hudinfo.03', plate_w=self.plate_w, plate_h=self.plate_h, v3=self.out_w if self._fbo else self.plate_w, v4=self.out_h if self._fbo else self.plate_h, v5=' x2 stereo' if self.stereo else '', v6=len(self.rows), v7=len(self.layout.texts), v8='{:.2f}m {}'.format(self.depth.distance, self.mode if self.far else
                                    ('plate keep-size' if self.depth.keep_size else 'plate'))
                if self.depth.is_active() else 'off'))
            # (0.9.0) コンソールのキーを使わない設定 (debug.keys が false) のときは、F キーの案内を出さない
            keys_on = bool(load_user_settings(None).get('debug.keys', C.DEBUG_KEYS_ENABLED))
            print(T('log.hud.hudinfo.05', mode=self._mode_text()) + (T('log.w.hud.fkey') if keys_on else ''))
        except Exception as e:
            print(T('log.hud.huderror.04', exc=type(e).__name__, e=e))
            self.close()
            self.initialized = False

    def plate_center(self):
        """板(窓)の中心の位置 [m]。"""
        wc = self.layout.window_center
        return (self.x + wc[0] * self.mpp, self.y - wc[1] * self.mpp, self.z)

    def get_mode(self):
        """今の見せ方 ('fakefar' / 'far' / 'plate')。"""
        return self.mode

    def set_mode(self, mode):
        """
        見せ方を切り替える ('fakefar' / 'far' / 'plate')。実際の切り替えは次の描画のとき (描画スレッドで行う)。
        後でコントローラーの設定画面などから呼ぶ想定。切り替えられないときは False を返す。
        """
        if mode not in self.MODES:
            print(T('log.hud.hud.15', mode=mode, v2=' / '.join(self.MODES)))
            return False
        if not self.initialized:
            return False
        if mode != 'plate' and (self._fbo is None or not self.depth.enabled or self.depth.distance <= 0):
            print(T('log.hud.hud.16', mode=mode))
            return False
        self._mode_req = mode
        if self._thread is None:
            self.update_hud_state(force=True)
        return True

    def cycle_mode(self):
        """次の見せ方へ (fakefar → far → plate → fakefar ...)。コンソールの F キー。"""
        i = self.MODES.index(self.mode) if self.mode in self.MODES else -1
        return self.set_mode(self.MODES[(i + 1) % len(self.MODES)])

    def toggle_far(self):
        """(古い名前) cycle_mode と同じ。"""
        return self.cycle_mode()

    def _mode_text(self):
        if self.mode == 'fakefar':
            return T('log.w.hud.mode.fakefar', dist=self._far_dist(), wobble=100.0 * self._far_wobble_ratio())
        if self.mode == 'far':
            return T('log.w.hud.mode.far_clip' if C.HUD_FAR_WINDOW_CLIP else 'log.w.hud.mode.far_noclip',
                     dist=self._far_dist(), wobble=100.0 * self._far_wobble_ratio())
        return T('log.w.hud.mode.plate')

    def _switch_mode(self):
        """
        描画スレッドの中で呼ぶ。'far' と 'fakefar' は同じオーバーレイを置き直すだけ、'plate' とは表示するオーバーレイを
        入れ替えるだけ (どのオーバーレイにも、いつも同じテクスチャを渡す)。
        """
        mode, self._mode_req = self._mode_req, False
        if not mode or mode == self.mode:
            return
        if mode != 'plate' and self._h_far is None:
            self._gfx.drain_errors()   # 0.1.63: 残った GL エラーで _init_far が途中で止まらないように
            self._init_far()           # 0.1.63: 先に用意してから見せ方を変える (途中で失敗したら前の見せ方のまま。視差のずれの元)
        self.mode = mode
        self.far = mode != 'plate'
        if self.far:
            self._place()              # 'far' と 'fakefar' で置く距離が違う
        self._h_main = self._h_far if self.far else self._h_frame
        self._show_for_mode()
        self._map_key = None
        print(T('log.hud.hud.32', mode=self._mode_text()))
        print(T('log.hud.hud.17', v1=self._draw_mode_text()))
        self._next_tick = 0.0

    def _set_sort_order(self, handle, order):
        """
        描画順の番号を設定する。SteamVR は「番号の小さい順」に描き、番号が同じものだけ遠い順に描く。
        なので番号を大きくすれば、遠くに置いた HUD でも他のオーバーレイより上に描かれる。
        """
        try:
            err = self.vroverlay.setOverlaySortOrder(handle, order)
            if err:
                print(T('log.hud.hudwarning.11', order=order, err=err))
            got = self.vroverlay.getOverlaySortOrder(handle)
            got = got[-1] if isinstance(got, tuple) else got
            print(T('log.hud.hudinfo.04', got=got))
        except Exception as e:
            print(T('log.hud.hudwarning.12', exc=type(e).__name__, e=e))

    def _place(self):
        """板 (と 'far' の遠いオーバーレイ) をシート座標の決まった位置に置く。頭の動きでは動かさない。"""
        self._place_one(self._h_frame, self.plate_center(), self.plate_w * self.mpp)
        if self._h_edge is not None:
            self._place_one(self._h_edge, self.plate_center(), self._clip_size()[0])     # 0.1.60: 覗く窓のふち
            self._edge_aspect()
        if self._h_far is not None:
            fc, k = self._far_geom()
            self._place_one(self._h_far, fc, self.plate_w * self.mpp * k)

    def _edge_aspect(self):
        """0.1.60: ふちの線のオーバーレイの高さを覗く窓の高さに合わせる。OpenVR はオーバーレイの高さを「幅 x テクスチャの縦横比」で
        決めるので、横幅だけ変えると縦も伸びていた (ユーザーの報告 2026-12-03)。テクスチャは作り直さず (GL エラー 1281 を避ける)、
        テクセルの縦横比 (SetOverlayTexelAspect) で高さを合わせる。縦の線だけの絵なので、横に引き伸ばしても見た目は変わらない。"""
        wh = getattr(self, '_edge_tex_wh', None)
        if self._h_edge is None or wh is None:
            return
        cw, ch = self._clip_size()
        if cw <= 0 or ch <= 0:
            return
        try:
            self.vroverlay.setOverlayTexelAspect(self._h_edge, float(cw / ch) * float(wh[1]) / float(wh[0]))
        except Exception as e:
            print(T('log.hud.hudwarning.13', e=e))

    def _place_one(self, handle, center, width, tilt_deg=0.0):
        """(0.1.52) tilt_deg = 横の軸まわりの傾き [度]。プラスで上の端が奥 (-Z) へ倒れる (パネル用。HUD は 0 のまま)。"""
        m = openvr.HmdMatrix34_t()
        a = -math.radians(float(tilt_deg or 0.0))
        m.m[0][0] = 1.0
        m.m[1][1] = m.m[2][2] = math.cos(a)
        m.m[1][2] = -math.sin(a)
        m.m[2][1] = math.sin(a)
        m.m[0][3], m.m[1][3], m.m[2][3] = center
        self.vroverlay.setOverlayWidthInMeters(handle, width)
        self._fn_transform(handle, openvr.TrackingUniverseSeated, openvr.byref(m))

    # ---------------------------------------------------------------- 'far' (本当に遠くに置く)
    def _far_dist(self):
        """'far' のオーバーレイを置く距離 (板から奥へ) [m]。HUD の奥行きより遠くはしない。"""
        d = self.depth.distance
        if self.mode == 'fakefar':
            d = min(d, max(0.05, float(C.HUD_FAKEFAR_DIST_M)))
        return d

    def _far_geom(self):
        """
        'far' のオーバーレイの中心 [m] と、板に対する拡大率 k を返す。
        基準の目 E0 から見て、板とぴったり重なる大きさ・位置に、板の _far_dist() 奥へ置く。
        """
        eo = self.depth.eye_offset
        e0 = (self.x + eo[0], self.y + eo[1], self.z + eo[2])
        ez0 = max(eo[2], HudDepth.NEAR_LIMIT)
        dist = self._far_dist()
        k = (ez0 + dist) / ez0
        pc = self.plate_center()
        return (e0[0] + (pc[0] - e0[0]) * k, e0[1] + (pc[1] - e0[1]) * k, self.z - dist), k

    def _far_map(self, eye, eye_dir=None):
        """
        'far' のオーバーレイが HUD の虚像 (板の HUD_DEPTH_DISTANCE_M 奥) より手前にあるとき、
        目 eye から虚像がオーバーレイの上のどこに見えるかを、絵の写し方 (左, 上, 右, 下) [px] で返す。
        オーバーレイが虚像と同じ距離なら (0, 0, W, H) のまま (描き直し不要 = 揺れない)。
        虚像は空間に固定 (前後に動いたときの大きさの補正はしない。20m 先ならほぼ変わらない)。
        eye_dir を渡すと 'hybrid': 見える方向は eye_dir (ゲームの画面の頭の位置) から、描く場所は eye (最新の頭の位置) から。
            O = E + (V - Eg) * t,  t = (E.z - オーバーレイの z) / (Eg.z - 虚像の z)
        """
        W, H = float(self.plate_w), float(self.plate_h)
        dist = self._far_dist()
        if dist >= self.depth.distance - 1e-9 and eye_dir is None:
            return (0.0, 0.0, W, H)
        eo = self.depth.eye_offset
        e0 = (self.x + eo[0], self.y + eo[1], self.z + eo[2])
        ez0 = max(eo[2], HudDepth.NEAR_LIMIT)
        fc, k = self._far_geom()
        big_d = ez0 + self.depth.distance                 # 基準の目 → 虚像
        z_virtual = e0[2] - big_d
        ex, ey, ez = eye
        gx, gy, gz = eye_dir if eye_dir is not None else eye
        if ez - fc[2] < HudDepth.NEAR_LIMIT or gz - z_virtual < HudDepth.NEAR_LIMIT:
            return None
        f = (ez - fc[2]) / (gz - z_virtual)                # 虚像 → オーバーレイ への縮め方
        s = f * big_d / (ez0 + dist)
        ox = ex - f * gx + f * e0[0] - s * e0[0]
        oy = ey - f * gy + f * e0[1] - s * e0[1]
        mppf = self.mpp * k
        dx = ((s - 1.0) * fc[0] + ox) / mppf
        dy = -((s - 1.0) * fc[1] + oy) / mppf
        w2, h2 = W / 2.0, H / 2.0
        return (w2 - s * w2 + dx, h2 - s * h2 + dy, w2 + s * w2 + dx, h2 + s * h2 + dy)

    def _far_wobble_ratio(self):
        """'far' の揺れの大きさ (頭の位置の予測がずれたとき、板の方式を 1.0 とした割合)。"""
        ez0 = max(self.depth.eye_offset[2], HudDepth.NEAR_LIMIT)
        v = ez0 + self.depth.distance
        lo = ez0 + self._far_dist()
        return ((1.0 - lo / v) / lo) / ((1.0 - ez0 / v) / ez0)

    def _setup_hud_overlay(self, h, order):
        """HUD (出力テクスチャ) を受け取るオーバーレイの共通設定。"""
        vo = self.vroverlay
        vo.setOverlayColor(h, 1.0, 1.0, 1.0)
        vo.setOverlayAlpha(h, 1.0)
        if self.stereo:
            # テクスチャの左半分を左目、右半分を右目に表示させる
            vo.setOverlayFlag(h, openvr.VROverlayFlags_SideBySide_Parallel, True)
            if C.HUD_STEREO_TEXEL_ASPECT:
                vo.setOverlayTexelAspect(h, float(C.HUD_STEREO_TEXEL_ASPECT))
        self._set_sort_order(h, order)

    def _show_for_mode(self):
        """今の見せ方で使うオーバーレイだけ表示する。"""
        vo = self.vroverlay
        show = [self._h_far, self._h_edge] if self.far else [self._h_frame]
        for h in (self._h_frame, self._h_edge, self._h_far):
            if h is None:
                continue
            if h in show and self._visible:
                vo.showOverlay(h)
            else:
                vo.hideOverlay(h)

    def _init_far(self):
        """遠いオーバーレイと、板の位置に出す縦線だけのオーバーレイを用意する (1回だけ)。"""
        if self._h_far is not None:
            return
        result, h = self.vroverlay.createOverlay(b'steam_vr_joystick_hud_far', b'HUD far')
        if result != 0:
            raise RuntimeError("createOverlay(far) failed with code {}".format(result))
        self._h_far = h
        self._setup_hud_overlay(h, int(C.HUD_OVERLAY_SORT_ORDER) + 1)
        self._place()
        # 板の位置: デバッグ用の縦線だけ (動かないので1回描けばよい)
        e = int(round(float(C.HUD_WINDOW_EDGE_PX)))
        if e <= 0:
            return
        cw, ch = self._clip_size()
        bw, bh = max(16, int(cw / self.mpp / self.ss)), max(16, int(ch / self.mpp / self.ss))      # 0.1.60: 覗く窓の大きさ
        img = Image.new('RGBA', (bw, bh), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, e - 1, bh - 1], fill=tuple(C.HUD_WINDOW_EDGE_COLOR))
        d.rectangle([bw - e, 0, bw - 1, bh - 1], fill=tuple(C.HUD_WINDOW_EDGE_COLOR))
        if C.HUD_WINDOW_EDGE_INNER_COLOR:
            e2 = max(1, e // 2)
            d.rectangle([e, 0, e + e2 - 1, bh - 1], fill=tuple(C.HUD_WINDOW_EDGE_INNER_COLOR))
            d.rectangle([bw - e - e2, 0, bw - e - 1, bh - 1], fill=tuple(C.HUD_WINDOW_EDGE_INNER_COLOR))
        gfx = self._gfx
        self._tex_edge = gfx.new_texture(bw, bh)
        gfx.upload(self._tex_edge, img, 0, 0, bh)
        gfx.finish()
        ts = openvr.Texture_t()
        ts.handle = int(self._tex_edge)
        ts.eType = gfx.texture_type
        ts.eColorSpace = openvr.ColorSpace_Auto
        self._edge_struct = ts
        self._edge_tex_wh = (bw, bh)             # 0.1.60: _edge_aspect が使う
        result, he = self.vroverlay.createOverlay(b'steam_vr_joystick_hud_edge', b'HUD edge')
        if result != 0:
            print(T('log.hud.hudwarning.14', result=result))
            return
        self._h_edge = he
        self.vroverlay.setOverlayColor(he, 1.0, 1.0, 1.0)
        self.vroverlay.setOverlayAlpha(he, 1.0)
        self._set_sort_order(he, int(C.HUD_OVERLAY_SORT_ORDER))
        self._place()
        err = self._gfx.submit(self._fn_texture, he, ts)
        self._clear_gl_errors(T('log.w.gl.vline'))
        if err != 0:
            print(T('log.hud.hudwarning.15', err=err))

    def _far_clip(self, eye):
        """
        目 eye から板(窓)を通して見える範囲を、遠いオーバーレイの上の px の四角 (左, 上, 右, 下) で返す。
        目が板を越えていれば None。SACC のステンシル (ガラスの形で切り抜く) の代わり。
        """
        ex, ey, ez = eye
        pc = self.plate_center()
        if ez - pc[2] < HudDepth.NEAR_LIMIT:
            return None
        fc, k = self._far_geom()
        t = (ez - fc[2]) / (ez - pc[2])                     # 目 → 板 の線を、遠い面まで延ばす倍率
        hw, hh = self.plate_w * self.mpp / 2.0, self.plate_h * self.mpp / 2.0
        mppf = self.mpp * k
        cw, ch = self._clip_size()                         # 0.1.60: 覗く窓 (板の中心に置く。0.1.59 までは板と同じ)

        def far_px(px, py):
            fx = ex + (px - ex) * t
            fy = ey + (py - ey) * t
            return (fx - (fc[0] - hw * k)) / mppf, ((fc[1] + hh * k) - fy) / mppf
        x0, y0 = far_px(pc[0] - cw / 2.0, pc[1] + ch / 2.0)
        x1, y1 = far_px(pc[0] + cw / 2.0, pc[1] - ch / 2.0)
        return (x0, y0, x1, y1)

    def set_window_scale(self, ws, wws):
        """0.1.60: 覗く窓の大きさをその場で変える (プロファイル・GUI・コンフィグの 'hud.window_scale' / 'hud.window_width_scale')。
        変わるのは切り取りの四角とふちの線のオーバーレイの幅だけ。板のテクスチャの大きさは変えない (GL エラー 1281 を避ける)。"""
        lay = self.layout
        if not getattr(lay, 'table', False):
            return
        try:
            lay.set_clip(ws, wws)
            self._map_key = None                 # 写し方を計算し直す
            if self.initialized:
                self._place()                    # ふちの線のオーバーレイの幅 (_clip_size)
            print(T('log.hud.hud.18', v1=lay.clip_w * self.mpp, v2=lay.clip_h * self.mpp, v3=float(ws), v4=float(wws)))
        except Exception as e:
            print(T('log.hud.huderror.05', e=e))

    def _clip_size(self):
        """0.1.60: 覗く窓の大きさ (幅, 高さ) [m]。'table' では板より小さい。'auto' では板と同じ。"""
        lay = self.layout
        return (getattr(lay, 'clip_w', self.plate_w) * self.mpp, getattr(lay, 'clip_h', self.plate_h) * self.mpp)

    def set_position(self, x=None, y=None, z=None):
        """基準点(板の位置)を動かす。部品は全部いっしょに動く。"""
        if x is not None:
            self.x = float(x)
        if y is not None:
            self.y = float(y)
        if z is not None:
            self.z = float(z)
        if self._eye_fixed is not None:                             # 0.1.47: RECENTER で決めた目を空間に止めたまま
            e0 = self._eye_fixed
            self.depth.eye_offset = (e0[0] - self.x, e0[1] - self.y, e0[2] - self.z)
        elif self._eye_auto:
            self.depth.eye_offset = self._default_eye_offset()     # 基準の目はシート座標の原点のまま
        if self.initialized:
            try:
                self._place()
                self._map_key = None
            except Exception as e:
                print(T('log.hud.huderror.06', e=e))

    # ---------------------------------------------------------------- HUD の中心の位置 (0.1.14)
    def _base_eye(self):
        """基準の目 E0 (シート座標)。HUD を動かしても E0 は動かさない (HUD_PLATE_POS + HUD_DEPTH_EYE_OFFSET か、シート座標の原点)。
        (0.1.47) RECENTER で決めた目 (_eye_fixed。users/vc_user.json に保存) があれば、それ。"""
        if self._eye_fixed is not None:
            return tuple(self._eye_fixed)
        if self._eye_auto:
            return (0.0, 0.0, 0.0)
        eo = C.HUD_DEPTH_EYE_OFFSET
        return tuple(float(C.HUD_PLATE_POS[i]) + float(eo[i]) for i in range(3))

    def _center_target(self, name):
        """HUD の中心を name ('low' / 'eye') にするときの基準点 (x, y)。"""
        adj = self._center_adj[name]
        if name == 'eye':
            # 窓の中心 (plate_center) が E0 の真正面に来る基準点 + 微調整
            e0 = self._base_eye()
            wc = getattr(self.layout, 'core_center', self.layout.window_center)     # 0.1.16: HUD の中心 (部品のまとまりの真ん中)
            return (e0[0] - wc[0] * self.mpp + adj[0], e0[1] + wc[1] * self.mpp + adj[1])
        return (float(C.HUD_PLATE_POS[0]) + adj[0], float(C.HUD_PLATE_POS[1]) + adj[1])

    def _move_keep_eye(self, x, y):
        """基準点を動かす。基準の目 E0 は空間に止めたまま (HUD_DEPTH_EYE_OFFSET を書いているときも)。"""
        e0 = self._base_eye()
        self.set_position(x=x, y=y)
        if not self._eye_auto:
            self.depth.eye_offset = (e0[0] - self.x, e0[1] - self.y, e0[2] - self.z)
            self._map_key = None
            if self.initialized:
                try:
                    self._place()
                except Exception as e:
                    print(T('log.hud.huderror.07', e=e))

    def set_center(self, name, quiet=False):
        """HUD の中心を 'low' (HUD_PLATE_POS) / 'eye' (窓の中心を基準の目の真正面) にする (Y キー)。"""
        self.center = 'eye' if name == 'eye' else 'low'
        x, y = self._center_target(self.center)
        self._move_keep_eye(x, y)
        if not quiet:
            print(T('log.hud.hud.19', v1=T('log.w.hud.21') if self.center == 'eye' else T('log.w.hud.22')))
            self.save_position()            # 0.1.47

    def nudge_center(self, dy):
        """今の中心の位置を上下に dy [m] 動かす (, / . キー。このセッションだけ)。固定する値をコンソールに出す。"""
        adj = self._center_adj[self.center]
        adj[1] += dy
        x, y = self._center_target(self.center)
        self._move_keep_eye(x, y)
        print(T('log.hud.hud.20', v1=T('log.w.hud.14') if dy > 0 else T('log.w.hud.15'), v2=abs(dy), v3='EYE' if self.center == 'eye' else 'LOW', v4=adj[0], v5=adj[1]))
        self.save_position()

    # ---------------------------------------------------------------- (0.1.47) HUD の位置の保存
    # HUD の上下 (, / . キー、コンフィグの POSITION ▸ HUD UP / DOWN)、中心 (Y、HUD CENTER)、基準の目 (H、RECENTER) を
    # users/vc_user.json の 'hud.position' に保存し、次の起動で戻す (0.1.46 までは、このセッションだけだった。ユーザーの依頼 2026-11-26)。
    #   {"center": "low" / "eye", "adjust": {"low": [右, 上], "eye": [右, 上]}, "eye": [x, y, z] (シート座標の E0) か null}
    def position_state(self):
        return {'center': self.center,
                'adjust': {'low': [round(v, 4) for v in self._center_adj['low']], 'eye': [round(v, 4) for v in self._center_adj['eye']]},
                'eye': [round(v, 4) for v in self._eye_fixed] if self._eye_fixed is not None else None}

    def save_position(self):
        try:
            save_user_setting('hud.position', self.position_state(), self.position_profile)   # 0.1.56: プロファイルごと
        except Exception as e:
            print(T('log.hud.hud.21', e=e))

    def apply_position(self, st, src='users/vc_user.json'):
        """保存した 'hud.position' を効かせる (起動のあとと、0.1.56 からはプロファイルを切り替えたとき)。おかしい値は使わない。"""
        try:
            adj = st.get('adjust') or {}
            for k in ('low', 'eye'):
                if isinstance(adj.get(k), list) and len(adj[k]) == 2:
                    self._center_adj[k] = [float(adj[k][0]), float(adj[k][1])]
            eye = st.get('eye')
            if isinstance(eye, list) and len(eye) == 3 and C.HUD_RECENTER_ENABLED:
                self._eye_fixed = tuple(float(v) for v in eye)
            elif not C.HUD_RECENTER_ENABLED and self._eye_fixed is not None:   # 0.1.61: RECENTER を使わないときは、保存した目も使わない
                self._eye_fixed = None
                self.depth.eye_offset = self._default_eye_offset()
            self.set_center(st.get('center', self.center), quiet=True)
            if self.far:
                self._place()
            print(T('log.hud.hud.22', src=src, center=self.center, v3=self._center_adj[self.center][1]))
        except Exception as e:
            print(T('log.hud.hud.23', e=e))
        self.log_base_eye(T('log.w.why.startup'))

    def log_base_eye(self, when):
        """(0.1.47) 基準の目 E0 のシート座標を 1 行出す (目の位置を決める参考のログ。ユーザーの決定 2026-11-25)。"""
        try:
            e0 = self._base_eye()
            src = T('log.w.hud.saved_recenter') if self._eye_fixed is not None else (T('log.w.hud.seat_origin') if self._eye_auto else 'HUD_DEPTH_EYE_OFFSET')
            print(T('log.hud.hud.24', when=when, v2=e0[0], v3=e0[1], v4=e0[2], src=src))
        except Exception as e:
            print(T('log.hud.hud.25', e=e))

    def default_position(self):
        """(0.1.56) 位置を [CONFIG] の値にする (保存は消さない。保存の無いプロファイルに切り替えたとき)。"""
        self._center_adj = {'low': [float(v) for v in C.HUD_CENTER_LOW_ADJUST_M][:2],
                            'eye': [float(v) for v in C.HUD_CENTER_EYE_ADJUST_M][:2]}
        self._eye_fixed = None
        self.depth.eye_offset = self._default_eye_offset()
        self.set_center('eye' if str(C.HUD_CENTER) == 'eye' else 'low', quiet=True)
        self._map_key = None
        if self.far:
            self._place()

    def reset_position(self):
        """保存した位置を消して、[CONFIG] の値に戻す (コンフィグの POSITION ▸ POS RESET)。
        (0.1.56) 消すのは今のプロファイルの保存。全体の users/vc_user.json に位置があれば、そちらに戻す。"""
        self.default_position()
        try:
            save_user_setting('hud.position', None, self.position_profile, remove=True)
        except Exception:
            pass
        g = load_user_settings(None).get('hud.position') if self.position_profile else None
        if isinstance(g, dict):
            print(T('log.hud.hud.26'))
            self.apply_position(g, T('log.w.where.global_user'))
            return
        print(T('log.hud.hud.27'))

    # ---------------------------------------------------------------- 奥行きの操作
    def recenter_depth(self):
        """
        今の頭の位置を基準の目の位置にする (このセッションだけ)。
        ずっと使うなら、表示された値を [CONFIG] HUD_DEPTH_EYE_OFFSET に書く。
        """
        off = self.depth.offset_from((self.x, self.y, self.z))
        if off is None:
            print(T('log.hud.hud.28'))
            return
        self.depth.eye_offset = off
        self._eye_fixed = (self.x + off[0], self.y + off[1], self.z + off[2])   # 0.1.47: HUD を上下しても目は止めたまま。保存する
        self._map_key = None
        if self.far:
            self._place()          # 遠いオーバーレイを新しい基準の目に合わせて置き直す
        print(T('log.hud.hud.33', x=off[0], y=off[1], z=off[2]))
        print(T('log.hud.hud.34', x=self._eye_fixed[0], y=self._eye_fixed[1], z=self._eye_fixed[2]))   # 0.1.47: 起動時の行と比べる用
        self.save_position()

    def set_depth_distance(self, meters):
        """HUD の奥行き [m] を実行中に変える。"""
        self.depth.set_distance(meters)
        self._map_key = None

    # ---------------------------------------------------------------- 素材テクスチャ (PIL → tex_src)
    def _prep(self, img):
        """素材の画像を渡す前の下ごしらえ (バックエンドによらない部分だけ。上下の並べ替えはバックエンド)。"""
        if self.PREMULTIPLY_ALPHA:
            from PIL import ImageChops
            r, g, b, a = img.split()
            img = Image.merge('RGBA', (ImageChops.multiply(r, a), ImageChops.multiply(g, a),
                                       ImageChops.multiply(b, a), a))
        return img

    def _upload_region(self, img, px, py):
        """素材テクスチャの (px, py) [左上, 上から数える] に img を書き込む。"""
        self._gfx.make_current()
        self._gfx.upload(self._tex, self._prep(img), px, py, self.plate_h)

    # ---------------------------------------------------------------- 出力テクスチャ (FBO)
    def _map_rect(self, mp):
        """写し方 (s, ox, oy)[m] を、板の px 座標での「素材を描く四角」(x0, y0, x1, y1) にする。"""
        s, ox, oy = mp
        cx, cy, _ = self.plate_center()
        w2, h2 = self.plate_w / 2.0, self.plate_h / 2.0
        dx = ((s - 1.0) * cx + ox) / self.mpp
        dy = -((s - 1.0) * cy + oy) / self.mpp
        return (w2 - s * w2 + dx, h2 - s * h2 + dy, w2 + s * w2 + dx, h2 + s * h2 + dy)

    def _n_eyes(self):
        return 2 if self.stereo else 1

    def _draw_output(self, maps):
        """
        素材テクスチャを、目ごとの写し方 maps[i] で出力テクスチャへ描く (+ デバッグ用の縦線)。
        立体視なら出力テクスチャの左半分 = 左目、右半分 = 右目。GPU は self._gfx (HudGfx) だけで使う。
        """
        gfx = self._gfx
        W, H = self.plate_w, self.plate_h
        gfx.make_current()
        if len(getattr(self, '_outs', ())) > 1:
            # ダブルバッファ: 今 SteamVR に渡しているのとは別の1枚に描く
            self._out_i = 1 - self._out_i
            self._fbo = self._outs[self._out_i]
            self._tex_out = gfx.output_texture(self._fbo)
            self._tex_struct.handle = int(self._tex_out)
        if self._src_dirty and int(C.HUD_MIPMAP_MAX_LEVEL) > 0:
            gfx.gen_mipmap(self._tex)          # 中身が変わったときだけ縮小用の絵を作り直す
            self._src_dirty = False
        gfx.begin_output(self._fbo, W, H, self.out_w, self.out_h, self._n_eyes())
        e = float(C.HUD_WINDOW_EDGE_PX) * self.ss
        off = getattr(self, '_content_off', False)   # 0.1.62: エンジン停止中は中身を描かない (窓のふちだけ)
        for i, mp in enumerate(maps):
            gfx.set_eye(i)
            if off:
                mp = None if (mp is None or mp[0] != 'far') else ('far', 0, 0, 0, 0, 0, 0, 0, 0)
            if mp is not None and mp[0] == 'far':
                # 'far': 写し方 (qx0..qy1) で描き、板(窓)から見える範囲 (x0..y1, 出力の px) の外は描かない
                _, x0, y0, x1, y1, qx0, qy0, qx1, qy1 = mp
                if x1 > x0 and y1 > y0:
                    gfx.draw_textured(self._tex, qx0, qy0, qx1, qy1, clip=(x0, y0, x1, y1))
                    if not C.HUD_LOG_CLIP:
                        self._draw_log_unclipped(qx0, qy0, qx1, qy1)
                    if C.HUD_CROSSHAIR and not getattr(self, '_boot_hide', False):   # 0.1.62: 起動の流れの途中は出さない
                        self._draw_crosshair(qx0, qy0, qx1, qy1, clip=(x0, y0, x1, y1))   # 0.1.67: 窓の切り抜きも同じに (本人 12-11)
                continue
            if mp is not None:
                x0, y0, x1, y1 = self._map_rect(mp)
                gfx.draw_textured(self._tex, x0, y0, x1, y1)
            if e > 0 and not self.far:
                # 外側: 太い暗い線 / そのすぐ内側: 半分の太さの明るめの線 (明るい背景でも暗い背景でも見える)
                # 0.1.60: 線は覗く窓のふち (板の中心から ±窓の幅/2。'auto' では板のふち)
                cwp = float(getattr(self.layout, 'clip_w', W))
                chp = min(float(H), float(getattr(self.layout, 'clip_h', H)))
                el = (float(W) - cwp) / 2.0              # 左の線の外側の x
                er = el + cwp                            # 右の線の外側の x
                et, eb = (float(H) - chp) / 2.0, (float(H) + chp) / 2.0   # 0.1.60: 線の高さも覗く窓の高さ ('auto' では板の高さ)
                gfx.fill_rect(C.HUD_WINDOW_EDGE_COLOR, el, et, el + e, eb)
                gfx.fill_rect(C.HUD_WINDOW_EDGE_COLOR, er - e, et, er, eb)
                if C.HUD_WINDOW_EDGE_INNER_COLOR:
                    e2 = e / 2.0
                    gfx.fill_rect(C.HUD_WINDOW_EDGE_INNER_COLOR, el + e, et, el + e + e2, eb)
                    gfx.fill_rect(C.HUD_WINDOW_EDGE_INNER_COLOR, er - e - e2, et, er - e, eb)
        gfx.end_output(self._fbo)

    def _draw_log_unclipped(self, qx0, qy0, qx1, qy1):
        """
        0.1.14 (HUD_LOG_CLIP = False): ログの場所だけ、窓の切り抜きなしでもう一度描く (写し方は HUD と同じ = 遠くに見える)。
        draw_textured は混ぜずに上書きなので、窓の中で重なった所は同じ色のまま。
        """
        logs = getattr(self.layout, 'logs', None)
        if not logs:
            return
        try:
            W, H = float(self.plate_w), float(self.plate_h)
            sx, sy = (qx1 - qx0) / W, (qy1 - qy0) / H
            ox, oy = self.out_w / W, self.out_h / H             # 板の px → 出力の px
            u0 = min(lg.base[0] for lg in logs)
            v0 = min(lg.base[1] for lg in logs)
            u1 = max(lg.base[0] + lg.size[0] for lg in logs)
            v1 = max(lg.base[1] + lg.size[1] for lg in logs)
            r = (int(_hud_clamp((qx0 + u0 * sx) * ox, 0, self.out_w)), int(_hud_clamp((qy0 + v0 * sy) * oy, 0, self.out_h)),
                 int(round(_hud_clamp((qx0 + u1 * sx) * ox, 0, self.out_w))),
                 int(round(_hud_clamp((qy0 + v1 * sy) * oy, 0, self.out_h))))
            if r[2] > r[0] and r[3] > r[1]:
                self._gfx.draw_textured(self._tex, qx0, qy0, qx1, qy1, clip=r)
        except Exception:
            pass

    def _draw_crosshair(self, qx0, qy0, qx1, qy1, clip=None):
        """
        0.1.13 検証用: 基準の目 E0 の真正面 (HUD の絵の上の点) に十字線を描く。絵と同じ写し方 (qx0..qy1) で置くので、
        HUD の記号と同じ 20m 先に見える。頭を動かしてもここが景色に対して止まって見えれば、位置合わせが合っている。
        0.1.67 (本人 12-11): clip = (x0, y0, x1, y1) [出力の px] を渡すと、HUD の絵と同じ覗く窓の切り抜きに収める
        (FAR の処理に入っていなかった。窓の外に十字線の腕がはみ出していた)。
        """
        try:
            W0, H0 = float(self.plate_w), float(self.plate_h)
            if clip is not None:
                cl = (clip[0] * W0 / self.out_w, clip[1] * H0 / self.out_h, clip[2] * W0 / self.out_w, clip[3] * H0 / self.out_h)   # 板の px へ

            def fill(col, x0, y0, x1, y1):
                if clip is not None:
                    x0, y0, x1, y1 = max(x0, cl[0]), max(y0, cl[1]), min(x1, cl[2]), min(y1, cl[3])
                    if x1 <= x0 or y1 <= y0:
                        return
                self._gfx.fill_rect(col, x0, y0, x1, y1)
            eo = self.depth.eye_offset
            wl, wt = self.layout.window[0], self.layout.window[1]
            if C.HUD_CROSSHAIR_AT == 'plate':
                u, v = -wl, -wt                             # HUD の基準点
            elif C.HUD_CROSSHAIR_AT == 'window':
                u, v = self.plate_w / 2.0, self.plate_h / 2.0     # 0.1.18: 窓 (板) の真ん中
            elif C.HUD_CROSSHAIR_AT == 'center':
                cc = getattr(self.layout, 'core_center', None)      # 0.1.16: HUD の中心 (部品のまとまりの真ん中)
                u, v = (cc[0] - wl, cc[1] - wt) if cc else (self.plate_w / 2.0, self.plate_h / 2.0)
            else:
                u = eo[0] / self.mpp - wl                   # 基準の目の真正面。素材テクスチャの px (左上から)
                v = -eo[1] / self.mpp - wt
            W, H = float(self.plate_w), float(self.plate_h)
            sx, sy = (qx1 - qx0) / W, (qy1 - qy0) / H
            cx, cy = qx0 + u * sx, qy0 + v * sy
            a = float(C.HUD_CROSSHAIR_PX) * self.ss * sx
            w = max(1.0, float(C.HUD_CROSSHAIR_WIDTH_PX) * self.ss * sx) / 2.0
            col = C.HUD_CROSSHAIR_COLOR if C.HUD_CROSSHAIR_COLOR is not None else C.HUD_TEXT_COLOR
            g = max(0.0, float(C.HUD_CROSSHAIR_GAP_PX)) * self.ss * sx      # 0.1.64: 真ん中の空き (本人 12-09)
            if g <= 0.0:
                fill(col, cx - a, cy - w, cx + a, cy + w)
                fill(col, cx - w, cy - a, cx + w, cy + a)
            elif g < a:
                fill(col, cx - a, cy - w, cx - g, cy + w)   # 左
                fill(col, cx + g, cy - w, cx + a, cy + w)   # 右
                fill(col, cx - w, cy - a, cx + w, cy - g)   # 上
                fill(col, cx - w, cy + g, cx + w, cy + a)   # 下
            if C.HUD_CROSSHAIR_DOT:                                           # 0.1.64: 真ん中の点
                d = max(1.0, float(C.HUD_CROSSHAIR_DOT_PX) * self.ss * sx) / 2.0
                fill(col, cx - d, cy - d, cx + d, cy + d)
        except Exception:
            pass

    def _eye_maps(self, eyes_now=None, eyes_dir=None):
        """
        目ごとの写し方のタプル (丸めない = Python の倍精度のまま)。板を越えた目は前回の値のまま。
        eyes_now / eyes_dir を渡すと 'hybrid' ('fakefar' / 'far' のみ): 描く場所は eyes_now、見える方向は eyes_dir から。
        """
        n = self._n_eyes()
        ident = (1.0, 0.0, 0.0)
        if self.far:
            ident = ('far', 0, 0, self.out_w, self.out_h, 0.0, 0.0, float(self.plate_w), float(self.plate_h))  # 切り抜かない
            if self.mode == 'far' and not C.HUD_FAR_WINDOW_CLIP:
                return (ident,) * n          # 'far' は頭の位置を使わない (位置合わせは SteamVR、切り抜きもしない)
        if not self.depth.is_active():
            return (ident,) * n
        if eyes_now is not None:
            eyes = list(eyes_now)
            dirs = list(eyes_dir) if eyes_dir is not None else list(eyes_now)
        else:
            self.depth.update()
            eyes = self.depth.eye_positions(self.stereo)
            dirs = eyes
        if eyes is None:
            return (ident,) * n
        if self.stereo and C.HUD_STEREO_SWAP:
            eyes = eyes[::-1]
            dirs = dirs[::-1]
        prev = self._map_key if self._map_key is not None else (ident,) * n
        out = []
        if self.far:
            # 出力テクスチャの px に丸める (変わったときだけ描き直す)
            sx = self.out_w / float(self.plate_w)
            sy = self.out_h / float(self.plate_h)
            for i, eye in enumerate(eyes):
                c = self._far_clip(eye)
                q = self._far_map(eye, dirs[i] if eyes_now is not None else None)
                if c is None or q is None:
                    # 目が板を越えた (板を裏から見ている): SACC と同じく見えなくする。
                    # HUD_DEPTH_CLAMP_NEAR = True のときだけ、前の絵のまま止める
                    if C.HUD_DEPTH_CLAMP_NEAR and prev[i] and prev[i][0] == 'far':
                        out.append(prev[i])
                    else:
                        out.append(('far', 0, 0, 0, 0) + ident[5:])     # 切り抜きの幅 0 = 何も描かない
                    continue
                r = ('far',
                     int(round(_hud_clamp(c[0] * sx, 0, self.out_w))), int(round(_hud_clamp(c[1] * sy, 0, self.out_h))),
                     int(round(_hud_clamp(c[2] * sx, 0, self.out_w))), int(round(_hud_clamp(c[3] * sy, 0, self.out_h))),
                     float(q[0]), float(q[1]), float(q[2]), float(q[3]))
                out.append(r)
            return tuple(out)
        for i, eye in enumerate(eyes):
            mp = self.depth.mapping((self.x, self.y, self.z), eye)
            out.append(prev[i] if mp is None else (float(mp[0]), float(mp[1]), float(mp[2])))
        return tuple(out)

    # ---------------------------------------------------------------- ゲームの画面と同じ vsync に出す (HUD_GAME_SYNC)
    def _sync_active(self):
        return (self._thread is not None and bool(C.HUD_GAME_SYNC) and _HUD_POSE.source == 'game'
                and (str(C.HUD_POSE_SOURCE) == 'game' or (str(C.HUD_POSE_SOURCE) == 'hybrid' and not self.far)))

    def _sync_new_frame(self, key):
        """
        新しいゲームのフレームに気づいたら、「その頭の位置の写し方 key を、いつ SteamVR に渡すか」を予約する。
        眠って待つと、その間にゲームのフレームを見落とす (見落とすと FPS を低く見積もり、待ちがさらに伸びる悪循環になる)。
        なので予約だけして、描画スレッドは 2ms ごとの確認を続け、時刻が来たら描いて渡す (_sync_release)。
        """
        fr = _HUD_POSE.frames
        if fr == self._sync_frame:
            return
        self._sync_frame = fr
        t_det = _HUD_POSE.last_change
        if self._last_detect is not None:
            dt = t_det - self._last_detect
            if 0.003 < dt < 0.5:
                self._game_dt = dt if self._game_dt is None else self._game_dt * 0.8 + dt * 0.2
        self._last_detect = t_det
        hold, k = self._sync_hold(t_det)
        self._pend.append((hold, key, t_det, k))
        while len(self._pend) > 8:                                  # 念のため (たまりすぎたら古いものから捨てる)
            self._pend.popleft()

    def _sync_hold(self, t_det):
        """ゲームのフレーム (頭の位置を t_det に見つけた) が画面に出る直前の vsync の時刻と、そこまでの vsync の数。"""
        hold, k = 0.0, 0
        try:
            frame, _ = _hud_display_timing()
            r = _hud_vrsystem().getTimeSinceLastVsync()
            if not (isinstance(r, tuple) and r[0]):
                raise RuntimeError('no vsync')
            now = time.time()
            last_v = now - (float(r[1]) % frame)                    # 直前の vsync の時刻
            t0 = t_det - 0.5 * float(C.HUD_GAME_POSE_POLL_SEC)       # ゲームが頭の位置を受け取ったおおよその時刻

            def vsync_after(tm):
                return last_v + math.ceil((tm - last_v) / frame - 1e-6) * frame
            v1 = vsync_after(t0)                                    # 頭の位置を受け取った後の最初の vsync
            if C.HUD_GAME_SYNC_DELAY_VSYNC is not None:
                k = max(0, int(C.HUD_GAME_SYNC_DELAY_VSYNC))
            else:
                gdt = self._game_dt if self._game_dt else frame
                v_show = vsync_after(t0 + gdt - float(C.HUD_GAME_SYNC_RENDER_MARGIN_SEC))  # ゲームのフレームが出る vsync (見積もり)
                k = max(0, int(round((v_show - v1) / frame)))      # その直前の vsync = v1 から k 個目
            if k > 0:
                hold = v1 + (k - 1) * frame + float(C.HUD_GAME_SYNC_AFTER_VSYNC_SEC)
        except Exception:
            hold, k = 0.0, 0
        return hold, k

    def _sync_release(self):
        """予約の時刻が来たものを取り出す (いちばん新しいもの)。なければ None。"""
        now = time.time() + 0.0005
        due = None
        while self._pend and self._pend[0][0] <= now:
            due = self._pend.popleft()
        return due

    # ---------------------------------------------------------------- 'hybrid' (2つの頭の位置を組み合わせる)
    def _hybrid_on(self):
        """'hybrid' か 'display' で、vsync ごとに描く方式が使えるとき。"""
        return (self._thread is not None and str(C.HUD_POSE_SOURCE) in ('hybrid', 'display') and self.far
                and self.depth.is_active() and self._fbo is not None)

    def _display_predict_sec(self):
        """
        'display' で描き続けるときの先読み: 常に「今から一定時間先」(vsync に合わせない = 時間とともに途切れず動く)。
        それ以外は None (= vsync に合わせた自動の先読み)。
        """
        if not (self._display_on() and C.HUD_DISPLAY_CONTINUOUS):
            return None
        if C.HUD_DISPLAY_PREDICT_SEC is not None:
            base = float(C.HUD_DISPLAY_PREDICT_SEC)
        else:
            try:
                frame, photons = _hud_display_timing()
            except Exception:
                frame, photons = 1.0 / 90.0, 0.011
            base = 0.5 * frame + photons          # 描いてから光るまでの平均 (次に読まれるまで平均半フレーム + 光るまで)
            if C.HUD_DISPLAY_LATENCY_COMP and self._lat_ema and not self._late_shift_on():
                base += self._lat_ema              # 頭の位置を読んでから渡し終わるまでの実際の時間 (GPU 待ちなど)
        return max(0.0, min(0.1, base + float(C.HUD_DEPTH_PREDICT_EXTRA_SEC)))

    def _display_on(self):
        return str(C.HUD_POSE_SOURCE) == 'display'

    def _hybrid_poll(self):
        """ゲームの頭の位置を確かめ、新しいフレームなら「いつ画面に出るか」と一緒に予約する (描かない)。"""
        try:
            g = _HUD_POSE.read(None)
        except Exception:
            return
        if _HUD_POSE.source != 'game' or g is None:
            self._pend.clear()
            self._shown_dir = None                   # ゲームの姿勢がないときは、最新の頭の位置だけで描く
            return
        fr = _HUD_POSE.frames
        if fr == self._sync_frame:
            return
        self._sync_frame = fr
        t_det = _HUD_POSE.last_change
        if self._last_detect is not None:
            dt = t_det - self._last_detect
            if 0.003 < dt < 0.5:
                self._game_dt = dt if self._game_dt is None else self._game_dt * 0.8 + dt * 0.2
        self._last_detect = t_det
        hold, k = self._sync_hold(t_det) if C.HUD_GAME_SYNC else (0.0, 0)
        eyes_g = self.depth.eyes_from(g[0], g[1], self.stereo)
        self._pend.append((hold, eyes_g, t_det, k))
        while len(self._pend) > 8:
            self._pend.popleft()

    def _hybrid_next_tick(self):
        """
        次に描く時刻。'hybrid' = 次の vsync の HUD_RENDER_AFTER_VSYNC_SEC 後。
        'display' = 次の vsync の HUD_DISPLAY_RENDER_LEAD_SEC 前 (SteamVR が姿勢を読む直前。過ぎていたらその次)。
        """
        try:
            frame, _ = _hud_display_timing()
            r = _hud_vrsystem().getTimeSinceLastVsync()
            if isinstance(r, tuple) and r[0]:
                now = time.time()
                to_v = frame - float(r[1]) % frame
                if self._display_on():
                    tick = now + to_v - float(C.HUD_DISPLAY_RENDER_LEAD_SEC)
                    if tick < now + 0.0005:
                        tick += frame
                    return tick
                return now + to_v + float(C.HUD_RENDER_AFTER_VSYNC_SEC)
        except Exception:
            pass
        return time.time() + 1.0 / max(10.0, float(C.HUD_MAX_FPS))

    def _hybrid_maps(self):
        """
        'hybrid' の写し方: 最新の頭の位置 (予測) と、今画面に出ているゲームのフレームの頭の位置から。
        'display' の写し方: 最新の頭の位置 (予測) だけから ('far' と同じ見え方)。
        """
        if self._display_on():
            self._pend.clear()
            self._shown_dir = None
        due = self._sync_release()
        if due is not None:
            self._shown_dir = due[1]
            self._stats_record(due[2], due[3])
        if self._fixed_ref_on():
            # 0.1.13: 絵は基準の目 E0 から見た形 (毎回同じ写し方)。頭の動きは _late_shift_apply がすべて直す
            eyes_ref = self._fixed_ref_eyes()
            self._t_pose = time.time()
            self._shift_ref_next = self._mid(eyes_ref)
            return self._eye_maps(eyes_ref, eyes_ref)
        lf = self._pose_full_fresh()
        if lf is not None:
            # 0.1.11 'full': 別スレッドが計算した写し方を代入するだけ (OpenGL 側は計算しない)
            self._t_pose = lf[0]
            self._shift_ref_next = lf[2]
            return lf[1]
        try:
            lp = self._pose_from_thread()
            if lp is not None:
                p = lp[1]                                   # 0.1.9: 別スレッドの計算結果を代入するだけ
                self._t_pose = lp[0]
            else:
                p = _read_head_pose(self._display_predict_sec())
                self._t_pose = time.time()
        except Exception:
            p = None
        if p is None:
            return self._map_key if self._map_key is not None else self._eye_maps()
        self.depth.head = tuple(float(v) for v in p[0])
        self.depth.rot = p[1]
        self.depth._refresh_eyes()
        eyes_now = self.depth.eyes_from(self.depth.head, self.depth.rot, self.stereo)
        self._shift_ref_next = self._mid(eyes_now)     # この絵を作った目 (両目の真ん中)。渡したら _shift_ref になる
        return self._eye_maps(eyes_now, self._shown_dir or eyes_now)

    def _draw_mode_text(self):
        """今の描き方 (起動時・切り替え時にコンソールへ出す)。"""
        src = str(C.HUD_POSE_SOURCE)
        if self._hybrid_on():
            if src == 'display' and C.HUD_DISPLAY_CONTINUOUS:
                return T('log.w.hud.draw.display_cont').format(
                    1000.0 * float(C.HUD_DISPLAY_INTERVAL_SEC), 1000.0 * (self._display_predict_sec() or 0.0),
                    T('log.w.hud.draw.two_tex') if len(getattr(self, '_outs', ())) > 1 else "")
            if src == 'display':
                return T('log.w.hud.draw.display_lead').format(
                    1000.0 * float(C.HUD_DISPLAY_RENDER_LEAD_SEC))
            return T('log.w.hud.draw.hybrid')
        if src in ('game', 'hybrid'):
            return T('log.w.hud.draw.game')
        if src == 'display' and not self.far:
            return T('log.w.hud.draw.predict_plate')
        return T('log.w.hud.draw.predict')

    def _sync_next_time(self):
        """次の予約の時刻 (描画スレッドがそこまでに起きるため)。"""
        return self._pend[0][0] if self._pend else None

    # ---------------------------------------------------------------- 統計 (描き直しが間に合っているか)
    def toggle_stats(self):
        """統計の表示を入/切 (コンソールの S キー)。"""
        self._stats_sec = 0.0 if self._stats_sec > 0 else 5.0
        self._stats_reset(time.time())
        print(T('log.hud.hud.29', v1=T('log.w.hud.17').format(self._stats_sec) if self._stats_sec > 0 else T('log.w.hud.16')))

    def _stats_reset(self, now):
        if getattr(self, '_comp_watch', None) is not None:
            self._comp_watch.reset()
        self._st = {'t0': now, 'submits': 0, 'frames0': _HUD_POSE.frames, 'drawn': 0, 'skipped': 0,
                    'lat_sum': 0.0, 'lat_max': 0.0, 'late': 0, 'last_frame': _HUD_POSE.frames,
                    'wait_sum': 0.0, 'k_sum': 0}

    def _stats_record(self, t_det, k):
        """同期のとき: 予約したゲームのフレームを渡したときに記録する。"""
        if self._stats_sec <= 0:
            return
        st = self._st
        if not self._hybrid_on():
            st['submits'] += 1
        st['drawn'] += 1
        now = time.time()
        lat = now - t_det
        st['lat_sum'] += lat
        st['lat_max'] = max(st['lat_max'], lat)
        st['k_sum'] += k
        st['wait_sum'] += lat
        fr = _HUD_POSE.frames
        self._stats_vsync_check(st)

    def _stats_vsync_check(self, st):
        try:
            frame, _ = _hud_display_timing()
            r = _hud_vrsystem().getTimeSinceLastVsync()
            if isinstance(r, tuple) and r[0]:
                rem = frame - (float(r[1]) % frame)              # 渡し終えたとき、次の vsync までの残り
                if rem < float(C.HUD_STATS_LATE_MARGIN_SEC):
                    st['late'] += 1
                st['rem_n'] = st.get('rem_n', 0) + 1
                st['rem_sum'] = st.get('rem_sum', 0.0) + rem
                st['rem_min'] = min(st.get('rem_min', 1.0), rem)
        except Exception:
            pass

    def _stats_on_submit(self, waited=0.0):
        """
        HUD を渡すたびに記録する。'game' のとき、新しいゲームのフレームについて
          ・気づいてから SteamVR に渡し終わるまでの時間
          ・渡した時点で、次の vsync まで HUD_STATS_LATE_MARGIN_SEC 未満だったか (SteamVR の合成に間に合わない恐れ)
          ・前に描いたフレームから、描かずに飛ばしたゲームのフレームがあるか
        """
        if self._stats_sec <= 0:
            return
        st = self._st
        st['submits'] += 1
        if _HUD_POSE.source != 'game':
            return
        fr = _HUD_POSE.frames
        if fr == st['last_frame']:
            return
        st['skipped'] += max(0, fr - st['last_frame'] - 1)
        st['last_frame'] = fr
        st['drawn'] += 1
        lat = time.time() - _HUD_POSE.last_change
        st['lat_sum'] += lat
        st['lat_max'] = max(st['lat_max'], lat)
        try:
            frame, _ = _hud_display_timing()
            r = _hud_vrsystem().getTimeSinceLastVsync()
            if isinstance(r, tuple) and r[0]:
                if frame - (float(r[1]) % frame) < float(C.HUD_STATS_LATE_MARGIN_SEC):
                    st['late'] += 1
        except Exception:
            pass

    def _stats_maybe_print(self):
        if self._stats_sec <= 0:
            return
        now = time.time()
        st = self._st
        dt = now - st['t0']
        if dt < self._stats_sec:
            return
        games = _HUD_POSE.frames - st['frames0']
        n = max(1, st['drawn'])
        if self._sync_active() or self._hybrid_on():
            st['skipped'] = max(0, games - st['drawn'])     # 予約したのに渡さずに次へ進んだフレーム
        if self._hybrid_on() and self._display_on() and C.HUD_DISPLAY_CONTINUOUS:
            dn = max(1, st.get('dl_n', 0))
            print(T('log.hud.stats.01', rate=st['submits'] / dt, every=1000.0 * dt / max(1, st['submits']),
                            avg=1000.0 * st.get('dl_sum', 0.0) / dn, mx=1000.0 * st.get('dl_max', 0.0),
                            gpu=1000.0 * st.get('fin_sum', 0.0) / dn, ahead=1000.0 * (self._display_predict_sec() or 0.0))
                        + (T('log.hud.stats.02', rate=st.get('sh_n', 0) / dt, mm=1000.0 * st.get('sh_max', 0.0), gap=1000.0 * st.get('sh_gap', 0.0),
                              vsync=int(C.HUD_LATE_SHIFT_SWITCH_VSYNC), wait=1000.0 * st.get('cw_sum', 0.0) / max(1, st.get('cw_n', 0)),
                              over=st.get('sh_gap10', 0))
                           if self._late_shift_on() else T('log.hud.stats.03'))
                  + (self._comp_watch.text(dt) if self._comp_watch is not None else ""))
            self._stats_reset(now)
            return
        if self._hybrid_on() and self._display_on():
            rn = max(1, st.get('rem_n', 0))
            print(T('log.hud.misc.06', v1=st['submits'] / dt, v2=1000.0 * st.get('rem_sum', 0.0) / rn, v3=1000.0 * st.get('rem_min', 0.0)))
            self._stats_reset(now)
            return
        if _HUD_POSE.source == 'game':
            if self._hybrid_on():
                print(T('log.hud.misc.07', v1=games / dt, v2=st['submits'] / dt, v3=1000.0 * st['lat_sum'] / n, v4=float(st['k_sum']) / n, v5=st['skipped'], v6=1000.0 * (self._game_dt or 0.0)))
                self._stats_reset(now)
                return
            print(T('log.hud.misc.08', v1=games / dt, v2=st['submits'] / dt, v3=1000.0 * st['lat_sum'] / n, v4=1000.0 * st['lat_max'], v5=1000.0 * float(C.HUD_STATS_LATE_MARGIN_SEC), v6=st['late'], v7=100.0 * st['late'] / n, v8=st['skipped'], v9=float(st['k_sum']) / n, v10=1000.0 * (self._game_dt or 0.0)))
        else:
            print(T('log.hud.misc.09', v1=st['submits'] / dt))
        self._stats_reset(now)

    def _submit(self):
        t0 = time.time()
        self._gpu_wait()                           # GPU が描き終わるまで待つ (ゲームが GPU を使い切っていると長くなる)
        self._t_finish = time.time() - t0
        err = self._gfx.submit(self._fn_texture, self._h_main, self._tex_struct)
        self._t_submitted = time.time()
        if HUD_JITTER_CSV.on:
            ref = self._shift_ref_next
            HUD_JITTER_CSV.row('submit', gpu_wait_ms=self._t_finish * 1000.0,
                               pose_age_ms=(self._t_submitted - self._t_pose) * 1000.0 if self._t_pose else None,
                               ref_x_mm=ref[0] * 1000.0 if ref else None, ref_y_mm=ref[1] * 1000.0 if ref else None)
        if self._late_shift_on() and self._shift_ref_next is not None:
            self._shift_after_submit(self._shift_ref_next)
        self._clear_gl_errors('HUD')
        if err != 0:
            raise RuntimeError("SetOverlayTexture error {}".format(err))

    def _gpu_wait(self):
        """
        GPU が描き終わるまで待つ。HUD_LATE_SHIFT が効いているときは finish で止まらず、フェンスを約 1ms ごとに見ながら
        その間も遠いオーバーレイのずらしを更新する (GPU 待ちが長くても、位置合わせはゲームの負荷に引っ張られない)。
        フェンスが使えなければ finish。
        """
        gfx = self._gfx
        if self._late_shift_on():
            fence = gfx.fence()
            if fence is not None:
                try:
                    t_end = time.time() + 0.25
                    while not gfx.fence_done(fence):
                        if time.time() > t_end:
                            break
                        self._late_shift_update()
                        time.sleep(0.001)
                    else:
                        return
                finally:
                    gfx.fence_delete(fence)
        gfx.finish()

    def _shift_after_submit(self, ref):
        """
        渡した絵の目 ref を、ずらしの基準の「待ち行列」に入れる。HUD_LATE_SHIFT_WAIT_COPY なら、SteamVR へのコピー
        (こちらの GL に積まれる) の後ろにフェンスを置き、それが終わってさらに HUD_LATE_SHIFT_SWITCH_VSYNC 回 vsync が来るまで、
        前の絵の基準のまま (_shift_resolve が順番に切り替える)。
        待ちが次に渡すまでより長くても、前の分を無理に切り替えない (行列にして、渡した順に切り替える)。
        """
        fence = self._gfx.fence() if C.HUD_LATE_SHIFT_WAIT_COPY else None
        # [フェンス, 目, 渡した時刻, (コピー完了時の vsync 番号, 時刻) または None]
        self._shift_pend.append([fence, ref, time.time(), None if fence else (_hud_vsync_count(), time.time())])
        while len(self._shift_pend) > 6:
            self._shift_pop(self._shift_pend.popleft(), False)
        self._late_shift_update()

    def _shift_pop(self, pend, record):
        """待ち行列から出した1件で、ずらしの基準を切り替える。"""
        if pend[0] is not None:
            self._gfx.fence_delete(pend[0])
            pend[0] = None
        self._shift_ref = pend[1]
        if HUD_JITTER_CSV.on:
            HUD_JITTER_CSV.row('switch', since_submit_ms=(time.time() - pend[2]) * 1000.0,
                               ref_x_mm=pend[1][0] * 1000.0, ref_y_mm=pend[1][1] * 1000.0)
        if record and self._stats_sec > 0:
            st = self._st
            st['cw_n'] = st.get('cw_n', 0) + 1
            st['cw_sum'] = st.get('cw_sum', 0.0) + (time.time() - pend[2])

    def _shift_resolve(self, force=False):
        """待ち行列の先頭から、切り替えてよいもの (force なら全部) を順に切り替える。"""
        gfx = self._gfx
        try:
            frame = _hud_display_timing()[0]
        except Exception:
            frame = 1.0 / 90.0
        n = int(C.HUD_LATE_SHIFT_SWITCH_VSYNC)
        c = None
        while self._shift_pend:
            pend = self._shift_pend[0]
            now = time.time()
            if not force:
                if pend[0] is not None:
                    if not gfx.fence_done(pend[0]) and now - pend[2] <= 0.25:
                        return
                    gfx.fence_delete(pend[0])
                    pend[0] = None
                    pend[3] = (_hud_vsync_count(), now)          # コピー完了。ここから vsync を数える
                if n > 0:
                    if c is None:
                        c = _hud_vsync_count()
                    c0, t0 = pend[3]
                    done = (now - t0 > (n + 1) * frame              # vsync の番号が進まない環境でも止まらない
                            or (c is not None and c0 is not None and c - c0 >= n) or now - pend[2] > 0.25)
                    if not done:
                        return
            self._shift_pop(self._shift_pend.popleft(), not force)

    def _late_shift_on(self):
        """上下左右のずらし (HUD_LATE_SHIFT) を使うとき: 'display' で描き続けていて、遠いオーバーレイが板の奥にある。"""
        return (bool(C.HUD_LATE_SHIFT) and self._h_far is not None and self._h_main == self._h_far
                and self._display_on() and bool(C.HUD_DISPLAY_CONTINUOUS) and self._hybrid_on())

    def _fixed_ref_on(self):
        """HUD_FIXED_REF (0.1.13) を使うとき: 'fakefar' でずらしが効いている。"""
        return bool(C.HUD_FIXED_REF) and self._late_shift_on()

    def _fixed_ref_eyes(self):
        """基準の目 E0 (両目の真ん中) に、まっすぐ前を向いた頭があるとしたときの目の位置。"""
        eo = self.depth.eye_offset
        e0 = (self.x + eo[0], self.y + eo[1], self.z + eo[2])
        self.depth._refresh_eyes()
        return self.depth.eyes_from(e0, ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), self.stereo)

    @staticmethod
    def _mid(eyes):
        n = float(len(eyes))
        return tuple(sum(e[i] for e in eyes) / n for i in range(3))

    def _late_shift_update(self):
        """
        遠いオーバーレイを、絵を作った目 _shift_ref と最新の予測の目 E の差だけ上下左右にずらす。
        虚像 V が見える場所 O = E + (V - E) * t,  t = (E.z - オーバーレイの z) / (E.z - 虚像の z)。
        目が横に d 動くと O は d * (1 - t) 動く (V によらず同じ = 平行移動で直せる)。
        'far' (虚像と同じ距離) では t = 1 なのでずらさない。前後の動き (拡大縮小) は直さない。
        """
        self._shift_resolve()
        if self._pose_full_fresh() is not None:
            return                                          # 0.1.11 'full': ずらしは別スレッドが計算して動かす
        ref = self._shift_ref
        if ref is None:
            return
        try:
            frame, photons = _hud_display_timing()
        except Exception:
            frame, photons = 1.0 / 90.0, 0.011
        lp = self._pose_from_thread()
        if lp is not None:
            p, lead = lp[2], lp[3]                          # 0.1.9: 別スレッドの計算結果を代入するだけ
        else:
            lead = self._shift_lead(frame, photons)
            try:
                p = _read_head_pose(lead)
            except Exception:
                p = None
        self._late_shift_apply(p, lead)

    def _late_shift_apply(self, p, lead):
        """姿勢 p (先読み lead で予測したもの) から、ずらし量を計算して遠いオーバーレイを動かす (描く側 / 'full' の別スレッドの両方から)。"""
        ref = self._shift_ref
        if p is None or ref is None:
            return
        e = self._mid(self.depth.eyes_from(tuple(float(v) for v in p[0]), p[1], self.stereo))
        fc, k = self._far_geom()
        eo = self.depth.eye_offset
        z_virtual = self.z + eo[2] - (max(eo[2], HudDepth.NEAR_LIMIT) + self.depth.distance)
        if e[2] - z_virtual < HudDepth.NEAR_LIMIT:
            return
        lim = float(C.HUD_LATE_SHIFT_MAX_M)
        if float(C.HUD_TEXTURE_FREEZE_HZ or 0.0) > 0.0:
            lim = max(lim, float(C.HUD_TEXTURE_FREEZE_SHIFT_MAX_M))   # 絵を絞っている間は絵が古いので、大きくずらす
        fz = fc[2]
        if self._fixed_ref_on():
            lim = max(lim, float(C.HUD_FIXED_REF_SHIFT_MAX_M))        # 0.1.13: 基準の目からの差を全部ずらすので大きめ
            if C.HUD_FIXED_REF_FOLLOW_Z:
                # 頭の前後の動きに合わせてオーバーレイも前後へ (目からの距離が変わらない = 見た目の大きさが変わらない)。
                # 虚像も同じだけ前後するとみなす (keep_size と同じ)。板より手前 (板の 2cm 奥まで) には出さない
                dz = _hud_clamp(e[2] - ref[2], -lim, min(lim, self.z - 0.02 - fc[2]))
                fz = fc[2] + dz
                z_virtual += dz
        r = 1.0 - (e[2] - fz) / (e[2] - z_virtual)
        dx = _hud_clamp((e[0] - ref[0]) * r, -lim, lim)
        dy = _hud_clamp((e[1] - ref[1]) * r, -lim, lim)
        m = openvr.HmdMatrix34_t()
        m.m[0][0] = m.m[1][1] = m.m[2][2] = 1.0
        m.m[0][3], m.m[1][3], m.m[2][3] = fc[0] + dx, fc[1] + dy, fz
        self._fn_transform(self._h_far, openvr.TrackingUniverseSeated, openvr.byref(m))
        self._shift_now = (dx, dy)
        if HUD_JITTER_CSV.on:
            HUD_JITTER_CSV.row('shift', eye_x_mm=e[0] * 1000.0, eye_y_mm=e[1] * 1000.0, ref_x_mm=ref[0] * 1000.0,
                               ref_y_mm=ref[1] * 1000.0, dx_mm=dx * 1000.0, dy_mm=dy * 1000.0, lead_ms=lead * 1000.0)
        now = time.time()
        gap = now - self._shift_t if self._shift_t else 0.0
        self._shift_t = now
        if self._stats_sec > 0:
            st = self._st
            if gap < 1.0:
                st['sh_gap'] = max(st.get('sh_gap', 0.0), gap)       # ずらしの更新が止まった最長の時間 (CPU が重いと伸びる)
                st['sh_gap10'] = st.get('sh_gap10', 0) + (1 if gap > 0.010 else 0)
            st['sh_n'] = st.get('sh_n', 0) + 1
            st['sh_max'] = max(st.get('sh_max', 0.0), math.sqrt(dx * dx + dy * dy))

    def _shift_lead(self, frame, photons):
        """
        ずらしの予測の先読み [秒]。HUD_LATE_SHIFT_VSYNC_TARGET なら「今書いた位置を SteamVR が使う画面が光る時刻」まで:
        次の vsync の HUD_LATE_SHIFT_RUNNING_START_SEC 前より前なら次の vsync、過ぎていればその次 (+ vsync から光るまで)。
        """
        lead = None
        if C.HUD_DISPLAY_PREDICT_SEC is not None:
            lead = float(C.HUD_DISPLAY_PREDICT_SEC)
        elif C.HUD_LATE_SHIFT_VSYNC_TARGET:
            try:
                r = _hud_vrsystem().getTimeSinceLastVsync()
                if isinstance(r, tuple) and r[0]:
                    to_v = frame - float(r[1]) % frame
                    if to_v < float(C.HUD_LATE_SHIFT_RUNNING_START_SEC):
                        to_v += frame
                    lead = to_v + photons
            except Exception:
                lead = None
        if lead is None:
            lead = 0.5 * frame + photons
        return max(0.0, min(0.1, lead + float(C.HUD_DEPTH_PREDICT_EXTRA_SEC)))

    def _late_shift_reset(self):
        """ずらしを使わなくなったら、遠いオーバーレイを元の位置に戻す。"""
        self._shift_resolve(force=True)
        self._shift_ref = None
        if self._shift_now is not None:
            self._shift_now = None
            if self._h_far is not None:
                fc, k = self._far_geom()
                self._place_one(self._h_far, fc, self.plate_w * self.mpp * k)

    def _clear_gl_errors(self, what):
        """
        SteamVR はテクスチャを受け取るとき、こちらの GL の環境で処理をする。そこで出た GL エラーが残っていると、
        次のこちらの GL 呼び出しのエラーに見えてしまうので、ここで取り除く (最初の1回だけ表示)。
        """
        codes = (getattr(self._gfx, 'submit_errors', None) or []) + self._gfx.drain_errors()
        self._gfx.submit_errors = []
        if codes and not self._gl_err_reported:
            self._gl_err_reported = True
            print(T('log.hud.hudwarning.16', what=what, codes=codes))

    # ---------------------------------------------------------------- 部品(層)の絵
    def _render_indicator(self, key):
        bar_h, yaw_x, yaw_y, cross_x, cross_y, pov, yellow = key
        g = self.layout.ind
        img = Image.new('RGBA', g.size, (0, 0, 0, 0))
        if g.panel_img is not None:
            img.alpha_composite(g.panel_img, dest=g.panel_xy)
        p = g.glow_pad
        _hud_blit_ko(img, g.frame_g, (g.frame_xy[0] - p, g.frame_xy[1] - p))
        if bar_h > 0:
            _hud_blit_ko(img, self._bar_sprite(bar_h, yellow), (g.bar_x0 - p, g.bar_y1 - bar_h - p))
        if pov and g.pov_g is not None:
            _hud_blit_ko(img, g.pov_g, (g.pov_xy[0] - p, g.pov_xy[1] - p))
        _hud_blit_ko(img, g.yaw_g, (yaw_x - p, yaw_y - p))
        _hud_blit_ko(img, g.cross_g, (cross_x - p, cross_y - p))
        return img

    def _bar_sprite(self, bar_h, yellow):
        """スロットルバー (にじみ付き)。高さごとに作って使い回す。"""
        key = (bar_h, bool(yellow))
        img = self._bar_cache.get(key)
        if img is None:
            rgb = tuple(C.HUD_BAR_COLOR_YELLOW) if yellow else tuple(self.assets.bar_color)
            img = hud_glow(Image.new('RGBA', (self.layout.ind.bar_w, bar_h), rgb[:3] + (255,)))
            if len(self._bar_cache) > 1024:
                self._bar_cache.clear()
            self._bar_cache[key] = img
        return img

    def _render_row(self, index, color, texts=None):
        key = (index, color, texts)
        if key in self._row_img:
            return self._row_img[key]
        row = self.rows[index]
        geo = self.layout.row_geo[index]
        art = self.assets.row_art(row, color, self.layout.mult.get('notice', 1.0), texts)
        img = Image.new('RGBA', geo.size, (0, 0, 0, 0))
        ax = (geo.size[0] - art.width) // 2
        if geo.margin > 0:
            bb = art.getchannel('A').getbbox() if (row.get('part_on') or row.get('panel_fit')) else None   # 0.1.61: panel_fit = 文字の幅だけ
            if bb is not None:
                # 0.1.42: 部品ごとの 'on' がある段は、見えている部品の幅だけ薄板を敷く (空けてある場所は暗くしない)
                x0 = max(0, ax + bb[0] - geo.margin)
                x1 = min(geo.size[0], ax + bb[2] + geo.margin)
                img.alpha_composite(Image.new('RGBA', (max(1, x1 - x0), geo.size[1]), self.layout.panel_rgba), dest=(x0, 0))
            else:
                img.alpha_composite(Image.new('RGBA', geo.size, self.layout.panel_rgba))
        # 段の大きさはレイアウト時 (確保した幅) に決めてある。絵はその真ん中に置く
        _hud_blit_ko(img, art, (ax, (geo.size[1] - art.height) // 2))
        if len(self._row_img) > 256:
            self._row_img.clear()
        self._row_img[key] = img
        return img

    # ---------------------------------------------------------------- デバッグログの層
    LOG_MODE_OF_LAYER = ('normal', 'large')

    def _log_lines_of(self, serial, text, idx):
        """1回分のログを折り返した [(行, 色), ...] (通し番号と大きさごとに覚える)。"""
        r = self._log_wrap.get((serial, idx))
        if r is not None:
            return r
        color = tuple(C.HUD_LOG_COLOR)
        for word, c in C.HUD_LOG_COLOR_RULES:
            if word in text:
                color = tuple(c)
                break
        g = self.layout.logs[idx]
        try:
            lines = self.assets.fonts.wrap_line(text, g.font_px, g.text_w, max(1, int(C.HUD_LOG_WRAP_MAX)))
        except Exception:
            lines = [text[:80]]
        r = [(ln, color) for ln in lines]
        if len(self._log_wrap) > 400:
            self._log_wrap.clear()
        self._log_wrap[(serial, idx)] = r
        return r

    def _log_key(self, now, idx=0):
        """
        ログの層 idx (0 = 普通, 1 = 大きく) にいま出す行 (上から順の ((行, 色), ...))。出さなければ None。
        HUD_LOG.mode と合う層だけが行を持つ。変わったときだけ描き直す。
        """
        if idx >= len(self.layout.logs) or HUD_LOG.mode != self.LOG_MODE_OF_LAYER[idx]:
            return None
        g = self.layout.logs[idx]
        rows = []
        for serial, text in HUD_LOG.recent(now, g.n_lines, float(C.HUD_LOG_HOLD_SEC or 0.0)):
            rows.extend(self._log_lines_of(serial, text, idx))
        rows = rows[-g.n_lines:]
        return tuple(rows) if rows else None

    def show_splash(self):
        """起動時の表示 (システム名とバージョン) をもう一度出す。"""
        self._splash_t0 = time.time()

    def skip_boot(self):
        """(0.1.65) 起動の流れ (と起動時の表示) を出さずに、すぐいつもの HUD にする (engine.boot_once)。
        始めた時刻を表示の長さより前にしておくと、boot_progress は None、_splash_key も None になる。"""
        self._splash_t0 = time.time() - max(0.0, float(C.HUD_SPLASH_SEC or 0.0)) - 1.0

    def boot_progress(self, now=None):
        """(0.1.62) 起動の流れの進み具合 0〜1 (1 未満の間だけ)。流れが済んだ・使わないときは None。主スレッドからも読む。"""
        if not C.HUD_BOOT_SEQUENCE or self.layout.splash is None or not C.HUD_SPLASH_SEC or float(C.HUD_SPLASH_SEC) <= 0:
            return None
        t0 = self._splash_t0
        if t0 is None:
            return 0.0
        p = ((now or time.time()) - t0) / float(C.HUD_SPLASH_SEC)
        return p if p < 1.0 else None

    def _boot_logo_alpha(self, p):
        """(0.1.62) 起動の流れのロゴの濃さ 0〜1。"""
        a0, a1 = float(C.HUD_BOOT_LOGO_IN[0]), max(float(C.HUD_BOOT_LOGO_IN[0]) + 1e-3, float(C.HUD_BOOT_LOGO_IN[1]))
        full = min(0.999, float(C.HUD_BOOT_BAR_FULL))
        if p < a0:
            return 0.0
        if p < a1:
            return hud_ease((p - a0) / (a1 - a0), C.HUD_BOOT_EASE)          # 0.1.65: 出るときは ease-out
        if p < full:
            return 1.0
        return self._boot_fade_out(p)

    def _boot_fade_out(self, p):
        """(0.1.65) バーが満タンになってから (HUD_BOOT_BAR_FULL〜1) の、ロゴとバーの濃さ 1〜0。消えるときも ease-out
        (最初に大きく薄くなり、最後はゆっくり消える)。HUD_BOOT_EASE = None なら 0.1.64 までの直線。"""
        full = min(0.999, float(C.HUD_BOOT_BAR_FULL))
        return max(0.0, 1.0 - hud_ease((p - full) / (1.0 - full), C.HUD_BOOT_EASE))

    def _bootbar_key(self, p):
        """(0.1.62) バーの (伸びの段階, 濃さの段階)。None = 出さない。"""
        if p is None or self.layout.bootbar is None:
            return None
        full = min(0.999, max(0.01, float(C.HUD_BOOT_BAR_FULL)))
        n = max(2, int(C.HUD_BOOT_BAR_STEPS))
        fill = int(min(n, math.floor(p / full * n)))
        a = 1.0 if p < full else self._boot_fade_out(p)                   # 0.1.65: ロゴと同じ曲線で消す
        step = int(math.ceil(a * 20))
        return (fill, step) if step > 0 else None

    def _render_bootbar(self, key):
        """(0.1.62) 起動の流れのバー: 枠と、進んだ分の塗り。"""
        fill, step = key
        w, h = self.layout.bootbar.size
        img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = tuple(C.HUD_SPLASH_COLOR[:3])
        pa = int(round(255 * _hud_clamp(C.HUD_SPLASH_PANEL_ALPHA, 0.0, 1.0)))
        if pa > 0:
            d.rectangle([0, 0, w - 1, h - 1], fill=tuple(C.HUD_PANEL_COLOR[:3]) + (pa,))
        lw = max(1, h // 6)
        d.rectangle([0, 0, w - 1, h - 1], outline=c + (255,), width=lw)
        n = max(2, int(C.HUD_BOOT_BAR_STEPS))
        x1 = int(round((w - 2 * lw - 2) * fill / float(n)))
        if x1 > 0:
            d.rectangle([lw + 1, lw + 1, lw + x1, h - lw - 2], fill=c + (255,))
        return img if step >= 20 else hud_fade_by(img, step / 20.0)

    def _splash_key(self, now):
        """起動時の表示の濃さ (0～20 の段階)。None = 出さない。"""
        if self.layout.splash is None:
            return None
        if self._splash_t0 is None:
            self._splash_t0 = now
        p = self.boot_progress(now)
        if C.HUD_BOOT_SEQUENCE:                 # 0.1.62: 起動の流れ (途中で出て、バーが満タンのあと消える)
            if p is None:
                return None
            step = int(math.ceil(self._boot_logo_alpha(p) * 20))
            return step if step > 0 else 0    # 0 = まだ出さない (流れの途中)
        left = float(C.HUD_SPLASH_SEC) - (now - self._splash_t0)
        if left <= 0.0:
            return None
        fade = max(0.0, float(C.HUD_SPLASH_FADE_SEC))
        a = 1.0 if (fade <= 0.0 or left >= fade) else left / fade
        step = int(math.ceil(a * 20))
        return step if step > 0 else None

    def _log_line_art(self, text, color, idx):
        key = (text, color, idx)
        img = self._log_art.get(key)
        if img is None:
            g = self.layout.logs[idx]
            img = self.assets.fonts.render_line(text, color, g.font_px, g.pitch)
            img = hud_glow(img, C.HUD_LOG_OPACITY) if C.HUD_LOG_GLOW else hud_fade(img, C.HUD_LOG_OPACITY)
            if len(self._log_art) > 256:
                self._log_art.clear()
            self._log_art[key] = img
        return img

    def _render_log(self, rows, idx=0):
        """ログの層の絵。行は下詰め (いちばん下 = いちばん新しい行)。"""
        g = self.layout.logs[idx]
        img = Image.new('RGBA', g.size, (0, 0, 0, 0))
        tx, ty = g.text_xy
        first = g.n_lines - len(rows)
        arts = [self._log_line_art(t, c, idx) for t, c in rows]
        pa = int(round(255 * _hud_clamp(C.HUD_LOG_PANEL_ALPHA, 0.0, 1.0)))
        if g.panel_m > 0 and pa > 0:
            # 行ごとの薄板 (重なっても濃くならないよう、形を1枚のマスクに描いてから敷く)
            mask = Image.new('L', g.size, 0)
            d = ImageDraw.Draw(mask)
            m = g.panel_m
            for i, a in enumerate(arts):
                w = min(g.text_w, a.width - 2 * g.glow_pad)
                y0 = ty + (first + i) * g.pitch
                d.rectangle([tx - m, y0 - m, tx + w + m - 1, y0 + g.pitch + m - 1], fill=pa)
            panel = Image.new('RGBA', g.size, tuple(C.HUD_PANEL_COLOR[:3]) + (0,))
            panel.putalpha(mask)
            img.alpha_composite(panel)
        for i, a in enumerate(arts):
            _hud_blit_ko(img, a, (tx - g.glow_pad, ty + (first + i) * g.pitch - g.glow_pad))
        return img

    def _indicator_key(self, throttle, pitch, roll, yaw, pov, yellow):
        g = self.layout.ind
        t = _hud_clamp(throttle, 0.0, 1.0)
        yaw = _hud_clamp(yaw, -1.0, 1.0) * C.HUD_YAW_SIGN
        roll = _hud_clamp(roll, -1.0, 1.0) * C.HUD_ROLL_SIGN
        pitch = _hud_clamp(pitch, -1.0, 1.0) * C.HUD_PITCH_SIGN
        return (int(round(g.bar_inner_h * t)),
                int(round(g.box_cx + yaw * g.travel_x - g.yaw.width / 2.0)),
                int(round(g.box_cy - g.yaw.height / 2.0)),
                int(round(g.box_cx + roll * g.travel_x - g.cross.width / 2.0)),
                int(round(g.box_cy - pitch * g.travel_y - g.cross.height / 2.0)),
                bool(pov), bool(yellow))

    def _refresh_layers(self, ind_key, board_key, log_key=None, splash_key=None, bar_key=None):
        """変わった層だけ作り直し、書き換える範囲(四角)を返す。"""
        rects = []
        hide = getattr(self, '_boot_hide', False)       # 0.1.62: 起動の流れの途中はゲージ・段・文字を出さない
        for L in self._layers:
            if L.kind == 'indicator':
                vis, key = not hide, ind_key
            elif L.kind == 'row':
                key = board_key[L.index]
                vis = key[0] and not hide
            elif L.kind == 'bootbar':
                vis, key = bar_key is not None, bar_key
            elif L.kind == 'log':
                key = log_key[L.index] if log_key else None
                vis = key is not None
            elif L.kind == 'splash':
                vis, key = splash_key is not None, splash_key
            else:
                vis, key = not hide, None
            state = (vis, key)
            if state == L.state:
                continue
            if not vis:
                L.img = None
            elif L.kind == 'indicator':
                L.img = self._render_indicator(key)
            elif L.kind == 'row':
                L.img = self._render_row(L.index, key[1], key[2])
            elif L.kind == 'log':
                L.img = self._render_log(key, L.index)
            elif L.kind == 'splash':
                L.img = L.static_img if key >= 20 else hud_fade_by(L.static_img, key / 20.0)
            elif L.kind == 'bootbar':
                L.img = self._render_bootbar(key)
            else:
                L.img = L.static_img
            if L.rect is not None:
                rects.append(L.rect)
            if vis and L.img is not None:
                L.rect = (L.base[0], L.base[1], L.base[0] + L.img.width, L.base[1] + L.img.height)
                rects.append(L.rect)
            else:
                L.rect = None
            L.state = state
        return rects

    def _recomposite(self, rects):
        """rects を覆う範囲だけ、全部の層から合成し直して素材テクスチャに書く。"""
        rx0 = max(0, min(r[0] for r in rects))
        ry0 = max(0, min(r[1] for r in rects))
        rx1 = min(self.plate_w, max(r[2] for r in rects))
        ry1 = min(self.plate_h, max(r[3] for r in rects))
        if rx1 <= rx0 or ry1 <= ry0:
            return False
        out = Image.new('RGBA', (rx1 - rx0, ry1 - ry0), (0, 0, 0, 0))
        for L in self._layers:
            if L.rect is None or L.img is None:
                continue
            lx0, ly0, lx1, ly1 = L.rect
            ix0, iy0, ix1, iy1 = max(lx0, rx0), max(ly0, ry0), min(lx1, rx1), min(ly1, ry1)
            if ix1 <= ix0 or iy1 <= iy0:
                continue
            out.alpha_composite(L.img.crop((ix0 - lx0, iy0 - ly0, ix1 - lx0, iy1 - ly0)),
                                dest=(ix0 - rx0, iy0 - ry0))
        self._upload_region(out, rx0, ry0)
        return True

    # ---------------------------------------------------------------- 毎フレーム
    def update_hud_state(self, throttle_val=0.0, pitch_val=0.0, roll_val=0.0, yaw_val=0.0,
                         bmark_pressed=False, cece27_toggle=False, pov_mode=False, force=False,
                         signals=None, buttons=None, values=None):
        """
        入力値と信号を受け取って HUD を更新する (Joystick.update() から毎フレーム呼ばれる)。
          signals : {'sig:...': bool} 追加の信号
          buttons : {vJoyボタン番号: bool}  → 'vbtn:番号' の信号になる
          values  : {'名前': 値} 通知の段の 'text_fn' に渡す値 (例 'cruise_power')
        専用スレッドで描いているときは、値を預けるだけですぐ戻る (描くのはスレッド側)。
        """
        if not self.initialized:
            return
        if not self._visible:
            if self._thread is None:
                self._panel_flush()            # 0.1.62: 隠していてもパネルは動かす (スレッドで描くときはスレッド側)
            return
        args = (throttle_val, pitch_val, roll_val, yaw_val, bmark_pressed, cece27_toggle, pov_mode,
                dict(signals) if signals else None, dict(buttons) if buttons else None,
                dict(values) if values else None)
        if self._thread is not None:
            with self._lock:
                self._pending = args
                self._pending_force = self._pending_force or force
            return
        self._apply(args, force)

    # ---------------------------------------------------------------- 専用スレッド
    def _start_thread(self):
        """GL の環境をこのスレッドから外し、描画専用のスレッドに渡す。"""
        self._gfx.detach()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._thread_main, name='hud_render')
        self._thread.daemon = True
        self._thread.start()
        self._pose_thread = threading.Thread(target=self._pose_thread_main, name='hud_pose')
        self._pose_thread.daemon = True
        self._pose_thread.start()

    def _pose_thread_main(self):
        """
        0.1.9 (検証用): HUD_POSE_THREAD の間、約 HUD_POSE_THREAD_INTERVAL_SEC ごとに頭の位置を2通りに予測して
        self._pose_latest = (計算した時刻, 絵用の姿勢, ずらし用の姿勢, ずらしの先読み) に入れる (タプルの代入なので途中の値は見えない)。
        絵用 = _display_predict_sec() 先、ずらし用 = _shift_lead() 先 (描く側で読むときと同じ先読み)。GL は使わない。
        """
        _hud_fine_timer()
        if C.HUD_THREAD_HIGH_PRIORITY:
            _hud_raise_thread_priority()
        err = 0
        while not self._stop.is_set():
            if not C.HUD_POSE_THREAD:
                self._pose_latest = None
                self._pose_full = None
                time.sleep(0.005)
                continue
            try:
                try:
                    frame, photons = _hud_display_timing()
                except Exception:
                    frame, photons = 1.0 / 90.0, 0.011
                p_tex = _read_head_pose(self._display_predict_sec())
                lead = self._shift_lead(frame, photons)
                p_shift = _read_head_pose(lead)
                if p_tex is not None and p_shift is not None:
                    self._pose_latest = (time.time(), p_tex, p_shift, lead)
                    if C.HUD_POSE_THREAD == 'full' and self._hybrid_on():
                        # 0.1.11 'full': 写し方 (視差・拡大縮小) とずらしもここで計算する。描く側はこの値を読むだけ
                        head = tuple(float(v) for v in p_tex[0])
                        self.depth.head, self.depth.rot = head, p_tex[1]
                        self.depth._refresh_eyes()
                        eyes_now = self.depth.eyes_from(head, p_tex[1], self.stereo)
                        maps = self._eye_maps(eyes_now, self._shown_dir or eyes_now)
                        self._pose_full = (time.time(), maps, self._mid(eyes_now))
                        if self._late_shift_on():
                            self._late_shift_apply(p_shift, lead)
                    else:
                        self._pose_full = None
            except Exception as e:
                err += 1
                if err <= 3:
                    print(T('log.hud.huderror.08', exc=type(e).__name__, e=e))
            time.sleep(max(0.0005, float(C.HUD_POSE_THREAD_INTERVAL_SEC)))

    def _pose_full_fresh(self):
        """0.1.11 'full' で、別スレッドの新しい計算結果 (時刻, 写し方, 絵を作った目) があればそれ、無ければ None。"""
        if C.HUD_POSE_THREAD != 'full':
            return None
        lf = getattr(self, '_pose_full', None)
        if lf is None or time.time() - lf[0] > float(C.HUD_POSE_THREAD_MAX_AGE_SEC):
            return None
        return lf

    def _pose_from_thread(self):
        """HUD_POSE_THREAD で、別スレッドの新しい計算結果があればそれ (タプル)、無ければ None (呼ぶ側がその場で読む)。"""
        if not C.HUD_POSE_THREAD:
            return None
        lp = getattr(self, '_pose_latest', None)
        if lp is None or time.time() - lp[0] > float(C.HUD_POSE_THREAD_MAX_AGE_SEC):
            return None
        return lp

    def _thread_main(self):
        _hud_fine_timer()
        if C.HUD_THREAD_HIGH_PRIORITY:
            _hud_raise_thread_priority()
        self._gfx.make_current()
        print(T('log.hud.hud.30', v1=self._draw_mode_text()))
        last = None
        while not self._stop.is_set():
            if self._hybrid_on():
                # 'hybrid': 2ms ごとにゲームの新しいフレームを確かめ (予約だけ)、vsync ごとに1回描く
                # 'display': ゲームは見ず、vsync ごとに SteamVR が画面を作る直前に1回描く
                now = time.time()
                if self._next_tick <= 0.0:
                    self._next_tick = self._hybrid_next_tick()
                if self._display_on() and C.HUD_DISPLAY_CONTINUOUS:
                    # 描き続ける: 間隔ごとに最新の予測で描いて渡す (SteamVR は画面を作る瞬間の最新の1枚を使う)
                    time.sleep(max(0.0005, float(C.HUD_DISPLAY_INTERVAL_SEC)))
                    if self._late_shift_on():
                        self._late_shift_update()          # 描く前にもずらしを最新に (コピー待ちの切り替えもここで見る)
                    if self._stats_sec > 0:
                        if self._comp_watch is None:
                            self._comp_watch = _HudCompositorWatch()
                        self._comp_watch.poll()            # SteamVR の合成自身が間に合っているか (統計)
                    self._next_tick = time.time()
                elif self._display_on():
                    time.sleep(max(0.0002, self._next_tick - now))
                else:
                    time.sleep(max(0.0005, min(float(C.HUD_GAME_POSE_POLL_SEC), self._next_tick - now)))
                    self._hybrid_poll()
                if time.time() < self._next_tick:
                    continue
                self._next_tick = self._hybrid_next_tick()
            elif _HUD_POSE.source == 'game':
                w = float(C.HUD_GAME_POSE_POLL_SEC)                          # ゲームの新しいフレームを待つ (姿勢が変われば描き直す)
                nxt = self._sync_next_time()
                if nxt is not None:
                    w = min(w, nxt - time.time())                          # 予約の時刻にも起きる
                time.sleep(max(0.0005, w))
            else:
                _hud_wait_next_frame()
            with self._lock:
                args, force = self._pending, self._pending_force
                self._pending_force = False
            if args is None:
                args = last
            if args is None:
                continue
            last = args
            if self._visible:
                self._apply(args, force)
            else:
                self._panel_flush()            # 0.1.62: HUD を隠していても (エンジン停止) パネルの選びとスティックの点は描く (本人 12-06)
        try:
            self._gfx.detach()
        except Exception:
            pass

    # ---------------------------------------------------------------- (0.1.37) パネル (段階 4)
    # パネルの絵は主スレッドが PIL で描き、panel_request で渡す。描画スレッド (GL の文脈を持つ側) が次の描画のときに
    # GL のテクスチャに上げ、HUD と同じ setOverlayTexture で渡す。届いたときだけ上げる (毎フレームは何もしない)。
    # 0.1.36 の SetOverlayRaw は途中から error 23 (RequestFailed) を返し続けたので、HUD と同じ仕組みにそろえた。
    def panel_stick(self, side, x, y, on=True):
        """(0.1.61) 主スレッドから: パネル side のスティックの位置 (-1〜1、右 +・上 +)。描画スレッドが点 (◎) をパネルの絵に重ねる。"""
        with self._lock:
            if getattr(self, '_panel_stick_req', None) is None:
                self._panel_stick_req = {}
            self._panel_stick_req[side] = (float(x), float(y), bool(on))

    def _panel_dot_image(self):
        """(0.1.61) 点の絵 (◎: 外の輪 + 中の塗り)。"""
        n = 64
        img = Image.new('RGBA', (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        col = tuple(C.PANEL_STICK_DOT_COLOR)
        d.ellipse([2, 2, n - 3, n - 3], outline=col, width=6)
        d.ellipse([n * 0.3, n * 0.3, n * 0.7 - 1, n * 0.7 - 1], fill=col)
        return img

    def _panel_compose(self, side, p):
        """(0.1.61) 描画スレッドで: パネルの絵 (p['tex']) とスティックの点 (◎) を、HUD と同じく出力のテクスチャ (FBO) に描いて渡す。
        点を別のオーバーレイにすると、同じ面の上で 2 枚が重なって矢印がちらついた (ユーザー 2026-12-04) ので、1 枚の絵にまとめる。
        絵か点の位置が変わったときだけ描く。出力は 2 枚を交互に使う (SteamVR が読んでいる最中の絵に描かない)。
        出力が作れない環境では、0.1.60 までと同じく絵をそのまま渡す (点は出ない)。"""
        if not p['shown'] or p.get('ver') is None:
            return
        st = (getattr(self, '_panel_stick_req', None) or {}).get(side)
        S = p['size'][1]
        asp = max(1.0, float(p.get('texel_aspect', 1.0)))
        dot = None
        if st is not None and st[2]:
            x, y = max(-1.0, min(1.0, st[0])), max(-1.0, min(1.0, st[1]))
            mag = math.hypot(x, y)
            if mag > 1.0:
                x, y = x / mag, y / mag
            r = S * 0.11 * float(C.PANEL_STICK_DOT_RANGE)           # 中心の円の半径 = 絵の高さの 0.11 (draw_panel_image の r_in)
            d = S * float(C.PANEL_STICK_DOT_SIZE)
            cx, cy = p['size'][0] / 2.0 + x * r / asp, S / 2.0 - y * r   # 絵は横に 1/asp に縮めてある (テクセルの縦横比で戻る)
            dot = (round(cx * 2) / 2.0, round(cy * 2) / 2.0, round(d / asp, 1), round(d, 1))
        key = (p['ver'], dot)
        if key == p.get('composed'):
            return
        gfx = self._gfx
        if p.get('outs') is None:
            try:
                p['outs'] = [gfx.new_output(p['size'][0], p['size'][1]) for _ in range(2)]
                p['ots'] = []
                for out in p['outs']:
                    ts = openvr.Texture_t()
                    ts.handle = int(gfx.output_texture(out))
                    ts.eType = gfx.texture_type
                    ts.eColorSpace = openvr.ColorSpace_Auto
                    p['ots'].append(ts)
                p['oi'] = 0
            except Exception as e:
                print(T('log.hud.panelwarning.01', exc=type(e).__name__, e=e))
                p['outs'] = False
        if not p['outs']:
            if p.get('composed') is None or p['composed'][0] != p['ver']:
                err = gfx.submit(self._fn_texture, p['h'], p['ts'])
                if err:
                    print(T('log.hud.panelwarning.02', side=side, err=err))
            p['composed'] = (p['ver'], None)
            return
        if getattr(self, '_panel_dot_tex', None) is None:
            img = self._panel_dot_image()
            self._panel_dot_tex = gfx.new_texture(img.size[0], img.size[1])
            gfx.upload(self._panel_dot_tex, img, 0, 0, img.size[1])
        p['oi'] = 1 - p['oi']
        out = p['outs'][p['oi']]
        W, H = p['size']
        gfx.begin_output(out, W, H, W, H, 1)
        gfx.set_eye(0)
        gfx.draw_textured(p['tex'], 0, 0, W, H)
        if dot is not None:
            cx, cy, dw, dh = dot
            gfx.draw_textured(self._panel_dot_tex, cx - dw / 2.0, cy - dh / 2.0, cx + dw / 2.0, cy + dh / 2.0, blend=True)
        gfx.end_output(out)
        gfx.finish()                                     # 描き終えてから渡す (小さい絵なので待ちは短い)
        err = gfx.submit(self._fn_texture, p['h'], p['ots'][p['oi']])
        if err:
            print(T('log.hud.panelwarning.03', side=side, err=err))
        p['composed'] = key

    def panel_request(self, side, img, pos=None, width_m=None, tilt_deg=0.0, texel_aspect=1.0):
        """主スレッドから: パネルの絵 (PIL の RGBA) を渡す。img = None で隠す。(0.1.52) tilt_deg = 傾き [度]。
        (0.1.61) texel_aspect = テクセルの縦横比 (横長のパネル。width_m は横長にした後の幅)。"""
        with self._lock:
            if getattr(self, '_panel_req', None) is None:
                self._panel_req = {}
            self._panel_req[side] = (img, pos, width_m, tilt_deg, texel_aspect)

    def _panel_flush(self):
        """描画スレッドで: 届いたパネルの絵を GL のテクスチャに上げて渡す。テクスチャの大きさはパネルごとに同じ。"""
        req = getattr(self, '_panel_req', None)
        if getattr(self, '_panels', None) is None:
            self._panels = {}
        try:
            if req:
                self._panel_flush_req(req)
        finally:
            for side, p in list(self._panels.items()):  # 0.1.61: パネルの絵とスティックの点 (◎) を 1 枚に描いて渡す (変わったときだけ)
                try:
                    self._panel_compose(side, p)
                except Exception as e:
                    if not getattr(self, '_panel_dot_warned', False):
                        self._panel_dot_warned = True
                        print(T('log.hud.panelwarning.04', exc=type(e).__name__, e=e))

    def _panel_flush_req(self, req):
        """(0.1.61) _panel_flush の、届いたパネルの絵を上げる部分。"""
        with self._lock:
            items = list(req.items())
            req.clear()
        for side, (img, pos, width_m, tilt_deg, texel_aspect) in items:
            p = self._panels.get(side)
            try:
                if img is None:
                    if p is not None and p['shown']:
                        self.vroverlay.hideOverlay(p['h'])
                        p['shown'] = False
                    continue
                if p is None:
                    key = ('steam_vr_joystick_panel_' + side).encode('ascii')
                    result, h = self.vroverlay.createOverlay(key, key)
                    if result != 0:
                        raise RuntimeError("createOverlay failed with code {}".format(result))
                    tex = self._gfx.new_texture(img.size[0], img.size[1])
                    ts = openvr.Texture_t()
                    ts.handle = int(tex)
                    ts.eType = self._gfx.texture_type
                    ts.eColorSpace = openvr.ColorSpace_Auto
                    p = {'h': h, 'tex': tex, 'ts': ts, 'shown': False, 'place': None, 'size': img.size}
                    self._panels[side] = p
                    self._set_sort_order(h, int(C.HUD_OVERLAY_SORT_ORDER) + 2)
                if img.size != p['size']:
                    img = img.resize(p['size'])
                if pos is not None and (pos, width_m, tilt_deg) != p['place']:
                    self._place_one(p['h'], pos, width_m, tilt_deg)
                    p['place'] = (pos, width_m, tilt_deg)
                if texel_aspect != p.get('texel_aspect', 1.0):          # 0.1.61: 横長のパネル
                    try:
                        self.vroverlay.setOverlayTexelAspect(p['h'], float(texel_aspect))
                    except Exception as e:
                        print(T('log.hud.panelwarning.05', e=e))
                    p['texel_aspect'] = texel_aspect
                self._gfx.upload(p['tex'], img, 0, 0, p['size'][1])
                p['ver'] = (p.get('ver') or 0) + 1              # 0.1.61: 渡すのは _panel_compose (点を重ねて)
                if not p['shown']:
                    self.vroverlay.showOverlay(p['h'])
                    p['shown'] = True
                getattr(self, '_panel_retry', {}).pop(side, None)
            except Exception as e:
                print(T('log.hud.panelwarning.06', side=side, exc=type(e).__name__, e=e))
                # 0.1.63 (本人 12-08 実機: プロファイルを切り替えると右パネルが出ないことがあった): 失敗した絵は捨てずに
                # 次の描画でもう一度上げる (新しい絵が届いていればそちら)。同じ側は続けて 10 回まで。
                if not hasattr(self, '_panel_retry'):
                    self._panel_retry = {}
                n = self._panel_retry.get(side, 0) + 1
                self._panel_retry[side] = n
                if n <= 10:
                    with self._lock:
                        req.setdefault(side, (img, pos, width_m, tilt_deg, texel_aspect))
                    if p is not None:
                        p['place'] = None

    def _panel_close(self):
        for p in (getattr(self, '_panels', None) or {}).values():
            for out in (p.get('outs') or []):                  # 0.1.61: 点を重ねる出力
                try:
                    self._gfx.delete_output(out)
                except Exception:
                    pass
            try:
                self.vroverlay.destroyOverlay(p['h'])
            except Exception:
                pass
            try:
                self._gfx.delete_texture(p['tex'])
            except Exception:
                pass
        self._panels = {}
        if getattr(self, '_panel_dot_tex', None) is not None:
            try:
                self._gfx.delete_texture(self._panel_dot_tex)
            except Exception:
                pass
            self._panel_dot_tex = None

    def _apply(self, args, force=False):
        """1回分の描画 (どちらのスレッドからでも同じ)。"""
        try:
            self._gfx.drain_errors()           # 0.1.63: 前の 1 回で残った GL エラーを、今回の呼び出しの失敗に見せない
        except Exception:
            pass
        self._panel_flush()                    # 0.1.37: パネルの絵が届いていれば上げる
        (throttle_val, pitch_val, roll_val, yaw_val, bmark_pressed, cece27_toggle, pov_mode,
         signals, buttons, values) = args
        now = time.time()
        if self._mode_req:
            try:
                self._switch_mode()
                force = True
            except Exception as e:
                print(T('log.hud.huderror.09', exc=type(e).__name__, e=e))

        sig = {'sig:always': True, 'sig:font_test': font_test_visible(),
               'sig:left_app_menu': bool(bmark_pressed), 'sig:cece27': bool(cece27_toggle),
               'sig:pov_mode': bool(pov_mode)}
        if values:
            self._values.update(values)
        self._values.setdefault('throttle', throttle_val)
        if signals:
            sig.update(signals)
        if buttons:
            for n, s in buttons.items():
                sig['vbtn:{}'.format(n)] = bool(s)
        self.board.set_signals(sig)
        # 段ごとに (出ているか, 色, 'text_fn' の文字)
        board_key = tuple((vis, col, hud_row_texts(self.rows[i], self._values, sig) if (vis and self.rows[i]['dynamic']) else None)
                          for i, (vis, col) in enumerate(self.board.update(now)))

        if self.debug and now - self._last_debug_time >= 1.0:
            self._last_debug_time = now
            print(T('log.hud.huddebug.01', throttle_val=throttle_val, pitch_val=pitch_val, roll_val=roll_val, yaw_val=yaw_val, board_key=board_key, head=self.depth.head, map_key=self._map_key, apply_count=self._apply_count))

        if self._thread is None and (not force) and (now - self._last_apply_time < self._min_interval):
            return

        try:
            ind_key = self._indicator_key(throttle_val, pitch_val, roll_val, yaw_val, pov_mode,
                                          self.board.is_any(C.HUD_BAR_YELLOW_WHEN))
            splash_key = self._splash_key(now)
            bp = self.boot_progress(now)                    # 0.1.62: 起動の流れ
            self._boot_hide = bp is not None and bp < float(C.HUD_BOOT_BAR_FULL)   # バーが満タンになるまで、いつもの部品は出さない
            if splash_key is not None and C.HUD_SPLASH_HIDE_LOG and bp is None:
                log_key = None
            else:
                log_key = [self._log_key(now, i) for i in range(len(self.layout.logs))]
            if splash_key == 0:
                splash_key = None
            rects = self._refresh_layers(ind_key, board_key, log_key, splash_key, self._bootbar_key(bp))
            content_changed = bool(rects) and self._recomposite(rects)
            if content_changed:
                self._src_dirty = True
            if self._shift_now is not None and not self._late_shift_on():
                self._late_shift_reset()
            if self._fbo is None:
                if content_changed or force:
                    self._submit()
            elif self._hybrid_on():
                key = self._hybrid_maps()
                redraw = content_changed or force or key != self._map_key or getattr(self, '_freeze_pending', False)
                fz = float(C.HUD_TEXTURE_FREEZE_HZ or 0.0)
                if redraw and fz > 0.0 and not force and self._late_shift_on():
                    # JIT1: 絵の描き直しを fz 回/秒に絞る (ずらしは _late_shift_update がそのまま続ける)。
                    # 絞って描かなかった変更 (ログの行など) は _freeze_pending で覚えておき、次に描ける時に描く。
                    if now - getattr(self, '_t_freeze_draw', 0.0) < 1.0 / fz:
                        self._freeze_pending = True
                        redraw = False
                if redraw:
                    self._freeze_pending = False
                    self._t_freeze_draw = now
                    self._draw_output(key)
                    self._map_key = key
                    self._submit()
                    lat = self._t_submitted - self._t_pose if self._t_pose else 0.0
                    if 0.0 <= lat < 0.1:
                        self._lat_ema = lat if self._lat_ema is None else self._lat_ema * 0.9 + lat * 0.1
                    if self._stats_sec > 0:
                        st = self._st
                        st['submits'] += 1
                        st['dl_n'] = st.get('dl_n', 0) + 1
                        st['dl_sum'] = st.get('dl_sum', 0.0) + lat
                        st['dl_max'] = max(st.get('dl_max', 0.0), lat)
                        st['fin_sum'] = st.get('fin_sum', 0.0) + self._t_finish
                        if self._display_on():
                            self._stats_vsync_check(st)
            elif self._sync_active():
                # ゲームの画面と同じ vsync に出す: 新しいフレームの写し方は予約し、時刻が来たら描いて渡す
                key = self._eye_maps()
                self._sync_new_frame(key)
                due = self._sync_release()
                if due is not None:
                    self._shown_key = due[1]
                if self._shown_key is None:
                    self._shown_key = key
                if content_changed or force or due is not None or self._shown_key != self._map_key:
                    self._draw_output(self._shown_key)
                    self._map_key = self._shown_key
                    self._submit()
                    if due is not None:
                        self._stats_record(due[2], due[3])
                    else:
                        self._st['submits'] += 1 if self._stats_sec > 0 else 0
            else:
                key = self._eye_maps()
                self._pend.clear()
                self._shown_key = None
                if content_changed or force or key != self._map_key:
                    self._draw_output(key)
                    self._map_key = key
                    self._submit()
                    self._stats_on_submit()
            self._last_apply_time = now
            self._apply_count += 1
            self._stats_maybe_print()
        except Exception as e:
            for L in self._layers:
                L.state = None
            self._map_key = None
            self._error_count += 1
            if self._error_count <= 5 or self._error_count % 200 == 0:
                print(T('log.hud.huderror.10', error_count=self._error_count, exc=type(e).__name__, e=e))

    def show(self):
        if self.initialized:
            self._content_off = False
            self._visible = True
            self._redraw_now()
            self._show_for_mode()

    def _redraw_now(self):
        """(0.1.62) 次の描画で出力を必ず描き直す (中身を消す / 戻すとき)。"""
        self._map_key = None
        with self._lock:
            self._pending_force = True

    def hide(self, keep_window=False):
        """HUD を隠す。(0.1.62) keep_window = True: オーバーレイは出したまま、中身 (文字・ゲージ・十字線) を描かず、
        覗く窓のふちの縦線 ('plate'/'fakefar' は出力に描く線、'far' は板の位置の縦線のオーバーレイ) だけ残す (エンジン停止)。"""
        if self.initialized:
            if keep_window:
                self._content_off = True
                self._visible = True
                self._redraw_now()
                self._show_for_mode()
                return
            self._content_off = False
            self._visible = False
            for h in (self._h_frame, self._h_edge, self._h_far):
                if h is not None:
                    self.vroverlay.hideOverlay(h)

    def close(self):
        th = getattr(self, '_thread', None)
        if th is not None:
            self._stop.set()
            th.join(3.0)                       # 0.1.62: HUD REBOOT 用に長めに待つ (描いている途中で GL を片付けない)
            if th.is_alive():
                print(T('log.hud.hud.31'))
                for h in (self._h_frame, self._h_edge, self._h_far) + tuple(p.get('h') for p in (getattr(self, '_panels', None) or {}).values()):
                    if self.vroverlay is not None and h is not None:
                        try:
                            self.vroverlay.destroyOverlay(h)   # 0.1.62: 残すと次の HUD が同じ名前のオーバーレイを作れない
                        except Exception:
                            pass
                self.initialized = False
                return
            self._thread = None
        pth = getattr(self, '_pose_thread', None)
        if pth is not None:
            pth.join(0.5)
            self._pose_thread = None
        try:
            for h in (self._h_frame, self._h_edge, self._h_far):
                if self.vroverlay is not None and h is not None:
                    try:
                        self.vroverlay.destroyOverlay(h)
                    except Exception:
                        pass
            self._h_frame = self._h_edge = self._h_far = self._h_main = None
            if self._gfx is not None:
                gfx = self._gfx
                try:
                    gfx.make_current()
                    self._panel_close()                # 0.1.37
                    for out in list(getattr(self, '_outs', ())):
                        gfx.delete_output(out)
                    for t in (self._tex, self._tex_edge):
                        if t is not None:
                            gfx.delete_texture(t)
                except Exception:
                    pass
                try:
                    gfx.detach()                       # 0.1.62: このスレッドから外す (次の HUD が同じ環境を使っても困らない)
                except Exception:
                    pass
                gfx.close()
                self._gfx = None
        finally:
            self.initialized = False


# --- (0.1.85) デバッグコマンドのうち HUD に関わるもの ---------------------------------------------------------------------
# 本体 (_joystick.py) の Joystick.debug_command から、名前でここへ回す。ここは HUD と HUD の設定 (C の変数) だけを触る (本体を読まない)。
# 渡されるのは hud (HudPlateOverlay、HUD を使わないときは None) と名前だけ。扱ったら True、知らない名前なら False を返す。
def hud_toggle_debug_rows():
    """HUD_DEBUG_ROWS (デバッグ用の段 = トリガーの区間・パネルの値など) を入/切 (0.1.85: 持ち主を本体から HUD の設定へ)。"""
    C.HUD_DEBUG_ROWS = not C.HUD_DEBUG_ROWS
    print(T('log.cockpit.hud.12', v1=T('log.w.cockpit.14') if C.HUD_DEBUG_ROWS else T('log.w.cockpit.15')))


def hud_toggle_dpad_debug():
    """DPAD_DEBUG_HUD (スティックと VirtualDPad の数値の段) を入/切 (0.1.85: 持ち主を本体から HUD の設定へ)。"""
    C.DPAD_DEBUG_HUD = not C.DPAD_DEBUG_HUD
    print(T('log.cockpit.dpad.01', v1=T('log.w.cockpit.16') if C.DPAD_DEBUG_HUD else T('log.w.cockpit.17')))


def _dbg_recenter(hud):
    if not C.HUD_RECENTER_ENABLED:
        print(T('log.cockpit.hud.08'))
    elif hud is not None and hasattr(hud, 'recenter_depth'):
        hud.recenter_depth()
        print(T('log.cockpit.hud.09'))


def _dbg_log_cycle(hud):
    m = HUD_LOG.cycle()
    print(T('log.cockpit.hud.10', v1={'normal': T('log.w.cockpit.09'), 'large': T('log.w.cockpit.10'), 'hidden': T('log.w.cockpit.11')}.get(m, m)))


def _dbg_log_toggle(hud):
    on = HUD_LOG.toggle()
    print(T('log.cockpit.hud.11', v1=T('log.w.cockpit.12') if on else T('log.w.cockpit.13')))


def _dbg_if_has(method, *args):
    """hud があり、method を持っているときだけ呼ぶ (HUD を使わない設定・古い HUD への守り)。"""
    def run(hud):
        if hud is not None and hasattr(hud, method):
            getattr(hud, method)(*args)
    return run


def _dbg_center_toggle(hud):
    if hud is not None and hasattr(hud, 'set_center'):
        hud.set_center('eye' if hud.center == 'low' else 'low')


def _dbg_center_nudge(sign):
    def run(hud):
        if hud is not None and hasattr(hud, 'nudge_center'):
            hud.nudge_center(float(C.HUD_CENTER_NUDGE_M) * sign)
    return run


# 名前 → 呼ぶ関数 (hud を 1 つ受ける)。tools/check_settings.py が、ここと vc_settings.DEBUG_COMMANDS の名前の食い違いを確かめる
HUD_DEBUG_COMMANDS = {
    'hud_recenter': _dbg_recenter,
    'hud_cycle_mode': _dbg_if_has('cycle_mode'),
    'hud_stats': _dbg_if_has('toggle_stats'),
    'hud_diagnose': lambda hud: hud_tracking_diagnose(),
    'hud_shift_switch_vsync': lambda hud: hud_cycle_shift_switch_vsync(),
    'hud_shift_vsync_target': lambda hud: hud_toggle_shift_vsync_target(),
    'hud_predict_down': lambda hud: hud_adjust_predict_extra(-0.002),
    'hud_predict_up': lambda hud: hud_adjust_predict_extra(0.002),
    'hud_predict_reset': lambda hud: hud_adjust_predict_extra(None),
    'hud_log_cycle': _dbg_log_cycle,
    'hud_log_toggle': _dbg_log_toggle,
    'hud_log_clear': lambda hud: HUD_LOG.clear(),
    'hud_debug_rows': lambda hud: hud_toggle_debug_rows(),
    'dpad_debug': lambda hud: hud_toggle_dpad_debug(),
    'dpad_log': lambda hud: hud_toggle_dpad_log(),
    'hud_late_shift_toggle': lambda hud: hud_toggle_late_shift(),
    'hud_texture_freeze': lambda hud: hud_cycle_texture_freeze(),
    'hud_jitter_csv': lambda hud: hud_toggle_jitter_csv(),
    'hud_pose_thread': lambda hud: hud_toggle_pose_thread(),
    'hud_fixed_ref': lambda hud: hud_toggle_fixed_ref(),
    'hud_crosshair': lambda hud: hud_toggle_crosshair(),
    'hud_position_reset': _dbg_if_has('reset_position'),
    'hud_center_toggle': _dbg_center_toggle,
    'hud_center_down': _dbg_center_nudge(-1.0),
    'hud_center_up': _dbg_center_nudge(1.0),
}


def hud_debug_command(name, hud):
    """HUD に関わるデバッグコマンド name を実行する。扱ったら True、ここにない名前なら False (呼んだ側が続きを探す)。"""
    fn = HUD_DEBUG_COMMANDS.get(name)
    if fn is None:
        return False
    fn(hud)
    return True
