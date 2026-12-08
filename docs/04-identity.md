# Central User Management

<!-- NOTES ONLY - write out later -->

## Choice of Identity Provider (ADR)

- requirement: one user base for Jenkins + SonarQube, users pre-seeded from a file, everything in Ansible
- candidates
  - Authentik: OIDC, SAML, LDAP outpost, admin UI, declarative blueprints (YAML)
  - Keycloak: industry standard, realm import JSON, `community.general.keycloak_*` modules; JVM, similar or more RAM
  - LLDAP + Authelia: < 100 MB, LDAP + OIDC; no SAML, fewer features (flows, MFA policies)
- decision: Authentik
  - already named in the project description
  - blueprints = declarative config, mountable as Kubernetes Secret -> fits the disposable rebuild
  - OIDC for Jenkins, SAML for SonarQube Community (no native OIDC there)
- TODO: measured RAM usage (server/worker/postgres) vs. Keycloak

## Deployment

- role `authentik`, runs on `localhost` against the fetched kubeconfig (`kubernetes.core`)
- official Helm chart `goauthentik/authentik`, version + image digest pinned in `ansible/group_vars/all/vars.yml`
  - pulled as OCI artifact (`oci://ghcr.io/goauthentik/helm-charts/authentik`) -> no `helm repo add`, independent of the local Helm repo config
  - since 2025.10 no Redis needed -> only server, worker, Postgres
  - Bitnami Postgres subchart not used (Bitnami images no longer freely maintained, no clean digest pin)
  - own Postgres StatefulSet, official image pinned by digest
- placement
  - server + worker on `controlplane` (`global.nodeSelector`) -> RAM on `apps` stays free for Jenkins/SonarQube
  - Postgres on `apps`, because the state volume is attached there
  - TODO: check RAM on `controlplane` (k8s + ingress + authentik) during the resource evaluation
  - `AUTHENTIK_WEB__WORKERS=1`, memory limits 1 Gi server/worker
- config entirely from Secret `authentik-config` (chart `authentik.existingSecret`), values from Ansible Vault
- ingress `auth.ims-ci.sedelmaier.at`, class `public`, cert-manager ClusterIssuer `letsencrypt-prod` (`cert_issuer`), certificate kept on the state volume (see Infrastructure)
- bootstrap: `AUTHENTIK_BOOTSTRAP_PASSWORD`/`_TOKEN` -> admin `akadmin`, only applied on first start (empty DB)

## Persistent Data

- Hetzner Volume `ims-ci-state` mounted at `/mnt/ims-ci-state` on `apps` (role `state_volume`, fstab, `nofail`)
- StorageClass `local-state` (no provisioner) + static local PV per service, `nodeAffinity` -> `apps`
- PV `Retain` + fixed `claimRef` -> after a rebuild the same directory is bound again
- users, sessions, changed passwords survive teardown/setup

## Users from CSV

- `ansible/files/users.csv`, vault-encrypted, columns `username,name,email,groups,password`
- groups separated by `;`; existing groups like `authentik Admins` (superuser) can be referenced
- `lookup('file')` decrypts vault files transparently, parsed with `community.general.from_csv`
- Ansible renders a blueprint -> Secret `authentik-blueprint-users` -> mounted into the worker, applied automatically
  - authentik watches the blueprint directory and re-applies blueprints periodically
- groups: `state: present`
- users: `state: created` -> only created if missing
  - otherwise every re-apply would reset passwords users changed
  - downside: later changes to name/email/groups in the CSV are not applied to existing users
  - TODO: second entry with `state: present` without password, if needed
- passwords never in plaintext in git, `no_log` on all tasks that touch them

## SSO Clients

- TODO: Jenkins -> OIDC provider (`oic-auth` plugin, JCasC), groups claim -> `matrix-auth`
- TODO: SonarQube -> SAML provider (Community supports SAML, not OIDC), group sync
- added together with the Jenkins/SonarQube deployment

## Security

- TODO: MFA for `authentik Admins`?
- TODO: network policy: Postgres only reachable from authentik pods
- TODO: admin UI publicly reachable -> restrict?
