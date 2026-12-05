"""트로피컬 하우스 배경음악 합성 (저작권 걱정 없음) — 여행 브이로그용, 120BPM
마림바 · 스틸드럼 · 쉐이커 · 부드러운 킥 · 따뜻한 패드. A장조 F#m - D - A - E (vi-IV-I-V).
gen_music_hype.py와 같은 방식: 드롭 지점(DAY 카드 등)에 정확히 맞춰 빌드업 → 드롭, 1~3박 이음 마디로 박자 맞춤.
신나는 곡보다 한결 부드럽고 밝은 휴양지 느낌.

사용법: python gen_music_tropical.py <초> <출력.wav> [marks.json]
"""
import json, os, sys, wave
import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
BPM = float(os.environ.get("BGM_BPM", 120))
BEAT = 60 / BPM
BAR = BEAT * 4
TOTAL = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
OUT = sys.argv[2] if len(sys.argv) > 2 else "bgm_tropical.wav"
MARKS = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 else {}
N = int((TOTAL + 4) * SR)
rng = np.random.default_rng(3)
bus = {k: np.zeros(N) for k in ("kick", "perc", "bass", "marimba", "pad", "lead", "fx")}


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def add(name, sig, t, gain=1.0):
    i = int(round(t * SR))
    if 0 <= i < N:
        n = min(len(sig), N - i)
        bus[name][i:i + n] += sig[:n] * gain


def tt(sec):
    return np.arange(max(1, int(sec * SR))) / SR


def lp(x, fc):
    return sosfilt(butter(2, min(fc, SR / 2 - 100) / (SR / 2), "low", output="sos"), x)


def hp(x, fc):
    return sosfilt(butter(2, fc / (SR / 2), "high", output="sos"), x)


# ---- 악기 ----
def kick():
    t = tt(0.35)
    f = 50 + 70 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def snap():                                   # 손가락 튕기기/림샷 느낌
    t = tt(0.12)
    return hp(rng.standard_normal(len(t)), 1800) * np.exp(-t * 55) + np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 90) * 0.4


def shaker(acc=False):
    t = tt(0.07)
    e = np.minimum(t / 0.012, 1) * np.exp(-t * (45 if acc else 70))
    return hp(rng.standard_normal(len(t)), 6000) * e


def conga(hi=True):
    t = tt(0.25)
    f = (330 if hi else 220) * (1 + 0.3 * np.exp(-t * 40))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)


def marimba(m, sec=0.4):
    t = tt(sec)
    f = hz(m)
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-t * 30)) * np.exp(-t * 9)


def steel(m, sec):                            # 스틸드럼: 약간 어긋난 배음 + 빠른 어택
    t = tt(sec)
    f = hz(m)
    s = sum(g * np.sin(2 * np.pi * f * r * t) for r, g in ((1, 1), (2.01, .5), (2.98, .25), (4.1, .1)))
    return s * np.exp(-t * 3.2) * np.minimum(t / 0.004, 1)


def pad(ms, sec):
    t = tt(sec)
    s = sum(2 * ((hz(m) * (1 + d) * t + rng.random()) % 1) - 1 for m in ms for d in (-0.004, 0.004))
    e = np.minimum(t / 0.4, 1) * np.minimum((sec - t) / 0.3, 1)
    return lp(s, 1600) * e / len(ms)


def bass(m, sec):
    t = tt(sec)
    return (np.sin(2 * np.pi * hz(m) * t) + 0.25 * np.sin(4 * np.pi * hz(m) * t)) * np.exp(-t * 2.5) * np.minimum(t / 0.01, 1)


def riser(sec):
    t = tt(sec)
    nz = rng.standard_normal(len(t))
    out = np.zeros_like(nz)
    for q in range(8):
        a, b = q * len(t) // 8, (q + 1) * len(t) // 8
        out[a:b] = hp(nz[a:b], 500 + 800 * q)
    return out * (t / sec) ** 2 * 0.8


def splash():
    t = tt(1.6)
    return hp(rng.standard_normal(len(t)), 4000) * np.exp(-t * 2.8)


