"""스포츠 중계(레이스) 스타일 그래픽 (자전거 도전활동 같은 달리기·경주 행사용).

 - HUD: 위쪽 LIVE 표시 + 대회 이름 + 실제 촬영 시각 시계 + 코스 진행 막대(체크포인트·자전거 표시)
 - 카운트다운 오프닝(신호등 3·2·1·GO), STAGE 카드, FINISH 체크무늬 깃발, 속도선
 - 자막 스타일 "sport": 검은 사선 상자 + 흰 글씨, *강조*는 형광 연두
글꼴은 make_video.py와 같은 도현체 하나(FONT)를 쓴다. 숫자(시계·거리)는 실제 값만 쓴다(지어낸 속도·거리 없음).
"""
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

LIME = (198, 255, 0)
RED = (255, 48, 64)
INK = (14, 16, 20)
FONT = None
_cache = {}


def setup(font_path):
    global FONT
    FONT = font_path


def F(sz):
    k = ("f", sz)
    if k not in _cache:
        _cache[k] = ImageFont.truetype(FONT, sz)
    return _cache[k]


def _layer(im):
    a = np.asarray(im).astype(np.float32)
    return a[..., :3], a[..., 3:] / 255.0


def blit(f, lay, x, y, alpha=1.0):
    """왼쪽 위 (x, y)에 레이어 합성"""
    rgb, a = lay
    h, w = a.shape[:2]
    H, W = f.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or alpha <= 0.003:
        return
    aa = a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
    roi = f[y0:y1, x0:x1].astype(np.float32)
    f[y0:y1, x0:x1] = (roi * (1 - aa) + rgb[y0 - y:y1 - y, x0 - x:x1 - x] * aa).astype(np.uint8)


def text_layer(text, sz, fill=(255, 255, 255), stroke=0, sfill=INK, pad=8):
    k = ("t", text, sz, fill, stroke, sfill)
    if k not in _cache:
        fn = F(sz)
        w = int(fn.getlength(text)) + 2 * (stroke + pad)
        h = int(sz * 1.35) + 2 * (stroke + pad)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((stroke + pad, h / 2), text, font=fn, fill=fill, anchor="lm",
                                stroke_width=stroke, stroke_fill=sfill)
        _cache[k] = _layer(im)
    return _cache[k]


# ---------------- HUD ----------------
def _hud_static(W, H, title):
    k = ("hud", W, H, title)
    if k in _cache:
        return _cache[k]
    s = W / 1080 if H > W else H / 1080
    m = int(44 * s)
    ph = int(62 * s)
    im = Image.new("RGBA", (W, ph + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # LIVE 알약
    lf = F(int(36 * s))
    lw = int(lf.getlength("LIVE") + 80 * s)
    d.rounded_rectangle((m, 10, m + lw, 10 + ph), int(ph / 2), fill=RED + (255,))
    d.text((m + 50 * s, 10 + ph / 2), "LIVE", font=lf, fill="white", anchor="lm")
    # 대회 이름 상자(사선)
    tf = F(int(34 * s))
    tw = int(tf.getlength(title) + 60 * s)
    x0 = m + lw + int(12 * s)
    d.polygon([(x0, 10), (x0 + tw + 24 * s, 10), (x0 + tw, 10 + ph), (x0, 10 + ph)], fill=INK + (225,))
    d.rectangle((x0, 10 + ph - 6 * s, x0 + tw, 10 + ph), fill=LIME + (255,))
    d.text((x0 + 26 * s, 10 + ph / 2 - 2 * s), title, font=tf, fill="white", anchor="lm")
    _cache[k] = (_layer(im), (m + 26 * s, 10 + ph / 2), s, m, ph)
    return _cache[k]


def _clock_layer(txt, s, colon_on):
    k = ("clk", txt, colon_on, s)
    if k not in _cache:
        fn = F(int(44 * s))
        shown = txt if colon_on else txt.replace(":", " ")
        w = int(fn.getlength("00:00:00") + 56 * s)
        h = int(62 * s)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, h - 1), int(10 * s), fill=INK + (230,))
        d.rectangle((0, h - 6 * s, w, h), fill=LIME + (255,))
        d.text((w / 2, h / 2 - 2 * s), shown, font=fn, fill=LIME, anchor="mm")
        _cache[k] = _layer(im)
    return _cache[k]


