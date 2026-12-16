"""Download and verify the documented RASD ONNX baseline."""
import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen

from inference.core import BASELINE, BASELINE_SHA

URL = (
    "https://huggingface.co/fiacecson20/cctv-ai-fire-smoke/resolve/"
    "343990e42d99a5d27e9f35fc7c80880dc5f43f45/best.onnx"
)


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fetch():
    if BASELINE.exists():
        if sha256(BASELINE) != BASELINE_SHA:
            raise SystemExit("Existing model has an unexpected SHA-256. Move it aside before retrying.")
        print("The local baseline is already verified.")
        return
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASELINE.parent) as directory:
        candidate = Path(directory) / BASELINE.name
        with urlopen(URL, timeout=45) as source, candidate.open("wb") as target:
            shutil.copyfileobj(source, target)
        if sha256(candidate) != BASELINE_SHA:
            raise SystemExit("Downloaded baseline SHA-256 does not match.")
        candidate.replace(BASELINE)
    print(f"Saved verified model to {BASELINE}")


if __name__ == "__main__":
    fetch()
