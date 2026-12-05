"""무빙 포스트카드 릴스 렌더러 (moving-postcards-reel 스킬).

python postcard.py cfg.json

cfg 예:
{
  "out": "out.mp4", "size": [1080, 1920], "fps": 30,
  "font": "fonts/BMDOHYEON_ttf.ttf",
  "music": "bgm/song.mp3", "music_start": 3.95,   # 곡의 이 시각(초)이 영상 0초
  "bpm": 112.35,
  "kicker": "moving postcards from", "title": "가을 운동회", "sub": "2026. 10. 10.",
  "red": [208, 16, 26],
  "clips": {"a": ["원본.mp4", 12.5, 0.5]},   # 이름: [파일, 시작초, 가로 중심 0~1(생략 0.5)]
  "segments": [
    {"type": "strips", "beats": 8, "clips": ["a","b","c","d","e"]},
    {"type": "title",  "beats": 8, "type_beats": 1, "clips": ["f","g","h"]},
    {"type": "cut",    "beats": 2, "clip": "a", "flash": true},
    {"type": "grid",   "beats": 4, "clips": ["a","b","c","d","e","f"]},
    {"type": "circles","beats": 4, "clips": ["a","b","c"]},
    {"type": "diag",   "beats": 2, "clips": ["a","b"]},
    {"type": "slow",   "beats": 4, "clip": "a", "speed": 0.5},
    {"type": "end",    "beats": 4, "clip": "a"}
  ]
}
"""
import json, math, subprocess, sys, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

CFG = json.load(open(sys.argv[1], encoding="utf-8"))
W, H = CFG.get("size", [1080, 1920])
FPS = CFG.get("fps", 30)
BEAT = 60.0 / CFG["bpm"]
RED = tuple(CFG.get("red", [208, 16, 26]))[::-1]  # BGR
FONT = CFG["font"]
GRADE = CFG.get("grade", True)
CACHE = {}


def ease(x):  # easeOutExpo
    x = min(max(x, 0.0), 1.0)
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def grade(img):
    """따뜻한 필름: 그림자 청록·밝은 곳 주황, 채도 살짝 낮춤."""
    f = img.astype(np.float32) * np.float32(1 / 255)
    lum = f.mean(axis=2, keepdims=True)
    f = lum + (f - lum) * np.float32(0.88)
    sh = (1 - lum) ** 2
    hi = lum ** 2
    f += sh * np.array([0.035, 0.02, -0.01], np.float32) + hi * np.array([-0.04, 0.0, 0.05], np.float32)  # BGR
    f = np.float32(0.03) + f * np.float32(0.95)
    return cv2.convertScaleAbs(f, alpha=255)


def load_clip(name, need):
    """클립 앞 need초 프레임(1080p 원본, 30fps)을 읽어 캐시. 원본 파일에서 ffmpeg으로 바로 자름."""
    if name in CACHE and CACHE[name][2] >= need:  # 파일 끝이라 프레임이 모자라도 다시 읽지 않음
        return CACHE[name][:2]
    src, start = CFG["clips"][name][:2]
    cx = CFG["clips"][name][2] if len(CFG["clips"][name]) > 2 else 0.5
    if src.lower().endswith((".jpg", ".jpeg", ".png")):  # 사진은 정지 화면 한 장
        img = cv2.imdecode(np.fromfile(src, np.uint8), cv2.IMREAD_COLOR)
        img = cv2.resize(img, (1920, int(img.shape[0] * 1920 / img.shape[1])), interpolation=cv2.INTER_AREA)
        CACHE[name] = ([grade(img) if GRADE else img], cx, 1e9)
        return CACHE[name][:2]
    dur = need + 0.2
    cmd =["ffmpeg", "-v", "error", "-ss", str(start), "-t", f"{dur:.3f}", "-i", src,
           "-vf", f"fps={FPS},scale=1920:1080", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 1080, 1920, 3)
    frames = [grade(f) if GRADE else f.copy() for f in fr]
    if not frames:
        raise SystemExit(f"클립 {name} 프레임 없음: {src} @{start}")
    CACHE[name] = (frames, cx, need)
    return frames, cx


def frame_at(name, t, need):
    frames, cx = load_clip(name, need)
    i = min(int(t * FPS), len(frames) - 1)
    return frames[i], cx


