#!/usr/bin/env bash
set -euo pipefail

NODE_NAME="${NODE_NAME:-$(hostname)}"
POD_IP="${POD_IP:-127.0.0.1}"
AGENT_PORT="${TLOT_AGENT_PORT:-8080}"
VERIFIER_URL="${VERIFIER_URL:-}"

# Auto-register this Kubernetes node with tlot-verifier on startup
if [ -n "$VERIFIER_URL" ]; then
    echo "[tlot-k8s-agent] Registering node '${NODE_NAME}' (${POD_IP}:${AGENT_PORT}) with ${VERIFIER_URL}..."
    curl -sf -X POST -H 'Content-Type: application/json' \
        -d "{\"id\":\"${NODE_NAME}\",\"agent_url\":\"http://${POD_IP}:${AGENT_PORT}\",\"kind\":\"kubernetes-node\"}" \
        "${VERIFIER_URL%/}/api/v1/nodes/register" || echo "[tlot-k8s-agent] Registration deferred"
fi

exec python3 /opt/tlot/tlot_agent.py
