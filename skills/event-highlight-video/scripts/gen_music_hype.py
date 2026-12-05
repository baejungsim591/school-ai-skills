"""더 신나는 배경음악 합성 (저작권 걱정 없음) — EDM/케이팝 느낌 120BPM
E - B - C#m - A (I-V-vi-IV) 진행. 슈퍼쏘 코드 + 옥타브 베이스 + 16분 하이햇 + 훅 멜로디.
영상 속 '드롭 지점'(예: DAY 카드) 4마디 전부터 스네어 롤·라이저로 끌어올렸다가 그 순간 빵 터진다.

사용법: python gen_music_hype.py <초> <출력.wav> [marks.json]
  marks.json: {"drops": [초, ...]}   (없으면 16마디마다 드롭)
BPM은 환경변수 BGM_BPM (기본 120) — 사진 2초 = 1마디로 컷과 박자가 맞도록.
"""
import json, os, sys, wave
import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
BPM = float(os.environ.get("BGM_BPM", 120))
BEAT = 60 / BPM
BAR = BEAT * 4
TOTAL = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
OUT = sys.argv[2] if len(sys.argv) > 2 else "bgm_hype.wav"
MARKS = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 else {}
N = int((TOTAL + 3) * SR)
rng = np.random.default_rng(7)
bus = {k: np.zeros(N) for k in ("kick", "drums", "bass", "sawhi", "sawlo", "pad", "arp", "lead", "fx")}


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def add(name, sig, t, gain=1.0):
    i = int(round(t * SR))
    if i >= N or i < 0:
        return
    n = min(len(sig), N - i)
    bus[name][i:i + n] += sig[:n] * gain


def tt(sec):
    return np.arange(max(1, int(sec * SR))) / SR


def env(sec, a=0.005, d=0.1, s=0.7, r=0.05):
    t = tt(sec)
    e = np.where(t < a, t / a, s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rn = int(r * SR)
    if rn and len(e) > rn:
        e[-rn:] *= np.linspace(1, 0, rn)
    return e


def lp(x, fc, order=2):
    return sosfilt(butter(order, min(fc, SR / 2 - 100) / (SR / 2), "low", output="sos"), x)


def hp(x, fc, order=2):
    return sosfilt(butter(order, fc / (SR / 2), "high", output="sos"), x)


def saw(f, sec, ph=0.0):
    return 2 * ((f * tt(sec) + ph) % 1) - 1


def supersaw(m, sec):
    f = hz(m)
    return sum(saw(f * (1 + d), sec, rng.random()) for d in (-0.012, -0.007, -0.003, 0, 0.003, 0.007, 0.012)) / 4


# ---- 드럼 ----
def kick():
    t = tt(0.4)
    f = 48 + 110 * np.exp(-t * 28)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
    s[:120] += rng.standard_normal(120) * np.linspace(0.6, 0, 120)
    return np.tanh(s * 1.6)


def clap():
    s = np.zeros(int(0.25 * SR))
    for k, off in enumerate((0, 0.011, 0.022)):
        i = int(off * SR)
        n = len(s) - i
        s[i:] += rng.standard_normal(n) * np.exp(-np.arange(n) / SR * (60 if k < 2 else 18))
    return hp(lp(s, 5000), 900) * 1.3


def snare():
    t = tt(0.22)
    s = rng.standard_normal(len(t)) * np.exp(-t * 22) + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.8
    return hp(s, 200)


def hat(open_=False):
    t = tt(0.25 if open_ else 0.05)
    return hp(rng.standard_normal(len(t)), 7500) * np.exp(-t * (14 if open_ else 90))


def crash():
    t = tt(2.0)
    return hp(rng.standard_normal(len(t)), 5000) * np.exp(-t * 2.2)


def riser(sec):
    t = tt(sec)
    nz = rng.standard_normal(len(t))
    out = np.zeros_like(nz)
    for q in range(8):                       # 구간별로 점점 높아지는 대역 → 쉬익~ 올라가는 소리
        a, b = q * len(t) // 8, (q + 1) * len(t) // 8
        out[a:b] = hp(nz[a:b], 400 + 900 * q)
    sweep = np.sin(2 * np.pi * np.cumsum(200 + 1800 * (t / sec) ** 2) / SR) * 0.25
    return (out + sweep) * (t / sec) ** 2


def impact():
    t = tt(1.5)
    f = 30 + 70 * np.exp(-t * 8)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.5) * 1.2


K, CL, SN, HC, HO, CR = kick(), clap(), snare(), hat(), hat(True), crash()

# ---- 코드 진행 ----
ROOTS = [40, 35, 37, 33]                     # E2 B1 C#2 A1
TRIADS = [[64, 68, 71], [59, 63, 66], [61, 64, 68], [57, 61, 64]]
HOOK = [
    [(0, 76, .5), (.5, 76, .5), (1, 78, .5), (1.5, 80, 1), (2.5, 78, .5), (3, 76, 1)],
    [(0, 75, .5), (.5, 75, .5), (1, 76, .5), (1.5, 78, 1), (2.5, 75, .5), (3, 71, 1)],
    [(0, 73, .5), (.5, 76, .5), (1, 80, .5), (1.5, 81, 1), (2.5, 80, .5), (3, 78, 1)],
    [(0, 76, .5), (.5, 73, .5), (1, 76, .5), (1.5, 78, 1.5), (3, 80, .5), (3.5, 83, .5)],
]


