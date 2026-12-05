"""배경음악 작곡기 (2026-10-15 추가) — 직접 작곡한 악보(MIDI)를 실제 악기 소리로 연주해 wav로 만든다.

연주: FluidSynth(LGPL-2.1, github.com/FluidSynth/fluidsynth) + MuseScore_General 사운드폰트(MIT, FluidR3 기반).
작곡: 이 파일의 장르 틀(코드 진행·리듬·편성) + 화음 음으로 만드는 멜로디(동기 → 반복 → 변형 → 마무리). 저작권 걱정 없음.

make_video.py가 부르는 방식(다른 gen_music_*.py와 같음): python compose.py 길이초 출력.wav 표시.json
  표시.json: {"drops": [초...], "chapters": [[초, "챕터 제목"], ...], "genre": "pop_rock",
             "music_by_chapter": {"챕터 제목": "piano_ballad"}, "seed": 7}
  → 챕터가 바뀌는 마디에서 장르가 바뀐다. drops 직전 2마디는 빌드업(스네어 롤·상승 심벌) 후 크래시.
단독 시험: python compose.py 40 out.wav --genre gugak
템포는 120BPM(사진 2초 = 1마디) 또는 그 절반 느낌이라 컷이 박자에 맞는다.
"""
import os, sys, json, random, subprocess, wave, tempfile
import numpy as np
import mido

HERE = os.path.dirname(os.path.abspath(__file__))
_TOOL_DIRS = [os.path.join(os.path.dirname(HERE), "tools"), os.path.expanduser("~/.claude/skills/event-highlight-video/tools")]
TOOLS = next((d for d in _TOOL_DIRS if os.path.isdir(os.path.join(d, "fluidsynth"))), _TOOL_DIRS[-1])
FLUID = os.path.join(TOOLS, "fluidsynth", "fluidsynth-v2.6.1-win10-x64-cpp11", "bin", "fluidsynth.exe")
SF = os.path.join(TOOLS, "soundfonts", "MuseScore_General.sf3")
SR = 48000
TPB = 480                      # 한 박 틱
BPM = int(os.environ.get("BGM_BPM", 120))
BAR = 4 * TPB                  # 4/4 한 마디
SEC_PER_BAR = 4 * 60 / BPM

# GM 악기 번호(0부터)
P = dict(piano=0, epiano=4, clav=7, glock=9, organ=16, nylon=24, steel=25, jazzgtr=26, cleangtr=27, mutedgtr=28,
         odgtr=29, distgtr=30, ac_bass=32, fingerbass=33, slapbass=36, synbass=38, strings=48, slowstr=49,
         pizz=45, choir=52, brass=61, synbrass=62, flute=73, shaku=77, whistle=78, square=80, saw=81, pad=88,
         warm_pad=89, koto=107, kalimba=108, taiko=116, revcym=119)
# 드럼(채널 10) 음 번호
KICK, SNARE, CLAP, CHH, OHH, CRASH, RIDE, TOMH, TOML, RIM, TAMB, SHAKER, WOOD = 36, 38, 39, 42, 46, 49, 51, 50, 45, 37, 54, 70, 76

