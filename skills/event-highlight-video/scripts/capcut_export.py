"""캡컷·파이널컷에서 다시 고칠 수 있는 재료 내보내기

1) 자막 .srt — make_video.py가 남긴 _timeline.json의 자막 타임라인을 .srt로 바꾼다.
   렌더가 끝나면 make_video.py가 자동으로 부르고, 예전에 만든 영상도 따로 실행할 수 있다.
       python capcut_export.py srt [_timeline.json] [출력.srt]
2) 투명 배경 모션 그래픽 — make_video.py --export-motion 이 렌더하면서 이 파일의 MotionExporter로
   효과(큰 글씨·스티커·이름표·키네틱 제목 등)마다 알파 채널이 있는 .mov(ProRes 4444)를 따로 저장한다.
"""
import json
import os
import re
import subprocess
import sys

import cv2
import numpy as np

FPS = 30


def _ts(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _plain(text):
    """*강조* 표시를 빼고 줄 끝 공백 정리 (캡컷 자막은 글자만 받음)"""
    return "\n".join(line.strip() for line in str(text).replace("*", "").split("\n")).strip()


def srt_entries(captions, fps=FPS):
    """CAP_TL [(시작프레임, 끝프레임, 문장, ...)] → [(시작초, 끝초, 문장)]
    화면에는 한 번에 자막 하나만 나오므로(먼저 시작한 것) 겹치면 다음 자막 시작에서 자르고,
    노래방 자막처럼 같은 문장이 이어지면 하나로 합친다."""
    rows = sorted((int(c[0]), int(c[1]), _plain(c[2])) for c in captions if _plain(c[2]))
    out = []
    for s, e, t in rows:
        if out and out[-1][2] == t and s <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], e)
            continue
        if out and s < out[-1][1]:
            out[-1][1] = s
            if out[-1][1] <= out[-1][0]:
                out.pop()
        out.append([s, e, t])
    return [(s / fps, e / fps, t) for s, e, t in out if e > s]


def write_srt(captions, path, fps=FPS):
    ents = srt_entries(captions, fps)
    with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:   # BOM: 윈도우 프로그램이 한글을 깨지 않게
        for i, (a, b, t) in enumerate(ents, 1):
            f.write(f"{i}\n{_ts(a)} --> {_ts(b)}\n{t}\n\n")
    return len(ents)


def _safe(s, n=14):
    s = re.sub(r'[\\/:*?"<>|\s]+', "_", str(s)).strip("_")
    return s[:n] or "fx"


class MotionExporter:
    """효과 하나 = 투명 .mov 하나. 검은 바탕·흰 바탕에 같은 효과를 그려 두 장의 차이로 알파를 되살린다
    (모든 레이어가 '바탕*(1-a) + 색*a'로 합성되므로 a = 1 - (흰-검)/255, 색 = 검/a)."""

    def __init__(self, ff, out_dir, w, h, fps=FPS, fmt="mov"):
        self.ff, self.dir, self.w, self.h, self.fps, self.fmt = ff, out_dir, w, h, fps, fmt
        os.makedirs(out_dir, exist_ok=True)
        self.open = {}      # key → (proc, path, 시작프레임, 끝프레임)
        self.rows = []      # 목록 파일용
        self.black = np.zeros((h, w, 3), np.uint8)
        self.white = np.full((h, w, 3), 255, np.uint8)

    def _start(self, key, s0, e0, kind, label):
        m, s = divmod(s0 / self.fps, 60)
        name = f"{len(self.rows) + 1:03d}_{int(m):02d}분{s:04.1f}초_{kind}_{_safe(label)}"    # 예: 004_00분27.8초_fx_과학관!
        if self.fmt == "webm":
            path = os.path.join(self.dir, name + ".webm")
            codec = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30", "-auto-alt-ref", "0"]
        else:
            path = os.path.join(self.dir, name + ".mov")
            codec = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16",
                     "-vendor", "apl0"]
        proc = subprocess.Popen([self.ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                                 "-s", f"{self.w}x{self.h}", "-r", str(self.fps), "-i", "-", *codec, path],
                                stdin=subprocess.PIPE)
        self.open[key] = (proc, path, s0, e0)
        self.rows.append((s0 / self.fps, e0 / self.fps, kind, label, os.path.basename(path)))

    def frame(self, key, i, s0, e0, kind, label, draw):
        """draw(canvas): 효과를 canvas 위에 그리는 함수. i: 지금 프레임 번호"""
        if key not in self.open:
            self._start(key, s0, e0, kind, label)
        b, wt = self.black.copy(), self.white.copy()
        draw(b)
        draw(wt)
        rgba = np.zeros((self.h, self.w, 4), np.uint8)
        cover = cv2.absdiff(wt, self.white).max(axis=2) | b.max(axis=2)   # 효과가 그려진 곳만 계산(나머지는 완전 투명)
        x, y, w, h = cv2.boundingRect((cover > 0).astype(np.uint8))
        if w and h:
            bf = b[y:y + h, x:x + w].astype(np.float32)
            wf = wt[y:y + h, x:x + w].astype(np.float32)
            a = np.clip(1.0 - (wf - bf).mean(axis=2) / 255.0, 0.0, 1.0)
            rgb = bf / np.maximum(a[..., None], 1e-3)
            rgba[y:y + h, x:x + w, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
            rgba[y:y + h, x:x + w, 3] = (a * 255.0 + 0.5).astype(np.uint8)
        self.open[key][0].stdin.write(rgba.tobytes())
        if i >= e0 - 1:
            self._finish(key)

    def _finish(self, key):
        proc = self.open.pop(key)[0]
        proc.stdin.close()
        proc.wait()

    def close(self, list_path):
        for key in list(self.open):
            self._finish(key)
        with open(list_path, "w", encoding="utf-8-sig") as f:
            f.write("번호\t시작\t끝\t종류\t내용\t파일\n")
            for n, (a, b, kind, label, fn) in enumerate(self.rows, 1):
                f.write(f"{n}\t{_ts(a)}\t{_ts(b)}\t{kind}\t{label}\t{fn}\n")
        return len(self.rows)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] != "srt":
        print(__doc__)
        sys.exit(1)
    tl = sys.argv[2] if len(sys.argv) > 2 else "_timeline.json"
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.splitext(json.load(open("captions.json", encoding="utf-8")).get("out", "highlight_video.mp4"))[0] + ".srt" if os.path.exists("captions.json") else "subtitles.srt"
    n = write_srt(json.load(open(tl, encoding="utf-8"))["captions"], out)
    print(f"자막 {n}개 -> {os.path.abspath(out)}")