def _route_static(W, H, stops, s):
    k = ("route", W, H, tuple(stops), s)
    if k in _cache:
        return _cache[k]
    m = int(70 * s)
    bh = int(132 * s)
    im = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((m - 30 * s, 0, W - m + 30 * s, bh), int(22 * s), fill=(0, 0, 0, 120))
    y = int(42 * s)
    xs = [m + (W - 2 * m) * i / (len(stops) - 1) for i in range(len(stops))]
    d.line((xs[0], y, xs[-1], y), fill=(255, 255, 255, 150), width=max(2, int(8 * s)))
    fn = F(int(26 * s))
    for i, (x, nm) in enumerate(zip(xs, stops)):
        d.ellipse((x - 11 * s, y - 11 * s, x + 11 * s, y + 11 * s), fill=(255, 255, 255, 255))
        anc = "lm" if i == 0 else "rm" if i == len(stops) - 1 else "mm"
        tx = x - 10 * s if i == 0 else x + 10 * s if i == len(stops) - 1 else x
        d.text((tx, y + 58 * s), nm, font=fn, fill=(255, 255, 255, 235), anchor=anc,
               stroke_width=max(1, int(3 * s)), stroke_fill=(0, 0, 0, 200))
    _cache[k] = (_layer(im), xs, y, bh)
    return _cache[k]


def _bike(f, cx, cy, s, col=LIME):
    """간단한 자전거 아이콘(바퀴 2개 + 몸체)"""
    r = int(13 * s)
    t = max(2, int(4 * s))
    a, b = (int(cx - 17 * s), int(cy + 4 * s)), (int(cx + 17 * s), int(cy + 4 * s))
    top = (int(cx + 2 * s), int(cy - 12 * s))
    cv2.circle(f, a, r + t, INK, -1, cv2.LINE_AA)
    cv2.circle(f, b, r + t, INK, -1, cv2.LINE_AA)
    for p in (a, b):
        cv2.circle(f, p, r, col, t, cv2.LINE_AA)
    for p, q in ((a, top), (top, b), (a, (int(cx), b[1])), ((int(cx), b[1]), top)):
        cv2.line(f, p, q, col, t, cv2.LINE_AA)


