"""Regenerates the Instagram export fixture with authentic mojibake encoding.

Instagram's export writes UTF-8 bytes escaped as latin-1 code points; this
script applies the same transformation to clean Turkish source text.
Run from the repo root: python tests/fixtures/make_fixture.py
"""

import json
from pathlib import Path


def mojibake(s: str) -> str:
    return s.encode("utf-8").decode("latin-1")


THREAD = {
    "participants": [{"name": mojibake("Ayşe")}, {"name": mojibake("Doğukan")}],
    "messages": [
        {
            "sender_name": mojibake("Doğukan"),
            "timestamp_ms": 1750000200000,
            "content": mojibake("Walter's Coffee Roastery deniyor sanırım"),
        },
        {
            "sender_name": mojibake("Doğukan"),
            "timestamp_ms": 1750000100000,
            "content": "ok",
        },
        {
            "sender_name": mojibake("Ayşe"),
            "timestamp_ms": 1750000000000,
            "content": mojibake("Burayı kesin gidelim, çok güzel gözüküyor"),
            "share": {
                "link": "https://www.instagram.com/reel/ABC123/",
                "share_text": mojibake("Kadıköy'de harika bir kahveci"),
            },
        },
    ],
    "title": mojibake("Ayşe"),
}

out = Path(__file__).parent / "export" / "messages" / "inbox" / "ayse_thread" / "message_1.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(THREAD, indent=2, ensure_ascii=True), encoding="utf-8")
print(f"wrote {out}")
