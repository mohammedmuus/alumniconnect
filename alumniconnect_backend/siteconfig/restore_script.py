"""
Puts Alumni Connect back exactly as it was when this backup was made.

Run it from the folder where you unzipped the backup:

    python restore.py C:\\sites\\alumniconnect_backend

or, on the server:

    python3 restore.py /home/USER/alumniconnect_backend

It copies the source code, the settings file (.env), the database and all
photos and files into that folder, installs the Python packages and gets
the database ready. The folder must be empty or new, so nothing that is
already there is overwritten. Then start the site as you normally do.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def step(text):
    print(f"\n{text}")


def run(python, target, *args):
    subprocess.run([python, "manage.py", *args], cwd=target, check=True)


def main():
    if len(sys.argv) != 2:
        print("Give the folder to restore into, for example: python restore.py C:\\sites\\alumniconnect_backend")
        return 1
    target = Path(sys.argv[1]).expanduser().resolve()
    if target.exists() and any(target.iterdir()):
        print(f"{target} is not empty. Choose a new or empty folder so nothing is overwritten.")
        return 1
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))

    step("Copying the source code and settings")
    shutil.copytree(HERE / "source", target)

    step("Copying photos and files")
    for folder, name in (("public", "media"), ("private", "private_media")):
        src = HERE / "files" / folder
        if src.exists():
            shutil.copytree(src, target / name, dirs_exist_ok=True)

    python = sys.executable
    step("Installing the Python packages")
    subprocess.run([python, "-m", "pip", "install", "-r", str(target / "requirements.txt")], check=True)

    copy = HERE / "database" / "alumniconnect.sqlite3"
    if manifest.get("database") == "sqlite" and copy.exists():
        step("Putting back the database file")
        shutil.copy2(copy, target / "db.sqlite3")
        run(python, target, "migrate", "--noinput")
    else:
        step("Creating the tables and loading every record")
        run(python, target, "migrate", "--noinput")
        run(python, target, "loaddata", str(HERE / "database" / "data.json"))

    step("Preparing the site files")
    run(python, target, "collectstatic", "--noinput")
    run(python, target, "check")
    print(f"\nDone. Alumni Connect is restored in {target} as it was on {manifest.get('made', 'the backup date')}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