# 장르: 조성(으뜸음), 음계, 코드 진행(도수), 편성, 드럼 무늬, 느낌
#   drum 무늬: 16칸(16분음표) 문자열. K=킥 S=스네어 C=클랩 h=닫힌하이햇 o=열린하이햇 r=림 t=탬버린 s=셰이커 w=우드블록 T=타이코
MAJ = [0, 2, 4, 5, 7, 9, 11]
MIN = [0, 2, 3, 5, 7, 8, 10]
PENTA = [0, 2, 4, 7, 9]                 # 국악 평조 느낌(5음계)
GENRES = {
    "pop_rock": dict(root=64, scale=MAJ, prog=[[1, 5, 6, 4], [6, 4, 1, 5]], lead=P["odgtr"], chords=P["distgtr"], bass=P["fingerbass"],
                     pad=P["strings"], drums={"K": "K.......K.K.....", "S": "....S.......S...", "h": "h.h.h.h.h.h.h.h."},
                     style="power", lead_rhythm="eighths"),
    "edm": dict(root=62, scale=MIN, prog=[[6, 4, 1, 5], [6, 4, 1, 5]], lead=P["saw"], chords=P["synbrass"], bass=P["synbass"],
                pad=P["pad"], drums={"K": "K...K...K...K...", "C": "....C.......C...", "o": "..o...o...o...o."}, style="pluck",
                lead_rhythm="syncop"),
    "gugak": dict(root=62, scale=PENTA, prog=[[1, 5, 1, 4], [6, 5, 4, 1]], lead=P["shaku"], chords=P["koto"], bass=P["ac_bass"],
                  pad=P["slowstr"], drums={"T": "T.....T..T..T...", "w": "..w..w.....w..w.", "r": "......r.......r."},
                  style="arpeggio", lead_rhythm="long", swing=0.33),
    "funky": dict(root=65, scale=MIN, prog=[[1, 4, 1, 4], [6, 5, 4, 5]], lead=P["brass"], chords=P["clav"], bass=P["slapbass"],
                  pad=P["organ"], drums={"K": "K..K......K..K..", "S": "....S..S....S...", "h": "hhhhhhhhhhhhhhhh", "t": "..t...t...t...t."},
                  style="stab", lead_rhythm="syncop"),
    "piano_ballad": dict(root=60, scale=MAJ, prog=[[1, 5, 6, 3], [4, 1, 4, 5]], lead=P["piano"], chords=P["piano"], bass=P["ac_bass"],
                         pad=P["slowstr"], drums={"K": "K...............", "r": "........r.......", "s": "..s...s...s...s."},
                         style="arpeggio", lead_rhythm="long", half=True),
    "acoustic_folk": dict(root=67, scale=MAJ, prog=[[1, 4, 1, 5], [6, 4, 1, 5]], lead=P["glock"], chords=P["steel"], bass=P["ac_bass"],
                          pad=P["strings"], drums={"K": "K.......K.......", "C": "....C.......C...", "s": "s.s.s.s.s.s.s.s."},
                          style="strum", lead_rhythm="eighths"),
    "lofi": dict(root=63, scale=MAJ, prog=[[2, 5, 1, 6], [4, 3, 2, 5]], lead=P["epiano"], chords=P["epiano"], bass=P["fingerbass"],
                 pad=P["warm_pad"], drums={"K": "K.....K...K.....", "S": "....S.......S...", "h": "h.h.h.h.h.h.h.h."},
                 style="jazz", lead_rhythm="long", swing=0.25, lofi=True),
    "chiptune": dict(root=60, scale=MAJ, prog=[[1, 6, 4, 5], [1, 6, 2, 5]], lead=P["square"], chords=P["square"], bass=P["square"],
                     pad=None, drums={"K": "K.......K...K...", "S": "....S.......S...", "h": "h.h.h.h.h.h.h.h."}, style="arp16",
                     lead_rhythm="eighths"),
    "ukulele_pop": dict(root=67, scale=MAJ, prog=[[1, 5, 6, 4], [1, 5, 4, 5]], lead=P["whistle"], chords=P["nylon"], bass=P["ac_bass"],
                        pad=None, drums={"C": "....C.......C...", "s": "s.s.s.s.s.s.s.s.", "K": "K.......K.......", "w": "......w.......w."},
                        style="strum_hi", lead_rhythm="eighths"),
}
DRUM_NOTE = dict(K=KICK, S=SNARE, C=CLAP, h=CHH, o=OHH, r=RIM, t=TAMB, s=SHAKER, w=WOOD, T=None)


def chord_notes(g, degree, octave=0):
    sc, root = g["scale"], g["root"] + 12 * octave
    n = len(sc)
    def deg(d):
        return root + sc[d % n] + 12 * (d // n)
    d = degree - 1
    if n == 5:                                     # 5음계: 1-3-5 대신 음계에서 한 칸씩 건너
        return [deg(d), deg(d + 2), deg(d + 3)]
    return [deg(d), deg(d + 2), deg(d + 4)] + ([deg(d + 6)] if g.get("style") == "jazz" else [])


class Song:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.tracks = {}                           # 이름 → [(절대틱, msg)]
        self.programs = {}

    def note(self, track, ch, t, dur, pitch, vel):
        lst = self.tracks.setdefault(track, [])
        pitch = int(max(0, min(127, pitch)))
        vel = int(max(1, min(127, vel)))
        lst.append((int(t), mido.Message("note_on", channel=ch, note=pitch, velocity=vel)))
        lst.append((int(t + max(10, dur)), mido.Message("note_off", channel=ch, note=pitch, velocity=0)))

    def program(self, track, ch, t, prog):
        self.tracks.setdefault(track, []).append((int(t), mido.Message("program_change", channel=ch, program=prog)))

    def cc(self, track, ch, t, ctl, val):
        self.tracks.setdefault(track, []).append((int(t), mido.Message("control_change", channel=ch, control=ctl, value=int(val))))

    def save(self, path):
        mid = mido.MidiFile(ticks_per_beat=TPB)
        tempo = mido.MidiTrack(); mid.tracks.append(tempo)
        tempo.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM)))
        for name, evs in self.tracks.items():
            tr = mido.MidiTrack(); mid.tracks.append(tr)
            evs.sort(key=lambda e: (e[0], 0 if e[1].type in ("program_change", "control_change") else (1 if e[1].type == "note_off" else 2)))
            last = 0
            for t, m in evs:
                tr.append(m.copy(time=t - last)); last = t
        mid.save(path)


