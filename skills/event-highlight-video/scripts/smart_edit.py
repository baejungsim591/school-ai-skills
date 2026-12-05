"""똑똑한 편집 도구 모음 (2026-10-15 추가). make_video.py가 import 한다.

1. 얼굴 자동 찾기  — OpenCV Zoo YuNet(MIT, models/face_detection_yunet_2023mar.onnx)
   돋보기(spot) 좌표를 격자로 재지 않아도 "spot": "auto" 로 얼굴 전체가 원 안에 들어가게 잡는다.
2. 영상 명장면 자동 고르기 — PySceneDetect(BSD-3)로 컷 경계를 찾고, 2fps 표본마다
   선명도·움직임·얼굴 수로 점수를 매겨 컷을 넘지 않는 가장 좋은 구간을 고른다. "start": "auto"
3. 흔들림 보정 — ffmpeg에 들어 있는 vid.stab(vidstabdetect/vidstabtransform). "stab": true
4. 색감(LUT) — 업계 표준 .cube 3D LUT를 읽어 사진·영상에 입힌다(자막·카드에는 안 입힘).
   luts/ 폴더의 기본 룩 6종은 make_luts()로 직접 만든 것이고, 다른 .cube 파일을 넣어도 된다.
"""
import os, subprocess, functools
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))


def ascii_path(p):
    """OpenCV dnn은 한글 등 비ASCII 경로의 모델 파일을 못 연다(실측: '작업 폴더 이름이 한글이면 실패').
    그런 경로면 임시 폴더(영문 경로)에 한 번 복사해 그 경로를 돌려준다."""
    try:
        p.encode("ascii")
        return p
    except UnicodeEncodeError:
        import tempfile, shutil
        d = os.path.join(tempfile.gettempdir(), "ehv_models")
        os.makedirs(d, exist_ok=True)
        q = os.path.join(d, os.path.basename(p))
        if not os.path.exists(q) or os.path.getsize(q) != os.path.getsize(p):
            shutil.copyfile(p, q)
        try:
            q.encode("ascii")
        except UnicodeEncodeError:
            raise RuntimeError(f"임시 폴더 경로도 영문이 아닙니다: {q}")
        return q


