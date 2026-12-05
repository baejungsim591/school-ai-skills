"""수노 곡 2개(같은 곡의 두 버전)를 120BPM으로 맞춘 뒤, 마디 단위로 잘라 영상 구간에 맞게 다시 배열한다.
 - 구간이 바뀌는 순간(카운트다운 GO, STAGE 카드)에 새 마디의 첫 박이 정확히 오게 이어 붙임(20ms 겹침)
 - 영상 끝에는 곡의 진짜 엔딩(B의 마지막 마디들)이 오게 뒤에서부터 맞춤
사용: python arrange_bgm.py  →  bgm/arranged.wav  (captions.json "music_file"에 지정 후 make_video.py --remix)
"""
import json, os, subprocess, sys, wave
import numpy as np, imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
SR = 44100
SONGS = {"A": ("bgm/bb_a.mp3", 123.28, 0.673), "B": ("bgm/bb_b.mp3", 124.07, 0.673),
         "N": ("bgm/new_11.wav", 121.9, 0.226)}   # N: ACE-Step으로 새로 만든 곡(4곡 스타일 참고)
NEW = "--new" in sys.argv
OUT = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "bgm/arranged.wav"
WD = sys.argv[sys.argv.index("--dir") + 1] if "--dir" in sys.argv else "."
BAR = 2.0                   # 120BPM 한 마디


def load(key):
    path, bpm, fb = SONGS[key]
    out = f"bgm/_{key}_120.wav"
    if not os.path.exists(out):
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", path, "-af", f"atempo={120 / bpm:.6f}",
                        "-ar", str(SR), "-ac", "2", out], check=True)
    with wave.open(out) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32).reshape(-1, 2) / 32768
    return a, fb * bpm / 120          # 늘인 뒤 첫 박 위치


LOCAL = NEW
SHIFTS = json.load(open(sys.argv[sys.argv.index("--shifts") + 1])) if "--shifts" in sys.argv else {}


_BEATS = {}


def local_beat(a, s0):
    """곡 전체를 박 추적(librosa)해 s0에서 가장 가까운 실제 박으로 시작점을 옮긴다(생성곡은 템포가 조금씩 흔들림)"""
    import librosa
    k = id(a)
    if k not in _BEATS:
        y = librosa.resample(a.mean(1), orig_sr=SR, target_sr=22050)
        _, bt = librosa.beat.beat_track(y=y, sr=22050, start_bpm=120, tightness=400, units="time")
        _BEATS[k] = np.asarray(bt)
    bt = _BEATS[k]
    t = s0 / SR
    nb = bt[np.argmin(np.abs(bt - t))]
    s1 = int(nb * SR) if abs(nb - t) < 0.26 else s0
    # 미세 조정: ±0.12초 안에서 이후 8초 킥드럼이 0.5초 격자에 가장 잘 맞는 곳(8분음표 반 박으로 넘어가지 않게 범위를 좁힘)
    hop = 128
    seg = a[max(0, s1 - int(0.2 * SR)):s1 + int(8.5 * SR)].mean(1)
    yk = librosa.resample(seg, orig_sr=SR, target_sr=22050)
    env = librosa.onset.onset_strength(y=yk, sr=22050, hop_length=hop, fmax=200, n_mels=24)
    fps = 22050 / hop
    base = min(0.2, s1 / SR)
    best = max(np.arange(-0.12, 0.121, 0.005),
               key=lambda d: env[np.clip(((base + d + np.arange(0, 8, 0.5)) * fps).astype(int), 0, len(env) - 1)].sum())
    return s1 + int(best * SR)


