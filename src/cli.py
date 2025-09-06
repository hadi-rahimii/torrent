from __future__ import annotations

import argparse
import binascii
import sys

from .torrent import parse_torrent_file, TorrentMeta
from .tracker_http import HTTPTrackerClient
from .utils import generate_peer_id
from .peer import connect_and_handshake
from .piece_manager import PieceManager
from .storage import Storage
import socket
from .tracker_udp import announce_udp
from .seeder import run_seeder


def cmd_show(args: argparse.Namespace) -> int:
    meta: TorrentMeta = parse_torrent_file(args.torrent)
    info_hash_hex = binascii.hexlify(meta.info_hash).decode("ascii")
    print(f"Name: {meta.name}")
    print(f"Info Hash: {info_hash_hex}")
    print(f"Piece Length: {meta.piece_length}")
    num_pieces = len(meta.pieces) // 20
    print(f"Pieces: {num_pieces}")
    if meta.length is not None:
        print(f"Single-file length: {meta.length}")
    if meta.files is not None:
        print("Files:")
        for f in meta.files:
            print(f"  - {f.length} bytes :: {'/'.join(f.path)}")
    if meta.announce:
        print(f"Announce: {meta.announce}")
    if meta.announce_list:
        print("Announce list:")
        for url in meta.announce_list:
            print(f"  - {url}")
    return 0


def cmd_announce(args: argparse.Namespace) -> int:
    meta: TorrentMeta = parse_torrent_file(args.torrent)
    announce_url = args.tracker or meta.announce
    if not announce_url:
        print("No announce URL found; use --tracker to specify one.")
        return 2
    peer_id = generate_peer_id()
    left = meta.length if meta.length is not None else sum(f.length for f in (meta.files or []))
    client = HTTPTrackerClient(
        announce_url=announce_url,
        info_hash=meta.info_hash,
        peer_id=peer_id,
        port=args.port,
        left=left,
        numwant=args.numwant,
    )
    resp = client.announce()
    interval = resp.get("interval", 0)
    peers = resp.get("peers", [])
    print(f"Tracker interval: {interval}")
    print(f"Peers ({len(peers)}):")
    for ip, port in peers:
        print(f"  - {ip}:{port}")
    return 0


def cmd_peer_handshake(args: argparse.Namespace) -> int:
    meta: TorrentMeta = parse_torrent_file(args.torrent)
    peer_id = generate_peer_id()
    try:
        hs = connect_and_handshake(args.host, args.port, meta.info_hash, peer_id)
    except Exception as e:
        print(f"Handshake failed: {e}")
        return 2
    print("Handshake OK")
    print(f"Peer ID: {hs.peer_id!r}")
    return 0


def _download_one_piece_from_peer(host: str, port: int, meta: TorrentMeta, pm: PieceManager, piece_index: int, timeout: float = 5.0) -> bytes | None:
    from .peer import send_handshake, recv_handshake, send_interested, send_request, recv_message
    peer_id = generate_peer_id()
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(timeout)
            send_handshake(s, meta.info_hash, peer_id)
            recv_handshake(s)
            send_interested(s)
            # naive: request piece in 16KiB blocks
            block_size = 16 * 1024
            piece_len = pm.piece_lengths[piece_index]
            full = bytearray(piece_len)
            received = 0
            for begin in range(0, piece_len, block_size):
                req_len = min(block_size, piece_len - begin)
                send_request(s, piece_index, begin, req_len)
                while True:
                    msg_id, payload = recv_message(s)
                    if msg_id == 7:  # piece
                        idx, off = int.from_bytes(payload[0:4], 'big'), int.from_bytes(payload[4:8], 'big')
                        block = payload[8:]
                        if idx == piece_index and off == begin and len(block) == req_len:
                            full[off:off+req_len] = block
                            received += req_len
                            break
                    elif msg_id in (0, 1, 5):
                        # choke/unchoke/bitfield: ignore for now
                        continue
                    else:
                        # other messages ignored in minimal client
                        continue
            return bytes(full)
    except Exception:
        return None


