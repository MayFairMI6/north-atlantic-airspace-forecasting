"""PROCEDURAL. Assemble a runnable checkout of the study with the sources on main."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REVISION = "70387644e4b39052df0b3be53bac7b3d5db124d0"


def prepare(destination, *, archived=False):
    destination = destination.resolve()
    if destination.exists() or ROOT == destination or ROOT in destination.parents:
        raise SystemExit("Choose a new directory outside this checkout.")
    paths = json.loads((ROOT / "helper_scripts/source_paths.json").read_text())
    for source, target in paths.items():
        if not (ROOT / source).is_file() or Path(target).is_absolute() or ".." in Path(target).parts:
            raise SystemExit(f"Invalid source mapping: {source}")
    git = ["git", "-C", str(ROOT)]
    exists = subprocess.run([*git, "cat-file", "-e", REVISION + "^{commit}"], stderr=subprocess.DEVNULL)
    if exists.returncode:
        subprocess.run([*git, "fetch", "origin", REVISION], check=True)
    # The submission branch stores all runnable inputs and code under this tree.
    # Extract it as a standalone study so the original relative paths remain valid.
    import tarfile
    import tempfile
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "study"
        staged.mkdir()
        archive = Path(temp) / "study.tar"
        subprocess.run([*git, "archive", "--format=tar", "-o", str(archive),
                        REVISION + ":helper_scripts/study"], check=True)
        with tarfile.open(archive) as stream:
            stream.extractall(staged, filter="data")
        if not archived:
            for source, target in paths.items():
                shutil.copyfile(ROOT / source, staged / target)
        staged.rename(destination)
    print(f"Runnable study: {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New sibling directory for code, data and protocols")
    parser.add_argument("--archived", action="store_true", help="Use the original sources for hash-checked reproduction")
    args = parser.parse_args()
    prepare(args.destination, archived=args.archived)
