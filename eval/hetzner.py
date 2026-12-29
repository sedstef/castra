"""Shared by benchmark.py and cost.py: read-only access to the Hetzner Cloud API."""

import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
INFRASTRUCTURE = ROOT / "ansible" / "infrastructure" / "hcluster.yml"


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
    """Server types, location and volume size, read from the playbook so they can't diverge."""
    text = INFRASTRUCTURE.read_text()
    servers = re.findall(r"^\s*server_type:\s*(\w+)", text, re.M)
    location = re.search(r"^\s*location:\s*(\w+)", text, re.M)
    volume = re.search(r"^\s*size:\s*(\d+)", text, re.M)
    if not (servers and location and volume):
        raise SystemExit(f"servers, location or volume size not found in {INFRASTRUCTURE}")
    return {"servers": servers, "location": location[1], "volume_gb": int(volume[1])}
