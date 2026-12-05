"""모션 그래픽: 키네틱 타이포그래피(글자 등장 효과)와 하단 이름 자막(lower third).

iart-ai/kinetic-typography-skills, lower-thirds-skills, motion-design-skills(MIT, Copyright (c) 2026 iart.ai)의
CSS/Remotion 레시피(타이밍·이징·안전 영역 규칙)를 numpy/PIL 프레임 합성으로 옮긴 것. 코드는 새로 작성함.

- 등장은 ease-out(easeOutExpo = cubic-bezier(0.16, 1, 0.3, 1)), 조각당 0.4~0.6초,
  간격: 줄 80ms / 단어 50ms / 글자 30ms, 전체 등장은 0.8초 안팎.
- 읽는 동안은 움직이지 않는다(hold). 퇴장은 짧게 easeInQuart 0.25~0.4초.
- 사진 위 어디서나 읽히도록 글자에 굵은 외곽선·그림자, 이름 자막은 바탕 띠 위에.
- 화면 가장자리 6% 안쪽(title-safe)에 둔다.

make_video.py에서: kinetic(f, k, n, spec) / lower_third(f, k, n, spec)  (k=구간 안 프레임 번호, n=구간 길이)
"""
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FPS = 30
import os as _os
FONT_B = _os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts/BMDOHYEON_ttf.ttf")   # 모든 글자 도현체(2026-11-15 사용자 고정)
if not _os.path.exists(FONT_B):
    FONT_B = "C:/Windows/Fonts/malgunbd.ttf"
FONT_R = FONT_B
SAFE = 0.06


# ---- 이징 ----
def cubic_bezier(x1, y1, x2, y2):
    """CSS cubic-bezier(x1,y1,x2,y2)와 같은 곡선을 t→값 함수로 만든다(뉴턴법)."""
    def bez(t, a, b):
        return 3 * a * (1 - t) ** 2 * t + 3 * b * (1 - t) * t ** 2 + t ** 3

    def dbez(t, a, b):
        return 3 * a * (1 - t) ** 2 + 6 * (b - a) * (1 - t) * t + 3 * (1 - b) * t ** 2

    def f(x):
        x = min(max(float(x), 0.0), 1.0)
        t = x
        for _ in range(8):
            d = dbez(t, x1, x2)
            if abs(d) < 1e-6:
                break
            t = min(max(t - (bez(t, x1, x2) - x) / d, 0.0), 1.0)
        return bez(t, y1, y2)
    return f


EASE = {
    "outExpo": cubic_bezier(0.16, 1, 0.3, 1),       # 프리미엄 등장
    "outBack": cubic_bezier(0.34, 1.56, 0.64, 1),   # 살짝 튀었다 자리 잡기(귀여운 톤)
    "inQuart": cubic_bezier(0.5, 0, 0.75, 0),       # 퇴장
    "inOutCubic": cubic_bezier(0.65, 0, 0.35, 1),
}


def _prog(k, start_s, dur_s, ease="outExpo"):
    return EASE[ease]((k / FPS - start_s) / dur_s)


# ---- 글자 레이어 ----
_cache = {}


def _text_rgba(text, size, fill=(255, 255, 255), stroke=0, stroke_fill=(20, 20, 30), shadow=True, bold=True):
    key = (text, size, fill, stroke, stroke_fill, shadow, bold)
    if key in _cache:
        return _cache[key]
    fnt = ImageFont.truetype(FONT_B if bold else FONT_R, size)
    l, t, r, b = fnt.getbbox(text, stroke_width=stroke)
    pad = stroke + (size // 6 if shadow else 4)
    w, h = r - l + pad * 2, b - t + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l + size // 18, pad - t + size // 14), text, font=fnt,
                                fill=(0, 0, 0, 150), stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(size / 14)))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=fnt, fill=fill + (255,),
                            stroke_width=stroke, stroke_fill=stroke_fill + (255,))
    arr = np.asarray(im).astype(np.float32)
    out = (arr[..., :3], arr[..., 3:] / 255.0, pad - l, pad - t)   # rgb, alpha, 글자 원점 오프셋
    _cache[key] = out
    return out


def _paste(f, rgb, a, x, y, alpha=1.0, clip=None):
    """f에 (x, y) 왼쪽 위 기준으로 합성. clip=(x0, y0, x1, y1) 화면 좌표 사각형 밖은 잘라냄(마스크 효과)."""
    if alpha <= 0.003:
        return
    H, W = f.shape[:2]
    h, w = a.shape[:2]
    x, y = int(round(x)), int(round(y))
    cx0, cy0, cx1, cy1 = clip if clip else (0, 0, W, H)
    fx0, fy0 = max(0, x, int(cx0)), max(0, y, int(cy0))
    fx1, fy1 = min(W, x + w, int(cx1)), min(H, y + h, int(cy1))
    if fx1 <= fx0 or fy1 <= fy0:
        return
    sl = (slice(fy0 - y, fy1 - y), slice(fx0 - x, fx1 - x))
    aa = a[sl] * alpha
    roi = f[fy0:fy1, fx0:fx1].astype(np.float32)
    f[fy0:fy1, fx0:fx1] = (roi * (1 - aa) + rgb[sl] * aa).astype(np.uint8)


