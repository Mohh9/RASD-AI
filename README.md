# RASD Camera Operations

An Arabic, right-to-left desktop browser console for local fire and smoke monitoring. Sources, thresholds, incident history, and evidence are stored locally. The camera inventory accepts operator-supplied video and camera feeds. The optional **مختبر الاختبار** view offers synthetic images and recordings separately from the inventory.

## Start on Windows

Run `Start-RASD.cmd` or use PowerShell from the project directory:

```powershell
.\scripts\Start-RASD.ps1
```

Open [RASD Camera Operations](http://127.0.0.1:8765/). The installed prototype automatically uses `models/rasd_v2.pt` when present. With the source checkout and no local checkpoint, set up the isolated environment and download the verified baseline:

```powershell
.\scripts\Setup-RASD.ps1 -Backend cuda
.\.venv\Scripts\python.exe -m scripts.fetch_baseline
.\scripts\Start-RASD.ps1
```

Use `-Backend cpu` and `-Device cpu` on Windows computers without CUDA. Startup can use an explicit trusted local model with `-Model models/rasd_v2.pt`. The service binds to loopback and is designed for one local workstation.

## Operate

- **إضافة كاميرا** registers a camera name, site, and source. Webcam indices use 0–20. For an IP camera, enter the base RTSP or RTSPS address. Enter the camera username and password in the start dialog if required. Credentials stay in memory for the running session and are omitted from camera settings, APIs, and incident records.
- **رفع فيديو** analyzes a video at playback pace. Supported extensions include MP4, MOV, MKV, AVI, and M4V. The limit is 250 MiB, and decoding depends on the installed OpenCV codecs. The upload is temporary and is removed after the monitoring worker finishes. Incident evidence remains available.
- Start and stop individual cameras. The workstation allows up to four active source sessions, including a maximum of one video upload session. It analyzes all active sources and shows one selected feed. RTSP connections retry after interruption.
- Use **إعدادات الكشف** to configure independent smoke and fire thresholds, consecutive frames for confirmation, and quiet time before the same class can alarm again. Changes apply when starting the next session. Fine-detail mode uses the model's higher resolution or overlapping crops.
- The alarm banner displays unacknowledged detections and prioritizes fire. Use **تفعيل الصوت** to allow browser audio. Newly confirmed fire and smoke events have distinct tones while the dashboard is open. The service keeps monitoring and logging while it runs, including when the page is closed.
- The incident log keeps the timestamp, source, class, score, image, and incident status. Use **استلام الإنذار** to acknowledge. Use **إغلاق الحادث** to resolve it, with an optional note. Acknowledgement and closure record the operator workflow and do not change the detector's observation.
- **إنذار غير صحيح** closes the selected incident using the existing resolution flow and records the operator's classification in the closing note. Detection confidence is displayed as supplied by the model. Risk severity and a separate event-confirmation action are not persisted by the current backend.
- **مختبر الاختبار** has six synthetic cameras across Riyadh, Dammam and Jeddah. Open a still or send its clip to the same local video inference service used for uploads. Processing starts only when selected. Resulting incidents carry the source prefix **اختبار** in the incident log.
- Video smoke alerts use localized scene-change review for uncertain detections, with higher-resolution analysis and an optional auxiliary checkpoint on compatible CUDA devices. See the [smoke replay benchmark](docs/SMOKE_VALIDATION.md).

The camera inventory, saved policy, incident rows, and snapshots persist in `outputs/operations/operations.sqlite3`. Set `RASD_DATA_DIR` before startup to use a different local data folder. Active streams and credentials must be started again after a service restart. The local data directory may contain sensitive imagery and network configuration. Keep the application bound to local access.

RASD is an experimental camera monitoring system. Keep certified fire detection and site response procedures in place. The available model has limited recall for faint early smoke. See [RASD v2 validation](docs/RASD_V2.md).

## Engineering

```text
python -m inference.cli path/to/video.mp4 --output outputs/annotated.mp4 --footage real
python -m pytest -q
node --test tests/test_views.mjs
```

See [dataset operation](docs/DATASET.md), [training and Colab](docs/TRAINING.md), [earlier validation](docs/VALIDATION.md), and [source attribution](docs/SOURCES.md). Arabic typography uses IBM Plex Sans Arabic under the bundled SIL Open Font License.
