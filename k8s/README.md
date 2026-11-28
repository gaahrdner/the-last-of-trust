# Kubernetes Deployment (Live Node Attestation & Auto-Tainting)

Deploy **The Last of Trust** onto any Kubernetes cluster (k3s, Talos, bare-metal, EKS/GKE/AKS with vTPM) to continuously attest nodes and automatically taint untrusted nodes so sensitive workloads evict.

## Components

- **`tlot-agent` (`DaemonSet`)**: Runs on every node with `/dev/tpmrm0` and `/sys/kernel/security` mounted, auto-registering the node with `tlot-verifier` via `POST /api/v1/nodes/register`.
- **`tlot-verifier` (`Deployment` + `Service`)**: Runs cryptographic TPM 2.0 quote verification + binary IMA PCR 10 replay, serves the Tufte dashboard on `:8888`, and exposes Prometheus `/metrics`.
- **`tlot-node-controller` (`Deployment` + minimal RBAC)**: Polls `tlot-verifier` and patches each Kubernetes `Node`:
  - **`TRUSTED`**: sets label `trust.tlot.io/attested=true` and removes any untrusted taint.
  - **`UNTRUSTED`**: sets label `trust.tlot.io/attested=false` and applies taint `trust.tlot.io/untrusted=true:NoExecute` to immediately evict untolerated pods.

## Build & Deploy

```bash
# Build images (from repo root)
docker build -f k8s/agent/Dockerfile -t ghcr.io/gaahrdner/the-last-of-trust-agent:latest .
docker build -f Dockerfiles/verifier/Dockerfile -t ghcr.io/gaahrdner/the-last-of-trust-verifier:latest Dockerfiles/verifier
docker build -f k8s/node-controller/Dockerfile -t ghcr.io/gaahrdner/the-last-of-trust-node-controller:latest k8s/node-controller

# Apply manifests with Kustomize
kubectl apply -k k8s/manifests

# Access the live Tufte dashboard
kubectl -n tlot-system port-forward svc/tlot-verifier 8888:8888
```

## Scheduling Sensitive Workloads Only on Attested Nodes

```yaml
spec:
  nodeSelector:
    trust.tlot.io/attested: "true"
```

Because `tlot-node-controller` applies `trust.tlot.io/untrusted=true:NoExecute` on attestation failure, any pod without an explicit toleration is immediately evicted off a compromised node.

## Local Dry-Run Test (Against Docker Compose Stack)

```bash
DRY_RUN=true VERIFIER_URL=http://127.0.0.1:8888 python3 k8s/node-controller/controller.py --once
```
