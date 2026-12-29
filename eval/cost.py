#!/usr/bin/env python3
"""Compares the cost of on-demand sessions with running the cluster all the time.

    python3 eval/cost.py                 # current prices from the Hetzner API
    python3 eval/cost.py --day 6x12      # own scenario: 6 hours, 12 days a month
    python3 eval/cost.py --prices FILE   # calculate again with saved prices

Model: Hetzner bills every started hour of a server, from its creation to its
deletion. A session of n hours includes setup and teardown, so these cost
nothing extra as long as they fit into the first hour (see benchmark.py).

    session   = started hours x (servers + public IPv4s of the workers)
    month     = days x session + reserved IPv4 + volume
    always on = monthly price caps of the same resources

The prices are saved to eval/results/prices-<date>.json.
"""

import argparse
import json
import math
from datetime import date
from pathlib import Path

import hetzner


def load_prices(file):
    if file:
        return json.loads(file.read_text())
    infrastructure = hetzner.infrastructure()
    pricing = hetzner.get("pricing")["pricing"]
    location = infrastructure["location"]

    def local(entry):
        return next(p for p in entry["prices"] if p["location"] == location)

    types = {t["name"]: t for t in pricing["server_types"]}
    ipv4 = next(p for p in pricing["primary_ips"] if p["type"] == "ipv4")

    def select(price):
        return {key: price[key] for key in ("price_hourly", "price_monthly")}

    prices = {
        "date": date.today().isoformat(),
        "currency": pricing["currency"],
        "vat_rate": pricing["vat_rate"],
        **infrastructure,
        "server_prices": {name: select(local(types[name])) for name in infrastructure["servers"]},
        "ipv4_price": select(local(ipv4)),
        "volume_price_per_gb_month": pricing["volume"]["price_per_gb_month"],
    }
    hetzner.RESULTS.mkdir(parents=True, exist_ok=True)
    target = hetzner.RESULTS / f"prices-{prices['date']}.json"
    target.write_text(json.dumps(prices, indent=2) + "\n")
    return prices


def costs(prices, vat):
    """The three amounts everything else is calculated from."""
    def amount(price):
        return float(price[vat])

    types = [prices["server_prices"][name] for name in prices["servers"]]
    ipv4 = prices["ipv4_price"]
    # the control plane uses the reserved IPv4, every other server gets its own
    worker_ips = len(types) - 1
    kept = amount(ipv4["price_monthly"]) + prices["volume_gb"] * amount(prices["volume_price_per_gb_month"])
    return {
        "hour": sum(amount(t["price_hourly"]) for t in types) + worker_ips * amount(ipv4["price_hourly"]),
        "cap": sum(amount(t["price_monthly"]) for t in types) + worker_ips * amount(ipv4["price_monthly"]),
        "kept": kept,
    }


def session(cost, hours):
    """One session; the price cap only matters for sessions of several weeks."""
    return min(math.ceil(hours) * cost["hour"], cost["cap"])


def scenario(text):
    try:
        hours, days = text.lower().split("x")
        hours, days = float(hours), int(days)
    except ValueError:
        raise argparse.ArgumentTypeError("expected HOURSxDAYS, e.g. 8x20") from None
    if not (0 < hours <= 24 and 0 < days <= 31):
        raise argparse.ArgumentTypeError("hours must be 1-24, days 1-31")
    return hours, days


def report(prices, vat, scenarios):
    cost = costs(prices, vat)
    always_on = cost["cap"] + cost["kept"]
    currency = prices["currency"]
    tax = f"incl. {float(prices['vat_rate']):g} % VAT" if vat == "gross" else "excl. VAT"
    lines = [
        f"Prices of {prices['date']} in {currency}, {tax}; "
        f"{', '.join(prices['servers'])} in {prices['location']}, {prices['volume_gb']} GB volume",
        "",
        "| Basis | Cost |",
        "|---|---:|",
        f"| cluster, per started hour (= shortest session) | {cost['hour']:.4f} |",
        f"| reserved IPv4 + volume, per month (always kept) | {cost['kept']:.2f} |",
        f"| always on, per month | {always_on:.2f} |",
        f"| always on, per day (month / 30) | {always_on / 30:.2f} |",
        "",
        "| Session x days per month | Per session | Per CI day incl. IPv4 + volume | Per month | Saved vs. always on |",
        "|---|---:|---:|---:|---:|",
    ]
    for hours, days in scenarios:
        one = session(cost, hours)
        month = days * one + cost["kept"]
        lines.append(f"| {hours:g} h x {days} | {one:.2f} | {month / days:.2f} | {month:.2f} "
                     f"| {always_on - month:.2f} ({1 - month / always_on:.0%}) |")
    lines += ["", f"Break-even: {cost['cap'] / cost['hour']:.0f} billed hours per month, "
                  "from there on always on is cheaper."]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Cost of on-demand sessions compared with always on.")
    parser.add_argument("--day", type=scenario, action="append", metavar="HOURSxDAYS",
                        help="scenario, can be repeated (default: 1x20, 4x8, 8x20)")
    parser.add_argument("--net", action="store_true", help="prices without VAT")
    parser.add_argument("--prices", type=Path, help="saved prices instead of the current ones")
    arguments = parser.parse_args()
    print(report(load_prices(arguments.prices), "net" if arguments.net else "gross",
                 arguments.day or [(1, 20), (4, 8), (8, 20)]))


if __name__ == "__main__":
    main()
