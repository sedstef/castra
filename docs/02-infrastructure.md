# Infrastructure Provisioning

<!-- NOTES ONLY - write out later -->

## Overview

- Hetzner Cloud, region `fsn1`
- Ansible, single entry point `ansible/site.yml`
- local `localhost` play, `hetzner.hcloud` collection (>= 7.0.0, vendored SDK)
- API token from `.env` (git-ignored), no manual `export`
- principle: disposable, rebuild per work session -> cost

## Servers

| Name           | Type    | Resources     | Role                                   |
|----------------|---------|---------------|----------------------------------------|
| `controlplane` | `cpx22` | 2 vCPU, 4 GB  | Kubernetes control plane, ingress      |
| `apps`         | `cpx22` | 2 vCPU, 4 GB  | Jenkins controller, SonarQube (planned) |
| `agents`       | `cpx12` | 1 vCPU, 2 GB  | dynamic build-agent pods               |

- Ubuntu 26.04 on all nodes
- dedicated `agents` node -> builds don't compete with controller/SonarQube for RAM
- scaling: more agent nodes (TODO: how, see goals in introduction)
- TODO: revisit `agents` size once CodeQL/Joern agents exist

## Persistent Resources

- kept across rebuilds, everything else deleted
- reserved primary IPv4 `ims-ci-primary-ip`
  - attached to `controlplane`, `delete_protection`
  - stable DNS A record `ims-ci.sedelmaier.at` -> Let's Encrypt HTTP-01
- SSH key `ims-ci@hetzner`
- Volume `ims-ci-state` (10 GB, ext4)
  - attached to `apps`, auto-detached on server delete
  - re-attached by name on rebuild, no backup/restore
  - mounted at `/mnt/ims-ci-state` on `apps` (role `state_volume`), one directory per service
  - exposed as local PersistentVolumes (StorageClass `local-state`), see Central User Management
  - TODO: SonarQube data, Jenkins jobs
- comparison: Volume vs. Object Storage (manual access keys)

## Host Access

- SSH key registered at Hetzner, injected at server creation
- host keys -> `~/.ssh/known_hosts`
  - problem: fixed `sleep 25` + `ssh-keyscan` -> race, sshd not up yet -> failure
  - fix: `wait_for` port 22 (`OpenSSH` banner) + `ssh-keyscan` with retries
- dynamic inventory via `add_host`
  - groups `control_planes`, `worker_nodes`

## Teardown

- `ansible/delete_site.yml`
- deletes all servers -> cluster gone
- primary IP, SSH key, Volume kept
- rebuild -> same IP, same data
- TODO: cost per session / per month (servers vs. kept resources)
