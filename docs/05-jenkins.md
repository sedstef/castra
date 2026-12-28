# Jenkins

<!-- NOTES ONLY - write out later -->

## Deployment

- role `jenkins`, official Helm chart `jenkinsci/jenkins` 5.14.21, pulled as OCI artifact
- controller image `jenkins/jenkins:2.580.3-jdk25`, pinned by digest (`jenkins_image_tag`)
- on `apps` (next to the state volume), requests 768 Mi / limit 1.5 Gi, `-XX:MaxRAMPercentage=70`
  - TODO: RAM on `apps` once SonarQube runs there too
- `numExecutors: 0` -> controller only orchestrates, builds in agent pods (see Build Agents)
- `JENKINS_HOME` on the state volume: static local PV `jenkins-home` (5 Gi), dir owned by uid 1000
- ingress `jenkins.ims-ci.sedelmaier.at`, certificate kept on the state volume (`tls_state`)

## Plugins

- first version: chart installs `installPlugins` at every start
  - downloads from updates.jenkins.io on every rebuild, slow, dependencies different each time
  - plugins installed through the UI stay in `JENKINS_HOME` -> real plugin set not visible in the repo
- now: own controller image, `images/jenkins/`
  - `Dockerfile`: `FROM jenkins/jenkins:2.580.3-jdk25@sha256:...` + `jenkins-plugin-cli --plugin-file plugins.txt`
  - `plugins.txt`: only the direct plugins, pinned
    - `kubernetes`, `workflow-aggregator`, `git`, `configuration-as-code`, `oic-auth`, `matrix-auth`, `job-dsl`, `junit`, `sonar`
  - dependencies (66 of 72 plugins) not pinned: latest compatible at build time (deliberate decision)
    - pinning all would mean maintaining 72 versions by hand; Jenkins core + direct plugins define the behaviour
    - traceability: image contains `/usr/share/jenkins/ref/plugins-installed.txt` (all plugins + resolved versions)
  - image tag = hash of `Dockerfile` + `plugins.txt`
    - unchanged files -> same tag -> locally cached image reused -> same dependency versions across rebuilds
    - changed file -> new image, dependencies resolved again
    - TODO: cache is local to the Ansible machine; another machine resolves dependencies anew
- chart values: `installPlugins: false` (no plugin volumes, no download), `overwritePlugins: true`
  - init container empties `JENKINS_HOME/plugins` on every start, Jenkins copies the plugins from the image
  - -> exactly the image's plugins are loaded, UI installs vanish on restart
- delivery to the cluster: build with podman on the Ansible machine -> MicroK8s registry (`localhost:32000`)
  - push through an SSH tunnel to the control plane (registry has no authentication, closed by the firewall)
  - registry storage is on the control plane's disk -> gone after a teardown -> pushed again on every rebuild
  - nodes pull `localhost:32000/castra/jenkins:<tag>` (registry NodePort on every node)

## Configuration as Code

- `ansible/roles/jenkins/templates/jenkins.yaml.j2` -> chart `controller.JCasC.configScripts.jenkins` -> `jenkins.yaml`
- chart default config stays on (`defaultConfig: true`): URL, Kubernetes cloud, executors
  - chart leaves out its own `securityRealm` / `authorizationStrategy` when a config script defines them
- secrets not in the config: `${oidc-client-secret}`, `${escape-hatch-password}`, `${sonarqube-token}`
  - from Secret `jenkins-casc-secrets` (vault), mounted at `/run/secrets/additional`, resolved by JCasC
  - read only at startup -> pod annotation with the token's hash restarts Jenkins when the SonarQube token changes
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

## Build Agents

- Kubernetes plugin, cloud + pod template from the chart (`agent:` in `values.yaml.j2`)
  - one pod per build, deleted afterwards (`idleMinutes: 0`, `podRetention: Never`) -> no state shared between builds
  - cost: Maven downloads all dependencies in every build, TODO: cache/proxy?
- image `jenkins/inbound-agent:3398.v6017b_7079644-1-jdk21`, pinned by digest
  - official image is enough: Maven comes with the project (`mvnw`)
  - Java 21 instead of the chart's 25: the Petclinix backend targets 21
- own namespace `jenkins-agents` -> agents can't reach the Secrets of the `jenkins` namespace
  - Pod Security Standard `restricted` enforced -> Kubernetes refuses privileged/root pods, also ones defined in a pipeline
  - uid 1000, all capabilities dropped, seccomp `RuntimeDefault`, no service account token
  - chart creates the Role for starting pods only in this namespace
- nodes: label `castra/build-agent=true`, set by Ansible on `jenkins_agent_nodes` -> scaling = more nodes in the list
- resources: request 0.5 CPU / 1 Gi, limit 1 CPU / 1400 Mi; `agents` node has 1 vCPU / 2 GB
  - Java backend measured locally with these limits (cgroup peak, incl. page cache): compile 395 Mi, tests 738 Mi, whole pipeline with SonarQube scanner 1212 Mi
  - `agents` node: approx. 1290 MB available next to MicroK8s -> fits, but tight; bigger builds (Rust) need a bigger server type
  - whole pipeline 4:10 min on 1 CPU with a filled Maven cache; downloads come on top in the pod
  - `containerCap` (`jenkins_agent_max_pods`) 1 -> second build waits in the queue instead of as a pending pod

## Jobs

- `jobs.yaml.j2` -> second JCasC script, job DSL creates one pipeline job per entry of `jenkins_jobs`
- pipelines are plain files, `ansible/roles/jenkins/files/jobs/<name>.Jenkinsfile`
  - text passes Helm `tpl`, JCasC and the job DSL -> escaped in the template, the files stay normal Jenkinsfiles
- `kubernetes-cloud-test`: smoke test for agent pod and SonarQube token
- `java-springboot-react-mtier`: one stage per layer -> failed stage = layer that caught the problem
  - compile: `mvnw clean test-compile`
  - test: `mvnw verify` without `ArchitectureTest`, incl. JaCoCo coverage check
  - structure: `mvnw surefire:test -Dtest=ArchitectureTest` (ArchUnit)
  - code quality: SonarQube scanner, waits for the quality gate (`sonar.qualitygate.wait`), no webhook needed
- CodeQL and Joern (layer 5) are deliberately left out, see Distinction from the Master's Thesis
- TODO: PHP and Rust pipelines

## Verification

- scripted login as `jdoe` (group `ci-admins`): Jenkins -> authentik flow (identification, password) -> back to Jenkins
  - `whoAmI`: `jdoe`, authorities `authenticated`, `ci-admins`, `authentik Admins`
  - `/manage/` reachable -> admin rights from the group mapping
- TODO: check a `ci-developers` user (read/build only) and a user without group (refused)
