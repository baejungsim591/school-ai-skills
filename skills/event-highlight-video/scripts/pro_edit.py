"""고급 편집 도구 (2026-10-15 추가). make_video.py가 import 한다.

1. 개인정보 얼굴 모자이크 — YuNet(MIT) 얼굴 검출 + SFace(Apache-2.0) 얼굴 대조.
   "privacy": {"mode": "small" | "all" | "except", ...}  공개 영상에서 동의 안 한 학생·지나가는 사람 얼굴 가리기.
2. 비슷한 사진 묶기 — idealo/imagededup(Apache-2.0) PHash. --dups 로 확인, "dedup": true 로 자동 선별에서 제거.
3. 사람 오려내기 — danielgatis/rembg(MIT, 모델 u2net_human_seg). 큰 글씨가 사람 뒤로("behind"),
   사람만 튀어나오는 효과("pop_out").
4. 슬로모션 — nihui/rife-ncnn-vulkan(MIT, RIFE v4.6 모델) GPU 프레임 보간. "slowmo": 2 / 4
5. 노래방 자막 — faster-whisper 단어 시각으로 말한 부분부터 노란색으로 칠해짐. "karaoke": true
6. 침묵 잘라내기 — WyattBlue/auto-editor(Unlicense). "trim_silence": true → 말하는 구간만 parts로.
"""
import os, json, glob, shutil, subprocess, functools
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
from smart_edit import ascii_path                      # OpenCV는 한글 경로의 모델을 못 열어서 영문 임시 경로로
SFACE = ascii_path(os.path.join(HERE, "models", "face_recognition_sface_2021dec.onnx"))
_RIFE_DIRS = [os.path.join(SKILL, "tools", "rife"),                     # 스킬 폴더 안에서 실행할 때
              os.path.expanduser("~/.claude/skills/event-highlight-video/tools/rife")]   # scripts를 작업 폴더로 복사해 실행할 때
_RIFE_DIR = next((d for d in _RIFE_DIRS if os.path.exists(os.path.join(d, "rife-ncnn-vulkan.exe"))), _RIFE_DIRS[-1])
RIFE = os.path.join(_RIFE_DIR, "rife-ncnn-vulkan.exe")
RIFE_MODEL = os.path.join(_RIFE_DIR, "rife-v4.6")


def _yunet():
    import smart_edit
    return smart_edit


# ================================================================ 1. 개인정보 모자이크
_rec = None


def _recognizer():
    global _rec
    if _rec is None:
        _rec = cv2.FaceRecognizerSF.create(SFACE, "")
    return _rec


def _yunet_raw(rgb, min_score=0.6):
    """SFace 정렬에 필요한 랜드마크까지 포함한 YuNet 원시 결과(원본 픽셀)."""
    E = _yunet()
    h, w = rgb.shape[:2]
    s = min(1.0, 1280 / max(h, w))
    sw, sh = max(1, int(w * s)), max(1, int(h * s))
    small = cv2.resize(rgb, (sw, sh)) if s < 1 else rgb
    key = (sw, sh, min_score)
    if key not in E._det:
        E._det[key] = cv2.FaceDetectorYN.create(E.YUNET, "", (sw, sh), min_score, 0.3, 5000)
    _, faces = E._det[key].detect(cv2.cvtColor(np.ascontiguousarray(small), cv2.COLOR_RGB2BGR))
    if faces is None:
        return np.zeros((0, 15), np.float32)
    faces = faces.copy()
    faces[:, :14] /= s
    return faces


def _feature(bgr, face_row):
    rec = _recognizer()
    return rec.feature(rec.alignCrop(bgr, face_row))


@functools.lru_cache(maxsize=4)
def keep_features(keep_dir):
    """keep_faces 폴더의 사진마다 가장 큰 얼굴의 특징값(=이 사람은 가리지 않음)."""
    feats = []
    for p in sorted(glob.glob(os.path.join(keep_dir, "*"))):
        img = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        faces = _yunet_raw(rgb, 0.7)
        if len(faces):
            big = faces[np.argmax(faces[:, 2] * faces[:, 3])]
            feats.append(_feature(img, big))
        else:
            print(f"  (keep_faces: 얼굴 없음 {os.path.basename(p)})")
    return tuple(feats)


