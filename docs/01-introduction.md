# Introduction

> Castra, the fortified camps that Roman legions built the same way at every stop on a march and took down again when they moved on [@polybius; @josephus].

## Goals

The goal is a secure, scalable and cost-efficient CI infrastructure that is created on demand with a single Ansible command on Hetzner and torn down completely by a second playbook.
Additional nodes can be added to scale the capacity for build agents.
The setup playbook provisions the hosts, installs a MicroK8s cluster and deploys Jenkins, SonarQube and Authentik for central authentication.
The Jenkins controller image contains pinned plugins and configuration-as-code; the controller only orchestrates, while short-lived agents run as Kubernetes pods.
Jenkins builds the three Petclinix implementations (Java, PHP, Rust, <https://petclinix.tech>) with 4 layers: compile, test, structure (e.g. ArchUnit, Deptrac) and code quality (SonarQube).

## Scope

The thesis evaluates whether a 5th CI layer based on data flow analysis can detect vulnerabilities that slip through the other 4 layers; the CI infrastructure only serves as its basis.
This project uses only the existing 4 layers; layer 5, including LLM-based CodeQL query generation, is out of scope.

## Structure of this Report

<!-- TODO: one sentence per chapter once the chapters exist -->
<!-- NOTES:
- 02 Infrastructure Provisioning: Hetzner servers, persistent resources, teardown
- 03 Kubernetes Cluster: MicroK8s install, addons, join, access, ADR on managing Kubernetes resources
- 04 Central User Management: Authentik, users from CSV, persistent data
- 05 Jenkins: deployment, configuration as code, login via authentik
- 06 SonarQube: deployment, login via authentik, analysis token
- 07 Backup and restore: encrypted backups on Nextcloud
- 08 Security: hardening, STRIDE threat model
- TODO: pipelines, evaluation
-->
