"""신나는 배경음악 합성 (저작권 걱정 없음)
124 BPM 댄스팝: 4박 킥 + 2·4박 박수 + 하이햇 + 통통 튀는 베이스 + 엇박 코드 스탭 + 리드 멜로디
D - A - Bm - G 진행, 인트로 → (벌스 → 코러스 → 브레이크) 반복 → 아웃트로, 영상 길이에 맞춰 끝남.
사용법: python gen_music_upbeat.py <초> <출력.wav>
"""
import os, sys, wave
import numpy as np

SR = 44100
BPM = float(os.environ.get("BGM_BPM", 124))
BEAT = 60 / BPM
BAR = BEAT * 4
TOTAL = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
OUT = sys.argv[2] if len(sys.argv) > 2 else "bgm_upbeat.wav"
KEY = 2                                   # C → D
NBARS = max(8, int((TOTAL - 3) // BAR))
N = int(TOTAL * SR) + SR * 2
rng = np.random.default_rng(11)
drums = np.zeros((N, 2)); music = np.zeros((N, 2))


def hz(m):
    return 440 * 2 ** ((m + KEY - 69) / 12)


def add(bus, sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    n = min(len(sig), N - i)
    if n <= 0:
        return
    bus[i:i + n, 0] += sig[:n] * gain * np.sqrt(1 - pan) / 1.414 * 2 ** .5
    bus[i:i + n, 1] += sig[:n] * gain * np.sqrt(1 + pan) / 1.414 * 2 ** .5


def tt(sec):
    return np.arange(int(sec * SR)) / SR


# ---- 악기 ----
def kick():
    t = tt(0.35)
    f = 45 + 110 * np.exp(-t / 0.03)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.16)
    click = rng.normal(0, 1, len(t)) * np.exp(-t / 0.002) * 0.3
    return np.tanh((s + click) * 1.8)


def clap():
    t = tt(0.25)
    x = rng.normal(0, 1, len(t))
    x = x - np.concatenate([[0], x[:-1]]) * 0.6
    env = np.exp(-t / 0.07)
    for d in (0.0, 0.011, 0.022):               # 여러 번 겹친 박수 느낌
        env += np.where(t >= d, np.exp(-(t - d) / 0.006), 0) * 0.8
    body = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.05) * 0.3
    return x * env * 0.35 + body


def hat(open_=False):
    t = tt(0.25 if open_ else 0.05)
    x = rng.normal(0, 1, len(t))
    x = np.diff(np.diff(x, prepend=0), prepend=0)   # 고음만
    return x * np.exp(-t / (0.08 if open_ else 0.012)) * 0.5


def saw(f, t, nh=10):
    return sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, nh + 1))


def bass(m, dur):
    t = tt(dur)
    f = hz(m)
    s = saw(f, t, 6) * 0.5 + np.sin(2 * np.pi * f * t)
    return s * np.minimum(1, t / 0.005) * np.exp(-t / 0.18) * 0.6


_pl = {}


def pluck(m, dur=0.5):
    """코드 스탭용 밝은 플럭 (Karplus-Strong)"""
    key = (m, dur)
    if key in _pl:
        return _pl[key]
    P = int(SR / hz(m)); n = int(dur * SR)
    y = np.zeros(n + P + 1); y[:P + 1] = rng.uniform(-1, 1, P + 1)
    i = P + 1
    while i < len(y):
        j = min(i + P, len(y))
        y[i:j] = 0.497 * (y[i - P:j - P] + y[i - P - 1:j - P - 1]); i = j
    y = y[P + 1:]
    _pl[key] = y / (np.abs(y).max() + 1e-9)
    return _pl[key]


def lead(m, dur):
    t = tt(dur + 0.15)
    f = hz(m) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.2))   # 살짝 비브라토
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) + 0.35 * np.sin(3 * ph) + 0.18 * np.sin(5 * ph) + 0.25 * np.sin(2 * ph)
    env = np.minimum(1, t / 0.01) * np.where(t < dur, 1.0, np.exp(-(t - dur) / 0.05)) * (0.75 + 0.25 * np.exp(-t / 0.15))
    return s * env * 0.32


def pad(ms, dur):
    t = tt(dur)
    s = sum(saw(hz(m) * d, t, 5) for m in ms for d in (0.996, 1.004))
    e = np.minimum(1, t / 0.4) * np.minimum(1, (dur - t) / 0.4)
    return s * e / (2 * len(ms)) * 0.35


def riser(dur):
    t = tt(dur)
    x = rng.normal(0, 1, len(t))
    x = np.diff(x, prepend=0)
    return x * (t / dur) ** 2 * 0.35


