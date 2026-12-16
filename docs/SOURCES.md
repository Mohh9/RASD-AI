# Model and media sources

## Published inference checkpoint

- Repository: [fiacecson20/cctv-ai-fire-smoke](https://huggingface.co/fiacecson20/cctv-ai-fire-smoke/tree/343990e42d99a5d27e9f35fc7c80880dc5f43f45)
- File: `best.onnx` at revision `343990e42d99a5d27e9f35fc7c80880dc5f43f45`, saved as `models/cctv-yolov8n.onnx`
- SHA-256: `f2699b753e78be8d392bfa63e64bf102ea3ceb8b6086a59dfd8192b61a0c6fad`, matched against the hosting registry's LFS metadata
- Verified inputs and labels: fixed 320×320 RGB, YOLOv8n, IDs 0=fire and 1=smoke. The serialized ONNX graph uses standard operators. The hosted file scan reported no findings. The artifact is loaded through ONNX Runtime without a third-party Python pickle.
- The publisher labels the exported weights MIT and lists a CC BY 4.0 training dataset and an AGPL-3.0 Ultralytics base. The publisher's linked GitHub training report returned HTTP 404 during source verification. The archived card documents the classes and provenance, while full upstream training lineage remains unverified. Review the upstream dataset terms and [Ultralytics licensing](https://www.ultralytics.com/license) before commercial distribution or hosted deployment.

## Training initialization

- [Official Ultralytics YOLO11n asset release](https://github.com/ultralytics/assets/releases/tag/v8.3.0), file `yolo11n.pt`
- SHA-256: `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`
- [Ultralytics source and licensing](https://github.com/ultralytics/ultralytics). Load only trusted local PyTorch checkpoints. The dashboard does not accept model uploads.

## Media

- Normal and visible-fire clips use the supplied synthetic Dammam exterior frames. The early-smoke clip uses a fixed crop of that same factory and a newly generated smoke endpoint. The three videos are synthetic still-frame sequences with a gradual transition. All model boxes, alert timing and confidence are generated during inference.
- The independent real test video is the [Pexels aerial wildfire video, ID 30937716](https://www.pexels.com/video/aerial-view-of-wildfire-in-forested-area-30937716/), identified through [Intel's reference sample](https://huggingface.co/Intel/fire-and-smoke-detection/tree/2a17da8b075c2169790e06ad4daef3fbb022e00b). The local excerpt is approximately eight seconds beginning at source time 2 s, downscaled and exported at 15 FPS. Consult the [Pexels license](https://www.pexels.com/license/) before redistributing the underlying footage. It is an aerial outdoor scene, so it does not establish industrial CCTV performance.
- The six Wikimedia Commons negative images have individual credits and license links in `datasets/source_negatives/credits.json`. Originals were retained. The three testing negatives were held out of training.
