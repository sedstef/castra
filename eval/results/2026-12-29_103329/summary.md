# Benchmark 2026-12-29T10:33:29+00:00

- commit `50ebac9`
- servers: cpx22, cpx22, cpx12 in fsn1
- Ansible ran on: Hetzner VM (cpx22, fsn1)
- measured runs: 3 of 3 successful, failed ones are not part of the times
- warm-up (not part of the times): setup 12:16, teardown 3:55

| min:s | Median | Min | Max |
|---|---:|---:|---:|
| **setup** | 13:17 | 12:37 | 15:28 |
| setup: servers | 1:48 | 1:36 | 2:18 |
| setup: MicroK8s cluster | 5:28 | 5:24 | 5:58 |
| setup: cluster preparation | 0:23 | 0:21 | 0:24 |
| setup: backup | 0:01 | 0:01 | 0:02 |
| setup: TLS certificates | 0:29 | 0:28 | 0:32 |
| setup: authentik | 1:46 | 1:25 | 2:06 |
| setup: sonarqube | 2:14 | 2:10 | 2:29 |
| setup: jenkins | 1:13 | 1:06 | 1:38 |
| **teardown** | 4:34 | 4:01 | 4:57 |
| teardown: servers | 0:44 | 0:44 | 1:04 |
| teardown: TLS certificates | 0:11 | 0:11 | 0:12 |
| teardown: backup | 3:39 | 3:06 | 3:40 |
| **server lifetime** | 17:15 | 17:08 | 20:21 |

Setup and teardown fit into the first billed hour: yes, 39:39 min left for builds in the slowest run
