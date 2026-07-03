FROM apache/spark:3.5.5

USER root
RUN mkdir -p /opt/spark/jobs /tmp/.ivy2 && chmod -R 777 /tmp/.ivy2

COPY spark/jobs/load_raw_to_iceberg.py /opt/spark/jobs/load_raw_to_iceberg.py

USER spark

CMD ["/opt/spark/bin/spark-submit", "--conf", "spark.jars.ivy=/tmp/.ivy2", "--packages", "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.7.1,org.apache.hadoop:hadoop-aws:3.3.4,com.amazonaws:aws-java-sdk-bundle:1.12.262,org.postgresql:postgresql:42.7.3", "/opt/spark/jobs/load_raw_to_iceberg.py"]