def main():
    ap = json.load(open(os.path.join(WD, "_audio_plan.json"), encoding="utf-8"))
    marks = json.load(open(os.path.join(WD, "_marks.json"), encoding="utf-8"))
    dur = ap["dur"]
    ch = {name: t for t, name in marks["chapters"]}
    go = next(t for t, k in ap["sfx"] if k == "boom")            # 카운트다운 GO 순간
    snap = lambda t: round(t / 0.5) * 0.5
    # (영상 시각, 곡, 마디 번호) — 그 시각부터 그 곡 그 마디를 이어서 틂
    plan = [(0.0, "A", 0)]
    plan += [(snap(go), "A", 8)]                                  # GO! 에서 센 부분 시작
    if "영산강 자전거길" in ch: plan += [(snap(ch["영산강 자전거길"] + 0.5), "A", 32 if "--chunk" in sys.argv else 20)]
    if "광장 피트스톱" in ch:   plan += [(snap(ch["광장 피트스톱"] + 0.5), "A", 68), (snap(ch["광장 피트스톱"] + 0.5) + 16.0, "B", 20)]
    if "단풍길 질주" in ch:     plan += [(snap(ch["단풍길 질주"] + 0.5), "B", 52)]
    if "골인 & 보상" in ch:     plan += [(snap(ch["골인 & 보상"] + 0.5), "B", 64)]
    drops = [d for d in ap.get("drops", []) if d > go + 5]
    if drops:                                                     # 마지막 단체사진 드롭 → 클라이맥스
        plan += [(snap(drops[-1]), "B", 72)]
    if NEW:                                                       # 새 곡 한 곡으로: 도입 4마디 → GO에 본론, 광장=브레이크다운(37마디~), 끝=엔딩
        P = {"start": 0, "go": 4, "영산강 자전거길": 12, "광장 피트스톱": 37, "광장+16": 44, "단풍길 질주": 52, "골인 & 보상": 60, "drop": 66, "end": 72}
        plan = [(0.0, "N", P["start"]), (snap(go), "N", P["go"])]
        for k in ("영산강 자전거길", "광장 피트스톱", "단풍길 질주", "골인 & 보상"):
            if k in ch:
                plan.append((snap(ch[k] + 0.5), "N", P[k]))
        if "광장 피트스톱" in ch:
            plan.append((snap(ch["광장 피트스톱"] + 0.5) + 14.0, "N", P["광장+16"]))
        if drops:
            plan.append((snap(drops[-1]), "N", P["drop"]))
    srcs = {k: load(k) for k in (["N"] if NEW else ["A", "B"])}
    # 엔딩: 곡의 마지막 마디들을 영상 끝에 맞춤
    ek, eb = ("N", P["end"]) if NEW else ("B", 84)
    b, b0 = srcs[ek]
    end_from = b0 + eb * BAR
    tail_len = len(b) / SR - end_from
    t_end = snap(max(plan[-1][0] + 4, dur - tail_len + 1.0))
    plan += [(t_end, ek, eb)]
    plan.sort()
    if "--chunk" in sys.argv:                                     # 긴 구간은 16초(8마디)마다 같은 곡을 이어 붙여 박을 다시 맞춤(템포 흔들림 누적 방지)
        out_p = []
        for i, (t, k_, b_) in enumerate(plan):
            t1 = plan[i + 1][0] if i + 1 < len(plan) else dur
            out_p.append((t, k_, b_))
            if i + 1 < len(plan):
                tt, bb = t + 16.0, b_ + 8
                while t1 - tt >= 8.0:
                    out_p.append((tt, k_, bb)); tt += 16.0; bb += 8
        plan = out_p
    print("배열:", [(round(t, 1), s, m) for t, s, m in plan])
    total = int((dur + 1) * SR)
    out = np.zeros((total, 2), np.float32)
    xf = int(0.02 * SR)
    for i, (t, key, bar) in enumerate(plan):
        a, a0 = srcs[key]
        t1 = plan[i + 1][0] if i + 1 < len(plan) else dur + 1
        s0 = int((a0 + bar * BAR) * SR)
        if LOCAL:                                                 # 생성곡은 템포가 조금씩 흔들림 → 이 구간의 실제 박에 시작점을 맞춤
            s0 = local_beat(a, s0)
        s0 += int(SHIFTS.get(str(i), 0.0) * SR)                     # 2차: 완성본에서 잰 구간별 박 어긋남 보정
        n = int((t1 - t) * SR) + xf
        seg = a[s0:s0 + n].copy()
        if len(seg) < n:                                          # 곡이 모자라면 같은 곡 앞쪽 8마디를 이어 붙임
            loop = a[int((a0 + 8 * BAR) * SR):]
            while len(seg) < n:
                seg = np.vstack([seg, loop[:n - len(seg)]])
        seg[:xf] *= np.linspace(0, 1, xf)[:, None]
        seg[-xf:] *= np.linspace(1, 0, xf)[:, None]
        p = int(t * SR) - (xf // 2 if i else 0)
        p = max(0, p)
        m = min(total - p, len(seg))
        out[p:p + m] += seg[:m]
    fo = int(2.5 * SR)                                            # 맨 끝 2.5초 부드럽게
    out[int(dur * SR) - fo:int(dur * SR)] *= np.linspace(1, 0, fo)[:, None]
    out[int(dur * SR):] = 0
    out *= 0.9 / max(1e-6, np.abs(out).max())
    with wave.open(OUT, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())
    json.dump(plan, open("bgm/_arrange_plan.json", "w"), ensure_ascii=False)
    print("->", OUT, round(dur, 1), "s")


if __name__ == "__main__":
    main()
