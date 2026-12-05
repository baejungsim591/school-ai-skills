"""AI 배경음악 (2026-10-15 추가) — ACE-Step 1.5(MIT, github.com/ace-step/ACE-Step-1.5)로 글 설명에 맞는 연주곡을 만든다.

make_video.py에서 "music": "ai_music.py" 로 쓰면 다른 gen_music_*.py와 똑같이 불린다:
  python ai_music.py 길이초 출력.wav 표시.json
챕터마다 장르(music_by_chapter, compose.py와 같은 이름)를 영어 설명으로 바꿔 구간별로 만들고 1초 크로스페이드로 잇는다.
"ai_prompt_by_chapter": {"챕터 제목": "직접 쓴 영어 설명"} 으로 설명을 직접 줄 수도 있다.
ACE-Step이 없거나 실패하면 compose.py(악보 작곡)로 자동 대체한다. 120BPM 고정이라 컷 박자와 맞는다.
※ AI 생성곡은 우연히 기존 곡과 비슷할 수 있으므로 공개 전에 한 번 들어 본다.
"""
import os, sys, json, subprocess, tempfile, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ACE = os.environ.get("ACE_STEP_DIR", os.path.expanduser("~/ace-step-1.5"))
ACE_PY = os.path.join(ACE, ".venv", "Scripts", "python.exe")
SR = 48000
BPM = int(os.environ.get("BGM_BPM", 120))
SEC_PER_BAR = 4 * 60 / BPM
PROMPTS = {
    "pop_rock": "energetic pop rock instrumental, electric guitars, driving drums, bright and adventurous, school field trip",
    "edm": "upbeat EDM instrumental, festival build-up and drop, synth leads, four-on-the-floor kick, party",
    "gugak": "Korean traditional fusion instrumental, gayageum, daegeum flute, janggu drum rhythm, modern beat, pentatonic",
    "funky": "funky groove instrumental, slap bass, clavinet, brass stabs, playful cooking show",
    "piano_ballad": "emotional piano ballad instrumental, soft strings, warm and touching, slow",
    "acoustic_folk": "warm acoustic folk instrumental, strummed acoustic guitar, glockenspiel, hand claps, hopeful",
    "lofi": "chill lofi hip hop instrumental, mellow rhodes piano, vinyl crackle, laid-back drums",
    "chiptune": "cheerful 8-bit chiptune instrumental, retro video game, square wave melody",
    "ukulele_pop": "cute ukulele pop instrumental, whistling melody, claps, sunny kids",
}


def sections(dur, marks):
    """[(시작초, 길이초, 장르/설명)] — 챕터 경계(마디 단위)에서 나눔. 너무 짧은 구간(8초 미만)은 앞 구간에 붙임."""
    default = marks.get("genre", "pop_rock")
    by_ch, by_prompt = marks.get("music_by_chapter", {}), marks.get("ai_prompt_by_chapter", {})
    cuts = [(0.0, by_prompt.get("", None) or PROMPTS.get(default, default))]
    for t, title in sorted(marks.get("chapters", [])):
        p = by_prompt.get(title) or (PROMPTS.get(by_ch[title], by_ch[title]) if title in by_ch else None)
        if p:
            cuts.append((round(t / SEC_PER_BAR) * SEC_PER_BAR, p))
    out = []
    for i, (t, p) in enumerate(cuts):
        end = cuts[i + 1][0] if i + 1 < len(cuts) else dur
        if out and (end - t < 8 or p == out[-1][2]):
            out[-1] = (out[-1][0], end - out[-1][0], out[-1][2])
        elif end - t > 0.5:
            out.append((t, end - t, p))
    return out


def read(p):
    """어떤 wav(ACE-Step은 32비트 float)든 ffmpeg로 48kHz 스테레오 float로 읽는다."""
    import imageio_ffmpeg
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", p, "-ac", "2", "-ar", str(SR),
                        "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()


def fallback(dur, out, marks_path, why):
    print(f"[ai_music] ACE-Step 사용 불가({why}) → compose.py로 작곡")
    subprocess.run([sys.executable, os.path.join(HERE, "compose.py"), f"{dur:.2f}", out, marks_path], check=True)


def main():
    dur, out = float(sys.argv[1]), sys.argv[2]
    marks_path = sys.argv[3] if len(sys.argv) > 3 else ""
    marks = json.load(open(marks_path, encoding="utf-8")) if marks_path and os.path.exists(marks_path) else {}
    if not os.path.exists(ACE_PY):
        return fallback(dur, out, marks_path, "설치 안 됨")
    secs = sections(dur, marks)
    tmp = tempfile.mkdtemp()
    jobs = [{"caption": f"{p}, {BPM} bpm, instrumental, no vocals", "duration": round(L + 2.0, 1), "bpm": BPM,
             "seed": marks.get("seed", 7) + i, "out": os.path.join(tmp, f"s{i}.wav")} for i, (t, L, p) in enumerate(secs)]
    jp = os.path.join(tmp, "jobs.json")
    json.dump({"jobs": jobs, "lm": marks.get("ai_lm", "acestep-5Hz-lm-0.6B")}, open(jp, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([ACE_PY, os.path.join(HERE, "ace_gen.py"), jp])
    if r.returncode != 0 or not all(os.path.exists(j["out"]) for j in jobs):
        return fallback(dur, out, marks_path, f"생성 실패 코드 {r.returncode}")
    n = int(dur * SR)
    mix = np.zeros((n, 2), np.float32)
    xf = int(1.0 * SR)
    for (t, L, p), j in zip(secs, jobs):
        a = read(j["out"])
        a *= 0.25 / max(1e-6, float(np.sqrt(np.mean(a ** 2))))   # 구간끼리 음량 맞춤
        i0 = max(0, int(t * SR) - (xf if t > 0 else 0))
        seg = a[:min(len(a), n - i0)].copy()
        env = np.ones(len(seg), np.float32)
        if t > 0:
            env[:xf] = np.linspace(0, 1, xf)                       # 앞 구간과 1초 크로스페이드
        tail = int((t + L) * SR) - i0
        if tail + xf < len(seg) and t + L < dur - 0.1:
            env[tail:tail + xf] = np.linspace(1, 0, xf); env[tail + xf:] = 0
        mix[i0:i0 + len(seg)] += seg * env[:, None]
    fo = min(int(2.5 * SR), n // 4)
    mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
    mix *= 0.89 / max(1e-6, np.abs(mix).max())
    with wave.open(out, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    print(f"[ai_music] → {out} ({dur:.1f}초, {len(secs)}구간: " + " / ".join(p.split(',')[0] for _, _, p in secs) + ")")


if __name__ == "__main__":
    main()
