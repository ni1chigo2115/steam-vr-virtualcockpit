# -*- coding: utf-8 -*-
"""
OVR_VC/vc_hud_image.py ― HUD の絵の小道具 (画像の読み込み・にじみ・合成・イージング)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import math
import os

from PIL import Image

from OVR_VC import vc_config as C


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
                print("[HUD Warning] Failed to load {}: {}".format(filename, e))
                return None
    if not quiet:
        print("[HUD Warning] {} not found".format(filename))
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
