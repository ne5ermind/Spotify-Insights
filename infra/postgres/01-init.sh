#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv reader_password SPOTIFY_READER_PASSWORD
CREATE ROLE spotify_read LOGIN PASSWORD :'reader_password';
CREATE DATABASE superset;

CREATE TABLE listening_events (
    id text PRIMARY KEY,
    listened_at timestamp NOT NULL,
    listened_day date NOT NULL,
    listen_hour integer NOT NULL,
    weekday integer NOT NULL,
    ms bigint NOT NULL,
    play integer NOT NULL,
    active_day date,
    new_artist integer NOT NULL,
    artist text NOT NULL,
    track text NOT NULL,
    album text NOT NULL,
    uri text NOT NULL,
    kind text NOT NULL,
    platform text NOT NULL,
    country text NOT NULL,
    music_artist text,
    music_track text,
    music_album text,
    skipped integer,
    shuffle integer,
    offline integer,
    private integer,
    new_track boolean NOT NULL DEFAULT false,
    duration_ms bigint
);
CREATE INDEX listening_events_date ON listening_events (listened_at);
GRANT SELECT ON listening_events TO spotify_read;
REVOKE CONNECT ON DATABASE superset FROM PUBLIC;

CREATE FUNCTION longest_streak(days date[]) RETURNS bigint
LANGUAGE SQL IMMUTABLE PARALLEL SAFE AS $func$
    WITH ordered AS (
        SELECT day - (row_number() OVER (ORDER BY day))::integer AS island
        FROM unnest(days) AS day
    ), streaks AS (
        SELECT count(*) AS length FROM ordered GROUP BY island
    )
    SELECT coalesce(max(length), 0) FROM streaks
$func$;

CREATE FUNCTION top_five_share(artists text[], durations bigint[]) RETURNS numeric
LANGUAGE SQL IMMUTABLE PARALLEL SAFE AS $func$
    WITH ranked AS (
        SELECT sum(ms) AS duration, row_number() OVER (ORDER BY sum(ms) DESC) AS rank
        FROM unnest(artists, durations) AS event(artist, ms)
        GROUP BY artist
    )
    SELECT sum(duration) FILTER (WHERE rank <= 5) / nullif(sum(duration), 0)
    FROM ranked
$func$;
SQL