def cover(img, w, h, cx=0.5, cy=0.5, zoom=1.0):
    """img에서 w:h 비율 영역을 (cx,cy) 중심으로 잘라 w x h로."""
    if isinstance(cx, (list, tuple)):  # 클립 설정에 [cx, cy]로 세로 위치도 줄 수 있음
        cx, cy = cx
    ih, iw = img.shape[:2]
    a = w / h
    ch = ih / zoom
    cw = ch * a
    if cw > iw / zoom:
        cw = iw / zoom
        ch = cw / a
    x0 = min(max(cx * iw - cw / 2, 0), iw - cw)
    y0 = min(max(cy * ih - ch / 2, 0), ih - ch)
    crop = img[int(y0):int(y0 + ch), int(x0):int(x0 + cw)]
    return cv2.resize(crop, (max(w, 1), max(h, 1)), interpolation=cv2.INTER_AREA if cw > w else cv2.INTER_CUBIC)


_txt = {}


def text_img(s, size, color=(255, 255, 255), spacing=0):
    """글자 한 줄 RGBA(numpy, BGR+A). spacing=자간(px)."""
    key = (s, size, color, spacing)
    if key in _txt:
        return _txt[key]
    f = ImageFont.truetype(FONT, size)
    widths = [f.getbbox(c)[2] if c.strip() else size * 0.35 for c in s]
    tw = int(sum(widths) + spacing * max(len(s) - 1, 0)) + 4
    th = int(size * 1.3)
    im = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 0
    for c, wdt in zip(s, widths):
        d.text((x, 0), c, font=f, fill=tuple(color[::-1]) + (255,))
        x += wdt + spacing
    a = np.array(im)
    out = np.dstack([a[..., 2::-1][..., :3], a[..., 3]])
    _txt[key] = out
    return out


def fit_size(s, size, maxw, spacing_ratio=0.0):
    while size > 20 and text_img(s, size, spacing=int(size * spacing_ratio)).shape[1] > maxw:
        size -= 4
    return size


