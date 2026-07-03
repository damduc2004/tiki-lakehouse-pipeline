from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.providers.docker.operators.docker import DockerOperator


DOCKER_NETWORK = "tiki_default"


with DAG(
    dag_id="tiki_lakehouse_pipeline",
    description="Crawl Tiki, load raw data to Iceberg, and build dbt marts on Trino.",
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    tags=["tiki", "lakehouse", "iceberg", "trino"],
) as dag:
    crawl_tiki = DockerOperator(
        task_id="crawl_tiki",
        image="tiki-crawler:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        mount_tmp_dir=False,
        network_mode=DOCKER_NETWORK,
        environment={
            "MINIO_ENDPOINT": "http://minio:9000",
            "MINIO_ACCESS_KEY": "admin",
            "MINIO_SECRET_KEY": "12345678",
            "MINIO_BUCKET": "raw-data",
        },
        command="python crawler/tiki_fetch.py --sleep-seconds 2.5",
        retries=2,
        retry_delay=timedelta(minutes=5),
    )

    load_raw_to_iceberg = DockerOperator(
        task_id="load_raw_to_iceberg",
        image="tiki-spark-loader:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        mount_tmp_dir=False,
        network_mode=DOCKER_NETWORK,
    )

    dbt_run = DockerOperator(
        task_id="dbt_run",
        image="tiki-dbt:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        mount_tmp_dir=False,
        network_mode=DOCKER_NETWORK,
        environment={
            "TRINO_HOST": "trino",
            "TRINO_PORT": "8080",
            "TRINO_USER": "admin",
        },
        command="dbt run --project-dir dbt_tiki --profiles-dir dbt_tiki --target trino",
    )

    dbt_test = DockerOperator(
        task_id="dbt_test",
        image="tiki-dbt:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        mount_tmp_dir=False,
        network_mode=DOCKER_NETWORK,
        environment={
            "TRINO_HOST": "trino",
            "TRINO_PORT": "8080",
            "TRINO_USER": "admin",
        },
        command="dbt test --project-dir dbt_tiki --profiles-dir dbt_tiki --target trino",
    )

    build_dashboard_html = BashOperator(
        task_id="build_dashboard_html",
        bash_command=(
            "python /opt/airflow/visualize/tiki_dashboard.py "
            "--host trino "
            "--port 8080 "
            "--output /opt/airflow/reports/tiki_dashboard.html"
        ),
    )

    crawl_tiki >> load_raw_to_iceberg >> dbt_run >> dbt_test >> build_dashboard_html
