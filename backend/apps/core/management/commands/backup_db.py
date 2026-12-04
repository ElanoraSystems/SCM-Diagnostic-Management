"""Write a compressed PostgreSQL backup plus a SHA-256 sidecar. Run it from cron; keep copies off the server.
RPO 24 h (spec 15): schedule at least daily."""

import hashlib
import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def pg_env():
    db = settings.DATABASES["default"]
    env = {**os.environ, "PGPASSWORD": db.get("PASSWORD") or ""}
    args = []
    if db.get("HOST"):
        args += ["-h", db["HOST"]]
    if db.get("PORT"):
        args += ["-p", str(db["PORT"])]
    if db.get("USER"):
        args += ["-U", db["USER"]]
    return env, args, db["NAME"]


class Command(BaseCommand):
    help = "Back up the database to FILE (custom format) and write FILE.sha256."

    def add_arguments(self, parser):
        parser.add_argument("file")

    def handle(self, *args, file, **opts):
        env, conn, name = pg_env()
        out = Path(file)
        try:
            subprocess.run(["pg_dump", "-Fc", "-f", str(out), *conn, name], check=True, env=env, capture_output=True)
        except FileNotFoundError:
            raise CommandError("pg_dump is not installed")
        except subprocess.CalledProcessError as e:
            raise CommandError(e.stderr.decode())
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        Path(f"{out}.sha256").write_text(f"{digest}  {out.name}\n")
        self.stdout.write(self.style.SUCCESS(f"Backup written: {out} ({out.stat().st_size} bytes, sha256 {digest[:12]}…)"))
