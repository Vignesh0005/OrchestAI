FROM python:3.12-slim

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    default-jdk-headless golang-go kotlin mono-mcs node-typescript nodejs php-cli ruby rustc \
    && rm -rf /var/lib/apt/lists/*

COPY validate.py /validator/validate.py
RUN useradd --create-home --uid 10002 validator
USER validator
WORKDIR /workspace
ENTRYPOINT ["python", "/validator/validate.py"]
