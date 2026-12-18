"""Commit immutable Parquet batches to HDFS."""
from uuid import uuid4

from pyspark.sql import types as T


EVENT_SCHEMA = T.StructType([
    T.StructField("id", T.StringType(), False),
    T.StructField("ts", T.StringType(), False),
    T.StructField("ms", T.LongType(), False),
    *[T.StructField(name, T.StringType(), False) for name in
      ("track", "artist", "album", "uri", "kind", "platform", "country")],
    *[T.StructField(name, T.IntegerType()) for name in
      ("skipped", "shuffle", "offline", "private")],
])


class History:
    def __init__(self, spark, root):
        if not root.startswith("hdfs://"):
            raise ValueError("SPOTIFY_HDFS_ROOT должен быть адресом HDFS.")
        self.spark = spark
        self.root = root.rstrip("/")
        self.batches = self.root + "/batches"
        self.path = spark.sparkContext._jvm.org.apache.hadoop.fs.Path
        self.fs = self.path(self.root).getFileSystem(
            spark.sparkContext._jsc.hadoopConfiguration()
        )

    def save(self, digest, rows):
        destination = self.path(f"{self.batches}/{digest}")
        if self.fs.exists(destination):
            return False
        stage = f"{self.root}/staging/{uuid4().hex}"
        if not self.fs.mkdirs(self.path(self.batches)):
            raise OSError("Не удалось создать каталог HDFS.")
        try:
            self.spark.createDataFrame(rows, EVENT_SCHEMA).dropDuplicates(["id"]).write.parquet(stage)
            if not self.fs.rename(self.path(stage), destination):
                raise OSError("Не удалось перенести пакет в каталог HDFS.")
        finally:
            self.fs.delete(self.path(stage), True)
        return True

    def read(self):
        directory = self.path(self.batches)
        if not self.fs.exists(directory) or not self.fs.listStatus(directory):
            return self.spark.createDataFrame([], EVENT_SCHEMA)
        return (self.spark.read.schema(EVENT_SCHEMA).option("recursiveFileLookup", "true")
                .parquet(self.batches).dropDuplicates(["id"]))
