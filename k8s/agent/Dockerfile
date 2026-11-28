FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    tpm2-tools \
    python3 \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/tlot /var/lib/tlot-agent

COPY Dockerfiles/host/scripts/tlot_agent.py /opt/tlot/tlot_agent.py
COPY k8s/agent/entrypoint.sh /opt/tlot/entrypoint.sh
RUN chmod +x /opt/tlot/tlot_agent.py /opt/tlot/entrypoint.sh

EXPOSE 8080

ENTRYPOINT ["/opt/tlot/entrypoint.sh"]