def paste(canvas, rgba, x, y, alpha=1.0):
    h, w = rgba.shape[:2]
    x, y = int(x), int(y)
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, canvas.shape[1]), min(y + h, canvas.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    src = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = src[..., 3:4].astype(np.float32) / 255 * alpha
    reg = canvas[y0:y1, x0:x1].astype(np.float32)
    canvas[y0:y1, x0:x1] = (reg * (1 - a) + src[..., :3] * a).astype(np.uint8)


def title_block(canvas, n_chars=None, y=None, alpha=1.0):
    """'moving postcards from' + 빨간 큰 제목(자간 넓게). n_chars: 타자 중이면 보일 글자 수."""
    title = CFG["title"]
    size = fit_size(title, CFG.get("title_size", 220), W - 80, 0.06)
    sp = int(size * 0.06)
    full = text_img(title, size, RED, sp)
    shown = title if n_chars is None else title[:n_chars]
    im = text_img(shown, size, RED, sp) if shown else None
    x = (W - full.shape[1]) // 2
    y = H * 0.45 if y is None else y
    k = text_img(CFG.get("kicker", ""), 42)
    paste(canvas, k, x + 4, y - 52, alpha)
    if CFG.get("kicker_right"):
        kr = text_img(CFG["kicker_right"], 42)
        paste(canvas, kr, x + full.shape[1] - kr.shape[1], y - 52, alpha)
    if im is not None:
        paste(canvas, im, x, y, alpha)


# ---------- 구간 렌더러: f(local_t, dur, seg) -> frame ----------

def seg_strips(t, dur, s):
    c = np.zeros((H, W, 3), np.uint8)
    names = s["clips"]
    n = len(names)
    sw = W // n
    collapse0 = dur - 2 * BEAT
    shrink = ease((t - collapse0) / (2 * BEAT)) if t > collapse0 else 0
    band_h = int(H * (1 - 0.72 * shrink))
    band_w_scale = 1 - 0.3 * shrink
    for k, nm in enumerate(names):
        appear = k * BEAT * 0.5
        if t < appear:
            continue
        p = ease((t - appear) / (BEAT * 0.5))
        img, cx = frame_at(nm, t, dur)
        cell = cover(img, sw - 6, band_h, cx)
        x = int(W / 2 + (k * sw - W / 2) * band_w_scale) + 3
        y = (H - band_h) // 2 + int((1 - p) * -H * 0.3)
        ys, ye = max(y, 0), min(y + band_h, H)
        if ye > ys:
            cw = int(cell.shape[1] * band_w_scale)
            cellr = cv2.resize(cell, (max(cw, 1), band_h))
            c[ys:ye, x:x + cw] = cellr[ys - y:ye - y, : max(0, min(cw, W - x))][:, : W - x]
    if shrink > 0.85:
        c = (c * (1 - (shrink - 0.85) / 0.15)).astype(np.uint8)
    return c


def seg_title(t, dur, s):
    c = np.zeros((H, W, 3), np.uint8)
    tb = s.get("type_beats", 2) * BEAT
    title = CFG["title"]
    if t < tb:
        n = int(len(title) * t / tb) + 1
        title_block(c, n)
        return c
    tt = t - tb
    names = s["clips"]
    k = min(int(tt / BEAT), 10 ** 6)
    nm = names[k % len(names)]
    grow = ease(tt / max(dur - tb, 1e-3))
    bh = int(H * (0.28 + 0.72 * grow))
    img, cx = frame_at(nm, tt - k * BEAT, BEAT)
    band = cover(img, W, bh, cx, zoom=1.0 + 0.04 * (tt / dur))
    y0 = (H - bh) // 2
    c[y0:y0 + bh] = band
    title_block(c, None)
    return c


def seg_cut(t, dur, s):
    img, cx = frame_at(s["clip"], t, dur)
    c = cover(img, W, H, cx, zoom=1.0 + 0.06 * t / dur)
    if s.get("flash") and t < 2 / FPS:
        c = np.full_like(c, 255)
    return c


def seg_slow(t, dur, s):
    sp = s.get("speed", 0.5)
    img, cx = frame_at(s["clip"], t * sp, dur * sp)
    c = cover(img, W, H, cx, zoom=1.03 + 0.04 * t / dur)
    bar = int(H * 0.11 * ease(t / BEAT))
    c[:bar] = 0
    c[H - bar:] = 0
    return c


def seg_grid(t, dur, s):
    names = s["clips"]
    cols, rows = s.get("cols", 2), s.get("rows", 3)
    cw, ch = W // cols, H // rows
    base, bcx = frame_at(names[0], t, dur)
    full = cover(base, W, H, bcx)
    c = full.copy()
    step = (dur - BEAT) / (cols * rows)  # 칸이 하나씩 바뀜, 마지막 한 박은 칸이 꺼짐
    order = s.get("order", list(range(cols * rows)))
    for i, cell in enumerate(order):
        on = BEAT * 0.5 + i * step * 0.7
        if t < on:
            continue
        r, q = divmod(cell, cols)
        nm = names[1 + i % (len(names) - 1)]
        img, cx = frame_at(nm, t - on, dur)
        piece = cover(img, cw, ch, cx)
        if t - on < 2 / FPS:
            piece = np.full_like(piece, 255)
        off = dur - BEAT + i * (BEAT / (cols * rows))
        if t > off:
            piece = np.zeros_like(piece)
        c[r * ch:(r + 1) * ch, q * cw:(q + 1) * cw] = piece
    for q in range(1, cols):
        c[:, q * cw - 2:q * cw + 2] = 15
    for r in range(1, rows):
        c[r * ch - 2:r * ch + 2] = 15
    return c


def seg_circles(t, dur, s):
    c = np.zeros((H, W, 3), np.uint8)
    names = s["clips"]
    n = len(names)
    horiz = W > H  # 가로 화면이면 원을 옆으로 나란히
    R = int(min(H * 0.36, W / (n * 2.3))) if horiz else int(min(W * 0.36, H / (n * 2.3)))
    expand0 = dur - BEAT
    for k, nm in enumerate(names):
        on = k * BEAT * 0.5
        if t < on:
            continue
        p = ease((t - on) / (BEAT * 0.5))
        off = (k - (n - 1) / 2) * R * 2.25
        wob = R * 0.35 if k % 2 else -R * 0.35
        cxp, cy = (int(W / 2 + off), int(H / 2 + wob)) if horiz else (int(W / 2 + wob), int(H / 2 + off))
        r = int(R * p)
        last = k == n - 1 and t > expand0
        if last:
            e = ease((t - expand0) / BEAT)
            r = int(R + e * math.hypot(W, H))
        img, cx = frame_at(nm, t - on, dur)
        bg = cover(img, W, H, cx)
        m = np.zeros((H, W), np.uint8)
        cv2.circle(m, (cxp, cy), max(r, 1), 255, -1, cv2.LINE_AA)
        a = (m.astype(np.float32) / 255)[..., None]
        c = (c * (1 - a) + bg * a).astype(np.uint8)
    return c


def seg_diag(t, dur, s):
    a_nm, b_nm = s["clips"][:2]
    ia, ca = frame_at(a_nm, t, dur)
    ib, cb = frame_at(b_nm, t, dur)
    A = cover(ia, W, H, ca)
    B = cover(ib, W, H, cb)
    p = ease(t / (dur * 0.8))
    n = s.get("bands", 6)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx + yy * 0.5) / (W + H * 0.5)  # 사선 좌표 0..1
    band = (u * n) % 1.0
    idx = np.floor(u * n)
    delay = (idx / n) * 0.5
    local = np.clip((p - delay) / 0.5, 0, 1)
    m = (band < local).astype(np.float32)[..., None]
    return (A * (1 - m) + B * m).astype(np.uint8)


