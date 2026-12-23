# BuildGuard AI — Raspberry Pi 5 Hardware Edge Software

This module runs on a **Raspberry Pi 5 (8GB) with Hailo AI accelerator** to send processed detections, visitor/staff entry & exit events, heartbeats, and Pi hardware health metrics securely to the BillGuard AI cloud API. Raw video is **never** continuously uploaded.

## Quick Local Setup (Raspberry Pi 5)

1. Register a Raspberry Pi device in **Dashboard → Device Management** to get `DEVICE_ID` (`BG-PI-xxx`) and one-time `REGISTRATION_CODE` (`BG-REG-...`).
2. Copy `.env.example` to `.env` and fill in `BILLGUARD_CLOUD_URL`, `DEVICE_ID`, `REGISTRATION_CODE`, and `LOCATION_ID`.
3. Install dependencies and run simulation:

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .\.venv\Scripts\activate
pip install -r requirements.txt
python ai_processing/main.py --simulate
```

## Testing With Your Windows Laptop Built-In Webcam (Real YOLO)

1. Ensure OpenCV (`opencv-python`) and Ultralytics YOLO (`ultralytics`) are installed in `backend\.venv`:
   ```powershell
   backend\.venv\Scripts\python.exe -m pip install opencv-python==4.10.0.84 ultralytics==8.3.55
   ```
2. Start the FastAPI backend and React frontend:
   ```powershell
   cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   npm run dev
   ```
3. Run the live Windows webcam YOLO counter (auto-registers your webcam & streams real line crossings to **Live Monitoring**):
   ```powershell
   backend\.venv\Scripts\python.exe BuildGuardAI_Hardware\ai_processing\webcam_live.py --auto-provision
   ```
   Press `q` in the OpenCV window to stop or `r` to reset local display counters. Pass `--offline-only` to test webcam detection & virtual line locally without connecting to FastAPI.

## Offline Resilience

Every entry/exit event is persisted to `logs/offline_events.db` (SQLite) before HTTP delivery. If the internet disconnects, events stay safely queued and automatically retry with exponential backoff upon reconnection.
