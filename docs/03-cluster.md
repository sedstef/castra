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
- `rbac` - permissions are not enforced without it, see Security and Threat Model
- `registry` - private registry, NodePort 32000, own images (Jenkins controller)
  - no authentication -> reachable only between the nodes (firewall), pushes via SSH tunnel
  - storage on the control plane's disk (hostpath) -> empty after every rebuild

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

## Managing Kubernetes Resources (ADR)

- status: accepted (2026-12-08)
- context
  - services need Kubernetes resources beyond Helm charts: PV/PVC, Postgres StatefulSet, Secrets, ClusterIssuers, authentik blueprint
  - question: Jinja templates inside the Ansible roles, or plain manifests in a separate `k8s/` folder?
  - constraints
    - one command builds everything (`site.yml`), order matters: volume -> restore certificates -> issuers -> Postgres -> Helm -> backup
    - secrets only via Ansible Vault, never in plain text in the repo
    - some resources are generated: users blueprint from the vault-encrypted CSV, config Secret from the vault
    - small nodes (2 vCPU / 4 GB) -> no extra controllers in the cluster
- options
  - A: manifests as Jinja templates in the roles (`ansible/roles/<service>/templates/*.yaml.j2`), applied with `kubernetes.core.k8s` / `kubernetes.core.helm`
  - B: plain manifests in `k8s/<service>/` (optionally Kustomize), applied by Ansible
  - C: plain manifests + GitOps controller (Argo CD / Flux) pulling from git
- decision: A
  - secrets and generated resources need Ansible anyway -> B splits each service into a plain part and an Ansible part
  - one source for shared values (node names, volume paths, uid, image digests, host names): `group_vars/all/vars.yml`
    - B would duplicate them or add Kustomize as a second templating system next to Jinja
  - Ansible stays the single place for ordering and idempotency
  - most of the remaining services (Jenkins, SonarQube) are Helm charts -> little raw YAML left
  - C rejected: controller costs RAM on the small nodes, and continuous reconciliation is at odds with the disposable cluster
- rules to keep templates close to plain Kubernetes
  - one `templates/*.yaml.j2` per concern, valid Kubernetes manifest apart from `{{ var }}` substitutions, no logic
    - exception: generated content (users blueprint)
  - secret values only from Ansible Vault, never written to files in the repo
  - manifests used by several services once in `ansible/templates/` (Postgres, state volume), with variables set by the role
  - Helm values in a separate `values.yaml.j2` per chart
  - preview changes with `ansible-playbook ansible/site.yml --check --diff`
- consequences
  - `+` one tool, one entry point, one place for variables
  - `+` secrets and generated resources handled the same way as static ones
  - `-` no `kubectl apply -f` / `kubectl diff` on the repo, manifests have to be rendered by Ansible first
  - `-` schema validation (e.g. kubeconform) needs a render step
- revisit when
  - GitOps is introduced, or several people maintain the cluster without Ansible
  - the amount of static raw YAML grows considerably

## Security

- Hetzner firewall, see Infrastructure
- API server (16443) still public, authenticated with client certificates
  - can be restricted to known source IPs (`admin_source_cidrs`)
- registry: closed from outside by the firewall, see Addons
- TODO: private network between the nodes instead of public IPs + firewall rules
