#!/usr/bin/env python3
"""
The Last of Trust - Attestation-Gated Protected Workload Service.

Simulates a live production API / secret store that ONLY serves requests
carrying a valid, unrevoked, TPM-attested short-lived JWT from tlot-verifier.
The instant the host becomes UNTRUSTED, tlot-verifier revokes active tokens
and this service immediately rejects requests with HTTP 403.
"""

import datetime
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERIFIER_URL = os.environ.get("VERIFIER_URL", "http://10.101.0.30:8888")
PORT = int(os.environ.get("WORKLOAD_PORT", "8090"))


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def verify_token_with_verifier(token):
    data = json.dumps({"token": token}).encode("utf-8")
    req = urllib.request.Request(
        f"{VERIFIER_URL.rstrip('/')}/api/v1/workload/verify",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except Exception:
            return exc.code, {"valid": False, "reason": body}
    except Exception as exc:
        return 502, {"valid": False, "reason": f"Verifier unreachable: {exc}"}


class WorkloadHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload):
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print(f"[tlot-workload] {self.address_string()} - {fmt % args}", flush=True)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {
                "status": "ok",
                "service": "tlot-workload",
                "verifier_url": VERIFIER_URL,
            })
            return

        if self.path == "/secret":
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                self._send_json(401, {
                    "access": "DENIED",
                    "reason": "Missing attested Bearer JWT",
                })
                return

            token = auth[7:].strip()
            code, res = verify_token_with_verifier(token)
            if code == 200 and res.get("valid"):
                claims = res.get("claims", {})
                self._send_json(200, {
                    "access": "GRANTED",
                    "timestamp": utc_now(),
                    "workload": "prod-secrets-api",
                    "secret": "db_prod_ro_7f9a3c2e1b8d4a0f (attested lease)",
                    "node": claims.get("sub"),
                    "bound_ak_fp": claims.get("ak_fp"),
                    "bound_pcr0": claims.get("pcr0"),
                    "token_jti": claims.get("jti"),
                    "expires_in_seconds": res.get("expires_in_seconds"),
                })
            else:
                self._send_json(403, {
                    "access": "REVOKED",
                    "timestamp": utc_now(),
                    "reason": res.get("reason", "Attestation token invalid or revoked"),
                })
            return

        self._send_json(404, {"error": "not found"})


if __name__ == "__main__":
    print(f"[tlot-workload] Starting on 0.0.0.0:{PORT} (verifier={VERIFIER_URL})", flush=True)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), WorkloadHandler)
    server.serve_forever()
