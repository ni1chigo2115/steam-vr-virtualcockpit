# -*- coding: utf-8 -*-
"""
OVR_VC/vc_log.py ― ログ (HUD の中のログ・ログのファイル・二重起動の防止・VC コンソールとのつなぎ)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import json
import os
import threading
import time
from collections import deque

from OVR_VC import vc_config as C
from OVR_VC.vc_version import APP_VERSION
from OVR_VC.vc_lang import T
from OVR_VC import vc_settings


# ==============================================================================
# デバッグログ ― print した文字を HUD にも出す (コンソールの表示はそのまま)
#   HUD_LOG (HudLog) に行をためる。どのスレッドから足してもよい (ロック付き)。
#   HUD_LOG_CAPTURE_PRINT が True なら sys.stdout を _HudLogTee に差し替え、print を全部コンソール + HUD_LOG に送る。
#   HUD は描画スレッドで HUD_LOG.recent() を読み、操作インジゲータの上の 'log' 層に描く (HudPlateOverlay._log_key)。
# ==============================================================================
class HudLog(object):
    """デバッグログの行をためる (描画を知らない)。行 = (通し番号, 足した時刻, 文字)。表示の大きさ (mode) もここで持つ。"""
    MODES = ('normal', 'large', 'hidden')     # L キー (cycle) はこの順

    def __init__(self, maxlen=200):
        self._lock = threading.Lock()
        self._lines = deque(maxlen=maxlen)
        self.serial = 0
        m = str(C.HUD_LOG_START_MODE)
        self.mode = m if m in self.MODES else 'normal'     # 'normal' / 'large' / 'hidden'
        self._shown = self.mode if self.mode != 'hidden' else 'normal'   # 隠す前の表示 (toggle で戻す)
        self._forced = None                # 0.1.83: force() の前の (mode, _shown)。None = 強制していない

    def push(self, text):
        text = str(text).replace('\t', '    ').rstrip()
        if C.HUD_LOG_SHORTEN:
            text = _hud_log_shorten(text)
        if not text.strip():
            return
        with self._lock:
            self.serial += 1
            self._lines.append((self.serial, time.time(), text))

    def recent(self, now, count, hold_sec):
        """新しい方から最大 count 個 (古い順に並べて返す)。hold_sec を過ぎたものは出さない (0/None = ずっと)。"""
        out = []
        with self._lock:
            for serial, t, text in reversed(self._lines):
                if len(out) >= count:
                    break
                if hold_sec and now - t > hold_sec:
                    break
                out.append((serial, text))
        out.reverse()
        return out

    def clear(self):
        with self._lock:
            self._lines.clear()

    @property
    def visible(self):
        return self.mode != 'hidden'

    @visible.setter
    def visible(self, on):
        if on:
            self.mode = self._shown
        elif self.mode != 'hidden':
            self._shown = self.mode
            self.mode = 'hidden'

    def toggle(self):
        """隠す / 出す (出すときは隠す前の大きさ)。"""
        self.visible = not self.visible
        return self.visible

    def force(self, mode='large'):
        """(0.1.83) 案内が要る間 (ピボット計測など)、隠していても mode で出す。release() で元に戻す。何度呼んでも、元の表示は最初の 1 回だけ覚える。"""
        if self._forced is None:
            self._forced = (self.mode, self._shown)
        self.mode = mode
        if mode != 'hidden':
            self._shown = mode

    def release(self):
        """(0.1.83) force() の前の表示に戻す。強制していなければ何もしない。"""
        if self._forced is not None:
            self.mode, self._shown = self._forced
            self._forced = None

    def cycle(self):
        """普通 → 大きく → 隠す → 普通。新しい mode を返す。"""
        self.mode = self.MODES[(self.MODES.index(self.mode) + 1) % len(self.MODES)]
        if self.mode != 'hidden':
            self._shown = self.mode
        return self.mode


def _hud_log_shorten(text):
    """HUD 用に短くする (0.1.13): 括弧 () （） の中を省き、続く空白を1つにする。行頭の [HUD] などの見出しは残る。"""
    out = []
    depth = 0
    for ch in text:
        if ch in '(（':
            depth += 1
            continue
        if ch in ')）' and depth > 0:
            depth -= 1
            continue
        if depth == 0:
            out.append(ch)
    r = ' '.join(''.join(out).split())
    return r if r else text


HUD_LOG = HudLog()


class _HudLogTee(object):
    """sys.stdout / sys.stderr の代わり。元の出力 (コンソール) に書き、1行ごとに HUD_LOG にも足す。"""

    def __init__(self, stream, log):
        self._stream = stream
        self._log = log
        self._buf = ''
        self._buf_lock = threading.Lock()

    def write(self, s):
        n = len(s)
        if self._stream is not None:
            r = self._stream.write(s)
            n = r if r is not None else n
        try:
            with self._buf_lock:
                self._buf += s
                lines = self._buf.split('\n')
                self._buf = lines.pop()
            for line in lines:
                self._log.push(line.split('\r')[-1])        # '\r' で書き直す行は最後の部分だけ
        except Exception:
            pass
        return n

    def flush(self):
        if self._stream is not None:
            self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


def hud_log_install():
    """print を HUD にも送るようにする (HUD_LOG_CAPTURE_PRINT / HUD_LOG_CAPTURE_STDERR)。何度呼んでも1回だけ。"""
    import sys
    if not C.HUD_LOG_ENABLED:
        return
    if C.HUD_LOG_CAPTURE_PRINT and not isinstance(sys.stdout, _HudLogTee):
        sys.stdout = _HudLogTee(sys.stdout, HUD_LOG)
    if C.HUD_LOG_CAPTURE_STDERR and not isinstance(sys.stderr, _HudLogTee):
        sys.stderr = _HudLogTee(sys.stderr, HUD_LOG)


def hud_log(*args):
    """コンソールと HUD の両方に出す (print と同じ書き方)。print を HUD に送っていないときも HUD に出る。"""
    import sys
    text = ' '.join(str(a) for a in args)
    if isinstance(sys.stdout, _HudLogTee):
        print(text)
    else:
        print(text)
        HUD_LOG.push(text)






class _VcLogFile(object):
    """(0.1.42) VC_LOG_FILE に、出来上がった行だけを書く (読む側が途中の行を見ないように)。stdout と stderr で共有する。"""

    def __init__(self, path):
        self._lock = threading.Lock()
        self._path = path
        self._f = None
        self._bytes = 0
        try:
            # (0.1.81) 前回のログを 1 つだけ残す (落ちた後でも前の回のログを見られる)。空なら残さない
            try:
                if os.path.getsize(path) > 0:
                    base, ext = os.path.splitext(path)
                    os.replace(path, base + '.prev' + ext)
            except Exception:
                pass
            self._f = open(path, 'w', encoding='utf-8', newline='\n')
        except Exception:
            self._f = None

    def write_line(self, line):
        if self._f is None:
            return
        try:
            with self._lock:
                data = line + '\n'
                self._bytes += len(data.encode('utf-8', 'replace'))
                if self._bytes > C.VC_LOG_FILE_MAX_BYTES:
                    self._f.seek(0)
                    self._f.truncate()
                    self._bytes = len(data.encode('utf-8', 'replace'))
                self._f.write(data)
                self._f.flush()
        except Exception:
            self._f = None


class _VcLogTee(object):
    """(0.1.42) sys.stdout / sys.stderr の外側に付ける。元の出力に書き、1 行できるたびに _VcLogFile に渡す。"""

    def __init__(self, stream, logfile):
        self._stream = stream
        self._file = logfile
        self._buf = ''
        self._buf_lock = threading.Lock()

    def write(self, s):
        r = self._stream.write(s) if self._stream is not None else None
        try:
            with self._buf_lock:
                self._buf += s
                lines = self._buf.split('\n')
                self._buf = lines.pop()
            for line in lines:
                self._file.write_line(line.split('\r')[-1])
        except Exception:
            pass
        return r if r is not None else len(s)

    def flush(self):
        if self._stream is not None:
            self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


def vc_log_install():
    """(0.1.42) ログのファイルを付ける。何度呼んでも 1 回だけ。"""
    import sys
    if not C.VC_LOG_FILE or isinstance(sys.stdout, _VcLogTee):
        return
    logfile = _VcLogFile(C.VC_LOG_FILE)
    sys.stdout = _VcLogTee(sys.stdout, logfile)
    sys.stderr = _VcLogTee(sys.stderr, logfile)
    print(T('log.log.temp.01', path=os.path.dirname(os.path.abspath(C.VC_LOG_FILE))))


_vc_instance_keep = []                     # ロックを握り続けるための入れ物 (プロセスが終わるまで放さない)


def vc_claim_single_instance():
    """(0.1.67) このプロセスがコクピットの「先に動いている方」なら True、もう 1 つ動いているなら False。調べられなければ True。"""
    try:
        if os.name == 'nt':
            import ctypes
            k32 = ctypes.WinDLL('kernel32', use_last_error=True)
            k32.CreateMutexW.restype = ctypes.c_void_p
            h = k32.CreateMutexW(None, False, 'Local\\SteamVRVirtualCockpit')
            if not h:
                return True
            _vc_instance_keep.append(h)
            return ctypes.get_last_error() != 183        # ERROR_ALREADY_EXISTS
        import fcntl
        import tempfile
        path = os.path.join(tempfile.gettempdir(), 'steamvr_virtualcockpit_{}.lock'.format(os.getuid()))
        f = open(path, 'w')
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (IOError, OSError):
            f.close()
            return False
        _vc_instance_keep.append(f)
        return True
    except Exception:
        return True


def vc_single_instance_guard():
    """(0.1.67) 二重起動なら説明を出して、このプロセスを終わらせる。ログのファイルにはまだ触っていない。"""
    if not C.VC_SINGLE_INSTANCE or vc_claim_single_instance():
        return
    import sys
    print(T('log.log.vc.01', vc_single_instance_wait_sec=C.VC_SINGLE_INSTANCE_WAIT_SEC))
    print(T('log.log.vc.02'))
    try:
        sys.stdout.flush()
    except Exception:
        pass
    time.sleep(max(0.0, C.VC_SINGLE_INSTANCE_WAIT_SEC))
    os._exit(0)






def console_window_show(show):
    """(0.1.44) このプロセスのコンソールの窓を出す / 隠す (Windows だけ)。できたら True。"""
    if os.name != 'nt':
        return False
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if not hwnd:
            return False
        ctypes.windll.user32.ShowWindow(hwnd, 5 if show else 0)    # 5 = SW_SHOW、0 = SW_HIDE
        return True
    except Exception as e:
        print(T('log.log.gui.01', v1=T('log.w.log.01') if show else T('log.w.log.02'), e=e))
        return False


def vc_gui_alive(now=None):
    """(0.1.44) VC コンソールの生存の印が新しいか。"""
    try:
        with open(C.VC_GUI_ALIVE_FILE, 'r') as f:
            t = float(f.read().strip() or 0)
        return ((now or time.time()) - t) < C.VC_GUI_ALIVE_SEC
    except Exception:
        return False


class VcLink(object):
    """(0.1.44) 本体の側の VC コンソールとのつなぎ (上の説明)。Joystick が 1 つ持ち、毎フレーム frame() を呼ぶ。"""

    def __init__(self, owner, list_profiles=None):
        self.owner = owner
        self._list_profiles = list_profiles     # (0.1.75) 状態に載せるプロファイルの名前を返す関数 (本体から渡す。vc_log は本体を import しない)
        self.console_hidden = False
        self.console_forced = None     # VC コンソールの命令で決めた出す / 隠す (None = 自動)
        self._cmd_pos = 0
        self._t_cmd = 0.0
        self._t_status = 0.0
        self._t_alive = 0.0
        self._alive = False
        self._last_status = None
        try:
            with open(C.VC_CMD_FILE, 'w', encoding='utf-8') as f:
                f.write('')
        except Exception as e:
            print(T('log.log.gui.02', vc_cmd_file=C.VC_CMD_FILE, e=e))

    def frame(self, now):
        if now - self._t_cmd >= C.VC_CMD_POLL_SEC:
            self._t_cmd = now
            self._read_commands()
        if now - self._t_alive >= 1.0:
            self._t_alive = now
            if vc_gui_alive(now):
                self._alive_miss = 0
                self._alive = True
            else:
                self._alive_miss = getattr(self, '_alive_miss', 0) + 1
                if self._alive_miss >= 3:               # 0.1.45: 書きかけを読んだだけで窓を出さない (3 回続けていなければ、いない)
                    self._alive = False
            self._console_frame()
        self._write_status(now)

    def _console_frame(self):
        if not C.VC_HIDE_CONSOLE and self.console_forced is None:
            return
        want_hidden = self._alive and (self.console_forced is not True) and (C.VC_HIDE_CONSOLE or self.console_forced is False)
        if not self._alive:
            want_hidden = False                    # VC コンソールがいないときは必ず出す (操作の手段を無くさない)
        if want_hidden != self.console_hidden:
            if console_window_show(not want_hidden):
                self.console_hidden = want_hidden
                print(T('log.log.gui.03', v1=T('log.w.log.03') if want_hidden else T('log.w.log.04'), v2=T('log.w.log.05') if self._alive else T('log.w.log.06')))

    def status(self):
        js = self.owner
        inp = js.inputs
        prof = os.path.basename(inp.profile_path) if (inp is not None and inp.profile_path) else None
        return {'format': 'vc-status', 'format_version': 1, 'pid': os.getpid(), 'app_version': APP_VERSION,
                'profile_file': prof, 'profile_name': inp.profile_name if inp is not None else None,
                'profiles': (self._list_profiles() if self._list_profiles is not None else []),
                'config_mode': bool(getattr(js, 'cfgmode', None) is not None and js.cfgmode.active),
                'console_hidden': self.console_hidden}

    def _write_status(self, now):
        try:
            st = self.status()
        except Exception as e:
            st = {'format': 'vc-status', 'error': str(e)}
        if st == self._last_status and now - self._t_status < C.VC_STATUS_EVERY_SEC:
            return
        self._last_status = st
        self._t_status = now
        out = dict(st)
        out['time'] = now
        try:
            tmp = C.VC_STATUS_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(out, f, ensure_ascii=False)
            os.replace(tmp, C.VC_STATUS_FILE)
        except Exception:
            pass                                   # 書けなくても操作には影響させない

    def _read_commands(self):
        try:
            if not os.path.exists(C.VC_CMD_FILE):
                return
            with open(C.VC_CMD_FILE, 'rb') as f:
                f.seek(self._cmd_pos)
                data = f.read()
        except Exception:
            return
        end = data.rfind(b'\n')
        if end < 0:
            return
        self._cmd_pos += end + 1
        for raw in data[:end].split(b'\n'):
            raw = raw.strip()
            if not raw:
                continue
            try:
                c = json.loads(raw.decode('utf-8'))
            except Exception:
                print(T('log.log.gui.04', v1=raw[:80]))
                continue
            if not isinstance(c, dict):              # 0.1.66: {"cmd": ...} の形でない行 (数や文字だけ) で落ちないように
                print(T('log.log.gui.05', v1=raw[:80]))
                continue
            try:
                self.run(c)
            except Exception as e:
                print(T('log.log.gui.06', v1=c.get('cmd'), exc=type(e).__name__, e=e))

    def run(self, c):
        js = self.owner
        cmd = c.get('cmd')
        if cmd == 'profile_load':
            print(T('log.log.gui.07', v1=c.get('file')))
            js.input_profile_load(os.path.basename(str(c.get('file'))))
            if js.cfgmode.active and js.inputs is not None:
                js.inputs.config_mode = True
        elif cmd == 'profile_reload':
            cur = js.inputs.profile_path if js.inputs is not None else None
            if cur:
                print(T('log.log.gui.08'))
                # 0.1.66 (本人 12-10): VC コンソールで保存したときの読み直しは、エンジンをそのままにする。
                # engine=True だと engine.start_off に合わせてエンジンが止まる / かかり、飛んでいる最中に切り替わった
                js.input_profile_load(os.path.basename(cur), keep_prev=True, engine=False)
                if js.cfgmode.active and js.inputs is not None:
                    js.inputs.config_mode = True
        elif cmd == 'debug':
            js.debug_command(str(c.get('name')))
        elif cmd == 'debug_enabled':                     # 0.1.90: VC コンソールの設定タブのスイッチ。その場で効かせる (保存は GUI が済ませている)
            vc_settings.set_debug_enabled(bool(c.get('value')))
            print(T('log.cockpit.debug.06', v=bool(c.get('value')), src='VC console'))
        elif cmd == 'pad_option':                        # 0.1.91: VC コンソールの旧設定 7 項目 (保存は GUI が済ませている)
            vc_settings.set_pad_option(str(c.get('name')), c.get('value'))
        elif cmd == 'console':
            self.console_forced = bool(c.get('show'))   # True = 出す、False = 隠す (VC コンソールが閉じたら、どちらでも出す)
            self._console_frame()
        elif cmd == 'quit':
            js.vc_quit()
        elif cmd == 'setting':
            js.gui_setting(c)                            # 0.1.55
        else:
            print(T('log.log.gui.09', cmd=cmd))


def vc_gui_start():
    """(0.1.42) VC コンソール (vc_gui.py) を別のプロセスで開く。窓は 1 つだけ (vc_gui 側が 2 つ目を閉じる)。
    pythonw.exe があればそれで開く (黒いコンソールの窓を増やさない)。失敗したら 1 行出して続ける。"""
    import sys
    import subprocess
    pkg = os.path.dirname(os.path.abspath(__file__))
    if not os.path.exists(os.path.join(pkg, 'vc_gui.py')):
        print(T('log.log.gui.10'))
        return None
    exe = sys.executable or 'python'
    w = os.path.join(os.path.dirname(exe), 'pythonw.exe')
    if os.name == 'nt' and os.path.exists(w):
        exe = w
    cmd = [exe, '-m', 'OVR_VC.vc_gui']
    if C.VC_LOG_FILE:
        cmd += ['--log', C.VC_LOG_FILE]
    cmd += ['--status', C.VC_STATUS_FILE, '--cmd', C.VC_CMD_FILE, '--alive', C.VC_GUI_ALIVE_FILE]   # 0.1.44
    try:
        proc = subprocess.Popen(cmd, cwd=os.path.dirname(pkg))
        print(T('log.log.gui.11'))
        return proc
    except Exception as e:
        print(T('log.log.gui.12', e=e))
        return None
