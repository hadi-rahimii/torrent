from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import List, Optional

from .torrent import TorrentMeta


@dataclass
class PieceState:
    index: int
    length: int
    have: bool = False
    requested: bool = False


class PieceManager:
    def __init__(self, meta: TorrentMeta) -> None:
        self.meta = meta
        self.num_pieces = len(meta.pieces) // 20
        # Last piece may be shorter
        total_length = meta.length if meta.length is not None else sum(f.length for f in (meta.files or []))
        self.piece_lengths: List[int] = [meta.piece_length] * self.num_pieces
        if self.num_pieces:
            last_len = total_length - (self.num_pieces - 1) * meta.piece_length
            self.piece_lengths[-1] = last_len
        self.states = [PieceState(i, self.piece_lengths[i]) for i in range(self.num_pieces)]

    def next_missing_piece(self) -> Optional[int]:
        for s in self.states:
            if not s.have and not s.requested:
                s.requested = True
                return s.index
        return None

    def verify_and_mark(self, index: int, data: bytes) -> bool:
        expected = self.meta.pieces[index*20:(index+1)*20]
        actual = hashlib.sha1(data).digest()
        if actual == expected:
            self.states[index].have = True
            return True
        # Reset request state so it can be retried
        self.states[index].requested = False
        return False

    def is_complete(self) -> bool:
        return all(s.have for s in self.states)