def seg_end(t, dur, s):
    c = np.zeros((H, W, 3), np.uint8)
    if s.get("clip"):
        img, cx = frame_at(s["clip"], t, dur)
        bh = int(H * 0.30)
        band = cover(img, W, bh, cx)
        fade = 1 - ease(max(0, t - (dur - BEAT)) / BEAT)
        y0 = (H - bh) // 2
        c[y0:y0 + bh] = (band * fade).astype(np.uint8)
    ts = fit_size(CFG["title"], CFG.get("title_size", 220), W - 80, 0.06)
    title_block(c, None, y=(H - int(H * 0.30)) // 2 - int(ts * 1.3) - 10)  # 그림 띠 바로 위 (가로·세로 공통)
    sub = CFG.get("sub", "")
    if sub:
        si = text_img(sub, 44, (235, 235, 235), 6)
        paste(c, si, (W - si.shape[1]) // 2, (H + int(H * 0.30)) // 2 + 40)  # 그림 띠 바로 아래
    if t > dur - 2 / FPS:
        c[:] = 0
    return c


SEG = dict(strips=seg_strips, title=seg_title, cut=seg_cut, slow=seg_slow, grid=seg_grid,
           circles=seg_circles, diag=seg_diag, end=seg_end)


def main():
    segs = CFG["segments"]
    bounds, acc = [], 0.0
    for s in segs:
        d = s["beats"] * BEAT
        bounds.append((acc, d, s))
        acc += d
    total = acc
    out = CFG.get("out", "out.mp4")
    tmp = out + ".video.mp4"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                          "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", tmp],
                         stdin=subprocess.PIPE)
    nfr = int(round(total * FPS))
    cur = None
    rng = np.random.default_rng(1)
    for i in range(nfr):
        t = i / FPS
        for st, d, s in bounds:
            if st <= t < st + d or (s is bounds[-1][2] and t >= st):
                break
        if s is not cur:  # 구간 바뀌면 지난 구간 클립만 쓰는 캐시 비움
            keep = set([s.get("clip")] + s.get("clips", []))
            for k in list(CACHE):
                if k not in keep:
                    del CACHE[k]
            cur = s
        fr = SEG[s["type"]](t - st, d, s)
        if CFG.get("grain", 6):
            g = rng.normal(0, CFG.get("grain", 6), (H // 4, W // 4, 1)).astype(np.float32)
            g = cv2.resize(g, (W, H))[..., None]
            fr = np.clip(fr.astype(np.float32) + g, 0, 255).astype(np.uint8)
        p.stdin.write(np.ascontiguousarray(fr).tobytes())
        if i % 60 == 0:
            print(f"{i}/{nfr}", flush=True)
    p.stdin.close()
    p.wait()
    ms = CFG.get("music_start", 0.0)
    fade = 0.6
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-ss", str(ms), "-i", CFG["music"],
                    "-filter_complex", f"[1:a]atrim=0:{total:.3f},afade=t=out:st={total - fade:.3f}:d={fade},"
                    "loudnorm=I=-14:TP=-1.5[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
    os.remove(tmp)
    # 구간 시작 시각(박자 확인용)
    json.dump([{"t": round(st, 3), "type": s["type"]} for st, d, s in bounds],
              open(out + ".marks.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("done", out, f"{total:.2f}s")


if __name__ == "__main__":
    main()