def _is_kept(bgr, row, feats, thr=0.363):        # SFace 코사인 기준값 0.363(opencv_zoo 권장)
    if not feats:
        return False
    f = _feature(bgr, row)
    rec = _recognizer()
    return max(rec.match(f, k, cv2.FaceRecognizerSF_FR_COSINE) for k in feats) >= thr


def _mosaic(f, x, y, w, h, block=None):
    H, W = f.shape[:2]
    pad_w, pad_h = w * 0.25, h * 0.35                     # 머리카락·귀까지 넉넉히
    x0, y0 = int(max(0, x - pad_w)), int(max(0, y - pad_h))
    x1, y1 = int(min(W, x + w + pad_w)), int(min(H, y + h + pad_h * 0.6))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return
    roi = f[y0:y1, x0:x1]
    b = block or max(6, int((x1 - x0) / 9))
    small = cv2.resize(roi, (max(1, (x1 - x0) // b), max(1, (y1 - y0) // b)), interpolation=cv2.INTER_AREA)
    pix = cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    m = np.zeros(roi.shape[:2], np.uint8)
    cv2.ellipse(m, ((x1 - x0) // 2, (y1 - y0) // 2), ((x1 - x0) // 2, (y1 - y0) // 2), 0, 0, 360, 255, -1)
    m = cv2.GaussianBlur(m, (0, 0), max(1, (x1 - x0) / 40))[..., None] / 255.0
    f[y0:y1, x0:x1] = (roi * (1 - m) + pix * m).astype(np.uint8)


class Privacy:
    """프레임마다 얼굴을 찾아 가린다. 검출이 한두 프레임 놓쳐도 직전 위치를 4프레임 동안 유지해 깜박이지 않게."""

    def __init__(self, cfg):
        self.mode = cfg.get("mode", "small")                # small: 작은(먼) 얼굴만 / all: 전부 / except: keep_faces 사람만 남김
        self.min_face = cfg.get("min_face", 0.12)            # small 모드: 얼굴 높이가 화면의 12% 미만이면 가림
        self.min_check = cfg.get("min_check", 0.03)          # except 모드: 이 크기 이상 얼굴은 등록된 사람인지 대조(더 작으면 그냥 가림)
        self.feats = keep_features(os.path.abspath(cfg.get("keep_dir", "keep_faces"))) if self.mode == "except" else ()
        self.hold, self.cache = [], {}
        if self.mode == "except":
            print("  ⚠ privacy except: 4일치 실측에서 등록한 얼굴(옆얼굴·선글라스·조명 차이)을 자주 못 알아보고 가렸음 → 결과 프레임을 반드시 직접 확인")
        if self.mode == "except" and not self.feats:
            print("  (privacy except: keep_faces 폴더에 얼굴 사진이 없어 모든 얼굴을 가립니다)")

    def boxes(self, f):
        H = f.shape[0]
        rows = _yunet_raw(f, 0.55)
        bgr = None
        out = []
        for r in rows:
            x, y, w, h = (float(v) for v in r[:4])
            if self.mode == "small" and h >= H * self.min_face:
                continue
            if self.mode == "except" and self.feats and h > H * self.min_check:
                bgr = cv2.cvtColor(f, cv2.COLOR_RGB2BGR) if bgr is None else bgr
                if _is_kept(bgr, r, self.feats):
                    continue
            out.append((x, y, w, h))
        return out

    def __call__(self, f):
        cur = self.boxes(f)
        held = []
        for (x, y, w, h, age) in self.hold:                  # 이번에 못 찾은 직전 얼굴은 잠깐 유지
            if age < 4 and not any(abs(x - a) < w * 0.6 and abs(y - b) < h * 0.6 for a, b, _, _ in cur):
                held.append((x, y, w, h, age + 1))
        self.hold = [(x, y, w, h, 0) for x, y, w, h in cur] + held
        if not self.hold:
            return f
        f = f.copy()
        for x, y, w, h, _ in self.hold:
            _mosaic(f, x, y, w, h)
        return f


def blur_faces(frames, idxs):
    """--faces 미리보기의 얼굴 번호(큰 얼굴 순, 0부터)를 프레임마다 다시 찾아 가린다. idxs: [0, 2] 또는 "all"."""
    E = _yunet()
    for f in frames:
        H = f.shape[0]
        faces = [fc for fc in E.detect_faces(f) if fc["h"] > H * 0.06]
        pick = range(len(faces)) if idxs == "all" else [i for i in idxs if i < len(faces)]
        if pick:
            f = f.copy()
            for i in pick:
                fc = faces[i]
                _mosaic(f, fc["x"], fc["y"], fc["w"], fc["h"])
        yield f


# ================================================================ 2. 비슷한 사진
def phash_of(pil_img):
    from imagededup.methods import PHash
    im = pil_img.convert("RGB")
    im.thumbnail((512, 512))
    return PHash(verbose=False).encode_image(image_array=np.asarray(im))


def similar_groups(hashes, threshold=10):
    """{이름: 해시} → 서로 비슷한 사진 묶음 [[이름...], ...] (해밍 거리 threshold 이하, 연결된 것끼리 한 묶음)."""
    from imagededup.methods import PHash
    dup = PHash(verbose=False).find_duplicates(encoding_map=hashes, max_distance_threshold=threshold, num_dist_workers=0)
    seen, groups = set(), []
    for k in hashes:
        if k in seen or not dup.get(k):
            continue
        stack, g = [k], []
        while stack:
            a = stack.pop()
            if a in seen:
                continue
            seen.add(a); g.append(a)
            stack.extend(b for b in dup.get(a, []) if b not in seen)
        if len(g) > 1:
            groups.append(sorted(g))
    return groups


# ================================================================ 3. 사람 오려내기
_rembg_sess = None


def person_mask(rgb, max_side=1024):
    """사람(주인공) 영역 0~1 마스크. rembg u2net_human_seg. 처음 한 번 모델(약 170MB)을 받는다."""
    global _rembg_sess
    from rembg import new_session, remove
    from PIL import Image
    if _rembg_sess is None:
        _rembg_sess = new_session("u2net_human_seg")
    h, w = rgb.shape[:2]
    s = min(1.0, max_side / max(h, w))
    im = Image.fromarray(rgb).resize((max(1, int(w * s)), max(1, int(h * s)))) if s < 1 else Image.fromarray(rgb)
    m = np.asarray(remove(im, session=_rembg_sess, only_mask=True), np.float32) / 255.0
    m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip((m - 0.15) / 0.7, 0, 1)                   # 가장자리 반투명 정리


def pop_out(frames, masks, n, strength=1.0):
    """사람만 튀어나오게: 0.4초에 걸쳐 배경은 어둡고 흐리게, 사람은 흰 테두리를 두르고 4% 커진다."""
    for k, (f, m) in enumerate(zip(frames, masks)):
        p = min(1.0, k / 12) * strength
        if p <= 0:
            yield f
            continue
        H, W = f.shape[:2]
        m = cv2.resize(m, (W, H))
        bg = cv2.GaussianBlur(f, (0, 0), 6 * p)
        bg = (bg.astype(np.float32) * (1 - 0.35 * p)).astype(np.uint8)
        s = 1 + 0.04 * p
        M = cv2.getRotationMatrix2D((W / 2, H * 0.55), 0, s)
        fg = cv2.warpAffine(f, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        mm = cv2.warpAffine(m, M, (W, H))
        ring = cv2.dilate((mm > 0.5).astype(np.uint8), np.ones((15, 15), np.uint8)).astype(np.float32)
        ring = cv2.GaussianBlur(ring, (0, 0), 1.5)[..., None] * p
        mm = mm[..., None]
        out = bg * (1 - ring) + 255 * ring
        out = out * (1 - mm) + fg * mm
        yield out.astype(np.uint8)


# ================================================================ 4. 슬로모션
def slowmo_clip(ff, path, start, src_sec, factor, out, fps=30):
    """원본 [start, start+src_sec]를 factor배 느리게(RIFE GPU 보간). → 30fps mp4 경로. 실패하면 ffmpeg minterpolate."""
    out = os.path.abspath(out)                              # RIFE는 자기 폴더에서 실행하므로 경로는 모두 절대경로로
    import tempfile
    work = tempfile.mkdtemp(prefix="ehv_rife_")              # 작업 폴더가 한글이어도 되게 영문 임시 경로에서 프레임 처리
    os.makedirs(work + "/in"); os.makedirs(work + "/out")
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{src_sec:.3f}", "-i", path,
                    "-vf", f"fps={fps},scale='min(1920,iw)':-2", work + "/in/%08d.png"], check=True)
    n_in = len(os.listdir(work + "/in"))
    ok = False
    if not os.path.exists(RIFE):
        print(f"  (RIFE 없음: {RIFE} → ffmpeg 보간으로 대신)")
    if os.path.exists(RIFE) and n_in >= 2:
        r = subprocess.run([RIFE, "-i", work + "/in", "-o", work + "/out", "-n", str(n_in * factor), "-m", RIFE_MODEL,
                            "-f", "%08d.png"], capture_output=True, text=True, errors="ignore", cwd=os.path.dirname(RIFE))
        ok = r.returncode == 0 and len(os.listdir(work + "/out")) >= n_in * factor * 0.9
        if not ok:
            print("  (RIFE 실패 → ffmpeg 보간으로 대신)", r.stderr[-300:])
    if ok:
        subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", work + "/out/%08d.png",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", out], check=True)
    else:
        subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{src_sec:.3f}", "-i", path, "-an",
                        "-vf", f"setpts={factor}*PTS,minterpolate=fps={fps}:mi_mode=mci", "-c:v", "libx264", "-preset",
                        "veryfast", "-crf", "16", out], check=True)
    shutil.rmtree(work, ignore_errors=True)
    return out, ("rife" if ok else "minterpolate")


