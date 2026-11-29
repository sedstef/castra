# IMS-CI Infrastructure

Minimal, disposable Kubernetes cluster on Hetzner Cloud, provisioned with Ansible.

This is the infrastructure bootstrap for the project work.

- `ansible/` — provisions three Hetzner Cloud servers.
- `docs/` — detailed reference documentation

**Principle: disposable.**
The cluster is meant to be torn down between work sessions to save cost,
and rebuilt from scratch with a single command.
Only the reserved primary IPv4, the registered SSH key and the `ims-ci-state` Volume are kept around,
so the DNS record for `ims-ci.sedelmaier.at` keeps working and SonarQube's/Jenkins' data survives across rebuilds.

## Prerequisites

- A Hetzner Cloud project and an API token for it.
- Ansible, plus the required collections and Python libs:

  ```
  ansible-galaxy collection install -r ansible/requirements.yml --upgrade
  pip install kubernetes
  ```

- An SSH key for Ansible to manage the servers:

  ```
  ssh-keygen -t ed25519 -f ~/.ssh/ims-ci@hetzner
  ```

- A DNS A record for `ims-ci.sedelmaier.at` pointing at the reserved primary IP.
  The IP is only known after the first provisioning run (see below) — create/update the record once you have it.
- A `.env` file in the repo root holding the Hetzner API token (git-ignored):

  ```
  HCLOUD_TOKEN=<Hetzner API token>
  ```

## Setup

Run the playbook from the repo root.
It reads `HCLOUD_TOKEN` from `.env` itself, so no manual `export` is needed:

```
ansible-playbook ansible/site.yml
```

This will:

1. Register the SSH key and reserve a primary IPv4 in Hetzner Cloud.
2. Create three Ubuntu 26.04 servers: `controlplane` (`cpx22`),
   `apps` (`cpx22`, hosts jenkins-controller + sonarqube)
   and `agents` (`cpx12`, dedicated to dynamic build-agent pods).
   Create (or re-attach, on a rebuild) the `ims-ci-state` Volume on `apps` - see "Persistent state (SonarQube/Jenkins)".

After the first run, look up the control plane's IP and point the DNS record at it:

```
kubectl --kubeconfig ~/.kube/ims-ci@hetzner.yaml get nodes -o wide
```

cert-manager needs the DNS record in place to complete the HTTP-01 challenge,
so certificate issuance will only succeed once `ims-ci.sedelmaier.at` resolves to the control plane's IP.

## Teardown

```
ansible-playbook ansible/delete_site.yml
```

This deletes all servers.
The primary IP, the SSH key and the `ims-ci-state` Volume are kept,
so re-running `ansible/site.yml` recreates the cluster under the same IP address..
