# RASD v2

## Training

YOLO11n started from the published COCO initialization. Transfer training used 1,600 annotated D-Fire images for 18 epochs at 544 pixels, seed 42 and batch 14 on the RTX 3060 Ti. The training subset contained 440 smoke-only images, 320 fire-only images, 420 containing both and 420 negative images. Validation and test contained 248 and 318 images respectively. The selection uses source-collection prefixes and contiguous file-number blocks, with decoded-pixel hash deduplication. D-Fire does not identify each original web scene, so related shots across different blocks may remain. No RASD factory images were used to train this checkpoint.

Source: [D-Fire authors and citation](https://github.com/gaiasd/DFireDataset). The [authors' license](https://github.com/gaiasd/DFireDataset/blob/master/LICENSE) applies CC0 to the compilation. The authors document separate terms for third-party material. The [parquet mirror](https://huggingface.co/datasets/badsaarow/d-fire/tree/27f81e6f7d32fe3b29d366da9573b6150a3d148f/data) was pinned to that revision. Shards used: train 02, 04, 05, 07, 08 and test 01, 02. Local samples and checkpoints are excluded from Git.

```text
python -m pip install -r requirements-training.txt
python -m datasets.import_dfire PATH_TO_VERIFIED_PARQUET_SHARDS datasets/prepared/dfire_v2
python -m training.train --data datasets/prepared/dfire_v2/data.yaml --base models/yolo11n.pt --device cuda --epochs 18 --patience 5 --batch 14 --imgsz 544 --run rasd_v2_dfire --export models/rasd_v2.pt
python -m training.compare_scenes ../RASD_IVORY_synthetic_dataset --weights models/rasd_v2.pt --clips --imgsz 640 --output outputs/rasd_v2_640_benchmark.json
```

| D-Fire subset | Precision | Recall | mAP50 | mAP50–95 |
|---|---:|---:|---:|---:|
| Validation | 0.543 | 0.407 | 0.433 | 0.205 |
| Test | 0.529 | 0.444 | 0.438 | 0.204 |

## Factory clip comparison

All runs used confidence ≥ 0.30 and three-frame spatial confirmation. Counts are recordings where the expected class generated at least one confirmed alert. The post-extinguishing stage can contain faint residual smoke. Use the per-frame matched-box report to assess localization.

| Checkpoint / input | Early fire | Developed fire | Early smoke | Visible smoke | Normal clips with alerts | Post-extinguishing clips with alerts |
|---|---:|---:|---:|---:|---:|---:|
| Original ONNX / 320 | 3/6 | 3/3 | 0/6 | 0/3 | 0/6 | 0/6 |
| RASD v2 / 640 | 5/6 | 3/3 | 0/6 | 1/3 | 0/6 | 1/6 |
| RASD v2 / 960 | 6/6 | 3/3 | 1/6 | 2/3 | 1/6 | 1/6 |

640 pixels is the local dashboard default because it produced no confirmed alarms on the six ordinary recordings. It matched 5 of 6 fire boxes in the original stage images against reviewed labels at IoU ≥ 0.30, and 0 of 15 smoke boxes. Median single-image elapsed prediction time on the host was 9.37 ms. In the real Pexels wildfire clip the 640 model confirmed smoke at 0.30; at 0.22 it confirmed smoke and fire. This aerial example does not validate industrial use.

The added clips were generated through reference-image editing. The developed fires are in the Riyadh loading yard, the Dammam molding hall and the Jeddah packaging hall. The enhanced smoke clips are in the Riyadh loading yard, the Dammam loading docks and the Jeddah packaging hall. The originals remain available for comparison. These small synthetic and public samples are insufficient to establish field reliability, especially for faint smoke.

The Arabic font is Noto Sans Arabic, bundled with the SIL Open Font License in `frontend/fonts/OFL-NotoSansArabic.txt`.
