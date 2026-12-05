# 렌더 여러 개를 동시에 돌리기 위한 실행기: 작업마다 _w/<이름>/ 폴더에 스크립트를 복사해 임시 파일이 섞이지 않게 한다.
# 사용: python run_job.py cfg_day1.json [cfg_day2_v.json ...]   (순서대로 실행, 로그는 _w/<이름>.log)
import json, os, shutil, subprocess, sys, time
from pathlib import Path

H = Path(__file__).parent.resolve()
for cfg in sys.argv[1:]:
    name = Path(cfg).stem
    w = H / "_w" / name
    w.mkdir(parents=True, exist_ok=True)
    for p in H.glob("*.py"):
        shutil.copy2(p, w / p.name)
    for d in ("models", "luts", "lottie", "bgm"):
        if (H / d).exists() and not (w / d).exists():
            shutil.copytree(H / d, w / d)
    c = json.load(open(H / cfg, encoding="utf-8"))
    c["src_dir"] = str(H / c.get("src_dir", "src"))
    out = H / c["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    c["out"] = str(out)
    if c.get("music_file"):
        c["music_file"] = str(H / c["music_file"])
    json.dump(c, open(w / "cfg.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    t0 = time.time()
    with open(H / "_w" / f"{name}.log", "w", encoding="utf-8") as log:
        r = subprocess.run([sys.executable, str(w / "make_video.py"), "--cfg", "cfg.json"] + [a for a in os.environ.get("MV_ARGS", "").split() if a],
                           cwd=w, stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    for keep in ("_timeline.json", "_audio_plan.json", "_marks.json"):
        if (w / keep).exists():
            shutil.copy2(w / keep, H / "_w" / f"{name}{keep}")
    print(f"{name} exit={r.returncode} {time.time() - t0:.0f}s", flush=True)
