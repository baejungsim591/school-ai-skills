"""gl-transitions(https://github.com/gl-transitions/gl-transitions, MIT License,
Copyright (c) 2017-present gl-transitions contributors) 의 GLSL 전환 효과 일부를 numpy/cv2로 옮긴 것.
GPU 없이 make_video.py의 add_segment에서 바로 쓴다.

사용: blend(name, a, b, p)  a=이전 프레임, b=다음 프레임(H×W×3 uint8, RGB), p=진행도 0~1
GLSL은 uv 원점이 왼쪽 아래(y 위로 증가)라서 여기서도 같은 좌표계로 계산한다.
"""
import numpy as np, cv2

_grid_cache = {}


def _uv(h, w):
    key = (h, w)
    if key not in _grid_cache:
        x = (np.arange(w, dtype=np.float32) + 0.5) / w
        y = 1.0 - (np.arange(h, dtype=np.float32) + 0.5) / h
        _grid_cache[key] = np.meshgrid(x, y)
    return _grid_cache[key]


def _sample(img, ux, uy):
    """uv 좌표(GLSL식)로 이미지 샘플링. 밖은 가장자리 복제(clamp-to-edge)."""
    h, w = img.shape[:2]
    mx = (ux * w - 0.5).astype(np.float32)
    my = ((1.0 - uy) * h - 0.5).astype(np.float32)
    return cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _mix(a, b, m):
    m = np.asarray(m, dtype=np.float32)
    if m.ndim == 2:
        m = m[..., None]
    return np.clip(a.astype(np.float32) * (1 - m) + b.astype(np.float32) * m, 0, 255).astype(np.uint8)


def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _rand(x, y):
    return np.modf(np.sin(x * 12.9898 + y * 78.233) * 43758.5453)[0] % 1.0


def heart(a, b, p):
    x, y = _uv(*a.shape[:2])
    if p == 0:
        return a.copy()
    ox, oy = (x - 0.5) / (1.6 * p), (y - 0.4) / (1.6 * p)
    q = ox * ox + oy * oy - 0.3
    return _mix(a, b, (q * q * q <= ox * ox * oy * oy * oy).astype(np.float32))


def circleopen(a, b, p, smooth=0.3):
    x, y = _uv(*a.shape[:2])
    m = _smoothstep(-smooth, 0.0, 1.414213562 * np.hypot(x - 0.5, y - 0.5) - p * (1 + smooth))
    return _mix(a, b, 1 - m)


def directionalwarp(a, b, p, smooth=0.1, direction=(-1.0, 1.0)):
    x, y = _uv(*a.shape[:2])
    v = np.array(direction, np.float32)
    v /= np.linalg.norm(v)
    v /= abs(v[0]) + abs(v[1])
    d = v[0] * 0.5 + v[1] * 0.5
    m = 1 - _smoothstep(-smooth, 0.0, v[0] * x + v[1] * y - (d - 0.5 + p * (1 + smooth)))
    fa = _sample(a, (x - 0.5) * (1 - m) + 0.5, (y - 0.5) * (1 - m) + 0.5)
    fb = _sample(b, (x - 0.5) * m + 0.5, (y - 0.5) * m + 0.5)
    return _mix(fa, fb, m)


def ripple(a, b, p, amplitude=100.0, speed=50.0):
    x, y = _uv(*a.shape[:2])
    dx, dy = x - 0.5, y - 0.5
    dist = np.hypot(dx, dy)
    k = (np.sin(p * dist * amplitude - p * speed) + 0.5) / 30.0 * p
    return _mix(_sample(a, x + dx * k, y + dy * k), b, _smoothstep(0.2, 1.0, p))


def pixelize(a, b, p, squares_min=20, steps=50):
    x, y = _uv(*a.shape[:2])
    d = min(p, 1 - p)
    dist = np.ceil(d * steps) / steps
    if dist > 0:
        s = 2.0 * dist / squares_min
        x, y = (np.floor(x / s) + 0.5) * s, (np.floor(y / s) + 0.5) * s
    return _mix(_sample(a, x, y), _sample(b, x, y), p)


def glitch(a, b, p):
    """GlitchMemories: 16px 블록 단위로 RGB 채널이 어긋나며 넘어감(원본은 픽셀 좌표 기준)."""
    h, w = a.shape[:2]
    x, y = _uv(h, w)
    px, py = x * w, y * h
    nx = np.floor(px / 16) / 64 + np.floor(p * 1200.0) / 64
    ny = np.floor(py / 16) / 64 + np.floor(p * 3500.0) / 64
    ddx = (nx % 1.0 - 0.5) * 0.3 * (1 - p) if p > 0 else 0 * nx
    ddy = (ny % 1.0 - 0.5) * 0.3 * (1 - p) if p > 0 else 0 * ny
    out = np.empty_like(a)
    for c, s in enumerate((0.2, 0.3, 0.5)):
        sx, sy = x + ddx * s, y + ddy * s
        out[..., c] = _mix(_sample(a, sx, sy), _sample(b, sx, sy), p)[..., c]
    return out


