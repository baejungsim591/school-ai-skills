# 수노 곡 분석 → 영상 컷 박자(120BPM, 0.5초 격자)에 맞춰 템포를 살짝 늘이고/줄여 bgm/main.wav 로 저장,
# 그리고 렌더해 둔 영상 20편(_w/<작업>/)의 음악만 바꿔 다시 섞는다(화면은 다시 렌더하지 않음).
# 사용: python bgm_fit.py "내려받은_곡.mp3" [--only all,day1]  [--analyze]
import json, os, subprocess, sys, shutil
from pathlib import Path
import numpy as np
import librosa, imageio_ffmpeg

H = Path(__file__).parent.resolve()
FF = imageio_ffmpeg.get_ffmpeg_exe()
src = sys.argv[1]
opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None

y, sr = librosa.load(src, sr=22050, mono=True)
dur = len(y) / sr
tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
tempo = float(np.atleast_1d(tempo)[0])
bt = librosa.frames_to_time(beats, sr=sr)
if len(bt) > 16:                       # 박 위치에 직선을 맞춰 템포를 더 정확히(librosa 기본값은 117.45처럼 계단식)
    k = np.arange(len(bt))
    slope = np.polyfit(k, bt, 1)[0]
    d = np.diff(bt); med = np.median(d)
    good = np.abs(d - med) < med * 0.15
    if good.sum() > 8:
        slope = float(np.median(d[good]))
        kk = np.round((bt - bt[0]) / slope)
        slope = float(np.polyfit(kk, bt, 1)[0])
    tempo = 60.0 / slope
# 박 추적기는 자기 템포 후보(117.45 등)에 맞춰 박을 놓아 오차가 남음 → 온셋 세기 자기상관으로 다시 잼(홉 128, 포물선 보간)
hop = 128
oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
oenv = oenv - oenv.mean()
ac = np.correlate(oenv, oenv, "full")[len(oenv) - 1:]
fps_ = sr / hop
lo, hi = int(fps_ * 60 / 200), int(fps_ * 60 / 50)
guess = 60 * fps_ / tempo
win = [l for l in range(lo, hi) if abs(l - guess) < guess * 0.1]
if win:
    L = max(win, key=lambda l: ac[l])
    a, b, c_ = ac[L - 1], ac[L], ac[L + 1]
    L = L + 0.5 * (a - c_) / (a - 2 * b + c_) if (a - 2 * b + c_) != 0 else L
    tempo = float(60 * fps_ / L)
rms = librosa.feature.rms(y=y)[0]
t_rms = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
# 구간(8마디 단위) 세기 → 조용한/센 부분 파악
seg = []
step = 60 / tempo * 4 * 8 if tempo > 0 else 16
t = 0.0
while t < dur:
    m = (t_rms >= t) & (t_rms < t + step)
    seg.append((round(t, 1), round(float(rms[m].mean()) if m.any() else 0, 4)))
    t += step
target = min((60, 120, 240), key=lambda b: abs(np.log(tempo / b)))
ratio = target / tempo
info = {"file": src, "dur": round(dur, 1), "tempo": round(tempo, 2), "target": target, "atempo": round(ratio, 4),
        "first_beat": round(float(bt[0]) if len(bt) else 0, 3), "sections_8bar": seg}
print(json.dumps(info, ensure_ascii=False, indent=1))
if "--analyze" in sys.argv:
    sys.exit()
if abs(ratio - 1) > 0.12:
    print("템포 차이가 12%를 넘어 늘이지 않고 그대로 씀(컷이 박자와 조금 어긋날 수 있음)")
    ratio = 1.0
(H / "bgm").mkdir(exist_ok=True)
nm = opt("--name") or "main"
out = H / "bgm" / f"{nm}.wav"
start = info["first_beat"]
subprocess.run([FF, "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", src, "-af", f"atempo={ratio:.5f}",
                "-ar", "44100", "-ac", "2", str(out)], check=True)
json.dump(info, open(H / "bgm" / f"{nm}_info.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("->", out)
if "--nomix" in sys.argv:
    sys.exit()

only = opt("--only")
jobs = sorted(p for p in (H / "_w").iterdir() if p.is_dir() and (p / "_video_only.mp4").exists())
for w in jobs:
    name = w.name.replace("cfg_", "")
    if only and name.replace("_v", "") not in only.split(","):
        continue
    c = json.load(open(w / "cfg.json", encoding="utf-8"))
    c["music_file"] = str(out)
    json.dump(c, open(w / "cfg.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    r = subprocess.run([sys.executable, str(w / "make_video.py"), "--cfg", "cfg.json", "--remix"], cwd=w,
                       capture_output=True, text=True, encoding="utf-8", errors="ignore", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    print(name, "remix exit", r.returncode, (r.stdout + r.stderr).strip().splitlines()[-1:] if r.returncode else "")
