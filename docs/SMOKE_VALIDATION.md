# Smoke detection correction

The Riyadh loading-yard early-fire clip reproduced a smoke alert on a stationary wall with the operator's 15% smoke threshold. The previous pipeline accepted low-confidence boxes when they stayed in the same place for three frames. Steady false positives also meet that condition.

The revised video pipeline checks whether low-confidence smoke regions contain localized scene change. The filter keeps a separate adaptive background for every video session and compensates for frame-wide exposure shifts. A cut or long gap resets the background. High-confidence detections can still pass without motion evidence so smoke already present at startup remains detectable. Boxes and confidence values always come from YOLO.

The RTX pipeline evaluates smoke at higher resolution and can consult a second checkpoint when the primary model has no corroborated smoke. This checkpoint was fine-tuned for eight epochs on the original 1,600 D-Fire training images plus 300 smoke-centered crops and 43 hard-negative crops. Holdout sets and all RASD factory clips were kept outside training. The standalone checkpoint achieved nearly the same held-out D-Fire smoke mAP50–95 as v2 (0.260 vs. 0.259) and is used only as an auxiliary detector. The main model's fire inference and alarm logic are preserved. Unconfigured systems or CPU systems still apply the temporal filter but may lack the auxiliary checkpoint or GPU detail pass.

## Replayed at the operator's actual settings

15% smoke confidence, 30% fire confidence, three confirming frames, 12-second rearm, detail off. The six factory views and three optional developed-fire and visible-smoke scenarios yield a 30-clip synthetic comparison. A match means the smoke alert box covered the annotated plume with IoU of at least 0.30. Visible-smoke videos and the real wildfire clip are positive classes without an audited per-clip box metric. Post-extinguishing scenes may contain residual wisps.

| Check | Prior | Revised |
| --- | ---: | ---: |
| Riyadh loading-yard early-fire clip, confirmed smoke alert on wall | 1 | 0 |
| Same clip, correct fire alert | 1 | 1 |
| Early-smoke clips with correctly localized alert | 0/6 | 2/6 |
| Visible-smoke clips with a smoke alert | 2/3 | 3/3 |
| Early-fire clips with correctly localized smoke alert | 0/6 | 3/6 |
| Normal clips with smoke alerts | 1/6 | 0/6 |
| Post-extinguishing clips with smoke alerts | 2/6 | 0/6 |
| Six external negative stills replayed as short videos, with smoke alerts | 1/6 | 0/6 |
| Real aerial wildfire, smoke alert | Yes | Yes |
| Fire alerts across nine early/developed fire clips | 8/9 | 8/9 |

Median of factory clip median inference times rose from about 10.1 ms to 26.9 ms on the local RTX 3060 Ti. The original Riyadh clip still does not yield a sufficiently reliable smoke box near the cabinet. Moving steam and exhaust still need longer video validation and weak smoke can be missed.

The replay commands are `python -m training.check_smoke_video frontend/demo --variant raw --output outputs/smoke_raw015.json` and `python -m training.check_smoke_video frontend/demo --variant review --output outputs/smoke_final015.json`. Model preparation uses `python -m training.prepare_smoke datasets/prepared/dfire_v2 datasets/prepared/dfire_smoke --weights models/rasd_v2.pt` and the existing training command at 512 pixels, batch 16, eight epochs and patience four, starting from `models/rasd_v2.pt` and exporting `models/rasd_smoke_focus.pt`. See [source attribution](SOURCES.md) and [the v2 training notes](RASD_V2.md).
