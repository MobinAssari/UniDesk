"""Run locally; paste output into server secrets. Never commit private key."""
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from base64 import urlsafe_b64encode
key=ec.generate_private_key(ec.SECP256R1())
enc=lambda b:urlsafe_b64encode(b).decode().rstrip('=')
print('VAPID_PRIVATE_KEY='+enc(key.private_numbers().private_value.to_bytes(32,'big')))
print('VAPID_PUBLIC_KEY='+enc(key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)))
