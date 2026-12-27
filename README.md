# AI-Based Road Damage Detection for EVs (real time)

## Architecture
    Webcam / video file -> detect.py thread (OpenCV capture -> YOLOv8 -> boxes, severity)
          |-> SQLite (events)          |-> latest JPEG frame
    Browser <- Flask app.py: /video_feed (live stream), /api/state (alerts, stats, map)

## Folders
    app.py  detect.py  database.py  config.py  train.py  requirements.txt
    models/best.pt (you add this)   videos/ (fallback clips)
    templates/  static/css  static/js

## Install (Windows, Python 3.10-3.12, VS Code, Command Prompt terminal)
    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:5000, register, log in, press Start detection.

Admin (second terminal, venv active): `flask --app app make-admin you@example.com`, then log in again.

## YOLOv8 weights
Without `models/best.pt` the app runs in **demo mode**: the camera is real, the boxes are simulated.
To train, download RDD2022 (https://github.com/sekilab/RoadDamageDetector), then run
`python train.py C:\data\RDD2022` (GPU advised, or Google Colab). It saves `models/best.pt` and prints
precision, recall and mAP. Plain `yolov8n.pt` (COCO) cannot detect road damage.

## No webcam
Copy an .mp4/.avi/.mov/.mkv road clip into `videos/`, reload the page and pick it.

## Rules
- Severity (estimate): box under 2% of the frame Low, under 10% Medium, else High. Potholes go up one level.
- One log entry per damage type every 5 s. Counts are logged events, not unique potholes.
- Location is typed or from the browser, not live GPS. Update it as you move.
- The camera used is the one on the computer running app.py. One detection session at a time.

## Tests
| Action | Expected |
|---|---|
| Start in demo mode | Live feed, SIMULATED box about 3 s in every 10, beep |
| Stop | Feed closes, camera light off |
| Camera in use or missing | Warning message |
| Video file ends | Detection stops |
| Latitude 200 | Error message |
| Demo events | Shown in history, excluded from counts and chart |
| Non-admin opens /admin | 403 |

## Debugging
- Black or no feed: close Teams/Zoom, try another camera number, check Windows camera privacy settings.
- Slow: use yolov8n and a GPU.
- Blank map or chart: needs internet.
