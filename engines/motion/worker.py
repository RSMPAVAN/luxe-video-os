"""Runs on the Colab machine: a still picture and one sentence become a moving shot. Wan 2.2 I2V A14B with the 4-step LoRA, all Apache 2.0."""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1])
job, out = json.loads((ROOT / "job.json").read_text()), ROOT / "out"
out.mkdir(exist_ok=True)
t0 = time.time()

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
import torch  # noqa: E402

gpu = torch.cuda.get_device_properties(0).total_memory / 1e9
print("gpu", torch.cuda.get_device_name(0), round(gpu), "GB", flush=True)
if gpu < 38:
    sys.exit("this GPU is too small")

from diffusers import FlowMatchEulerDiscreteScheduler, WanImageToVideoPipeline  # noqa: E402
from diffusers.utils import export_to_video  # noqa: E402
from PIL import Image  # noqa: E402

p = WanImageToVideoPipeline.from_pretrained("Wan-AI/Wan2.2-I2V-A14B-Diffusers", torch_dtype=torch.bfloat16)
p.vae.to(torch.float32)
L, name = "lightx2v/Wan2.2-Distill-Loras", "wan2.2_i2v_A14b_{}_noise_lora_rank64_lightx2v_4step_1022.safetensors"
p.load_lora_weights(L, weight_name=name.format("high"), adapter_name="high")
p.load_lora_weights(L, weight_name=name.format("low"), adapter_name="low", load_into_transformer_2=True)
p.scheduler = FlowMatchEulerDiscreteScheduler.from_config(p.scheduler.config, shift=5.0)
if gpu > 78:
    p.to("cuda")
else:
    p.enable_model_cpu_offload()
p.vae.enable_tiling()
print("loaded after", round(time.time() - t0), "s", flush=True)
for x in job["items"]:
    t = time.time()
    im = Image.open(ROOT / "in" / f"{x['id']}.png").convert("RGB").resize((x["w"], x["h"]), Image.LANCZOS)
    try:
        frames = p(image=im, prompt=x["prompt"], height=x["h"], width=x["w"], num_frames=x["frames"], num_inference_steps=4, guidance_scale=1.0, guidance_scale_2=1.0,
                   generator=torch.Generator("cpu").manual_seed(x["seed"])).frames[0]
    except torch.OutOfMemoryError:                            # one shot that is too big must not stop the others
        print("too big for this card:", x["id"], flush=True)
        torch.cuda.empty_cache()
        continue
    f = out / f"{x['id']}.mp4"
    export_to_video(frames, str(f.with_suffix(".part.mp4")), fps=16, quality=9)
    f.with_suffix(".part.mp4").rename(f)
    (out / f"{x['id']}.json").write_text(json.dumps({"sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "seconds": round(time.time() - t, 1), "gpu_gb": round(gpu)}))
    print("made", x["id"], round(time.time() - t), "s", flush=True)
