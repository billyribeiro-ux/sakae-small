"""Prepare the smoke-tested Linux CUDA model and kernel files before offline use."""
import argparse
import hashlib
import json
from pathlib import Path
import re

LOCK = Path(__file__).resolve().parents[1] / "reports/v4_gpu_cache.json"


def verify(hub, row, download=None):
    kind, repo, rev = row["kind"], row["repo"], row["snapshot"]
    if (kind not in ("model", "kernel") or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo)
            or not re.fullmatch("[a-f0-9]{40}", rev) or not row["files"]):
        raise ValueError("Invalid cache lock")
    directory = hub / (kind + "s--" + repo.replace("/", "--"))
    snapshot = directory / "snapshots" / rev
    expected = row["files"]
    if any(Path(name).is_absolute() or ".." in Path(name).parts for name in expected):
        raise ValueError("Invalid cache path")
    if download and not all((snapshot / name).is_file() for name in expected):
        download(repo_id=repo, repo_type=kind, revision=rev, cache_dir=str(hub),
                 allow_patterns=list(expected), token=False)
    actual = {str(path.relative_to(snapshot)) for path in snapshot.rglob("*")
              if path.is_file() and "__pycache__" not in path.parts}
    if actual != set(expected):
        raise ValueError(f"{repo} unexpected snapshot contents, missing {len(set(expected)-actual)}, extra {len(actual-set(expected))}")
    for name, (size, sha) in expected.items():
        path = snapshot / name
        # Hub 2 stores large blobs in hub/blobs, shared across repositories.
        resolved = path.resolve(strict=True)
        inside = (resolved.is_relative_to(hub.resolve() / directory.name)
                  or resolved.is_relative_to(hub.resolve() / "blobs"))
        if not inside or not resolved.is_relative_to(hub.resolve()) or path.stat().st_size != size:
            raise ValueError(f"{repo} invalid file {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                raise ValueError(f"{repo} checksum mismatch for {name}")
    if kind == "kernel":
        if not re.fullmatch(r"v\d+", row["ref"]):
            raise ValueError("Invalid kernel ref")
        ref = directory / "refs" / row["ref"]
        if download and not ref.exists():
            ref.parent.mkdir(exist_ok=True)
            with ref.open("x") as stream:
                stream.write(rev)
        if (ref.is_symlink() or not ref.is_file() or ref.read_text() != rev
                or set(ref.parent.iterdir()) != {ref}
                or set(snapshot.parent.iterdir()) != {snapshot}):
            raise ValueError(f"{repo} kernel cache drift. Use a dedicated HF_HOME")
    return len(actual)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("hub", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    download = None
    if args.fetch:
        from huggingface_hub import snapshot_download
        download = snapshot_download
    rows = json.loads(LOCK.read_text())
    count = sum(verify(args.hub, row, download) for row in rows)
    print(f"Verified {count} files in {len(rows)} pinned model and kernel snapshots")


if __name__ == "__main__":
    main()
