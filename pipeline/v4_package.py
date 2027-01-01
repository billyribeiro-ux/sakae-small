"""Produce a reproducible, file-only V4 training bundle without model weights or local environments."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

from v4_preflight import ROOT, LOCK, DATA, collect
from v4_ready import OUT, manifest


def main(dest):
    subprocess.run([sys.executable,'pipeline/v4_preflight.py'],check=True,cwd=ROOT)
    files=set(collect())|{str(LOCK.relative_to(ROOT))}
    for folder in (DATA,OUT):
        prefix=folder.relative_to(ROOT)
        paths=manifest(folder)
        for name in paths:
            if name in ('sft_train.jsonl','sft_valid.jsonl','dpo_v4_train.jsonl') or (
                    name.startswith('vlm_images/') and name.endswith('.png')):
                files.add(str(prefix/name))
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        temp=Path(scratch)/'package'
        with temp.open('xb') as raw, gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0,compresslevel=5) as stream:
            with tarfile.open(fileobj=stream,mode='w|') as archive:
                for name in sorted(files):
                    source=ROOT/name
                    if source.is_symlink() or not source.is_file() or not source.resolve().is_relative_to(ROOT):
                        raise ValueError(name)
                    entry=tarfile.TarInfo('sakae-mini/'+name)
                    entry.mode=0o755 if name.endswith('.sh') else 0o644
                    entry.size=source.stat().st_size
                    with source.open('rb') as f:
                        archive.addfile(entry,f)
        temp.chmod(0o600)
        with temp.open('rb') as f:
            sha=hashlib.file_digest(f,'sha256').hexdigest()
        os.link(temp,dest)
        print(len(files),'files',dest.stat().st_size,'bytes',sha)


if __name__=='__main__':
    main(Path(sys.argv[1]))

