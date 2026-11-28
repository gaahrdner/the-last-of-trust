#!/usr/bin/env python3
"""
The Last of Trust - Kubernetes Node Trust Controller.

Watches attestation verdicts from tlot-verifier and enforces node trust in
Kubernetes via the in-cluster REST API (zero external dependencies):
  - TRUSTED:   label trust.tlot.io/attested=true, remove untrusted taint
  - UNTRUSTED: label trust.tlot.io/attested=false, apply taint
               trust.tlot.io/untrusted=true:NoExecute (evicts sensitive pods)

Set DRY_RUN=true to log exact JSON Merge Patch payloads without contacting a
Kubernetes API server (useful for local verification and CI).
"""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

VERIFIER_URL = os.environ.get("VERIFIER_URL", "http://tlot-verifier.tlot-system.svc:8888")
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "15"))
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
NODE_NAME_OVERRIDE = os.environ.get("NODE_NAME_OVERRIDE", "")

K8S_HOST = os.environ.get("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
K8S_PORT = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
SA_TOKEN_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
SA_CA_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")

TAINT_KEY = "trust.tlot.io/untrusted"
LABEL_KEY = "trust.tlot.io/attested"


def http_json(url, method="GET", payload=None, headers=None, ssl_ctx=None, timeout=10):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = dict(headers or {})
    if data is not None and "Content-Type" not in hdrs:
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, context=ssl_ctx, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def k8s_client_config():
    token = SA_TOKEN_PATH.read_text(encoding="utf-8").strip()
    ctx = ssl.create_default_context(cafile=str(SA_CA_PATH)) if SA_CA_PATH.exists() else ssl._create_unverified_context()
    base = f"https://{K8S_HOST}:{K8S_PORT}"
    headers = {"Authorization": f"Bearer {token}"}
    return base, headers, ctx


def compute_node_patch(existing_taints, trusted):
    """Build a Kubernetes Node strategic/merge patch for labels and taints."""
    taints = [t for t in (existing_taints or []) if t.get("key") != TAINT_KEY]
    if not trusted:
        taints.append({
            "key": TAINT_KEY,
            "value": "true",
            "effect": "NoExecute",
        })
    return {
        "metadata": {
            "labels": {
                LABEL_KEY: "true" if trusted else "false",
            }
        },
        "spec": {
            "taints": taints,
        },
    }


def reconcile_node(node_name, verdict):
    trusted = (verdict == "TRUSTED")
    if DRY_RUN:
        patch = compute_node_patch([], trusted)
        print(
            f"[k8s-controller] [DRY_RUN] node={node_name} verdict={verdict} "
            f"patch={json.dumps(patch)}",
            flush=True,
        )
        return patch

    base, headers, ctx = k8s_client_config()
    node_url = f"{base}/api/v1/nodes/{node_name}"
    node_obj = http_json(node_url, method="GET", headers=headers, ssl_ctx=ctx)
    existing_taints = node_obj.get("spec", {}).get("taints", [])
    patch = compute_node_patch(existing_taints, trusted)

    patch_headers = {**headers, "Content-Type": "application/merge-patch+json"}
    http_json(node_url, method="PATCH", payload=patch, headers=patch_headers, ssl_ctx=ctx)
    print(
        f"[k8s-controller] Patched node={node_name} verdict={verdict} "
        f"label={LABEL_KEY}={str(trusted).lower()} taint={'removed' if trusted else 'NoExecute'}",
        flush=True,
    )
    return patch


def reconcile_once():
    status = http_json(f"{VERIFIER_URL.rstrip('/')}/api/v1/status", timeout=10)
    if not status.get("enrolled"):
        print("[k8s-controller] Verifier has no enrolled node yet; skipping.", flush=True)
        return None
    att = status.get("last_attestation")
    if not att:
        print("[k8s-controller] No attestation verdict yet; skipping.", flush=True)
        return None
    node_name = NODE_NAME_OVERRIDE or status.get("host", "tlot-host")
    verdict = att.get("verdict", "UNTRUSTED")
    return reconcile_node(node_name, verdict)


if __name__ == "__main__":
    once = "--once" in sys.argv
    print(
        f"[k8s-controller] Starting (verifier={VERIFIER_URL}, poll={POLL_SECONDS}s, dry_run={DRY_RUN})",
        flush=True,
    )
    while True:
        try:
            reconcile_once()
        except Exception as exc:
            print(f"[k8s-controller] Reconcile error: {exc}", flush=True)
        if once:
            break
        time.sleep(POLL_SECONDS)
