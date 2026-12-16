# Training

The selected pilot checkpoint is `models/rasd_v1.pt`. It was initialized from official Ultralytics YOLO11n COCO weights and fine-tuned on fire/smoke labels. The initial COCO checkpoint has no fire/smoke output classes. YOLO11n was chosen for small size and local execution. The run used 640-pixel inputs, batch 4, seed 42, deterministic mode, 30 epochs and early-stopping patience of 8. The best validation checkpoint was promoted from the run with the higher validation mAP50–95. Test results were kept out of the selection rule.

Logs, training arguments, plots, and best/last checkpoints are under `outputs/training/`. The `rasd_v1_hardneg` run is the promoted run. See `metrics.json` in each run and `outputs/custom_test_at_030.json` for the strict operating-point analysis. `models/rasd_v1.pt` is experimental. The published ONNX baseline is the better fit for the dashboard proof of concept.

## Device choices

| Target | Flag | Suggested starting batch at 640 |
|---|---|---:|
| Local RTX 3060 Ti | `--device cuda` | 4–8 |
| Apple Silicon Metal | `--device mps` | 4 |
| CPU | `--device cpu` | 2–4 |
| Google Colab with NVIDIA GPU | `--device cuda` | 4–8 |

The training command checks the local base weights before running. Install this repo's requirements in Colab using its existing compatible CUDA PyTorch build or the official PyTorch instructions. Upload this project and the source dataset as sibling folders, change to the project directory, and run the same preparation command from the README. Then run the same training command with `--device cuda`. Download the resulting weights and the metrics directory. Colab usage is optional and did not contribute results to this delivery. CPU inference was timed on Windows. MPS and Colab training paths have not been tested on this host.

For reliable evaluation, collect independent real industrial CCTV sequences and review all sampled annotations. Measure per-camera false alerts per hour and alert latency in addition to the per-frame box metrics recorded here. Keep full recording groups in held-out splits.
