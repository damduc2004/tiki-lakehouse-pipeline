from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests


BASE_URL = "https://tiki.vn"
LISTING_API = "https://tiki.vn/api/personalish/v1/blocks/listings"

CATEGORY_ID = 1520
CATEGORY_URL_KEY = "lam-dep-suc-khoe"
CATEGORY_NAME = "tiki_lam_dep_suc_khoe"

DEFAULT_MAX_PAGES = 25
DEFAULT_LIMIT = 40
DEFAULT_SLEEP_SECONDS = 1.5
DEFAULT_MAX_RETRIES = 4
DEFAULT_RETRY_SLEEP_SECONDS = 3.0

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "12345678")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "raw-data")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze" / "tiki_lam_dep_suc_khoe"


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": f"{BASE_URL}/{CATEGORY_URL_KEY}/c{CATEGORY_ID}",
        }
    )
    return session


def fetch_listing_page(
    session: requests.Session,
    page: int,
    limit: int,
) -> dict[str, Any]:
    params = {
        "limit": limit,
        "include": "advertisement",
        "aggregations": 2,
        "trackity_id": "tiki-crawler",
        "category": CATEGORY_ID,
        "page": page,
        "urlKey": CATEGORY_URL_KEY,
    }
    last_error: Exception | None = None
    for attempt in range(1, DEFAULT_MAX_RETRIES + 1):
        try:
            response = session.get(LISTING_API, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            preview = ""
            if "response" in locals():
                preview = response.text[:160].replace("\n", " ").replace("\r", " ")
            print(
                f"page={page}: request/json failed "
                f"attempt={attempt}/{DEFAULT_MAX_RETRIES}; preview={preview!r}"
            )
            if attempt < DEFAULT_MAX_RETRIES:
                time.sleep(DEFAULT_RETRY_SLEEP_SECONDS * attempt)

    raise RuntimeError(f"Failed to fetch page={page} after {DEFAULT_MAX_RETRIES} attempts") from last_error


def crawl_products(max_pages: int, limit: int, sleep_seconds: float) -> pd.DataFrame:
    session = build_session()
    extracted_at = datetime.now().strftime("%Y%m%d_%H%M%S")
    rows: list[dict[str, Any]] = []

    for page in range(1, max_pages + 1):
        payload = fetch_listing_page(session=session, page=page, limit=limit)
        products = payload.get("data", [])
        print(f"page={page}: {len(products)} products")

        if not products:
            break

        for product in products:
            product["page"] = page
            product["category_id"] = CATEGORY_ID
            product["category_url_key"] = CATEGORY_URL_KEY
            product["extracted_at"] = extracted_at
            rows.append(product)

        time.sleep(sleep_seconds)

    df = pd.DataFrame(rows)
    if not df.empty and "id" in df.columns:
        df = df.drop_duplicates(subset=["id"]).reset_index(drop=True)
    return df


def stringify_nested_values(df: pd.DataFrame) -> pd.DataFrame:
    sanitized = df.copy()
    for column in sanitized.columns:
        has_nested_value = sanitized[column].apply(lambda x: isinstance(x, (dict, list))).any()
        if has_nested_value:
            sanitized[column] = sanitized[column].apply(
                lambda value: json.dumps(value, ensure_ascii=False)
                if isinstance(value, (dict, list))
                else value
            )
    return sanitized


def save_bronze_files(df: pd.DataFrame) -> tuple[Path, Path]:
    BRONZE_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = BRONZE_DIR / f"{CATEGORY_NAME}_{timestamp}.csv"
    parquet_path = BRONZE_DIR / f"{CATEGORY_NAME}_{timestamp}.parquet"

    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    df.to_parquet(parquet_path, index=False)

    return csv_path, parquet_path


def upload_to_minio(local_path: Path, object_key: str) -> str:
    try:
        import boto3
    except ImportError as exc:
        raise RuntimeError("Missing boto3. Install it with: pip install boto3") from exc

    s3 = boto3.client(
        "s3",
        endpoint_url=MINIO_ENDPOINT,
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
    )

    buckets = [bucket["Name"] for bucket in s3.list_buckets()["Buckets"]]
    if MINIO_BUCKET not in buckets:
        s3.create_bucket(Bucket=MINIO_BUCKET)

    s3.upload_file(
        Filename=str(local_path),
        Bucket=MINIO_BUCKET,
        Key=object_key,
    )
    return f"s3://{MINIO_BUCKET}/{object_key}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Bronze ingestion: crawl Tiki listing API, stringify nested objects, "
            "save Parquet, and upload to MinIO."
        )
    )
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--sleep-seconds", type=float, default=DEFAULT_SLEEP_SECONDS)
    parser.add_argument("--skip-upload", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    raw_df = crawl_products(
        max_pages=args.max_pages,
        limit=args.limit,
        sleep_seconds=args.sleep_seconds,
    )
    bronze_df = stringify_nested_values(raw_df)
    csv_path, parquet_path = save_bronze_files(bronze_df)

    print(f"saved local bronze CSV preview: {csv_path}")
    print(f"saved local bronze Parquet: {parquet_path}")
    print(f"rows: {len(bronze_df)}")

    if args.skip_upload:
        print("skip MinIO upload")
        return

    object_key = f"tiki_products/{parquet_path.name}"
    minio_uri = upload_to_minio(parquet_path, object_key=object_key)
    print(f"uploaded bronze Parquet to MinIO: {minio_uri}")


if __name__ == "__main__":
    main()
