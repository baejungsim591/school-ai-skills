"""완성된 가로 영상(1920x1080) → 인스타 릴스·유튜브 쇼츠용 세로 영상(1080x1920). (2026-10-15 추가)

python vertical.py 완성본.mp4 [세로본.mp4] [--mode track|fit] [--title "제목"]

- track(기본): 얼굴을 따라가며 4:5로 잘라 화면 가운데 크게. 장면이 바뀌면 바로 따라가고, 같은 장면 안에서는
  부드럽게 움직인다(얼굴 검출: OpenCV Zoo YuNet). 원래 영상 아래쪽 자막 줄은 따로 떼어 화면 아래에 다시 붙인다.
- fit: 가로 화면 전체를 그대로 가운데 두고 위아래는 흐린 배경(아무것도 잘리지 않음).
- 위쪽에는 제목(--title, 없으면 captions.json의 title)을 넣는다. 소리는 원본 그대로.
"""
import os, sys, json, subprocess
import numpy as np, cv2
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smart_edit

FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 1920, 1080            # 원본
VW, VH = 1080, 1920          # 세로
SUB_Y0, SUB_Y1, SUB_X0, SUB_X1 = 880, 1080, 230, 1690   # 원본에서 자막 줄 영역(따로 떼어 아래에 붙임)
CROP_H = SUB_Y0                # 본 화면은 자막 줄 위쪽만 잘라 씀(자막이 두 번·잘려서 나오지 않게)
CROP_W = int(CROP_H * 4 / 5)   # 4:5 → 704x880
MAIN_Y, MAIN_H = 300, 1350     # 세로 화면에서 본 화면 위치(1080x1350)
FONT = __import__("os").path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts/BMDOHYEON_ttf.ttf")  # 도현체 고정


def title_layer(text):
    im = Image.new("RGBA", (VW, 260), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    size = 84
    while size > 40 and d.textlength(text, font=ImageFont.truetype(FONT, size)) > VW - 120:
        size -= 4
    f = ImageFont.truetype(FONT, size)
    tw = d.textlength(text, font=f)
    d.text(((VW - tw) / 2, 130 - size * 0.6), text, font=f, fill=(255, 255, 255, 255), stroke_width=max(4, size // 12),
           stroke_fill=(20, 20, 30, 255))
    a = np.asarray(im).astype(np.float32)
    return a[..., :3], a[..., 3:] / 255


def paste(dst, rgb, a, y):
    h = a.shape[0]
    roi = dst[y:y + h].astype(np.float32)
    dst[y:y + h] = (roi * (1 - a) + rgb * a).astype(np.uint8)


def face_x(frame, prev_x):
    """화면에서 따라갈 x 중심: 얼굴이 있으면 큰 얼굴들의 가중 평균, 없으면 그대로."""
    faces = [f for f in smart_edit.detect_faces(frame, 0.7, 960) if f["h"] > H * 0.07]
    if not faces:
        return prev_x
    # 얼굴마다 그 얼굴을 가운데 둔 창을 후보로 놓고, 창 안에 온전히 들어오는 얼굴 면적이 가장 큰 창을 고른다
    # (가족사진처럼 양 끝에 얼굴이 흩어져 있을 때 평균을 내면 빈 가운데를 잡기 때문)
    best, best_x = -1.0, prev_x
    for c in faces[:6]:
        cx = float(np.clip(c["x"] + c["w"] / 2, CROP_W / 2, W - CROP_W / 2))
        x0, x1 = cx - CROP_W / 2, cx + CROP_W / 2
        inside = [f for f in faces if f["x"] >= x0 and f["x"] + f["w"] <= x1] or [c]   # 창 끝에 걸린 큰 얼굴은 그 얼굴만
        score = sum(f["w"] * f["h"] for f in inside)
        if score > best:
            best = score
            xs = [f["x"] + f["w"] / 2 for f in inside]
            best_x = float(np.clip((min(xs) + max(xs)) / 2, CROP_W / 2, W - CROP_W / 2))
    return best_x


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = lambda k, d=None: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    src = args[0]
    out = args[1] if len(args) > 1 else os.path.splitext(src)[0] + "_세로.mp4"
    mode = opt("--mode", "track")
    title = opt("--title")
    if title is None and os.path.exists("captions.json"):
        title = json.load(open("captions.json", encoding="utf-8")).get("title", "")
    tl = title_layer(title) if title else None

    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tmp = out + ".video.mp4"
    enc = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}",
                            "-r", f"{fps}", "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                            "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    cx, target, prev_small, i = W / 2, W / 2, None, 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        f = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        small = cv2.resize(f, (160, 90)).astype(np.int16)
        cut = prev_small is not None and np.abs(small - prev_small).mean() > 28     # 장면 전환
        prev_small = small
        if mode == "track":
            if i % 3 == 0 or cut:
                target = face_x(f, W / 2 if cut else target)
            cx = target if cut else cx + (target - cx) * 0.08                       # 같은 장면 안에서는 부드럽게
            cx = float(np.clip(cx, CROP_W / 2, W - CROP_W / 2))
        # 배경: 같은 프레임을 크게 흐리고 어둡게
        bg = cv2.resize(f[:, int(W / 2 - H * 9 / 32):int(W / 2 + H * 9 / 32)], (VW // 4, VH // 4))
        bg = cv2.resize(cv2.GaussianBlur(bg, (0, 0), 6), (VW, VH))
        canvas = (bg.astype(np.float32) * 0.55).astype(np.uint8)
        if mode == "track":
            x0 = int(round(cx - CROP_W / 2))
            main_img = cv2.resize(f[:CROP_H, x0:x0 + CROP_W], (VW, MAIN_H), interpolation=cv2.INTER_CUBIC)
            canvas[MAIN_Y:MAIN_Y + MAIN_H] = main_img
            # 원본 자막 줄을 떼어 아래에 붙임(자막이 잘리지 않게). 위아래 가장자리는 부드럽게
            strip = f[SUB_Y0:SUB_Y1, SUB_X0:SUB_X1]
            sh = int(strip.shape[0] * VW / strip.shape[1])
            strip = cv2.resize(strip, (VW, sh), interpolation=cv2.INTER_AREA)
            y = MAIN_Y + MAIN_H + 20
            m = np.ones((sh, 1, 1), np.float32)
            e = max(1, sh // 6)
            m[:e, 0, 0] = np.linspace(0, 1, e); m[-e:, 0, 0] = np.linspace(1, 0, e)
            canvas[y:y + sh] = (canvas[y:y + sh] * (1 - m) + strip * m).astype(np.uint8)
        else:
            fh = int(H * VW / W)
            canvas[(VH - fh) // 2:(VH - fh) // 2 + fh] = cv2.resize(f, (VW, fh), interpolation=cv2.INTER_AREA)
        if tl is not None:
            paste(canvas, tl[0], tl[1], 40)
        enc.stdin.write(canvas.tobytes())
        i += 1
        if i % 300 == 0:
            print(f"\r{i}/{n}", end="", flush=True)
    cap.release(); enc.stdin.close(); enc.wait()
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", tmp, "-i", src, "-map", "0:v", "-map", "1:a?", "-c:v", "copy",
                    "-c:a", "copy", "-shortest", out], check=True)
    os.remove(tmp)
    print(f"\n세로 영상 → {out} ({i} frames, mode={mode})")


if __name__ == "__main__":
    main()
