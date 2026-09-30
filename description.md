# Scalable and secure On-Demand CI infrastructure with microk8s and jenkins

## Goals

The goal is to build a complete scalable and secure CI infrastructure on demand.
The complete system should run on kubernetes using MicroK8s.
MicroK8s is a production ready Kubernetes implementation.
It can run on a single node without redundancy or on multiple nodes as fully high available system.
For the CI Jenkins is used.
Jenkins will be configured as multi agent system, meaning Jenkins controller is only configured for orchestration using agents to execute the pipeline steps.
Jenkins agent are dynamicly provisioned as Kuberenetes pods.
For the quality gate SoanrQube is used as a all-in-one instance on the Kuberenetes cluster.
The whole system is deployed via Ansible playbooks on Hetzner.
The ansible playbook will also provision the host infrastructure from scratch, install the Microk8s cluster and deploy the Kubernetes descriptors for the CI system.
The only resources which stay permanent are the domain, a static IP4 address with dns record pointing to it, and a volume for backup and restore.
The backup contains the persistet state, like Jenkins builds, SonarQube analysis and a centralized user db, like authentik.
Runtime and data are separeted.
For the jenkins controller a container image with needed plugins and configuration-as-code is created.

The architecture showroom https://petclinix.tech contains three implementations.
Jenkins will be configured to create a build using 4 layers (build, test, archunit, sonarqube) for each of the implemnetaions (rust, php, java). 
 
Special attention is payed to security.
All secrets, like API token, credentials are handled with Ansible Vault, there are no secrets in the repository.
Firewall is configured, Kuberenets-RBAC and network policis is used.
Jenkins agents have a short lifetime and runs as unpriviliged pods.
Backups will be saved encrpyted, restore is demonstrated by proof.

A short threat model of the system (using STRIDE), including the question what happens if a repository contaions bad code, is included.

To make the system deterministic all versions, like packages, microk8s channel, container images, jenkins plugins, are pinned.
There is a little evaluation to show : multiple Setup/Tear-down mit Vergleich des Ergebnisses, Provisionierungsdauer sowie Kosten pro CI-Tag im Vergleich zum Dauerbetrieb.

## Ressources

Sonarqube needs at least 4GB RAM, Jenkins and Authentik have also som RAM in there footprints.
An early evaluation shows the amount of needed server, and how to scale up the system with more agent runners.

## Documentaiotn

The repository is created with a README as runbook.
The runbook contains requirements, setup, tear down and restore.
A professional should be able to setup without additional questions.
A report with about 10-15 pages is created with sections motivation und requirements, architecture with diagrams, centrale design decisions (ADRs), implementation, security-Betrachtung/Threat Model, evaluation, limitationen and outlook to Layer 5 and outlook to thesis


## Distinction to Master Thesis

The master thesis will evaluate the dataflow in a newly 5th CI layer and proof that this 5th layer can catch malicous commits that the other 4 layers are unable to detect.
This project haa the main goals in building a secure, scalable on-demand CI infrastructure using only the existing 4 layers.
The main goal of this project is a secure ci infrastructure that is cost efficient. 


## Milestones

### 1. Infrastructure
Ansible playbook sets up hetzner hosts with working DNS and ipv4 address and mounts an existing volume.

### 2. Kubernetes cluster
Ansible playbook installs MicroK8s cluster and registers secondary cluster nodes.
Access to cluster dashboard is possible with Headlamp or similiar tool

### 3. Authentik, Jenkins, Sonarqube
Authentik for central authentication, Jenkins controller and sonarqube are up and running.
Authentication is possible for register user.
Jenkins pipeline can provisionize new Jenkins angents and executing sonar analysis within pipeline.

### 4. Backup and restore
The state is persisted and encryptet on the volume.
A kubernetes job can restore the backup.

### 5. Hardening
The system will be hardenend as described in goals section

### 6. Documentation
All documentation are created as described in goals nad documentation section.
The complet runbook is validated.
