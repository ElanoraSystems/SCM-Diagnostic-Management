"""Prove a backup is usable: check its checksum, then restore it into a throwaway database and count rows
in the audit log (the tested restore the spec requires, 11.3). Never touches the live database."""

import hashlib
import subprocess
import uuid
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from .backup_db import pg_env


class Command(BaseCommand):
    help = "Verify FILE against its .sha256 and restore it into a temporary database."

    def add_arguments(self, parser):
        parser.add_argument("file")

    def handle(self, *args, file, **opts):
        f = Path(file)
        side = Path(f"{f}.sha256")
        if not f.exists() or not side.exists():
            raise CommandError("Backup file or its .sha256 is missing")
        if hashlib.sha256(f.read_bytes()).hexdigest() != side.read_text().split()[0]:
            raise CommandError("Checksum mismatch: the backup is corrupt or was altered")
        env, conn, _ = pg_env()
        tmp = f"restore_check_{uuid.uuid4().hex[:8]}"

        def run(cmd, **kw):
            return subprocess.run(cmd, check=True, env=env, capture_output=True, **kw)

        try:
            run(["createdb", *conn, tmp])
            run(["pg_restore", "--no-owner", "-d", tmp, *conn, str(f)])
            count = run(["psql", *conn, "-d", tmp, "-tAc", "select count(*) from core_auditlog"]).stdout.decode().strip()
        except FileNotFoundError as e:
            raise CommandError(f"{e.filename} is not installed")
        except subprocess.CalledProcessError as e:
            raise CommandError(e.stderr.decode())
        finally:
            subprocess.run(["dropdb", "--if-exists", *conn, tmp], env=env, capture_output=True)
        self.stdout.write(self.style.SUCCESS(f"Restore verified: checksum ok, {count} audit log rows restored"))
