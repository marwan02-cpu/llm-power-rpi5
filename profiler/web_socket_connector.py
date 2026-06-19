
"""
recorder.
Handles notifying the recorder server on the MacBook.
"""

import requests

MACBOOK_IP = "http://<recorder-ip>:4678"

def notify(method: str, filename: str = None):
    try:
        if method == "StartRecording":
            requests.post(f"{MACBOOK_IP}/start", json={"filename": filename}, timeout=3)
            print(f"[Recorder] Started recording → {filename}.csv")
        elif method == "StopRecording":
            requests.post(f"{MACBOOK_IP}/stop", timeout=3)
            print(f"[Recorder] Stopped recording")
    except Exception as e:
        print(f"Could not notify recorder: {e}")