from __future__ import annotations

import os
import random
import string
from typing import Tuple


def generate_peer_id(prefix: str = "-PY0001-") -> bytes:
    """Generate a 20-byte peer_id following Azureus-style prefix.

    prefix should be <= 8 chars; we'll fill the rest with random digits/letters.
    """
    if len(prefix) > 8:
        prefix = prefix[:8]
    suffix_len = 20 - len(prefix)
    alphabet = string.ascii_letters + string.digits
    suffix = "".join(random.choice(alphabet) for _ in range(suffix_len))
    return (prefix + suffix).encode("ascii")


def compact_peer_bytes_to_list(data: bytes) -> list[Tuple[str, int]]:
    """Parse compact peers format (binary) into list of (ip, port).

    Each peer is 6 bytes: 4 bytes IPv4 + 2 bytes big-endian port.
    """
    peers: list[Tuple[str, int]] = []
    for i in range(0, len(data), 6):
        chunk = data[i:i+6]
        if len(chunk) != 6:
            break
        ip = ".".join(str(b) for b in chunk[0:4])
        port = (chunk[4] << 8) | chunk[5]
        peers.append((ip, port))
    return peers