def draw_hud(f, k, info, cfg):
    """k: 이 구간 시작부터의 프레임 수, info: {"t0": 실제 시각(초, 자정 기준), "cp": 체크포인트 번호, "frac": 0~1, "fps"}"""
    H, W = f.shape[:2]
    title = cfg.get("title", "TOUR DE ASAN")
    lay, live_dot, s, m, ph = _hud_static(W, H, title)
    y0 = int(36 * s)
    blit(f, lay, 0, y0 - 10)
    # 깜박이는 녹화 점
    if (k // 15) % 2 == 0:
        cv2.circle(f, (int(live_dot[0]), int(y0 - 10 + live_dot[1])), max(3, int(9 * s)), (255, 255, 255), -1, cv2.LINE_AA)
    # 실제 촬영 시각 시계
    if info.get("t0") is not None:
        t = info["t0"] + k / info.get("fps", 30)
        hh, mm, ss = int(t // 3600) % 24, int(t % 3600 // 60), int(t % 60)
        cl = _clock_layer(f"{hh:02d}:{mm:02d}:{ss:02d}", s, (t % 1) < 0.5)
        blit(f, cl, W - m - cl[0].shape[1], y0)
    # 코스 진행 막대
    stops = cfg.get("stops")
    if stops and info.get("cp") is not None:
        rl, xs, ry, bh = _route_static(W, H, stops, s)
        top = y0 + ph + int(30 * s)
        blit(f, rl, 0, top)
        cp = min(info["cp"], len(stops) - 1)
        nxt = min(cp + 1, len(stops) - 1)
        p = xs[cp] + (xs[nxt] - xs[cp]) * min(1.0, max(0.0, info.get("frac", 0.0)))
        yy = top + ry
        cv2.line(f, (int(xs[0]), yy), (int(p), yy), LIME, max(3, int(9 * s)), cv2.LINE_AA)
        for i, x in enumerate(xs[:cp + 1]):
            cv2.circle(f, (int(x), yy), int(12 * s), LIME, -1, cv2.LINE_AA)
        pulse = 1 + 0.12 * np.sin(k / 4)
        cv2.circle(f, (int(p), yy), int(25 * s * pulse), INK, -1, cv2.LINE_AA)
        cv2.circle(f, (int(p), yy), int(25 * s * pulse), LIME, max(2, int(4 * s)), cv2.LINE_AA)
        _bike(f, p, yy, s * 0.9)


# ---------------- 자막 "sport" ----------------
def rich(text):
    lines, on = [], False
    for ln in text.split("\n"):
        runs = []
        for j, part in enumerate(ln.split("*")):
            if j:
                on = not on
            if part:
                runs.append((part, on))
        lines.append(runs)
    return lines


def sport_caption(text, W, H):
    k = ("cap", text, W, H)
    if k in _cache:
        return _cache[k]
    s = W / 1080 if H > W else H / 1080
    sz = int(66 * s)
    lines = rich(text)
    fn = F(sz)
    while sz > 28 and max(sum(fn.getlength(t) for t, _ in r) for r in lines) > W - 200 * s:
        sz -= 2; fn = F(sz)
    lh = int(sz * 1.55)
    tw = int(max(sum(fn.getlength(t) for t, _ in r) for r in lines))
    sk = int(30 * s)
    bw, bh = tw + int(90 * s) + sk, lh * len(lines) + int(24 * s)
    im = Image.new("RGBA", (bw + 20, bh + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(sk + 8, 8), (bw + 8, 8), (bw - sk + 8, bh + 8), (8, bh + 8)], fill=(0, 0, 0, 90))
    d.polygon([(sk, 0), (bw, 0), (bw - sk, bh), (0, bh)], fill=INK + (235,))
    d.polygon([(sk, 0), (sk + int(16 * s), 0), (int(16 * s), bh), (0, bh)], fill=LIME + (255,))
    y = int(12 * s) + lh / 2
    for r in lines:
        w = sum(fn.getlength(t) for t, _ in r)
        x = bw / 2 - w / 2 + int(8 * s)
        for t, hi in r:
            d.text((x, y), t, font=fn, fill=LIME if hi else (255, 255, 255), anchor="lm")
            x += fn.getlength(t)
        y += lh
    _cache[k] = _layer(im)
    return _cache[k]


def draw_sport_caption(f, k, text, bottom, alpha=1.0):
    H, W = f.shape[:2]
    lay = sport_caption(text, W, H)
    w, h = lay[0].shape[1], lay[0].shape[0]
    e = min(1.0, (k + 1) / 7)
    e = 1 - (1 - e) ** 3
    x = W / 2 - w / 2 - (1 - e) * W * 0.6
    blit(f, lay, x, bottom - h, alpha)


# ---------------- 효과 ----------------
def speed_lines(f, k, n):
    """화면 가장자리에서 가운데로 뻗는 흰 속도선(처음 1초)"""
    if k > 30:
        return
    H, W = f.shape[:2]
    rng = np.random.default_rng(k // 2)
    a = (1 - k / 30)
    ov = f.copy()
    cx, cy = W / 2, H * 0.45
    for _ in range(26):
        ang = rng.uniform(0, 2 * np.pi)
        r0 = rng.uniform(0.55, 0.75) * max(W, H)
        r1 = r0 + rng.uniform(0.2, 0.5) * max(W, H)
        p0 = (int(cx + np.cos(ang) * r0 * 0.6), int(cy + np.sin(ang) * r0 * 0.6))
        p1 = (int(cx + np.cos(ang) * r1), int(cy + np.sin(ang) * r1))
        cv2.line(ov, p0, p1, (255, 255, 255), int(rng.uniform(3, 9)), cv2.LINE_AA)
    cv2.addWeighted(ov, 0.75 * a, f, 1 - 0.75 * a, 0, dst=f)


def checker(w, h, sq, phase=0):
    yy, xx = np.mgrid[0:h, 0:w]
    return (((xx + phase) // sq + yy // sq) % 2).astype(np.uint8)


def draw_finish(f, k, n, text="FINISH!", ypos=0.30, hold=None):
    """체크무늬 띠가 휙 지나간 뒤 FINISH! 글자가 쿵"""
    H, W = f.shape[:2]
    s = W / 1080 if H > W else H / 1080
    bh = int(120 * s)
    ypos = min(ypos, (H - 4 * bh) / H)            # 아래 띠가 화면 밖으로 나가지 않게
    fa = 1.0 if hold is None else min(1.0, max(0.0, 1 - (k - hold) / 10))   # hold 프레임 뒤 사라짐(얼굴 가림 방지)
    if fa <= 0:
        return
    e = min(1.0, k / 10)
    e = 1 - (1 - e) ** 3
    for yy, dirn in ((int(H * ypos), 1), (int(H * ypos) + bh * 3, -1)):
        c = checker(W, bh, int(40 * s), int(k * 6 * dirn))
        band = np.where(c[..., None] == 1, 255, 20).astype(np.uint8).repeat(3, 2)
        off = int((1 - e) * W) * dirn
        x0, x1 = max(0, off), min(W, W + off)
        if x1 > x0:
            f[yy:yy + bh, x0:x1] = cv2.addWeighted(f[yy:yy + bh, x0:x1], 1 - 0.85 * fa, band[:, x0 - off:x1 - off], 0.85 * fa, 0)
    if k >= 6:
        lay = text_layer(text, int(170 * s), LIME, int(12 * s), INK)
        sc = 1 + 0.5 * max(0, 1 - (k - 6) / 6)
        rgb, a = lay
        if abs(sc - 1) > 1e-3:
            rgb = cv2.resize(rgb, None, fx=sc, fy=sc); a = cv2.resize(a, None, fx=sc, fy=sc)[..., None]
        blit(f, (rgb, a), W / 2 - rgb.shape[1] / 2, int(H * ypos) + bh * 2 - rgb.shape[0] / 2, fa)


# ---------------- 카운트다운 오프닝 ----------------
def countdown_frames(bg_frames, n, title, sub, fps=30, sfx=None, t_now=None):
    """bg_frames: 배경 프레임(길이 n). 0.5초 대기 → 3·2·1(각 1초) → GO!(1초) → 제목(남은 시간)"""
    for k, f in enumerate(bg_frames):
        if k >= n:
            break
        H, W = f.shape[:2]
        s = W / 1080 if H > W else H / 1080
        t = k / fps
        g = f.astype(np.float32)
        dark = 0.45 if t < 3.5 else max(0.45, 1 - (t - 3.5) * 0.6) if t < 4.5 else 0.75
        f = (g * dark).astype(np.uint8)
        phase = int((t - 0.5) // 1) if t >= 0.5 else -1        # 0,1,2 = 3,2,1 / 3 = GO
        kk = int(((t - 0.5) % 1) * fps) if t >= 0.5 else 0
        if sfx is not None and kk == 0 and 0 <= phase <= 3 and (k == 0 or int(((t - 1 / fps - 0.5) // 1)) != phase):
            sfx.append((t_now(k), "tick" if phase < 3 else "boom"))
        # 신호등 3개
        if t < 4.5:
            cy = int(H * 0.25)
            rr = int(52 * s)
            gap = int(150 * s)
            cv2.rectangle(f, (int(W / 2 - gap * 1.5), cy - int(rr * 1.6)), (int(W / 2 + gap * 1.5), cy + int(rr * 1.6)), INK, -1)
            for j in range(3):
                cx = int(W / 2 + (j - 1) * gap)
                on = phase >= j and phase < 3
                col = (RED if on else (70, 30, 34)) if phase < 3 else LIME
                cv2.circle(f, (cx, cy), rr, col, -1, cv2.LINE_AA)
        if 0 <= phase < 3:
            num = str(3 - phase)
            sc = 1.6 - 0.6 * min(1.0, kk / 8)
            lay = text_layer(num, int(300 * s), (255, 255, 255), int(14 * s), INK)
            rgb, a = lay
            rgb = cv2.resize(rgb, None, fx=sc, fy=sc); a = cv2.resize(a, None, fx=sc, fy=sc)[..., None]
            blit(f, (rgb, a), W / 2 - rgb.shape[1] / 2, H * 0.52 - rgb.shape[0] / 2, min(1.0, (fps - kk) / 6))
        elif phase == 3:
            if kk < 4:
                f = cv2.addWeighted(f, 0.4, np.full_like(f, 255), 0.6, 0)
            lay = text_layer("GO!", int(320 * s), LIME, int(16 * s), INK)
            sc = 1.3 - 0.3 * min(1.0, kk / 6)
            rgb, a = lay
            rgb = cv2.resize(rgb, None, fx=sc, fy=sc); a = cv2.resize(a, None, fx=sc, fy=sc)[..., None]
            blit(f, (rgb, a), W / 2 - rgb.shape[1] / 2, H * 0.48 - rgb.shape[0] / 2)
            speed_lines(f, kk, fps)
        elif phase >= 4:
            kt = int((t - 4.5) * fps)
            e = 1 - (1 - min(1.0, kt / 10)) ** 3
            tl = text_layer(title, int(120 * s), (255, 255, 255), int(10 * s), INK)
            w = tl[0].shape[1]
            if w > W - 60 * s:
                tl = text_layer(title, int(120 * s * (W - 60 * s) / w), (255, 255, 255), int(10 * s), INK)
                w = tl[0].shape[1]
            y = H * 0.42
            cv2.rectangle(f, (0, int(y - 20 * s)), (int(W * e), int(y + tl[0].shape[0] + 10 * s)), INK, -1)
            cv2.rectangle(f, (0, int(y + tl[0].shape[0] + 10 * s)), (int(W * e), int(y + tl[0].shape[0] + 22 * s)), LIME, -1)
            blit(f, tl, W / 2 - w / 2 - (1 - e) * W, y)
            if sub:
                sl = text_layer(sub, int(54 * s), LIME, int(6 * s), INK)
                blit(f, sl, W / 2 - sl[0].shape[1] / 2, y + tl[0].shape[0] + 50 * s, min(1.0, max(0.0, (kt - 6) / 8)))
        yield f


# ---------------- STAGE 카드 ----------------
def stage_card(base, n, no, title, sub, stops=None, cp=None, fps=30):
    """base: 어둡게 흐린 배경(np uint8). 사선 형광 띠 + STAGE 번호 + 제목 + 코스 막대"""
    H, W = base.shape[:2]
    s = W / 1080 if H > W else H / 1080
    lab = text_layer(f"STAGE {no:02d}" if isinstance(no, int) else str(no), int(64 * s), INK, 0)
    tsz = int(118 * s)
    while tsz > 40 and F(tsz).getlength(title) > W - 140 * s:
        tsz -= 4
    tl = text_layer(title, tsz, (255, 255, 255), int(8 * s), INK)
    sl = text_layer(sub, int(50 * s), LIME, int(5 * s), INK) if sub else None
    for k in range(n):
        f = base.copy()
        e = 1 - (1 - min(1.0, k / 9)) ** 3
        cy = int(H * 0.40)
        bh = int(130 * s)
        x1 = int(W * 1.2 * e)
        pts = np.array([[-50, cy - bh], [x1, cy - bh], [x1 - int(70 * s), cy], [-50, cy]], np.int32)
        cv2.fillPoly(f, [pts], LIME, cv2.LINE_AA)
        blit(f, lab, 60 * s - (1 - e) * W * 0.5, cy - bh / 2 - lab[0].shape[0] / 2)
        e2 = 1 - (1 - min(1.0, max(0, k - 5) / 10)) ** 3
        blit(f, tl, 60 * s + (1 - e2) * W, cy + 30 * s)
        if sl:
            blit(f, sl, 64 * s, cy + 40 * s + tl[0].shape[0], min(1.0, max(0.0, (k - 12) / 8)))
        # 아래 체크무늬 띠
        ch = int(36 * s)
        c = checker(W, ch, ch // 2, k * 4)
        band = np.where(c[..., None] == 1, 255, 20).astype(np.uint8).repeat(3, 2)
        f[H - ch - int(H * 0.06):H - int(H * 0.06)] = band
        yield f


# ---------------- 선수 소개(라인업) 카드 · 리플레이 표시 (2026-11-19) ----------------
def draw_player(f, k, no, bottom):
    """왼쪽 아래 'RIDER #07' 카드가 휙 들어옴. 이름 대신 번호(개인정보)"""
    H, W = f.shape[:2]
    s = W / 1080 if H > W else H / 1080
    e = 1 - (1 - min(1.0, k / 7)) ** 3
    num = text_layer(f"#{no:02d}", int(150 * s), LIME, int(10 * s), INK)
    lab = text_layer("RIDER", int(46 * s), (255, 255, 255), 0)
    bw = max(num[0].shape[1], lab[0].shape[1]) + int(60 * s)
    bh = num[0].shape[0] + lab[0].shape[0] - int(10 * s)
    x = int(40 * s - (1 - e) * (bw + 80 * s)); y = int(bottom - bh)
    pts = np.array([[x, y], [x + bw + int(30 * s), y], [x + bw, y + bh], [x, y + bh]], np.int32)
    cv2.fillPoly(f, [pts], INK, cv2.LINE_AA)
    cv2.rectangle(f, (x, y), (x + int(14 * s), y + bh), LIME, -1)
    blit(f, lab, x + 30 * s, y + 4 * s)
    blit(f, num, x + 24 * s, y + lab[0].shape[0] - 18 * s)


def draw_replay(f, k):
    """오른쪽 위(HUD 아래) 깜박이는 '◀◀ REPLAY' + 화면 가장자리 붉은 테"""
    H, W = f.shape[:2]
    s = W / 1080 if H > W else H / 1080
    top = int(36 * s + 62 * s + 30 * s + 132 * s + 24 * s)
    lay = text_layer("REPLAY", int(54 * s), (255, 255, 255), 0)
    w = lay[0].shape[1] + int(90 * s); h = lay[0].shape[0] + int(8 * s)
    x = W - w - int(44 * s)
    cv2.rectangle(f, (x, top), (x + w, top + h), RED, -1)
    if (k // 12) % 2 == 0:
        for j in range(2):
            cx = x + int((22 + j * 22) * s); cy = top + h // 2
            tri = np.array([[cx + int(14 * s), cy - int(14 * s)], [cx + int(14 * s), cy + int(14 * s)], [cx - int(6 * s), cy]], np.int32)
            cv2.fillPoly(f, [tri], (255, 255, 255), cv2.LINE_AA)
    blit(f, lay, x + int(70 * s), top + 2)
    t = max(2, int(8 * s))
    cv2.rectangle(f, (t // 2, t // 2), (W - t // 2, H - t // 2), RED, t)
