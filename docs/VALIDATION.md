# Validation on the local workstation

## Environment

| Item | Observed |
|---|---|
| Operating system | Windows 11 Pro 64-bit, build 26300 |
| Processor | Intel Core i5-12600K, x86-64, 10 cores and 16 threads |
| RAM | 47.75 GiB visible, 30.93 GiB available at inspection |
| GPU | NVIDIA GeForce RTX 3060 Ti, 8 GiB dedicated VRAM, NVIDIA driver 610.88 |
| Compute | Driver reports CUDA 13.3 capability. PyTorch 2.8.0+cu128 uses CUDA 12.8. A CUDA tensor computation returned the expected value. Apple MPS is unavailable on this Windows workstation. |
| Python | Python 3.14 and 3.11.9 installed. The isolated environment runs Python 3.11.9. |
| Disk at inspection | C: 25.37 GiB free, D: 2489.06 GiB, E: 87.44 GiB, F: 250.56 GiB, M: 26.63 GiB, X: 6602.18 GiB |
| Dependency check | `pip check` passed. Exact versions are recorded in `environment-windows-cuda.txt`. |

## Local baseline inference

Confidence threshold 0.30, three consecutive spatially consistent frames per class. The input videos play at 15 FPS. Timing values are from the CLI reports, with three warm-up passes excluded. Inference latency includes resize, inference and postprocessing. CLI throughput also includes decoding, drawing and output encoding, with no real-time pacing.

| Clip | Evidence | Mean latency | P95 latency | CLI throughput |
|---|---|---:|---:|---:|
| Normal factory, synthetic, CUDA | 0 alerts, 105 frames | 4.82 ms | 5.99 ms | 102.73 FPS |
| Early smoke, synthetic, CUDA | Smoke at +3.33 s and 42.0% box confidence, 105 frames | 4.82 ms | 6.17 ms | 100.32 FPS |
| Visible fire, synthetic, CUDA | Fire at +3.13 s and 34.6% box confidence, 105 frames | 6.43 ms | 9.79 ms | 80.89 FPS |
| Wildfire, real video, CUDA | Smoke and fire from +0.13 s, three events, 120 frames | 6.13 ms | 10.18 ms | 65.47 FPS |
| Visible fire, synthetic, CPU | Fire at +3.13 s, 105 frames | 9.55 ms | 11.30 ms | 65.86 FPS |

A separate synthetic fire image produced one localized fire box at 48.7% confidence. The full-resolution RASD smoke-only images did not generate smoke detections at the configured threshold. The successful early-smoke demo uses a closer fixed crop and a more distinct generated plume. The synthetic demo clips use a gradual crossfade between source frames, which can reveal small background drift. The sample scores are model outputs, not calibrated risk probabilities.

The image and video CLI tests ran under `scripts/offline_inference.py`, which fails on Python socket and DNS attempts. Ultralytics offline mode and ONNX Runtime telemetry suppression are enabled. This verification used a programmatic network guard and did not require changing Windows network configuration.

## Held-out evaluation

The promoted custom checkpoint had these Ultralytics metrics. Ultralytics computes precision and recall at its selected curve operating point. The separate fixed-threshold report uses a 0.30 score threshold and IoU ≥ 0.50 against the reviewed boxes.

| Split | Images | Precision | Recall | mAP50 | mAP50–95 |
|---|---:|---:|---:|---:|---:|
| Synthetic held-out factory | 8 | 1.000 | 0.438 | 0.498 | 0.348 |
| Real held-out frames and hard negatives | 7 | 0.002 | 0.500 | 0.014 | 0.0034 |

The test positives come from four frames of the same real video. These metrics are descriptive for this small test and unsuitable as a general accuracy estimate. The custom checkpoint emitted zero boxes on the seven test images at 0.30, missing all eight labelled objects. It also emitted zero events on the complete 120-frame real clip at 0.30. Reuse it as a training checkpoint. Validation smoke mAP50–95 was 0.00051 and fire mAP50–95 was 0.696.

The ONNX baseline produced two matching fire boxes out of four labelled fire instances, plus five unmatched fire boxes and three unmatched smoke boxes. Zero smoke boxes matched the reviewed smoke region at IoU ≥ 0.50. One of three held-out negative images registered a false detection. On the real video, the baseline's visible smoke alert localized part of the plume. The box-level IoU test evaluates overlap with the entire annotated region. The initial model's upstream training data could not be checked for overlap with the public Pexels clip. This clip was excluded from RASD transfer training.

## Application checks

- FastAPI served the dashboard, four local demo choices, MJPEG frames, event JSON, and JPEG incident snapshots.
- Normal, smoke, and fire scenarios were exercised through the actual FastAPI session API at the default settings. The real field clip and a multipart upload were also exercised.
- The browser dashboard displayed the live video, the CUDA engine, per-frame latency and FPS, and the confirmed smoke incident with its 42% confidence, clip timestamp, and snapshot.
- Two focused tests passed for temporal confirmation, region matching, and label conversion. Python compiled and Node performed a syntax check of the frontend script.
- Webcam and RTSP inputs are implemented. Live hardware and facility stream connectivity have not been verified on this computer. MPS and Colab paths are documented and untested here.
