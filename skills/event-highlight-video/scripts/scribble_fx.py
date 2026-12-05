"""손그림 낙서 중계(스크리블) 스타일 (스포츠데이 같은 체육 행사용).

레퍼런스 방향: 스포츠 해설 텔레스트레이터(멈춘 화면 위에 마커로 동그라미·화살표) + 손그림 낙서 오프너.
'AI 같지 않게'가 핵심이라 모든 선은
  - 그려지는 순서대로 쓱 그어지고(draw-on),
  - 다 그려진 뒤에도 3프레임마다 살짝 다시 그린 듯 흔들린다(boil, 손그림 애니메이션 기법).
글꼴은 make_video.py와 같은 도현체 하나(FONT).

제공:
  draw_scribble(f, k, spec)      장면 위 낙서 목록(circle/arrow/crown/text/stars/lines/underline/check/heart)
  draw_tape_caption(f, k, text)  마스킹테이프 자막(caption_style "tape")
  slide_card(base, slide_im, n, no, title)   경기 안내 슬라이드가 테이프로 붙으며 날아드는 챕터 카드
  freeze_frames(frames, at, hold, n)         영상 중간을 멈춰 세우기(텔레스트레이터용)
  paper_title(slide_im, bg_frames, n)        오프닝: 행사 표지 슬라이드 + 낙서
"""
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

FONT = None
_cache = {}
INK = (25, 25, 30)
YEL = (255, 222, 40)
PINK = (255, 92, 150)
SKY = (70, 190, 255)
WHITE = (255, 255, 255)
LIME = (150, 230, 60)
COLORS = {"yellow": YEL, "pink": PINK, "sky": SKY, "white": WHITE, "lime": LIME, "ink": INK}
BOIL = 3          # 3프레임마다 선을 새로 그린 것처럼


def setup(font_path):
    global FONT
    FONT = font_path


def F(sz):
    k = ("f", sz)
    if k not in _cache:
        _cache[k] = ImageFont.truetype(FONT, sz)
    return _cache[k]


def _col(c):
    return COLORS.get(c, c) if isinstance(c, str) else tuple(c)


