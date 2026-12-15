"""Regenerate src/RosPayloadData.cpp from python/0xposeidon_hariki.py (AES-256-CTR + HMAC-SHA256)."""

import hashlib
import hmac
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "python" / "0xposeidon_hariki.py"
OUTPUT = ROOT / "src" / "RosPayloadData.cpp"


def get_master_key() -> bytes:
    env_hex = os.environ.get("RYOMENX_PAYLOAD_KEY", "").strip()
    if env_hex:
        key = bytes.fromhex(env_hex)
        if len(key) != 32:
            raise ValueError("RYOMENX_PAYLOAD_KEY must be 64 hex chars (32 bytes)")
        return key
    raise ValueError("Set RYOMENX_PAYLOAD_KEY to the existing server key; refusing to generate an incompatible payload")


def encrypt_payload(plaintext: bytes, master_key: bytes) -> tuple[bytes, bytes, bytes]:
    enc_key = hashlib.sha256(master_key + b"enc").digest()
    mac_key = hashlib.sha256(master_key + b"mac").digest()
    iv = os.urandom(16)

    cipher = Cipher(algorithms.AES(enc_key), modes.CTR(iv))
    encryptor = cipher.encryptor()
    ciphertext = encryptor.update(plaintext) + encryptor.finalize()

    tag = hmac.new(mac_key, iv + ciphertext, hashlib.sha256).digest()
    return iv, tag, ciphertext


def format_bytes(data: bytes, per_line: int = 32) -> str:
    rows = []
    for offset in range(0, len(data), per_line):
        chunk = data[offset : offset + per_line]
        rows.append("    " + ", ".join(f"0x{byte:02x}" for byte in chunk) + ",")
    return "\n".join(rows)


def render(iv: bytes, tag: bytes, ciphertext: bytes) -> str:
    return (
        '#include "RosPayloadData.h"\n\n'
        "namespace RosPayload {\n\n"
        "const std::uint8_t kPayloadIv[16] = {\n"
        + format_bytes(iv, 16)
        + "\n};\n\n"
        "const std::uint8_t kPayloadHmac[32] = {\n"
        + format_bytes(tag, 16)
        + "\n};\n\n"
        f"const std::size_t kPayloadCiphertextLength = {len(ciphertext)}u;\n\n"
        "const std::uint8_t kPayloadCiphertext[] = {\n"
        + format_bytes(ciphertext, 32)
        + "\n};\n\n} // namespace RosPayload\n"
    )


if __name__ == "__main__":
    master_key = get_master_key()
    plaintext = SOURCE.read_bytes().replace(b"\r\n", b"\n")
    iv, tag, ciphertext = encrypt_payload(plaintext, master_key)
    OUTPUT.write_text(render(iv, tag, ciphertext), encoding="utf-8")
    print(f"Encrypted {len(plaintext)} bytes from {SOURCE.name} -> {OUTPUT.name}")
