FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/workload

COPY workload_server.py /opt/workload/workload_server.py
RUN chmod +x /opt/workload/workload_server.py

WORKDIR /opt/workload

EXPOSE 8090

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=5 \
    CMD curl -sf http://127.0.0.1:8090/health || exit 1

ENTRYPOINT ["python3", "/opt/workload/workload_server.py"]
