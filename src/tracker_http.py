from __future__ import annotations

import hashlib
import os
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from .bencode import bdecode
from .utils import compact_peer_bytes_to_list


class TrackerHTTPError(Exception):
    pass


class HTTPTrackerClient:
    def __init__(
        self,
        announce_url: str,
        info_hash: bytes,
        peer_id: bytes,
        port: int = 6881,
        uploaded: int = 0,
        downloaded: int = 0,
        left: Optional[int] = None,
        numwant: int = 50,
        timeout: float = 10.0,
    ) -> None:
        self.announce_url = announce_url
        self.info_hash = info_hash
        self.peer_id = peer_id
        self.port = port
        self.uploaded = uploaded
        self.downloaded = downloaded
        self.left = left
        self.numwant = numwant
        self.timeout = timeout

    def _build_url(self, event: Optional[str] = None) -> str:
        params = {
            "info_hash": self.info_hash,
            "peer_id": self.peer_id,
            "port": str(self.port).encode("ascii"),
            "uploaded": str(self.uploaded).encode("ascii"),
            "downloaded": str(self.downloaded).encode("ascii"),
            "left": str(self.left if self.left is not None else 0).encode("ascii"),
            "compact": b"1",
            "numwant": str(self.numwant).encode("ascii"),
            "supportcrypto": b"1",
        }
        if event is not None:
            params["event"] = event.encode("ascii")

        # Percent-encode binary params
        qparts = []
        for key, val in params.items():
            if isinstance(val, bytes):
                enc_val = urllib.parse.quote_from_bytes(val, safe="")
            else:
                enc_val = urllib.parse.quote(str(val), safe="")
            qparts.append(f"{key}={enc_val}")
        query = "&".join(qparts)
        sep = "&" if ("?" in self.announce_url) else "?"
        return f"{self.announce_url}{sep}{query}"

    def announce(self, event: Optional[str] = None) -> Dict[str, object]:
        url = self._build_url(event)
        req = urllib.request.Request(url, headers={"User-Agent": "PyTorrent/0.1"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = resp.read()
        decoded = bdecode(data)
        if not isinstance(decoded, dict):
            raise TrackerHTTPError("Invalid tracker response: not a dict")

        # Expected keys: interval, peers (compact), peers6 (optional)
        result: Dict[str, object] = {}
        interval = decoded.get(b"interval")
        if isinstance(interval, int):
            result["interval"] = interval
        peers_compact = decoded.get(b"peers")
        if isinstance(peers_compact, bytes):
            result["peers"] = compact_peer_bytes_to_list(peers_compact)
        else:
            # Non-compact dictionary form not implemented here
            result["peers"] = []
        complete = decoded.get(b"complete")
        if isinstance(complete, int):
            result["complete"] = complete
        incomplete = decoded.get(b"incomplete")
        if isinstance(incomplete, int):
            result["incomplete"] = incomplete
        return result