def dreamyzoom(a, b, p, rotation=6.0, scale=1.2):
    h, w = a.shape[:2]
    x, y = _uv(h, w)
    ratio = w / h
    deg = np.pi / 80.0  # 원본 DEG2RAD 상수(0.0392699...)를 그대로 씀
    if p < 0.5:
        ph = p * 2
        ang, sc = rotation * deg * ph, 1 + (scale - 1) * ph
    else:
        ph = (p - 0.5) * 2
        ang, sc = -rotation * deg * (1 - ph), scale + (1 - scale) * ph
    qx, qy = (x - 0.5) / sc * ratio, (y - 0.5) / sc
    an = np.arctan2(qy, qx) + ang
    di = np.hypot(qx, qy)
    sx, sy = np.cos(an) * di / ratio + 0.5, np.sin(an) * di + 0.5
    c = _sample(a if p < 0.5 else b, sx, sy).astype(np.float32)
    glow = ph if p < 0.5 else 1 - ph
    return np.clip(c + glow * 255, 0, 255).astype(np.uint8)


def windowslice(a, b, p, count=10.0, smooth=0.5):
    x, _ = _uv(*a.shape[:2])
    pr = _smoothstep(-smooth, 0.0, x - p * (1 + smooth))
    return _mix(a, b, (pr <= (count * x) % 1.0).astype(np.float32))


def wind(a, b, p, size=0.2):
    x, y = _uv(*a.shape[:2])
    r = _rand(0.0, y)
    m = _smoothstep(0.0, -size, x * (1 - size) + size * r - p * (1 + size))
    return _mix(a, b, m)


def squareswire(a, b, p, squares=(10, 10), direction=(1.0, -0.5), smooth=1.6):
    x, y = _uv(*a.shape[:2])
    v = np.array(direction, np.float32)
    v /= np.linalg.norm(v)
    v /= abs(v[0]) + abs(v[1])
    d = v[0] * 0.5 + v[1] * 0.5
    pr = _smoothstep(-smooth, 0.0, v[0] * x + v[1] * y - (d - 0.5 + p * (1 + smooth)))
    sx, sy = (x * squares[0]) % 1.0, (y * squares[1]) % 1.0
    lo, hi = pr / 2, 1 - pr / 2
    m = (p > 0) * (sx >= lo) * (sy >= lo) * (sx <= hi) * (sy <= hi)
    return _mix(a, b, m.astype(np.float32))


def radial(a, b, p, smooth=1.0):
    x, y = _uv(*a.shape[:2])
    m = _smoothstep(0.0, smooth, np.arctan2(y * 2 - 1, x * 2 - 1) - (p - 0.5) * np.pi * 2.5)
    return _mix(b, a, m)


def crosszoom(a, b, p, strength=0.4, samples=16):
    """CrossZoom: 모션블러 줌으로 휙. 원본 41샘플 → 속도 위해 16샘플, 반 해상도 계산 후 확대."""
    h, w = a.shape[:2]
    sa, sb = cv2.resize(a, (w // 2, h // 2)), cv2.resize(b, (w // 2, h // 2))
    x, y = _uv(h // 2, w // 2)
    cx = 0.25 + 0.5 * p
    if p <= 0:
        dis = 0.0
    elif p >= 1:
        dis = 1.0
    else:
        t = p * 2
        dis = 0.5 * 2 ** (10 * (t - 1)) if t < 1 else 0.5 * (2 - 2 ** (-10 * (t - 1)))
    st = -strength / 2 * (np.cos(np.pi * p / 0.5) - 1)
    tx, ty = cx - x, 0.5 - y
    off = _rand(x, y)
    acc = np.zeros(sa.shape, np.float32)
    tot = 0.0
    for t in range(samples + 1):
        pc = (t + off) / samples
        wt = (4 * (pc - pc * pc))[..., None]
        sx, sy = x + tx * pc * st, y + ty * pc * st
        acc += _mix(_sample(sa, sx, sy), _sample(sb, sx, sy), dis).astype(np.float32) * wt
        tot = tot + wt
    out = np.clip(acc / np.maximum(tot, 1e-6), 0, 255).astype(np.uint8)
    out = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    # 양 끝(블러 0)에서는 원본 해상도로 이어지도록 블러 세기만큼만 반 해상도 결과를 섞는다
    return _mix(_mix(a, b, dis), out, st / strength)


TRANSITIONS = {
    "heart": heart, "circleopen": circleopen, "directionalwarp": directionalwarp,
    "ripple": ripple, "pixelize": pixelize, "glitch": glitch, "dreamyzoom": dreamyzoom,
    "windowslice": windowslice, "wind": wind, "squareswire": squareswire,
    "radial": radial, "crosszoom": crosszoom,
}


def blend(name, a, b, p):
    return TRANSITIONS[name](a, b, float(np.clip(p, 0.0, 1.0)))
