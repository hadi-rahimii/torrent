from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Tuple

from .torrent import TorrentMeta, FileEntry


@dataclass
class FileSpan:
    path: str
    length: int
    start: int  # global start offset in torrent payload
    end: int    # exclusive


class Storage:
    """Maps piece/block writes to files on disk.

    Works for single-file and multi-file torrents. Paths are created under a
    given download directory.
    """

    def __init__(self, meta: TorrentMeta, download_dir: str) -> None:
        self.meta = meta
        self.download_dir = download_dir
        self.total_length = self._compute_total_length(meta)
        self.spans: List[FileSpan] = self._build_spans(meta)
        self._ensure_paths()

    def _compute_total_length(self, meta: TorrentMeta) -> int:
        if meta.length is not None:
            return meta.length
        assert meta.files is not None
        return sum(f.length for f in meta.files)

    def _build_spans(self, meta: TorrentMeta) -> List[FileSpan]:
        spans: List[FileSpan] = []
        base = os.path.join(self.download_dir, meta.name)
        if meta.length is not None:
            # single file
            start = 0
            end = meta.length
            spans.append(FileSpan(path=base, length=meta.length, start=start, end=end))
            return spans
        # multi-file
        assert meta.files is not None
        cur = 0
        for f in meta.files:
            rel = os.path.join(*f.path)
            path = os.path.join(base, rel)
            spans.append(FileSpan(path=path, length=f.length, start=cur, end=cur + f.length))
            cur += f.length
        return spans

    def _ensure_paths(self) -> None:
        for span in self.spans:
            parent = os.path.dirname(span.path)
            if parent and not os.path.exists(parent):
                os.makedirs(parent, exist_ok=True)
            if not os.path.exists(span.path):
                # pre-create empty file
                with open(span.path, "wb") as f:
                    pass

    def write_piece(self, piece_index: int, piece_data: bytes) -> None:
        """Write a verified piece to disk at the correct global offset."""
        offset = piece_index * self.meta.piece_length
        self._write_at(offset, piece_data)

    def _write_at(self, global_offset: int, data: bytes) -> None:
        remaining = memoryview(data)
        off = global_offset
        for span in self.spans:
            if off >= global_offset + len(data):
                break
            # overlap of [off, off+len(remaining)) with [span.start, span.end)
            start = max(off, span.start)
            end = min(global_offset + len(data), span.end)
            if start >= end:
                continue
            # position in data and file
            data_start = start - global_offset
            length = end - start
            file_off = start - span.start
            with open(span.path, "r+b") as f:
                f.seek(file_off)
                f.write(remaining[data_start:data_start + length])

    def read_piece(self, piece_index: int) -> bytes:
        offset = piece_index * self.meta.piece_length
        length = self.meta.piece_length
        # handle last piece size
        total = self.total_length
        max_len = min(length, total - offset)
        return self._read_at(offset, max_len)

    def _read_at(self, global_offset: int, size: int) -> bytes:
        out = bytearray(size)
        written = 0
        start = global_offset
        end_target = global_offset + size
        for span in self.spans:
            s = max(start, span.start)
            e = min(end_target, span.end)
            if s >= e:
                continue
            data_start = s - global_offset
            flen = e - s
            file_off = s - span.start
            with open(span.path, "rb") as f:
                f.seek(file_off)
                chunk = f.read(flen)
                out[data_start:data_start+len(chunk)] = chunk
                written += len(chunk)
        return bytes(out[:written])


