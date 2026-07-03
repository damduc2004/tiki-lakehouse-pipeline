# From Tiki Crawler To Lakehouse

An end-to-end local data platform that crawls Tiki Beauty & Health products, stores raw Parquet files in MinIO, registers Iceberg tables, transforms data with dbt on Trino, orchestrates the workflow with Airflow, and generates an HTML analytics dashboard.

## Architecture

![Project architecture](image/architecture.png)

## Table Of Contents

- [From Tiki Crawler To Lakehouse](#from-tiki-crawler-to-lakehouse)
  - [Architecture](#architecture)
  - [Table Of Contents](#table-of-contents)
  - [Overview](#overview)
  - [Tech Stack](#tech-stack)
  - [Project Structure](#project-structure)
  - [Pipeline Flow](#pipeline-flow)
  - [Screenshots](#screenshots)
    - [Tiki API](#tiki-api)
    - [Sample Data](#sample-data)
    - [Storage Snapshot](#storage-snapshot)
    - [Analytics Dashboard](#analytics-dashboard)
  - [Quick Start](#quick-start)
    - [1. Start Docker Compose](#1-start-docker-compose)
    - [2. Run The Pipeline](#2-run-the-pipeline)
  - [Manual Run](#manual-run)

## Overview

This project collects product listing data from Tiki's public listing API for the Beauty & Health category. The goal is to build a small but realistic lakehouse pipeline that keeps raw data, creates analytical marts, validates data quality, and serves a lightweight dashboard.

Business questions:

- Which brands have the highest estimated revenue?
- Which categories sell the most?
- How do category price and rating relate to each other?
- Which product groups should be monitored over daily snapshots?

## Tech Stack

| Layer | Technology |
| --- | --- |
| Ingestion | Python, Requests, Pandas |
| Raw storage | MinIO, Parquet |
| Processing | Apache Spark |
| Table format | Apache Iceberg |
| Metadata catalog | PostgreSQL JDBC catalog |
| Query engine | Trino |
| Transformation | dbt |
| Orchestration | Apache Airflow |
| Dashboard | Static HTML report |
| Runtime | Docker Compose |

## Project Structure

```text
.
+-- airflow/                 Airflow image and DAG
+-- crawler/                 Tiki API crawler
+-- dbt_tiki/                dbt project: staging, marts, tests
+-- excalidraw/              Editable architecture diagram
+-- image/                   README images
+-- postgres/init/           Iceberg JDBC catalog bootstrap SQL
+-- spark/                   Spark raw-to-Iceberg job
+-- trino/catalog/           Trino Iceberg catalog config
+-- visualize/               HTML dashboard generator
+-- docker-compose.yml
+-- requirements.txt
+-- README.md
```

## Pipeline Flow

```text
Tiki API
  -> crawler/tiki_fetch.py
  -> MinIO raw-data bucket
  -> Spark registers raw Parquet as Iceberg table
  -> dbt builds staging and marts via Trino
  -> dbt tests validate model quality
  -> visualize/tiki_dashboard.py renders HTML report
```

Airflow DAG:

```text
crawl_tiki
  -> load_raw_to_iceberg
  -> dbt_run
  -> dbt_test
  -> build_dashboard_html
```

Schedule:

```python
schedule="@daily"
catchup=False
max_active_runs=1
```

## Screenshots

### Tiki API

![Tiki API response](image/Tiki_api.png)

### Sample Data

![Sample data](image/Sample_data.png)

### Storage Snapshot

![Storage snapshot](image/storage.png)

### Analytics Dashboard

![Analytics dashboard](image/Analytics.png)


## Quick Start

### 1. Start Docker Compose

```powershell
docker compose up -d
```

Services:

| Service | URL |
| --- | --- |
| MinIO Console | http://localhost:9001 |
| Trino | http://localhost:8080 |
| Airflow | http://localhost:8081 |

Local credentials:

| Service | Username | Password |
| --- | --- | --- |
| MinIO | `admin` | `12345678` |
| Airflow | `admin` | `admin` |

### 2. Run The Pipeline

Open Airflow:

```text
http://localhost:8081
```

Enable and trigger:

```text
tiki_lakehouse_pipeline
```

After the DAG finishes, the dashboard is generated at:

```text
reports/tiki_dashboard.html
```

## Manual Run

Run jobs manually for debugging:

```powershell
docker compose --profile jobs run --rm crawler-job
docker compose --profile jobs run --rm spark-iceberg-loader
docker compose --profile jobs run --rm dbt-job
python visualize/tiki_dashboard.py
```

Run dbt tests:

```powershell
docker compose --profile jobs run --rm dbt-job dbt test --project-dir dbt_tiki --profiles-dir dbt_tiki --target trino
```