# ================================================================ 5. 노래방 자막
def karaoke_steps(a, b, text, words=None):
    """한 문장 [a, b]를 말한 만큼 *노란색*으로 칠한 자막 단계들 [(시작, 끝, 표시문)].
    words([[시작, 끝, 단어], ...])가 문장과 글자가 같으면 단어 시각을, 다르면(사람이 고친 문장) 글자 수 비례로 나눈다."""
    plain = text.replace("*", "")
    toks = plain.split(" ")
    if words and "".join(w[2] for w in words).replace(" ", "") == plain.replace(" ", "") and len(words) == len(toks):
        times = [(float(w[0]), float(w[1])) for w in words]
    else:
        lens = np.array([max(1, len(t)) for t in toks], np.float32)
        edges = a + (b - a) * np.concatenate([[0], np.cumsum(lens) / lens.sum()])
        times = [(edges[i], edges[i + 1]) for i in range(len(toks))]
    steps = []
    for i, (ws, we) in enumerate(times):
        shown = "*" + " ".join(toks[:i + 1]) + "*" + (" " + " ".join(toks[i + 1:]) if i + 1 < len(toks) else "")
        end = times[i + 1][0] if i + 1 < len(times) else b
        steps.append((float(ws if i else a), float(max(end, ws + 0.05)), shown))
    return steps


