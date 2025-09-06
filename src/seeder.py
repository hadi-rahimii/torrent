from __future__ import annotations

import socket
import struct
import threading
from typing import Tuple

from .peer import recv_message, send_handshake, recv_handshake, PeerWireError
from .storage import Storage
from .torrent import TorrentMeta


def _send_piece(sock: socket.socket, index: int, begin: int, block: bytes) -> None:
    length = 1 + 4 + 4 + len(block)
    sock.sendall(struct.pack(">I", length))
    sock.sendall(b"\x07")  # piece id
    sock.sendall(struct.pack(">II", index, begin))
    sock.sendall(block)


def _handle_peer(conn: socket.socket, addr: Tuple[str, int], meta: TorrentMeta, peer_id: bytes, storage: Storage) -> None:
    try:
        recv = conn.recv
        # read their handshake, then reply ours
        hs = recv_handshake(conn)
        send_handshake(conn, meta.info_hash, peer_id)
        while True:
            msg_id, payload = recv_message(conn)
            if msg_id is None:
                continue
            if msg_id == 2:  # interested
                # send unchoke
                conn.sendall(struct.pack(">IB", 1, 1))
            elif msg_id == 6:  # request
                index = int.from_bytes(payload[0:4], 'big')
                begin = int.from_bytes(payload[4:8], 'big')
                length = int.from_bytes(payload[8:12], 'big')
                piece = storage.read_piece(index)
                block = piece[begin:begin+length]
                _send_piece(conn, index, begin, block)
            else:
                # ignore other messages
                pass
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def run_seeder(meta: TorrentMeta, storage: Storage, peer_id: bytes, host: str = "0.0.0.0", port: int = 6881) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(50)
        while True:
            conn, addr = srv.accept()
            t = threading.Thread(target=_handle_peer, args=(conn, addr, meta, peer_id, storage), daemon=True)
            t.start()


