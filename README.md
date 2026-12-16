# RASD AI

Local fire and smoke monitoring for video and CCTV. RASD draws boxes from a real YOLO detector, shows model confidence and processing speed, and confirms incidents across consecutive frames. This is an experimental prototype. Use certified fire detection equipment for life safety.

## Run on this Windows computer

Double-click `Start-RASD.cmd` or run the following from this directory in PowerShell.

```powershell
.\scripts\Start-RASD.ps1
```

Open [RASD Monitoring](http://127.0.0.1:8765). Select a camera at Riyadh, Dammam, or Jeddah, choose a recording, and select **Play & monitor**. Each site has one exterior and one interior view with four synthetic recordings. **Open source** provides video uploads, webcam, RTSP, and the calibration clips used in the validation report. **Detection settings** controls the score threshold and the number of consecutive frames with overlapping same-class boxes required for an alert.

The dashboard starts in Arabic with right-to-left navigation and has an English switch. The catalog includes three developed-fire clips and three visible-smoke clips in addition to the original 24 recordings. The local dashboard uses `models/rasd_v2.pt` when installed. Other checkouts use the downloadable ONNX model by default. **Inspect small details** increases the v2 input to 960 pixels or enables overlapping image crops for the fixed-input ONNX model. See [RASD v2 training and benchmark](docs/RASD_V2.md).

The startup script looks for this project's `.venv` and then the preinstalled isolated environment at `../../work/rasd-venv`. If neither is present, create an environment with the setup command below. All frontend files are served locally.

## Install the isolated environment on another computer

Windows with Python 3.11 and a compatible NVIDIA driver:

```powershell
.\scripts\Setup-RASD.ps1 -Backend cuda
.\.venv\Scripts\python.exe -m scripts.fetch_baseline
```

Use `-Backend cpu` for a Windows computer without CUDA. The script creates a local virtual environment, installs PyTorch and torchvision from the official PyTorch package index, then installs the pinned application dependencies from PyPI. A matching driver is required for CUDA. The PyTorch CUDA wheel supplies the CUDA runtime used here. No global Python packages are required.

The model download verifies a pinned SHA-256. Local inference can run offline afterward. The public source tree includes the synthetic site and calibration clips. Raw training imagery, external footage, model weights and private session outputs are kept out of version control. The curated training workflow needs a local dataset and trusted base weights as described below.

On macOS or Linux with Python 3.11, create a virtual environment with `python3.11 -m venv .venv` and activate it with `source .venv/bin/activate`. Install the [official PyTorch 2.8 and torchvision 0.23 wheels](https://pytorch.org/get-started/previous-versions/) appropriate to that machine, then run `python -m pip install -r requirements.txt -r requirements-onnx-cpu.txt`. Use `requirements-onnx-cuda.txt` in place of the CPU variant for a supported Linux CUDA installation. The ONNX baseline uses CPU on macOS. Use a trained `.pt` checkpoint with `--device mps` for PyTorch Apple Metal acceleration.

## Run inference from the terminal

Run these commands from this directory with the RASD Python environment active. The optional `--weights` argument accepts the bundled ONNX model or a trusted local RASD PyTorch checkpoint.

```text
python -m inference.cli path/to/image.png --output outputs/image.jpg
python -m inference.cli demo/videos/fire.mp4 --output outputs/example.mp4 --footage synthetic --device cuda
python -m inference.cli 0 --output outputs/webcam.mp4 --show --footage real
python -m inference.cli "rtsp://camera-address/stream" --output outputs/cctv.mp4 --show --footage real
python -m scripts.offline_inference demo/videos/fire.mp4 --output outputs/offline.mp4 --footage synthetic
```

For webcam or RTSP, press **q** in the preview to stop, or supply a frame limit with `--max-frames`. The output video is annotated live. The JSON report records actual scores, detection timestamps, source-relative times for files, latency, throughput, and snapshot filenames. File throughput includes decoding, rendering and encoding. The dashboard plays file clips at their source rate. Stream ports and credentials are camera-specific. Local image and video inference use stored model files. An RTSP camera still requires a network path from the computer to the camera.

The dashboard also accepts MP4 uploads and other video extensions supported by the installed OpenCV codecs. Uploads and incident files are stored under `outputs/dashboard/`. Shell environment settings are listed in `.env.example`. To launch with the experimental custom checkpoint, run:

```powershell
.\scripts\Start-RASD.ps1 -Port 8766 -Model models/rasd_v1.pt -Device cuda
```

## Prepare and train

The supplied RASD images remain in the sibling `RASD_IVORY_synthetic_dataset` directory. RASD uses class 0 for smoke and class 1 for fire. The published ONNX checkpoint stores the class indices in reverse order and the inference engine reads names from the checkpoint.

```text
python -m datasets.prepare ../RASD_IVORY_synthetic_dataset datasets/prepared/new_run --extra datasets/reviewed_extra.json
python -m training.train --data datasets/prepared/new_run/data.yaml --base models/yolo11n.pt --device cuda --epochs 30 --patience 8 --batch 4 --run my_run --export models/my_run.pt
python -m training.evaluate datasets/prepared/new_run --weights models/rasd_v1.pt --output outputs/custom_evaluation.json --ap
python -m datasets.extract_frames path/to/video.mp4 datasets/review_queue --scene building_a_camera_3 --interval 2 --footage real
python -m pytest -q
```

To recreate the site recordings from the original synthetic frames, run `python -m scripts.build_locations ../RASD_IVORY_synthetic_dataset`. The four source stage images per camera are rendered as short clips. Model predictions are computed during playback and may differ by camera and scene.

See [Dataset operation and labels](docs/DATASET.md), [Training and Colab](docs/TRAINING.md), [Measured results](docs/VALIDATION.md), and [Model and media sources](docs/SOURCES.md).