YUNET = ascii_path(os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx"))
LUT_DIR = os.path.join(HERE, "luts")


# ---------------------------------------------------------------- 1. 얼굴
_det = {}


def detect_faces(rgb, min_score=0.75, max_side=1280):
    """RGB 이미지 → 얼굴 목록 [{x,y,w,h,score}] (원본 픽셀, 큰 얼굴 순)."""
    h, w = rgb.shape[:2]
    s = min(1.0, max_side / max(h, w))
    sw, sh = max(1, int(w * s)), max(1, int(h * s))
    small = cv2.resize(rgb, (sw, sh)) if s < 1 else rgb
    key = (sw, sh, min_score)
    if key not in _det:
        _det[key] = cv2.FaceDetectorYN.create(YUNET, "", (sw, sh), min_score, 0.3, 5000)
    _, faces = _det[key].detect(cv2.cvtColor(np.ascontiguousarray(small), cv2.COLOR_RGB2BGR))
    out = []
    for f in (faces if faces is not None else []):
        x, y, fw, fh = (float(v) / s for v in f[:4])
        out.append({"x": x, "y": y, "w": fw, "h": fh, "score": float(f[-1])})
    return sorted(out, key=lambda d: -d["w"] * d["h"])


def spot_of(face, W, H):
    """YuNet 상자(이마~턱) → 돋보기 [x중심, y중심, r]. 머리카락·모자까지 들어가게 위로 올리고 넉넉히 잡는다."""
    cx = (face["x"] + face["w"] / 2) / W
    cy = (face["y"] + face["h"] * 0.42) / H
    r = 0.66 * max(face["w"], face["h"]) / H
    return [round(cx, 3), round(cy, 3), round(float(np.clip(r, 0.09, 0.30)), 3)]


def auto_spot(frame, which=0):
    """화면 프레임에서 which번째로 큰 얼굴의 돋보기 좌표. 얼굴이 없으면 None."""
    H, W = frame.shape[:2]
    faces = [f for f in detect_faces(frame) if f["h"] > H * 0.06]   # 너무 작은(먼) 얼굴은 돋보기 의미 없음
    return spot_of(faces[which], W, H) if len(faces) > which else None


def draw_faces(frame, faces_or_spots):
    """확인용: 찾은 얼굴에 번호와 돋보기 원을 그린 사본."""
    out = frame.copy()
    H, W = out.shape[:2]
    for i, sp in enumerate(faces_or_spots):
        x, y, r = sp
        c, rr = (int(x * W), int(y * H)), int(r * H)
        cv2.circle(out, c, rr, (255, 230, 0), 5, cv2.LINE_AA)
        cv2.putText(out, str(i), (c[0] - 14, c[1] - rr - 12), 0, 1.6, (255, 230, 0), 4, cv2.LINE_AA)
    return out


# ---------------------------------------------------------------- 2. 명장면
def scene_cuts(path):
    """컷(장면 전환) 시각 목록(초). PySceneDetect AdaptiveDetector."""
    try:
        from scenedetect import detect, AdaptiveDetector
        scenes = detect(path, AdaptiveDetector(), show_progress=False)
        return [s[0].seconds for s in scenes[1:]]
    except Exception as e:                      # 코덱 문제 등 → 컷 없음으로 보고 계속
        print(f"  (장면 검출 생략: {e})")
        return []


def moment_scores(path, step=0.5, width=480):
    """step초마다 (시각, 점수, 얼굴수). 점수 = 선명도 + 적당한 움직임 + 얼굴."""
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    every = max(1, int(round(fps * step)))
    rows, prev, i = [], None, 0
    while i < total:
        ok = cap.grab()
        if not ok:
            break
        if i % every == 0:
            ok, bgr = cap.retrieve()
            if not ok:
                break
            h, w = bgr.shape[:2]
            small = cv2.resize(bgr, (width, int(h * width / w)))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            sharp = np.log1p(cv2.Laplacian(gray, cv2.CV_32F).var())
            motion = 0.0 if prev is None else float(np.abs(gray.astype(np.int16) - prev).mean())
            prev = gray.astype(np.int16)
            faces = detect_faces(cv2.cvtColor(small, cv2.COLOR_BGR2RGB), 0.8, width)
            big = sum(1 for f in faces if f["h"] > small.shape[0] * 0.08)
            rows.append((i / fps, sharp, motion, big))
        i += 1
    cap.release()
    if not rows:
        return []
    sh = np.array([r[1] for r in rows]); mo = np.array([r[2] for r in rows]); fc = np.array([r[3] for r in rows])
    sh_n = (sh - sh.min()) / (np.ptp(sh) + 1e-6)
    mo_n = np.exp(-((mo - 6.0) / 6.0) ** 2)      # 가만히(0)도, 마구 흔들림(20+)도 아닌 적당한 움직임이 좋다
    shake = np.clip((mo - 18) / 15, 0, 1)        # 심한 흔들림 감점
    score = 0.45 * sh_n + 0.3 * mo_n + 0.35 * np.minimum(fc, 3) / 3 - 0.4 * shake
    return [(rows[k][0], float(score[k]), int(fc[k])) for k in range(len(rows))]


@functools.lru_cache(maxsize=64)
def _analysis(path, mtime):
    return scene_cuts(path), moment_scores(path)


def best_start(path, sec, dur, margin=0.3):
    """길이 sec 구간의 가장 좋은 시작 시각. 컷을 넘지 않는 구간 중 평균 점수 최대."""
    if dur <= sec + 2 * margin:
        return max(0.0, (dur - sec) / 2)
    cuts, rows = _analysis(path, os.path.getmtime(path))
    if not rows:
        return max(0.0, dur / 2 - sec / 2)
    t = np.array([r[0] for r in rows]); s = np.array([r[1] for r in rows])
    best, best_st = -1e9, max(0.0, dur / 2 - sec / 2)
    for st in np.arange(margin, dur - sec - margin + 1e-6, 0.25):
        en = st + sec
        if any(st + 0.15 < c < en - 0.15 for c in cuts):     # 컷이 구간 안에 있으면 탈락(같은 장면만)
            continue
        m = (t >= st) & (t <= en)
        if m.sum() == 0:
            continue
        sc = s[m].mean() - 0.15 * s[m].std()
        if sc > best:
            best, best_st = sc, float(st)
    return round(best_st, 2)


# ---------------------------------------------------------------- 3. 흔들림 보정
def stabilize(ff, path, start, dur, out):
    """[start, start+dur] 구간(앞뒤 1초 여유)을 vid.stab 2단계로 보정한 파일을 만든다. → (파일, 새 시작초)"""
    a = max(0.0, start - 1.0)
    seg, trf = out + ".seg.mp4", out + ".trf"
    run = lambda args: subprocess.run([ff, "-y", "-loglevel", "error"] + args, check=True)
    run(["-ss", f"{a:.2f}", "-t", f"{dur + 2.0:.2f}", "-i", path, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", seg])
    trf_arg = os.path.basename(trf)                       # vid.stab 경로 파서는 'C:' 콜론을 못 읽어서 상대경로로 넘긴다
    cwd = os.path.dirname(os.path.abspath(trf))
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", os.path.abspath(seg), "-vf",
                    f"vidstabdetect=shakiness=6:accuracy=12:result={trf_arg}", "-f", "null", "-"], check=True, cwd=cwd)
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", os.path.abspath(seg), "-vf",
                    f"vidstabtransform=input={trf_arg}:smoothing=18:optzoom=1:interpol=bicubic,unsharp=5:5:0.6",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", os.path.abspath(out)], check=True, cwd=cwd)
    for p in (seg, trf):
        try:
            os.remove(p)
        except OSError:
            pass
    return out, start - a


def shakiness(path, start, dur):
    """구간의 흔들림 정도(프레임 간 480px 기준). 실측: 삼각대·짐벌 0.2 안팎, 심하게 흔들린 손떨림 20 이상 → 3 이상이면 보정."""
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    prev, mags = None, []
    for _ in range(int(dur * fps)):
        ok, bgr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(bgr, (480, 270)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is not None:
            (dx, dy), _ = cv2.phaseCorrelate(prev, g)
            mags.append(np.hypot(dx, dy))
        prev = g
    cap.release()
    if len(mags) < 3:
        return 0.0
    m = np.array(mags)
    return float(np.abs(np.diff(m)).mean() * 3 + m.std())   # 꾸준한 팬은 낮게, 덜덜 떨림은 높게


# ---------------------------------------------------------------- 4. 색감 LUT
def read_cube(path):
    """.cube → (N, table[N(b), N(g), N(r), 3] float32 0~1). .cube 데이터는 r이 가장 빨리 바뀐다."""
    n, vals, dmin, dmax = None, [], np.zeros(3), np.ones(3)
    for line in open(path, encoding="utf-8", errors="ignore"):
        t = line.strip()
        if not t or t.startswith("#") or t.upper().startswith("TITLE"):
            continue
        k = t.split()
        if k[0].upper() == "LUT_3D_SIZE":
            n = int(k[1])
        elif k[0].upper() == "DOMAIN_MIN":
            dmin = np.array(k[1:4], np.float32)
        elif k[0].upper() == "DOMAIN_MAX":
            dmax = np.array(k[1:4], np.float32)
        elif k[0][0].isdigit() or k[0][0] in "-.":
            vals.append([float(v) for v in k[:3]])
    if not n or len(vals) != n ** 3:
        raise ValueError(f"{path}: 3D LUT 형식이 아님 (size={n}, 값 {len(vals)}개)")
    tab = np.array(vals, np.float32).reshape(n, n, n, 3)
    return n, (tab - dmin) / (dmax - dmin)


def write_cube(path, fn, n=33, title=""):
    """fn(rgb[...,3] 0~1) → rgb 를 .cube로 저장."""
    g = np.linspace(0, 1, n, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    rgb = np.clip(fn(np.stack([r, gg, b], -1)), 0, 1).reshape(-1, 3)
    with open(path, "w", encoding="utf-8", newline="\n") as fo:
        fo.write(f"TITLE \"{title or os.path.basename(path)}\"\nLUT_3D_SIZE {n}\n")
        fo.writelines(f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n" for v in rgb)


@functools.lru_cache(maxsize=16)
def _fast_table(path):
    """33³ LUT → 7비트(128³) 바로 찾기 표(uint8). 한 번 만들면 프레임마다 표 찾기 한 번으로 끝난다."""
    n, tab = read_cube(path)
    q = np.arange(128, dtype=np.float32) * 255 / 127 / 255 * (n - 1)
    i0 = np.floor(q).astype(int); i1 = np.minimum(i0 + 1, n - 1); fr = (q - i0)[:, None]
    # 축별 선형보간(삼선형): r → g → b 순서
    t = tab[:, :, i0] * (1 - fr) + tab[:, :, i1] * fr                         # [b, g, 128r, 3]
    t = t[:, i0] * (1 - fr)[None, :, None] + t[:, i1] * fr[None, :, None]       # [b, 128g, 128r, 3]
    t = t[i0] * (1 - fr)[:, None, None] + t[i1] * fr[:, None, None]             # [128b, 128g, 128r, 3]
    rgb = np.clip(t * 255 + 0.5, 0, 255).astype(np.uint8).reshape(-1, 3)
    packed = np.zeros((rgb.shape[0], 4), np.uint8)       # RGBX를 32비트 하나로 묶어 한 번에 찾는다(3열 찾기보다 2배 빠름)
    packed[:, :3] = rgb
    return packed.view(np.uint32).ravel()


def look_path(name):
    if not name:
        return None
    p = name if os.path.isfile(name) else os.path.join(LUT_DIR, name if name.endswith(".cube") else name + ".cube")
    if not os.path.isfile(p) and os.path.splitext(os.path.basename(p))[0] in LOOKS:
        make_luts()   # 기본 룩 6종은 저장소에 넣지 않고 처음 쓸 때 만든다
    if not os.path.isfile(p):
        print(f"  (색감 '{name}' 파일 없음 → 원본 색)")
        return None
    return p


def apply_look(f, name, strength=1.0):
    p = look_path(name)
    if p is None or strength <= 0:
        return f
    t = _fast_table(p)
    q = f >> 1
    idx = q[..., 2].astype(np.uint32)
    idx <<= 7; idx |= q[..., 1]; idx <<= 7; idx |= q[..., 0]
    out = np.ascontiguousarray(t.take(idx).view(np.uint8).reshape(f.shape[0], f.shape[1], 4)[..., :3])
    if strength >= 0.999:
        return out
    return cv2.addWeighted(out, strength, f, 1 - strength, 0)


def graded(frames, name, strength=1.0):
    """프레임 생성기에 색감을 입혀 넘겨준다(전환·자막 합성 전에)."""
    if not name:
        yield from frames
        return
    for f in frames:
        yield apply_look(f, name, strength)


# 기본 룩: 직접 설계(수식). 필요하면 python smart_edit.py --make-luts 로 다시 만든다.
def _luma(x):
    return x[..., :1] * 0.2126 + x[..., 1:2] * 0.7152 + x[..., 2:3] * 0.0722


def _sat(x, k):
    y = _luma(x)
    return y + (x - y) * k


def _curve(x, lift=0.0, gain=1.0, gamma=1.0, contrast=0.0):
    x = lift + (gain - lift) * x
    x = np.clip(x, 0, 1) ** gamma
    return x + contrast * (x - 0.5) * (1 - np.abs(2 * x - 1))


LOOKS = {
    # 따뜻한 필름: 검정이 살짝 뜨고 하이라이트가 노르스름 — 회상·가족·감동
    "warm_film": lambda x: _sat(_curve(x * [1.05, 1.0, 0.88] + [0.02, 0.012, 0.0], 0.04, 0.97, 1.02, 0.18), 0.86),
    # 청록-주황 시네마틱: 그림자는 청록, 피부·하이라이트는 주황 — 모험·풍경
    "teal_orange": lambda x: _sat(_curve(x + (0.5 - _luma(x)) * np.array([-0.10, 0.02, 0.12]), 0.0, 1.0, 1.05, 0.30), 1.08),
    # 파스텔: 대비 낮고 밝고 부드럽게 — 유치원·봄·귀여운 장면
    "soft_pastel": lambda x: _sat(_curve(x * [1.0, 1.0, 1.03], 0.08, 1.0, 0.88, -0.10), 0.80),
    # 흑백 필름: 따뜻한 회색, 대비 있게 — 옛날 사진 느낌·엔딩
    "mono_film": lambda x: np.clip(_curve(_luma(x), 0.03, 0.98, 1.05, 0.35) * [1.03, 1.0, 0.95], 0, 1),
    # 비비드: 채도·대비 업 — 운동회·파티·물놀이
    "vivid_pop": lambda x: _sat(_curve(x, 0.0, 1.0, 0.97, 0.28), 1.30),
    # 맑은 아침: 살짝 차갑고 밝게 — 등교·아침 산책·바다
    "cool_morning": lambda x: _sat(_curve(x * [0.95, 1.0, 1.07], 0.03, 1.0, 0.92, 0.10), 0.95),
}


def make_luts(n=33):
    os.makedirs(LUT_DIR, exist_ok=True)
    for k, fn in LOOKS.items():
        write_cube(os.path.join(LUT_DIR, k + ".cube"), lambda x, fn=fn: fn(x.astype(np.float32)), n, k)
    return sorted(os.listdir(LUT_DIR))


if __name__ == "__main__":
    import sys
    if "--make-luts" in sys.argv:
        print(make_luts())
