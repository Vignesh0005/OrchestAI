FROM python:3.11-slim

RUN pip install --no-cache-dir pandas==2.3.2 numpy==2.3.2 matplotlib==3.10.5 openpyxl==3.1.5
RUN useradd --create-home --uid 10001 sandbox
USER sandbox
WORKDIR /workspace
ENV MPLCONFIGDIR=/tmp/matplotlib
CMD ["python", "/workspace/run/analysis.py"]
