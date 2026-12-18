"""Build the event-level analytics dataset with Spark."""
from pyspark.sql import functions as F
from pyspark.sql.window import Window


def enrich(events, timezone):
    local = F.from_utc_timestamp(F.to_timestamp("ts"), timezone)
    music = F.col("kind") == "music"
    positive = F.col("ms") > 0
    artist_play = music & (F.col("artist") != "") & (F.col("ms") >= 30000)
    first_listen = Window.partitionBy("artist").orderBy("ts", "id")
    discoveries = events.where(artist_play).select(
        "id", F.row_number().over(first_listen).alias("listen_order")
    ).where(F.col("listen_order") == 1).select("id", F.lit(1).alias("new_artist"))
    enriched = events.join(discoveries, "id", "left").select(
        "id", "ts", "ms", "track", "artist", "album", "uri", "kind", "platform", "country",
        "skipped", "shuffle", "offline", "private",
        F.date_format(local, "yyyy-MM-dd HH:mm:ss.SSS").alias("listened_at"),
        F.to_date(local).alias("listened_day"),
        F.hour(local).alias("listen_hour"),
        ((F.dayofweek(local) + 5) % 7 + 1).alias("weekday"),
        (F.col("ms") >= 30000).cast("int").alias("play"),
        F.when(positive, F.to_date(local)).alias("active_day"),
        F.when(music & positive & (F.col("artist") != ""), F.col("artist")).alias("music_artist"),
        F.when(music & positive & (F.col("track") != ""),
               F.when(F.col("uri") != "", F.col("uri"))
               .otherwise(F.to_json(F.array("artist", "track")))).alias("music_track"),
        F.when(music & positive & (F.col("album") != ""),
               F.to_json(F.array("artist", "album"))).alias("music_album"),
        F.coalesce("new_artist", F.lit(0)).alias("new_artist"),
    )
    first_track = Window.partitionBy("music_track", F.when(F.col("music_track").isNull(), F.col("id")))
    first_track = first_track.orderBy("ts", "id")
    return enriched.withColumn(
        "new_track", F.col("music_track").isNotNull() & (F.row_number().over(first_track) == 1),
    ).drop("ts")
