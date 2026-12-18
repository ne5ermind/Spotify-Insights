"""Publish a Spark dataset to PostgreSQL with an atomic refresh."""
from psycopg import sql


def ensure_schema(connection):
    with connection.cursor() as cursor:
        cursor.execute("""
            ALTER TABLE listening_events
                ADD COLUMN IF NOT EXISTS new_track boolean NOT NULL DEFAULT false,
                ADD COLUMN IF NOT EXISTS duration_ms bigint
        """)


def publish(connection, events, durations=()):
    columns = sql.SQL(", ").join(map(sql.Identifier, events.columns))
    with connection.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS track_durations (
                uri text PRIMARY KEY,
                duration_ms bigint NOT NULL CHECK (duration_ms > 0)
            )
        """)
        if durations:
            cursor.executemany("""
                INSERT INTO track_durations (uri, duration_ms) VALUES (%s, %s)
                ON CONFLICT (uri) DO UPDATE SET duration_ms = EXCLUDED.duration_ms
            """, durations)
        cursor.execute("CREATE TEMP TABLE listening_stage (LIKE listening_events) ON COMMIT DROP")
        with cursor.copy(sql.SQL("COPY listening_stage ({}) FROM STDIN").format(columns)) as copy:
            for row in events.toLocalIterator():
                copy.write_row(row)
        cursor.execute("DELETE FROM listening_events")
        cursor.execute(sql.SQL(
            "INSERT INTO listening_events ({0}) SELECT {0} FROM listening_stage"
        ).format(columns))
        cursor.execute("""
            UPDATE listening_events AS event SET duration_ms = duration.duration_ms
            FROM track_durations AS duration
            WHERE event.uri = duration.uri AND event.kind = 'music'
        """)
        cursor.execute("ANALYZE listening_events")
