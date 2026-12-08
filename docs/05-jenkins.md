# Jenkins

<!-- NOTES ONLY - write out later -->

## Deployment

- role `jenkins`, official Helm chart `jenkinsci/jenkins` 5.14.21, pulled as OCI artifact
- controller image `jenkins/jenkins:2.580.3-jdk25`, pinned by digest (`jenkins_image_tag`)
- on `apps` (next to the state volume), requests 768 Mi / limit 1.5 Gi, `-XX:MaxRAMPercentage=70`
  - TODO: RAM on `apps` once SonarQube runs there too
- `numExecutors: 0` -> controller only orchestrates, builds in agent pods
  - Kubernetes cloud from the chart's default JCasC config
  - TODO: agent pod templates, pinned to the `agents` node
- `JENKINS_HOME` on the state volume: static local PV `jenkins-home` (5 Gi), dir owned by uid 1000
- ingress `jenkins.ims-ci.sedelmaier.at`, certificate kept on the state volume (`tls_state`)

## Plugins

- pinned top-level plugins in `jenkins_plugins` (`group_vars/all/vars.yml`), installed by the chart at startup
  - `kubernetes`, `workflow-aggregator`, `git`, `configuration-as-code`, `oic-auth`, `matrix-auth`
- dependencies resolved by the plugin manager (latest compatible) -> not fully deterministic
- TODO: custom controller image with all plugins baked in (project goal: pinned plugins in the image)
  - also faster startup, no download from updates.jenkins.io per rebuild

## Configuration as Code

- `ansible/roles/jenkins/templates/jenkins.yaml.j2` -> chart `controller.JCasC.configScripts.jenkins` -> `jenkins.yaml`
- chart default config stays on (`defaultConfig: true`): URL, Kubernetes cloud, executors
  - chart leaves out its own `securityRealm` / `authorizationStrategy` when a config script defines them
- secrets not in the config: `${oidc-client-secret}`, `${escape-hatch-password}`
  - from Secret `jenkins-casc-secrets` (vault), mounted at `/run/secrets/additional`, resolved by JCasC
- UI changes are overwritten on the next run -> configuration only via the repo

## Authentication via authentik (OIDC)

- authentik side: blueprint `castra-jenkins` (role `authentik`)
  - OAuth2/OIDC provider `jenkins`: confidential client, secret from the vault
  - `grant_types: [authorization_code, refresh_token]` (see Pitfalls with Blueprints)
  - RS256 signing with the authentik self-signed certificate, Jenkins verifies via JWKS
  - redirect URIs: `/securityRealm/finishLogin` (login), `/` (logout)
  - scopes `openid email profile`; `profile` contains `preferred_username` and `groups`
  - application `jenkins`, policy bindings: only `ci-admins` / `ci-developers` may log in
- Jenkins side: plugin `oic-auth`
  - well-known discovery `https://auth.…/application/o/jenkins/.well-known/openid-configuration`
  - user name from `preferred_username`, groups from `groups`
  - PKCE, logout also at authentik
  - Jenkins reaches authentik via the public host name (hairpin through the ingress)
- why OIDC and not SAML/LDAP: native in the plugin, no LDAP outpost (extra pod)

## Authorization

- plugin `matrix-auth`, `globalMatrix` by authentik group
  - `ci-admins` -> `Overall/Administer`
  - `ci-developers` -> `Overall/Read`, `Job/Read|Build|Cancel|Workspace`, `View/Read`
- users in neither group: refused by authentik already (policy bindings), no permission in Jenkins either
- emergency access: oic-auth escape hatch, user `jenkins-escape`, group `ci-admins`, password in the vault
  - for when authentik is down; TODO: disable once the setup is stable?

## Verification

- scripted login as `jdoe` (group `ci-admins`): Jenkins -> authentik flow (identification, password) -> back to Jenkins
  - `whoAmI`: `jdoe`, authorities `authenticated`, `ci-admins`, `authentik Admins`
  - `/manage/` reachable -> admin rights from the group mapping
- TODO: check a `ci-developers` user (read/build only) and a user without group (refused)
