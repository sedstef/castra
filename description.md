<!-- pandoc description.md -o description.pdf -V geometry:margin=2.5cm -V colorlinks=true -->
# Scalable and Secure On-Demand CI Infrastructure with MicroK8s and Jenkins

## Goals

The goal is to build a complete, scalable and secure CI infrastructure on demand.
A single Ansible command creates the whole system from scratch, and a separate playbook tears it down completely.
The complete system runs on Kubernetes using MicroK8s.
MicroK8s is a production-ready Kubernetes implementation.
It can run on a single node without redundancy or, with at least three nodes, as a highly available cluster.
High availability applies to the Kubernetes control plane only; Jenkins, SonarQube and Authentik run as single instances.
Jenkins is used for CI.
Jenkins is configured as a multi-agent system, meaning the Jenkins controller is only used for orchestration, while agents execute the pipeline steps.
Jenkins agents are dynamically provisioned as Kubernetes pods by the Jenkins Kubernetes plugin.
For the quality gate, SonarQube is used as an all-in-one instance on the Kubernetes cluster.
Authentik provides central authentication for Jenkins and SonarQube.
For the Jenkins controller, a container image with the needed plugins and configuration-as-code is created.
The whole system is deployed via Ansible playbooks on Hetzner.
The Ansible playbook provisions the host infrastructure from scratch, installs the MicroK8s cluster and deploys the Kubernetes descriptors for the CI system.

### State and backup

Runtime and data are separated.
The only resources that remain permanent are the domain, a static IPv4 address with a DNS record pointing to it, and a Hetzner volume.
The volume holds the live persistent state, such as Jenkins build history, SonarQube analyses, the Authentik database and the TLS certificates.
On setup, the existing volume is attached again, so the system continues with its previous state.
Keeping the TLS certificates on the volume avoids hitting the Let's Encrypt rate limits during repeated setup and tear-down.
How the volume is made available to the pods (host mount with node affinity or a static volume via the Hetzner CSI driver) is decided and documented in an ADR.

The volume is not a backup, because it resides with the same provider in the same location.
Therefore, the state is backed up as an encrypted archive and uploaded to Google Drive, outside of the Hetzner infrastructure.
A backup runs automatically before tear-down and periodically as a Kubernetes CronJob while the system is running.
The encryption key and the Google Drive credentials are stored in Ansible Vault, never on the volume or in Google Drive.
A Kubernetes job can restore the latest backup from Google Drive onto an empty volume.
The restore is demonstrated and documented.

### Pipelines

The architecture showroom https://petclinix.tech contains three implementations (Java, PHP, Rust).
Jenkins is configured to build each implementation using 4 layers:

1. compile
2. test
3. structure (architecture rules, e.g. ArchUnit for Java, Deptrac for PHP, a suitable tool or custom checks for Rust)
4. code quality (SonarQube)

The language support of the used SonarQube edition, especially for Rust, is verified early.

### Security

Special attention is paid to security.
All secrets, such as the Hetzner API token, Jenkins, SonarQube and Google Drive credentials, are handled with Ansible Vault; there are no secrets in the repository.
Ansible Vault is used from the first milestone on.
A firewall restricts network access to the hosts.
Kubernetes RBAC and network policies are used, including egress restrictions for build agents.
Jenkins agents have a short lifetime and run as unprivileged pods.
Management interfaces, such as the cluster dashboard, are not publicly exposed.

A short threat model of the CI system (using STRIDE) is included, including the question of what happens if a built repository contains malicious code.

### Determinism

To make the system deterministic, all versions are pinned: packages, the MicroK8s snap revision (with automatic refreshes held), container images (by digest), Helm charts and Jenkins plugins.
The Hetzner base image is named explicitly, and its remaining variability is documented as a limitation.
A short evaluation shows:

- multiple setup/tear-down runs with a comparison of the results
- provisioning duration
- cost per CI day compared to continuous operation

## Resources

The initial assumption is three Hetzner servers with 2 vCPUs and 4 GB RAM each.
SonarQube alone needs about 2-3 GB RAM including its embedded Elasticsearch, which also requires `vm.max_map_count` to be raised on the host.
Authentik, including its PostgreSQL database, and the Jenkins controller add to the memory footprint.
Rust builds are especially memory-intensive.
An early evaluation shows whether this setup is sufficient, which server sizes are needed, and how to scale up the system with more agent nodes.

## Documentation

The repository is created with a README as a runbook.
The runbook contains requirements, setup, tear-down, backup and restore.
Someone else should be able to set up the infrastructure without additional questions.
A report of about 10-15 pages (unless the course requirements state otherwise) is created with the sections:

- motivation and requirements
- architecture with diagrams
- central design decisions (short ADRs)
- implementation
- security considerations and threat model
- evaluation
- limitations
- outlook to layer 5 and the thesis

The formal requirements of the course apply additionally.

## Distinction from the Master's Thesis

The master's thesis will evaluate whether a new 5th CI layer based on data flow analysis can detect vulnerabilities and malicious commits that slip through the other 4 layers.
The CI infrastructure is only mentioned briefly in the thesis; it serves as its basis.
The main goal of this project is a secure, scalable and cost-efficient on-demand CI infrastructure using only the existing 4 layers.
Layer 5, including LLM-based CodeQL query generation and graph analysis, is explicitly out of scope for this project.

## Milestones

### 1. Infrastructure
Ansible Vault is set up for all secrets.
The Ansible playbook sets up Hetzner hosts with firewall, working DNS and IPv4 address, and attaches the existing volume.
The tear-down playbook deletes all hosts while the permanent resources remain.

### 2. Kubernetes cluster
The Ansible playbook installs the MicroK8s cluster and registers secondary cluster nodes.
Access to the cluster dashboard is possible with Headlamp or a similar tool, without public exposure.
The early resource evaluation is done.

### 3. Authentik, Jenkins, SonarQube
Authentik, the Jenkins controller and SonarQube are up and running, and their state is stored on the volume.
Registered users can log in to Jenkins and SonarQube via Authentik.
Jenkins provisions agents as Kubernetes pods and can execute a SonarQube analysis within a pipeline.

### 4. Pipelines
Pipelines with the 4 layers are running for the Java, PHP and Rust implementations.

### 5. Backup and restore
Encrypted backups are created before tear-down and periodically, and uploaded to Google Drive.
A Kubernetes job restores the latest backup onto an empty volume, and the restore is tested.

### 6. Hardening and threat model
The system is hardened as described in the Security section: RBAC, network policies and unprivileged, short-lived agents.
The STRIDE threat model is created.

### 7. Evaluation
Repeated setup/tear-down runs are compared, and provisioning duration and cost per CI day are measured.

### 8. Documentation
All documentation is created as described in the Goals and Documentation sections.
The complete runbook is validated.
