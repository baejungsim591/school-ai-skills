"""영상 속 말소리 받아쓰기 (faster-whisper medium, 한국어) → _speech.json
사용법: python transcribe.py [--words] 파일명1.mp4 파일명2.MOV ...   (index.json에 있는 파일명, zip에서 꺼내 처리)
결과: {"파일명": [[시작초, 끝초, "문장"], ...]} — 좋은 구간을 골라 captions.json의 parts/subs에 넣는다.
--words: 노래방 자막용으로 [시작, 끝, "문장", [[단어시작, 단어끝, "단어"], ...]] (문장을 고치면 글자 수 비례로 칠해짐).
※ 받아쓰기에는 장난말·욕설이 섞일 수 있으니 자동으로 넣지 말고 깨끗한 문장만 골라 subs에 옮긴다.
"""
import json as _j, os as _o
_WORK = _o.getcwd()
_SRC = _o.path.join(_WORK, (_j.load(open("captions.json", encoding="utf-8")).get("src_dir", ".") if _o.path.exists("captions.json") else "."))
_o.chdir(_SRC)                                  # index.json·zip·낱장 파일은 사진 폴더(src_dir) 기준
import json, os, sys, zipfile
from faster_whisper import WhisperModel

items = {os.path.basename(x["name"]): x for x in json.load(open("index.json", encoding="utf-8"))}
model = WhisperModel("medium", device="cpu", compute_type="int8")
out = {}
WORDS = "--words" in sys.argv
for name in [a for a in sys.argv[1:] if not a.startswith("--")]:
    x = items[name]
    tmp = "_tr" + os.path.splitext(name)[1]
    if x.get("zip"):
        with zipfile.ZipFile(x["zip"]).open(x["name"]) as src, open(tmp, "wb") as dst:
            dst.write(src.read())
    else:
        tmp = x["name"]
    segs, _ = model.transcribe(tmp, language="ko", vad_filter=True, word_timestamps=WORDS)
    out[name] = [[round(s.start, 2), round(s.end, 2), s.text.strip()] +
                 ([[[round(w.start, 2), round(w.end, 2), w.word.strip()] for w in s.words]] if WORDS else [])
                 for s in segs]
    if tmp.startswith("_tr"):
        os.remove(tmp)
    print(name, len(out[name]), "문장", flush=True)
json.dump(out, open(os.path.join(_WORK, "_speech.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