# ================================================================ 6. 침묵 잘라내기
def _auto_editor():
    exe = shutil.which("auto-editor")
    if exe:
        return exe
    for c in glob.glob(os.path.expanduser("~/AppData/Roaming/Python/Python3*/Scripts/auto-editor.exe")):
        return c
    raise FileNotFoundError("auto-editor가 설치되어 있지 않습니다: pip install auto-editor")


def speech_parts(ff, path, start, end, margin=0.25, min_part=0.8, min_gap=0.6, out_dir=None):
    """[start, end] 구간에서 말소리가 있는 부분만 [(a, b), ...] (원본 영상 기준 초). auto-editor 오디오 분석."""
    import tempfile
    out_dir = out_dir or tempfile.gettempdir()              # 한글 작업 폴더에서도 되게 영문 임시 경로 사용
    seg = os.path.join(out_dir, "_ae_seg.mp4")
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", path,
                    "-c", "copy", seg], check=True)
    tl = os.path.join(out_dir, "_ae_tl.json")
    subprocess.run([_auto_editor(), seg, "--margin", f"{margin}s", "--export", "v1", "-o", tl, "--no-open",
                    "--progress", "none", "-tb", "30"], check=True, capture_output=True)
    chunks = json.load(open(tl, encoding="utf-8"))["chunks"]
    for p in (seg, tl):
        try:
            os.remove(p)
        except OSError:
            pass
    keep = [(start + c[0] / 30, start + c[1] / 30) for c in chunks if abs(c[2] - 1.0) < 1e-6]
    merged = []
    for a, b in keep:
        if merged and a - merged[-1][1] < min_gap:            # 아주 짧은 쉼은 잘라내지 않음(말이 뚝뚝 끊기지 않게)
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return [(round(a, 2), round(b, 2)) for a, b in merged if b - a >= min_part]
