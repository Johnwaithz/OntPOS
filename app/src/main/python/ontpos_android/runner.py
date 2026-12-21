"""
Entry points called from the Android app (via Chaquopy) to run ONTPoS
as an on-device server.

    start(...)         prepare the database/static files and start the web server
    make_backup(dir, path)  write a .zip containing the database and uploaded media
    stage_restore(dir, p)   validate a backup .zip; it is applied on next start
"""
import os
import shutil
import sqlite3
import threading
import time
import zipfile
from pathlib import Path

_server = None
_thread = None


def _log(msg):
    print("[ontpos] " + msg, flush=True)


# ---------------------------------------------------------------------------
# restore (applied before Django touches the database)
# ---------------------------------------------------------------------------

def _apply_pending_restore(data):
    pending = data / "restore.zip"
    if not pending.exists():
        return
    _log("applying staged restore")
    try:
        with zipfile.ZipFile(pending) as z:
            tmp = data / "restore_tmp"
            shutil.rmtree(tmp, ignore_errors=True)
            z.extractall(tmp)
        new_db = tmp / "db.sqlite3"
        if new_db.exists():
            for suffix in ("", "-wal", "-shm"):
                try:
                    (data / ("db.sqlite3" + suffix)).unlink()
                except FileNotFoundError:
                    pass
            shutil.move(str(new_db), str(data / "db.sqlite3"))
            if (tmp / "media").is_dir():
                shutil.rmtree(data / "media", ignore_errors=True)
                shutil.move(str(tmp / "media"), str(data / "media"))
        shutil.rmtree(tmp, ignore_errors=True)
    finally:
        pending.unlink()


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------

def _collectstatic_if_needed(data, version_code):
    from django.core.management import call_command
    marker = data / "static_version.txt"
    current = str(version_code)
    if marker.exists() and marker.read_text().strip() == current and (data / "staticfiles").is_dir():
        return
    _log("collecting static files (first run / after update) ...")
    call_command("collectstatic", "--noinput", "--clear", verbosity=0)
    marker.write_text(current)


def _selfcheck():
    """Fail early with a readable message if packaged templates are not on disk."""
    from django.template import TemplateDoesNotExist
    from django.template.loader import get_template
    for name in ("base.html", "admin/base_site.html"):
        try:
            get_template(name)
        except TemplateDoesNotExist as exc:
            raise RuntimeError(
                "Template '%s' was not found inside the app package (%s). "
                "Check the extractPackages list in app/build.gradle." % (name, exc))


def start(data_dir, host, port, version_code, brand_name, brand_primary, brand_accent):
    """Prepare data and start serving. Returns once the socket is listening."""
    global _server, _thread
    if _server is not None:
        return "already running"

    data = Path(data_dir)
    data.mkdir(parents=True, exist_ok=True)
    (data / "media").mkdir(exist_ok=True)

    os.environ["ONTPOS_DATA_DIR"] = str(data)
    os.environ["ONTPOS_BRAND_NAME"] = brand_name
    os.environ["ONTPOS_BRAND_PRIMARY"] = brand_primary
    os.environ["ONTPOS_BRAND_ACCENT"] = brand_accent
    os.environ["DJANGO_SETTINGS_MODULE"] = "ontpos_android.android_settings"

    _apply_pending_restore(data)

    import django
    django.setup()
    _selfcheck()

    from django.core.management import call_command
    _log("applying database migrations ...")
    call_command("migrate", "--noinput", verbosity=0)
    _collectstatic_if_needed(data, version_code)

    from django.core.wsgi import get_wsgi_application
    from waitress import create_server

    application = get_wsgi_application()
    _server = create_server(application, host=host, port=int(port), threads=8,
                            ident="ONTPoS", connection_limit=200, cleanup_interval=30)
    _thread = threading.Thread(target=_server.run, name="waitress", daemon=True)
    _thread.start()
    _log("server listening on %s:%s" % (host, port))
    return "started"


# ---------------------------------------------------------------------------
# backup / restore
# ---------------------------------------------------------------------------

def make_backup(data_dir, zip_path):
    """Consistent snapshot of the database + media into zip_path."""
    data = Path(data_dir)
    snapshot = data / "backup_snapshot.sqlite3"
    if snapshot.exists():
        snapshot.unlink()
    src = sqlite3.connect(str(data / "db.sqlite3"))
    dst = sqlite3.connect(str(snapshot))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snapshot, "db.sqlite3")
            media = data / "media"
            for p in media.rglob("*"):
                if p.is_file():
                    z.write(p, "media/" + p.relative_to(media).as_posix())
            z.writestr("backup_info.txt", "ONTPoS backup created %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    finally:
        snapshot.unlink()
    return str(zip_path)


def stage_restore(data_dir, zip_path):
    """Validate a backup zip and stage it; it is applied the next time the app starts."""
    data = Path(data_dir)
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
            if "db.sqlite3" not in names:
                raise ValueError("This file is not an ONTPoS backup (db.sqlite3 missing).")
            with z.open("db.sqlite3") as f:
                if f.read(16) != b"SQLite format 3\x00":
                    raise ValueError("The database inside the backup is not valid.")
            for n in names:
                if n.startswith("/") or ".." in Path(n).parts:
                    raise ValueError("Backup contains unsafe file paths.")
    except zipfile.BadZipFile:
        raise ValueError("This file is not a valid backup (.zip).")
    shutil.copyfile(zip_path, data / "restore.zip")
    return "staged"
