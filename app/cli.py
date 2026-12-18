"""Import Spotify exports into HDFS or rebuild the Superset dataset."""
import argparse
import csv
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo


def load_durations(path):
    durations = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"spotify_track_uri", "duration_ms"}.issubset(reader.fieldnames or ()):
            raise ValueError(f"{path}: нужны столбцы spotify_track_uri и duration_ms")
        for row in reader:
            uri = (row["spotify_track_uri"] or "").strip()
            try:
                duration = int(row["duration_ms"] or "")
                if not uri.startswith("spotify:track:") or len(uri) <= len("spotify:track:"):
                    raise ValueError
                if not 0 < duration <= 2**63 - 1:
                    raise ValueError
                if uri in durations and durations[uri] != duration:
                    raise ValueError
            except ValueError:
                raise ValueError(f"{path}:{reader.line_num}: некорректный URI или длительность") from None
            durations[uri] = duration
    return list(durations.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--files", nargs="+", type=Path, help="Spotify Extended Streaming History JSON files")
    source.add_argument("--refresh", action="store_true", help="Rebuild from HDFS")
    parser.add_argument("--durations", type=Path, help="CSV with spotify_track_uri and duration_ms")
    args = parser.parse_args()
    try:
        durations = load_durations(args.durations) if args.durations else ()
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    import psycopg
    from pyspark.sql import SparkSession

    from app.analytics import enrich
    from app.publish import ensure_schema, publish
    from app.spotify_input import load_export
    from app.storage import History

    timezone = os.environ.get("SPOTIFY_TIMEZONE", "Europe/Moscow")
    ZoneInfo(timezone)
    spark = (SparkSession.builder.appName("Spotify Insights")
             .master(os.environ.get("SPARK_MASTER", "local[2]"))
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.shuffle.partitions", "8")
             .config("spark.ui.showConsoleProgress", "false")
             .config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    reports = []
    try:
        history = History(spark, os.environ["SPOTIFY_HDFS_ROOT"])
        with psycopg.connect(os.environ["SPOTIFY_DB_DSN"]) as connection:
            with connection.transaction():
                ensure_schema(connection)
            # Serialize imports and refreshes, including HDFS commits, across containers.
            connection.execute("SELECT pg_advisory_xact_lock(681726519)")
            for path in args.files or []:
                digest, rows, stats = load_export(path)
                saved = history.save(digest, rows)
                reports.append({"file": path.name, "new_batch": saved, **stats})
            publish(connection, enrich(history.read(), timezone), durations)
        print(json.dumps({"imports": reports, "dashboard_updated": True}, ensure_ascii=False))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
