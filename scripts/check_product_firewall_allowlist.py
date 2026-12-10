"""Check Azure Container Apps outbound IP coverage without changing firewall rules."""

import ipaddress
import json
import subprocess
import sys
from pathlib import Path


def coverage(outbound, rules):
    expected = {int(ipaddress.IPv4Address(value)) for value in outbound}
    if not expected:
        raise ValueError("Outbound IP set is empty")
    covered = set()
    for start, end in rules:
        lo, hi = int(ipaddress.IPv4Address(start)), int(ipaddress.IPv4Address(end))
        if hi < lo or hi - lo + 1 > max(len(expected), 1):
            raise ValueError("Firewall range is invalid or broader than the outbound IP set")
        covered.update(range(lo, hi + 1))
    return expected - covered, covered - expected


def azure(*args):
    result = subprocess.run(["az", *args, "--only-show-errors", "-o", "json"],
                            check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def main():
    ledger = json.loads((Path(__file__).resolve().parents[1] / "docs/production-firewall-allowlist.json").read_text())
    outbound = azure("containerapp", "show", "-g", "rg-azure-experiment", "-n", "nl2data-product",
                     "--query", "properties.outboundIpAddresses")
    current = azure("postgres", "flexible-server", "firewall-rule", "list", "-g", "rg-azure-experiment",
                    "--server-name", "azure-experiment-pg-ea")
    by_name = {item["name"]: item for item in current}
    approved = {item["name"] for item in ledger["new_rules"]}
    missing_rules = approved - by_name.keys()
    unexpected_rules = {name for name in by_name if name.startswith("nl2data-aca-20261210-")} - approved
    changed_rules = sum(1 for rule in ledger["new_rules"] if rule["name"] in by_name and
                        (by_name[rule["name"]]["startIpAddress"], by_name[rule["name"]]["endIpAddress"])
                        != (rule["start"], rule["end"]))
    ranges = [(by_name[name]["startIpAddress"], by_name[name]["endIpAddress"])
              for name in approved & by_name.keys()]
    missing_ips, extra_ips = coverage(outbound, ranges)
    broad_present = any(item["startIpAddress"] == item["endIpAddress"] == "0.0.0.0" for item in current)
    print(f"Outbound IPs: {len(set(outbound))}; missing IPs: {len(missing_ips)}; "
          f"extra IPs: {len(extra_ips)}; missing rules: {len(missing_rules)}; "
          f"changed rules: {changed_rules}; unexpected trial rules: {len(unexpected_rules)}; "
          f"temporary broad rule present: {broad_present}")
    return int(bool(missing_ips or extra_ips or missing_rules or changed_rules or unexpected_rules or broad_present))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(f"Allowlist check failed: {type(error).__name__}", file=sys.stderr)
        sys.exit(2)
