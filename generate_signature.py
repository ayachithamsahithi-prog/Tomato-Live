import os
import time
import hmac
import hashlib

secret = os.getenv("WEBHOOK_SECRET")

if not secret:
    raise ValueError("WEBHOOK_SECRET environment variable is missing")

timestamp = str(int(time.time()))

body = '{"id":"evt_test_005","type":"payment.succeeded","data":{"order_id":"10aeaf84-5cd8-4d5e-bd3d-5b133140cb3e","amount":150}}'

signed_payload = timestamp + "." + body

signature = hmac.new(
    secret.encode(),
    signed_payload.encode(),
    hashlib.sha256
).hexdigest()

print("X-Signature:")
print(f"t={timestamp},v1={signature}")

print("\nRequest Body:")
print(body)