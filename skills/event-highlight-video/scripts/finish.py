"""마무리 소리 처리 (2026-10-15 추가). make_video.py의 mix_audio가 import 한다.

- loudnorm: 완성본 음량을 유튜브·인스타 기준(통합 -14 LUFS, 최대 -1.5 dBTP)에 맞춘다. ffmpeg loudnorm 2단계(측정→보정).
- denoise: 말소리 영상(편지 낭독·인터뷰)의 바람·웅성거림을 줄인다. timsainb/noisereduce(MIT), 비정상(변하는) 잡음 모드.
"""
import json, re, subprocess
import numpy as np


def loudnorm(ff, wav_in, wav_out, target=-14.0, tp=-2.0, lra=11.0, sr=48000):   # tp -2: AAC 인코딩 뒤 최대치가 0.8dB쯤 올라가서(실측 -0.7dBFS) 여유를 둠
    """2단계 loudnorm. → (보정 전 LUFS, 보정 후 LUFS)"""
    flt = f"loudnorm=I={target}:TP={tp}:LRA={lra}"
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", wav_in, "-af", flt + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, errors="ignore")
    m = json.loads(re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)[-1])
    flt2 = (f"{flt}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
            f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav_in, "-af", flt2, "-ar", str(sr), "-ac", "2", wav_out], check=True)
    return float(m["input_i"]), measure_lufs(ff, wav_out)


def measure_lufs(ff, path):
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, errors="ignore")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else float("nan")


def denoise(a, sr, strength=0.85):
    """a: (샘플, 2) float32 → 같은 모양. 말소리는 살리고 배경 잡음을 strength만큼 줄인다."""
    import noisereduce as nr
    y = nr.reduce_noise(y=a.T.astype(np.float32), sr=sr, stationary=False, prop_decrease=strength, n_jobs=1)
    return np.ascontiguousarray(y.T.astype(np.float32))
