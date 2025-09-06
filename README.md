# PyTorrent (Educational BitTorrent CLI)

Minimal BitTorrent client implemented from scratch for educational purposes.

## Status

- Implemented: bencode, .torrent parsing, HTTP/UDP tracker, peer handshake/messages (minimal), piece manager, storage, CLI (show/announce/announce-udp/peer-handshake/download/seed)
- Next: robust download scheduling, multiple concurrent peers, retries/backoff, DHT (optional)

## Requirements

- Python 3.10+
- Use only standard libraries for protocol logic (`socket`, `hashlib`, `struct`, etc.)

## Usage

```bash
# Show parsed metadata and info hash
python -m src.cli show path/to/file.torrent

# HTTP/UDP tracker announce
python -m src.cli announce path/to/file.torrent
python -m src.cli announce-udp path/to/file.torrent --tracker "udp://tracker.example:80/announce"

# Download (basic, single peer at a time)
python -m src.cli download path/to/file.torrent --out ./downloads

# Seed (serve pieces from existing download dir)
python -m src.cli seed path/to/file.torrent --out ./downloads
```

## Project Structure

```
src/
  bencode.py   # bencode encoder/decoder
  torrent.py   # .torrent parser and info-hash computation
  cli.py       # CLI (show/announce/announce-udp/peer-handshake/download/seed)
  tracker_http.py  # HTTP tracker client (stdlib)
  tracker_udp.py   # UDP tracker client
  peer.py      # Peer wire handshake + minimal messages
  piece_manager.py # piece selection/verification
  storage.py   # maps piece offsets to files
  utils.py     # peer_id and helpers
```

## Notes

- Keys in bencoded dicts are sorted lexicographically when encoding.
- Decoding returns bytes for byte strings; higher layers convert to str where appropriate.
- Info hash is computed as SHA1 over the bencoded `info` dictionary.
