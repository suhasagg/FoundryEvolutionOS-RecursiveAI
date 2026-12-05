FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY evolution evolution
COPY datasets datasets
RUN pip install --no-cache-dir . && useradd -u 10001 -m evolution && mkdir /data && chown 10001 /data
USER 10001
ENTRYPOINT ["foundry-evolution","--db","/data/evolution.db"]
