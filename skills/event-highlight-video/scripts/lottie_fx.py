"""Lottie 애니메이션 스티커 (2026-10-15 추가) — 애프터 이펙트에서 Bodymovin으로 내보내는 표준 형식(Lottie JSON)을
영상 위에 움직이는 스티커로 얹는다. 렌더러: laggykiller/rlottie-python(LGPL-2.1, Samsung rlottie 기반).

- 기본 소스: Google "Noto Emoji Animation"(공식 문서: CC BY 4.0) — 처음 쓸 때 fonts.gstatic.com에서 받아 lottie/ 에 저장.
  CC BY 4.0이라 영상 크레딧에 출처를 넣어야 한다(make_video.py가 자동으로 넣음: CREDIT).
- 직접 받은 Lottie(.json, 예: LottieFiles 무료 애니메이션 — 각 사이트 라이선스 확인)도 경로로 쓸 수 있다.

captions: "lottie": "party" | {"name": "clap", "pos": [0.85, 0.22], "size": 260, "loop": true} | [여러 개]
"""
import os, json, functools, urllib.request
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "lottie")
FPS = 30
CREDIT = ["움직이는 이모지", "Google Noto Emoji Animation", "(CC BY 4.0)"]   # 크레딧 칸(760px)에 들어가게 줄 나눔

# 쓰기 쉬운 이름 → 유니코드(Noto 파일 이름)
EMOJI = {
    "party": "1f389", "confetti": "1f38a", "balloon": "1f388", "partying": "1f973", "laugh": "1f602", "rofl": "1f923",
    "heart": "2764_fe0f", "love": "1f60d", "clap": "1f44f", "thumbs": "1f44d", "fire": "1f525", "sparkle": "2728",
    "hundred": "1f4af", "star_struck": "1f929", "cry": "1f62d", "wow": "1f62e", "cool": "1f60e", "rocket": "1f680",
    "trophy": "1f3c6", "muscle": "1f4aa", "sun": "2600_fe0f", "rainbow": "1f308", "cake": "1f382", "camera": "1f4f8",
    "music": "1f3b6", "smile": "1f600", "wink": "1f609", "thinking": "1f914", "sleep": "1f634", "yum": "1f60b",
    "hug": "1f917", "raise_hands": "1f64c", "wave": "1f44b", "victory": "270c_fe0f", "check": "2705", "bulb": "1f4a1",
}
_uses = set()


def path_of(name):
    if os.path.isfile(name):
        return name
    cp = EMOJI.get(name, name)
    p = os.path.join(CACHE, cp + ".json")
    if not os.path.exists(p):
        os.makedirs(CACHE, exist_ok=True)
        url = f"https://fonts.gstatic.com/s/e/notoemoji/latest/{cp}/lottie.json"
        with urllib.request.urlopen(url, timeout=30) as r:
            data = r.read()
        json.loads(data)                                    # 정상 JSON인지 확인 후 저장
        open(p, "wb").write(data)
    _uses.add("noto")
    return p


@functools.lru_cache(maxsize=48)
def frames(name, size):
    """30fps로 다시 뽑은 프레임 레이어 [(rgb float32, alpha float32[...,1])]."""
    import rlottie_python as R
    data = open(path_of(name), encoding="utf-8").read()       # 한글 경로에서도 되게 파일 내용을 넘김
    a = R.LottieAnimation.from_data(data)
    total, fps = a.lottie_animation_get_totalframe(), a.lottie_animation_get_framerate() or 30
    n = max(1, int(round(total / fps * FPS)))
    out = []
    for k in range(n):
        im = a.render_pillow_frame(frame_num=min(total - 1, int(k * fps / FPS)), width=size, height=size)
        arr = np.asarray(im.convert("RGBA")).astype(np.float32)
        out.append((arr[..., :3], arr[..., 3:] / 255.0))
    return tuple(out)


def layer(spec, k):
    fr = frames(spec["name"], int(spec.get("size", 240)))
    if spec.get("loop", True):
        return fr[k % len(fr)]
    return fr[min(k, len(fr) - 1)]


def specs(v, idx):
    """captions 값 → 표준 spec 목록. 위치를 안 주면 위쪽 오른쪽/왼쪽을 번갈아."""
    items = v if isinstance(v, list) else [v]
    out = []
    for j, it in enumerate(items):
        sp = {"name": it} if isinstance(it, str) else dict(it)
        if "pos" not in sp:
            right = (idx + j) % 2 == 0
            sp["pos"] = [0.86 if right else 0.14, 0.24]
        out.append(sp)
    return out


def used():
    return bool(_uses)
