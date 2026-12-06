"""Download the speech models Jarvis needs into models/ (they are too big to keep in git).

    uv run python scripts/download_models.py             # what English Jarvis needs
    uv run python scripts/download_models.py --chinese   # also the Chinese ears and voice
    uv run python scripts/download_models.py --extras    # also Piper and the Smart Turn model
    uv run python scripts/download_models.py --list      # show what would be downloaded

Files that already exist are skipped, so it is safe to run again. The Parakeet speech-to-text
model is not here: it downloads itself the first time Jarvis starts (Hugging Face, through
onnx-asr). The language model comes from Ollama: `ollama pull qwen3.5:4b`.

Uses the standard library only, and respects the HTTP(S)_PROXY environment variables.
"""

import argparse
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

GH_KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download"
GH_SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
HF = "https://huggingface.co"

# (group, destination under models/, url, is a .tar.bz2 to unpack into the destination folder)
FILES = [
    ("english", "kokoro/kokoro-v1.0.int8.onnx", f"{GH_KOKORO}/model-files-v1.0/kokoro-v1.0.int8.onnx", False),
    ("english", "kokoro/voices-v1.0.bin", f"{GH_KOKORO}/model-files-v1.0/voices-v1.0.bin", False),
    ("english", "vad/silero_vad.onnx", f"{GH_SHERPA}/asr-models/silero_vad.onnx", False),
    ("english", "kws", f"{GH_SHERPA}/kws-models/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2", True),
    ("chinese", "sensevoice",
     f"{GH_SHERPA}/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09.tar.bz2", True),
    ("chinese", "kokoro-zh/kokoro-v1.1-zh.fp16.onnx", f"{GH_KOKORO}/model-files-v1.1/kokoro-v1.1-zh.fp16.onnx", False),
    ("chinese", "kokoro-zh/voices-v1.1-zh.bin", f"{GH_KOKORO}/model-files-v1.1/voices-v1.1-zh.bin", False),
    ("chinese", "kokoro-zh/config.json", f"{HF}/hexgrad/Kokoro-82M-v1.1-zh/resolve/main/config.json", False),
    ("extras", "piper/en_US-lessac-medium.onnx",
     f"{HF}/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx", False),
    ("extras", "piper/en_US-lessac-medium.onnx.json",
     f"{HF}/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json", False),
    ("extras", "turn/smart-turn-v3.2-cpu.onnx", f"{HF}/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx", False),
]


def fetch(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / 1e6:7.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chinese", action="store_true", help="also download the Chinese ears and voice")
    ap.add_argument("--extras", action="store_true", help="also download Piper and the Smart Turn model")
    ap.add_argument("--list", action="store_true", help="only show what would be downloaded")
    ap.add_argument("--dest", default=str(ROOT / "models"), help="models folder (default: ./models)")
    args = ap.parse_args()

    groups = {"english"} | ({"chinese"} if args.chinese else set()) | ({"extras"} if args.extras else set())
    dest_root = Path(args.dest)
    for group, rel, url, unpack in FILES:
        if group not in groups:
            continue
        target = dest_root / rel
        have = target.exists() and (not unpack or any(target.iterdir()))
        print(f"[{group}] {rel}: {'already there' if have else url}")
        if have or args.list:
            continue
        try:
            if unpack:
                with tempfile.TemporaryDirectory() as tmp:
                    archive = Path(tmp) / "model.tar.bz2"
                    fetch(url, archive)
                    target.mkdir(parents=True, exist_ok=True)
                    with tarfile.open(archive) as tar:
                        tar.extractall(target, filter="data")
            else:
                fetch(url, target)
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}: {e}", file=sys.stderr)
            shutil.rmtree(target, ignore_errors=True) if unpack else None
            return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
