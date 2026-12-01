import hashlib
import hmac
import base64
import json
import uuid
import urllib.parse
from datetime import datetime, timezone
import os
import time
import requests
from dotenv import load_dotenv

from FSM import TickerState
from FSMlogic import FSMFull

load_dotenv()

# Replace with your credentials
APP_KEY = os.getenv("WEBULL_APP_KEY", "").strip()
APP_SECRET = os.getenv("WEBULL_APP_SECRET", "").strip()
HOST = "api.sandbox.webull.com"  # Your API host, varies by environment
BASE_URL = f"https://{HOST}"

def compute_atr_series(period: int = 14):
    pass
def generate_signature(path, query_params, body_string, app_key, app_secret, host, timestamp, nonce):
    """
    Generate the request signature following the 3-step algorithm.
    """
    # Signing headers (x-signature and x-version are NOT included)
    signing_headers = {
        "x-app-key": app_key,
        "x-timestamp": timestamp,
        "x-signature-algorithm": "HMAC-SHA256",
        "x-signature-version": "1.0",
        "x-signature-nonce": nonce,
        "host": host,
    }

    # Step 1: Construct the Signature String
    # 1. Merge query params + signing headers
    all_params = {}
    all_params.update(query_params)
    all_params.update(signing_headers)

    # 2-3. Sort by key, join as key=value pairs → str1
    str1 = "&".join(f"{k}={all_params[k]}" for k in sorted(all_params.keys()))

    # 4. If body exists, compute SHA256 (uppercase hex) → str2
    if body_string:
        str2 = hashlib.sha256(body_string.encode("utf-8")).hexdigest().upper()
        str3 = f"{path}&{str1}&{str2}"
    else:
        str3 = f"{path}&{str1}"

    # 6. URL-encode str3
    encoded_string = urllib.parse.quote(str3, safe="")

    # Step 2: Construct the Key
    signing_key = f"{app_secret}&"

    # Step 3: Generate the Signature
    signature = base64.b64encode(
        hmac.new(signing_key.encode("utf-8"), encoded_string.encode("utf-8"), hashlib.sha256).digest()
    ).decode("utf-8")

    return signature


def call_api(method, path, query_params=None, body=None):
    """
    Sign and send an API request.
    """
    query_params = query_params or {}
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = uuid.uuid4().hex

    # Serialize body as compact JSON (no spaces) — the exact same string
    # must be used for both SHA256 computation and the HTTP request body.
    body_string = json.dumps(body, separators=(",", ":")) if body else None

    signature = generate_signature(
        path, query_params, body_string,
        APP_KEY, APP_SECRET, HOST, timestamp, nonce,
    )

    headers = {
        "x-app-key": APP_KEY,
        "x-timestamp": timestamp,
        "x-signature": signature,
        "x-signature-algorithm": "HMAC-SHA256",
        "x-signature-version": "1.0",
        "x-signature-nonce": nonce,
        "x-version": "v3",
    }

    url = f"{BASE_URL}{path}"

    if method.upper() == "GET":
        resp = requests.get(url, headers=headers, params=query_params)
    else:
        headers["Content-Type"] = "application/json"
        # Pass body_string as data= (not json=) to avoid re-serialization
        resp = requests.post(url, headers=headers, data=body_string)

    return resp


# --- Call Account List ---
path = "/market-data/stocks/snapshots/list"
query_params = {
    "symbols": "NVDA",
    "category": "US_STOCK",
    "extend_hour_required": "true",
    "overnight_required": "false",
}
target = 0
while(target < 1000):
    resp = call_api("GET", path, query_params=query_params)
    data = resp.json()
    print(data)
    quote = data[0]
    price = float(quote["price"])
    print("Status:", resp.status_code)
    print(price)
    time.sleep(2)
