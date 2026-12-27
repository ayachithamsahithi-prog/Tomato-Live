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
        "order_id": "3148d25a-274c-4be4-afd9-75108f56fdb7",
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
    "http://127.0.0.1:8000/api/payments/webhook",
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