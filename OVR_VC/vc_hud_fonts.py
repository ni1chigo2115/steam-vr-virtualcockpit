# -*- coding: utf-8 -*-
"""
OVR_VC/vc_hud_fonts.py ― HUD の文字 (フォントの読み込みと文字・印の部品: HudFonts)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import math
import os
import re

from PIL import Image, ImageDraw, ImageFont

from OVR_VC import vc_config as C
from OVR_VC.vc_hud_image import hud_ss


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
                print("[HUD Warning] font {} could not be loaded: {}".format(path, e))
        if font is None:
            if name not in self.missing:
                print("[HUD Warning] font '{}' not found; using the default font".format(name))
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
