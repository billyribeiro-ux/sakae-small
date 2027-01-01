"""Verify local tokenizer inputs against the same pins as the CUDA runtime."""
from base6 import *
import importlib.metadata


def pins(folder):
    versions=dict(s.split('==') for s in (ROOT/'toolchains/v4/macos-py313.lock').read_text().splitlines())
    require(all(importlib.metadata.version(k)==v for k,v in versions.items()),'dependency drift')
    info=read(ROOT/'reports/v4_gpu_cache.json')[0]
    require(info['repo']=='Qwen/Qwen3.5-9B' and info['snapshot']=='c202236235762e1c871ad0ccb60c8ee5ba337b9a','base')
    for name,(n,h) in info['files'].items():
        require(Path(name).name==name,'asset name')
        if name.endswith('.safetensors'):continue
        path=folder/name
        require(path.stat().st_size==n and filehash(path)==h,name)
    return info