def _rng(seed, k):
    return np.random.default_rng(abs(hash((seed, k // BOIL))) % (2 ** 32))


def ease_out(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def back_out(t):
    t = min(max(t, 0.0), 1.0)
    c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


# ---------- 선 그리기 기본 ----------
def _wobble(pts, amp, rng):
    """점 목록에 손떨림을 줌(이웃 점끼리 이어지게 부드러운 잡음)"""
    pts = np.asarray(pts, np.float32)
    n = len(pts)
    noise = rng.normal(0, amp, (max(4, n // 6 + 2), 2))
    idx = np.linspace(0, len(noise) - 1, n)
    nx = np.interp(idx, np.arange(len(noise)), noise[:, 0])
    ny = np.interp(idx, np.arange(len(noise)), noise[:, 1])
    return pts + np.stack([nx, ny], 1)


def _stroke(f, pts, col, w, prog=1.0, outline=True):
    """pts를 prog(0~1)까지 그음. 검은 테두리 + 색 선(마커 느낌)"""
    n = len(pts)
    m = max(2, int(n * min(1.0, prog)))
    p = np.round(pts[:m]).astype(np.int32).reshape(-1, 1, 2)
    if outline:
        cv2.polylines(f, [p], False, INK, w + 8, cv2.LINE_AA)
    cv2.polylines(f, [p], False, col, w, cv2.LINE_AA)
    return p[-1, 0] if m > 0 else None


def _ellipse_pts(cx, cy, rx, ry, turns=1.12, start=-100, n=90):
    a = np.deg2rad(start + np.linspace(0, 360 * turns, n))
    # 한 바퀴 넘게 돌면서 반지름이 살짝 변함(진짜 손으로 두른 동그라미)
    r = 1 + 0.06 * np.sin(np.linspace(0, np.pi * 2, n))
    return np.stack([cx + np.cos(a) * rx * r, cy + np.sin(a) * ry * r], 1)


def _arrow_pts(x0, y0, x1, y1, bend=0.18, n=40):
    t = np.linspace(0, 1, n)[:, None]
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    nx, ny = -(y1 - y0), (x1 - x0)
    cx, cy = mx + nx * bend, my + ny * bend
    a, b, c = np.array([x0, y0]), np.array([cx, cy]), np.array([x1, y1])
    return (1 - t) ** 2 * a + 2 * (1 - t) * t * b + t ** 2 * c


def _text_layer(text, sz, col, stroke=7, rot=0.0):
    key = ("t", text, sz, col, stroke, round(rot, 1))
    if key in _cache:
        return _cache[key]
    fn = F(sz)
    lines = text.split("\n")
    w = int(max(fn.getlength(l) for l in lines)) + 2 * stroke + 20
    h = int(sz * 1.25 * len(lines)) + 2 * stroke + 20
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        d.text((w / 2, stroke + 10 + sz * 1.25 * i + sz * 0.62), l, font=fn, fill=col + (255,), anchor="mm",
               stroke_width=stroke, stroke_fill=INK + (255,))
    if rot:
        im = im.rotate(rot, expand=True, resample=Image.BICUBIC)
    a = np.asarray(im).astype(np.float32)
    _cache[key] = (a[..., :3], a[..., 3:] / 255.0)
    return _cache[key]


def blit_c(f, lay, cx, cy, scale=1.0, alpha=1.0):
    rgb, a = lay
    if scale <= 0.02 or alpha <= 0.003:
        return
    if abs(scale - 1) > 0.01:
        h0, w0 = a.shape[:2]
        sz = (max(1, int(w0 * scale)), max(1, int(h0 * scale)))
        rgb = cv2.resize(rgb, sz)
        a = cv2.resize(a, sz)
        if a.ndim == 2:
            a = a[..., None]
    h, w = a.shape[:2]
    H, W = f.shape[:2]
    x, y = int(cx - w / 2), int(cy - h / 2)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    aa = a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
    roi = f[y0:y1, x0:x1].astype(np.float32)
    f[y0:y1, x0:x1] = (roi * (1 - aa) + rgb[y0 - y:y1 - y, x0 - x:x1 - x] * aa).astype(np.uint8)


# ---------- 낙서 한 개씩 ----------
def _star_pts(cx, cy, r):
    a = np.deg2rad(-90 + np.arange(11) * 36)
    rr = np.where(np.arange(11) % 2 == 0, r, r * 0.45)
    return np.stack([cx + np.cos(a) * rr, cy + np.sin(a) * rr], 1)


def _crown_pts(cx, cy, s):
    p = np.array([[-1, 0.5], [-1, -0.35], [-0.5, 0.1], [0, -0.6], [0.5, 0.1], [1, -0.35], [1, 0.5], [-1, 0.5]])
    return np.stack([cx + p[:, 0] * s, cy + p[:, 1] * s], 1)


def _heart_pts(cx, cy, s, n=60):
    t = np.linspace(0, 2 * np.pi, n)
    x = 16 * np.sin(t) ** 3
    y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    return np.stack([cx + x * s / 16, cy + y * s / 16], 1)


def _densify(p, n=40):
    p = np.asarray(p, np.float32)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    s = np.linspace(0, seg[-1], max(n, len(p)))
    return np.stack([np.interp(s, seg, p[:, 0]), np.interp(s, seg, p[:, 1])], 1)


def draw_item(f, k, it, idx=0):
    """it: {"t": 종류, ...}. 좌표는 화면 비율(0~1). k: 이 낙서가 시작된 뒤 프레임 수"""
    H, W = f.shape[:2]
    t = it.get("t", "circle")
    col = _col(it.get("c", "yellow"))
    w = int(it.get("w", 11))
    draw_n = it.get("draw", 9)                   # 다 그려지는 데 걸리는 프레임
    prog = ease_out(k / draw_n)
    rng = _rng((idx, t, str(it.get("at"))), k)
    amp = 2.2
    if t == "circle":
        x, y, rx, ry = it["at"]
        pts = _wobble(_ellipse_pts(x * W, y * H, rx * W, ry * H), amp, rng)
        _stroke(f, pts, col, w, prog)
    elif t == "arrow":
        (x0, y0), (x1, y1) = it["from"], it["to"]
        pts = _wobble(_arrow_pts(x0 * W, y0 * H, x1 * W, y1 * H, it.get("bend", 0.18)), amp, rng)
        _stroke(f, pts, col, w, prog)
        if prog >= 0.98:                        # 화살촉: 끝 방향 기준 ±28°
            d = pts[-1] - pts[-6]
            ang = np.arctan2(d[1], d[0])
            L = 30 + w * 2
            for s_ in (1, -1):
                a = ang + np.pi + s_ * np.deg2rad(28)
                hp = _wobble([pts[-1], pts[-1] + np.array([np.cos(a), np.sin(a)]) * L], 1.2, rng)
                _stroke(f, hp, col, w)
    elif t in ("star", "crown", "heart", "check"):
        x, y = it["at"][:2]
        s = (it["at"][2] if len(it["at"]) > 2 else 0.05) * H
        sc = back_out(k / 8)
        if t == "star":
            p = _star_pts(x * W, y * H, s * sc)
        elif t == "crown":
            p = _crown_pts(x * W, y * H + 6 * np.sin(k / 6), s * sc)
        elif t == "heart":
            p = _heart_pts(x * W, y * H, s * sc)
        else:
            p = np.array([[x * W - s, y * H], [x * W - s * 0.3, y * H + s * 0.7], [x * W + s, y * H - s * 0.8]])
        p = _wobble(_densify(p), 1.5, rng)
        _stroke(f, p, col, w, prog if t == "check" else 1.0)
    elif t == "stars":                           # 반짝이 여러 개(머리 위 등)
        x, y = it["at"][:2]
        sp = it["at"][2] if len(it["at"]) > 2 else 0.08
        for j in range(3):
            if k < j * 3:
                continue
            ang = j * 2.1 + 0.4
            px, py = x * W + np.cos(ang) * sp * W, y * H + np.sin(ang) * sp * H * 0.8
            r = (0.022 + 0.008 * j) * H * back_out((k - j * 3) / 7) * (1 + 0.12 * np.sin((k + j * 5) / 3))
            _stroke(f, _wobble(_densify(_star_pts(px, py, r), 30), 1.0, rng), col, max(5, w - 4))
    elif t == "lines":                           # 움직임 선(달리는 방향 반대쪽에 3줄)
        x, y = it["at"][:2]
        L = (it["at"][2] if len(it["at"]) > 2 else 0.1) * W
        dirn = it.get("dir", -1)
        for j in range(3):
            yy = y * H + (j - 1) * 0.035 * H
            x0 = x * W + dirn * 20
            x1 = x0 + dirn * L * (0.7 + 0.3 * (j % 2))
            p = _wobble(_densify([[x0, yy], [x1, yy]], 20), 1.6, rng)
            _stroke(f, p, col, max(5, w - 3), ease_out((k - j * 2) / 6))
    elif t == "underline":
        x0, y0, x1 = it["at"]
        p = _wobble(_densify([[x0 * W, y0 * H], [x1 * W, y0 * H + 6], [x0 * W + 30, y0 * H + 22], [x1 * W - 10, y0 * H + 26]], 40), amp, rng)
        _stroke(f, p, col, w, prog)
    elif t == "text":                            # 손글씨 메모(도현체, 살짝 기울고 흔들림)
        x, y = it["at"][:2]
        sz = int(it.get("size", 64))
        rot = it.get("rot", -6) + (rng.random() - 0.5) * 1.6
        lay = _text_layer(it["text"], sz, col, rot=round(rot, 1))
        blit_c(f, lay, x * W, y * H, back_out(k / 7))
    elif t == "bang":                            # 「!」 표시 세 줄(놀람)
        x, y = it["at"][:2]
        s = 0.06 * H
        for j, a in enumerate((-35, 0, 35)):
            r = np.deg2rad(a - 90)
            p0 = np.array([x * W + np.cos(r) * s * 0.6, y * H + np.sin(r) * s * 0.6])
            p1 = np.array([x * W + np.cos(r) * s * 1.5, y * H + np.sin(r) * s * 1.5])
            _stroke(f, _wobble(_densify([p0, p1], 12), 1.2, rng), col, w, ease_out((k - j) / 4))


def draw_scribble(f, k, spec):
    """spec: {"items": [...], "gap": 4} — 낙서를 gap 프레임 간격으로 하나씩 그림"""
    gap = spec.get("gap", 5)
    for j, it in enumerate(spec["items"]):
        kk = k - j * gap - it.get("delay", 0)
        if kk >= 0:
            draw_item(f, kk, it, j)


# ---------- 마스킹테이프 자막 ----------
def _tape_layer(text, W, seed):
    key = ("tape", text, W, seed)
    if key in _cache:
        return _cache[key]
    rng = np.random.default_rng(seed)
    sz = 60
    lines = text.split("\n")
    parts = [[(p, i % 2 == 1) for i, p in enumerate(l.split("*")) if p] for l in lines]
    while sz > 30 and max(sum(F(sz).getlength(p) for p, _ in ln) for ln in parts) + 120 > W * 0.9:
        sz -= 2
    fn = F(sz)
    tw = int(max(sum(fn.getlength(p) for p, _ in ln) for ln in parts))
    lh = int(sz * 1.45)
    w, h = tw + 110, lh * len(lines) + 46
    im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 테이프 몸통: 크림색 반투명 + 양 끝 지그재그(손으로 찢은 끝)
    tape_col = (252, 246, 222, 236)
    zz = 9
    left = [(20 + (6 if i % 2 else 0), 20 + i * (h / zz)) for i in range(zz + 1)]
    right = [(20 + w - (6 if i % 2 else 0), 20 + h - i * (h / zz)) for i in range(zz + 1)]
    d.polygon([(x + 5, y + 7) for x, y in left + right], fill=(0, 0, 0, 70))      # 그림자
    d.polygon(left + right, fill=tape_col)
    for _ in range(26):                                                           # 종이 결
        x0 = 20 + rng.random() * w
        d.line([(x0, 22), (x0 + rng.normal(0, 6), 18 + h)], fill=(220, 205, 170, 40), width=2)
    y = 20 + 23 + lh / 2
    for ln in parts:
        lw = sum(fn.getlength(p) for p, _ in ln)
        x = 20 + (w - lw) / 2
        for p, hi in ln:
            if hi:                               # 강조: 형광펜 밑줄 위 진한 글씨
                pw = fn.getlength(p)
                d.rectangle((x - 4, y + sz * 0.05, x + pw + 4, y + sz * 0.42), fill=(255, 222, 40, 230))
            d.text((x, y), p, font=fn, fill=(30, 30, 36, 255), anchor="lm")
            x += fn.getlength(p)
        y += lh
    im = im.rotate(float(rng.uniform(-2.2, 2.2)), expand=True, resample=Image.BICUBIC)
    a = np.asarray(im).astype(np.float32)
    _cache[key] = (a[..., :3], a[..., 3:] / 255.0)
    return _cache[key]


def draw_tape_caption(f, k, text, bottom, alpha=1.0):
    H, W = f.shape[:2]
    seed = abs(hash(text)) % 9973
    lay = _tape_layer(text, W, seed)
    h = lay[1].shape[0]
    # 붙는 순간: 위에서 살짝 떨어지며 착 붙음(1.08 → 1.0), 이후 boil로 1px 흔들림
    sc = 1.0 + 0.08 * (1 - ease_out(k / 6))
    jit = _rng(seed, k).normal(0, 0.8, 2) if k > 6 else (0, 0)
    blit_c(f, lay, W / 2 + jit[0], bottom - h / 2 + jit[1] - 18 * (1 - ease_out(k / 6)), sc, alpha)


# ---------- 챕터 카드: 경기 안내 슬라이드 ----------
def _paper_bg(W, H, seed=3):
    key = ("paper", W, H, seed)
    if key in _cache:
        return _cache[key]
    rng = np.random.default_rng(seed)
    base = np.full((H, W, 3), (246, 241, 228), np.float32)
    noise = cv2.GaussianBlur(rng.normal(0, 1, (H // 4, W // 4)).astype(np.float32), (0, 0), 2)
    base += cv2.resize(noise, (W, H))[..., None] * 6
    # 모눈(공책) 줄
    for x in range(0, W, 48):
        base[:, x:x + 2] -= (14, 8, 0)
    for y in range(0, H, 48):
        base[y:y + 2, :] -= (14, 8, 0)
    _cache[key] = np.clip(base, 0, 255).astype(np.uint8)
    return _cache[key]


def slide_card(base, slide_im, n, no, title, fps=30):
    """경기 안내 슬라이드가 테이프로 붙으며 날아듦 + 'GAME n' 낙서 도장.
    base: 배경으로 쓸 장면(흐리게), slide_im: PIL 슬라이드 이미지"""
    H, W = base.shape[:2]
    bg = cv2.addWeighted(cv2.GaussianBlur(base, (0, 0), 12), 0.35, _paper_bg(W, H), 0.65, 0)
    vert = H > W                                  # 세로(쇼츠): 슬라이드를 폭 가득, 도장은 슬라이드 바로 위
    sw = int(W * (0.92 if vert else 0.66))
    sh = int(sw * slide_im.height / slide_im.width)
    sl = np.asarray(slide_im.convert("RGB").resize((sw, sh), Image.LANCZOS))
    card = Image.new("RGBA", (sw + 60, sh + 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rectangle((38, 42, sw + 38, sh + 42), fill=(0, 0, 0, 80))                  # 그림자
    card.paste(Image.fromarray(sl), (24, 24))
    d.rectangle((24, 24, sw + 23, sh + 23), outline=(255, 255, 255, 255), width=10)
    # 테이프 두 장(위 모서리)
    for cx, ang in ((60, 35), (sw - 10, -35)):
        tp = Image.new("RGBA", (170, 56), (250, 238, 200, 215))
        tp = tp.rotate(ang, expand=True)
        card.alpha_composite(tp, (int(cx - tp.width / 2 + 10), int(10 - tp.height / 2 + 20)))
    cardl = card.rotate(-2.5, expand=True, resample=Image.BICUBIC)
    a = np.asarray(cardl).astype(np.float32)
    lay = (a[..., :3], a[..., 3:] / 255.0)
    stamp = _text_layer(f"GAME {no}" if isinstance(no, int) else str(no), 92, YEL, stroke=9, rot=8)
    rng0 = np.random.default_rng(no if isinstance(no, int) else 7)
    for k in range(n):
        f = bg.copy()
        t = ease_out(k / 10)
        cx = W / 2 + 40 + (1 - t) * W * 0.9
        cy = H / 2 + 30 - np.sin(t * np.pi) * 40
        rot_sc = back_out(k / 12)
        blit_c(f, lay, cx, cy, 0.9 + 0.1 * min(1, rot_sc))
        sx, sy = (W * 0.30, H / 2 - sh / 2 - 130) if vert else (W * 0.17, H * 0.17)
        if k >= 10:                               # 도장 + 동그라미
            kk = k - 10
            blit_c(f, stamp, sx, sy, back_out(kk / 6) * (1.5 - 0.5 * ease_out(kk / 6)))
            pts = _wobble(_ellipse_pts(sx, sy, 190, 88, 1.15), 2.0, _rng(("st", no), kk))
            _stroke(f, pts, PINK, 9, ease_out((kk - 3) / 8))
        if k >= 18:
            st_at = [0.80, (H / 2 + sh / 2 + 120) / H, 0.04] if vert else [0.88, 0.80, 0.05]
            draw_item(f, k - 18, {"t": "stars", "at": st_at, "c": "yellow"}, 1)
        yield f


def freeze_frames(frames, at, hold, fps=30):
    """영상 프레임 묶음에서 at번째 프레임을 hold 프레임 동안 멈춤. 멈춘 동안은 살짝 어둡게+흑백 섞기(분석 화면 느낌)"""
    for i, f in enumerate(frames):
        yield f
        if i == at:
            g = cv2.cvtColor(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
            fz = cv2.addWeighted(f, 0.55, g, 0.45, -8)
            for j in range(hold):
                yield fz.copy()


def paper_title(slide_im, n, W, H, title_lines=None):
    """오프닝: 공책 종이 위로 행사 표지(슬라이드)가 툭 떨어지고 낙서가 그려짐"""
    bg = _paper_bg(W, H, 11)
    vert = H > W
    sw = int(W * (0.92 if vert else 0.78))
    sh = int(sw * slide_im.height / slide_im.width)
    sl = Image.fromarray(np.asarray(slide_im.convert("RGB").resize((sw, sh), Image.LANCZOS)))
    card = Image.new("RGBA", (sw + 50, sh + 50), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rectangle((34, 38, sw + 34, sh + 38), fill=(0, 0, 0, 90))
    card.paste(sl, (20, 20))
    d.rectangle((20, 20, sw + 19, sh + 19), outline=(255, 255, 255, 255), width=12)
    card = card.rotate(1.5, expand=True, resample=Image.BICUBIC)
    a = np.asarray(card).astype(np.float32)
    lay = (a[..., :3], a[..., 3:] / 255.0)
    items = [
        {"t": "underline", "at": [0.37, 0.765, 0.63], "c": "pink", "w": 10},
        {"t": "stars", "at": [0.14, 0.18, 0.06], "c": "yellow"},
        {"t": "bang", "at": [0.86, 0.22], "c": "sky"},
        {"t": "lines", "at": [0.10, 0.78, 0.07], "c": "sky", "dir": -1},
    ]
    if vert:                                      # 세로: 표지 속 분홍 밑줄 자리에 맞춘 좌표 + 위아래 빈칸 낙서
        items = [
            {"t": "underline", "at": [0.346, 0.599, 0.654], "c": "pink", "w": 10},
            {"t": "stars", "at": [0.20, 0.27, 0.05], "c": "yellow"},
            {"t": "bang", "at": [0.82, 0.30], "c": "sky"},
            {"t": "lines", "at": [0.12, 0.70, 0.12], "c": "sky", "dir": -1},
            {"t": "heart", "at": [0.84, 0.72, 0.035], "c": "pink"},
        ]
    for k in range(n):
        f = bg.copy()
        t = min(1.0, k / 9)
        sc = 1.35 - 0.35 * ease_out(t)
        al = min(1.0, k / 4)
        shake = (np.sin(k * 3.1) * 9 * max(0, 1 - (k - 9) / 8), 0) if k >= 9 else (0, 0)
        blit_c(f, lay, W / 2 + shake[0], H / 2 + shake[1], sc, al)
        if k >= 12:
            draw_scribble(f, k - 12, {"items": items, "gap": 5})
        yield f
