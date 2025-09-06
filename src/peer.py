from __future__ import annotations

import socket
import struct
from dataclasses import dataclass
from typing import Optional, Tuple


BT_PROTOCOL_STR = b"BitTorrent protocol"
BT_PSTRLEN = len(BT_PROTOCOL_STR)


@dataclass
class HandshakeResult:
    peer_id: bytes
    reserved: bytes


class PeerWireError(Exception):
    pass


def send_handshake(
    sock: socket.socket,
    info_hash: bytes,
    peer_id: bytes,
) -> None:
    if len(info_hash) != 20 or len(peer_id) != 20:
        raise PeerWireError("info_hash and peer_id must be 20 bytes")
    reserved = b"\x00" * 8
    payload = struct.pack(
        f">B{BT_PSTRLEN}s8s20s20s",
        BT_PSTRLEN,
        BT_PROTOCOL_STR,
        reserved,
        info_hash,
        peer_id,
    )
    _send_all(sock, payload)


def recv_handshake(sock: socket.socket) -> HandshakeResult:
    pstrlen_b = _recv_exact(sock, 1)
    if not pstrlen_b:
        raise PeerWireError("Connection closed before handshake")
    (pstrlen,) = struct.unpack(">B", pstrlen_b)
    pstr = _recv_exact(sock, pstrlen)
    if pstr != BT_PROTOCOL_STR:
        raise PeerWireError("Invalid protocol string in handshake")
    reserved = _recv_exact(sock, 8)
    info_hash = _recv_exact(sock, 20)  # discarded; caller already knows
    peer_id = _recv_exact(sock, 20)
    return HandshakeResult(peer_id=peer_id, reserved=reserved)


def connect_and_handshake(
    host: str,
    port: int,
    info_hash: bytes,
    peer_id: bytes,
    timeout: float = 5.0,
) -> HandshakeResult:
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        send_handshake(sock, info_hash, peer_id)
        hs = recv_handshake(sock)
        return hs


def _recv_exact(sock: socket.socket, nbytes: int) -> bytes:
    buf = bytearray()
    while len(buf) < nbytes:
        chunk = sock.recv(nbytes - len(buf))
        if not chunk:
            raise PeerWireError("Socket closed during read")
        buf += chunk
    return bytes(buf)


def _send_all(sock: socket.socket, data: bytes) -> None:
    view = memoryview(data)
    total = 0
    while total < len(data):
        sent = sock.send(view[total:])
        if sent == 0:
            raise PeerWireError("Socket closed during send")
        total += sent


# --- Minimal message helpers (length-prefixed) ---

def recv_message(sock: socket.socket) -> Tuple[Optional[int], bytes]:
    """Receive a full BitTorrent message.

    Returns (msg_id, payload). Keep-alive returns (None, b'').
    """
    length_bytes = _recv_exact(sock, 4)
    (length,) = struct.unpack(">I", length_bytes)
    if length == 0:
        return None, b""  # keep-alive
    msg_id_b = _recv_exact(sock, 1)
    msg_id = msg_id_b[0]
    payload_len = length - 1
    payload = _recv_exact(sock, payload_len) if payload_len > 0 else b""
    return msg_id, payload


def send_interested(sock: socket.socket) -> None:
    _send_all(sock, struct.pack(">IB", 1, 2))


def send_request(sock: socket.socket, index: int, begin: int, length: int) -> None:
    _send_all(sock, struct.pack(">IBIII", 13, 6, index, begin, length))



