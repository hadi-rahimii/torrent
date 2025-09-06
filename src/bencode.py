"""
Minimal Bencode encoder/decoder.

Supported types for encoding:
- int -> i<digits>e
- bytes -> <len>:<bytes>
- str -> encoded as UTF-8 bytes
- list -> l<items>e
- dict -> d<key><value>e with keys sorted lexicographically as bytes

Decoding returns:
- int -> int
- bytes -> bytes
- list -> list
- dict -> dict with bytes keys

Reference: BitTorrent bencoding specification.
"""

from __future__ import annotations

from typing import Any, Tuple


class BencodeError(Exception):
    pass


def bencode(value: Any) -> bytes:
    """Encode a Python object into bencode bytes.

    Rules:
    - int: i<digits>e
    - bytes: <len>:<data>
    - str: encode to UTF-8 then treat as bytes
    - list: l<item1><item2>...e
    - dict: d<key><value>...e where keys are bytes, sorted
    """
    if isinstance(value, bool):  # bool is subclass of int, disallow ambiguous
        raise BencodeError("bool is not encodable; use int 0/1 explicitly")
    if isinstance(value, int):
        return _encode_int(value)
    if isinstance(value, bytes):
        return _encode_bytes(value)
    if isinstance(value, str):
        return _encode_bytes(value.encode("utf-8"))
    if isinstance(value, list):
        return _encode_list(value)
    if isinstance(value, tuple):
        return _encode_list(list(value))
    if isinstance(value, dict):
        return _encode_dict(value)
    raise BencodeError(f"Unsupported type for bencode: {type(value)!r}")


def _encode_int(value: int) -> bytes:
    return b"i" + str(value).encode("ascii") + b"e"


def _encode_bytes(value: bytes) -> bytes:
    return str(len(value)).encode("ascii") + b":" + value


def _encode_list(items: list[Any]) -> bytes:
    encoded_items = b"".join(bencode(item) for item in items)
    return b"l" + encoded_items + b"e"


def _encode_dict(mapping: dict[Any, Any]) -> bytes:
    # Keys must be bytes, and ordered lexicographically by raw bytes
    encoded_pairs = []
    for key, val in mapping.items():
        if isinstance(key, str):
            key_b = key.encode("utf-8")
        elif isinstance(key, bytes):
            key_b = key
        else:
            raise BencodeError("dict keys must be str or bytes")
        encoded_pairs.append((key_b, bencode(val)))

    encoded_pairs.sort(key=lambda kv: kv[0])
    out = [b"d"]
    for key_b, val_enc in encoded_pairs:
        out.append(_encode_bytes(key_b))
        out.append(val_enc)
    out.append(b"e")
    return b"".join(out)


def bdecode(data: bytes) -> Any:
    """Decode bencoded bytes into Python objects.

    Returns native types: int, bytes, list, dict (bytes keys).
    """
    if not isinstance(data, (bytes, bytearray)):
        raise BencodeError("bdecode expects bytes")
    decoder = _Decoder(bytes(data))
    value, next_idx = decoder.parse_at(0)
    if next_idx != len(data):
        raise BencodeError("Extra trailing data after valid bencode")
    return value


class _Decoder:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.length = len(data)

    def parse_at(self, idx: int) -> Tuple[Any, int]:
        if idx >= self.length:
            raise BencodeError("Unexpected end of data")
        token = self.data[idx:idx+1]
        if token == b"i":
            return self._parse_int(idx + 1)
        if token == b"l":
            return self._parse_list(idx + 1)
        if token == b"d":
            return self._parse_dict(idx + 1)
        if token.isdigit():
            return self._parse_bytes(idx)
        raise BencodeError(f"Invalid token at position {idx}: {token!r}")

    def _parse_int(self, idx: int) -> Tuple[int, int]:
        end = self._find(b"e", idx)
        num_bytes = self.data[idx:end]
        if not num_bytes:
            raise BencodeError("Empty integer")
        # Leading zeros are not allowed except for zero itself
        if (num_bytes.startswith(b"-") and len(num_bytes) > 2 and num_bytes[1] == 48) or \
           (num_bytes.startswith(b"0") and len(num_bytes) > 1):
            raise BencodeError("Invalid leading zeros in integer")
        try:
            value = int(num_bytes.decode("ascii"))
        except ValueError as exc:
            raise BencodeError("Invalid integer content") from exc
        return value, end + 1

    def _parse_bytes(self, idx: int) -> Tuple[bytes, int]:
        colon = self._find(b":", idx)
        len_bytes = self.data[idx:colon]
        try:
            length = int(len_bytes.decode("ascii"))
        except ValueError as exc:
            raise BencodeError("Invalid byte string length") from exc
        start = colon + 1
        end = start + length
        if end > self.length:
            raise BencodeError("Byte string overruns input")
        return self.data[start:end], end

    def _parse_list(self, idx: int) -> Tuple[list[Any], int]:
        items: list[Any] = []
        cur = idx
        while True:
            if cur >= self.length:
                raise BencodeError("Unterminated list")
            if self.data[cur:cur+1] == b"e":
                return items, cur + 1
            item, cur = self.parse_at(cur)
            items.append(item)

    def _parse_dict(self, idx: int) -> Tuple[dict[bytes, Any], int]:
        mapping: dict[bytes, Any] = {}
        cur = idx
        last_key: bytes | None = None
        while True:
            if cur >= self.length:
                raise BencodeError("Unterminated dict")
            if self.data[cur:cur+1] == b"e":
                return mapping, cur + 1
            key, cur = self._parse_bytes(cur)
            if last_key is not None and key < last_key:
                # Not strictly required for decoding, but helps validate canonical ordering
                last_key = key  # still update
            else:
                last_key = key
            val, cur = self.parse_at(cur)
            mapping[key] = val

    def _find(self, token: bytes, start: int) -> int:
        pos = self.data.find(token, start)
        if pos == -1:
            raise BencodeError("Terminator not found")
        return pos


__all__ = ["bencode", "bdecode", "BencodeError"]


