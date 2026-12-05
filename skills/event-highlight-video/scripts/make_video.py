"""행사 사진+영상(zip) → 예능 스타일 하이라이트 영상 (1920x1080, 30fps)

camp/make_camp_video.py를 바탕으로 효과를 강화한 버전.
 - 오프닝: 사진 콜라주가 하나씩 튀어나온 뒤 제목 등장 (+효과음)
 - 챕터 타이틀 카드: 색 띠가 옆에서 밀려 들어오는 Day/활동 카드 (+휙 소리)
 - 예능 자막: 굵은 외곽선 + *강조어* 노란색 + 톡 튀어나오는 애니메이션
 - 스티커: "ㅋㅋㅋ", "대박!" 같은 말풍선이 화면 위쪽에 뿅 (+뿅 소리)
 - 엔딩: 사진 슬라이드 + 올라가는 크레딧 → 마지막 인사
 - 줌은 한 방향 천천히 일정 속도, 0.5초 디졸브 (기존 선호 유지)

설정은 captions.json (없으면 기본값):
  title, subtitle, ending, ending_sub, days, day_topics, src_dir,
  captions: {"파일명": "자막" 또는 {"text": "*강조* 자막", "fx": "ㅋㅋㅋ"}},
  chapters: {"파일명": ["큰 제목", "작은 설명"]}   ← 그 사진/영상 앞에 챕터 카드
  only: {"날짜": [파일명...]}, exclude, card_bg, credits: ["# 제목줄", "내용줄", ...], interviews

사용법:  python make_video.py [--cfg captions.json] [--plan | --faces | --dups | --spots [--grid] | --day YYYY-MM-DD --nomusic | --remix]
"""
import glob, io, json, os, re, struct, subprocess, sys, zipfile, wave
from collections import deque
from datetime import datetime, timedelta
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
import pillow_heif
import imageio_ffmpeg
import gl_trans
import motion_gfx
import smart_edit
import pro_edit
import finish
import lottie_fx
import capcut_export
import race_fx
import scribble_fx

pillow_heif.register_heif_opener()
here = os.path.dirname(os.path.abspath(__file__))
os.chdir(here)
cfg_path = sys.argv[sys.argv.index("--cfg") + 1] if "--cfg" in sys.argv else "captions.json"
CFG = json.load(open(cfg_path, encoding="utf-8")) if os.path.exists(cfg_path) else {}

# ---- 설정 ----
TITLE = CFG.get("title", "우리들의 캠프")
SUBTITLE = CFG.get("subtitle", "함께한 시간을 돌아보며")
ENDING = CFG.get("ending", "함께해서 행복했던 시간")
ENDING_SUB = CFG.get("ending_sub", "여러분의 꿈을 언제나 응원합니다")
DAYS = CFG.get("days", [])
WEEK = "월화수목금토일"
W, H = CFG.get("size", [1920, 1080]); FPS = 30
VERT = H > W          # 세로(9:16) 바로 렌더: 사진·영상을 얼굴 중심으로 잘라 인물이 가운데 오게(2026-11-15)
BOT = int(H * 0.80) if VERT else H   # 세로는 쇼츠 하단 UI를 피해 자막을 조금 위로
PHOTO_SEC, CLIP_SEC, FADE_SEC = 2.0, 3.5, 0.5
DAYCARD_SEC, CHAPTER_SEC = 2.5, 2.5   # 디졸브 0.5초를 빼면 2초 = 한 마디 → 박자 유지
DAY_BUDGET = CFG.get("default_day_budget", 62.0)
MAX_CLIPS, BURST_GAP, ZOOM = 6, 5, 1.10
OUT = CFG.get("out", "highlight_video.mp4")
_UF = os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts/")
# 글자체는 항상 도현체 하나로 고정(2026-11-15 사용자 지시). 다른 글꼴을 쓰려면 cfg "font"로만 바꾼다.
FONT_DH = CFG.get("font", _UF + "BMDOHYEON_ttf.ttf")
if not os.path.exists(FONT_DH):
    FONT_DH = "C:/Windows/Fonts/malgunbd.ttf"
race_fx.setup(FONT_DH)
scribble_fx.setup(FONT_DH)
FONT_B = FONT_R = FONT_HAND = FONT_VAR = FONT_PLACE = FONT_DH
if not os.path.exists(FONT_HAND):
    FONT_HAND = FONT_B
if not os.path.exists(FONT_VAR):
    FONT_VAR = FONT_B
ACCENTS = [(255, 94, 98), (255, 176, 0), (0, 176, 214), (124, 77, 255), (0, 190, 120)]
HILITE = (255, 226, 77)
STICKER_COLORS = [(255, 226, 77), (255, 138, 178), (120, 214, 255), (170, 240, 110), (255, 170, 90)]
SRC = os.path.abspath(os.path.join(here, CFG.get("src_dir", ".")))

CAPTIONS, DAY_TOPICS = CFG.get("captions", {}), CFG.get("day_topics", {})
CHAPTERS, EXCLUDE = CFG.get("chapters", {}), set(CFG.get("exclude", []))
SCHEDULE = CFG.get("schedule", {})
ACTIVITIES = CFG.get("activities", {})   # {활동키: {"title": 챕터 제목, "sub": 설명}}
EMOJI = re.compile("[🀀-🿿☀-➿️]")
FF = imageio_ffmpeg.get_ffmpeg_exe()
IMG_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
VID_EXT = {".mp4", ".mov", ".m4v"}


def caption_for(x):
    c = CAPTIONS.get(x.get("key") or os.path.basename(x["name"]))
    if c is None:
        return None
    return {"text": c} if isinstance(c, str) else c


# ---- 1. 원본 목록 (zip은 풀지 않고 직접 읽음, 폴더 안 낱장 파일도 지원) ----
NAME_TS = re.compile(r"(20\d{6})_(\d{6})")
FOLDER_DAY = re.compile(r"(\d{1,2})월\s*(\d{1,2})일")
_zips = {}


def zf_of(z):
    if z not in _zips:
        _zips[z] = zipfile.ZipFile(os.path.join(SRC, z))
    return _zips[z]


def read_bytes(x):
    if x["zip"]:
        return zf_of(x["zip"]).read(x["name"])
    return open(os.path.join(SRC, x["name"]), "rb").read()


def open_stream(x):
    return zf_of(x["zip"]).open(x["name"]) if x["zip"] else open(os.path.join(SRC, x["name"]), "rb")


def open_image(x):
    return Image.open(io.BytesIO(read_bytes(x)))


def boxes(f, start, end):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        sz, typ = struct.unpack(">I4s", f.read(8)); hdr = 8
        if sz == 1:
            sz = struct.unpack(">Q", f.read(8))[0]; hdr = 16
        elif sz == 0:
            sz = end - pos
        if sz < 8:
            return
        yield typ, pos + hdr, pos + sz
        pos += sz


def mov_info(f, size):
    """MP4/MOV → (생성시각 UTC, 길이초, 화면 가로, 화면 세로)"""
    ct = du = None; w = h = 0
    for typ, a, b in boxes(f, 0, size):
        if typ != b"moov":
            continue
        for t2, a2, b2 in boxes(f, a, b):
            if t2 == b"mvhd":
                f.seek(a2); d = f.read(32)
                if d[0] == 1:
                    c = struct.unpack(">Q", d[4:12])[0]; ts = struct.unpack(">I", d[20:24])[0]
                    dd = struct.unpack(">Q", d[24:32])[0]
                else:
                    c, _, ts, dd = struct.unpack(">IIII", d[4:20])
                ct, du = datetime(1904, 1, 1) + timedelta(seconds=c), dd / max(ts, 1)
            if t2 == b"trak" and not w:
                for t3, a3, b3 in boxes(f, a2, b2):
                    if t3 == b"tkhd":
                        f.seek(a3); d = f.read(b3 - a3)
                        off = 4 + (32 if d[0] == 1 else 20) + 16
                        m = struct.unpack(">9i", d[off:off + 36])
                        ww, hh = [v / 65536 for v in struct.unpack(">II", d[off + 36:off + 44])]
                        if ww > 0 and hh > 0:
                            w, h = (hh, ww) if abs(m[1]) > abs(m[0]) else (ww, hh)
    return ct, du, w, h


def iter_sources():
    for z in sorted(glob.glob(os.path.join(SRC, "*.zip"))):
        z = os.path.basename(z)
        for info in zf_of(z).infolist():
            if not info.is_dir():
                disp = info.filename
                if not info.flag_bits & 0x800:          # 한글 폴더명(CP949)이 깨져 보이는 zip
                    try:
                        disp = disp.encode("cp437").decode("cp949")
                    except Exception:
                        pass
                yield z, info.filename, info.file_size, disp
    for p in glob.glob(os.path.join(SRC, "**", "*"), recursive=True):
        if "_testsrc" not in p and "_ref" not in p and os.path.isfile(p) and os.path.splitext(p)[1].lower() in IMG_EXT | VID_EXT and "_" != os.path.basename(p)[0]:
            yield None, os.path.relpath(p, SRC), os.path.getsize(p), os.path.relpath(p, SRC)


