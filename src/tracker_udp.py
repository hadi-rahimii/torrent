from __future__ import annotations

import os
import random
import socket
import struct
from typing import Dict, List, Tuple

from .utils import compact_peer_bytes_to_list


class UDPTrackerError(Exception):
    pass


_PROTO_ID = 0x41727101980


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise UDPTrackerError("socket closed")
        buf += chunk
    return bytes(buf)


def _connect(sock: socket.socket, addr: Tuple[str, int], timeout: float) -> Tuple[int, int]:
    trans_id = random.randint(0, 0xFFFFFFFF)
    pkt = struct.pack(
        ">QLL",
        _PROTO_ID,
        0,  # action: connect
        trans_id,
    )
    sock.sendto(pkt, addr)
    sock.settimeout(timeout)
    data, _ = sock.recvfrom(16)
    if len(data) < 16:
        raise UDPTrackerError("short connect response")
    action, rtrans, conn_hi, conn_lo = struct.unpack(
        ">LLLQ", data[:24]
    ) if len(data) >= 24 else (None, None, None, None)
    if len(data) >= 16 and action is None:
        action, rtrans, conn_id = struct.unpack(
            ">LLQ", data[:16]
        )
        if action != 0 or rtrans != trans_id:
            raise UDPTrackerError("invalid connect response")
        return trans_id, conn_id
    # Fallback parse for some trackers (24 bytes seen rarely)
    if action != 0 or rtrans != trans_id:
        raise UDPTrackerError("invalid connect response (24b)")
    conn_id = (conn_hi << 32) | conn_lo
    return trans_id, conn_id


def _announce(
    sock: socket.socket,
    addr: Tuple[str, int],
    conn_id: int,
    info_hash: bytes,
    peer_id: bytes,
    port: int,
    downloaded: int,
    left: int,
    uploaded: int,
    numwant: int,
    timeout: float,
) -> Dict[str, object]:
    if len(info_hash) != 20 or len(peer_id) != 20:
        raise UDPTrackerError("invalid info_hash/peer_id")
    trans_id = random.randint(0, 0xFFFFFFFF)
    key = random.randint(0, 0xFFFFFFFF)
    pkt = struct.pack(
        ">QLL20s20sQQQLLLlH",
        conn_id,
        1,  # action: announce
        trans_id,
        info_hash,
        peer_id,
        downloaded,
        left,
        uploaded,
        0,  # event none
        0,  # IP address (default)
        key,
        numwant,
        port,
    )
    sock.sendto(pkt, addr)
    sock.settimeout(timeout)
    data, _ = sock.recvfrom(1500)
    if len(data) < 20:
        raise UDPTrackerError("short announce response")
    action, rtrans, interval, leechers, seeders = struct.unpack(
        ">LLLLL", data[:20]
    )
    if action != 1 or rtrans != trans_id:
        raise UDPTrackerError("invalid announce response")
    peers_compact = data[20:]
    return {
        "interval": interval,
        "incomplete": leechers,
        "complete": seeders,
        "peers": compact_peer_bytes_to_list(peers_compact),
    }


def announce_udp(url: str, info_hash: bytes, peer_id: bytes, port: int, left: int, numwant: int = 50, timeout: float = 5.0) -> Dict[str, object]:
    # url like udp://host:port/announce
    if not url.startswith("udp://"):
        raise UDPTrackerError("not a udp tracker url")
    hostport = url[6:].split("/", 1)[0]
    if ":" in hostport:
        host, sport = hostport.split(":", 1)
        tport = int(sport)
    else:
        host, tport = hostport, 80
    addr = (host, tport)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        _, conn_id = _connect(sock, addr, timeout)
        return _announce(sock, addr, conn_id, info_hash, peer_id, port, 0, left, 0, numwant, timeout)


