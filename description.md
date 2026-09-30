# Scalable and Secure On-Demand CI Infrastructure with MicroK8s and Jenkins

## Goals

The goal is to build a complete, scalable and secure CI infrastructure on demand.
The complete system should run on Kubernetes using MicroK8s.
MicroK8s is a production-ready Kubernetes implementation.
It can run on a single node without redundancy or on multiple nodes as a fully highly available system.
Jenkins is used for CI.
Jenkins will be configured as a multi-agent system, meaning the Jenkins controller is only used for orchestration, while agents execute the pipeline steps.
Jenkins agents are dynamically provisioned as Kubernetes pods.
For the quality gate, SonarQube is used as an all-in-one instance on the Kubernetes cluster.
The whole system is deployed via Ansible playbooks on Hetzner.
The Ansible playbook will also provision the host infrastructure from scratch, install the MicroK8s cluster and deploy the Kubernetes descriptors for the CI system.
The only resources that remain permanent are the domain, a static IPv4 address with a DNS record pointing to it, and a volume for backup and restore.
The backup contains the persisted state, such as Jenkins builds, SonarQube analyses and a centralized user DB, such as Authentik.
Runtime and data are separated.
For the Jenkins controller, a container image with the needed plugins and configuration-as-code is created.

The architecture showroom https://petclinix.tech contains three implementations.
Jenkins will be configured to create a build using 4 layers (build, test, ArchUnit, SonarQube) for each of the implementations (Rust, PHP, Java).

Special attention is paid to security.
All secrets, such as API tokens and credentials, are handled with Ansible Vault; there are no secrets in the repository.
A firewall is configured, and Kubernetes RBAC and network policies are used.
Jenkins agents have a short lifetime and run as unprivileged pods.
Backups will be saved encrypted, and restore is demonstrated by proof.

A short threat model of the system (using STRIDE) is included, including the question of what happens if a repository contains malicious code.

To make the system deterministic, all versions, such as packages, MicroK8s channel, container images and Jenkins plugins, are pinned.
A short evaluation shows: multiple setup/tear-down runs with a comparison of the results, provisioning duration, and cost per CI day compared to continuous operation.

## Resources

SonarQube needs at least 4 GB RAM; Jenkins and Authentik also have some RAM in their footprints.
An early evaluation shows the number of servers needed and how to scale up the system with more agent runners.

## Documentation

The repository is created with a README as a runbook.
The runbook contains requirements, setup, tear-down and restore.
A professional should be able to set it up without additional questions.
A report of about 10-15 pages is created with the sections motivation and requirements, architecture with diagrams, central design decisions (ADRs), implementation, security considerations/threat model, evaluation, limitations, outlook to layer 5 and outlook to the thesis.

## Distinction from the Master's Thesis

The master's thesis will evaluate the data flow in a new 5th CI layer and prove that this 5th layer can catch malicious commits that the other 4 layers are unable to detect.
This project's main goal is building a secure, scalable on-demand CI infrastructure using only the existing 4 layers.
The main goal of this project is a secure CI infrastructure that is cost-efficient.

## Milestones

### 1. Infrastructure
The Ansible playbook sets up Hetzner hosts with working DNS and an IPv4 address and mounts an existing volume.

### 2. Kubernetes cluster
The Ansible playbook installs the MicroK8s cluster and registers secondary cluster nodes.
Access to the cluster dashboard is possible with Headlamp or a similar tool.

### 3. Authentik, Jenkins, SonarQube
Authentik for central authentication, the Jenkins controller and SonarQube are up and running.
Authentication is possible for registered users.
The Jenkins pipeline can provision new Jenkins agents and execute SonarQube analysis within the pipeline.

### 4. Backup and restore
The state is persisted and encrypted on the volume.
A Kubernetes job can restore the backup.

### 5. Hardening
The system will be hardened as described in the Goals section.

### 6. Documentation
All documentation is created as described in the Goals and Documentation sections.
The complete runbook is validated.