def _hex(c):
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c)


# ---- 키네틱 타이포그래피 ----
def _layout(lines, size, by):
    """줄/단어/글자 조각과 각 조각의 (x, y) 위치(텍스트 블록 왼쪽 위 기준) 계산."""
    fnt = ImageFont.truetype(FONT_B, size)
    lh = int(size * 1.18)
    pieces, widths = [], []
    for li, line in enumerate(lines):
        lw = fnt.getlength(line)
        widths.append(lw)
        if by == "line":
            units = [(line, 0.0, 0)]
        elif by == "word":
            units, ci = [], 0
            for word in line.split(" "):
                units.append((word, fnt.getlength(line[:ci]), ci))
                ci += len(word) + 1
        else:
            units = [(ch, fnt.getlength(line[:ci]), ci) for ci, ch in enumerate(line) if ch != " "]
        for u, ux, ci in units:
            pieces.append((li, u, ux, ci))
    return pieces, widths, lh


def kinetic(f, k, n, spec):
    """spec: {"text": "첫 줄\\n둘째 줄", "mode": "mask|blur|wipe|chars|pop", "by": "line|word|char",
              "size": 110, "pos": "center|top|bottom" 또는 [x, y](화면 비율), "color": "#ffffff",
              "accent": "#ffd400"(*강조* 글자색), "delay": 0.2(초)}"""
    H, W = f.shape[:2]
    mode = spec.get("mode", "mask")
    by = spec.get("by", {"chars": "char", "pop": "word"}.get(mode, "line"))
    size = int(spec.get("size", 110))
    _fw = ImageFont.truetype(FONT_B, size)
    while size > 40 and max(_fw.getlength(l.replace("*", "")) for l in spec["text"].split(chr(10))) > W * (1 - 2 * SAFE) * 0.94:
        size -= 4; _fw = ImageFont.truetype(FONT_B, size)          # 화면 밖으로 잘리지 않게 줄임
    color, accent = _hex(spec.get("color", (255, 255, 255))), _hex(spec.get("accent", (255, 212, 0)))
    raw_lines = spec["text"].split("\n")
    lines = [l.replace("*", "") for l in raw_lines]
    pieces, widths, lh = _layout(lines, size, by)
    bw, bh = max(widths), lh * len(lines)
    pos = spec.get("pos", "center")
    if isinstance(pos, (list, tuple)):
        cx, cy = pos[0] * W, pos[1] * H
    else:
        cx, cy = W / 2, {"center": H * 0.45, "top": H * (SAFE + 0.08) + bh / 2, "bottom": H * (1 - SAFE - 0.06) - bh / 2}[pos]
    bx, by0 = cx - bw / 2, cy - bh / 2
    stroke = max(4, size // 14)
    delay = spec.get("delay", 0.2)
    stagger = {"line": 0.08, "word": 0.05, "char": 0.03}[by]
    dur = {"mask": 0.6, "blur": 0.7, "wipe": 0.6, "chars": 0.5, "pop": 0.45}.get(mode, 0.6)
    if len(pieces) > 1 and stagger * (len(pieces) - 1) + dur > 1.2:     # 긴 문장은 간격을 줄여 전체 등장 ~1.2초 이내
        stagger = max(0.012, (1.2 - dur) / (len(pieces) - 1))
    out_p = _prog(k, (n - 1) / FPS - 0.3, 0.3, "inQuart")             # 마지막 0.3초 퇴장
    emph = set()
    for li, line in enumerate(raw_lines):                              # *강조* 구간 글자 위치
        plain, on = 0, False
        for ch in line:
            if ch == "*":
                on = not on
                continue
            if on:
                emph.add((li, plain))
            plain += 1
    for pi, (li, unit, ux, ci) in enumerate(pieces):
        lx = bx + (bw - widths[li]) / 2 + ux                            # 줄 가운데 정렬
        ly = by0 + li * lh
        # *강조*는 단어·글자 단위일 때 노란색(줄 단위는 줄 전체가 한 색)
        col = accent if by != "line" and any((li, ci + j) in emph for j in range(len(unit))) else color
        rgb, a, ox, oy = _text_rgba(unit, size, col, stroke)
        p = _prog(k, delay + pi * stagger, dur, "outBack" if mode == "pop" else "outExpo")
        if p <= 0:
            continue
        x, y = lx - ox, ly - oy
        alpha = 1.0 - out_p
        if mode == "mask":                                              # 숨은 기준선에서 쑥 올라옴
            clip = (0, ly - stroke - 4, W, ly + lh + stroke)
            _paste(f, rgb, a, x, y + (1 - p) * lh * 1.1, alpha, clip)
        elif mode == "wipe":                                            # 왼쪽→오른쪽으로 닦아내듯
            _paste(f, rgb, a, x, y, alpha, (0, 0, x + a.shape[1] * p, H))
        elif mode == "blur":                                            # 흐릿→선명(초점 당기기)
            r = (1 - p) * 12
            if r > 0.5:
                ks = int(r * 3) | 1
                rgb, a = cv2.GaussianBlur(rgb, (ks, ks), r), cv2.GaussianBlur(a, (ks, ks), r)[..., None]
            _paste(f, rgb, a, x, y, alpha * p)
        elif mode == "chars":                                           # 글자마다 살짝 올라오며 나타남
            _paste(f, rgb, a, x, y + (1 - p) * size * 0.4, alpha * min(1.0, p * 1.4))
        elif mode == "pop":                                             # 단어마다 톡 튀어나옴(예능)
            s = max(0.05, p)
            sw, sh = max(1, int(a.shape[1] * s)), max(1, int(a.shape[0] * s))
            r2, a2 = cv2.resize(rgb, (sw, sh)), cv2.resize(a, (sw, sh))[..., None]
            _paste(f, r2, a2, x + (a.shape[1] - sw) / 2, y + (a.shape[0] - sh) / 2, alpha * min(1.0, p * 2))


# ---- 하단 이름 자막(lower third) ----
def lower_third(f, k, n, spec):
    """spec: {"title": "해변 산책로", "sub": "둘째 날 오후", "color": "#ff5e62", "side": "left|right"}
    띠가 먼저 그어지고(0.5초) 제목이 마스크 안에서 올라오고, 부제가 0.12초 뒤 따라온다. 읽는 동안 정지, 마지막 0.4초 닦이며 퇴장."""
    H, W = f.shape[:2]
    acc = _hex(spec.get("color", (255, 94, 98)))
    title, sub = spec.get("title", ""), spec.get("sub", "")
    ts, ss = 64, 34
    max_w = W * (0.5 if W > H else 0.8)
    while ts > 36 and ImageFont.truetype(FONT_B, ts).getlength(title) > max_w:   # 긴 이름은 줄여서 상자 안에
        ts -= 2
    while ss > 22 and sub and ImageFont.truetype(FONT_R, ss).getlength(sub) > max_w:
        ss -= 2
    tr, ta, tox, toy = _text_rgba(title, ts, (255, 255, 255), 0, shadow=False)
    sr, sa, sox, soy = _text_rgba(sub, ss, (40, 40, 48), 0, shadow=False, bold=False) if sub else (None,) * 4
    padx = 28
    tw = ImageFont.truetype(FONT_B, ts).getlength(title)
    sw_ = ImageFont.truetype(FONT_R, ss).getlength(sub) if sub else 0
    box_w = int(max(tw, sw_) + padx * 2 + 16)
    t_h, s_h = int(ts * 1.35), int(ss * 1.5) if sub else 0
    right = spec.get("side", "left") == "right"
    x0 = W - W * SAFE - box_w if right else W * SAFE
    y_t = H * SAFE + 16 if W > H else H * 0.17          # 아래 자막과 겹치지 않게 위쪽에(2026-11-15)
    if spec.get("y") is not None:
        y_t = spec["y"] * H
    end_s = (n - 1) / FPS
    p_in = _prog(k, 0.15, 0.5, "outExpo")
    p_out = _prog(k, end_s - 0.45, 0.4, "inQuart")
    if p_in <= 0 or p_out >= 1:
        return
    vis_l = x0 + box_w * p_out if not right else x0                      # 퇴장: 띠가 한쪽으로 닦여 사라짐
    vis_r = x0 + box_w * p_in if not right else x0 + box_w * (1 - p_out)
    if right:
        vis_l = x0 + box_w * (1 - p_in)
    clip = (vis_l, 0, vis_r, H)
    # 강조 색 세로 막대 + 제목 띠(진한 반투명) + 부제 띠(흰색)
    bar = np.zeros((t_h + s_h, 10, 3), np.float32) + acc
    _paste(f, bar, np.ones((t_h + s_h, 10, 1), np.float32), x0 if not right else x0 + box_w - 10, y_t, 1.0, clip)
    band = np.zeros((t_h, box_w - 10, 3), np.float32) + (22, 24, 34)
    _paste(f, band, np.full((t_h, box_w - 10, 1), 0.86, np.float32), x0 + (10 if not right else 0), y_t, 1.0, clip)
    if sub:
        band2 = np.zeros((s_h, box_w - 10, 3), np.float32) + (250, 250, 250)
        _paste(f, band2, np.full((s_h, box_w - 10, 1), 0.95, np.float32), x0 + (10 if not right else 0), y_t + t_h, 1.0, clip)
    tx = x0 + (10 if not right else 0) + padx
    p_t = _prog(k, 0.35, 0.55, "outExpo")
    ty = y_t + (t_h - ts) / 2 - ts * 0.08
    _paste(f, tr, ta, tx - tox, ty - toy + (1 - p_t) * t_h, 1.0, (clip[0], y_t, clip[2], y_t + t_h))
    if sub:
        p_s = _prog(k, 0.47, 0.55, "outExpo")
        sy = y_t + t_h + (s_h - ss) / 2 - ss * 0.12
        _paste(f, sr, sa, tx - sox, sy - soy + (1 - p_s) * s_h, 1.0, (clip[0], y_t + t_h, clip[2], y_t + t_h + s_h))
