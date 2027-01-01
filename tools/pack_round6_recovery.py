"""Save the Round 6 workspace and test a clean restore without Git or a GPU."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = "toolchains/v4/release.json"
ARCHIVE = ROOT / "exports/sakae-mini-v4-round6-recovery.zip"


def files():
    names = set(json.loads((ROOT / LOCK).read_bytes()))
    # The two compatibility replay scripts use this parser directly, even offline.
    parser = ROOT / "toolchains/v4/web/node_modules/.pnpm/acorn@8.19.2/node_modules/acorn"
    names.update(str(p.relative_to(ROOT)) for p in parser.rglob("*") if p.is_file())
    for n in (3, 4, 5, 6):
        names.update(json.loads((ROOT / f"evals/round{n}/lock.json").read_bytes())["files"])
    names.update({
        LOCK, ".gitignore", "V4_CURRENT.md", "tools/pack_round6_recovery.py",
        "data/sakae_mini_v4_current.json", "data/sakae_mini_v4_round6.json",
        "reports/round3/evidence.json", "reports/round4/evidence.json", "reports/round4/scores.json",
        "reports/round4/overlap.json", "reports/round4/selection.json",
        "tests/test_google_rigor_suite.py", "tests/test_v4_training.py",
        "reports/RUST_INTEGRATION.md", "reports/V4_HOST_SMOKE_2026-12-31.md",
        "reports/RUST_REPAIR_2026-12-31.md", "reports/host_smoke_2026-12-31.json",
        "reports/rust_repair_2026-12-31.json",
    })
    for n in (5, 6):
        names.add(f"runpod_v4_round{n}_pipeline.sh")
        names.add(f"exports/v4-round{n}-local-evidence.zip")
    # Keep the two parent corpora, evaluation helpers, controls and test fixtures.
    # Exclude model weights, SSH files, virtual environments and raw pod directories.
    for folder in ("evals", "runtime", "reports/round5", "reports/round6",
                   *("data/sakae_mini_v4_" + part for part in (
                       "apex", "ready", "round3_candidate", "round4_candidate", "round5", "round5_studies",
                       "round6", "round6_candidate"))):
        for p in (ROOT / folder).rglob("*"):
            rel = p.relative_to(ROOT)
            if any(s.startswith(".") or s in {"__pycache__", "node_modules", "target"} for s in rel.parts):
                continue
            if p.is_file() and p.suffix in {
                ".py", ".cjs", ".sh", ".ts", ".svelte", ".rs", ".md", ".html", ".json", ".jsonl", ".png"
            }:
                names.add(str(rel))
    for name in sorted(names):
        src = ROOT / name
        if not src.is_file() or src.resolve() != src or not src.is_relative_to(ROOT):
            raise ValueError(f"Invalid recovery input {name}")
        yield name, src


def verify_restore(archive, tmp):
    dest = tmp / "restored"
    with zipfile.ZipFile(archive) as z:
        if z.namelist() != [name for name, _ in files()]:
            raise ValueError("Invalid archive membership")
        z.extractall(dest)
    env = dict(os.environ, WORKSPACE=str(dest), PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1",
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    for k in ("PYTHONPATH", "DATA_DIR", "RL_PROMPTS_JSONL"):
        env.pop(k, None)
    for cmd in (["bash", "runpod_v4_round6_pipeline.sh", "--verify-only"],
                [sys.executable, "evals/round5/evidence5.py"],
                [sys.executable, "evals/round6/evidence6.py"]):
        subprocess.run(cmd, env=env, cwd=dest, check=True)


def pack():
    checksum = ARCHIVE.with_suffix(".zip.sha256")
    if ARCHIVE.exists() or checksum.exists():
        raise FileExistsError("Preserve the existing recovery archive and checksum")
    with tempfile.TemporaryDirectory(dir=ARCHIVE.parent) as folder:
        tmp = Path(folder)
        path = tmp / ARCHIVE.name
        with zipfile.ZipFile(path, "x") as z:
            for name, src in files():
                item = zipfile.ZipInfo(name)
                item.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
                item.compress_type = zipfile.ZIP_STORED if name.endswith((".zip", ".png")) else zipfile.ZIP_DEFLATED
                with src.open("rb") as source, z.open(item, "w") as out:
                    while chunk := source.read(1024 * 1024):
                        out.write(chunk)
        verify_restore(path, tmp)
        with path.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        path.chmod(0o600)
        os.link(path, ARCHIVE)
        with checksum.open("x") as f:
            print(digest, ARCHIVE.name, sep="  ", file=f)
        print(ARCHIVE, ARCHIVE.stat().st_size, digest)


if __name__ == "__main__":
    pack()
