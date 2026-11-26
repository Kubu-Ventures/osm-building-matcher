"""Turn a WhatsApp chat export (the .txt inside the zip) into point GeoJSON.

Each shared location ("location: https://maps.google.com/?q=LAT,LNG") is one
point. Every later text or photo from the same sender, up to their next
location, belongs to that point. "Accurate to N m" in those texts becomes
``accuracy_m``, which the matcher then uses in place of the default.

Sender names are replaced with "reporter-1", "reporter-2", ... unless
``keep_names`` is set, so the output can be shared without contact names.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# Android: "20/11/2026, 19:57 - Name: text" (optionally "7:57 pm")
_ANDROID = re.compile(
    r"^(\d{1,2}/\d{1,2}/\d{2,4}), (\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.?m\.?)?) - ([^:]+): (.*)$",
    re.I,
)
# iOS: "[20/11/2026, 19:57:03] Name: text"
_IOS = re.compile(
    r"^\[(\d{1,2}/\d{1,2}/\d{2,4}), (\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.?m\.?)?)\] ([^:]+): (.*)$",
    re.I,
)
_LOC = re.compile(r"maps\.google\.com/\?q=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
_ACC = re.compile(r"accurate to\s*(\d+(?:\.\d+)?)\s*m", re.I)
_MEDIA = re.compile(
    r"^<?(?:attached: )?(\S+\.(?:jpg|jpeg|png|webp|mp4|opus))>?(?:\s*\(file attached\))?", re.I
)
_INVISIBLE = dict.fromkeys(map(ord, "‎‏‪‬"), None)


def parse_chat(text: str, keep_names: bool = False) -> dict:
    msgs: list[dict] = []
    for raw in text.splitlines():
        raw = raw.translate(_INVISIBLE)
        m = _ANDROID.match(raw) or _IOS.match(raw)
        if m:
            msgs.append({"date": m[1], "time": m[2], "user": m[3].strip(), "text": m[4]})
        elif msgs:  # continuation of a multi-line message
            msgs[-1]["text"] += "\n" + raw

    points: list[dict] = []
    for msg in msgs:
        loc = _LOC.search(msg["text"])
        if loc:
            points.append(
                {"lat": float(loc[1]), "lng": float(loc[2]), "date": msg["date"],
                 "time": msg["time"], "user": msg["user"], "texts": [], "photos": []}
            )
        elif points and msg["user"] == points[-1]["user"]:
            media = _MEDIA.match(msg["text"].strip())
            if media:
                points[-1]["photos"].append(media[1])
            else:
                points[-1]["texts"].append(msg["text"])

    aliases: dict[str, str] = {}
    feats = []
    for i, p in enumerate(points, 1):
        text = " | ".join(p["texts"])
        acc = _ACC.search(text)
        user = p["user"] if keep_names else aliases.setdefault(p["user"], f"reporter-{len(aliases) + 1}")
        pid = f"P{i:02d}"
        feats.append(
            {
                "type": "Feature",
                "id": pid,
                "geometry": {"type": "Point", "coordinates": [p["lng"], p["lat"]]},
                "properties": {
                    "id": pid,
                    "message": text,
                    "accuracy_m": float(acc[1]) if acc else None,
                    "photos": p["photos"],
                    "username": user,
                    "time": f"{p['date']} {p['time']}",
                },
            }
        )
    return {"type": "FeatureCollection", "features": feats}


def convert(src: Path, dest: Path, keep_names: bool = False) -> dict:
    data = parse_chat(Path(src).read_text(encoding="utf-8"), keep_names)
    Path(dest).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data
