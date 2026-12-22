"""Atomically import Route 1 pilot captures and follow-up files into local PostgreSQL."""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "db"
PSQL = ["docker", "compose", "-f", str(ROOT / "compose.yaml"), "exec", "-T",
        "db", "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "transitpulse"]


def records(path):
    with path.open() as file:
        if path.suffix == ".jsonl":
            for line in file:
                yield json.loads(line)
        elif path.name.endswith(("-followup.json", "-arrival-checks.json")):
            data = json.load(file)
            for row in data if isinstance(data, list) else [data]:
                yield dict(row, kind="arrival" if row.get("source_arrived_at") else "followup")
        else:
            raise ValueError(f"Unsupported pilot evidence file: {path}")


def replay(paths):
    sql = io.StringIO()
    sql.write("""BEGIN;
SELECT pg_advisory_xact_lock(740122);
CREATE SCHEMA IF NOT EXISTS transitpulse;
SET LOCAL search_path = transitpulse, pg_catalog;
CREATE TABLE IF NOT EXISTS migrations (version integer PRIMARY KEY);
""")
    for migration in sorted(DB.glob("[0-9][0-9][0-9]_*.sql")):
        version = int(migration.name[:3])
        sql.write(f"SELECT NOT EXISTS (SELECT FROM migrations WHERE version = {version}) AS migrate\n")
        sql.write("\\gset\n\\if :migrate\n")
        sql.write(migration.read_text())
        sql.write(f"INSERT INTO migrations VALUES ({version});\n\\endif\n")
    sql.write("CREATE TEMP TABLE incoming (LIKE evidence INCLUDING DEFAULTS) ON COMMIT DROP;\n")
    sql.write("\\copy incoming FROM STDIN WITH (FORMAT csv)\n")
    writer = csv.writer(sql, lineterminator="\n")
    for path in paths:
        for number, row in enumerate(records(path), start=1):
            writer.writerow([path.name, number, json.dumps(row, separators=(",", ":"))])
    sql.write("\\.\n")
    sql.write((DB / "import_pilot.sql").read_text())
    sql.write("SELECT status, count(*) FROM latest_evaluations GROUP BY status ORDER BY status;\nCOMMIT;\n")
    subprocess.run(PSQL, input=sql.getvalue(), text=True, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    replay(parser.parse_args().files)
