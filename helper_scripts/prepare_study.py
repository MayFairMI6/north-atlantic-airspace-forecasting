"""PROCEDURAL. Assemble an editable study checkout from the bundled submission."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def prepare(destination, *, archived=False):
    destination = destination.resolve()
    if destination.exists() or destination.is_relative_to(ROOT):
        raise SystemExit("Choose a new directory outside the submission folder.")
    paths = json.loads((ROOT / "helper_scripts/source_paths.json").read_text())
    runtime = ROOT / "helper_scripts/study"
    for source, target in paths.items():
        if any(Path(p).is_absolute() or ".." in Path(p).parts for p in (source, target)):
            raise ValueError("Source map paths must stay inside the submission.")
        if not (ROOT / source).is_file() or not (runtime / target).is_file():
            raise ValueError(f"Missing study source for {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        staged = Path(temporary) / "study"
        ignore = shutil.ignore_patterns(".venv*", "__pycache__", "*.pyc", "reproduced", "local-results")
        shutil.copytree(runtime, staged, ignore=ignore)
        for source, target in (() if archived else paths.items()):
            shutil.copyfile(ROOT / source, staged / target)
        staged.rename(destination)
    print(f"Runnable study: {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archived", action="store_true", help="Use the submitted byte-for-byte sources for hash-checked reproduction")
    args = parser.parse_args()
    prepare(args.destination, archived=args.archived)
