
---
# pandoc description.md -o description.pdf

author: Stefan Sedelmaier BSc
title-meta: "Castra: Scalable and Secure On-Demand CI Infrastructure with MicroK8s and Jenkins"
papersize: a4
geometry: margin=2cm
colorlinks: true
header-includes: |
  \usepackage{fancyhdr}
  \pagestyle{fancy}
  \fancyhf{}
  \renewcommand{\headrulewidth}{0pt}
  \fancyfoot[L]{Stefan Sedelmaier BSc}
  \fancyfoot[R]{\thepage}
---
# Castra: Scalable and Secure On-Demand CI Infrastructure with MicroK8s and Jenkins

> Castra, the fortified camps that Roman legions built the same way at every stop on a march and took down again when they moved on (Polybius, Histories 6.27–42; Josephus, The Jewish War 3.76–93).
 
## Goals

The goal is a secure, scalable and cost-efficient CI infrastructure that is created on demand with a single Ansible command on Hetzner and torn down completely by a second playbook.
Additional nodes can be added to scale the capacity for build agents.
The setup playbook provisions the hosts, installs a MicroK8s cluster and deploys Jenkins, SonarQube and Authentik for central authentication.
The Jenkins controller image contains pinned plugins and configuration-as-code; the controller only orchestrates, while short-lived agents run as Kubernetes pods.
Jenkins builds the three Petclinix implementations (Java, PHP, Rust, https://petclinix.tech) with 4 layers: compile, test, structure (e.g. ArchUnit, Deptrac) and code quality (SonarQube).
If no suitable tool exists for a language and layer, such as a structure tool for Rust, this is documented in the report as a limitation of this kind of CI.

**State and backup:** Only the domain, a static IPv4 address with its DNS record and a Hetzner volume remain permanent on Hetzner.
The volume holds the live state, including the TLS certificates, which are reused on each setup to avoid the Let's Encrypt rate limits.
Encrypted backups are uploaded to Google Drive before each tear-down, and in case the volume is lost, a Kubernetes job restores them onto a new volume.

**Security:** All secrets are handled with Ansible Vault; there are no secrets in the repository.
A firewall, Kubernetes RBAC and network policies are used, and Jenkins agents run as unprivileged pods.
A short STRIDE threat model covers the question of what happens if a built repository contains malicious code.

**Determinism:** All versions are pinned: packages, MicroK8s snap revision, container images (by digest), Helm charts and Jenkins plugins.
An evaluation compares repeated setup/tear-down runs and measures provisioning duration and cost per CI day compared to continuous operation.

**Resources:** An early evaluation checks whether three servers with 2 vCPUs and 4 GB RAM suffice, given SonarQube's memory needs and memory-intensive Rust builds.

## Documentation

A README serves as runbook (requirements, setup, tear-down, restore), so that someone else can set up the infrastructure without further questions.
A report of about 10-15 pages covers motivation and requirements, architecture with diagrams, design decisions as short ADRs, implementation, security and threat model, evaluation, limitations and an outlook to layer 5 and the thesis.
The formal requirements of the course apply additionally.

## Distinction from the Master's Thesis

The thesis evaluates whether a 5th CI layer based on data flow analysis can detect vulnerabilities that slip through the other 4 layers; the CI infrastructure only serves as its basis.
This project uses only the existing 4 layers; layer 5, including LLM-based CodeQL query generation, is out of scope.

## Milestones

1. **Infrastructure:** Ansible Vault, Hetzner hosts with firewall, DNS and IPv4, attached volume; tear-down playbook.
2. **Kubernetes:** MicroK8s cluster with secondary nodes, dashboard access (e.g. Headlamp); early resource evaluation.
3. **Services:** Authentik, Jenkins and SonarQube running with login via Authentik and agents as pods.
4. **Pipelines:** 4-layer pipelines for Java, PHP and Rust.
5. **Backup and restore:** Encrypted backups on Google Drive, tested restore.
6. **Hardening:** RBAC, network policies, unprivileged agents, STRIDE threat model.
7. **Evaluation:** Repeated setup/tear-down, provisioning duration, cost per CI day.
8. **Documentation:** Runbook validated, report written.
