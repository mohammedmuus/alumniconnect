import csv
import io
import json
import sqlite3
import tempfile
import threading
import zipfile
from datetime import timedelta
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.db import close_old_connections, connection
from django.utils import timezone

from .models import Backup

# Tables that hold sign in secrets or short-lived records. They stay in the
# database copy but get no spreadsheet.
SKIP_EXPORT = {"sessions.session", "api.appsession", "api.downloadticket", "audit.staffsession", "auth.permission", "contenttypes.contenttype"}
SECRET_FIELDS = {"password", "refresh_hash", "previous_hash", "pulse_hash", "token", "secret", "code_hash"}
# One backup is made at a time.
_lock = threading.Lock()


def root():
    path = Path(settings.BACKUP_ROOT)
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_of(backup):
    """The zip on disk. The name comes from the database, never from a request."""
    return root() / backup.file_name if backup.file_name else None


def busy():
    """A backup still being made, unless it stalled for more than two hours."""
    stale = timezone.now() - timedelta(hours=2)
    Backup.objects.filter(state="making", created_at__lt=stale).update(state="failed", error="It stopped before it finished.", finished_at=timezone.now())
    return Backup.objects.filter(state="making").exists()


def start(user):
    """Records a new backup and makes it in the background, so the page answers at once."""
    backup = Backup.objects.create(made_by=user)
    threading.Thread(target=_run, args=(backup.pk,), daemon=True, name="alumniconnect-backup").start()
    return backup


def _run(pk):
    close_old_connections()
    try:
        with _lock:
            make(Backup.objects.get(pk=pk))
    finally:
        close_old_connections()


def make(backup):
    stamp = timezone.localtime(backup.created_at).strftime("%Y-%m-%d-%H%M")
    name = f"alumniconnect-backup-{stamp}-{str(backup.pk)[:8]}.zip"
    target = root() / name
    partial = target.with_suffix(".part")
    counts = {"records": 0, "files": 0, "tables": 0}
    try:
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            _database(archive, counts)
            _files(archive, counts)
            _source(archive, counts)
            _exports(archive, counts)
            archive.write(Path(__file__).with_name("restore_script.py"), "restore.py")
            archive.writestr("manifest.json", json.dumps({
                "made": timezone.localtime(backup.created_at).strftime("%d %B %Y %H:%M"),
                "database": "sqlite" if connection.vendor == "sqlite" else connection.vendor,
                "records": counts["records"], "files": counts["files"],
            }, indent=1))
            archive.writestr("READ ME.txt", _readme(backup, counts))
        partial.replace(target)
        backup.state, backup.file_name, backup.size = "ready", name, target.stat().st_size
        backup.summary = f"{counts['records']} records, {counts['tables']} spreadsheets and {counts['files']} files"
    except Exception as error:  # noqa: BLE001 - any failure is shown on the backups page
        partial.unlink(missing_ok=True)
        backup.state, backup.error = "failed", str(error)[:300]
    backup.finished_at = timezone.now()
    backup.save()
    if backup.state == "ready":
        prune()


def prune():
    """Keeps the newest backups only."""
    keep = getattr(settings, "BACKUPS_KEPT", 5)
    for old in Backup.objects.filter(state="ready")[keep:]:
        remove(old)


def remove(backup):
    path = path_of(backup)
    if path and path.exists():
        path.unlink()
    backup.delete()


# ─────────────────────────────────────────────────────────────
# WHAT GOES IN THE ZIP
# database/   a copy of the database file and the same data as JSON
# files/      public photos and private member files, in their folders
# exports/    one spreadsheet per table, grouped by section
# ─────────────────────────────────────────────────────────────
def _database(archive, counts):
    if connection.vendor == "sqlite":
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "alumniconnect.sqlite3"
            source = sqlite3.connect(settings.DATABASES["default"]["NAME"])
            dest = sqlite3.connect(copy)
            with dest:
                source.backup(dest)
            source.close()
            dest.close()
            archive.write(copy, "database/alumniconnect.sqlite3")
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "data.json"
        call_command("dumpdata", "--natural-foreign", "--natural-primary", "--indent", "1", "--output", str(dump),
                     "--exclude", "contenttypes", "--exclude", "auth.permission", "--exclude", "sessions",
                     "--exclude", "audit.staffsession", "--exclude", "api.appsession", "--exclude", "siteconfig.backup")
        archive.write(dump, "database/data.json")


# Folders that are rebuilt, hold data copied elsewhere in the zip, or hold other backups.
SKIP_DIRS = {"media", "private_media", "backups", "staticfiles", "venv", ".venv", "env", "node_modules", "__pycache__", ".git", ".idea",
             ".vscode", "qa_tests", "logs"}