K, CL, HC, HO = kick(), clap(), hat(), hat(True)
CHORDS = [(50, [62, 66, 69]), (45, [57, 61, 64]), (47, [59, 62, 66]), (43, [55, 59, 62])]   # (C 기준 → KEY로 D)
CHORDS = [(r - 2, [m - 2 for m in tri]) for r, tri in CHORDS]   # hz()가 KEY를 더하므로 C 기준으로 저장
MEL = [
    [(0, 72, .5), (.5, 76, .5), (1, 79, .5), (1.5, 76, .5), (2, 81, 1), (3, 79, .5), (3.5, 76, .5)],
    [(0, 74, .5), (.5, 79, .5), (1, 83, .5), (1.5, 79, .5), (2, 81, .75), (2.75, 79, .25), (3, 76, 1)],
    [(0, 76, .5), (.5, 72, .5), (1, 76, .5), (1.5, 79, .5), (2, 84, 1), (3, 81, .5), (3.5, 79, .5)],
    [(0, 77, .5), (.5, 76, .5), (1, 74, .5), (1.5, 72, .5), (2, 74, 1.5), (3.5, 79, .5)],
    [(0, 84, .75), (.75, 81, .25), (1, 79, .5), (1.5, 76, .5), (2, 79, .5), (2.5, 81, .5), (3, 84, 1)],
    [(0, 83, .5), (.5, 81, .5), (1, 79, .5), (1.5, 74, .5), (2, 79, 1), (3, 83, 1)],
    [(0, 84, .5), (.5, 83, .5), (1, 81, .5), (1.5, 79, .5), (2, 76, .5), (2.5, 79, .5), (3, 81, 1)],
    [(0, 79, .5), (.5, 77, .5), (1, 76, .5), (1.5, 74, .5), (2, 72, 2)],
]
BASS_PAT = [0, 0, 12, 0, 0, 12, 0, 7]     # 8분음표, 루트/옥타브/5도로 통통


def section(b):
    if b < 4:
        return "intro"
    if b >= NBARS - 4:
        return "outro"
    c = (b - 4) % 32
    return "verse" if c < 8 else "chorus" if c < 24 else "break"


kick_times = []
for b in range(NBARS):
    t0 = b * BAR
    root, tri = CHORDS[b % 4]
    sec = section(b)
    nxt = section(b + 1) if b + 1 < NBARS else "end"
    full = sec in ("verse", "chorus", "outro")
    # 드럼
    if full:
        for q in range(4):
            add(drums, K, t0 + q * BEAT, 0.95); kick_times.append(t0 + q * BEAT)
        for q in (1, 3):
            add(drums, CL, t0 + q * BEAT, 0.55, pan=0.05)
    if sec != "break":
        for e in range(16):
            if e % 4 == 2:
                add(drums, HO, t0 + e * BEAT / 4, 0.22, pan=0.3)
            elif sec == "chorus" or e % 2 == 0:
                add(drums, HC, t0 + e * BEAT / 4, 0.16 if e % 2 else 0.22, pan=-0.3)
    if sec == "intro" and b >= 2:
        for q in range(4):
            add(drums, K, t0 + q * BEAT, 0.6); kick_times.append(t0 + q * BEAT)
    # 베이스
    if full:
        for e, iv in enumerate(BASS_PAT):
            add(music, bass(root + iv, BEAT / 2), t0 + e * BEAT / 2, 0.55)
    # 엇박 코드 스탭
    if sec != "break":
        for q in range(4):
            for m in tri + [tri[0] + 12]:
                add(music, pluck(m, 0.45), t0 + q * BEAT + BEAT / 2, 0.11, pan=-0.2 if m % 2 else 0.2)
    # 패드 (브레이크·코러스)
    if sec in ("break", "chorus", "intro"):
        add(music, pad(tri, BAR + 0.2), t0, 0.5 if sec == "break" else 0.3)
    # 리드
    if sec in ("chorus", "break"):
        for bt, m, ln in MEL[b % 8]:
            add(music, lead(m if sec == "chorus" else m - 12, ln * BEAT * 0.95), t0 + bt * BEAT,
                1.0 if sec == "chorus" else 0.6, pan=0.05)
    # 전환 전 라이저 + 스네어 롤
    if nxt in ("chorus", "verse") and sec in ("intro", "break", "verse") and nxt != sec:
        add(drums, riser(BAR), t0, 0.6)
        for e in range(8):
            add(drums, CL, t0 + BAR / 2 + e * BEAT / 4, 0.12 + 0.05 * e)

# 엔딩: 코드 한 방 + 킥
tend = NBARS * BAR
root, tri = CHORDS[0]
add(drums, K, tend, 1.0)
add(music, pad(tri + [tri[0] + 12], max(0.5, TOTAL - tend)), tend, 0.6)
for m in tri + [tri[0] + 12, tri[1] + 12]:
    add(music, pluck(m, 2.5), tend, 0.15)
add(music, bass(root, 1.5), tend, 0.6)

# 사이드체인 펌핑: 킥이 칠 때 음악 버스를 살짝 눌렀다 놓음
env = np.ones(N)
for kt in kick_times:
    i = int(kt * SR); n = min(int(0.25 * SR), N - i)
    if n > 0:
        env[i:i + n] = np.minimum(env[i:i + n], 1 - 0.45 * np.exp(-np.arange(n) / SR / 0.07))
music *= env[:, None]

mix = drums * 0.9 + music
st = mix[:int(TOTAL * SR)]
fade = int(2.5 * SR)
st[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
st[:int(0.05 * SR)] *= np.linspace(0, 1, int(0.05 * SR))[:, None]
st = np.tanh(st / (np.abs(st).max() + 1e-9) * 1.6) / np.tanh(1.6) * 0.92   # 살짝 압축해 꽉 찬 소리
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st * 32767).astype(np.int16).tobytes())
print(f"{OUT}: {TOTAL:.1f}s, {NBARS} bars @ {BPM} BPM")
