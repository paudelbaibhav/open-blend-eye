"""Small sealed-box encryption so private inputs and outputs can cross the public repo and its logs.

Format: b"OBE1" + sender's one-time X25519 public key (32) + nonce (12) + AES-256-GCM ciphertext.
The key that opens private inputs on Kaggle is derived from the KAGGLE_API secret, so only the
workflow (and the private notebook it writes) can open them; outputs are sealed to a public key
whose private half stays off GitHub.
"""
import hashlib
import hmac
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

RAW = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)


def _key(shared, eph_pub, rec_pub):
    return HKDF(hashes.SHA256(), 32, None, b"obe-seal-v1" + eph_pub + rec_pub).derive(shared)


def seal(data, recipient_pub_hex):
    rec = X25519PublicKey.from_public_bytes(bytes.fromhex(recipient_pub_hex))
    eph = X25519PrivateKey.generate()
    eph_pub = eph.public_key().public_bytes(**RAW)
    nonce = os.urandom(12)
    k = _key(eph.exchange(rec), eph_pub, rec.public_bytes(**RAW))
    return b"OBE1" + eph_pub + nonce + AESGCM(k).encrypt(nonce, data, None)


def open_sealed(blob, private_hex):
    if blob[:4] != b"OBE1":
        raise ValueError("not a sealed file")
    priv = X25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))
    eph_pub, nonce, ct = blob[4:36], blob[36:48], blob[48:]
    k = _key(priv.exchange(X25519PublicKey.from_public_bytes(eph_pub)), eph_pub, priv.public_key().public_bytes(**RAW))
    return AESGCM(k).decrypt(nonce, ct, None)


def derived_private_hex(secret, label="obe-private-inputs-v1"):
    return hmac.new(secret.encode(), label.encode(), hashlib.sha256).hexdigest()


def public_hex(private_hex):
    return X25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex)).public_key().public_bytes(**RAW).hex()


def new_keypair():
    p = X25519PrivateKey.generate()
    ph = p.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex()
    return ph, public_hex(ph)