def lead_note(m, sec):
    t = tt(sec)
    f = hz(m) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t / 0.2, 0, 1))
    ph = np.cumsum(f) / SR
    sq = np.sign(np.sin(2 * np.pi * ph)) * 0.5 + (2 * (ph % 1) - 1) * 0.5
    return sq * env(sec, 0.005, 0.15, 0.75, 0.04)


def pluck(m, sec=0.18):
    t = tt(sec)
    return (saw(hz(m), sec) * 0.6 + np.sin(2 * np.pi * hz(m) * t)) * np.exp(-t * 18)


# ---- 섹션 배치: 드롭 지점에 정확히 맞춤 ----
# 컷은 박자(0.5초) 단위라 드롭이 마디 중간에 올 수 있음 → 빌드업 앞에 1~3박짜리 '짧은 마디'를 넣어 드롭을 정확히 맞춘다
drops = sorted(d for d in (MARKS.get("drops") or [BAR * 5 + i * BAR * 16 for i in range(int(TOTAL // (BAR * 16)) + 1)])
               if BAR <= d < TOTAL - BAR * 2)
bars = []            # (시작초, 박 수, 섹션, 빌드 단계)
t, since = 0.0, 99
for d in drops:
    avail = d - t
    nb = int(avail // BAR + 1e-6)
    r = round((avail - nb * BAR) / BEAT) * BEAT
    nbuild = min(4, nb)
    for i in range(nb - nbuild):
        sec = "drop" if since < 8 else ("intro" if t < BAR * 2 else "groove")
        bars.append((t, 4, sec, 0)); t += BAR; since += 1
    if r > 1e-6:
        bars.append((t, int(round(r / BEAT)), "pickup", 0)); t += r
    for i in range(nbuild):
        bars.append((t, 4, "build", 4 - nbuild + i)); t += BAR
    since = 0
while t < TOTAL - 1e-6:
    bars.append((t, 4, "drop" if since < 8 else "groove", 0)); t += BAR; since += 1
for j in range(max(0, len(bars) - 3), len(bars)):
    bars[j] = (bars[j][0], bars[j][1], "outro", 0)
NBARS = len(bars)

kick_times = []
ci = -1
for bi, (t0, nbt, sec, k_in) in enumerate(bars):
    if sec != "pickup":
        ci = (ci + 1) % 4
    root, tri = ROOTS[ci], TRIADS[ci]
    blen = nbt * BEAT
    nxt = bars[bi + 1][2] if bi + 1 < len(bars) else "end"
    last_of_build = sec == "build" and nxt == "drop"
    if sec in ("drop", "groove"):
        for q in range(4):
            add("kick", K, t0 + q * BEAT, 1.0); kick_times.append(t0 + q * BEAT)
        for q in (1, 3):
            add("drums", CL, t0 + q * BEAT, 0.55)
            add("drums", SN, t0 + q * BEAT, 0.35 if sec == "drop" else 0.2)
        for e in range(16 if sec == "drop" else 8):
            step = BEAT / 4 if sec == "drop" else BEAT / 2
            add("drums", HC, t0 + e * step, 0.16 + 0.06 * (e % 2 == 0))
        for q in range(4):
            add("drums", HO, t0 + q * BEAT + BEAT / 2, 0.22)
        for e in range(8):                                     # 옥타브 튀는 베이스
            m = root + (12 if e % 2 else 0)
            s_ = lp(saw(hz(m), BEAT / 2 * 0.9), 900 if sec == "groove" else 1400) * env(BEAT / 2 * 0.9, 0.003, 0.12, 0.5, 0.02)
            add("bass", s_, t0 + e * BEAT / 2, 0.7)
        if sec == "drop":
            for m in tri + [tri[0] + 12]:
                add("sawhi", supersaw(m, BAR) * env(BAR, 0.01, 0.4, 0.8, 0.05), t0, 0.28)
            for bt, m, ln in HOOK[ci]:
                add("lead", lead_note(m, ln * BEAT * 0.95), t0 + bt * BEAT, 0.42)
        else:
            for q in range(4):                                 # 엇박 코드 스탭
                for m in tri:
                    add("sawlo", supersaw(m, 0.16) * env(0.16, 0.003, 0.08, 0.3, 0.03), t0 + q * BEAT + BEAT / 2, 0.3)
            if (bi // 4) % 2 == 1:                             # 그루브 후반엔 훅을 한 옥타브 아래로 살짝
                for bt, m, ln in HOOK[ci]:
                    add("lead", lead_note(m - 12, ln * BEAT * 0.9), t0 + bt * BEAT, 0.18)
        for e in range(16):                                    # 16분 아르페지오
            add("arp", pluck(tri[e % 3] + 12 * (e // 3 % 2)), t0 + e * BEAT / 4, 0.16 if sec == "drop" else 0.12)
    elif sec == "pickup":                                      # 1~3박짜리 이음 마디
        for q in range(nbt):
            add("kick", K, t0 + q * BEAT, 0.8); kick_times.append(t0 + q * BEAT)
            add("drums", HO, t0 + q * BEAT + BEAT / 2, 0.18)
        for e in range(nbt * 4):
            add("drums", SN, t0 + e * BEAT / 4, 0.08 + 0.1 * e / (nbt * 4))
    elif sec == "build":
        for q in range(4):
            if k_in < 3 or q < 3:
                add("kick", K, t0 + q * BEAT, 0.8); kick_times.append(t0 + q * BEAT)
        div = [4, 8, 16, 16][k_in]
        for e in range(div):                                   # 점점 빨라지는 스네어 롤
            tr = t0 + e * BAR / div
            if last_of_build and tr >= t0 + BAR - BEAT / 2:
                break                                          # 드롭 직전 반 박자 쉼 → 터질 때 더 크게
            add("drums", SN, tr, 0.12 + 0.35 * (k_in + e / div) / 4)
        for e in range(8):
            add("drums", HC, t0 + e * BEAT / 2, 0.14)
        add("pad", lp(sum(supersaw(m, BAR) for m in tri), 900 + 900 * k_in) * env(BAR, 0.2, 1, 1, 0.1), t0, 0.22)
        for e in range(16):
            add("arp", pluck(tri[e % 3] + 12), t0 + e * BEAT / 4, 0.1 + 0.03 * k_in)
        if bi == 0 or bars[bi - 1][2] != "build":
            nb_ = sum(1 for b_ in bars[bi:] if b_[2] == "build") if False else 4 - k_in
            add("fx", riser(BAR * nb_ - BEAT / 2), t0, 0.35)
        if last_of_build:
            add("fx", impact(), t0 + BAR, 0.8)
            add("drums", CR, t0 + BAR, 0.5)
    elif sec == "intro":
        add("pad", lp(sum(supersaw(m, BAR) for m in tri), 1200) * env(BAR, 0.3, 1, 1, 0.1), t0, 0.25)
        for e in range(16):
            add("arp", pluck(tri[e % 3] + 12), t0 + e * BEAT / 4, 0.1)
        for e in range(8):
            add("drums", HC, t0 + e * BEAT / 2, 0.1)
    else:                                                      # outro
        add("pad", lp(sum(supersaw(m, BAR) for m in tri), 1500) * env(BAR, 0.1, 1, 1, 0.1), t0, 0.25)
        for q in range(4):
            add("kick", K, t0 + q * BEAT, 0.6); kick_times.append(t0 + q * BEAT)
        for e in range(16):
            add("arp", pluck(tri[e % 3] + 12), t0 + e * BEAT / 4, 0.1)

# 엔딩 한 방
tend = bars[-1][0] + BAR if bars else TOTAL
add("kick", K, tend, 1.0)
add("sawhi", supersaw(64, 2.5) * env(2.5, 0.005, 0.8, 0.4, 1.0), tend, 0.3)
add("bass", lp(saw(hz(40), 1.5), 600) * env(1.5, 0.005, 0.5, 0.3, 0.5), tend, 0.7)
add("drums", CR, tend, 0.5)

# ---- 믹스 ----
sidechain = np.ones(N)
for kt in kick_times:
    i = int(kt * SR); n = min(int(0.3 * SR), N - i)
    if n > 0:
        sidechain[i:i + n] = np.minimum(sidechain[i:i + n], 1 - 0.6 * np.exp(-np.arange(n) / SR / 0.09))
music = (lp(bus["sawhi"], 7000) + lp(bus["sawlo"], 3200) + bus["pad"] + lp(bus["arp"], 6000) * 0.9) * sidechain
bassb = bus["bass"] * (0.35 + 0.65 * sidechain)
lead = lp(bus["lead"], 6500)
delay = np.zeros_like(lead)                     # 점8분 딜레이로 공간감
d = int(BEAT * 0.75 * SR)
delay[d:] += lead[:-d] * 0.3
delay[2 * d:] += lead[:-2 * d] * 0.15
mono = bus["kick"] * 0.95 + bus["drums"] * 0.8 + bassb + music + (lead + delay) * sidechain ** 0.5 + bus["fx"]
# 스테레오: 슈퍼쏘·아르페지오는 약간 넓게
wide = (lp(bus["sawhi"], 7000) + lp(bus["arp"], 6000)) * sidechain * 0.25
dd = int(0.012 * SR)
L = mono + np.concatenate([np.zeros(dd), wide[:-dd]])
R = mono + wide
st = np.stack([L, R], 1)[:int(TOTAL * SR)]
fade = int(2.5 * SR)
st[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
st[:int(0.05 * SR)] *= np.linspace(0, 1, int(0.05 * SR))[:, None]
st = np.tanh(st / (np.abs(st).max() + 1e-9) * 1.8) / np.tanh(1.8) * 0.92
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st * 32767).astype(np.int16).tobytes())
print(f"{OUT}: {TOTAL:.1f}s, {NBARS} bars @ {BPM:g} BPM, drops at {[round(d, 2) for d in drops]}")
