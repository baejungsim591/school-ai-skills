"""유튜브 썸네일 자동 만들기 (2026-10-15 추가). 작업 폴더(captions.json 있는 곳)에서 실행.

python thumbnail.py [--title "큰 제목"] [--sub "작은 글씨"] [--n 3] [--pick 파일명1,파일명2]

1. captions.json의 only 목록(없으면 전체 사진)에서 얼굴 수·얼굴 크기·선명도로 점수를 매겨 좋은 사진 후보를 고른다.
   (--pick 으로 직접 고를 수도 있다)
2. 사진마다 사람을 오려내(rembg) 흰 테두리를 두르고 살짝 크게, 배경은 어둡고 흐리게.
3. 굵은 큰 제목(테두리)을 사람이 적은 쪽에 넣는다. → _thumb_1.jpg … (1280x720, 2MB 이하)
※ 학생 얼굴이 크게 나오므로 공개 전에 초상권 동의를 확인한다.
"""
import io, os, sys, json, zipfile
import numpy as np, cv2
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageFilter
import pillow_heif

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smart_edit, pro_edit

pillow_heif.register_heif_opener()
TW, TH = 1280, 720
FONT = __import__("os").path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts/BMDOHYEON_ttf.ttf")  # 도현체 고정
ACCENTS = [(255, 214, 0), (255, 94, 98), (0, 200, 220)]


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def cover(im, w, h):
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))


def load_items():
    cfg = json.load(open("captions.json", encoding="utf-8")) if os.path.exists("captions.json") else {}
    src = os.path.abspath(cfg.get("src_dir", "."))
    items = {os.path.basename(x["name"]): x for x in json.load(open(os.path.join(src, "index.json"), encoding="utf-8"))}
    zips = {}

    def open_image(x):
        if x.get("zip"):
            z = zips.setdefault(x["zip"], zipfile.ZipFile(x["zip"] if os.path.isabs(x["zip"]) else os.path.join(src, x["zip"])))
            data = z.read(x["name"])
        else:
            data = open(os.path.join(src, x["name"]), "rb").read()
        return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")

    names = [n for day in cfg.get("only", {}).values() for e in day for n in (e if isinstance(e, list) else [e])]
    names = [n for n in (names or items) if n in items and not items[n].get("video")]
    return cfg, items, names, open_image


def score(rgb):
    H = rgb.shape[0]
    faces = [f for f in smart_edit.detect_faces(rgb) if f["h"] > H * 0.08]
    if not faces:
        return 0.0, faces
    sharp = np.log1p(cv2.Laplacian(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var())
    big = max(f["h"] for f in faces) / H
    return min(len(faces), 4) * 1.0 + min(big, 0.4) * 6 + sharp * 0.4, faces


def text_layer(lines, size, color):
    f = ImageFont.truetype(FONT, size)
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    w = int(max(d.textlength(l, font=f) for l in lines)) + 40
    h = int(len(lines) * size * 1.15) + 40
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        dr.text((20, 14 + i * size * 1.15), l, font=f, fill=color + (255,), stroke_width=max(6, size // 9), stroke_fill=(15, 15, 25, 255))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 160), mask=im.split()[3])
    out = Image.new("RGBA", (w + 12, h + 12), (0, 0, 0, 0))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)), (10, 10))
    out.alpha_composite(im, (0, 0))
    return out