K, SNP = kick(), snap()
ROOTS = [42, 38, 45, 40]                      # F#2 D2 A2 E2
CH = [[66, 69, 73], [62, 66, 69], [61, 64, 69], [64, 68, 71]]   # F#m D A(1전위) E
HOOK = [                                       # 스틸드럼 훅 (박, 음, 길이)
    [(0, 76, .5), (.5, 78, .5), (1, 81, 1), (2, 78, .5), (2.5, 76, .5), (3, 73, 1)],
    [(0, 74, .5), (.5, 76, .5), (1, 78, 1), (2, 81, .5), (2.5, 78, .5), (3, 76, 1)],
    [(0, 73, .5), (.5, 76, .5), (1, 81, .75), (1.75, 80, .25), (2, 81, 1), (3, 83, 1)],
    [(0, 80, .5), (.5, 81, .5), (1, 83, 1), (2, 80, .5), (2.5, 76, .5), (3, 71, 1)],
]
MARIMBA_PAT = [0, 1, 2, 1, 0, 2, 1, 2]        # 8분음표 마림바 아르페지오

drops = sorted(d for d in (MARKS.get("drops") or [BAR * 5 + i * BAR * 16 for i in range(int(TOTAL // (BAR * 16)) + 1)])
               if BAR <= d < TOTAL - BAR * 2)
bars, t, since = [], 0.0, 99
for d in drops:
    avail = d - t
    nb = int(avail // BAR + 1e-6)
    r = round((avail - nb * BAR) / BEAT) * BEAT
    nbuild = min(4, nb)
    for i in range(nb - nbuild):
        bars.append((t, 4, "drop" if since < 8 else ("intro" if t < BAR * 2 else "groove"), 0)); t += BAR; since += 1
    if r > 1e-6:
        bars.append((t, int(round(r / BEAT)), "pickup", 0)); t += r
    for i in range(nbuild):
        bars.append((t, 4, "build", 4 - nbuild + i)); t += BAR
    since = 0
while t < TOTAL - 1e-6:
    bars.append((t, 4, "drop" if since < 8 else "groove", 0)); t += BAR; since += 1
for j in range(max(0, len(bars) - 3), len(bars)):
    bars[j] = (bars[j][0], bars[j][1], "outro", 0)

kick_times = []
ci = -1
for bi, (t0, nbt, sec, k_in) in enumerate(bars):
    if sec != "pickup":
        ci = (ci + 1) % 4
    root, tri = ROOTS[ci], CH[ci]
    nxt = bars[bi + 1][2] if bi + 1 < len(bars) else "end"
    if sec in ("drop", "groove"):
        kb = range(4) if sec == "drop" else (0, 2.5)          # 드롭은 4박 킥, 그루브는 느긋한 하프타임
        for q in kb:
            add("kick", K, t0 + q * BEAT, 0.9); kick_times.append(t0 + q * BEAT)
        for q in (1, 3):
            add("perc", SNP, t0 + q * BEAT, 0.5)
        for e in range(16):
            add("perc", shaker(e % 4 == 2), t0 + e * BEAT / 4, 0.13 if e % 2 else 0.08)
        for q, hi in ((1.5, True), (2.75, False), (3.5, True)):
            add("perc", conga(hi), t0 + q * BEAT, 0.22)
        for e, (bt, ln) in enumerate(((0, 1.5), (1.5, 1), (2.5, 0.5), (3, 1))):   # 통통 튀는 베이스
            add("bass", bass(root + (12 if e == 2 else 0), ln * BEAT), t0 + bt * BEAT, 0.8)
        for e, idx in enumerate(MARIMBA_PAT):
            add("marimba", marimba(tri[idx] + (12 if e >= 4 and sec == "drop" else 0)), t0 + e * BEAT / 2, 0.3)
        add("pad", pad(tri, BAR), t0, 0.35 if sec == "groove" else 0.25)
        if sec == "drop" or (bi // 4) % 2 == 1:
            for bt, m, ln in HOOK[ci]:
                add("lead", steel(m if sec == "drop" else m - 12, ln * BEAT * 1.4), t0 + bt * BEAT, 0.35 if sec == "drop" else 0.18)
    elif sec == "pickup":
        for q in range(nbt):
            add("kick", K, t0 + q * BEAT, 0.6); kick_times.append(t0 + q * BEAT)
        for e in range(nbt * 4):
            add("perc", conga(e % 2 == 0), t0 + e * BEAT / 4, 0.1 + 0.1 * e / (nbt * 4))
    elif sec == "build":
        for q in range(4):
            if k_in < 3 or q < 3:
                add("kick", K, t0 + q * BEAT, 0.7); kick_times.append(t0 + q * BEAT)
        div = [4, 8, 16, 16][k_in]
        for e in range(div):                                   # 점점 빨라지는 콩가·스냅 롤
            tr = t0 + e * BAR / div
            if nxt == "drop" and tr >= t0 + BAR - BEAT / 2:
                break
            add("perc", SNP, tr, 0.12 + 0.3 * (k_in + e / div) / 4)
        for e, idx in enumerate(MARIMBA_PAT):
            add("marimba", marimba(tri[idx] + 12), t0 + e * BEAT / 2, 0.18 + 0.05 * k_in)
        add("pad", pad(tri, BAR), t0, 0.3)
        if bi == 0 or bars[bi - 1][2] != "build":
            add("fx", riser(BAR * (4 - k_in) - BEAT / 2), t0, 0.35)
        if nxt == "drop":
            add("fx", splash(), t0 + BAR, 0.45)
    elif sec == "intro":
        add("pad", pad(tri, BAR), t0, 0.35)
        for e, idx in enumerate(MARIMBA_PAT):
            add("marimba", marimba(tri[idx] + 12), t0 + e * BEAT / 2, 0.18)
        for e in range(8):
            add("perc", shaker(), t0 + e * BEAT / 2, 0.07)
    else:                                                      # outro
        add("pad", pad(tri, BAR), t0, 0.3)
        for e, idx in enumerate(MARIMBA_PAT):
            add("marimba", marimba(tri[idx] + 12), t0 + e * BEAT / 2, 0.16)
        add("kick", K, t0, 0.5); kick_times.append(t0)

tend = bars[-1][0] + BAR if bars else TOTAL
add("marimba", marimba(69 + 12, 2.0), tend, 0.4)
add("lead", steel(81, 2.5), tend, 0.3)
add("bass", bass(45, 2.0), tend, 0.8)
add("pad", pad(CH[2], 2.5), tend, 0.3)

side = np.ones(N)
for kt in kick_times:
    i = int(kt * SR); n = min(int(0.25 * SR), N - i)
    if n > 0:
        side[i:i + n] = np.minimum(side[i:i + n], 1 - 0.35 * np.exp(-np.arange(n) / SR / 0.08))
lead = lp(bus["lead"], 7000)
d = int(BEAT * 0.75 * SR)
echo = np.zeros_like(lead)
echo[d:] += lead[:-d] * 0.28
echo[2 * d:] += lead[:-2 * d] * 0.12
mono = (bus["kick"] * 0.9 + bus["perc"] * 0.7 + lp(bus["bass"], 500) * 0.9
        + (bus["marimba"] + bus["pad"]) * side + (lead + echo) * side ** 0.5 + bus["fx"])
wide = (bus["marimba"] * 0.3 + echo * 0.6) * side
dd = int(0.014 * SR)
st = np.stack([mono + np.concatenate([np.zeros(dd), wide[:-dd]]), mono + wide], 1)[:int(TOTAL * SR)]
fade = int(2.5 * SR)
st[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
st[:int(0.05 * SR)] *= np.linspace(0, 1, int(0.05 * SR))[:, None]
st = np.tanh(st / (np.abs(st).max() + 1e-9) * 1.5) / np.tanh(1.5) * 0.9
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st * 32767).astype(np.int16).tobytes())
print(f"{OUT}: {TOTAL:.1f}s, {len(bars)} bars @ {BPM:g} BPM, drops at {[round(x, 2) for x in drops]}")
