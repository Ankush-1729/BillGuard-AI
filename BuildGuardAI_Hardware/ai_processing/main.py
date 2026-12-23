import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_processing.occupancy import emit_tracked_event
from ai_processing.person_detection import EdgePersonDetector
from ai_processing.person_tracking import EntryExitTracker
from communication.api_client import CloudApiClient
from communication.device_registration import ensure_device_activated
from communication.health_monitor import send_health_report
from communication.heartbeat import send_heartbeat
from config.settings import load_settings


def run_simulation() -> None:
    settings = load_settings()
    client = CloudApiClient(settings)
    ensure_device_activated(settings, client)

    print(f"[BillGuard Edge] Sending heartbeat for {settings.device_id}...")
    send_heartbeat(settings, client, ai_fps=29.2, hailo_status="Active")
    send_health_report(settings, client, ai_fps=29.2, hailo_status="Active")

    detector = EdgePersonDetector()
    tracker = EntryExitTracker()
    _ = detector.detect_simulated(2)

    events = [
        tracker.classify_crossing(
            track_id="TRK-SIM-1",
            direction="entry",
            person_category="visitor",
            pseudonymous_visitor_id="VIS-SIM-001",
        ),
        tracker.classify_crossing(
            track_id="TRK-SIM-STF",
            direction="entry",
            person_category="staff",
            staff_id="STF-0001",
        ),
    ]
    for ev in events:
        if ev:
            res = emit_tracked_event(settings, client, ev)
            print("[BillGuard Edge] Emitted:", res)

    sync = client.flush_queue(ignore_backoff=True)
    print("[BillGuard Edge] Queue sync complete:", sync)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BillGuard AI Raspberry Pi 5 Edge Runner")
    parser.add_argument("--simulate", action="store_true", help="Run a simulated detection -> cloud sync test")
    args = parser.parse_args()
    if args.simulate:
        run_simulation()
    else:
        print("Pass --simulate for local simulation without Hailo/camera hardware.")