def _source(archive, counts):
    """The website's code and its .env settings, so the site can be rebuilt on a new server."""
    base = Path(settings.BASE_DIR)
    media = {Path(settings.MEDIA_ROOT).resolve(), Path(settings.PRIVATE_MEDIA_ROOT).resolve(), Path(settings.BACKUP_ROOT).resolve()}
    for path in sorted(base.rglob("*")):
        rel = path.relative_to(base)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]) or (path.is_dir() and rel.name in SKIP_DIRS):
            continue
        if not path.is_file() or path.is_symlink() or path.resolve().parent in media:
            continue
        if path.suffix in (".pyc", ".log") or path.name.startswith("db.sqlite3") or path.name.startswith("file:"):
            continue
        archive.write(path, f"source/{rel.as_posix()}")
        counts["source"] = counts.get("source", 0) + 1


def _files(archive, counts):
    for folder, base in (("files/public", Path(settings.MEDIA_ROOT)), ("files/private", Path(settings.PRIVATE_MEDIA_ROOT))):
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and not path.is_symlink():
                archive.write(path, f"{folder}/{path.relative_to(base).as_posix()}")
                counts["files"] += 1


SECTIONS = {
    "accounts": "people", "profiles": "people", "network": "people",
    "events": "events", "eventdesk": "events",
    "jobs": "careers", "hiring": "careers", "mentoring": "careers", "mentorship": "careers", "scheduling": "careers", "assessments": "careers",
    "giving": "giving", "feed": "posts", "messaging": "messages", "notifications": "notifications",
    "content": "site", "siteconfig": "site", "website": "site", "emails": "site", "audit": "audit", "api": "app",
}


def _exports(archive, counts):
    for model in apps.get_models():
        label = model._meta.label_lower
        app = model._meta.app_label
        if label in SKIP_EXPORT or app not in SECTIONS or model is Backup:
            continue
        fields = [f for f in model._meta.concrete_fields if f.name not in SECRET_FIELDS]
        rows = model._default_manager.all().order_by("pk")
        if not rows.exists():
            continue
        text = io.StringIO()
        writer = csv.writer(text)
        writer.writerow([str(f.verbose_name) for f in fields])
        for obj in rows.iterator(chunk_size=2000):
            writer.writerow([_cell(getattr(obj, f.attname)) for f in fields])
            counts["records"] += 1
        # A byte order mark lets Excel open Swahili names correctly.
        archive.writestr(f"exports/{SECTIONS[app]}/{app}-{model._meta.model_name}.csv", "﻿" + text.getvalue())
        counts["tables"] += 1
    _members(archive)


def _cell(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    text = str(value)
    # Cells that start like a formula are written as text.
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def _members(archive):
    """One plain list of members, the sheet people open first."""
    Profile = apps.get_model("profiles", "Profile")
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["Member ID", "First name", "Last name", "Email", "Phone", "Form 4 school", "Form 4 year", "Form 6 school", "Form 6 year",
                     "Workplace", "City", "Country", "Joined"])
    rows = Profile.objects.select_related("user", "olevel_school", "alevel_school").order_by("member_id")
    for p in rows.iterator(chunk_size=2000):
        u = p.user
        writer.writerow([_cell(v) for v in (p.member_id, u.first_name, u.last_name, u.email, getattr(u, "phone", ""), p.olevel_school, p.olevel_year,
                                            p.alevel_school, p.alevel_year, p.workplace, p.city, p.country, timezone.localtime(p.created_at).date())])
    archive.writestr("exports/members.csv", "﻿" + text.getvalue())


def _readme(backup, counts):
    when = timezone.localtime(backup.created_at).strftime("%d %B %Y at %H:%M")
    return (
        f"Alumni Connect backup made on {when} by {backup.made_by or 'a superuser'}.\n\n"
        "TO RESTORE EVERYTHING: unzip this file, open a terminal in the unzipped folder and run\n"
        "    python restore.py <new empty folder>\n"
        "It puts back the code, settings, database and every file, installs the packages and prepares the site.\n\n"
        "source/                         The website code with its .env settings file (holds passwords: keep this zip safe).\n"
        "database/alumniconnect.sqlite3  A copy of the database file, when the site runs on SQLite.\n"
        "database/data.json              Every record, for any database: python manage.py loaddata data.json\n"
        "files/public/                   Profile photos, covers, event and news images. Copy into media/.\n"
        "files/private/                  Post attachments, messages, CVs and voice notes. Copy into private_media/.\n"
        "exports/                        One spreadsheet per table, grouped by section. exports/members.csv lists every member.\n\n"
        f"{counts['records']} records in {counts['tables']} spreadsheets and {counts['files']} files.\n"
        "Passwords and sign in tokens are not in the spreadsheets.\n"
        "This file holds personal data. Keep it somewhere safe and delete old copies you no longer need.\n"
    )
