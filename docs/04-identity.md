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

- one blueprint per client, all in Secret `authentik-blueprints` (`castra-users.yaml`, `castra-jenkins.yaml`, `castra-sonarqube.yaml`)
- Jenkins: OIDC provider + application, blueprint `castra-jenkins` (see Jenkins chapter)
- SonarQube: SAML provider + application, blueprint `castra-sonarqube` (see SonarQube chapter)

## Pitfalls with Blueprints

- found while adding the Jenkins client, all handled in `ansible/roles/authentik/tasks/blueprints.yml`
- discovery of new blueprint files only hourly (schedule `blueprints_discovery`, `5 * * * *`)
  - new key in the mounted Secret -> unapplied for up to an hour, Jenkins login fails meanwhile
  - fix: playbook triggers the schedule via API (`/tasks/schedules/<id>/send/`), waits until all castra blueprints are applied
- instances matched by file path, but instance names are unique
  - renaming the Secret (new mount path) -> new file with the same `metadata.name` can't be registered
  - fix: delete castra instances with a stale path; the objects they created (users, groups) stay
- discovery applies blueprints in parallel
  - `castra-users` and `castra-jenkins` both touch the groups `ci-admins`/`ci-developers`
  - -> Postgres deadlock in the cache invalidation, blueprint status `error`
  - fix: re-apply failed blueprints one by one (apply API only enqueues -> wait for `last_applied` to change)
- OAuth2 provider: `grant_types` defaults to an empty list
  - the admin UI fills it in, a blueprint does not -> every login rejected:
    `invalid_request` "The request is otherwise malformed", server log "Invalid grant_type for provider"
  - fix: `grant_types: [authorization_code, refresh_token]` in the blueprint
- lesson: blueprints are only as complete as the attributes they set; compare with an object created in the UI

## Security

- TODO: MFA for `authentik Admins`?
- TODO: network policy: Postgres only reachable from authentik pods
- TODO: admin UI publicly reachable -> restrict?
