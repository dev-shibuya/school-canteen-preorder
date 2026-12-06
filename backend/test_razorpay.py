
import os
import requests
from dotenv import load_dotenv

load_dotenv()

key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()

print("Key ID prefix:", key_id[:9])
print("Secret configured:", bool(key_secret))
print("Secret length:", len(key_secret))

response = requests.post(
    "https://api.razorpay.com/v1/orders",
    auth=(key_id, key_secret),
    json={
        "amount": 100,
        "currency": "INR",
        "receipt": "canteen_test_001"
    },
    timeout=20
)

print("HTTP Status:", response.status_code)
print("Response:", response.text)
