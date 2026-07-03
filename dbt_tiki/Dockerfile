FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir dbt-core==1.11.11 dbt-trino==1.10.2

COPY dbt_tiki ./dbt_tiki

CMD ["dbt", "run", "--project-dir", "dbt_tiki", "--profiles-dir", "dbt_tiki", "--target", "trino"]