CH = dict(lead=0, chords=1, bass=2, pad=3, extra=4, drums=9)


def swing(t, g):
    s = g.get("swing", 0)
    if s and (t % TPB) == TPB // 2:                # 8분 뒷박을 늦춤
        return t + int(TPB * s / 2)
    return t


def melody_bar(song, g, t0, chord, motif, energy):
    """한 마디 멜로디: motif(박자 위치, 화음음/경과음 선택)를 이번 코드에 맞춰 연주."""
    rng = song.rng
    tones = sorted(set(chord_notes(g, chord, 1) + [n + 12 for n in chord_notes(g, chord, 1)]))
    sc = [g["root"] + 12 + x for x in g["scale"]] + [g["root"] + 24 + x for x in g["scale"]]
    for pos, dur, kind, idx in motif:
        if kind == "rest":
            continue
        if kind == "chord":
            p = tones[idx % len(tones)]
        else:                                          # 경과음: 음계에서 가까운 음
            p = sc[(idx + rng.choice([-1, 0, 1])) % len(sc)]
        vel = 70 + 25 * energy + (8 if pos % (2 * TPB) == 0 else 0) + rng.randint(-6, 6)
        song.note("lead", CH["lead"], swing(t0 + pos, g), dur * 0.92, p, vel)


def make_motif(rng, rhythm, half):
    """한 마디 동기: [(위치틱, 길이틱, 'chord'|'pass'|'rest', 음 번호)]"""
    if rhythm == "long":
        slots = [(0, 2 * TPB), (2 * TPB, TPB), (3 * TPB, TPB)] if not half else [(0, 3 * TPB), (3 * TPB, TPB)]
    elif rhythm == "syncop":
        slots = [(0, TPB // 2), (TPB // 2 + TPB // 4, TPB // 2), (3 * TPB // 2, TPB), (5 * TPB // 2, TPB // 2), (3 * TPB, TPB)]
    else:                                             # eighths
        slots = [(i * TPB // 2, TPB // 2) for i in range(8)]
    out, idx = [], rng.randint(1, 3)
    for k, (pos, dur) in enumerate(slots):
        if rhythm == "eighths" and rng.random() < 0.28 and k not in (0, 4):
            out.append((pos, dur, "rest", 0)); continue
        idx = max(0, min(5, idx + rng.choice([-1, 0, 1, 1, -2, 2])))
        out.append((pos, dur, "chord" if (pos % TPB == 0 or rng.random() < 0.6) else "pass", idx))
    return out


def vary(rng, motif):
    """변형: 음 높이 몇 개만 바꿈(같은 리듬 → 귀에 남는 반복)"""
    return [(p, d, k, max(0, min(5, i + rng.choice([0, 0, 1, -1])))) if k != "rest" else (p, d, k, i) for p, d, k, i in motif]


def accompany(song, g, t0, chord, energy):
    st = g["style"]
    notes = chord_notes(g, chord, 0)
    rng = song.rng
    v = 55 + 25 * energy
    if st == "power":                                      # 파워코드 8분 연타
        for i in range(8):
            for p in (notes[0] - 12, notes[0] - 5, notes[0]):
                song.note("chords", CH["chords"], t0 + i * TPB // 2, TPB // 2 - 20, p, v - (0 if i % 2 == 0 else 12))
    elif st in ("strum", "strum_hi"):                       # 기타 스트로크(위아래 엇박)
        up = 12 if st == "strum_hi" else 0
        pat = [0, 1, 1.5, 2.5, 3, 3.5] if st == "strum" else [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]
        for k, b in enumerate(pat):
            for j, p in enumerate(sorted(notes + [notes[0] + 12])):
                song.note("chords", CH["chords"], t0 + int(b * TPB) + j * 12, TPB // 2, p + up, v - (10 if b % 1 else 0))
    elif st == "arpeggio":                                  # 분산화음
        seq = notes + [notes[0] + 12, notes[1] + 12] + notes[::-1][1:]
        step = TPB // 2
        for i in range(8):
            song.note("chords", CH["chords"], swing(t0 + i * step, g), step * 2, seq[i % len(seq)], v - 10 + rng.randint(-5, 5))
    elif st == "arp16":                                     # 8비트 16분 아르페지오
        for i in range(16):
            song.note("chords", CH["chords"], t0 + i * TPB // 4, TPB // 4 - 10, notes[i % 3] + 12, v - 18)
    elif st == "stab":                                      # 펑키 클라비 짧은 끊음
        for b in (0, 0.75, 1.5, 2.5, 3.25):
            for p in notes:
                song.note("chords", CH["chords"], t0 + int(b * TPB), TPB // 5, p + 12, v)
    elif st == "jazz":                                      # 로파이: 늘어진 7화음
        for p in notes:
            song.note("chords", CH["chords"], t0 + rng.randint(0, 30), 2 * TPB, p + 12, v - 15)
            song.note("chords", CH["chords"], t0 + int(2.5 * TPB) + rng.randint(0, 30), int(1.5 * TPB), p + 12, v - 22)
    elif st == "pluck":                                     # EDM 플럭: 엇박 8분
        for i in range(8):
            if i % 2 or rng.random() < 0.3:
                for p in notes:
                    song.note("chords", CH["chords"], t0 + i * TPB // 2, TPB // 3, p + 12, v - 8)
    # 베이스
    b = notes[0] - 12
    if st in ("stab",):
        for pos, off in ((0, 0), (0.75, 0), (1.5, 12), (2.5, 0), (3, 7), (3.5, 12)):
            song.note("bass", CH["bass"], t0 + int(pos * TPB), TPB // 3, b + off, 95)
    elif st in ("power", "pluck", "arp16"):
        for i in range(8):
            song.note("bass", CH["bass"], t0 + i * TPB // 2, TPB // 2 - 30, b, 85 + (10 if i % 2 == 0 else 0))
    elif g.get("half"):
        song.note("bass", CH["bass"], t0, 4 * TPB, b, 70)
    else:
        for pos in (0, 1.5, 2, 3):
            song.note("bass", CH["bass"], swing(t0 + int(pos * TPB), g), int(TPB * 0.9), b + (7 if pos == 3 else 0), 80)
    if g.get("pad") is not None and energy < 1.0:
        for p in notes:
            song.note("pad", CH["pad"], t0, 4 * TPB, p + 12, 45 + 10 * energy)


def drums_bar(song, g, t0, energy, fill=False, build=False):
    pat = g["drums"]
    for key, line in pat.items():
        for i, c in enumerate(line):
            if c == ".":
                continue
            if energy < 0.5 and key in ("h", "o", "s", "t") and i % 4:
                continue
            t = swing(t0 + i * TPB // 4, g)
            if key == "T":                                  # 타이코(국악 큰북 대신)는 일반 채널 악기
                song.note("extra", CH["extra"], t, TPB, 45, 100 if i == 0 else 80)
                continue
            vel = {"K": 105, "S": 95, "C": 95}.get(key, 60) + (8 if i % 4 == 0 else 0)
            song.note("drums", 9, t, TPB // 4, DRUM_NOTE[key], vel * (0.75 + 0.25 * energy))
    if fill:                                                # 마디 끝 필인
        for i in range(12, 16):
            song.note("drums", 9, t0 + i * TPB // 4, TPB // 4, [TOMH, TOMH, TOML, TOML][i - 12], 90)
    if build:                                               # 빌드업: 16분 스네어 롤 점점 크게
        for i in range(16):
            song.note("drums", 9, t0 + i * TPB // 4, TPB // 6, SNARE, 50 + i * 4)


def compose(dur, marks):
    genre_default = marks.get("genre", "pop_rock")
    by_ch = marks.get("music_by_chapter", {})
    chapters = sorted(marks.get("chapters", []))
    drops = sorted(marks.get("drops", []))
    seed = marks.get("seed", 7)
    song = Song(seed)
    nbars = int(np.ceil(dur / SEC_PER_BAR)) + 1
    bar_of = lambda sec: int(round(sec / SEC_PER_BAR))
    # 마디마다 장르 정하기
    genre_at = [genre_default] * nbars
    for t, title in chapters:
        if title in by_ch:
            for b in range(bar_of(t), nbars):
                genre_at[b] = by_ch[title]
    drop_bars = {bar_of(d) for d in drops}
    cur, motif, section_start = None, None, 0
    for b in range(nbars):
        g_name = genre_at[b] if genre_at[b] in GENRES else "pop_rock"
        g = GENRES[g_name]
        t0 = b * BAR
        if g_name != cur:                                   # 장르가 바뀜: 악기 교체 + 새 동기
            cur, section_start = g_name, b
            for part in ("lead", "chords", "bass", "pad"):
                if g.get(part) is not None:
                    song.program(part, CH[part], t0, g[part])
            song.program("extra", CH["extra"], t0, P["taiko"])
            for part in ("lead", "chords", "bass", "pad", "extra"):
                song.cc(part, CH[part], t0, 91, 70 if g_name in ("piano_ballad", "gugak", "lofi") else 40)   # 리버브
            motif = make_motif(song.rng, g["lead_rhythm"], g.get("half"))
            if b:
                song.note("drums", 9, t0, TPB, CRASH, 100)
        k = b - section_start
        prog = g["prog"][(k // 4) % len(g["prog"])]
        chord = prog[k % 4]
        intro = k < 2 and b < 3
        to_drop = min([d - b for d in drop_bars if d >= b] or [99])
        energy = 0.35 if intro else (1.0 if any(0 <= b - d < 8 for d in drop_bars) else 0.7)
        build = to_drop in (1, 2)
        accompany(song, g, t0, chord, energy)
        drums_bar(song, g, t0, energy, fill=(k % 8 == 7 and not build), build=build)
        if b in drop_bars:
            song.note("drums", 9, t0, TPB * 2, CRASH, 120)
            song.note("drums", 9, t0, TPB, KICK, 120)
        if to_drop == 2:
            song.program("extra", CH["extra"], t0, P["revcym"])
            song.note("extra", CH["extra"], t0, 2 * BAR, 60, 90)
            song.program("extra", CH["extra"], t0 + 2 * BAR - 10, P["taiko"])
        if not intro:                                       # 멜로디: 4마디 = 동기, 반복, 변형, 마무리(으뜸화음 쪽)
            phrase = k % 4
            m = motif if phrase in (0, 1) else vary(song.rng, motif)
            if phrase == 3:
                m = [(p, d, kk, 0 if j == len(m) - 1 else i) for j, (p, d, kk, i) in enumerate(m)]
            melody_bar(song, g, t0, chord, m, energy)
    return song


def render(mid, wav, gain=0.55):
    if not os.path.exists(FLUID) or not os.path.exists(SF):
        raise FileNotFoundError(f"FluidSynth 또는 사운드폰트가 없습니다: {FLUID} / {SF}")
    subprocess.run([FLUID, "-ni", "-q", "-g", str(gain), "-r", str(SR), "-F", wav, SF, mid], check=True,
                   capture_output=True)


def finish_wav(raw, out, dur, lofi=False):
    with wave.open(raw) as w:
        ch, sr = w.getnchannels(), w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32).reshape(-1, ch) / 32768
    n = int(dur * SR)
    a = a[:n] if len(a) >= n else np.vstack([a, np.zeros((n - len(a), a.shape[1]), np.float32)])
    if lofi:                                                # 로파이: 레코드판 잡음 살짝
        rng = np.random.default_rng(3)
        crackle = (rng.random(len(a)) > 0.9994) * rng.normal(0, 0.15, len(a))
        a += (rng.normal(0, 0.004, (len(a), 1)) + crackle[:, None]).astype(np.float32)
    fo = min(int(2.5 * SR), n // 4)
    a[-fo:] *= np.linspace(1, 0, fo)[:, None]
    a *= 0.89 / max(1e-6, np.abs(a).max())
    with wave.open(out, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dur, out = float(args[0]), args[1]
    marks = json.load(open(args[2], encoding="utf-8")) if len(args) > 2 and os.path.exists(args[2]) else {}
    if "--genre" in sys.argv:
        marks["genre"] = sys.argv[sys.argv.index("--genre") + 1]
    if "--seed" in sys.argv:
        marks["seed"] = int(sys.argv[sys.argv.index("--seed") + 1])
    song = compose(dur, marks)
    tmp = tempfile.mkdtemp()
    mid, raw = os.path.join(tmp, "song.mid"), os.path.join(tmp, "raw.wav")
    song.save(mid)
    if "--keep-mid" in sys.argv:
        song.save(os.path.splitext(out)[0] + ".mid")
    render(mid, raw)
    lofi = marks.get("genre") == "lofi" and not marks.get("music_by_chapter")
    finish_wav(raw, out, dur, lofi)
    print(f"작곡 완료 → {out} ({dur:.1f}초, 장르 {marks.get('genre', 'pop_rock')}"
          f"{', 챕터별 ' + str(marks.get('music_by_chapter')) if marks.get('music_by_chapter') else ''})")


if __name__ == "__main__":
    main()
