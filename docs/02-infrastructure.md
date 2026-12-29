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
| `apps`         | `cpx22` | 2 vCPU, 4 GB  | Jenkins controller, SonarQube           |
| `agents`       | `cpx12` | 1 vCPU, 2 GB  | dynamic build-agent pods               |

- Ubuntu 26.04 on all nodes
- dedicated `agents` node -> builds don't compete with controller/SonarQube for RAM
- all servers in one list, `cluster_nodes` in `group_vars/all/vars.yml` (name, server type, groups)
  - groups decide the use: `control_planes`, `worker_nodes`, `state_node`, `agent_nodes`
  - servers, inventory, firewall and the nodes for the build agents follow from it
- scaling: one more entry with the groups `worker_nodes`, `agent_nodes`, then raise `jenkins_agent_max_pods`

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
  - exposed as static local PersistentVolumes, see Central User Management
  - TODO: SonarQube data, Jenkins jobs
- comparison: Volume vs. Object Storage (manual access keys)

## TLS Certificates on the State Volume

- NOTE: not planned at this point - the project description puts certificate reuse under milestone 5 (backup and restore);
  it had to be pulled forward because of the technical reality of a disposable cluster:
  - every rebuild = new cluster = new cert-manager = new certificate request
  - Let's Encrypt limit: 5 certificates per exact set of host names per 7 days
  - -> with frequent teardown/setup (the whole point of the design) the limit is hit within days,
    and `auth.` (later `jenkins.`, `sonar.`) would be left without a valid certificate for the rest of the week
  - staging CA as workaround only during development: browsers don't trust it, so login via SSO isn't usable
- role `tls_state`, list of secrets in `tls_state_secrets` (`group_vars/all/vars.yml`)
  - TLS secret per ingress (`authentik-tls`) + ACME account key (`letsencrypt-prod-account-key`, no new account per rebuild)
  - stored as JSON in `/mnt/ims-ci-state/tls/<namespace>--<name>.json`, `root:root 0600`
- restore: first step of the service play in `site.yml`, before the ClusterIssuers and ingresses exist
  - only secrets missing in the cluster -> re-runs never replace a newer certificate with an older copy
  - cert-manager accepts the restored secret (matching host names + issuer annotation), renews only when due
- backup: last step of `site.yml` + first play of `delete_site.yml` (best effort, does not block the teardown)
  - only Ready certificates whose secret comes from the configured issuer
    (right after switching staging -> prod the old certificate is briefly still reported Ready)
  - cluster-specific metadata (uid, resourceVersion, managedFields) dropped, cert-manager labels/annotations kept
- security: private keys on the volume, same trust level as the Postgres data there
  - only encrypted in the backups (see Backup and Restore), not on the Volume itself
- TODO: verify after the next rebuild: no new certificate requested (`kubectl get certificaterequest -A`)

## Host Access

- SSH key registered at Hetzner, injected at server creation
- host keys -> `~/.ssh/known_hosts`
  - problem: fixed `sleep 25` + `ssh-keyscan` -> race, sshd not up yet -> failure
  - fix: `wait_for` port 22 (`OpenSSH` banner) + `ssh-keyscan` with retries
- dynamic inventory via `add_host`
  - groups from `cluster_nodes`

## Firewall

- Hetzner Cloud firewall `ims-ci-firewall`, applied to all servers of the cluster (`hcluster.yml`)
- trigger: the MicroK8s registry (NodePort 32000) answered on every node from the internet, without authentication
  - anyone could push images, e.g. replace the Jenkins image -> code execution in the cluster
  - same for all other NodePorts and node ports (kubelet, dqlite, ...)
- inbound rules
  - from anywhere: SSH 22, HTTP 80 (ingress, ACME HTTP-01), HTTPS 443, Kubernetes API 16443, ICMP
  - from the node IPs only: all TCP + UDP (dqlite, kubelet, Calico VXLAN, NodePorts incl. registry)
- outbound: not restricted (no outbound rules)
- node IPs change per rebuild (only the control plane has the reserved IP) -> rules rewritten on every run
- the firewall itself survives `delete_site.yml` (no cost); detached from deleted servers automatically
- 16443 and 22 can be restricted to known source IPs: `admin_source_cidrs` in `vars.yml` (default: open)
- TODO: private network instead of public node IPs

## Teardown

- `ansible/delete_site.yml`
- deletes the servers with the label `castra-role=cluster` -> cluster gone, other servers in the Hetzner project are not touched
- primary IP, SSH key, Volume kept
- rebuild -> same IP, same data
- TODO: cost per session / per month (servers vs. kept resources)
