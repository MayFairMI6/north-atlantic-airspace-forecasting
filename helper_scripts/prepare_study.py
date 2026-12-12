"""PROCEDURAL. Assemble a runnable checkout of the study with the sources on main."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REVISION = "87be8b6a44014586708a9d5049a1df654a02bda9"


def prepare(destination):
    destination = destination.resolve()
    if destination.exists() or ROOT == destination or ROOT in destination.parents:
        raise SystemExit("Choose a new directory outside this checkout.")
    paths = json.loads((ROOT / "helper_scripts/source_paths.json").read_text())
    for source, target in paths.items():
        if not (ROOT / source).is_file() or Path(target).is_absolute() or ".." in Path(target).parts:
            raise SystemExit(f"Invalid source mapping: {source}")
    git = ["git", "-C", str(ROOT)]
    present = subprocess.run([*git, "cat-file", "-e", REVISION + "^{commit}"], stderr=subprocess.DEVNULL)
    if present.returncode:
        subprocess.run([*git, "fetch", "origin", REVISION], check=True)
    subprocess.run([*git, "worktree", "add", "--quiet", "--detach", str(destination), REVISION], check=True)
    changed = []
    for source, target in paths.items():
        local, runnable = ROOT / source, destination / target
        if not runnable.exists() or local.read_bytes() != runnable.read_bytes():
            shutil.copyfile(local, runnable)
            changed.append(source)
    print(f"Runnable study: {destination}")
    print(f"Verified base: {REVISION}. Local source overrides: {len(changed)}")
    for source in changed:
        print(source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New sibling directory for code, data and protocols")
    prepare(parser.parse_args().destination)
