
from __future__ import annotations

import pytest

from src import bencode
from src.bencode import BencodeError


def test_bencode_string():
    assert bencode.bencode("spam") == b"4:spam"
    assert bencode.bencode("") == b"0:"


def test_bencode_integer():
    assert bencode.bencode(3) == b"i3e"
    assert bencode.bencode(-3) == b"i-3e"
    assert bencode.bencode(0) == b"i0e"


def test_bencode_list():
    assert bencode.bencode([b"spam", b"eggs"]) == b"l4:spam4:eggse"
    assert bencode.bencode([]) == b"le"


def test_bencode_dict():
    # Keys must be sorted
    assert bencode.bencode({b"cow": b"moo", b"spam": b"eggs"}) == b"d3:cow3:moo4:spam4:eggse"
    assert bencode.bencode({b"spam": [b"a", b"b"]}) == b"d4:spaml1:a1:bee"
    assert bencode.bencode({}) == b"de"


def test_bdecode_string():
    assert bencode.bdecode(b"4:spam") == b"spam"


def test_bdecode_integer():
    assert bencode.bdecode(b"i3e") == 3
    assert bencode.bdecode(b"i-3e") == -3
    assert bencode.bdecode(b"i0e") == 0


def test_bdecode_list():
    assert bencode.bdecode(b"l4:spam4:eggse") == [b"spam", b"eggs"]


def test_bdecode_dict():
    assert bencode.bdecode(b"d3:cow3:moo4:spam4:eggse") == {b"cow": b"moo", b"spam": b"eggs"}
    assert bencode.bdecode(b"d4:spaml1:a1:bee") == {b"spam": [b"a", b"b"]}


def test_bdecode_errors():
    with pytest.raises(BencodeError, match="invalid token"):
        bencode.bdecode(b"i3f")
    with pytest.raises(BencodeError, match="overruns input"):
        bencode.bdecode(b"5:spam")
    with pytest.raises(BencodeError, match="Unterminated list"):
        bencode.bdecode(b"l4:spame")
    with pytest.raises(BencodeError, match="leading zeros"):
        bencode.bdecode(b"i03e")
    with pytest.raises(BencodeError, match="Extra trailing data"):
        bencode.bdecode(b"i0ee")
    with pytest.raises(BencodeError, match="Terminator not found"):
        bencode.bdecode(b"d3:cow3:moo")
