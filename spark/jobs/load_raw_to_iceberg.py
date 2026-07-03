from pyspark.sql import SparkSession


RAW_PARQUET_PATH = "s3a://raw-data/tiki_products/*.parquet"
RAW_TABLE = "tiki.tiki_raw.tiki_products"


spark = (
    SparkSession.builder.appName("Load Tiki Raw Parquet To Iceberg")
    .config(
        "spark.sql.extensions",
        "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
    )
    .config("spark.sql.catalog.tiki", "org.apache.iceberg.spark.SparkCatalog")
    .config("spark.sql.catalog.tiki.catalog-impl", "org.apache.iceberg.jdbc.JdbcCatalog")
    .config("spark.sql.catalog.tiki.uri", "jdbc:postgresql://postgres:5432/iceberg")
    .config("spark.sql.catalog.tiki.jdbc.user", "iceberg")
    .config("spark.sql.catalog.tiki.jdbc.password", "iceberg")
    .config("spark.sql.catalog.tiki.warehouse", "s3a://warehouse/")
    .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000")
    .config("spark.hadoop.fs.s3a.access.key", "admin")
    .config("spark.hadoop.fs.s3a.secret.key", "12345678")
    .config("spark.hadoop.fs.s3a.path.style.access", "true")
    .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
    .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
    .config(
        "spark.hadoop.fs.s3a.aws.credentials.provider",
        "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
    )
    .getOrCreate()
)


spark.sql("CREATE NAMESPACE IF NOT EXISTS tiki.tiki_raw")

df = spark.read.parquet(RAW_PARQUET_PATH)

(
    df.writeTo(RAW_TABLE)
    .using("iceberg")
    .tableProperty("format-version", "2")
    .createOrReplace()
)

row_count = spark.table(RAW_TABLE).count()
print(f"Loaded {row_count} rows into {RAW_TABLE}")

spark.stop()