def cmd_download(args: argparse.Namespace) -> int:
    meta: TorrentMeta = parse_torrent_file(args.torrent)
    announce_url = args.tracker or meta.announce
    if not announce_url:
        print("No announce URL found; use --tracker.")
        return 2
    
    peer_id = generate_peer_id()
    left = meta.length if meta.length is not None else sum(f.length for f in (meta.files or []))
    
    # Check if it's a UDP tracker
    if announce_url.startswith("udp://"):
        try:
            from .tracker_udp import announce_udp
            resp = announce_udp(announce_url, meta.info_hash, peer_id, args.port, left, numwant=args.numwant)
        except Exception as e:
            print(f"UDP announce failed: {e}")
            return 2
    else:
        # HTTP tracker
        tr = HTTPTrackerClient(announce_url, meta.info_hash, peer_id, port=args.port, left=left, numwant=args.numwant)
        try:
            resp = tr.announce()
        except Exception as e:
            print(f"HTTP announce failed: {e}")
            return 2
    
    peers = resp.get("peers", [])
    if not peers:
        print("No peers received from tracker.")
        return 2
    
    pm = PieceManager(meta)
    st = Storage(meta, args.out)
    print(f"Got {len(peers)} peers. Starting download of {pm.num_pieces} pieces...")
    
    # Try each peer until we get pieces
    for host, port in peers:
        print(f"Trying peer {host}:{port}...")
        while True:
            if pm.is_complete():
                print("Download complete!")
                return 0
            idx = pm.next_missing_piece()
            if idx is None:
                break
            data = _download_one_piece_from_peer(host, port, meta, pm, idx)
            if data is None:
                # try next peer
                pm.states[idx].requested = False
                break
            if pm.verify_and_mark(idx, data):
                st.write_piece(idx, data)
                print(f"Piece {idx} done ({len(data)} bytes)")
            else:
                print(f"Piece {idx} failed hash; retry later")
                pm.states[idx].requested = False
    
    print("Ran out of peers; incomplete download.")
    return 1


def cmd_announce_udp(args: argparse.Namespace) -> int:
    meta: TorrentMeta = parse_torrent_file(args.torrent)
    peer_id = generate_peer_id()
    left = meta.length if meta.length is not None else sum(f.length for f in (meta.files or []))
    try:
        resp = announce_udp(args.tracker, meta.info_hash, peer_id, args.port, left, numwant=args.numwant)
    except Exception as e:
        print(f"UDP announce failed: {e}")
        return 2
    print(f"Tracker interval: {resp.get('interval', 0)}")
    peers = resp.get("peers", [])
    print(f"Peers ({len(peers)}):")
    for ip, port in peers:
        print(f"  - {ip}:{port}")
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    meta: TorrentMeta = parse_torrent_file(args.torrent)
    st = Storage(meta, args.out)
    peer_id = generate_peer_id()
    print(f"Seeding on port {args.port} ... Press Ctrl+C to stop.")
    try:
        run_seeder(meta, st, peer_id, port=args.port)
    except KeyboardInterrupt:
        print("Stopped seeding.")
    return 0

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pytorrent", description="Minimal BitTorrent CLI client")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_show = sub.add_parser("show", help="Show parsed torrent metadata")
    p_show.add_argument("torrent", help="Path to .torrent file")
    p_show.set_defaults(func=cmd_show)

    p_announce = sub.add_parser("announce", help="Announce to HTTP tracker and print peers")
    p_announce.add_argument("torrent", help="Path to .torrent file")
    p_announce.add_argument("--tracker", help="Override announce URL", default=None)
    p_announce.add_argument("--port", type=int, default=6881)
    p_announce.add_argument("--numwant", type=int, default=50)
    p_announce.set_defaults(func=cmd_announce)

    p_phs = sub.add_parser("peer-handshake", help="Connect to a peer and perform BitTorrent handshake")
    p_phs.add_argument("torrent", help="Path to .torrent file")
    p_phs.add_argument("host", help="Peer host/IP")
    p_phs.add_argument("port", type=int, help="Peer port")
    p_phs.set_defaults(func=cmd_peer_handshake)

    p_dl = sub.add_parser("download", help="Download torrent from peers (basic)")
    p_dl.add_argument("torrent", help="Path to .torrent file")
    p_dl.add_argument("--tracker", help="Override announce URL", default=None)
    p_dl.add_argument("--port", type=int, default=6881)
    p_dl.add_argument("--numwant", type=int, default=30)
    p_dl.add_argument("--out", default=".", help="Download directory")
    p_dl.set_defaults(func=cmd_download)

    p_audp = sub.add_parser("announce-udp", help="Announce to UDP tracker and print peers")
    p_audp.add_argument("torrent", help="Path to .torrent file")
    p_audp.add_argument("--tracker", required=True, help="UDP tracker URL")
    p_audp.add_argument("--port", type=int, default=6881)
    p_audp.add_argument("--numwant", type=int, default=50)
    p_audp.set_defaults(func=cmd_announce_udp)

    p_seed = sub.add_parser("seed", help="Run a simple seeder for this torrent")
    p_seed.add_argument("torrent", help="Path to .torrent file")
    p_seed.add_argument("--out", default=".", help="Download directory")
    p_seed.add_argument("--port", type=int, default=6881)
    p_seed.set_defaults(func=cmd_seed)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())


