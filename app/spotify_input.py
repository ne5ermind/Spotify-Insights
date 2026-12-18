"""Normalize events from Spotify Extended Streaming History."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite


def flag(value):
    return int(value) if isinstance(value, bool) else None


def clean(value):
    return value[:2000] if isinstance(value, str) else ""


def normalize(row):
    if not isinstance(row, dict):
        raise ValueError("Ожидался объект события.")

    stamp = row.get("ts")
    ms = row.get("ms_played")
    if not isinstance(stamp, str):
        raise ValueError("Некорректная дата.")
    if type(ms) not in (int, float) or not 0 <= ms <= 604800000 or not isfinite(ms):
        raise ValueError("Некорректная длительность.")
    stamp = datetime.fromisoformat(stamp)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    stamp = stamp.astimezone(timezone.utc).isoformat(timespec="milliseconds")

    track = row.get("master_metadata_track_name")
    artist = row.get("master_metadata_album_artist_name")
    uri = row.get("spotify_track_uri")
    kind = "music" if track else "unknown"
    if row.get("episode_name"):
        kind = "podcast"
        track = row["episode_name"]
        artist = row.get("episode_show_name")
        uri = row.get("spotify_episode_uri")
    elif row.get("audiobook_title"):
        kind = "audiobook"
        artist = row["audiobook_title"]
        track = row.get("audiobook_chapter_title") or artist
        uri = row.get("audiobook_chapter_uri")

    # Keep the same field order and event IDs as the batches already in HDFS.
    values = (
        stamp, int(ms), clean(track), clean(artist),
        clean(row.get("master_metadata_album_album_name")), clean(uri), kind,
        clean(row.get("platform")) or "Неизвестно",
        clean(row.get("conn_country")) or "Неизвестно",
        *(flag(row.get(key)) for key in ("skipped", "shuffle", "offline", "incognito_mode")),
    )
    return (sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest(), *values)


def load_export(path):
    body = path.read_bytes()
    entries = json.loads(body.decode("utf-8-sig"))
    if not isinstance(entries, list):
        raise ValueError(f"{path.name}: нужен JSON-массив истории Spotify.")

    rows = []
    for row in entries:
        try:
            rows.append(normalize(row))
        except (ValueError, OverflowError):
            continue
    if not rows:
        raise ValueError(f"{path.name}: не найдено корректных событий прослушивания.")
    return sha256(body).hexdigest(), rows, {
        "total": len(entries),
        "invalid": len(entries) - len(rows),
    }
