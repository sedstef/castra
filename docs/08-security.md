# Security and Threat Model

<!-- NOTES ONLY - write out later -->

## Hardening

### Kubernetes permissions (RBAC)

- finding: MicroK8s starts the API server with `--authorization-mode=AlwaysAllow`
  - Roles and RoleBindings can be created, but are not enforced: any service account token = cluster admin
  - noticed only by asking the API server (`kubectl auth can-i ... --as`), all manifests looked correct
- fix: `microk8s enable rbac` (role `controlplane`), before the other addons -> `RBAC,Node`
  - kubelets already have their own certificates (`system:node:<name>`) -> restricted to their own node by the Node authorizer
- service accounts
  - `default` accounts: no API token mounted (`automountServiceAccountToken: false`)
  - Jenkins: may manage pods in `jenkins-agents` only (Role from the chart)
  - authentik: chart's service account with cluster-wide role removed, only needed for managed outposts
- admin access: client certificate in the kubeconfig (`system:masters`), one person

### Pod Security

- Pod Security Standard `restricted` enforced on `authentik`, `jenkins`, `jenkins-agents`, `sonarqube`
  - no root, no capabilities, no host paths/network, seccomp `RuntimeDefault`
  - needed changes: security context for both Postgres and authentik; Jenkins and SonarQube already complied
- exception `backup`: reads the files of all services from the node (root + hostPath), see Backup and Restore
- not changed: namespaces of the MicroK8s addons (Calico needs privileged pods)
- build agents: additionally limited in CPU, memory and disk (`ephemeralStorage`)

### Network policies

- enforced by Calico; all in `ansible/roles/hardening/templates/network-policies.yaml.j2`
- default deny in both directions per namespace, then single connections allowed

| From                | To                                                          |
|---------------------|-------------------------------------------------------------|
| ingress             | authentik, Jenkins, SonarQube (web port)                    |
| authentik/SonarQube | own Postgres                                                |
| Jenkins             | API server, internet (443)                                  |
| build agents        | Jenkins, internet (80, 443)                                 |
| backup jobs         | internet (port of Nextcloud)                                |
| all of these        | cluster DNS                                                 |

- "internet" excludes private ranges and the metadata service (169.254.169.254)
  - nodes have public addresses -> on them only 80/443 (ingress) reachable, not SSH, API server, kubelet, registry
- before: a build could push to the registry (no authentication, NodePort 32000) and replace the Jenkins image
- pitfall: cert-manager's solver pods run in the service namespaces -> own policy, otherwise renewals fail weeks later

### Nodes

- firewall: see Infrastructure; SSH and API server can be limited to own addresses (`admin_source_cidrs`)
- SSH: keys only, password login disabled (role `node_hardening`)

### Verification

- `ansible/verify_hardening.yml`, repeatable
  - permissions: `kubectl auth can-i` as agent and as Jenkins
  - Pod Security: privileged pod refused in every restricted namespace
  - network: pod like a build agent tries databases, API server, kubelet, registry, SSH, metadata service
  - also checks that the needed connections still work
- result on the cluster (2026-12-28)

| Check                                              | Before           | After       |
|----------------------------------------------------|------------------|-------------|
| permissions as expected                            | 1 of 6           | 6 of 6      |
| targets a build must not reach (19)                | 19 reachable     | 0 reachable |
| connections a build needs (4)                      | 4 work           | 4 work      |
| API token in a pod with the default account        | mounted          | none        |

## Threat Model (STRIDE)

### Scope and assets

- assets: credentials (vault, SonarQube token, Nextcloud app password), Jenkins controller, integrity of build results, user data in authentik, state volume, Hetzner account
- attackers considered
  - outsider on the internet
  - author of a built repository or one of its dependencies (malicious code in a build)
  - `ci-developers` user exceeding their permissions
- out of scope: Hetzner itself, physical access, a compromised admin machine (holds vault password, SSH key, kubeconfig)

### Trust boundaries

1. internet -> ingress (HTTPS), SSH and API server of the nodes
2. build agent -> everything else: agents run untrusted code
3. service -> its database
4. cluster -> external services: Nextcloud, GitHub, Maven Central, Let's Encrypt
5. admin machine -> cluster and Hetzner API

<!-- TODO: data flow diagram with these boundaries -->

### Threats

| | Threat | Mitigation | Remaining risk |
|-|--------|------------|----------------|
| **S** | Login as another user | central login (authentik), local logins only for emergencies with random passwords | no MFA |
| **S** | Agent or pod acts as another service | no API tokens in pods, RBAC, network policies | |
| **T** | Build changes the controller or other builds | `numExecutors: 0`, one new pod per build, no shared cache | |
| **T** | Images replaced in the registry | firewall, no path from the agents | registry without authentication: other pods and nodes can write |
| **T** | Dependencies or images replaced upstream | images by digest, direct Jenkins plugins pinned | plugin dependencies and Maven artifacts of the projects not pinned by hash |
| **R** | Who changed or started what? | Jenkins build causes, authentik event log, configuration in git | no Kubernetes audit log, logs are gone after a teardown |
| **I** | Secrets in the repository | Ansible Vault | one password protects everything |
| **I** | Build reads databases or secrets | network policies, own namespace, no API token | SonarQube token readable during the analysis stage |
| **I** | Backup read at the storage provider | encrypted by restic before the upload | state volume itself not encrypted |
| **I** | Traffic read on the network | HTTPS from outside | HTTP inside the cluster, pod traffic between nodes (VXLAN) unencrypted |
| **D** | Build uses up CPU, memory or disk | limits per pod, own node, one build at a time, timeouts | blocks other builds until the timeout |
| **D** | Overload from the internet, loss of a node | rebuild with one command | no rate limiting, single control plane |
| **D** | State volume lost | backups, automatic restore, delete protection | changes since the last backup |
| **E** | Break-out from a build container | unprivileged, seccomp, no capabilities, dedicated node | kernel bug -> agents node; from there the registry and the node network |
| **E** | Any pod becomes cluster admin | RBAC enforced (was `AlwaysAllow`) | |
| **E** | `ci-developers` run own code on the controller | may only start jobs, not change them; pipelines run in the Groovy sandbox | |

### What if a built repository contains malicious code?

- it runs: `mvnw`, build plugins and tests are arbitrary code, by design
- it can
  - use CPU and memory of its pod until the timeout
  - connect to the internet (needed for dependencies) -> download more code, send out data, attack others
  - read the source code and the workspace of its own build
  - read the SonarQube token in the last stage -> create projects, upload false analysis results
  - falsify its own test results
- it cannot
  - reach databases, SonarQube's/authentik's internal ports, API server, kubelet, registry, SSH, metadata service
  - become root, use the Kubernetes API, start pods
  - affect later builds: the pod is deleted, nothing is shared
- it reaches only as far as the public services: same as any outsider
- possible next steps
  - egress proxy with an allow list (GitHub, Maven Central) or a repository mirror
  - SonarQube analysis in a separate pod, so the build never sees the token
  - project-specific instead of global SonarQube tokens
  - stronger isolation (gVisor, Kata)

## Open Points

- TODO: MFA in authentik
- TODO: registry authentication