def make(rgb, faces, title, sub, accent):
    base = Image.fromarray(rgb)
    bgimg = np.asarray(cover(base, TW, TH))
    m = pro_edit.person_mask(bgimg)
    bg = cv2.GaussianBlur(bgimg, (0, 0), 7)
    bg = (bg.astype(np.float32) * 0.5).astype(np.uint8)
    s = 1.07                                                   # 사람은 7% 크게, 아래쪽 기준
    M = cv2.getRotationMatrix2D((TW / 2, TH), 0, s)
    fg = cv2.warpAffine(bgimg, M, (TW, TH), borderMode=cv2.BORDER_REFLECT)
    mm = cv2.warpAffine(m, M, (TW, TH))
    ring = cv2.GaussianBlur(cv2.dilate((mm > 0.5).astype(np.uint8), np.ones((17, 17), np.uint8)).astype(np.float32), (0, 0), 1.5)[..., None]
    out = bg * (1 - ring) + 255 * ring
    out = out * (1 - mm[..., None]) + fg * mm[..., None]
    img = Image.fromarray(out.astype(np.uint8)).convert("RGBA")
    words = title.split()
    lines = [title] if len(title) <= 8 or len(words) < 2 else [" ".join(words[:len(words) // 2]), " ".join(words[len(words) // 2:])]
    size = 150 if max(len(l) for l in lines) <= 6 else 120
    tl = text_layer(lines, size, (255, 255, 255))
    while tl.width > TW * 0.62 and size > 60:
        size -= 10
        tl = text_layer(lines, size, (255, 255, 255))
    st = text_layer([sub], 64, accent) if sub else None
    bw, bh = max(tl.width, st.width if st else 0), tl.height + (st.height - 6 if st else 0)
    # 네 귀퉁이 중 얼굴(넉넉히 키운 상자)과 가장 적게 겹치는 곳에 제목. 비기면 사람 마스크가 적은 곳
    fboxes = [(f["x"] - f["w"] * 0.4, f["y"] - f["h"] * 0.6, f["x"] + f["w"] * 1.4, f["y"] + f["h"] * 1.3)
              for f in smart_edit.detect_faces(bgimg) if f["h"] > TH * 0.06]
    best = None
    for left in (True, False):
        for top in (True, False):
            x = 40 if left else TW - bw - 40
            y = 50 if top else TH - bh - 50
            ov = sum(max(0, min(x + bw, b[2]) - max(x, b[0])) * max(0, min(y + bh, b[3]) - max(y, b[1])) for b in fboxes)
            key = (ov, float(mm[int(y):int(y + bh), int(x):int(x + bw)].mean()), 0 if top else 1)
            if best is None or key < best[0]:
                best = (key, x, y, left)
    _, x, y, left = best
    img.alpha_composite(tl, (int(x), int(y)))
    if st:
        sx = x + 6 if left else x + bw - st.width - 6
        img.alpha_composite(st, (int(sx), int(y + tl.height - 6)))
    bar = Image.new("RGBA", (TW, 14), accent + (255,))
    img.alpha_composite(bar, (0, TH - 14))
    return img.convert("RGB")


def main():
    cfg, items, names, open_image = load_items()
    title = opt("--title", cfg.get("title", "우리들의 이야기"))
    sub = opt("--sub", cfg.get("subtitle", ""))
    n = int(opt("--n", 3))
    if opt("--pick"):
        picks = opt("--pick").split(",")
    else:
        scored = []
        for nm in names:
            im = open_image(items[nm]); im.thumbnail((1280, 1280))
            rgb = np.asarray(im)
            if rgb.shape[1] < rgb.shape[0] * 1.2:              # 세로 사진은 썸네일에 안 맞음
                continue
            sc, faces = score(rgb)
            scored.append((sc, nm))
        scored.sort(reverse=True)
        picks = [nm for _, nm in scored[:n]]
        print("후보 점수:", [(nm, round(sc, 2)) for sc, nm in scored[:n]])
    for i, nm in enumerate(picks[:n]):
        im = open_image(items[nm]); im.thumbnail((2400, 2400))
        out = make(np.asarray(im), None, title, sub, ACCENTS[i % len(ACCENTS)])
        path = f"_thumb_{i + 1}.jpg"
        out.save(path, quality=90)
        print(f"{path} ← {nm} ({os.path.getsize(path) // 1024}KB)")


if __name__ == "__main__":
    main()
