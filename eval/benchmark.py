#!/usr/bin/env python3
"""Measures how long setup (site.yml) and teardown (delete_site.yml) take.

    python3 eval/benchmark.py            # 1 warm-up + 3 measured runs
    python3 eval/benchmark.py --runs 1

ansible/benchmark.yml runs it on a Hetzner VM instead, so the times don't
depend on the connection of this computer (Ansible, Jenkins image upload).

The warm-up run is recorded, but not part of the statistics: it builds the
Jenkins image if it is not cached yet, and uploads the first (full) backup.

Starts real servers: every run is billed as one hour of all servers (more if
setup + teardown take longer than an hour).

The backups go to their own Nextcloud folder: only the last 5 are kept, so
the benchmark would otherwise replace all real ones.

Results: eval/results/<start time>/ (runs.jsonl, summary.md, logs).
"""

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import hetzner

BACKUP_REPOSITORY = "rclone:nextcloud:castra-backup-eval"
VOLUME = "ims-ci-state"
KUBECONFIG = Path("~/.kube/ims-ci@hetzner.yaml").expanduser()

# Ansible role -> phase in the summary. Tasks outside of roles create or
# delete the Hetzner resources. Roles not listed are shown by their own name.
PHASES = {
    "node_hardening": "MicroK8s cluster",
    "microk8s": "MicroK8s cluster",
    "controlplane": "MicroK8s cluster",
    "worker": "MicroK8s cluster",
    "state_volume": "cluster preparation",
    "sonarqube_node": "cluster preparation",
    "hardening": "cluster preparation",
    "cluster_issuer": "cluster preparation",
    "local_storage": "cluster preparation",
    "tls_state": "TLS certificates",
}

# "role : task ------- 12.34s", printed by profile_tasks after TASKS RECAP
TASK_TIME = re.compile(r"^(.+?) -*\s*(\d+\.\d\d)s$")


def parse_phases(output):
    """Seconds per phase, from the recap of the profile_tasks callback."""
    phases = {}
    for line in output.rpartition("TASKS RECAP")[2].splitlines():
        match = TASK_TIME.match(line)
        if not match:
            continue
        role, separator, _ = match[1].partition(" : ")
        if separator:
            phase = PHASES.get(role, role)
        elif match[1] == "Gathering Facts":
            phase = "MicroK8s cluster"
        else:
            phase = "servers"
        phases[phase] = round(phases.get(phase, 0) + float(match[2]), 2)
    return phases


def play(playbook, log, *extra_vars):
    """Runs a playbook, shows and logs its output, returns its timing."""
    env = os.environ | {
        "ANSIBLE_CALLBACKS_ENABLED": "ansible.posix.profile_tasks",
        "PROFILE_TASKS_TASK_OUTPUT_LIMIT": "all",
        "PROFILE_TASKS_SORT_ORDER": "none",
        "ANSIBLE_NOCOLOR": "1",
        "PYTHONUNBUFFERED": "1",
    }
    env.pop("ANSIBLE_FORCE_COLOR", None)
    command = ["ansible-playbook", f"ansible/{playbook}"]
    for var in (f"backup_repository={BACKUP_REPOSITORY}", *extra_vars):
        command += ["-e", var]

    lines = []
    start = time.monotonic()
    # cwd: ansible.cfg is only found in the repo root
    with log.open("w") as file, subprocess.Popen(
        command, cwd=hetzner.ROOT, env=env, text=True, errors="replace",
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    ) as process:
        for line in process.stdout:
            print(line, end="", flush=True)
            file.write(line)
            lines.append(line)
    return {
        "ok": process.returncode == 0,
        "seconds": round(time.monotonic() - start, 1),
        "phases": parse_phases("".join(lines)),
    }


def servers():
    """The cluster's servers, without the VM of ansible/benchmark.yml."""
    return [s for s in hetzner.get("servers")["servers"] if s["labels"].get("castra-role") != "benchmark"]


def new_certificates():
    """Certificates requested from Let's Encrypt in this cluster (None: unknown)."""
    try:
        output = subprocess.run(
            ["kubectl", "--kubeconfig", KUBECONFIG, "get", "certificaterequests", "-A", "-o", "name"],
            check=True, capture_output=True, text=True, timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError) as error:
        print(f"WARNING: could not check for new certificates: {error}")
        return None
    return len(output.split())


def wait_until_deleted(timeout=180):
    """The next setup needs the volume detached, which happens after the deletion."""
    deadline = time.monotonic() + timeout
    while True:
        attached = [v["name"] for v in hetzner.get("volumes")["volumes"] if v["server"]]
        remaining = [s["name"] for s in servers()]
        if not attached and not remaining:
            return
        if time.monotonic() > deadline:
            raise SystemExit(f"still there after the teardown: servers {remaining}, attached volumes {attached}")
        time.sleep(5)


