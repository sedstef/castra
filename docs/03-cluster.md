# Kubernetes Cluster

<!-- NOTES ONLY - write out later -->

## Choice of Distribution

- MicroK8s (snap, Canonical)
- TODO: compare k3s, kubeadm, managed Kubernetes (cost, setup effort, addons)
- reasons: single snap, built-in addons, simple join

## Installation

- role `microk8s`, all nodes
- `snapd` + seed wait
- snap pinned to `1.35/stable`
  - `latest/stable`: containerd panic on start
  - `1.31/stable`: broken on Ubuntu 26.04 because of AppArmor, see below
- retries on install: snap store lookup fails on fresh boot (network not settled)
- `microk8s status --wait-ready`
- sudoers workaround `/etc/sudoers.d/microk8s-env`
  - wrappers re-exec via `sudo -E`
  - stock sudoers drops `SNAP_*`, `REAL_PATH`, `LD_LIBRARY_PATH`, `PYTHONPATH`
  - breaks `microk8s join`
  - `env_delete` disabled -> acceptable: root-only, single purpose, disposable

## Issue: AppArmor and MicroK8s 1.31 on Ubuntu 26.04

- first version pinned `1.31/stable` (snap built Dec 2025, before Ubuntu 26.04)
- symptom, first seen when deploying authentik's Postgres
  - official postgres image: entrypoint `gosu postgres ...` spins at 100 % CPU, never starts
  - started as uid 70 directly: server up, but every connection hangs in `authentication` (even `trust`)
  - nginx-ingress: config reloads fail (SIGHUP)
- cause
  - Ubuntu 26.04: kernel 7.0, AppArmor 5 -> container processes run under the stacked label `cri-containerd.apparmor.d//&unconfined`
  - containerd 1.31 generates profile `cri-containerd.apparmor.d`, which only allows signals to peer `cri-containerd.apparmor.d`
  - -> every signal between processes in the same container is denied
    - Postgres latches (SIGURG), Go's setuid in gosu (signals all threads), nginx reload (SIGHUP), SIGTERM on shutdown
  - visible on the node: `dmesg | grep 'apparmor="DENIED"'` -> `operation="signal" ... peer="cri-containerd.apparmor.d//&unconfined"`
- options considered
  - newer MicroK8s track (newer containerd/runc) -> chosen: `1.35/stable`
  - Ubuntu 24.04 nodes with 1.31 (kernel 6.8, AppArmor 4)
  - load a patched profile on each node (hack against containerd internals)
  - pods with `appArmorProfile: Unconfined` (weakens isolation, addons affected too)
- in-place `snap refresh` 1.31 -> 1.35 not possible (only one minor at a time) -> rebuild
- lesson: pin OS image and MicroK8s together, check `dmesg` for AppArmor denials after OS upgrades
- result on 1.35 (v1.35.6): no container signal denials, Postgres + authentik + ingress work
  - remaining denials only from host tools (`who`, `systemd-detect-virt`), unrelated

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
