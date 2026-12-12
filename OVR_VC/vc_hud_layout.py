# -*- coding: utf-8 -*-
"""
OVR_VC/vc_hud_layout.py ― HUD の素材の読み込みと 2D の配置 (HudAssets / HudLayout。GL と OpenVR を使わない)

(0.1.75) _joystick.py から動かした (中身は変えていない)。
"""
import math
from PIL import Image, ImageDraw

from OVR_VC import vc_config as C
from OVR_VC.vc_version import APP_NAME, APP_VERSION, APP_BASE_VERSION, app_version_short
from OVR_VC.vc_hud_fonts import HudFonts
from OVR_VC.vc_hud_image import (_Bag, hud_load_image, _hud_scaled, hud_ss, hud_glow_pad, hud_glow, _hud_recolor, _hud_blit_ko, _hud_clamp,
                                 _hud_split_frame)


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
            print("[HUD] 配置 (table): 板 {:.3f} x {:.3f} m、覗く窓 {:.3f} x {:.3f} m (どちらも中心 = 基準点 = 十字線)、"
                  "部品の中心 (水平角 右+, 垂直角 上+) [度]: {}".format(
                      (wr - wl) * self.mpp_real, (wb - wt) * self.mpp_real,
                      self.clip_w * self.mpp_real, self.clip_h * self.mpp_real, ', '.join(items)))
        except Exception as e:
            print("[HUD Warning] 配置のログを出せません: {}".format(e))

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
                print("[HUD Warning] text item skipped ({}): {}".format(item, e))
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
                print("[HUD Warning] バンク角の目盛りを作れません: {}".format(e))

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
            raise ValueError('目盛りが 0 本')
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
