from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .bencode import bdecode, bencode


@dataclass
class FileEntry:
    length: int
    path: List[str]


@dataclass
class TorrentMeta:
    announce: Optional[str]
    announce_list: List[str]
    creation_date: Optional[int]
    comment: Optional[str]
    created_by: Optional[str]
    encoding: Optional[str]

    piece_length: int
    pieces: bytes  # concatenated 20-byte SHA1 hashes
    private: Optional[int]

    name: str
    length: Optional[int]  # single-file torrents
    files: Optional[List[FileEntry]]  # multi-file torrents

    info_hash: bytes  # 20-byte sha1 of bencoded info dict


def _get_bytes_str(d: Dict[bytes, Any], key: bytes) -> Optional[str]:
    val = d.get(key)
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8")
        except UnicodeDecodeError:
            return val.decode("latin-1", errors="replace")
    return None


def _require_int(d: Dict[bytes, Any], key: bytes) -> int:
    val = d.get(key)
    if not isinstance(val, int):
        raise ValueError(f"Missing or invalid integer for key {key!r}")
    return val


def _require_bytes(d: Dict[bytes, Any], key: bytes) -> bytes:
    val = d.get(key)
    if not isinstance(val, bytes):
        raise ValueError(f"Missing or invalid bytes for key {key!r}")
    return val


def parse_torrent_bytes(data: bytes) -> TorrentMeta:
    root = bdecode(data)
    if not isinstance(root, dict):
        raise ValueError(".torrent root must be a dict")

    info = root.get(b"info")
    if not isinstance(info, dict):
        raise ValueError(".torrent missing 'info' dict")

    # Compute info_hash from raw bencoded bytes of the info dictionary
    info_bencoded = bencode(info)
    info_hash = hashlib.sha1(info_bencoded).digest()

    # Top-level metadata
    announce = _get_bytes_str(root, b"announce")

    announce_list: List[str] = []
    raw_announce_list = root.get(b"announce-list")
    if isinstance(raw_announce_list, list):
        for tier in raw_announce_list:
            if isinstance(tier, list):
                for url in tier:
                    if isinstance(url, bytes):
                        try:
                            announce_list.append(url.decode("utf-8"))
                        except UnicodeDecodeError:
                            announce_list.append(url.decode("latin-1", errors="replace"))

    creation_date = root.get(b"creation date") if isinstance(root.get(b"creation date"), int) else None
    comment = _get_bytes_str(root, b"comment")
    created_by = _get_bytes_str(root, b"created by")
    encoding = _get_bytes_str(root, b"encoding")

    # Info dict required fields
    piece_length = _require_int(info, b"piece length")
    pieces = _require_bytes(info, b"pieces")
    private = info.get(b"private") if isinstance(info.get(b"private"), int) else None

    name_b = _require_bytes(info, b"name")
    try:
        name = name_b.decode("utf-8")
    except UnicodeDecodeError:
        name = name_b.decode("latin-1", errors="replace")

    # Single-file vs multi-file
    length = info.get(b"length") if isinstance(info.get(b"length"), int) else None
    files: Optional[List[FileEntry]] = None
    raw_files = info.get(b"files")
    if raw_files is not None:
        if not isinstance(raw_files, list):
            raise ValueError("'files' must be a list for multi-file torrents")
        files = []
        for entry in raw_files:
            if not isinstance(entry, dict):
                raise ValueError("Invalid file entry in 'files'")
            flen = _require_int(entry, b"length")
            raw_path = entry.get(b"path")
            if not isinstance(raw_path, list) or not raw_path:
                raise ValueError("Invalid 'path' in file entry")
            path_components: List[str] = []
            for comp in raw_path:
                if not isinstance(comp, bytes):
                    raise ValueError("Path components must be bytes")
                try:
                    path_components.append(comp.decode("utf-8"))
                except UnicodeDecodeError:
                    path_components.append(comp.decode("latin-1", errors="replace"))
            files.append(FileEntry(length=flen, path=path_components))

    return TorrentMeta(
        announce=announce,
        announce_list=announce_list,
        creation_date=creation_date,
        comment=comment,
        created_by=created_by,
        encoding=encoding,
        piece_length=piece_length,
        pieces=pieces,
        private=private,
        name=name,
        length=length,
        files=files,
        info_hash=info_hash,
    )


def parse_torrent_file(path: str) -> TorrentMeta:
    with open(path, "rb") as f:
        data = f.read()
    return parse_torrent_bytes(data)


