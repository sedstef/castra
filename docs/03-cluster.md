# Kubernetes Cluster

<!-- NOTES ONLY - write out later -->

## Choice of Distribution

- MicroK8s (snap, Canonical)
- TODO: compare k3s, kubeadm, managed Kubernetes (cost, setup effort, addons)
- reasons: single snap, built-in addons, simple join

## Installation

- role `microk8s`, all nodes
- `snapd` + seed wait
- snap pinned to `1.31/stable`
  - `latest/stable`: containerd panic on start
- retries on install: snap store lookup fails on fresh boot (network not settled)
- `microk8s status --wait-ready`
- sudoers workaround `/etc/sudoers.d/microk8s-env`
  - wrappers re-exec via `sudo -E`
  - stock sudoers drops `SNAP_*`, `REAL_PATH`, `LD_LIBRARY_PATH`, `PYTHONPATH`
  - breaks `microk8s join`
  - `env_delete` disabled -> acceptable: root-only, single purpose, disposable

## Cluster Topology

- 1 control plane, 2 workers (`--worker`, no control-plane components)
- TODO: no HA control plane -> single point of failure, acceptable for disposable CI
- TODO: diagram nodes / roles

## Addons

- enabled on control plane (role `controlplane`)
- `dns` - CoreDNS
- `ingress` - NGINX ingress, entry via primary IP
- `cert-manager` - Let's Encrypt, HTTP-01, needs DNS record
- `registry` - private registry, NodePort 32000, custom images (planned)

## Joining Nodes

- `microk8s add-node --token-ttl 300 --format json`
  - token reusable for 5 min -> both workers with one token
- token passed between plays via dummy host `K8S_TOKEN_HOLDER`
- role `worker`: `microk8s join <url> --worker`
- idempotent: skipped if `clustered.lock` exists

## Access

- kubeconfig from `microk8s config`, cluster renamed `ims-ci`
- fetched to `~/.kube/ims-ci@hetzner.yaml`
- `kubectl get nodes -o wide` -> all `Ready`
- debugging on node: `microk8s status`, `microk8s kubectl`

## Security

- TODO: API server exposed on public IP (port 16443) -> firewall?
- TODO: registry unauthenticated, only via SSH tunnel
- TODO: Hetzner firewall / private network between nodes