def run_once(name, directory):
    print(f"\n===== {name}: setup =====\n")
    started = datetime.now(timezone.utc)
    setup = play("site.yml", directory / f"{name}-setup.log")
    created = [datetime.fromisoformat(s["created"]) for s in servers()]
    certificates = new_certificates() if setup["ok"] else None

    print(f"\n===== {name}: teardown =====\n")
    # a half-built cluster has nothing to back up; the volume is kept anyway
    options = [] if setup["ok"] else ["backup_enabled=false"]
    teardown = play("delete_site.yml", directory / f"{name}-teardown.log", *options)
    if not teardown["ok"]:
        print("\nTeardown failed, trying again without a backup (the volume is kept)\n")
        play("delete_site.yml", directory / f"{name}-teardown-retry.log", "backup_enabled=false")
    deleted = datetime.now(timezone.utc)
    wait_until_deleted()

    lifetimes = [(deleted - c).total_seconds() for c in created]
    return {
        "run": name,
        "started": started.isoformat(timespec="seconds"),
        "ok": setup["ok"] and teardown["ok"],
        "setup": setup,
        "teardown": teardown,
        # first server created until all deleted, this is what Hetzner bills
        "lifetime_seconds": round(max(lifetimes, default=0), 1),
        "billed_server_hours": sum(math.ceil(s / 3600) for s in lifetimes),
        "new_certificates": certificates,
    }


def minutes(seconds):
    return f"{int(seconds + 0.5) // 60}:{int(seconds + 0.5) % 60:02d}"


def row(label, values):
    cells = [statistics.median(values), min(values), max(values)]
    return f"| {label} | " + " | ".join(minutes(v) for v in cells) + " |"


def summary(runs, metadata):
    """Markdown summary of the measured runs (without the warm-up)."""
    measured = [r for r in runs if r["run"] != "warmup"]
    good = [r for r in measured if r["ok"]]
    lines = [
        f"# Benchmark {metadata['started']}",
        "",
        f"- commit `{metadata['commit']}`{' + uncommitted changes' if metadata['dirty'] else ''}",
        f"- servers: {', '.join(metadata['servers'])} in {metadata['location']}",
        f"- Ansible ran on: {metadata['controller']}",
        f"- measured runs: {len(good)} of {len(measured)} successful, failed ones are not part of the times",
    ]
    for r in runs:
        if r["run"] == "warmup":
            lines.append(f"- warm-up (not part of the times): setup {minutes(r['setup']['seconds'])},"
                         f" teardown {minutes(r['teardown']['seconds'])}")
    if not good:
        return "\n".join(lines) + "\n"

    lines += ["", "| min:s | Median | Min | Max |", "|---|---:|---:|---:|"]
    for part in ("setup", "teardown"):
        lines.append(row(f"**{part}**", [r[part]["seconds"] for r in good]))
        for phase in dict.fromkeys(p for r in good for p in r[part]["phases"]):
            lines.append(row(f"{part}: {phase}", [r[part]["phases"].get(phase, 0) for r in good]))
    lines.append(row("**server lifetime**", [r["lifetime_seconds"] for r in good]))

    longest = max(r["lifetime_seconds"] for r in good)
    fits = (f"yes, {minutes(3600 - longest)} min left for builds in the slowest run"
            if longest <= 3600 else "NO, a session costs at least two hours")
    lines += ["", f"Setup and teardown fit into the first billed hour: {fits}"]
    return "\n".join(lines) + "\n"


def git(*arguments):
    return subprocess.run(["git", *arguments], cwd=hetzner.ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description="Measures setup and teardown, after one warm-up run.")
    parser.add_argument("--runs", type=int, default=3, help="measured runs after the warm-up (default: 3)")
    parser.add_argument("--controller", default="local computer",
                        help="where Ansible runs, for the summary (default: %(default)s)")
    arguments = parser.parse_args()
    runs_wanted = arguments.runs
    if runs_wanted < 1:
        parser.error("--runs must be at least 1")

    existing = [s["name"] for s in servers()]
    if existing:
        raise SystemExit(f"Servers exist: {existing}. The benchmark would delete them, "
                         "run ansible/delete_site.yml first.")
    # without it, site.yml would look for a backup in the benchmark's folder
    # and start with empty services
    if VOLUME not in [v["name"] for v in hetzner.get("volumes")["volumes"]]:
        raise SystemExit(f"Volume {VOLUME} does not exist, run ansible/site.yml and ansible/delete_site.yml first.")

    started = datetime.now().astimezone()
    directory = hetzner.RESULTS / started.strftime("%Y-%m-%d_%H%M%S")
    directory.mkdir(parents=True)
    metadata = {
        "started": started.isoformat(timespec="seconds"),
        "commit": git("rev-parse", "--short", "HEAD"),
        "dirty": bool(git("status", "--porcelain", "--", ".", ":!eval/results")),
        "controller": arguments.controller,
        **hetzner.infrastructure(),
    }

    runs = []
    try:
        for name in ["warmup", *(f"run{i}" for i in range(1, runs_wanted + 1))]:
            result = run_once(name, directory)
            runs.append(result)
            with (directory / "runs.jsonl").open("a") as file:
                file.write(json.dumps({**result, "metadata": metadata}) + "\n")
            if name == "warmup" and not result["ok"]:
                raise SystemExit(f"The warm-up failed, see the logs in {directory}")
            if result["new_certificates"]:
                print(f"WARNING: {result['new_certificates']} new certificate(s) requested from Let's Encrypt")
                # once is fine (renewal), but the warm-up saved them
                if name != "warmup":
                    raise SystemExit("The saved certificates are not reused. Stopped, "
                                     "Let's Encrypt allows only 5 per host name and week.")
    finally:
        if runs:
            text = summary(runs, metadata)
            (directory / "summary.md").write_text(text)
            print(f"\n{text}\nResults: {directory}")
        try:
            left = [s["name"] for s in servers()]
        except OSError as error:
            left = [f"unknown, {error}"]
        if left:
            print(f"\nWARNING: servers still running and billed: {left}\n"
                  "Delete them: ansible-playbook ansible/delete_site.yml", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
