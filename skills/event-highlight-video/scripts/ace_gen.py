"""ACE-Step 1.5 생성기 — ACE-Step 전용 Python(3.12, ~/ace-step-1.5/.venv, 환경변수 ACE_STEP_DIR로 바꿀 수 있음)에서 실행된다. ai_music.py가 부른다.

python ace_gen.py jobs.json
  jobs.json: {"jobs": [{"caption": "...", "duration": 24, "bpm": 120, "seed": 7, "out": "a.wav"}, ...],
              "lm": "acestep-5Hz-lm-0.6B" | null}
모델은 처음 실행 때 ACE-Step 폴더(checkpoints/)에 자동으로 받아진다(MIT 라이선스, ACE-Step/Ace-Step1.5).
"""
import os, sys, json, shutil, time, gc

ACE = os.environ.get("ACE_STEP_DIR", os.path.expanduser("~/ace-step-1.5"))
sys.path.insert(0, ACE)
os.chdir(ACE)

from acestep.handler import AceStepHandler                       # noqa: E402
from acestep.llm_inference import LLMHandler                     # noqa: E402
from acestep.inference import GenerationParams, GenerationConfig, generate_music   # noqa: E402


def main():
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    t0 = time.time()
    dit = AceStepHandler()
    off = spec.get("offload", True)                             # 8GB 그래픽카드: 쓰지 않는 모델은 CPU 메모리로(공식 옵션)
    dit.initialize_service(project_root=ACE, config_path="acestep-v15-turbo", device="cuda", offload_to_cpu=off)
    llm = LLMHandler()
    if spec.get("lm"):                                            # 8GB 그래픽카드: 0.6B 언어모델 + PyTorch 백엔드(공식 권장)
        llm.initialize(checkpoint_dir=os.path.join(ACE, "checkpoints"), lm_model_path=spec["lm"], backend="pt", device="cuda",
                       offload_to_cpu=off)
    print(f"[ace] 모델 준비 {time.time() - t0:.0f}초", flush=True)
    for job in spec["jobs"]:
        t1 = time.time()
        params = GenerationParams(caption=job["caption"], lyrics="[Instrumental]", instrumental=True,
                                  bpm=job.get("bpm", 120), duration=float(job["duration"]))
        config = GenerationConfig(batch_size=1, audio_format="wav", seeds=[job.get("seed", 7)], use_random_seed=False)
        tmpdir = job["out"] + "_dir"
        res = generate_music(dit, llm, params, config, save_dir=tmpdir)
        if not res.success:
            print(f"[ace] 실패: {res.error}", flush=True)
            sys.exit(2)
        shutil.move(res.audios[0]["path"], job["out"])
        shutil.rmtree(tmpdir, ignore_errors=True)
        del res
        gc.collect()
        import torch
        torch.cuda.empty_cache()                                  # 구간마다 그래픽 메모리 비우기(두 번째 구간 VRAM 부족 방지)
        print(f"[ace] {os.path.basename(job['out'])} {job['duration']:.0f}초 생성 {time.time() - t1:.0f}초 ({job['caption'][:40]}…)", flush=True)


if __name__ == "__main__":
    main()
