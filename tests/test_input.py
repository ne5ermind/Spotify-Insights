import json
from pathlib import Path
import tempfile
import unittest

from app.spotify_input import load_export, normalize


class SpotifyInputTests(unittest.TestCase):
    def test_timezone_and_stable_ids(self):
        event = {
            "ts": "2025-01-01T12:00:00Z",
            "ms_played": 30000,
            "master_metadata_album_artist_name": "Artist",
            "master_metadata_track_name": "Track",
        }
        local = {**event, "ts": "2025-01-01T15:00:00+03:00", "ip_addr": "192.0.2.1"}
        self.assertEqual(normalize(event), normalize(local))

    def test_import_counts_invalid_events(self):
        entries = [
            {"ts": "2025-01-01T12:00:00Z", "ms_played": 28000, "episode_name": "Episode",
             "skipped": False},
            {"ts": "bad", "ms_played": 1},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            path.write_text(json.dumps(entries), encoding="utf-8-sig")
            digest, rows, stats = load_export(path)
            self.assertEqual(stats, {"total": 2, "invalid": 1})
            self.assertEqual(rows[0][3], "Episode")
            self.assertEqual(rows[0][7], "podcast")
            self.assertEqual(rows[0][10], 0)
            self.assertEqual(digest, load_export(path)[0])
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_export(path)


if __name__ == "__main__":
    unittest.main()
