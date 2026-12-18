FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless tzdata \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pyspark==3.5.8 'psycopg[binary]==3.2.13'
WORKDIR /opt/spotify
COPY app/*.py app/
RUN groupadd -g 10001 spotify && useradd -m -u 10001 -g spotify spotify
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYSPARK_PYTHON=python3
ENTRYPOINT ["python", "-m", "app.cli"]
