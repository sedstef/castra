# IMS-CI Infrastructure

Minimal, disposable Kubernetes cluster on Hetzner Cloud, provisioned with Ansible and running MicroK8s.

This is the infrastructure bootstrap for the project work.

- `ansible/` — provisions three Hetzner Cloud servers and joins them into a MicroK8s cluster
- `docs/` — detailed reference documentation
- `eval/` — measures setup/teardown times and calculates the cost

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

- [Helm](https://helm.sh/docs/intro/install/) on the machine running Ansible (used by `kubernetes.core.helm` to deploy authentik, Jenkins and SonarQube).
- [Podman](https://podman.io/docs/installation) on the machine running Ansible (builds the Jenkins image, see "Jenkins plugins").

- An SSH key for Ansible to manage the servers:

  ```
  ssh-keygen -t ed25519 -f ~/.ssh/ims-ci@hetzner
  ```

- A DNS A record with a wildcard for `*.ims-ci.sedelmaier.at` pointing at the reserved primary IP.
  The IP is only known after the first provisioning run (see below) — create/update the record once you have it.
- A `.env` file in the repo root holding the Hetzner API token (git-ignored):

  ```
  HCLOUD_TOKEN=<Hetzner API token>
  ```

- The Ansible Vault password in `.vault-pass` in the repo root (git-ignored, `chmod 600`).
  It decrypts `ansible/group_vars/all/vault.yml` (service secrets) and `ansible/files/users.csv` (users, see below);
  `ansible.cfg` points Ansible at it, so no `--ask-vault-pass` is needed.
  Keep a copy somewhere safe (password manager): without it the secrets can't be decrypted.

## Setup

Run the playbook from the repo root.
It reads `HCLOUD_TOKEN` from `.env` itself, so no manual `export` is needed:

```
ansible-playbook ansible/site.yml
```

This will:

1. Register the SSH key and reserve a primary IPv4 in Hetzner Cloud.
2. Create the Ubuntu 26.04 servers listed in `cluster_nodes` (`vars.yml`): `controlplane` (`cpx22`),
   `apps` (`cpx22`, hosts jenkins-controller + sonarqube)
   and `agents` (`cpx12`, dedicated to dynamic build-agent pods).
   Create (or re-attach, on a rebuild) the `ims-ci-state` Volume on `apps`.
3. Wait for SSH on all servers and add their host keys to `~/.ssh/known_hosts`.
4. Install MicroK8s (snap, pinned to the `1.35/stable` track) on all servers.
5. Enforce RBAC and enable the `dns`, `ingress`, `cert-manager` and `registry` addons on the control plane.
6. Create a join token on the control plane and join `apps` and `agents` to the cluster as worker nodes.
7. Fetch the kubeconfig to `~/.kube/ims-ci@hetzner.yaml`.
8. Mount the `ims-ci-state` Volume at `/mnt/ims-ci-state` on `apps`.
9. Create the Let's Encrypt ClusterIssuers and deploy authentik at `https://auth.ims-ci.sedelmaier.at`, with the users from `ansible/files/users.csv`.
10. Deploy SonarQube at `https://sonarqube.ims-ci.sedelmaier.at`, with login via authentik, and create the analysis token for Jenkins.
11. Deploy Jenkins at `https://jenkins.ims-ci.sedelmaier.at`, with login via authentik, build agents as pods and the pipeline jobs.

## MicroK8s cluster

The cluster is set up by three roles under `ansible/roles/`:

- `microk8s` (all nodes) — installs `snapd` and the `microk8s` snap, then waits until it reports ready.
  The snap is pinned to `1.35/stable`, because `latest/stable` has shipped a containerd build that panics on start,
  and 1.31 doesn't work on Ubuntu 26.04: its containerd AppArmor profile blocks signals inside containers (see `docs/03-cluster.md`).
  The install is retried, since snap store lookups can fail while a freshly booted server's network is still settling.
  The role also adds `/etc/sudoers.d/microk8s-env`: MicroK8s's wrapper scripts re-run themselves via `sudo -E`,
  and stock sudoers drops the `SNAP_*`/`LD_LIBRARY_PATH`/`PYTHONPATH` variables they rely on, which breaks `microk8s join`.
- `controlplane` (control plane only) — enables the addons, creates a join token via `microk8s add-node --token-ttl 300`
  (reusable for 5 minutes, so both workers can join with it), writes a kubeconfig and fetches it to the Ansible controller.
- `worker` (`apps` and `agents`) — runs `microk8s join … --worker`.
  The join is skipped if the node is already clustered, so re-running the playbook is safe.

The control plane is the only node running the Kubernetes control plane (API server, datastore);
`apps` and `agents` are pure worker nodes.
The fetched kubeconfig points at the control plane's reserved primary IP and names the cluster `ims-ci`.

Check the cluster:

```
kubectl --kubeconfig ~/.kube/ims-ci@hetzner.yaml get nodes -o wide
```

All three nodes should report `Ready`.
To debug on a node directly, SSH in and use MicroK8s's own CLI:

```
ssh -i ~/.ssh/ims-ci@hetzner root@<node-ip>
microk8s status
microk8s kubectl get pods -A
```

After the first run, look up the control plane's IP (`INTERNAL-IP` of the `controlplane` node) and point the DNS record at it:

```
kubectl --kubeconfig ~/.kube/ims-ci@hetzner.yaml get nodes -o wide
```

cert-manager needs the DNS record in place to complete the HTTP-01 challenge,
so certificate issuance will only succeed once `ims-ci.sedelmaier.at` resolves to the control plane's IP.

To run Headlmap with clusterconfig
```
flatpak run --filesystem=~/.kube/ims-ci@hetzner.yaml:ro \
  --env=KUBECONFIG=$HOME/.kube/ims-ci@hetzner.yaml \
  io.kinvolk.Headlamp
```

## Users (authentik)

authentik is the central user management; Jenkins and SonarQube will log in through it.
The built-in admin is `akadmin`, its password is `authentik_bootstrap_password` in the vault:

```
ansible-vault view ansible/group_vars/all/vault.yml
```

Users are pre-created from `ansible/files/users.csv` (vault-encrypted).
`ansible/files/users.example.csv` shows the format:

```
username,name,email,groups,password
jdoe,Jane Doe,jdoe@example.com,ci-admins;authentik Admins,change-me-1
```

- `groups`: group names separated by `;`. Missing groups are created;
  `authentik Admins` is authentik's built-in superuser group.
- `password`: the initial password. It is only set when the user is created;
  users can change it afterwards and a re-run won't reset it.
  For the same reason, later changes to an existing user's row are not applied - change those in the authentik UI.

To add users, edit the file and re-run the playbook:

```
ansible-vault edit ansible/files/users.csv
ansible-playbook ansible/site.yml
```

To dump the predifed user database use
```
ansible-vault view ansible/files/users.csv
```

To get the built-in admin display the vault:
```
ansible-vault view ansible/group_vars/all/vault.yml
```


authentik picks up the change within about a minute (Directory → Users in the admin UI).
User data lives in Postgres on the `ims-ci-state` Volume, so it survives a teardown.

## TLS certificates

Certificates come from Let's Encrypt (`cert_issuer: letsencrypt-prod` in `ansible/group_vars/all/vars.yml`; `letsencrypt-staging` for testing, untrusted by browsers).
They are kept on the `ims-ci-state` Volume (`/mnt/ims-ci-state/tls`, root-only), together with the ACME account key:

- `site.yml` restores them before cert-manager starts, and saves them again at the end of the run.
- `delete_site.yml` saves them before deleting the servers, which also covers certificates renewed in the meantime.

This is needed because Let's Encrypt issues at most 5 certificates per host name and week:
without it, every rebuild would request a new certificate, and the sixth rebuild in a week would end up without valid TLS.

## Usage
After the playbook finish deployment all services should be up and running.
Authentik runs at
 https://auth.ims-ci.sedelmaier.at

Jenkins runs at
 https://jenkins.ims-ci.sedelmaier.at

SonarQube runs at
 https://sonarqube.ims-ci.sedelmaier.at

## Jenkins

Login goes through authentik ("Log in" redirects there); there are no local Jenkins users.
Access depends on the authentik groups (set in `users.csv`):

| Group           | Jenkins permissions                                  |
|-----------------|------------------------------------------------------|
| `ci-admins`     | administrator                                        |
| `ci-developers` | read, build, cancel and inspect jobs                 |
| any other       | no access (authentik already refuses the login)      |

The configuration is code: `ansible/roles/jenkins/templates/jenkins.yaml.j2` (Jenkins Configuration as Code) holds the authentication and the permissions,
`ansible/roles/jenkins/templates/values.yaml.j2` the Helm values (resources, ingress).
Change them and re-run `ansible/site.yml`; changes made in the Jenkins UI are overwritten on the next run.

### Build agents

The controller runs no builds itself (`numExecutors: 0`).
For every build it starts a pod in the namespace `jenkins-agents` and deletes it afterwards, so each build starts from a clean state.
Pipelines request one with `agent { label 'kubernetes' }`.

- Image: the official `jenkins/inbound-agent` with Java 21, pinned by digest (`jenkins_agent_image_tag` in `vars.yml`).
- Placement: only on the servers in the group `agent_nodes` (`cluster_nodes` in `vars.yml`; default: `agents`).
  To add one, add an entry there and re-run `ansible/site.yml`.
- Parallel builds: `jenkins_agent_max_pods` (default 1, the 2 GB node fits one agent); further builds wait in the queue.
  Raise it after adding nodes or choosing a bigger server type.
- The pods are unprivileged: no root, no capabilities, no Kubernetes API token.
  The namespace enforces this (Pod Security Standard `restricted`), also for pods defined in a pipeline.

Watch the agents while a build runs:

```
kubectl --kubeconfig ~/.kube/ims-ci@hetzner.yaml -n jenkins-agents get pods -w
```

### Jobs

| Job                           | What it does                                                                    |
|-------------------------------|---------------------------------------------------------------------------------|
| `kubernetes-cloud-test`       | smoke test: starts an agent pod, checks its tools and the SonarQube token        |
| `java-springboot-react-mtier` | [Petclinix Java backend](https://github.com/petclinix/java-springboot-react-mtier): compile, test, structure (ArchUnit), code quality (SonarQube quality gate) |

Jobs are started by hand ("Build Now").
Each one is a file `ansible/roles/jenkins/files/jobs/<name>.Jenkinsfile` plus an entry in `jenkins_jobs` (`vars.yml`).
To add or change a job, edit these and re-run `ansible/site.yml`; changes made in the Jenkins UI are overwritten.
A job removed from the list stays in Jenkins until it is deleted there.
A Jenkinsfile must not contain double curly braces, since the Helm chart would evaluate them.

### Jenkins plugins

Jenkins runs an own image, built from `images/jenkins/`:

- `Dockerfile` - the official Jenkins LTS image, pinned by digest
- `plugins.txt` - the plugins we use directly, each pinned to a version (edited by hand)
- `plugins.lock.txt` - all plugins including the dependencies, with exact versions (generated, like `composer.lock`)
- `update-lock.sh` - generates `plugins.lock.txt` from `plugins.txt` (like `composer update`)

The image is built only from `plugins.lock.txt`, so every build has the same plugins.
To add or update a plugin, edit `plugins.txt`, update the lock file and re-run `ansible/site.yml`:

```
images/jenkins/update-lock.sh
```

This also updates all dependencies to their latest compatible versions; commit both files.
Run it after changing the base image in the `Dockerfile` as well. The build fails if a plugin in `plugins.txt` is missing in the lock file.
The playbook builds the image locally with podman, pushes it to the cluster's registry and restarts Jenkins with it.
The image tag is a hash of `images/jenkins/`: as long as nothing there changes, the image is not rebuilt
(the locally cached one is reused, also after a teardown).
Jenkins only loads the plugins from the image; plugins installed through the UI are removed on the next restart.

If authentik is down, log in with the emergency user `jenkins-escape` and the password `jenkins_escape_hatch_password` from the vault
(`ansible-vault view ansible/group_vars/all/vault.yml`); it has administrator rights.

`JENKINS_HOME` lives on the `ims-ci-state` Volume, so jobs and build history survive a teardown.

## SonarQube

SonarQube Community Build, login via authentik (SAML, "Log in with authentik").
When already logged in to authentik, no password is asked again; https://sonarqube.ims-ci.sedelmaier.at/sessions/init/saml
(also the SonarQube tile in authentik) skips SonarQube's login page entirely.
Access depends on the authentik groups:

| Group           | SonarQube permissions                                        |
|-----------------|--------------------------------------------------------------|
| `ci-admins`     | all global permissions (administer, quality gates/profiles, create projects, analyse) |
| `ci-developers` | browse projects and see their source code                    |
| any other       | no access (authentik already refuses the login)              |

SonarQube keeps its settings in its database, so Ansible sets them through the Web API on every run
(`ansible/roles/sonarqube/tasks/configure.yml`: SAML login, groups, permissions);
changes made in the UI to these settings are overwritten on the next run.
The Helm values (version, resources, ingress) are in `ansible/roles/sonarqube/templates/values.yaml.j2`.

Jenkins analyses with the technical user `jenkins`, which may only create and analyse projects.
Its token is generated by Ansible, kept in the Secret `jenkins-analysis-token` (namespace `sonarqube`) and replaced only when it is missing or invalid.

If authentik is down, log in with the local user `admin` ("More options" on the login page) and the password `sonarqube_admin_password` from the vault
(`ansible-vault view ansible/group_vars/all/vault.yml`).

The database (own Postgres) and the Elasticsearch indexes live on the `ims-ci-state` Volume, so projects and analyses survive a teardown.
The embedded Elasticsearch needs `vm.max_map_count=524288` on the `apps` node; the playbook sets it there (role `sonarqube_node`).

## Teardown

```
ansible-playbook ansible/delete_site.yml
```

This saves the TLS certificates to the Volume (see above), backs the Volume up to Nextcloud (see below),
then deletes the servers of the cluster (label `castra-role=cluster`), and with them the MicroK8s cluster.
If the backup fails, nothing is deleted; `-e backup_enabled=false` tears down without a backup.
The primary IP, the SSH key and the `ims-ci-state` Volume are kept,
so re-running `ansible/site.yml` recreates the cluster under the same IP address.

## Evaluation

The scripts in `eval/` measure how long setup and teardown take, and compare the cost of on-demand sessions with running the cluster all the time.
They need only Python (with PyYAML, which Ansible installs) and `kubectl`, besides the prerequisites above.

| Script              | What it does                                                                                     |
|---------------------|--------------------------------------------------------------------------------------------------|
| `eval/benchmark.py` | runs setup and teardown repeatedly and reports the median, minimum and maximum time, also per phase |
| `eval/cost.py`      | calculates the cost per hour, CI day and month from the current Hetzner prices                   |

### Setup and teardown times

```
python3 eval/benchmark.py            # 1 warm-up run + 3 measured runs
python3 eval/benchmark.py --runs 1   # fewer measured runs
```

- **It creates and deletes the real servers.** Each run is billed as at least one hour of all three.
- It only starts if no servers exist, so tear the cluster down first. The `ims-ci-state` Volume must exist.
- The warm-up run builds the Jenkins image, if needed, and uploads the first backup. It is not part of the statistics.
- The backups go to the Nextcloud folder `castra-backup-eval`, so the real ones are not replaced. It can be deleted afterwards.
- Keep the computer awake and online, or run it on a VM (see "Benchmark"). If the script is aborted, check for remaining servers and delete them with `ansible/delete_site.yml`.

The results are in `eval/results/<start time>/`: `summary.md` (the times), `runs.jsonl` (all measured values) and the Ansible logs (git-ignored).
Commit changes before a benchmark, since the results record the commit they belong to.

### Cost

```
python3 eval/cost.py                 # default scenarios, prices incl. VAT
python3 eval/cost.py --day 6x12      # own scenario: 6 hours on 12 days a month
python3 eval/cost.py --net           # prices without VAT
```

This only reads the prices and creates nothing at Hetzner.
Hetzner bills every started hour of a server, so the hours of a session include setup and teardown.
The reserved IPv4 and the Volume are billed all the time.
The prices used are saved to `eval/results/prices-<date>.json`; `--prices <file>` calculates with them again.

## Benchmark

Ansible runs on the local computer and uploads the Jenkins image (about 460 MB) on every rebuild, so a slow connection distorts the measured times.
`ansible/benchmark.yml` therefore runs `eval/benchmark.py` on its own Hetzner VM next to the cluster.
It creates the VM, starts the benchmark there, waits, copies the results to `eval/results/` and deletes the VM.

### Start

Tear the cluster down first (`ansible/delete_site.yml`) and commit all changes. Then run from the repo root:

```
ansible-playbook ansible/benchmark.yml                        # 1 warm-up run + 3 measured runs
ansible-playbook ansible/benchmark.yml -e benchmark_runs=1    # fewer measured runs
```

The benchmark doesn't need the local computer once it has started. Lost connections are retried.
If the playbook was stopped, run the same command again: it continues with the running benchmark.

### Watch the log live

While waiting, the playbook only prints `FAILED - RETRYING` once a minute. This is no error, it means that the benchmark is still running.
The output of the benchmark itself is in a log on the VM:

```
ssh -i ~/.ssh/ims-ci@hetzner root@<vm-ip> tail -f castra/eval/results/benchmark-vm.log
```

The playbook prints this command with the right IP address before it starts waiting; the address is also in the Hetzner console (server `benchmark`).
The log only exists once the VM is set up. Ctrl+C ends only the log output, not the benchmark.

To check whether the benchmark is still running (`SubState=running`):

```
ssh -i ~/.ssh/ims-ci@hetzner root@<vm-ip> systemctl show castra-benchmark -p SubState -p ExecMainStatus
```

Afterwards the log is in `eval/results/benchmark-vm.log` (git-ignored, overwritten by the next benchmark).

### Notes

- Only files tracked by git are copied to the VM (uncommitted changes included), so `git add` new files first.
- Don't run `site.yml` or `delete_site.yml` locally in the meantime, they would change the cluster being measured.
- The VM holds a copy of `.env`, `.vault-pass` and the SSH key. If the playbook is not run to the end, delete the VM in the Hetzner console.
- The VM has the label `castra-role=benchmark`; `delete_site.yml` only deletes servers with `castra-role=cluster`.
- If `admin_source_cidrs` is restricted, it must include the VM's address.
- The times are those of a computer in the same data centre, a normal connection takes longer.

## Security

- **Permissions:** RBAC is enforced (MicroK8s allows everything by default). Pods get no Kubernetes API token, except Jenkins, which may only manage pods in `jenkins-agents`.
- **Pods:** the service namespaces only accept unprivileged pods (Pod Security Standard `restricted`).
- **Network:** nothing is allowed by default; the permitted connections are in `ansible/roles/hardening/templates/network-policies.yaml.j2`.
  A new service, or a new connection between services, needs an entry there.
- **Nodes:** SSH accepts keys only. With a fixed address, limit SSH and the Kubernetes API to it with `admin_source_cidrs` in `vars.yml`.

Test it, from the point of view of a malicious build (needs `kubectl`):

```
ansible-playbook ansible/verify_hardening.yml
```

The threat model (STRIDE) is in `docs/08-security.md`.

## Backup and restore

The `ims-ci-state` Volume is backed up to the folder `castra-backup` in a Nextcloud account.
[restic](https://restic.net) encrypts the data in the cluster, before the upload; the last 5 backups are kept (`backup_keep_last` in `vars.yml`).
Settings: "Backup" in `ansible/group_vars/all/vars.yml`.

| Command                                    | What it does                                                                  |
|--------------------------------------------|-------------------------------------------------------------------------------|
| `ansible-playbook ansible/delete_site.yml` | backs up, then tears down                                                     |
| `ansible-playbook ansible/backup.yml`      | backs up only; the services are stopped meanwhile                             |
| `ansible-playbook ansible/verify_backup.yml` | tests the latest backup: restores it to a scratch directory, starts both databases from it and reads them; the running services are not touched |

**Restore:** nothing to do by hand.
If the Volume was lost, `ansible/site.yml` creates a new one and restores the latest backup onto it, before any service starts.
A Volume that already holds data is never overwritten.
To start with empty services instead, add `-e backup_enabled=false`.

**The Vault password is needed to restore:** the backups are encrypted with `backup_restic_password` from the vault.
Without `.vault-pass` and `vault.yml` they are unreadable.

### Access to Nextcloud

Needed once:

1. In Nextcloud, open Settings > Security > Devices & sessions and create an **app password**.
   It gives access to all files of the account, so best use an own Nextcloud user for the backups.
   Needed space: the Volume currently needs about 400 MB (compressed), later backups only add what changed.
2. Add the access to the vault:

   ```
   ansible-vault edit ansible/group_vars/all/vault.yml

   backup_nextcloud_url: "https://cloud.example.com"
   backup_nextcloud_user: "..."
   backup_nextcloud_password: "<app password>"
   ```

   `backup_nextcloud_url` is the address of the Nextcloud start page, without `/remote.php/...`;
   `backup_nextcloud_user` is the user name, not the e-mail address.

To revoke the access, delete the app password in Nextcloud.

## License

Copyright (C) 2026 Stefan Sedelmaier

The code is licensed under the [GNU Affero General Public License v3.0](LICENSE) or any later version (`AGPL-3.0-or-later`).
The documentation in `docs/` and `description.*` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Not covered: the FH JOANNEUM logo, the poster template and the poster design based on them (`poster/`).
All rights to them remain with their owners.
