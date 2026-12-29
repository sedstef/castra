"""Shared by benchmark.py and cost.py: read-only access to the Hetzner Cloud API."""

import json
import re
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
SETTINGS = ROOT / "ansible" / "group_vars" / "all" / "vars.yml"


def get(path):
    """GET a resource, with the token site.yml uses as well (.env)."""
    token = re.search(r"^HCLOUD_TOKEN=(.*)$", (ROOT / ".env").read_text(), re.M)
    if not token:
        raise SystemExit("HCLOUD_TOKEN is missing in .env")
    request = urllib.request.Request(
        f"https://api.hetzner.cloud/v1/{path}",
        headers={"Authorization": f"Bearer {token[1].strip()}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def infrastructure():
    """Server types, location and volume size, read from the playbook's settings so they can't diverge."""
    settings = yaml.safe_load(SETTINGS.read_text())
    return {
        "servers": [node["server_type"] for node in settings["cluster_nodes"]],
        "location": settings["cluster_location"],
        "volume_gb": settings["state_volume_size"],
    }