def build_index():
    idx, seen = [], set()
    year = int(DAYS[0][:4]) if DAYS else datetime.now().year
    for z, name, size, disp in iter_sources():
        base = os.path.basename(name)
        ext = os.path.splitext(base)[1].lower()
        if ext not in IMG_EXT | VID_EXT:
            continue
        key = (re.sub(r"\s?\(\d+\)", "", base).lower(), size)
        if key in seen:
            continue
        seen.add(key)
        x = {"zip": z, "name": name, "video": ext in VID_EXT, "size": size, "dur": None, "w": 0, "h": 0}
        t = None
        m = NAME_TS.search(base)
        if m:
            t = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
        try:
            if x["video"]:
                with open_stream(x) as f:
                    ct, x["dur"], x["w"], x["h"] = mov_info(f, size)
                if t is None and ct and ct.year > 2020:
                    t = ct + timedelta(hours=9)
                if not z and CFG.get("video_time_from_file"):   # 아이클라우드에서 받은 영상은 내부 시각이 '내려받은 날'로 바뀌어 있음
                    t = datetime.fromtimestamp(os.path.getmtime(os.path.join(SRC, name)))
            else:
                im = Image.open(io.BytesIO(read_bytes(x)))
                x["w"], x["h"] = im.size
                ex = im.getexif()
                if ex.get(274, 1) in (5, 6, 7, 8):
                    x["w"], x["h"] = x["h"], x["w"]
                if t is None:
                    st = ex.get_ifd(0x8769).get(36867) or ex.get(306)
                    if st:
                        t = datetime.strptime(st.strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
        except Exception as e:
            print("\n skip", name, e)
        if t is None and not z:                    # 메타데이터에 시각이 없으면 파일 날짜(아이클라우드는 촬영일로 맞춰 줌)
            t = datetime.fromtimestamp(os.path.getmtime(os.path.join(SRC, name)))
        fm = FOLDER_DAY.search(disp)
        day = f"{year}-{int(fm.group(1)):02d}-{int(fm.group(2)):02d}" if fm else (t.strftime("%Y-%m-%d") if t else None)
        if DAYS and day not in DAYS:
            continue
        if day is None:
            continue
        if t is None or t.strftime("%Y-%m-%d") != day:
            t = datetime.strptime(day, "%Y-%m-%d") + (timedelta(hours=t.hour, minutes=t.minute) if t else timedelta(hours=12))
        x["t"] = t.isoformat()
        idx.append(x)
        print(f"\r index {len(idx)}", end="", flush=True)
    print()
    return idx


INDEX = os.path.join(SRC, "index.json")
if os.path.exists(INDEX):
    items = json.load(open(INDEX, encoding="utf-8"))
else:
    print("색인 만드는 중 (처음 한 번만)...")
    items = build_index()
    json.dump(items, open(INDEX, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
for x in items:
    x["t"] = datetime.fromisoformat(x["t"])
    x.setdefault("zip", None)
items = [x for x in items if not DAYS or x["t"].strftime("%Y-%m-%d") in DAYS]
items.sort(key=lambda x: x["t"])
if not DAYS:
    DAYS = sorted({x["t"].strftime("%Y-%m-%d") for x in items})
print(f"{len(items)} files ({sum(i['video'] for i in items)} videos), days {DAYS}")
BY_NAME = {os.path.basename(x["name"]): x for x in items}


def slot_of(x):
    hm = x["t"].strftime("%H:%M")
    for start, end, act in SCHEDULE.get(x["t"].strftime("%Y-%m-%d"), []):
        if start <= hm < end:
            return act
    return None


def sharpness(x):
    try:
        im = open_image(x); im.draft("L", (640, 480))
        return cv2.Laplacian(np.asarray(im.convert("L").resize((480, 360))), cv2.CV_64F).var()
    except Exception:
        return -1


def evenly(lst, n):
    if len(lst) <= n:
        return lst
    idx = np.linspace(0, len(lst) - 1, n).round().astype(int)
    return [lst[i] for i in sorted(set(idx))]


def landscape(x):
    return x.get("w", 0) > x.get("h", 0) * 1.2



# ---- 2. 날짜별 선별 ----
# only 목록의 항목: "파일명" 또는 ["세로1", "세로2", "세로3"] (분할 화면)
plan = []
for di, day in enumerate(DAYS):
    only = CFG.get("only", {}).get(day)
    if only:
        seq = []
        for n in only:
            if isinstance(n, list):
                xs = [BY_NAME[m] for m in n if m in BY_NAME]
                if xs:
                    seq.append({"split": xs, "name": xs[0]["name"], "video": False})
            elif n in BY_NAME:
                seq.append(BY_NAME[n])
            elif "#" in n and n.split("#")[0] in BY_NAME:   # 같은 영상의 다른 구간 (파일명#2)
                seq.append(dict(BY_NAME[n.split("#")[0]], key=n))
            else:
                print("  없음:", n)
        print(f"Day {di + 1} {day}: curated {len(seq)}")
        plan.append((di, day, seq)); continue
    dit = [i for i in items if i["t"].strftime("%Y-%m-%d") == day and slot_of(i) != "skip"
           and landscape(i) and os.path.basename(i["name"]) not in EXCLUDE]
    if not dit:
        continue
    clips = evenly([v for v in dit if v["video"] and (v["dur"] is None or v["dur"] >= 1.5)], MAX_CLIPS)
    photos = [p for p in dit if not p["video"]]
    if CFG.get("dedup"):                       # imagededup PHash: 비슷한 사진 묶음에서 가장 선명한 한 장만 남김
        hs = {os.path.basename(p["name"]): pro_edit.phash_of(open_image(p)) for p in photos}
        drop = set()
        for g in pro_edit.similar_groups(hs, CFG.get("dedup_threshold", 10)):
            members = [p for p in photos if os.path.basename(p["name"]) in g]
            best = max(members, key=sharpness)
            drop.update(id(p) for p in members if p is not best)
        if drop:
            print(f"  {day}: 비슷한 사진 {len(drop)}장 제외(dedup)")
        photos = [p for p in photos if id(p) not in drop]
    groups, cur = [], []
    for p in photos:
        if cur and (p["t"] - cur[-1]["t"]).total_seconds() > BURST_GAP:
            groups.append(cur); cur = []
        cur.append(p)
    if cur:
        groups.append(cur)
    budget = CFG.get("day_budget", {}).get(day, DAY_BUDGET)
    groups = evenly(groups, max(0, int((budget - CLIP_SEC * len(clips)) / PHOTO_SEC)))
    picks = [max(g, key=sharpness) if len(g) > 1 else g[0] for g in groups]
    seq = sorted(picks + clips, key=lambda x: x["t"])
    print(f"Day {di + 1} {day}: photos {len(photos)}→{len(picks)}, clips {len(clips)}")
    plan.append((di, day, seq))

if "--plan" in sys.argv:
    json.dump([[day, [os.path.basename(x["name"]) for x in seq]] for di, day, seq in plan],
              open("plan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    sys.exit()
QUICK = "--quick" in sys.argv
if "--day" in sys.argv:                       # 하루치만 빠르게 확인
    d = sys.argv[sys.argv.index("--day") + 1]
    plan = [p for p in plan if p[1] == d]
    OUT = f"_day_{d}.mp4"
if QUICK:
    plan = plan[:1]
    OUT = "_quick.mp4"

BPM = CFG.get("bpm", 120)                   # 120BPM → 한 박 0.5초, 사진 2초 = 한 마디 → 컷이 박자에 딱 맞음
BEAT = 60 / BPM


def on_beat(sec):
    return max(BEAT, round(sec / BEAT) * BEAT)


# ---- 3. 그리기 도구 ----
BW, BH = int(W * ZOOM) + 2, int(H * ZOOM) + 2


def font(sz, bold=True):
    return ImageFont.truetype(FONT_B if bold else FONT_R, sz)


def cover(im, w, h, focus=None):
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    fx, fy = focus or (0.5, 0.5)
    l = int(min(max(fx * im.width - w / 2, 0), im.width - w))
    t = int(min(max(fy * im.height - h / 2, 0), im.height - h))
    return im.crop((l, t, l + w, t + h))


def face_box(rgb):
    """사진·프레임 속 얼굴들 → (중심x, 중심y, 왼쪽, 오른쪽) 화면 비율. 작은 얼굴(지나가는 사람)은 무시. 없으면 None"""
    hh, ww = rgb.shape[:2]
    fs = [q for q in smart_edit.detect_faces(np.ascontiguousarray(rgb), 0.7, 1280) if q["h"] > hh * 0.045]
    if not fs:
        return None
    big = fs[0]["h"]
    fs = [q for q in fs if q["h"] > big * 0.45]           # 주인공급 얼굴만
    x0 = max(0.0, min(q["x"] - q["w"] * 0.15 for q in fs) / ww)     # 얼굴 자체(여유 조금)만 — 창 판단용
    x1 = min(1.0, max(q["x"] + q["w"] * 1.15 for q in fs) / ww)
    ys = [(q["y"] + q["h"] * 0.6) / hh for q in fs]
    b0 = fs[0]
    return ((x0 + x1) / 2, float(np.mean(ys)), max(0.0, x0), min(1.0, x1), (b0["x"] + b0["w"] / 2) / ww, b0["h"] / hh)


def pil_of(x, size=(W, H)):
    im = open_image(x); im.draft("RGB", size)
    return ImageOps.exif_transpose(im).convert("RGB")


def layer_of(im):
    a = np.asarray(im).astype(np.float32)
    return a[..., :3], a[..., 3:] / 255.0


def overlay(f, layer, cx, cy, scale=1.0, alpha=1.0):
    """f(uint8, 쓰기 가능)에 레이어를 (cx, cy) 중심으로 scale 배율로 합성"""
    if alpha <= 0.003 or scale <= 0.02:
        return
    rgb, a = layer
    if abs(scale - 1) > 1e-3:
        sw, sh = max(1, int(rgb.shape[1] * scale)), max(1, int(rgb.shape[0] * scale))
        rgb = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_LINEAR)
        a = cv2.resize(a, (sw, sh), interpolation=cv2.INTER_LINEAR)[..., None]
    h, w = a.shape[:2]
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    fh_, fw_ = f.shape[:2]
    fx0, fy0, fx1, fy1 = max(0, x0), max(0, y0), min(fw_, x0 + w), min(fh_, y0 + h)
    if fx1 <= fx0 or fy1 <= fy0:
        return
    lx, ly = fx0 - x0, fy0 - y0
    aa = a[ly:ly + fy1 - fy0, lx:lx + fx1 - fx0] * alpha
    roi = f[fy0:fy1, fx0:fx1].astype(np.float32)
    f[fy0:fy1, fx0:fx1] = (roi * (1 - aa) + rgb[ly:ly + fy1 - fy0, lx:lx + fx1 - fx0] * aa).astype(np.uint8)


def ease_out(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def back_out(t):
    t = min(max(t, 0.0), 1.0)
    c1 = 1.9; c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


# 자막 스타일: (글자색, 외곽선색, 강조색, 끝에 붙는 장식)
STYLES = {
    "default": ((255, 255, 255), (20, 20, 30), HILITE, ""),
    "cute": ((255, 255, 255), (236, 72, 140), (255, 240, 120), " ♡"),
    "mint": ((255, 255, 255), (0, 128, 140), (255, 230, 80), ""),
    "sky": ((255, 255, 255), (30, 90, 200), (255, 230, 80), ""),
    "yellow": ((255, 226, 77), (70, 35, 10), (255, 255, 255), ""),
}


def rich_runs(text, size=64):
    text = EMOJI.sub("", text).strip()
    f = font(size)
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    if "\n" not in text and d.textlength(text.replace("*", ""), font=f) > W - (260 if not VERT else 140):
        sp = [i for i, ch in enumerate(text) if ch == " "]
        if sp:
            cut = min(sp, key=lambda i: abs(i - len(text) / 2))
            text = text[:cut] + "\n" + text[cut + 1:]
    lines, on = [], False
    for ln in text.split("\n"):
        runs = []
        for k, part in enumerate(ln.split("*")):
            if k:
                on = not on
            if part:
                runs.append((part, on))
        lines.append(runs)
    return lines


def draw_rich(lines, size=64, stroke=8, style="default", width=W):
    color, scol, hcol, _ = STYLES.get(style, STYLES["default"])
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while size > 26 and max(sum(d0.textlength(t, font=font(size)) for t, _ in runs) for runs in lines) + 2 * stroke > width - 80:
        size -= 2; stroke = max(3, int(stroke * 0.97))          # 화면 밖 잘림 방지(2026-11-15)
    f = font(size)
    lh = int(size * 1.3)
    hh = lh * len(lines) + 40
    im = Image.new("RGBA", (width, hh), (0, 0, 0, 0))
    sh = Image.new("RGBA", (width, hh), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sh)
    y = hh / 2 - lh * (len(lines) - 1) / 2
    for runs in lines:
        tw = sum(d0.textlength(t, font=f) for t, _ in runs)
        x = width / 2 - tw / 2
        for t, hi in runs:
            ds.text((x + 4, y + 6), t, font=f, fill=(0, 0, 0, 150), anchor="lm", stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
            if style != "default":            # 색 외곽선 바깥에 흰 테두리를 한 겹 더 (귀여운 스티커 글씨)
                d.text((x, y), t, font=f, fill=(255, 255, 255), anchor="lm", stroke_width=stroke + 5, stroke_fill=(255, 255, 255))
            d.text((x, y), t, font=f, fill=hcol if hi else color, anchor="lm", stroke_width=stroke, stroke_fill=scol)
            x += d0.textlength(t, font=f)
        y += lh
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    return layer_of(Image.alpha_composite(sh, im))


_layer_cache = {}


def styled_layer(text, style, color=None):
    """레퍼런스 스타일 자막.
    vlog: 아래쪽 작은 흰 글씨 + 부드러운 그림자 (감성 필름 브이로그)
    hand: 손글씨 흰 글씨 + 얇은 테두리 (귀여운 브이로그)
    variety: 굵고 큰 색 글씨 + 흰 테두리 + 그림자 (예능), *강조*는 노랑"""
    text = EMOJI.sub("", text).strip()
    if style == "vlog":
        fnt, size, fill, stroke, sfill = FONT_R, 56 if VERT else 48, (255, 255, 255), 0, None
    elif style == "hand":
        fnt, size, fill, stroke, sfill = FONT_HAND, 78, (255, 255, 255), 3, (70, 70, 80)
    else:
        fnt, size, fill, stroke, sfill = FONT_VAR, 92, tuple(color or (235, 45, 60)), 11, (255, 255, 255)
    f = ImageFont.truetype(fnt, size)
    while size > 30 and max(f.getlength(ln.replace("*", "")) for ln in text.split("\n")) + 2 * stroke > W - 80:
        size -= 2; f = ImageFont.truetype(fnt, size)
    lines, on = [], False
    for ln in text.split("\n"):
        runs = []
        for k, part in enumerate(ln.split("*")):
            if k:
                on = not on
            if part:
                runs.append((part, on))
        lines.append(runs)
    lh = int(size * 1.3)
    hh = lh * len(lines) + 50
    im = Image.new("RGBA", (W, hh), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, hh), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sh)
    y = hh / 2 - lh * (len(lines) - 1) / 2
    for runs in lines:
        tw = sum(f.getlength(t) for t, _ in runs)
        x = W / 2 - tw / 2
        for t, hi in runs:
            ds.text((x + 3, y + 5), t, font=f, fill=(0, 0, 0, 170), anchor="lm", stroke_width=stroke + 2, stroke_fill=(0, 0, 0, 170))
            col = (HILITE if style != "variety" else (255, 214, 0)) if hi else fill
            if style == "variety":
                d.text((x, y), t, font=f, fill=(40, 20, 30), anchor="lm", stroke_width=stroke + 5, stroke_fill=(40, 20, 30))
            d.text((x, y), t, font=f, fill=col, anchor="lm", stroke_width=stroke, stroke_fill=sfill)
            x += f.getlength(t)
        y += lh
    sh = sh.filter(ImageFilter.GaussianBlur(5 if style == "vlog" else 6))
    return layer_of(Image.alpha_composite(sh, im))


def caption_layer(text, style="default", color=None):
    if style in ("vlog", "hand", "variety"):
        k = ("sty", text, style, tuple(color or ()))
        if k not in _layer_cache:
            _layer_cache[k] = styled_layer(text, style, color)
        return _layer_cache[k]
    k = ("cap", text, style)
    if k not in _layer_cache:
        deco = STYLES.get(style, STYLES["default"])[3]
        _layer_cache[k] = draw_rich(rich_runs(text + deco), style=style)
    return _layer_cache[k]


def sticker_layer(text, idx):
    k = ("stk", text, idx % 5)
    if k not in _layer_cache:
        f = font(84)
        tw = f.getlength(text)
        pw, ph = int(tw + 90), 150
        im = Image.new("RGBA", (pw + 40, ph + 70), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        col = STICKER_COLORS[idx % len(STICKER_COLORS)]
        d.rounded_rectangle((26, 26, 26 + pw, 26 + ph), 60, fill=(0, 0, 0, 90))
        d.rounded_rectangle((16, 14, 16 + pw, 14 + ph), 60, fill=col + (255,), outline=(255, 255, 255, 255), width=9)
        tx = 16 + pw * (0.30 if idx % 2 else 0.70)
        d.polygon([(tx - 26, 14 + ph - 4), (tx + 26, 14 + ph - 4), (tx + (18 if idx % 2 else -18), 14 + ph + 48)],
                  fill=col + (255,))
        d.text((16 + pw / 2, 14 + ph / 2 + 2), text, font=f, fill=(35, 30, 40), anchor="mm",
               stroke_width=3, stroke_fill=(255, 255, 255))
        im = im.rotate(7 if idx % 2 else -7, resample=Image.BICUBIC, expand=True)
        _layer_cache[k] = layer_of(im)
    return _layer_cache[k]


def label_layer(text, idx):
    """왼쪽 위 붓터치 이름표 (장소·인물 소개): 거친 가장자리 색 띠 + 흰 글씨 + 작은 화살표"""
    k = ("lab", text, idx % 4)
    if k not in _layer_cache:
        cols = [(0, 190, 220), (255, 90, 150), (130, 90, 255), (255, 160, 0)]
        col = cols[idx % 4]
        f = font(58)
        tw = int(f.getlength(text))
        w, h = tw + 120, 130
        im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        rng = np.random.default_rng(len(text) + idx)
        top = [(20 + x, 34 + rng.uniform(-9, 9)) for x in np.linspace(0, w, 14)]
        bot = [(20 + x, 34 + 92 + rng.uniform(-9, 9)) for x in np.linspace(w, 0, 14)]
        d.polygon(top + [(20 + w + 16, 80)] + bot + [(4, 80)], fill=col + (255,))
        d.text((20 + w / 2, 80), text, font=f, fill="white", anchor="mm", stroke_width=4,
               stroke_fill=tuple(int(c * 0.5) for c in col))
        im = im.rotate(3, resample=Image.BICUBIC, expand=True)
        _layer_cache[k] = layer_of(im)
    return _layer_cache[k]


def big_layer(text, idx):
    """화면 가운데 '물감 팡!' 큰 글씨 (예: 출발!!!)"""
    k = ("big", text)
    if k not in _layer_cache:
        f = font(170)
        tw = int(f.getlength(text))
        w, h = tw + 360, 420
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        rng = np.random.default_rng(idx + 7)
        for c in [(255, 90, 150), (0, 200, 230), (255, 210, 0), (150, 90, 255)]:
            for _ in range(5):                 # 물감 튄 자국
                cx, cy = rng.uniform(80, w - 80), rng.uniform(70, h - 70)
                r = rng.uniform(22, 60)
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c + (235,))
                for _ in range(3):
                    a = rng.uniform(0, 6.28); dd = r + rng.uniform(15, 50); rr = rng.uniform(5, 13)
                    d.ellipse((cx + np.cos(a) * dd - rr, cy + np.sin(a) * dd - rr,
                               cx + np.cos(a) * dd + rr, cy + np.sin(a) * dd + rr), fill=c + (235,))
        d.text((w / 2, h / 2), text, font=f, fill="white", anchor="mm", stroke_width=12, stroke_fill=(25, 20, 40))
        _layer_cache[k] = layer_of(im.rotate(-4, resample=Image.BICUBIC, expand=True))
    return _layer_cache[k]


def place_layer(name, sub):
    """장소 이름 카드: 분홍 영문 굵은 글씨 + 작은 흰 설명 한 줄 (감성 브이로그의 가게 소개)"""
    k = ("place", name, sub)
    if k not in _layer_cache:
        f1 = ImageFont.truetype(FONT_PLACE, 84)
        f2 = ImageFont.truetype(FONT_R, 34)
        w = int(max(f1.getlength(name), f2.getlength(sub or "")) + 60)
        im = Image.new("RGBA", (w, 190), (0, 0, 0, 0))
        sh = Image.new("RGBA", (w, 190), (0, 0, 0, 0))
        for dd, col in ((ImageDraw.Draw(sh), (0, 0, 0, 160)), (ImageDraw.Draw(im), None)):
            off = 3 if col else 0
            dd.text((20 + off, 70 + off), name, font=f1, fill=col or (255, 128, 178), anchor="lm",
                    stroke_width=2, stroke_fill=col or (255, 255, 255))
            if sub:
                dd.text((24 + off, 150 + off), sub, font=f2, fill=col or (255, 255, 255), anchor="lm")
        _layer_cache[k] = layer_of(Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)), im))
    return _layer_cache[k]


def doodle_layer(kind, size=180):
    """손그림 느낌 낙서 스티커 (진한 테두리 + 파스텔 색): plane palm sun heart sparkle star cloud arrow ring wave"""
    k = ("doo", kind, size)
    if k in _layer_cache:
        return _layer_cache[k]
    S = 400
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    O, WH = (60, 50, 70, 255), (255, 255, 255, 255)
    pink, sky, yel, grn, org = (255, 140, 180, 255), (120, 200, 255, 255), (255, 220, 90, 255), (120, 210, 120, 255), (255, 160, 90, 255)

    def poly(pts, fill, w=12):
        d.polygon([tuple(map(float, q)) for q in pts], fill=fill, outline=O, width=w)
    if kind == "plane":
        poly([(60, 210), (300, 170), (350, 190), (300, 215), (60, 230)], WH)
        poly([(170, 195), (230, 90), (260, 95), (225, 200)], pink)
        poly([(180, 222), (240, 320), (270, 315), (235, 215)], pink)
        poly([(70, 212), (60, 150), (90, 155), (110, 208)], sky)
    elif kind == "palm":
        d.ellipse((60, 290, 340, 370), fill=yel, outline=O, width=12)
        d.line([(200, 320), (185, 190), (200, 120)], fill=(150, 100, 60, 255), width=26)
        for a0 in (-170, -130, -90, -50, -10):              # 야자 잎: 가운데서 뻗어 나가 끝이 아래로 처지는 잎 5장
            a = np.deg2rad(a0)
            mid = (200 + 90 * np.cos(a), 120 + 70 * np.sin(a) - 15)
            tip = (200 + 175 * np.cos(a), 120 + 90 * np.sin(a) + 55)
            nx, ny = -np.sin(a) * 26, np.cos(a) * 26
            poly([(200, 120), (mid[0] + nx, mid[1] + ny), tip, (mid[0] - nx, mid[1] - ny)], grn, 10)
        d.ellipse((180, 100, 220, 140), fill=(150, 100, 60, 255), outline=O, width=8)
    elif kind == "sun":
        for q in range(12):
            a = q * np.pi / 6
            d.line([(200 + 110 * np.cos(a), 200 + 110 * np.sin(a)), (200 + 170 * np.cos(a), 200 + 170 * np.sin(a))], fill=org, width=22)
        d.ellipse((100, 100, 300, 300), fill=yel, outline=O, width=12)
        d.arc((150, 180, 250, 260), 20, 160, fill=O, width=10)
        d.ellipse((150, 160, 170, 180), fill=O)
        d.ellipse((230, 160, 250, 180), fill=O)
    elif kind == "heart":
        pts = [(200 + 150 * np.sin(t) ** 3, 190 - (120 * np.cos(t) - 48 * np.cos(2 * t) - 20 * np.cos(3 * t) - 10 * np.cos(4 * t)))
               for t in np.linspace(0, 2 * np.pi, 80)]
        poly(pts, pink)
    elif kind in ("sparkle", "star"):
        n = 4 if kind == "sparkle" else 5
        pts = []
        for q in range(n * 2):
            r = 170 if q % 2 == 0 else (45 if kind == "sparkle" else 75)
            a = q * np.pi / n - np.pi / 2
            pts.append((200 + r * np.cos(a), 200 + r * np.sin(a)))
        poly(pts, yel)
    elif kind == "cloud":
        for bx, by, r in ((140, 230, 80), (220, 190, 100), (300, 235, 70)):
            d.ellipse((bx - r, by - r, bx + r, by + r), fill=WH, outline=O, width=12)
        d.rectangle((90, 232, 335, 298), fill=WH)
        d.line([(75, 304), (345, 304)], fill=O, width=12)
    elif kind == "arrow":
        d.line([(60, 330), (180, 230), (300, 130)], fill=pink, width=26, joint="curve")
        poly([(335, 95), (250, 115), (315, 180)], pink)
    elif kind == "ring":
        d.ellipse((50, 90, 350, 330), fill=pink, outline=O, width=12)
        d.ellipse((140, 160, 260, 260), fill=(0, 0, 0, 0), outline=O, width=12)
        for a0 in (20, 110, 200, 290):
            a = np.deg2rad(a0)
            d.line([(200 + 112 * np.cos(a), 210 + 92 * np.sin(a)), (200 + 138 * np.cos(a), 210 + 110 * np.sin(a))], fill=WH, width=26)
    elif kind == "wave":
        for q, col in enumerate((sky, (80, 170, 240, 255))):
            pts = [(40 + x, 200 + q * 60 + 30 * np.sin(x / 40)) for x in range(0, 330, 10)]
            d.line(pts, fill=col, width=30)
    im = im.resize((size, size), Image.LANCZOS)
    _layer_cache[k] = layer_of(im)
    return _layer_cache[k]


def laugh_layer():
    """예능식 'ㅋㅋㅋ' 줄 (화면 가로로 흐름)"""
    k = ("laugh",)
    if k not in _layer_cache:
        f = ImageFont.truetype(FONT_VAR, 70)
        im = Image.new("RGBA", (W * 2, 110), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((0, 55), "ㅋㅋㅋㅋㅋㅋㅋㅋ   " * 8, font=f, fill=(255, 255, 255, 235), anchor="lm",
                                stroke_width=4, stroke_fill=(60, 60, 60, 200))
        _layer_cache[k] = layer_of(im)
    return _layer_cache[k]


# ---- 필름 색감 (감성 브이로그): 따뜻하게, 검은색 살짝 들뜨게, 채도 조금 낮게, 가장자리 어둡게
_lut = None
_vig = None


def film_grade(f):
    global _lut, _vig
    if _lut is None:
        x = np.arange(256, dtype=np.float32)
        base = 14 + x * (238 - 14) / 255 + 10 * np.sin(np.pi * x / 255)
        _lut = [np.clip(base * m + a, 0, 255).astype(np.uint8) for m, a in ((1.03, 4), (1.0, 2), (0.93, -2))]
        yy, xx = np.mgrid[0:H, 0:W]
        r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        _vig = (1 - 0.22 * np.clip(r - 0.55, 0, 1) ** 1.5)[..., None].astype(np.float32)
    g = cv2.merge([cv2.LUT(np.ascontiguousarray(f[..., c]), _lut[c]) for c in range(3)])
    gray = cv2.cvtColor(g, cv2.COLOR_RGB2GRAY)[..., None].astype(np.float32)
    g = (g.astype(np.float32) * 0.88 + gray * 0.12) * _vig
    return g.astype(np.uint8)


def load_photo(x, framed=False):
    im = open_image(x); im.draft("RGB", (BW, BH))
    im = ImageOps.exif_transpose(im).convert("RGB")
    portrait = im.width / im.height < 1.2
    focus = None
    if not VERT and not framed and os.path.basename(x.get("name", "")) in CFG.get("h_full", []):
        framed = "wide"                                    # 가로: 다리·발이 잘리는 단체사진은 사진 전체를 액자로
    _vv = CFG.get("vert_focus", {}).get(os.path.basename(x.get("name", ""))) if VERT and not framed else None
    if isinstance(_vv, list) and _vv[1] and BW / (_vv[1] * im.width / im.height) < BH * 0.97:   # 사진도 넓게 잡기(창보다 넓을 때만): 가로 z만큼 폭에 맞추고 위아래 흐린 배경
        fx, z = float(_vv[0]), float(_vv[1])
        x0 = int(min(max(fx - z / 2, 0.0), 1.0 - z) * im.width)
        fg = im.crop((x0, 0, x0 + int(z * im.width), im.height))
        fg = fg.resize((BW, round(BW * fg.height / fg.width)), Image.LANCZOS)
        bg = cover(im.resize((max(1, im.width // 4), max(1, im.height // 4))), BW, BH).filter(ImageFilter.GaussianBlur(25))
        bg = Image.blend(bg, Image.new("RGB", bg.size), 0.12)
        bg.paste(fg, ((BW - fg.width) // 2, (BH - fg.height) // 2 - int(BH * 0.04)))
        return np.asarray(bg), True
    if isinstance(_vv, list):
        _vv = _vv[0]
    if VERT and not framed:
        small = np.asarray(im.resize((1280, max(1, round(1280 * im.height / im.width)))))
        fb = face_box(small)
        win = (BW / BH) / (im.width / im.height)           # 세로 창이 사진 가로에서 차지하는 비율
        if portrait or win >= 0.95:
            return np.asarray(cover(im, BW, BH, (fb[0] if fb else 0.5, fb[1] if fb else 0.45))), True
        if fb is None or fb[3] - fb[2] <= win * 0.92:      # 얼굴들이 창 안에 들어가면 얼굴 중심으로 자름
            return np.asarray(cover(im, BW, BH, (fb[0] if fb else 0.5, 0.5))), True
        if CFG.get("vert_force_crop"):                     # 세로 전체 화면: 단체사진도 얼굴 무리 중심으로 꽉 채움
            fx = CFG.get("vert_focus", {}).get(os.path.basename(x.get("name", "")), (fb[2] + fb[3]) / 2)
            if not isinstance(fx, list):
                return np.asarray(cover(im, BW, BH, (fx, 0.5))), True
        framed = "wide"                                    # 단체사진처럼 넓게 퍼져 있으면 잘리지 않게 전체를 보여 줌
    elif not portrait and not framed:
        fb = face_box(np.asarray(im.resize((960, max(1, round(960 * im.height / im.width))))))
        focus = (0.5, min(0.62, max(0.38, fb[1]))) if fb else None    # 가로: 머리가 잘리지 않게 위아래만 얼굴 쪽으로
    if portrait or framed:                  # 흐린 배경 위에 흰 테두리 액자
        bg = cover(im.resize((max(1, im.width // 4), max(1, im.height // 4))), BW, BH).filter(ImageFilter.GaussianBlur(25))
        bg = Image.blend(bg, Image.new("RGB", bg.size), 0.3)
        s = min(BH * 0.80 / im.height, BW * (0.97 if framed == "wide" else 0.80) / im.width)
        fg = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        b = 16
        card = Image.new("RGBA", (fg.width + 2 * b, fg.height + 2 * b), (255, 255, 255, 255))
        card.paste(fg, (b, b))
        card = card.rotate(-2.5 if framed is True else 0, resample=Image.BICUBIC, expand=True)
        shadow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
        px, py = (BW - card.width) // 2, (BH - card.height) // 2
        shadow.paste(Image.new("RGBA", card.size, (0, 0, 0, 130)), (px + 14, py + 18), card)
        bg = Image.alpha_composite(bg.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(10)))
        bg.alpha_composite(card, (px, py))
        return np.asarray(bg.convert("RGB")), True
    return np.asarray(cover(im, BW, BH, focus)), False


Z1 = 1.06
MOTIONS = [((0, 0), (0, 0)), ((-0.5, 0), (0.3, 0)), ((0, 0.3), (0, -0.2)), ((0.5, 0), (-0.3, 0))]


def zoom_M(k, n, c0=(0, 0), c1=(0, 0), z1=Z1, bw=BW, bh=BH):
    t = k / max(n - 1, 1)
    z = 1.0 + (z1 - 1.0) * t
    cx, cy = c0[0] + (c1[0] - c0[0]) * t, c0[1] + (c1[1] - c0[1]) * t
    scale = z * W / bw
    ww, wh = W / scale, H / scale
    mx, my = (bw - ww) / 2, (bh - wh) / 2
    x0, y0 = mx + cx * mx, my + cy * my
    return np.float32([[scale, 0, -x0 * scale], [0, scale, -y0 * scale]])


def lbox_dy(cy):
    """레터박스: 얼굴 높이(cy, 화면 비율)가 보이는 띠 가운데 오도록 화면을 위아래로 옮길 양(검은 띠 안에서만 움직임)"""
    if not LBOX or cy is None:
        return 0
    return int(np.clip((0.47 - cy) * H, -LBOX, LBOX))


def shift_y(f, dy):
    if not dy:
        return f
    out = np.zeros_like(f)
    if dy > 0:
        out[dy:] = f[:H - dy]
    else:
        out[:H + dy] = f[-dy:]
    return out


def photo_frames(img, idx, n, portrait):
    c0, c1 = ((0, 0), (0, 0)) if portrait else MOTIONS[idx % len(MOTIONS)]
    dy = 0
    if LBOX and img.ndim == 3 and float(img.std()) > 1:
        fb = face_box(img)
        if fb:
            c0 = c1 = (0, 0)                     # 얼굴이 있으면 옆으로 흘러가지 않고 가운데로 줌인
            dy = lbox_dy(fb[1])
    for k in range(n):
        yield shift_y(cv2.warpAffine(img, zoom_M(k, n, c0, c1), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT), dy)


def split_frames(xs, n):
    """세로 사진 2~3장을 나란히: 한 장씩 위/아래에서 착착 들어옴"""
    m = len(xs)
    gap = 14
    pw = (W - gap * (m + 1)) // m
    panels = [np.asarray(cover(pil_of(x, (pw * 2, H * 2)), int(pw * 1.06), int(H * 1.06))) for x in xs]
    bg = np.full((H, W, 3), 255, np.uint8)
    for k in range(n):
        f = bg.copy()
        for j, p in enumerate(panels):
            s = k - j * 5
            if s < 0:
                continue
            if s == 0:
                SFX.append((now(k), "tick"))
            z = 1.0 + 0.05 * k / n                     # 패널마다 천천히 줌인
            ph, pw2 = p.shape[:2]
            cw, chh = int(pw2 / 1.06 / z * 1.0), int(ph / 1.06 / z)
            cx0, cy0 = (pw2 - cw) // 2, (ph - chh) // 2
            crop = cv2.resize(np.ascontiguousarray(p[cy0:cy0 + chh, cx0:cx0 + cw]), (pw, H - 2 * gap))
            dy = int((1 - ease_out(s / 10)) * H * (1 if j % 2 == 0 else -1))
            x0 = gap + j * (pw + gap)
            y0 = gap + dy
            ys, ye = max(0, y0), min(H, y0 + H - 2 * gap)
            if ye > ys:
                f[ys:ye, x0:x0 + pw] = crop[ys - y0:ye - y0]
        yield f


def slow_zoom(img, k, n, z1=1.05):
    s = 1 + (z1 - 1) * k / max(n - 1, 1)
    M = np.float32([[s, 0, W / 2 * (1 - s)], [0, s, H / 2 * (1 - s)]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def dark_blur(im, amount=0.5, blur=16):
    im = cover(im, W, H).filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(Image.blend(im, Image.new("RGB", (W, H)), amount))


# ---- 4. 영상 클립 ----
def vid_duration(p):
    err = subprocess.run([FF, "-i", p], capture_output=True, text=True, errors="ignore").stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0


CUR_CLIP = [None]


def prepare_clip(x):
    CUR_CLIP[0] = os.path.basename(x["name"])          # 임시 사본 이름(_clip.mp4) 대신 원본 이름으로 장면 설정(vert_focus)을 찾게
    tmpv = "_clip" + os.path.splitext(x["name"])[1].lower()
    with open_stream(x) as src, open(tmpv, "wb") as dst:
        while chunk := src.read(1 << 22):
            dst.write(chunk)
    return tmpv, vid_duration(tmpv)


def clip_focus(path, start, sec):
    """세로 렌더용: 영상 구간 3곳에서 얼굴을 찾아 자를 방법을 정함 → ("crop", x비율) / ("square", x비율) / ("fit", 0.5)"""
    _bn = os.path.basename(path)
    _vk = f"{CUR_CLIP[0] if _bn.startswith('_') and CUR_CLIP[0] else _bn}@{start:g}"            # 장면별 가로 중심 직접 지정(cfg "vert_focus": {"파일@시작초": 0.4})
    if _vk in CFG.get("vert_focus", {}):
        _vv = CFG["vert_focus"][_vk]
        if isinstance(_vv, list):                           # [가로 중심, 보이는 폭]: 폭이 창보다 넓으면 넓게 잡기
            return ("wide", (float(_vv[0]), float(_vv[1]))) if _vv[1] and _vv[1] > (W / H) / (16 / 9) + 0.01 else ("crop", float(_vv[0]))   # 창보다 넓을 때만
        return ("crop", float(_vv))
    boxes = []
    cap = cv2.VideoCapture(path)
    for t in (start + 0.2, start + sec / 2, start + max(0.2, sec - 0.3)):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, bgr = cap.read()
        if ok:
            fb = face_box(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            if fb:
                boxes.append(fb)
    cap.release()
    win = (W / H) / (16 / 9)                                # 9:16 창 = 가로 영상의 약 32%
    if not boxes:
        return ("square", 0.5)                              # 풍경: 가운데 정사각형 + 위아래 흐린 배경
    x0, x1 = min(b[2] for b in boxes), max(b[3] for b in boxes)
    if x1 - x0 <= win * 0.9:
        return ("crop", (x0 + x1) / 2)
    big = max(boxes, key=lambda b: b[5])
    if big[5] > 0.22:                                       # 얼굴 클로즈업: 가장 큰 얼굴을 가운데로
        return ("crop", float(np.mean([b[4] for b in boxes if b[5] > 0.15])))
    if x1 - x0 <= 0.56 * 0.92:
        return ("square", (x0 + x1) / 2)
    return ("fit", (x0 + x1) / 2)                           # fit 화면은 중심을 안 쓰지만 vert_force_crop일 때 자를 중심


FIT_ZOOM = [1.0]


def clip_frames(path, start, n):
    vf = None
    _cv = cv2.VideoCapture(path); _sw, _sh = _cv.get(3), _cv.get(4); _cv.release()
    if VERT and _sh > _sw:                       # 세로로 찍은 영상: 그대로 꽉 채움(가로 가정 비율로 늘리지 않게)
        vf = f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},format=rgb24[out]"
    elif VERT:
        mode, fx = clip_focus(path, start, n / FPS)
        if CFG.get("vert_force_crop") and mode != "wide":  # 세로 전체 화면: 흐린 배경(square/fit) 없이 항상 꽉 채워 자름
            mode = "crop"
        if mode == "wide":                                  # 사람이 넓게 퍼진 장면: 원본 가로 z만큼을 폭에 맞춰 크게, 위아래는 같은 장면 흐린 배경
            fx, z = fx
            x0 = min(max(fx - z / 2, 0.0), 1.0 - z)
            vf = (f"[0:v]fps={FPS},split[a][b];"
                  f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.12[bg];"
                  f"[b]crop=iw*{z:.4f}:ih:iw*{x0:.4f}:0,scale={W}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2-{int(H * 0.04)},format=rgb24[out]")
            mode = "done"
        sq = W                                              # 정사각형 한 변
        if mode == "done":
            pass
        elif mode == "crop":
            iw = int(round(H * 16 / 9 / 2)) * 2
            vf = f"[0:v]fps={FPS},scale={iw}:{H},crop={W}:{H}:{int(min(max(iw * fx - W / 2, 0), iw - W))}:0,format=rgb24[out]"
        else:
            hh = int(round(sq * float(CFG.get("vert_window", 1.0)) / 2)) * 2   # 가운데 창 높이(1.0=정사각형, 1.25=4:5로 더 크게)
            iw2 = int(round(hh * 16 / 9 / 2)) * 2
            fg = (f"scale={iw2}:{hh},crop={sq}:{hh}:{int(min(max(iw2 * fx - sq / 2, 0), iw2 - sq))}:0" if mode == "square"
                  else (f"scale={int(W * FIT_ZOOM[0] / 2) * 2}:-2,crop={W}:ih" if FIT_ZOOM[0] > 1.001 else f"scale={W}:-2"))   # 넓은 단체 장면도 조금 크게(fit_zoom)
            vf = (f"[0:v]fps={FPS},split[a][b];"
                  f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.12[bg];"
                  f"[b]{fg}[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2-{int(H * 0.04)},format=rgb24[out]")
    dy = 0
    if LBOX:                                     # 레터박스: 얼굴이 띠 가운데 오게 위아래로 옮김
        ys = []
        cap = cv2.VideoCapture(path)
        for t in (start + 0.2, start + n / FPS / 2, start + max(0.2, n / FPS - 0.3)):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, bgr = cap.read()
            if ok:
                fb = face_box(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                if fb:
                    ys.append(fb[1])
        cap.release()
        dy = lbox_dy(float(np.mean(ys)) if ys else None)
    for f in _clip_frames(path, start, n, vf):
        yield shift_y(f, dy)


def _clip_frames(path, start, n, vf=None):
    vf = vf or (f"[0:v]fps={FPS},split[a][b];"
          f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.08[bg];"
          f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=rgb24[out]")
    p = subprocess.Popen([FF, "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{n / FPS + 0.3:.2f}",
                          "-i", path, "-filter_complex", vf, "-map", "[out]", "-an",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    last, cnt = None, 0
    while cnt < n:
        buf = p.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        last = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        cnt += 1
        yield last
    p.stdout.close(); p.wait()
    while cnt < n and last is not None:
        cnt += 1
        yield last


def rec_layer():
    """캠코더 화면 느낌: 네 귀퉁이 괄호 + REC + 배터리"""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m, L, t = 50, 90, 7
    for sx, sy in [(0, 0), (1, 0), (0, 1), (1, 1)]:
        x = W - m if sx else m; y = H - m if sy else m
        dx = -L if sx else L; dy = -L if sy else L
        for col, wd in [((0, 0, 0, 90), t + 4), ((255, 255, 255, 235), t)]:
            d.line([(x, y + dy), (x, y), (x + dx, y)], fill=col, width=wd)
    d.text((m + 80, m + 40), "REC", font=font(44), fill=(255, 255, 255, 240), anchor="lm", stroke_width=2, stroke_fill=(0, 0, 0, 120))
    bx, by = W - m - 170, m + 22
    d.rounded_rectangle((bx, by, bx + 90, by + 40), 6, outline=(255, 255, 255, 235), width=4)
    d.rectangle((bx + 92, by + 12, bx + 99, by + 28), fill=(255, 255, 255, 235))
    for q in range(3):
        d.rectangle((bx + 9 + q * 27, by + 9, bx + 30 + q * 27, by + 31), fill=(255, 255, 255, 235))
    return layer_of(im)


REC = rec_layer()


def with_rec(frames):
    for k, f in enumerate(frames):
        f = f.copy()
        overlay(f, REC, W / 2, H / 2)
        if (k // 15) % 2 == 0:
            cv2.circle(f, (50 + 48, 50 + 40), 17, (235, 30, 40), -1, cv2.LINE_AA)
        yield f


SR = 44100
os.makedirs("_aud", exist_ok=True)
CLIP_AUDIO, SFX = [], []


def extract_audio(path, start, sec, out):
    r = subprocess.run([FF, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{sec:.2f}", "-i", path,
                        "-vn", "-ac", "2", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.int16).astype(np.float32).reshape(-1, 2) / 32768 if r.stdout else None
    if a is not None and len(a) > SR * 0.5:
        np.save(out, a)
        return out
    return None


# ---- 5. 출력 파이프 + 자막/스티커/효과 타임라인 ----
tmp = "_silent.mp4"
proc = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                         "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
nf = int(FADE_SEC * FPS)
tail = deque()
nwritten = 0
CAP_TL = []      # (시작, 끝, 문장, 튀어나오기, 스타일)
HUD_TL = []      # (시작, 끝, info) 레이스 중계 HUD(race_fx)
FX_TL = []       # (시작, 끝, 종류, 값, 번호)
CAP_Y = BOT - 118
POP = 8
BURN_CAPS = CFG.get("burn_captions", True) and "--nosubs" not in sys.argv   # 끄면 자막은 .srt로만(캡컷에서 직접 얹음)
_mo = next((a for a in sys.argv if a.startswith("--export-motion")), None) or (CFG.get("export_motion") and "--export-motion")
MOTION = (capcut_export.MotionExporter(FF, os.path.splitext(OUT)[0] + "_모션", W, H, FPS, CFG.get("motion_format", "mov"))
          if _mo and "--remix" not in sys.argv else None)
MOTION_CAPS = bool(_mo) and (_mo.endswith("=all") or CFG.get("export_motion") == "all")   # 자막도 스타일 그대로 투명 클립으로


def now(k):
    return (nwritten if k < nf else nwritten + len(tail)) / FPS


def spotlight(f, k, spec):
    """원형 돋보기: 얼굴 전체(+여유)를 1.4배로 키워 동그랗게 + 만화 효과선. 원이 화면 밖으로 나가지 않게 안쪽으로 밀어 줌"""
    x, y, r = spec["xyr"]
    z = 1.0 + (Z1 - 1.0) * (spec["off"] + k) / max(spec["n"] - 1, 1)   # 사진 줌인에 맞춰 얼굴 위치를 따라감
    fx, fy = W / 2 + (x - 0.5) * W * z, H / 2 + (y - 0.5) * H * z
    src = r * H * z * 1.15                        # 얼굴 반지름 + 여유 → 이 영역이 통째로 원 안에 들어감
    R = max(src * 1.12, min(src * 1.4, H * 0.32))   # 큰 얼굴은 덜 키워서 원이 화면을 너무 덮지 않게
    s = back_out(k / 8)
    Rs = max(4, int(R * s))
    m = 30
    cx = int(min(max(fx, Rs + m), W - Rs - m))
    cy = int(min(max(fy, Rs + m), H - Rs - m))
    sr = max(2, int(src * s))
    x0, y0, x1, y1 = int(fx - sr), int(fy - sr), int(fx + sr), int(fy + sr)
    pad = cv2.copyMakeBorder(f, sr, sr, sr, sr, cv2.BORDER_REFLECT)          # 가장자리 얼굴도 잘리지 않게
    crop = pad[y0 + sr:y1 + sr, x0 + sr:x1 + sr]
    if crop.shape[0] < 4 or crop.shape[1] < 4:
        return
    crop = cv2.resize(np.ascontiguousarray(crop), (2 * Rs, 2 * Rs))
    mask = np.zeros((2 * Rs, 2 * Rs), np.uint8)
    cv2.circle(mask, (Rs, Rs), Rs, 255, -1, cv2.LINE_AA)
    X0, Y0 = cx - Rs, cy - Rs
    xa, ya, xb, yb = max(0, X0), max(0, Y0), min(W, X0 + 2 * Rs), min(H, Y0 + 2 * Rs)
    mm = mask[ya - Y0:yb - Y0, xa - X0:xb - X0, None] / 255.0
    f[ya:yb, xa:xb] = (f[ya:yb, xa:xb] * (1 - mm) + crop[ya - Y0:yb - Y0, xa - X0:xb - X0] * mm).astype(np.uint8)
    cv2.circle(f, (cx, cy), Rs, (20, 20, 20), 15, cv2.LINE_AA)
    cv2.circle(f, (cx, cy), Rs, (255, 255, 255), 9, cv2.LINE_AA)
    if k >= 4:                                # 화면 안쪽을 향해 뻗는 효과선 3개
        base = np.degrees(np.arctan2(-1 if cy > H * 0.35 else 1, 1 if cx < W / 2 else -1))
        for ang in (base - 25, base, base + 25):
            a = np.deg2rad(ang)
            p0 = (int(cx + np.cos(a) * (Rs + 22)), int(cy + np.sin(a) * (Rs + 22)))
            p1 = (int(cx + np.cos(a) * (Rs + 90)), int(cy + np.sin(a) * (Rs + 90)))
            cv2.line(f, p0, p1, (20, 20, 20), 22, cv2.LINE_AA)
            cv2.line(f, p0, p1, (255, 255, 255), 14, cv2.LINE_AA)


PRIVACY = pro_edit.Privacy(CFG["privacy"]) if CFG.get("privacy") else None
LBOX = int((H - W / float(CFG["letterbox"])) / 2) if CFG.get("letterbox") and not VERT else 0


def draw_caption(f, i, c):
    s0, e0, t, pop, style, *extra = c
    has_prev = any(x[1] == s0 for x in CAP_TL)
    has_next = any(x[0] == e0 for x in CAP_TL)
    k = i - s0
    a = min(1.0, (k + 1) / 4) if not has_prev else 1.0
    a = min(a, (e0 - i) / 6) if not has_next else a
    sc = 0.82 + 0.18 * back_out(k / POP) if pop else 1.0
    opt = extra[0] if extra else {}
    if style == "tape":                                 # 마스킹테이프 자막(scribble_fx, 2026-12-04)
        scribble_fx.draw_tape_caption(f, k if not has_prev else 99, t, BOT - 50, a)
        return
    if style == "sport":                                # 레이스 중계 자막(race_fx)
        race_fx.draw_sport_caption(f, k if not has_prev else 99, t, BOT - 60, a)
        return
    lay = caption_layer(t, style, opt.get("color"))
    if opt.get("pos"):                                  # 물건·사람 옆에 붙이는 자막
        cx, cy = opt["pos"][0] * W, opt["pos"][1] * H
    else:
        cx, cy = W / 2, {"vlog": BOT - 75, "hand": BOT - 110, "variety": BOT - 140}.get(style, CAP_Y - lay[0].shape[0] / 2 + 60)
    if style == "hand" and pop:
        sc = 0.9 + 0.1 * back_out(k / POP)
    elif style == "vlog":
        sc = 1.0
    overlay(f, lay, cx, cy, sc, a)


def draw_fx(f, i, item, cutout=True):
    """돋보기를 뺀 효과 하나를 f 위에 그림. cutout=False: 사람 뒤로 숨는 글자(behind) 마스크를 쓰지 않음(투명 클립용)"""
    s0, e0, kind, val, idx = item
    k = i - s0
    a = min(1.0, (e0 - i) / 5)
    if kind == "fx":
        lay = sticker_layer(val, idx)
        sc = back_out(k / 9) * (1 + 0.03 * np.sin(k / 5))
        w = lay[0].shape[1]
        cx = W - 70 - w / 2 if idx % 2 == 0 else 70 + w / 2
        overlay(f, lay, cx, 175, sc, a)
    elif kind == "label":
        lay = label_layer(val, idx)
        w = lay[0].shape[1]
        cx = 40 + w / 2 - (1 - ease_out(k / 10)) * (w + 60)
        overlay(f, lay, cx, 110, 1.0, a)
    elif kind == "place":
        lay = place_layer(*val)
        w = lay[0].shape[1]
        overlay(f, lay, 90 + w / 2, H - 270 + 30 * (1 - ease_out(k / 12)), 1.0, min(ease_out(k / 12), a))
    elif kind == "doodle":
        name, x, y = val[:3]
        sz = val[3] if len(val) > 3 else 180
        lay = doodle_layer(name, int(sz))
        bob = 8 * np.sin((k + idx * 7) / 9)
        overlay(f, lay, x * W, y * H + bob, back_out(k / 9), a)
    elif kind == "kinetic":
        base = f.copy() if cutout and val.get("_masks") else None
        motion_gfx.kinetic(f, k, e0 - s0, val)
        if base is not None:                  # behind: 사람 앞에 있던 글자를 사람 모양으로 지움
            mk = val["_masks"][min(k, len(val["_masks"]) - 1)]
            m = cv2.resize(mk, (W, H))[..., None].astype(np.float32) / 255.0
            f[:] = (f * (1 - m) + base * m).astype(np.uint8)
    elif kind == "lower":
        motion_gfx.lower_third(f, k, e0 - s0, val)
    elif kind == "callout":
        draw_callout(f, k, e0 - s0, val)
    elif kind == "scramble":
        draw_scramble(f, k, e0 - s0, val)
    elif kind == "lottie":
        lay = lottie_fx.layer(val, k)
        overlay(f, lay, val["pos"][0] * W, val["pos"][1] * H, back_out(k / 8), a)
    elif kind == "laugh":
        lay = laugh_layer()
        for row, yy in enumerate((0.30, 0.48, 0.66)):
            sx = (k * (8 + row * 3)) % (W // 2)
            overlay(f, lay, W / 2 + (sx if row % 2 else -sx), yy * H, 1.0, min(1.0, k / 4) * a * 0.9)
    elif kind == "finish":
        race_fx.draw_finish(f, k, e0 - s0, val or "FINISH!", CFG.get("finish_y", 0.69 if VERT else 0.30), CFG.get("finish_hold"))
    elif kind == "player":
        race_fx.draw_player(f, k, val, BOT - 40)
    elif kind == "replay":
        race_fx.draw_replay(f, k)
    elif kind == "speed":
        race_fx.speed_lines(f, k, e0 - s0)
    elif kind == "scribble":                  # 손그림 낙서(scribble_fx) — 끝까지 남기고 마지막 5프레임만 흐려짐
        if a < 1.0:
            g = f.copy(); scribble_fx.draw_scribble(g, k, val); f[:] = cv2.addWeighted(f, 1 - a, g, a, 0)
        else:
            scribble_fx.draw_scribble(f, k, val)
    elif kind == "big":
        lay = big_layer(val, idx)
        shake = (np.sin(k * 2.3) * 10 * max(0, 1 - k / 12), np.cos(k * 2.9) * 8 * max(0, 1 - k / 12))
        sc = back_out(k / 7) * (1 + 0.02 * np.sin(k / 4))
        overlay(f, lay, W / 2 + shake[0], H * 0.42 + shake[1], sc, a)


def _fx_label(kind, val):
    if isinstance(val, dict):
        return val.get("text") or val.get("title") or val.get("name") or kind
    if isinstance(val, (list, tuple)):
        return str(val[0]) if val else kind
    return str(val) if val is not None else kind


def emit(f):
    global nwritten
    i = nwritten
    caps = [c for c in CAP_TL if c[0] <= i < c[1]]
    fxs = [s for s in FX_TL if s[0] <= i < s[1]]
    if PRIVACY is not None:                     # 얼굴 모자이크(자막·스티커를 그리기 전에)
        f = PRIVACY(f)
    if CFG.get("grade") == "film":
        f = film_grade(f)
    if LBOX:                                    # 시네마틱 레터박스(위아래 검은 띠) — 자막은 띠 위에 그려짐
        f = f.copy(); f[:LBOX] = 0; f[-LBOX:] = 0
    huds = [h for h in HUD_TL if h[0] <= i < h[1]] if CFG.get("hud") else []
    if huds:
        f = f.copy()
        h0 = max(huds, key=lambda h: h[0])
        race_fx.draw_hud(f, i - h0[0], h0[2], CFG["hud"])
    if caps or fxs:
        f = f.copy()
        for s0, e0, kind, val, idx in fxs:           # 돋보기는 자막보다 먼저(아래)
            if kind == "spot":
                spotlight(f, i - s0, val)
        for c in caps[:1]:
            if BURN_CAPS:
                draw_caption(f, i, c)
            if MOTION is not None and MOTION_CAPS:
                MOTION.frame(("cap", c[0], c[1], c[2]), i, c[0], c[1], "자막", str(c[2]).replace("*", ""),
                             lambda cv, c=c: draw_caption(cv, i, c))
        for item in fxs:
            if item[2] == "spot":
                continue
            draw_fx(f, i, item)
            if MOTION is not None:
                MOTION.frame((item[0], item[1], item[2], item[4], id(item[3])), i, item[0], item[1], item[2],
                             _fx_label(item[2], item[3]), lambda cv, item=item: draw_fx(cv, i, item, cutout=False))
    proc.stdin.write(np.ascontiguousarray(f).tobytes())
    nwritten += 1


def add_segment(frames, trans="dissolve"):
    """앞 구간 마지막 0.5초와 겹치며 이어 붙임. trans: dissolve / strips(세로 블라인드) / flash(하얀 번쩍)
    / gl_trans.TRANSITIONS 이름(heart, circleopen, crosszoom, glitch, dreamyzoom ...)"""
    k = 0
    for f in frames:
        if tail and k < nf:
            a = tail.popleft()
            w = (k + 1) / (nf + 1)
            if trans == "strips":
                ns = 8
                sw = W // ns + 1
                out = a.copy()
                for s in range(ns):
                    ws = min(1.0, max(0.0, w * 2.2 - s / ns * 1.2))
                    cut = int(sw * ease_out(ws))
                    if cut > 0:
                        out[:, s * sw:s * sw + cut] = f[:, s * sw:s * sw + cut]
                emit(out)
            elif trans in gl_trans.TRANSITIONS:   # gl-transitions 이식본(heart, crosszoom, glitch ...)
                emit(gl_trans.blend(trans, a, f, w))
            elif trans == "flash":
                white = np.full_like(f, 255)
                emit(cv2.addWeighted(a, 1 - w * 2, white, w * 2, 0) if w < 0.5
                     else cv2.addWeighted(white, (1 - w) * 2, f, 1 - (1 - w) * 2, 0))
            else:
                emit(cv2.addWeighted(a, 1 - w, f, w, 0))
            k += 1
            continue
        tail.append(f)
        if len(tail) > nf:
            emit(tail.popleft())


_fx_count = [0, 0, 0]


def resolve_spot(cap, img, portrait):
    """captions의 "spot": "auto"(가장 큰 얼굴) / "auto2"(두 번째로 큰 얼굴) → 실제 [x, y, r] 좌표"""
    sp = cap.get("spot")
    if not isinstance(sp, str) or not sp.startswith("auto"):
        return cap
    which = int(sp[4:]) - 1 if sp[4:].isdigit() else 0
    f0 = next(iter(photo_frames(img, 0, 2, portrait)))
    xyr = smart_edit.auto_spot(f0, which)
    cap = dict(cap)
    if xyr:
        cap["spot"] = xyr
    else:
        cap.pop("spot")
        print(f"\n  (얼굴을 못 찾아 돋보기 생략: {sp})")
    return cap


def with_caption(frames, cap, n):
    """구간이 시작될 때 자막·스티커·이름표·돋보기를 타임라인에 등록"""
    first = True
    for f in frames:
        if first and cap:
            s, e = nwritten, nwritten + n - nf
            if cap.get("text"):
                CAP_TL.append((s, e, cap["text"], True, cap.get("style", CFG.get("caption_style", "default")),
                               {"pos": cap.get("pos"), "color": cap.get("color")}))
            if cap.get("_hud"):
                HUD_TL.append((s, s + n, cap["_hud"]))
            if cap.get("finish"):
                FX_TL.append((s + 4, e, "finish", cap["finish"] if isinstance(cap["finish"], str) else None, 0))
                SFX.append(((s + 4) / FPS, "whoosh")); SFX.append(((s + 10) / FPS, "boom"))
            if cap.get("player"):                     # 레이스 라인업: 선수 번호 카드(race_fx)
                FX_TL.append((s + 2, e, "player", int(cap["player"]), 0))
                SFX.append(((s + 2) / FPS, "tick"))
            if cap.get("replay"):                     # 리플레이 표시
                FX_TL.append((s, e, "replay", None, 0))
                SFX.append((s / FPS, "whoosh"))
            if cap.get("speed"):
                FX_TL.append((s, s + 31, "speed", None, 0))
                SFX.append((s / FPS, "whoosh"))
            if cap.get("draw"):                       # 손그림 낙서 목록 — draw_at(초) 뒤에 시작(멈춤 화면과 맞춤)
                d0 = s + int(round(float(cap.get("draw_at", 0.25)) * FPS))
                spec = cap["draw"] if isinstance(cap["draw"], dict) else {"items": cap["draw"]}
                e_d = e
                if cap.get("freeze"):                 # 멈춘 화면 낙서는 영상이 다시 움직이면 사라짐(엉뚱한 곳을 가리키지 않게)
                    e_d = min(e, d0 + int(round(float(cap["freeze"].get("hold", 1.5)) * FPS)) + 8)
                FX_TL.append((d0, e_d, "scribble", spec, 0))
                for j_ in range(len(spec["items"])):
                    SFX.append(((d0 + j_ * spec.get("gap", 5)) / FPS, "tick"))
            if cap.get("place"):
                FX_TL.append((s + 6, e, "place", (list(cap["place"]) + [""])[:2], 0))
            if cap.get("kinetic"):                    # 모션 그래픽 큰 제목(motion_gfx.kinetic)
                kin = cap["kinetic"] if isinstance(cap["kinetic"], dict) else {"text": cap["kinetic"]}
                FX_TL.append((s, e, "kinetic", kin, 0))
                SFX.append(((s + 6) / FPS, "whoosh"))
            if cap.get("lower"):                      # 하단 이름 자막(motion_gfx.lower_third)
                low = cap["lower"] if isinstance(cap["lower"], dict) else dict(zip(("title", "sub"), cap["lower"]))
                low.setdefault("color", ACCENTS[_fx_count[1] % 5])
                FX_TL.append((s, e, "lower", low, 0))
            for di_, dd_ in enumerate(cap.get("doodle", [])):
                FX_TL.append((s + 6 + di_ * 4, e, "doodle", dd_, di_))
                SFX.append(((s + 6 + di_ * 4) / FPS, "tick"))
            if cap.get("laugh"):
                FX_TL.append((s + 3, e, "laugh", None, 0))
            for ci_, co_ in enumerate(cap.get("callout", []) if isinstance(cap.get("callout"), list) else [cap["callout"]] if cap.get("callout") else []):
                FX_TL.append((s + 8 + ci_ * 8, e, "callout", co_, ci_))
                SFX.append(((s + 8 + ci_ * 8) / FPS, "whoosh"))
            if cap.get("scramble"):
                sc_ = cap["scramble"] if isinstance(cap["scramble"], dict) else {"text": cap["scramble"]}
                FX_TL.append((s + 4, e, "scramble", sc_, 0))
                SFX.append(((s + 4) / FPS, "whoosh"))
            if cap.get("label"):
                FX_TL.append((s + 3, e, "label", cap["label"], _fx_count[1])); _fx_count[1] += 1
                SFX.append(((s + 3) / FPS, "whoosh"))
            if cap.get("lottie"):                     # 애프터 이펙트(Lottie) 움직이는 스티커
                for j, sp in enumerate(lottie_fx.specs(cap["lottie"], _fx_count[0])):
                    FX_TL.append((s + 5 + j * 4, e, "lottie", sp, j))
                    SFX.append(((s + 5 + j * 4) / FPS, "pop"))
            if cap.get("fx"):
                FX_TL.append((s + 8, e, "fx", cap["fx"], _fx_count[0])); _fx_count[0] += 1
                SFX.append(((s + 8) / FPS, "pop"))
            if cap.get("drop"):
                DROPS.append(s / FPS)
            if cap.get("big"):
                FX_TL.append((s + 4, min(e, s + 4 + int(1.6 * FPS)), "big", cap["big"], _fx_count[2])); _fx_count[2] += 1
                SFX.append(((s + 4) / FPS, "boom"))
            if cap.get("spot"):
                t0 = s + int(cap["spot"][3] * FPS) if len(cap["spot"]) > 3 else s + 18
                FX_TL.append((t0, e, "spot", {"xyr": cap["spot"][:3], "n": n, "off": t0 - s}, 0))
                SFX.append((t0 / FPS, "zoom"))
            first = False
        yield f


# ---- 6. 오프닝 / 챕터 / 엔딩 ----
def photo_tile(im, w=450, rot=0.0):
    h = int(w * 9 / 16)
    ph = cover(im, w, h)
    b = 12
    t = Image.new("RGBA", (w + 2 * b + 20, h + 2 * b + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(t)
    d.rectangle((16, 18, 16 + w + 2 * b, 18 + h + 2 * b), fill=(0, 0, 0, 110))
    t = t.filter(ImageFilter.GaussianBlur(5))
    t.paste(Image.new("RGBA", (w + 2 * b, h + 2 * b), (255, 255, 255, 255)), (6, 6))
    t.paste(ph, (6 + b, 6 + b))
    return layer_of(t.rotate(rot, resample=Image.BICUBIC, expand=True))


def all_photos():
    for _, _, seq in plan:
        for x in seq:
            if "split" in x:
                continue
            if not x["video"] and landscape(x):
                yield x


def pick_photos(n, avoid=()):
    names = CFG.get("collage")
    if names:
        return [BY_NAME[m] for m in names if m in BY_NAME][:n]
    pool = [x for x in all_photos() if os.path.basename(x["name"]) not in avoid]
    return evenly(pool, n)


def gradient_bg(c0=(18, 24, 48), c1=(46, 22, 70)):
    y = np.linspace(0, 1, H)[:, None, None]
    g = np.array(c0, np.float32) * (1 - y) + np.array(c1, np.float32) * y
    return np.repeat(g, W, axis=1).astype(np.uint8)


def title_layers(title, sub, size=100):
    lines = [[(ln, False)] for ln in title.split("\n")]
    return draw_rich(lines, size=size, stroke=10), draw_rich([[(sub, False)]], size=48, stroke=5)


def text_mask_intro(word, im, sec=3.0):
    """검은 화면에 커다란 글자 → 글자 속에 사진이 보이다가 → 글자 안으로 확 빨려 들어가며 사진 전체 등장"""
    photo = np.asarray(cover(im, W, H))
    f_ = font(360)
    mask0 = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask0).text((W / 2, H / 2), word, font=f_, fill=255, anchor="mm")
    mask0 = np.asarray(mask0).astype(np.float32) / 255
    edge = Image.new("L", (W, H), 0)
    ImageDraw.Draw(edge).text((W / 2, H / 2), word, font=f_, fill=0, anchor="mm", stroke_width=6, stroke_fill=255)
    edge = np.asarray(edge).astype(np.float32) / 255
    n = int(sec * FPS)
    for k in range(n):
        t = k / (n - 1)
        if k == 0:
            SFX.append((now(k), "boom"))
        if t < 0.62:
            s = 1.0 + 0.10 * t / 0.62
        else:                                  # 글자 속으로 돌진
            u = (t - 0.62) / 0.38
            s = 1.1 * (1 + 14 * u ** 2.2)
            if abs(u - 0.02) < 0.02:
                SFX.append((now(k), "whoosh"))
        M = np.float32([[s, 0, W / 2 * (1 - s)], [0, s, H / 2 * (1 - s)]])
        m = cv2.warpAffine(mask0, M, (W, H))[..., None]
        e = cv2.warpAffine(edge, M, (W, H))[..., None]
        ph = slow_zoom(photo, k, n, 1.08)
        f = ph * m + (1 - m) * 0
        f = f * (1 - e) + 255 * e
        yield f.astype(np.uint8)
    for k in range(int(0.5 * FPS)):
        yield slow_zoom(photo, n + k, n + int(0.5 * FPS), 1.08)


def opening(photos):
    rng = np.random.default_rng(3)
    tiles, pos = [], []
    cols, rows = (4, 3) if not VERT else (2, 4)
    photos = photos[:cols * rows]
    nrow = max(1, -(-len(photos) // cols))
    tw_, rs_, cs_ = 430, 350, 473
    if LBOX:                                     # 레터박스 띠 안에 다 들어가게 작게(2026-11-16 "00:04 사진이 잘림")
        band = H - 2 * LBOX - 40
        rs_ = band / nrow
        tw_ = int(min(430, (rs_ - 30) * 16 / 9))
        cs_ = tw_ + 43
    top = H / 2 - (nrow - 1) * rs_ / 2
    for j, x in enumerate(photos):
        tiles.append(photo_tile(pil_of(x), tw_, float(rng.uniform(-4, 4) if LBOX else rng.uniform(-6, 6))))
        r, c = divmod(j, cols)
        ncol = min(cols, len(photos) - r * cols)
        left = W / 2 - (ncol - 1) * cs_ / 2
        pos.append((left + c * cs_ + rng.uniform(-15, 15), top + r * rs_ + rng.uniform(-8, 8)))
    order = list(rng.permutation(len(tiles)))
    bg = gradient_bg()
    n1, n2 = int(3.0 * FPS), int(4.5 * FPS)
    last = None
    for k in range(n1):
        f = bg.copy()
        for rank, j in enumerate(order):
            s = k - rank * 5
            if s >= 0:
                if s == 0:
                    SFX.append((now(k), "tick"))
                overlay(f, tiles[j], *pos[j], back_out(s / 8))
        last = f
        yield slow_zoom(f, k, n1 + n2, 1.06)
    blur = (cv2.GaussianBlur(last, (0, 0), 14) * 0.45).astype(np.uint8)
    tl, sl = title_layers(TITLE, SUBTITLE)
    for k in range(n2):
        mix = ease_out(k / 12)
        f = cv2.addWeighted(last, 1 - mix, blur, mix, 0)
        f = slow_zoom(f, n1 + k, n1 + n2, 1.06)
        if k == 8:
            SFX.append((now(n1 + k), "ding"))
        overlay(f, tl, W / 2, H / 2 - 70, back_out((k - 8) / 10) if k >= 8 else 0)
        bw = int(700 * ease_out((k - 16) / 12))
        if bw > 4:
            cv2.rectangle(f, (W // 2 - bw // 2, H // 2 + 75), (W // 2 + bw // 2, H // 2 + 83), HILITE, -1)
        overlay(f, sl, W / 2, H / 2 + 150, 1.0, ease_out((k - 22) / 12))
        yield f


def chapter_card(bg_im, label, title, sub, sec, accent):
    base = dark_blur(bg_im, 0.42, 14)
    band_h, y0 = 200, H // 2 - 120
    tsz = 110
    while tsz > 50 and font(tsz).getlength(title) + 260 > W - 40:
        tsz -= 4
    bw = min(int(max(font(tsz).getlength(title) + 360, 1000)), W - 40)
    band = Image.new("RGBA", (W, band_h + 30), (0, 0, 0, 0))
    d = ImageDraw.Draw(band)
    d.polygon([(0, 22), (bw, 22), (bw - 80, band_h + 22), (0, band_h + 22)], fill=(0, 0, 0, 90))
    d.polygon([(0, 8), (bw, 8), (bw - 80, band_h + 8), (0, band_h + 8)], fill=accent + (240,))
    d.text((150 if not VERT else 90, band_h / 2 + 8), title, font=font(tsz), fill="white", anchor="lm",
           stroke_width=4, stroke_fill=tuple(int(c * 0.55) for c in accent))
    band = layer_of(band)
    lf = font(46)
    lw = int(lf.getlength(label)) + 70
    lab = Image.new("RGBA", (lw, 84), (0, 0, 0, 0))
    ImageDraw.Draw(lab).rounded_rectangle((0, 0, lw - 1, 83), 42, fill=(255, 255, 255, 255))
    ImageDraw.Draw(lab).text((lw / 2, 42), label, font=lf, fill=accent, anchor="mm")
    lab = layer_of(lab)
    ssz = 50
    while sub and ssz > 26 and font(ssz).getlength(sub) + 150 > W - 40:
        ssz -= 2
    subl = draw_rich([[(sub, False)]], size=ssz, stroke=5) if sub else None
    sub_w = min(font(ssz).getlength(sub), W - 160) if sub else 0
    n = int(sec * FPS)
    for k in range(n):
        f = slow_zoom(base, k, n, 1.05)
        if k == 0:
            SFX.append((now(k), "whoosh"))
        overlay(f, band, -W * (1 - ease_out(k / 12)) + W / 2, y0 + band_h / 2 + 15)
        lx_ = 150 if not VERT else 90
        overlay(f, lab, lx_ + lw / 2 + W * (1 - ease_out((k - 5) / 12)), y0 - 30)
        if subl:
            overlay(f, subl, lx_ + sub_w / 2, y0 + band_h + 100, 1.0, ease_out((k - 12) / 12))
        yield f



# ---- 6-1. 둥근 액자·상자 카드·드롭 오프닝 스타일 ----
RF_SCALE = 0.86
_rf_cache = {}


def _rf_static(color, badge):
    key = (color, tuple(badge) if badge else None)
    if key in _rf_cache:
        return _rf_cache[key]
    fw, fh = int(W * RF_SCALE), int(H * RF_SCALE)
    x0, y0 = (W - fw) // 2, (H - fh) // 2 - 10
    rad = 34
    m = Image.new("L", (fw, fh), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, fw - 1, fh - 1), rad, fill=255)
    m = np.asarray(m).astype(np.float32)[..., None] / 255
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x0 + 10, y0 + 16, x0 + fw + 10, y0 + fh + 16), rad, fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.rounded_rectangle((x0 - 9, y0 - 9, x0 + fw + 8, y0 + fh + 8), rad + 9, outline=color + (255,), width=12)
    d.rounded_rectangle((x0 - 1, y0 - 1, x0 + fw, y0 + fh), rad, outline=(255, 255, 255, 255), width=3)
    if badge:                                   # 달력 배지: 빨간 머리(월) + 흰 몸통(일)
        bx, by, bw, bh = x0 + 30, y0 + fh - 150, 118, 128
        d.rounded_rectangle((bx + 5, by + 7, bx + bw + 5, by + bh + 7), 16, fill=(0, 0, 0, 90))
        d.rounded_rectangle((bx, by, bx + bw, by + bh), 16, fill=(255, 255, 255, 255))
        d.rounded_rectangle((bx, by, bx + bw, by + 44), 16, fill=(232, 52, 52, 255))
        d.rectangle((bx, by + 26, bx + bw, by + 44), fill=(232, 52, 52, 255))
        for rx in (bx + 30, bx + bw - 30):
            d.rounded_rectangle((rx - 5, by - 12, rx + 5, by + 12), 5, fill=(60, 60, 70, 255))
        d.text((bx + bw / 2, by + 23), badge[0], font=font(28), fill="white", anchor="mm")
        d.text((bx + bw / 2, by + 88), badge[1], font=font(62), fill=(30, 30, 40), anchor="mm")
    sh.alpha_composite(ov)
    a = np.asarray(sh).astype(np.float32)
    _rf_cache[key] = (fw, fh, x0, y0, m, a[..., :3], a[..., 3:] / 255)
    return _rf_cache[key]


def ref_framed(frames, color=(255, 212, 0), badge=None):
    fw, fh, x0, y0, m, orgb, oa = _rf_static(tuple(color), tuple(badge) if badge else None)
    for f in frames:
        small = cv2.resize(f, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        bg = cv2.resize(cv2.GaussianBlur(small, (0, 0), 3), (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) * 0.82
        out = bg * (1 - oa) + orgb * oa
        fg = cv2.resize(f, (fw, fh), interpolation=cv2.INTER_AREA).astype(np.float32)
        roi = out[y0:y0 + fh, x0:x0 + fw]
        out[y0:y0 + fh, x0:x0 + fw] = roi * (1 - m) + fg * m
        yield out.astype(np.uint8)


def ref_spot(spot):
    """액자 안으로 줄어든 화면에 맞게 돋보기 좌표 변환"""
    x, y, r = spot[:3]
    return [0.5 + (x - 0.5) * RF_SCALE, 0.5 + (y - 0.5) * RF_SCALE - 10 / H, r * RF_SCALE] + list(spot[3:])


def box_card(bg_im, title, sub, sec, corner=""):
    """레퍼런스 챕터 카드: 흐린 사진 위 흰 테두리 상자, 제목 + '- 설명', 오른쪽 위 작은 글씨"""
    base = dark_blur(bg_im, 0.30, 12)
    tsz, ssz = 104, 56
    while tsz > 44 and font(tsz).getlength(title) + 240 > W - 40:
        tsz -= 4
    while sub and ssz > 26 and font(ssz).getlength("- " + sub) + 240 > W - 40:
        ssz -= 2
    tf, sf = font(tsz), font(ssz)
    tw = max(tf.getlength(title), sf.getlength("- " + sub) if sub else 0)
    bw, bh = int(tw + 200), 300 if sub else 200
    box = Image.new("RGBA", (bw + 40, bh + 40), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((20, 20, bw + 20, bh + 20), 18, fill=(0, 0, 0, 70), outline=(255, 255, 255, 255), width=6)
    tl = Image.new("RGBA", (bw + 40, bh + 40), (0, 0, 0, 0))
    dt = ImageDraw.Draw(tl)
    dt.text((120, 78 + (104 - tsz) * 0.5 if sub else (bh + 40) / 2 - tsz * 0.6), title, font=tf, fill="white", stroke_width=4, stroke_fill=(20, 20, 30))
    if sub:
        dt.text((120, 210), "- " + sub, font=sf, fill="white", stroke_width=3, stroke_fill=(20, 20, 30))
    box, tl = layer_of(box), layer_of(tl)
    cl = None
    if corner:
        ci = Image.new("RGBA", (int(font(30).getlength(corner)) + 20, 50), (0, 0, 0, 0))
        ImageDraw.Draw(ci).text((10, 8), corner, font=font(30), fill="white", stroke_width=2, stroke_fill=(20, 20, 30))
        cl = layer_of(ci)
    n = int(sec * FPS)
    for k in range(n):
        f = slow_zoom(base, k, n, 1.05)
        if k == 0:
            SFX.append((now(k), "whoosh"))
        overlay(f, box, W / 2, H / 2, 0.85 + 0.15 * back_out(k / 10), ease_out(k / 6))
        overlay(f, tl, W / 2, H / 2, 1.0, ease_out((k - 6) / 10))
        if cl:
            overlay(f, cl, W - 60 - cl[0].shape[1] / 2, 70, 1.0, ease_out((k - 10) / 10))
        yield f


def drop_opening(photos, sec_drop=4.0, sec_title=3.5):
    """흰 배경에 사진이 하나씩 기울어진 채 툭툭 떨어지며 쌓이고, 마지막에 제목 상자"""
    rng = np.random.default_rng(7)
    tiles = [photo_tile(pil_of(x), int(W * 0.78) if VERT else 900, float(rng.uniform(-7, 7))) for x in photos]
    pos = [(W / 2 + rng.uniform(-W * 0.06, W * 0.06), H / 2 + rng.uniform(-H * 0.22, H * 0.22)) if VERT
           else (W / 2 + rng.uniform(-380, 380), H / 2 + rng.uniform(-170, 170)) for _ in photos]
    bg = np.full((H, W, 3), 250, np.uint8)
    n1 = int(sec_drop * FPS)
    step = max(1, n1 // max(1, len(tiles)))
    last = bg
    for k in range(n1):
        f = bg.copy()
        for j, t in enumerate(tiles):
            sk = k - j * step
            if sk < 0:
                continue
            if sk == 0:
                SFX.append((now(k), "tick"))
            u = ease_out(sk / 6)
            overlay(f, t, pos[j][0], pos[j][1] - (1 - u) * 60, 1.35 - 0.35 * u, min(1.0, sk / 3))
        last = f
        yield slow_zoom(f, k, n1, 1.03)
    blur = cv2.addWeighted(cv2.GaussianBlur(last, (0, 0), 10), 0.70, np.zeros_like(last), 0.30, 0)
    tsz, ssz = 96, 48
    lines = TITLE.split("\n")
    subs = [q.strip() for q in SUBTITLE.split("|")] if VERT else [SUBTITLE]
    while tsz > 40 and max(font(tsz).getlength(l) for l in lines) + 160 > W - 60:
        tsz -= 4
    while ssz > 24 and max(font(ssz).getlength(q) for q in subs) + 160 > W - 60:
        ssz -= 2
    tf, sf = font(tsz), font(ssz)
    tw = max(max(tf.getlength(l) for l in lines), max(sf.getlength(q) for q in subs))
    lsp, ssp = int(tsz * 1.35), int(ssz * 1.4)
    bw, bh = int(tw + 160), lsp * len(lines) + ssp * len(subs) + 110
    box = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(box)
    d.rounded_rectangle((0, 0, bw - 1, bh - 1), 22, fill=(0, 0, 0, 80), outline=(255, 255, 255, 255), width=7)
    for i, l in enumerate(lines):
        d.text((bw / 2, 40 + lsp / 2 + i * lsp), l, font=tf, fill="white", anchor="mm", stroke_width=4, stroke_fill=(20, 20, 30))
    for i, q in enumerate(subs):
        d.text((bw / 2, 70 + lsp * len(lines) + ssp / 2 + i * ssp), q, font=sf, fill=HILITE, anchor="mm", stroke_width=3, stroke_fill=(20, 20, 30))
    box = layer_of(box)
    n2 = int(sec_title * FPS)
    for k in range(n2):
        mix = ease_out(k / 10)
        f = cv2.addWeighted(last, 1 - mix, blur, mix, 0)
        if k == 6:
            SFX.append((now(k), "ding"))
        overlay(f, box, W / 2, H / 2, back_out((k - 6) / 10) if k >= 6 else 0)
        yield f


# ---- 6-2. 템플릿 모음 영상에서 본 효과 (직접 구현) ----
SCRAMBLE_CHARS = "01AI#$%&*<>/\\=+?ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"


def _cursor_layer():
    c = Image.new("RGBA", (60, 80), (0, 0, 0, 0))
    ImageDraw.Draw(c).polygon([(6, 4), (6, 62), (20, 49), (31, 74), (41, 69), (30, 45), (50, 44)],
                              fill=(255, 255, 255, 255), outline=(20, 20, 20, 255), width=3)
    return layer_of(c)


def search_intro(query, sec=4.0):
    """검색창 템플릿: 흰 화면 가운데 둥근 검색창에 글자가 하나씩 쳐지고, 마우스가 검색 버튼을 '딸깍'"""
    n = int(sec * FPS)
    bw, bh = min(1400, W - 100), 150
    qs = 68
    while qs > 34 and font(qs, False).getlength(query) > bw - 330:
        qs -= 2
    sf = font(qs, False)
    bar = Image.new("RGBA", (bw + 60, bh + 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(bar)
    d.rounded_rectangle((34, 38, bw + 34, bh + 38), bh // 2, fill=(0, 0, 0, 40))
    d.rounded_rectangle((30, 30, bw + 30, bh + 30), bh // 2, fill=(255, 255, 255, 255), outline=(124, 77, 255, 255), width=5)
    d.ellipse((72, 30 + bh / 2 - 24, 112, 30 + bh / 2 + 16), outline=(124, 77, 255, 255), width=7)
    d.line((106, 30 + bh / 2 + 10, 124, 30 + bh / 2 + 28), fill=(124, 77, 255, 255), width=8)
    d.rounded_rectangle((bw - 160, 48, bw + 12, bh + 12), (bh - 36) // 2, fill=(124, 77, 255, 255))
    d.text((bw - 74, 30 + bh / 2), "검색", font=font(44), fill="white", anchor="mm")
    bar = np.asarray(bar).copy()
    cur = _cursor_layer()
    bg = gradient_bg((246, 244, 255), (226, 236, 255))
    t_type = int(n * 0.55)
    btn = (W / 2 + bw / 2 - 74 - 30, H / 2)
    for k in range(n):
        f = slow_zoom(bg, k, n, 1.04)
        m = int(len(query) * min(1.0, k / max(1, t_type)))
        im = Image.fromarray(bar)
        dd = ImageDraw.Draw(im)
        dd.text((150, 30 + bh / 2), query[:m] + ("|" if (k // 8) % 2 == 0 else ""), font=sf, fill=(30, 30, 40), anchor="lm")
        pressed = k > int(n * 0.78)
        lay = layer_of(im)
        overlay(f, lay, W / 2, H / 2, 0.97 if pressed and k < int(n * 0.84) else 1.0)
        if 0 < m < len(query) and k % 2 == 0:
            SFX.append((now(k), "tick")) if k % 4 == 0 else None
        cx = W * 0.8 + (btn[0] - W * 0.8) * ease_out((k - t_type) / 12)
        cy = H * 0.85 + (btn[1] + 20 - H * 0.85) * ease_out((k - t_type) / 12)
        if k == int(n * 0.78):
            SFX.append((now(k), "pop"))
        if k > int(n * 0.78):
            r = int(20 + 4 * (k - n * 0.78))
            cv2.circle(f, (int(cx), int(cy)), r, (124, 77, 255), 3, cv2.LINE_AA)
        overlay(f, cur, cx + 20, cy + 30)
        yield f


def flip_board(rows, sec=4.5, title="TODAY'S SCHEDULE"):
    """공항 출발 게시판(split-flap): 칸마다 글자가 촤라락 돌다가 차례로 멈춤. rows=[[시각, 장소, 코드], ...]"""
    n = int(sec * FPS)
    rng = np.random.default_rng(11)
    widths = [5, 12, 6]
    if VERT:                                    # 세로: 시각·장소 두 칸만
        rows = [list(r[:2]) for r in rows]; widths = [5, 12]
    cell_w, cell_h, gap = 62, 84, 6
    total_w = sum(widths) * (cell_w + gap) + 2 * 40
    if total_w > W - 40:                        # 세로 화면: 칸을 줄여 화면 안에
        sc_ = (W - 40) / total_w
        cell_w, cell_h, gap = int(62 * sc_), int(84 * sc_), max(3, int(6 * sc_))
        total_w = sum(widths) * (cell_w + gap) + 2 * 40
    x_start = (W - total_w) / 2 + 20
    y_start = H / 2 - (len(rows) * (cell_h + 22)) / 2 + 40
    f_cell = font(int(cell_h * 0.64))
    pool = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    glyph = {}

    def cell(ch):
        if ch not in glyph:
            c = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
            dc = ImageDraw.Draw(c)
            dc.rounded_rectangle((0, 0, cell_w - 1, cell_h - 1), 8, fill=(28, 30, 36, 255))
            dc.text((cell_w / 2, cell_h / 2), ch, font=f_cell, fill=(255, 214, 60) if ch.isdigit() or ch == ":" else (245, 245, 245), anchor="mm")
            dc.line((0, cell_h / 2, cell_w, cell_h / 2), fill=(0, 0, 0, 255), width=3)
            glyph[ch] = layer_of(c)
        return glyph[ch]
    stops = {}
    for r, row in enumerate(rows):
        for c, txt in enumerate(row):
            for j in range(widths[c]):
                stops[(r, c, j)] = int(n * 0.12) + r * 7 + c * 3 + j * 2 + int(rng.integers(0, 6))
    head = draw_rich([[(title, False)]], size=56, stroke=4)
    bg = gradient_bg((10, 12, 20), (22, 26, 40))
    for k in range(n):
        f = slow_zoom(bg, k, n, 1.03)
        overlay(f, head, W / 2, y_start - 110, 1.0, ease_out(k / 8))
        clack = False
        for r, row in enumerate(rows):
            x = x_start
            for c, txt in enumerate(row):
                txt = (str(txt) + " " * widths[c])[:widths[c]]
                for j in range(widths[c]):
                    st = stops[(r, c, j)]
                    ch = txt[j] if k >= st else (pool[(k * 7 + j * 13 + r * 5) % len(pool)] if k > int(n * 0.05) else " ")
                    if k == st:
                        clack = True
                    overlay(f, cell(ch), x + cell_w / 2, y_start + r * (cell_h + 22) + cell_h / 2)
                    x += cell_w + gap
                x += 40
        if clack and k % 2 == 0:
            SFX.append((now(k), "tick"))
        yield f


def polaroid(frames, n, text=""):
    """폴라로이드 템플릿: 찰칵(플래시) → 장면이 하얀 폴라로이드 사진으로 줄어들며 살짝 기울고, 아래 칸에 손글씨"""
    pw = int(W * 0.50) if not VERT else int(W * 0.74)
    ph = int(pw * H / W) if VERT else int(pw * 9 / 16)
    if VERT:
        ph = min(ph, int(H * 0.62))
    pad, bottom = 26, 120
    card_w, card_h = pw + 2 * pad, ph + pad + bottom
    hand = ImageFont.truetype(FONT_HAND, 64) if os.path.exists(FONT_HAND) else font(52)
    t0 = int(0.6 * FPS)
    base = None
    for k, f in enumerate(frames):
        if k < t0:
            out = f.copy()
            if k >= t0 - 6:                         # 플래시
                a = 1 - (t0 - k) / 6
                out = cv2.addWeighted(out, 1 - a, np.full_like(out, 255), a, 0)
            if k == t0 - 6:
                SFX.append((now(k), "ding"))
            yield out
            continue
        if base is None:
            base = cv2.GaussianBlur(f, (0, 0), 18)
            base = (base.astype(np.float32) * 0.6).astype(np.uint8)
        u = ease_out((k - t0) / 12)
        card = Image.new("RGBA", (card_w, card_h + 20), (0, 0, 0, 0))
        dc = ImageDraw.Draw(card)
        dc.rectangle((0, 0, card_w - 1, card_h - 1), fill=(252, 252, 248, 255))
        card.paste(Image.fromarray(cv2.resize(f, (pw, ph), interpolation=cv2.INTER_AREA)), (pad, pad))
        if text:
            m = int(len(text) * min(1.0, max(0.0, (k - t0 - 10) / 18)))
            dc.text((card_w / 2, ph + pad + bottom / 2), text[:m], font=hand, fill=(40, 40, 60), anchor="mm")
        card = card.rotate(-4 * u, resample=Image.BICUBIC, expand=True)
        out = cv2.addWeighted(f, 1 - u, base, u, 0)
        overlay(out, layer_of(card), W / 2, H / 2 + 10, 1.0 if VERT else (W / card_w) * (1 - u) + 1.0 * u, u if VERT else 1.0)
        yield out


def draw_callout(f, k, n, val):
    """콜아웃 템플릿: 점 → 꺾인 선이 그어지고 → 상자 안 글자. val={"text","pt":[x,y],"box":[x,y],"color"}"""
    col = tuple(val.get("color", (124, 77, 255)))
    px, py = val["pt"][0] * W, val["pt"][1] * H
    bx, by = val["box"][0] * W, val["box"][1] * H
    ex = bx
    u1, u2, u3 = ease_out(k / 6), ease_out((k - 4) / 8), ease_out((k - 10) / 8)
    a = min(1.0, (n - k) / 6)
    if a <= 0:
        return
    ov = f.copy()
    cv2.circle(ov, (int(px), int(py)), int(14 * back_out(k / 6)), (255, 255, 255), -1, cv2.LINE_AA)
    cv2.circle(ov, (int(px), int(py)), int(9 * back_out(k / 6)), col[::1], -1, cv2.LINE_AA)
    mx, my = px + (ex - px) * 0.0, by
    if u1 > 0:                                   # 점 → 꺾임(세로) → 상자(가로)
        cv2.line(ov, (int(px), int(py)), (int(px), int(py + (my - py) * u1)), (255, 255, 255), 4, cv2.LINE_AA)
    if u2 > 0:
        cv2.line(ov, (int(px), int(my)), (int(px + (ex - px) * u2), int(my)), (255, 255, 255), 4, cv2.LINE_AA)
    f[:] = cv2.addWeighted(ov, a, f, 1 - a, 0)
    if u3 > 0:
        tf = font(48)
        tw = tf.getlength(val["text"])
        box = Image.new("RGBA", (int(tw) + 60, 84), (0, 0, 0, 0))
        db = ImageDraw.Draw(box)
        db.rounded_rectangle((0, 0, box.width - 1, 83), 14, fill=col + (235,))
        db.text((30, 42), val["text"], font=tf, fill="white", anchor="lm")
        right = ex >= px
        cx = ex + (box.width / 2 if right else -box.width / 2)
        overlay(f, layer_of(box), cx, my, 0.7 + 0.3 * back_out(u3), a * u3)


def draw_scramble(f, k, n, val):
    """Sequence 자막 템플릿: 글자가 무작위 기호로 깜빡이다 왼쪽부터 차례로 '해독'되어 고정 (AI 느낌)"""
    text = val["text"]
    size = val.get("size", 120)
    pos = val.get("pos", [0.5, 0.42])
    resolve = val.get("resolve", 1.2) * FPS
    a = min(1.0, (n - k) / 6, (k + 1) / 3)
    out = []
    for j, ch in enumerate(text):
        tj = resolve * (j + 1) / len(text)
        if ch == " " or k >= tj:
            out.append(ch)
        else:
            out.append(SCRAMBLE_CHARS[(k * 7 + j * 11) % len(SCRAMBLE_CHARS)])
    s2 = "".join(out)
    tf = font(size)
    im = Image.new("RGBA", (int(tf.getlength(text) * 1.25) + 80, size + 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 40
    for j, ch in enumerate(s2):
        done = ch == text[j]
        d.text((x, 40), ch, font=tf, fill=(255, 255, 255) if done else (0, 230, 255),
               stroke_width=6, stroke_fill=(20, 10, 50))
        x += tf.getlength(text[j]) * (1.0 if done else 1.0)
    overlay(f, layer_of(im.crop((0, 0, int(x) + 40, im.height))), pos[0] * W, pos[1] * H, 1.0, a)


def credit_roll(photos, lines, sec):
    bg = gradient_bg((14, 18, 36), (30, 16, 48))
    tiles = [photo_tile(pil_of(x), 880 if VERT else 820, r) for x, r in zip(photos, [-3, 2.5, -2, 3, -2.5, 2, -3, 2.5])]
    lh = 76
    col_w = W - 140 if VERT else 760
    strip_h = lh * (len(lines) + 2) + 14 * sum(1 for ln in lines if ln.startswith("#"))
    im = Image.new("RGBA", (col_w, strip_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = lh
    for ln in lines:
        head = ln.startswith("#")
        t = ln.lstrip("# ").strip()
        if t:
            sz = 50 if head else 44
            while sz > 24 and font(sz, head).getlength(t) > col_w - 40:     # 긴 줄은 줄여서 칸 안에(잘림 방지)
                sz -= 2
            d.text((col_w / 2, y), t, font=font(sz, head), anchor="mm",
                   fill=HILITE + (255,) if head else (240, 240, 245, 255))
        y += lh + (14 if head else 0)
    strip = layer_of(im)
    n = int(sec * FPS)
    per = n / max(1, len(tiles))
    top = int(H * 0.44) if VERT else 0                    # 세로: 위는 사진, 아래 칸에서만 글자가 올라감
    travel = strip_h + (H - top)
    for k in range(n):
        f = bg.copy()
        j = min(len(tiles) - 1, int(k / per))
        kk = k - j * per
        if tiles:
            overlay(f, tiles[j], W / 2 if VERT else 560, H * 0.25 if VERT else H / 2, back_out(kk / 9))
        if tiles and kk < 1 and j > 0:
            SFX.append((now(k), "tick"))
        if VERT:
            sub = f[top:].copy()
            overlay(sub, strip, W / 2, (H - top) + strip_h / 2 - travel * k / (n - 1))
            fade = np.clip(np.arange(H - top) / 90.0, 0, 1)[:, None, None]
            f[top:] = (f[top:] * (1 - fade) + sub * fade).astype(np.uint8)
        else:
            overlay(f, strip, 1450, H + strip_h / 2 - travel * k / (n - 1))
        yield f


def final_card(bg_im, title, sub, sec):
    base = dark_blur(bg_im, 0.45, 16)
    tl, sl = title_layers(title, sub, size=110)
    n = int(sec * FPS)
    for k in range(n):
        f = slow_zoom(base, k, n, 1.05)
        if k == 4:
            SFX.append((now(k), "ding"))
        overlay(f, tl, W / 2, H / 2 - 50, back_out((k - 4) / 10) if k >= 4 else 0)
        overlay(f, sl, W / 2, H / 2 + 90, 1.0, ease_out((k - 14) / 12))
        yield f


def card_bg(key, seq):
    n = CFG.get("card_bg", {}).get(key)
    if n and n in BY_NAME:
        return pil_of(BY_NAME[n])
    used = {os.path.basename(x["name"]) for x in seq}
    cands = [x for x in items if (key not in DAYS or x["t"].strftime("%Y-%m-%d") == key) and not x["video"]
             and os.path.basename(x["name"]) not in used and landscape(x)]
    if cands:
        return pil_of(cands[len(cands) // 2])
    return next((pil_of(x) for x in seq if not x["video"] and "split" not in x), Image.new("RGB", (W, H), (40, 60, 40)))


def video_still(x):
    """영상 가운데 한 장면을 챕터 카드 배경으로"""
    path, vd = prepare_clip(x)
    r = subprocess.run([FF, "-loglevel", "error", "-ss", f"{vd / 2:.2f}", "-i", path, "-frames:v", "1",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    os.remove(path)
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def timed_subs(frames, subs, src_start, n, karaoke=False):
    """영상 속 말소리에 맞춰 자막을 바꿔 가며 표시 (subs: [[시작, 끝, 문장], ...] 원본 영상 기준 초)"""
    first = True
    for f in frames:
        if first:
            s0, span = nwritten, n - nf
            for sub in subs:
                a, b, t = sub[:3]
                steps = pro_edit.karaoke_steps(a, b, t, sub[3] if len(sub) > 3 else None) if karaoke else [(a, b, t)]
                for a2, b2, t2 in steps:              # karaoke: 말한 부분까지 *노란색*으로 단계별 교체
                    fs = max(0, int(round((a2 - src_start) * FPS)))
                    fe = min(span, int(round((b2 - src_start) * FPS)))
                    if fe > fs:
                        CAP_TL.append((s0 + fs, s0 + fe, t2, False, "default"))
            first = False
        yield f


def still(img, sec):
    for _ in range(int(sec * FPS)):
        yield img


def caption_for(x):
    c = CAPTIONS.get(x.get("key") or os.path.basename(x["name"]))
    if c is None:
        return None
    return {"text": c} if isinstance(c, str) else c


def shot_time(x):
    """파일 이름의 촬영 시각 → 자정부터 초 (DJI_20261112104921_..., KakaoTalk_20261112_113555059). 모르면 None"""
    nm = os.path.basename(x.get("name", ""))
    m = re.search(r"20\d{6}_?(\d{2})(\d{2})(\d{2})", nm)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


def _with_sfx(gen, kind):
    for k, f in enumerate(gen):
        if k == 0:
            SFX.append((now(0), kind))
        yield f


STAGE_NO = [0]


# ---- 7. 렌더링 ----
DROPS = []                                     # 음악이 '빵' 터질 지점 (DAY 카드, 마지막 단체사진)
MUSIC_CHAPTERS = []                            # [(초, 챕터 제목)] — compose.py가 챕터마다 장르를 바꿈
if "--remix" in sys.argv:                      # 영상은 그대로 두고 음악·소리만 다시 섞기
    proc.stdin.close(); proc.wait()
    ap = json.load(open("_audio_plan.json", encoding="utf-8"))
    dur, CLIP_AUDIO, SFX, DROPS = ap["dur"], ap["clip_audio"], ap["sfx"], ap["drops"]
    tmp = "_video_only.mp4"
if "--dups" in sys.argv:                      # 비슷한 사진 묶음을 _dups/에 한 줄씩 저장 + only 목록에서 연달아 비슷한 것 경고
    os.makedirs("_dups", exist_ok=True)
    report = {}
    for di, day in enumerate(DAYS):
        ph = [i for i in items if i["t"].strftime("%Y-%m-%d") == day and not i["video"]]
        hs = {os.path.basename(p["name"]): pro_edit.phash_of(open_image(p)) for p in ph}
        groups = pro_edit.similar_groups(hs, CFG.get("dedup_threshold", 10))
        report[day] = groups
        for gi, g in enumerate(groups):
            tiles = [np.asarray(cover(ImageOps.exif_transpose(open_image(BY_NAME[nm])).convert("RGB"), 320, 180)) for nm in g[:6]]
            Image.fromarray(np.hstack(tiles)).save(f"_dups/{day}_{gi:02d}.jpg")
        only = [n for n in CFG.get("only", {}).get(day, []) if isinstance(n, str)]
        for a, b in zip(only, only[1:]):
            if any(a in g and b in g for g in groups):
                print(f"  {day}: 연달아 비슷함 → {a} / {b}")
        print(f"{day}: 사진 {len(ph)}장, 비슷한 묶음 {len(groups)}개")
    json.dump(report, open("_dups.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    proc.stdin.close(); proc.wait()
    sys.exit()
if "--faces" in sys.argv:                     # 쓰는 사진마다 얼굴 후보(번호·원)를 그려 _faces/에 저장 + 좌표 목록
    os.makedirs("_faces", exist_ok=True)
    found = {}
    for di, day, seq in plan:
        for x in seq:
            if x["video"] or "split" in x:
                continue
            img, portrait = load_photo(x, (caption_for(x) or {}).get("frame", False))
            f0 = next(iter(photo_frames(img, 0, 2, portrait)))
            faces = [fc for fc in smart_edit.detect_faces(f0) if fc["h"] > H * 0.06]
            if faces:
                nm = os.path.basename(x["name"])
                found[nm] = [smart_edit.spot_of(fc, W, H) for fc in faces]
                Image.fromarray(smart_edit.draw_faces(f0, found[nm])).resize((960, 540)).save(f"_faces/{nm}.jpg")
    json.dump(found, open("_faces.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"얼굴 있는 사진 {len(found)}장 → _faces/*.jpg, _faces.json  (captions에 \"spot\": \"auto\" 또는 \"auto2\" 또는 좌표 그대로)")
    proc.stdin.close(); proc.wait()
    sys.exit()
if "--spots" in sys.argv:                     # 돋보기 장면만 사진으로 뽑아 확인
    for di, day, seq in plan:
        for i, x in enumerate(seq):
            cap = caption_for(x) or {}
            if cap.get("spot") and not x["video"] and "split" not in x:
                img, portrait = load_photo(x, cap.get("frame", False))
                cap = resolve_spot(cap, img, portrait)
                if not cap.get("spot"):
                    continue
                n = int(PHOTO_SEC * FPS) + nf
                fr = list(photo_frames(img, 0, n, portrait))[30].copy()
                if "--grid" in sys.argv:
                    for g in range(1, 20):
                        cv2.line(fr, (g * W // 20, 0), (g * W // 20, H), (255, 255, 0), 1)
                        cv2.line(fr, (0, g * H // 20), (W, g * H // 20), (255, 255, 0), 1)
                        cv2.putText(fr, f"{g / 20:.2f}", (g * W // 20 + 3, 30), 0, 0.8, (255, 255, 0), 2)
                        cv2.putText(fr, f"{g / 20:.2f}", (5, g * H // 20 - 5), 0, 0.8, (0, 255, 255), 2)
                else:
                    spotlight(fr, 12, {"xyr": cap["spot"][:3], "n": n, "off": 18})
                Image.fromarray(fr).resize((960, 540)).save(f"_spot_{os.path.basename(x['name'])}.jpg")
    proc.stdin.close(); proc.wait()
    sys.exit()
if "--remix" not in sys.argv:
    black = np.zeros((H, W, 3), np.uint8)
    tail.extend([black] * nf)
    if not QUICK and "--day" not in sys.argv:
        intro = CFG.get("intro")
        if CFG.get("search_intro"):
            add_segment(search_intro(CFG["search_intro"]))
        if intro:
            add_segment(text_mask_intro(intro["word"], pil_of(BY_NAME[intro["photo"]])), CFG.get("intro_trans", "dissolve"))
        if CFG.get("opening_style") == "none":
            pass
        elif CFG.get("opening_style") == "countdown":    # 레이스 출발 신호 3·2·1·GO (race_fx)
            cd = CFG.get("countdown", {})
            cpath, cvd = prepare_clip(BY_NAME[cd["clip"]])
            ncd = int(cd.get("sec", 6.0) * FPS)
            add_segment(race_fx.countdown_frames(clip_frames(cpath, cd.get("start", 0.0), ncd), ncd, TITLE, SUBTITLE, FPS, SFX, now),
                        "flash" if intro else "dissolve")
            os.remove(cpath)
        elif CFG.get("opening_style") == "paper":        # 행사 표지 슬라이드가 공책 위로 툭(scribble_fx)
            add_segment(_with_sfx(scribble_fx.paper_title(Image.open(CFG["opening_slide"]), int(CFG.get("opening_sec", 4.0) * FPS), W, H), "boom"),
                        "flash" if intro else "dissolve")
        elif CFG.get("opening_style") == "drop":
            add_segment(drop_opening(pick_photos(12)), "flash" if intro else "dissolve")
        else:
            add_segment(opening(pick_photos(12)), "flash" if intro else "dissolve")
        if CFG.get("flip_board"):
            fb = CFG["flip_board"]
            add_segment(flip_board(fb["rows"], fb.get("sec", 4.5), fb.get("title", "TODAY'S SCHEDULE")), fb.get("trans", "pixelize"))
    count, chap_i = 0, 0
    for di, day, seq in plan:
        d = datetime.strptime(day, "%Y-%m-%d")
        DROPS.append(nwritten / FPS + FADE_SEC)   # 카드가 완전히 보이는 순간 음악이 빵!
        MUSIC_CHAPTERS.append((nwritten / FPS, f"DAY {di + 1}"))
        if not CFG.get("no_day_card"): add_segment(chapter_card(card_bg(day, seq), f"DAY {di + 1}", f"{d.month}월 {d.day}일 ({WEEK[d.weekday()]})",
                                 DAY_TOPICS.get(day, ""), DAYCARD_SEC, ACCENTS[chap_i % 5]), "strips")
        chap_i += 1
        prev_slot = None
        hud_cp, _c = [], 0                        # 레이스 HUD: 장면마다 체크포인트 번호(cp, 다음 장면으로 이어짐)와 그 안 진행률
        for x_ in seq:
            _c = (caption_for(x_) or {}).get("cp", _c); hud_cp.append(_c)
        hud_frac = [hud_cp[:j].count(c_) / max(1, hud_cp.count(c_)) for j, c_ in enumerate(hud_cp)]
        cur_chap, chap_k = f"DAY {di + 1}", 0      # DAY 카드도 챕터로: trans/look/music_by_chapter에 "DAY 1" 키 사용
        for i, x in enumerate(seq):
            nm = x.get("key") or os.path.basename(x["name"])
            cap = caption_for(x) or {}
            slot = slot_of(x) if "t" in x else prev_slot
            act = ACTIVITIES.get(slot) if (slot != prev_slot and not CFG.get("manual_chapters")) else None
            prev_slot = slot
            if nm in CHAPTERS or (act and act.get("title")):
                t, s = (CHAPTERS[nm] + [""])[:2] if nm in CHAPTERS else (act["title"], act.get("sub", ""))
                bgx = x["split"][0] if "split" in x else x
                MUSIC_CHAPTERS.append((nwritten / FPS, t))
                bgi = pil_of(bgx) if not x["video"] else video_still(x)
                if CFG.get("card_style") == "race":
                    STAGE_NO[0] += 1
                    lab_ = CFG.get("stage_labels", {}).get(t, STAGE_NO[0])
                    add_segment(_with_sfx(race_fx.stage_card(dark_blur(bgi, 0.5, 14), int(CHAPTER_SEC * FPS), lab_, t, s), "whoosh"),
                                CFG.get("card_trans", "strips"))
                elif CFG.get("card_style") == "slide" and t in CFG.get("slides", {}):   # 경기 안내 슬라이드 카드(scribble_fx)
                    STAGE_NO[0] += 1
                    sl_ = CFG["slides"][t]
                    no_ = sl_[1] if isinstance(sl_, list) else STAGE_NO[0]
                    add_segment(_with_sfx(scribble_fx.slide_card(np.asarray(bgi.convert("RGB").resize((W, H))),
                                                                 Image.open(sl_[0] if isinstance(sl_, list) else sl_), int(CHAPTER_SEC * FPS), no_, t), "whoosh"),
                                CFG.get("card_trans", "strips"))
                elif CFG.get("card_style") == "box":
                    add_segment(box_card(bgi, t, s, CHAPTER_SEC, CFG.get("card_corner", "")), CFG.get("card_trans", "strips"))
                else:
                    add_segment(chapter_card(bgi, CFG.get("chapter_label", "NEXT"), t, s, CHAPTER_SEC, ACCENTS[chap_i % 5]), "strips")
                chap_i += 1
                cur_chap, chap_k = t, 0
            # 챕터별 전환 묶음(trans_by_chapter: {"챕터 제목": ["heart", "dissolve"]})을 차례로 돌려 구간마다 다른 느낌
            pool = CFG.get("trans_by_chapter", {}).get(cur_chap) or CFG.get("trans_default") or ["dissolve"]
            trans = cap.get("trans", pool[chap_k % len(pool)])
            chap_k += 1
            # 색감(.cube LUT): 장면 > 챕터 > 영상 전체 순서로 정함. 자막·카드에는 안 입힘
            lk = cap.get("look", CFG.get("look_by_chapter", {}).get(cur_chap, CFG.get("look")))
            lks = CFG.get("look_strength", 0.85)
            rf = cap.get("rframe", CFG.get("rframe_by_chapter", {}).get(cur_chap, CFG.get("rframe", False))) and not cap.get("polaroid")
            rfx = (lambda fr: ref_framed(fr, tuple(CFG.get("rframe_color", (255, 212, 0))), CFG.get("rframe_badge"))) if rf else (lambda fr: fr)
            if rf and isinstance(cap.get("spot"), list):
                cap = dict(cap, spot=ref_spot(cap["spot"]))
            if CFG.get("hud") and cap.get("hud", True):
                _ck = cap.get("clock", True)
                _t0 = (shot_time(x if "split" not in x else x["split"][0]) if _ck is True else
                       (sum(int(v) * m_ for v, m_ in zip(_ck.split(":"), (3600, 60, 1))) if isinstance(_ck, str) else None))
                cap = dict(cap, _hud={"t0": _t0, "cp": hud_cp[i], "frac": hud_frac[i],
                                      "fps": FPS if x["video"] else 1e9})
            pol = cap.get("polaroid")
            pfx = (lambda fr, nn: polaroid(fr, nn, pol if isinstance(pol, str) else "")) if pol else (lambda fr, nn: fr)
            if "split" in x:
                n = int(on_beat(cap.get("sec", 3.0)) * FPS) + nf
                add_segment(with_caption(rfx(smart_edit.graded(split_frames(x["split"], n), lk, lks)), cap, n), trans)
            elif x["video"]:
                path, vd = prepare_clip(x)
                if cap.get("parts"):                  # 긴 영상에서 여러 구간 + 말한 내용 자막
                    parts = [(pa, min(pb, vd - 0.05)) for pa, pb in cap["parts"]]
                else:
                    st = cap.get("start", "auto" if CFG.get("auto_moment") else None)
                    auto = st == "auto"
                    st = None if auto else st
                    sec = on_beat(max(1.0, min(cap.get("sec", CLIP_SEC), vd - 0.4 - (st or 0))))
                    if auto:                          # 선명하고 얼굴 나온, 컷을 넘지 않는 구간 자동 선택
                        # 슬로모션이면 실제로 쓰는 원본 길이(sec/배수)로 고른다(통합 시험: 4초 창을 골라 앞 1초만 써서 점프 순간을 놓침)
                        st = smart_edit.best_start(path, sec / float(cap.get("slowmo") or 1), vd)
                    st = max(0.0, vd / 2 - sec / 2) if st is None else st
                    parts = [(st, st + sec)]
                if cap.get("_hud") and cap["_hud"]["t0"] is not None:   # 영상 시계 = 파일 시각 + 쓰는 구간 시작초
                    cap = dict(cap, _hud=dict(cap["_hud"], t0=cap["_hud"]["t0"] + parts[0][0], fps=FPS * float(cap.get("slowmo") or 1)))
                if cap.get("trim_silence"):            # auto-editor: 말소리 있는 부분만 남겨 parts로(원본 시각 그대로 → subs 유지)
                    sp = [q for a0, b0 in parts for q in pro_edit.speech_parts(FF, path, a0, b0)]
                    print(f"\n  침묵 잘라내기 {nm}: {len(parts)}구간 → 말소리 {len(sp)}구간")
                    parts = sp or parts
                for pi, (st, en) in enumerate(parts):
                    sec = on_beat(en - st)
                    n = int(round(sec * FPS)) + nf
                    slow = cap.get("slowmo")
                    if slow:                          # RIFE 슬로모션: 원본 sec/slow초를 slow배로 늘림, 원본 소리는 뺌(음악만)
                        spath, how = pro_edit.slowmo_clip(FF, path, st, n / FPS / slow + 0.1, int(slow), f"_slow_{count}_{pi}.mp4")
                        print(f"\n  슬로모션 {nm} x{slow} ({how})")
                        fr = rfx(smart_edit.graded(clip_frames(spath, 0, n), lk, lks))
                        if cap.get("rec", False):
                            fr = with_rec(fr)
                        add_segment(with_caption(fr, cap if pi == 0 else {}, n), trans if pi == 0 else "dissolve")
                        os.remove(spath)
                        continue
                    aud = extract_audio(path, st, n / FPS, f"_aud/{count:03d}_{pi}.npy")
                    if aud:
                        CLIP_AUDIO.append((nwritten / FPS, aud, cap.get("vol", 1.0), cap.get("speech", False),
                                           cap.get("denoise", cap.get("speech", False) and CFG.get("denoise", True))))
                    FIT_ZOOM[0] = float(cap.get("fit_zoom", CFG.get("vert_fit_zoom", 1.0)))
                    stab = cap.get("stab", CFG.get("stabilize", False))
                    if stab == "auto":                # 흔들림 측정 후 3 이상이면 보정
                        stab = smart_edit.shakiness(path, st, n / FPS) > 3
                    if stab:                          # vid.stab 2단계 보정(소리는 원본 그대로)
                        spath, sst = smart_edit.stabilize(FF, path, st, n / FPS, f"_stab_{count}_{pi}.mp4")
                        fr = clip_frames(spath, sst, n)
                    else:
                        spath, fr = None, clip_frames(path, st, n)
                    fz = cap.get("freeze") if pi == 0 else None
                    if fz:                            # 영상 멈추고 낙서(텔레스트레이터): 읽는 프레임을 줄이고 멈춘 만큼 채움
                        hold = int(round(float(fz.get("hold", 1.5)) * FPS))
                        fr = scribble_fx.freeze_frames(clip_frames(spath or path, sst if spath else st, n - hold),
                                                       int(round(float(fz.get("at", 1.0)) * FPS)), hold)
                    fr = pfx(rfx(smart_edit.graded(fr, lk, lks)), n)
                    if cap.get("rec", CFG.get("rec", True) and not rf and not pol):
                        fr = with_rec(fr)
                    if cap.get("subs"):
                        fr = timed_subs(fr, cap["subs"], st, n, cap.get("karaoke", False))
                    add_segment(with_caption(fr, cap if pi == 0 else {}, n), trans if pi == 0 else "dissolve")
                    if spath:
                        os.remove(spath)
                os.remove(path)
            else:
                img, portrait = load_photo(x, cap.get("frame", False))
                n = int(on_beat(cap.get("sec", PHOTO_SEC)) * FPS) + nf
                cap = resolve_spot(cap, img, portrait)
                if rf and cap.get("spot") and not isinstance((caption_for(x) or {}).get("spot"), list):
                    cap = dict(cap, spot=ref_spot(cap["spot"]))   # auto로 찾은 좌표도 액자 크기로
                pidx = 0 if cap.get("spot") else i
                frames = photo_frames(img, pidx, n, portrait)
                if cap.get("blur"):                   # --faces 미리보기 번호로 얼굴 가리기(가장 확실한 방법)
                    frames = pro_edit.blur_faces(frames, cap["blur"])
                kin = cap.get("kinetic")
                behind = isinstance(kin, dict) and kin.get("behind")
                if cap.get("pop_out") or behind:      # rembg로 사람 마스크 → 사진과 똑같이 줌·이동
                    m = pro_edit.person_mask(img)
                    m3 = np.repeat((m * 255).astype(np.uint8)[..., None], 3, 2)
                    if behind:
                        cap = dict(cap)
                        cap["kinetic"] = dict(kin, _masks=[cv2.resize(mf[..., 0], (480, 270)) for mf in photo_frames(m3, pidx, n, portrait)])
                    if cap.get("pop_out"):
                        frames = pro_edit.pop_out(frames, (mf[..., 0].astype(np.float32) / 255 for mf in photo_frames(m3, pidx, n, portrait)), n)
                add_segment(with_caption(pfx(rfx(smart_edit.graded(frames, lk, lks)), n), cap, n), trans)
            count += 1
            print(f"\r{count} items", end="", flush=True)

    if not QUICK and "--day" not in sys.argv:
        credits = CFG.get("credits", ["# 고맙습니다"])
        if lottie_fx.used() and CFG.get("lottie_credit", False):   # 2026-11-15 사용자 요청으로 화면에서는 뺌(출처는 영상 설명란용 txt로)
            credits = list(credits) + [""] + list(lottie_fx.CREDIT)
        used_open = {os.path.basename(x["name"]) for x in pick_photos(12)}
        ends = [BY_NAME[m] for m in CFG.get("credit_photos", []) if m in BY_NAME] or pick_photos(6, used_open) or pick_photos(6)
        if not CFG.get("no_credits"):
            add_segment(credit_roll(ends, credits, CFG.get("credit_sec", 12.0)), "strips")
        if not CFG.get("no_final"):
            add_segment(final_card(card_bg("ending", plan[-1][2]), ENDING, ENDING_SUB, 4.0))
    add_segment(still(black, 1.0))
    while tail:
        emit(tail.popleft())
    proc.stdin.close(); proc.wait()
    dur = nwritten / FPS
    _plain = lambda v: {k: x for k, x in v.items() if not k.startswith("_")} if isinstance(v, dict) else v   # 마스크 등 내부 값은 빼고 저장
    json.dump({"captions": CAP_TL, "fx": [tuple(e[:3]) + (_plain(e[3]),) + tuple(e[4:]) for e in FX_TL], "sfx": SFX},
              open("_timeline.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"\nvideo {dur:.1f}s")
    if CFG.get("export_srt", True):             # 캡컷·파이널컷에서 고칠 수 있는 자막 파일
        srt = os.path.splitext(OUT)[0] + ".srt"
        print(f"자막 {capcut_export.write_srt(CAP_TL, srt, FPS)}개 -> {srt}")
    if MOTION is not None:                       # 투명 배경 모션 그래픽 클립 + 시간 목록
        n_mo = MOTION.close(os.path.join(MOTION.dir, "_목록.tsv"))
        print(f"모션 클립 {n_mo}개 -> {MOTION.dir}")


# ---- 8. 음악 + 영상 소리 + 효과음 ----
def sfx_wave(kind):
    t = np.arange(int(SR * {"pop": 0.18, "tick": 0.09, "ding": 1.2, "whoosh": 0.6, "boom": 0.7, "zoom": 0.35}[kind])) / SR
    rng = np.random.default_rng(5)
    if kind == "pop":
        f = 380 + 1500 * (t / t[-1]) ** 0.6
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 24)
    elif kind == "zoom":           # 뾰잉~
        f = 500 + 1800 * (t / t[-1]) ** 1.5
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / t[-1]) * 0.8
    elif kind == "tick":
        s = np.sin(2 * np.pi * 1400 * t) * np.exp(-t * 60) * 0.7
    elif kind == "ding":
        s = sum(np.sin(2 * np.pi * fr * t) * g for fr, g in [(1318.5, 1), (1975.5, .45), (2637, .3)]) * np.exp(-t * 3.2) * 0.55
    elif kind == "boom":           # 쿵! + 팡
        f = 120 * np.exp(-t * 6) + 45
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 5) * 1.3
        s += rng.standard_normal(len(t)) * np.exp(-t * 30) * 0.35
    else:
        nz = rng.standard_normal(len(t))
        out, y = np.zeros_like(nz), 0.0
        for i in range(len(nz)):
            c = 0.02 + 0.25 * np.sin(np.pi * i / len(nz)) ** 2
            y += c * (nz[i] - y); out[i] = y
        s = out * np.sin(np.pi * t / t[-1]) ** 1.5 * 2.2
    fade = min(len(s) // 10, 200)
    s[:fade] *= np.linspace(0, 1, fade)
    return s.astype(np.float32)


def mix_audio(dur):
    env = dict(os.environ, BGM_BPM=str(BPM))
    if "--remix" in sys.argv and os.path.exists("_marks.json"):   # 다시 섞기는 챕터 정보를 모르므로 전에 저장한 것을 그대로 씀
        _old = json.load(open("_marks.json", encoding="utf-8"))
        MUSIC_CHAPTERS[:] = [tuple(x) for x in _old.get("chapters", [])]
    json.dump({"drops": DROPS, "chapters": MUSIC_CHAPTERS, "genre": CFG.get("music_genre", "pop_rock"),
               "music_by_chapter": CFG.get("music_by_chapter", {}), "seed": CFG.get("music_seed", 7),
               "ai_prompt_by_chapter": CFG.get("ai_prompt_by_chapter", {})},
              open("_marks.json", "w", encoding="utf-8"), ensure_ascii=False)
    if CFG.get("music") == "none" and not (CFG.get("music_file") and os.path.exists(CFG["music_file"])):   # 음악 없이(효과음·현장음만) — 수노 곡을 기다릴 때
        with wave.open("_bgm.wav", "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes(np.zeros((int(dur * SR) + SR, 2), np.int16).tobytes())
    elif CFG.get("music_file") and os.path.exists(CFG["music_file"]):   # 직접 만든 음원(수노 등): 길이에 맞춰 반복·끝 3초 페이드아웃
        subprocess.run([FF, "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", CFG["music_file"], "-t", f"{dur:.2f}",
                        "-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0, dur - 3):.2f}:d=3,loudnorm=I=-16", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", "_bgm.wav"], check=True)
        print("음원 사용:", CFG["music_file"])
    else:
        gen = CFG.get("music", "gen_music_hype.py")
        r = subprocess.run([sys.executable, os.path.join(here, gen), f"{dur:.2f}", "_bgm.wav", "_marks.json"], env=env)
        if r.returncode != 0 and gen != "gen_music_hype.py":   # 작곡 도구(FluidSynth 등)가 없으면 기본 합성 BGM으로
            print(f"  ⚠ {gen} 실패 → gen_music_hype.py로 대신 만듭니다(설치 안내는 SKILL.md '추가 도구')")
            subprocess.run([sys.executable, os.path.join(here, "gen_music_hype.py"), f"{dur:.2f}", "_bgm.wav", "_marks.json"], check=True, env=env)
        elif r.returncode != 0:
            raise SystemExit("배경음악 생성 실패")
    with wave.open("_bgm.wav") as w:
        bgm = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32).reshape(-1, 2) / 32768
    total = len(bgm)
    duck = np.ones(total, np.float32)
    voice = np.zeros_like(bgm)
    for t0, path, vol, speech, *rest in CLIP_AUDIO:
        a = np.load(path)
        if rest and rest[0]:                    # 말소리 잡음 줄이기(noisereduce) — 바람·웅성거림
            a = finish.denoise(a, SR)
        rms = float(np.sqrt(np.mean(a ** 2)) + 1e-9)
        if rms < 10 ** (-50 / 20) or vol <= 0:
            continue
        a = np.clip(a * min(10 ** (-18 / 20) / rms, 8.0) * vol, -0.95, 0.95)
        f = min(int(0.25 * SR), len(a) // 4)
        env_ = np.ones(len(a), np.float32)
        env_[:f] = np.linspace(0, 1, f); env_[-f:] = np.linspace(1, 0, f)
        i0 = int(t0 * SR); i1 = min(total, i0 + len(a))
        voice[i0:i1] += a[:i1 - i0] * env_[:i1 - i0, None]
        duck[i0:i1] = np.minimum(duck[i0:i1], 0.10 if speech else 0.25)
    duck = np.convolve(duck, np.ones(int(0.35 * SR), np.float32) / int(0.35 * SR), mode="same")
    fx = np.zeros(total, np.float32)
    _w = {}
    for t0, kind in SFX:
        s = _w.setdefault(kind, sfx_wave(kind))
        i0 = int(t0 * SR); i1 = min(total, i0 + len(s))
        if i0 < total:
            fx[i0:i1] += s[:i1 - i0] * {"pop": 0.30, "tick": 0.18, "ding": 0.30, "whoosh": 0.22, "boom": 0.45, "zoom": 0.22}[kind]
    mix = bgm * duck[:, None] + voice + fx[:, None]
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix *= 0.80 / max(1e-6, np.abs(mix).max())
    with wave.open("_mix.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    final_wav = "_mix.wav"
    if CFG.get("loudness", -14) is not None:    # 유튜브·인스타 기준 음량(-14 LUFS)으로 맞춤
        before, after = finish.loudnorm(FF, "_mix.wav", "_mix_ln.wav", CFG.get("loudness", -14), sr=SR)
        print(f"음량 {before:.1f} → {after:.1f} LUFS")
        final_wav = "_mix_ln.wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", tmp, "-i", final_wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", OUT], check=True)
    print(f"clips {len(CLIP_AUDIO)}, sfx {len(SFX)}")
    print("done ->", os.path.abspath(OUT))


if "--remix" not in sys.argv:
    if QUICK or "--nomusic" in sys.argv:
        os.replace(tmp, OUT)
        print("->", OUT)
        sys.exit()
    json.dump({"dur": dur, "clip_audio": CLIP_AUDIO, "sfx": SFX, "drops": DROPS}, open("_audio_plan.json", "w", encoding="utf-8"))
    os.replace(tmp, "_video_only.mp4")
    tmp = "_video_only.mp4"
mix_audio(dur)
