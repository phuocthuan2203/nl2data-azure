"""Verify Financial row counts and content hashes through a read-only psql session."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def snapshot_query(tables):
    commands = [
        "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;",
        "SET LOCAL DateStyle TO 'ISO, YMD';",
        "SET LOCAL client_encoding TO 'UTF8';",
        "SET LOCAL extra_float_digits TO 3;",
    ]
    for table in tables:
        primary_key = next(c["columns"] for c in table["constraints"] if c["constraint_code"] == "p")
        ordering = ", ".join(map(quote_identifier, primary_key))
        relation = ".".join(map(quote_identifier, (table["schema"], table["name"])))
        commands.extend([
            rf"\echo FINANCIAL_TABLE:{table['name']}",
            f"COPY (SELECT * FROM {relation} ORDER BY {ordering}) TO STDOUT WITH (FORMAT text);",
        ])
    return "\n".join([*commands, "COMMIT;", ""]).encode("utf-8")


def read_snapshot(psql_command, tables):
    counts = {table["name"]: 0 for table in tables}
    digests = {name: hashlib.sha256() for name in counts}
    markers = {f"FINANCIAL_TABLE:{name}\n".encode(): name for name in counts}
    seen = []
    command = [*psql_command, "-X", "-w", "-q", "-v", "ON_ERROR_STOP=1"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as psql:
        psql.stdin.write(snapshot_query(tables))
        psql.stdin.close()
        for line in psql.stdout:
            if line in markers:
                seen.append(markers[line])
            elif seen:
                counts[seen[-1]] += 1
                digests[seen[-1]].update(line)
        if psql.wait() != 0 or seen != list(counts):
            raise SystemExit("Could not read all Financial tables in snapshot order.")
    return {name: {"rows": counts[name], "sha256": digests[name].hexdigest()} for name in counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="+", help="psql command after --, including connection options")
    args = parser.parse_args()
    directory = Path(__file__).resolve().parent
    manifest = json.loads((directory / "snapshot-manifest.json").read_text())
    schema = json.loads((directory.parent / "schema/physical-schema.json").read_text())
    expected = manifest["tables"]
    observed = read_snapshot(args.command, schema["tables"])
    mismatches = sorted(table for table in expected.keys() | observed.keys()
                        if expected.get(table) != observed.get(table))
    if mismatches:
        raise SystemExit(f"Financial snapshot mismatch in: {', '.join(mismatches)}")
    print(f"Verified {len(observed)} Financial tables and {sum(t['rows'] for t in observed.values()):,} rows.")


if __name__ == "__main__":
    main()
