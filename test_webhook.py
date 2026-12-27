import time
import json
import hmac
import hashlib
import urllib.request

secret = "whsec_aiopen_r2_test"

body = {
    "id": "pay_evt_001",
    "type": "payment.succeeded",
    "data": {
        "order_id": "c8b0b7db-0a72-45e8-85f6-a7126d49ec9e",
        "amount": 150
    }
}

raw_body = json.dumps(body, separators=(",", ":"))
timestamp = str(int(time.time()))

message = f"{timestamp}.{raw_body}"

signature = hmac.new(
    secret.encode(),
    message.encode(),
    hashlib.sha256
).hexdigest()

headers = {
    "Content-Type": "application/json",
    "X-Signature": f"t={timestamp},v1={signature}"
}

request = urllib.request.Request(
    "https://tomato-live-hkmr.onrender.com/api/payments/webhook",
    data=raw_body.encode(),
    headers=headers,
    method="POST"
)

try:
    with urllib.request.urlopen(request) as response:
        print("Status:", response.status)
        print(response.read().decode())
except Exception as e:
    print(e)
