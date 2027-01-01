"""Reconstruct exact accepted repairs from the immutable, train-only replay."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "data/sakae_mini_v4_rust_repair_replay"
LOCK = "88e0fc5d4ab9bdfd83e4cba2cbe4ac2554c48853c5f65c0f53c120e6c2ae5357"
BASE_ROWS = 5143
FAMILIES = 22
# Full-file inputs for these ten source modules also occur in a DPO review.
# Practice diagnosing the local scope from a contiguous excerpt instead.
FOCUSED = {
    'repair_4da84dbf1a00b833',
    'repair_5797e3b5f30376f9',
    'repair_72d3b1b25a278ec0',
    'repair_73f2f9459b7957a8',
    'repair_876d61059c370cae',
    'repair_a9c64ba6a1a1a5bd',
    'repair_b77de1c66bddad8d',
    'repair_c13a8376efabc546',
    'repair_d44d1375bb66abd6',
    'repair_dc68ecbfade7e26c'
}
OBSERVED = {"E0308","E0382","E0433","E0596","E0599","E0609","E0614","E0624"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError("Rust repair evidence: " + reason)


def parent_bytes(train):
    """Retain provenance when replaying against the extended release."""
    data = b"".join(train.splitlines(keepends=True)[:BASE_ROWS])
    require(digest(data) == "a16b29a70f99c3e7c2def7658147d8dc8b0550300ce705a4994b03120b986335", "wrong parent")
    return data


def anchored(case, restored, second):
    # Repeated stand-alone edits such as deleting .await have no receiver.
    # Keep the relevant binding/consumer with the second occurrence so the
    # model can distinguish the operation from calls in other contexts.
    scope = {"permit_sync": (3,1), "unexpected_option": (1,1),
             "response_body": (3,1), "http_status": (2,0),
             "request_ownership": (1,0), "result_binding": (1,1)}
    if not second or case["kind"] not in scope:
        return case["patch"]
    before, after = scope[case["kind"]]
    at = case["line"] - 1
    def context(src):
        return "\n".join(src.splitlines()[at-before:at+after+1])
    return dict(search=context(case["defective"]),replace=context(restored))


def restore(source, patch):
    require(set(patch) == {"search","replace"} and all(type(v) is str and v for v in patch.values())
            and source.count(patch["search"]) == 1, "ambiguous patch")
    return source.replace(patch["search"],patch["replace"],1)


def build(parent, directory=REPLAY):
    receipt = (directory/"receipt.json").read_bytes()
    require(digest(receipt)==LOCK, "staging receipt")
    stamp = json.loads(receipt)
    require(parent == parent_bytes(parent) and stamp["source_sha256"]==digest(parent)
            and stamp["held_out"] is False and stamp["active"] is False, "lineage")
    blobs = {name:(directory/name).read_bytes() for name in stamp["sha256"]}
    require({name:digest(blob) for name,blob in blobs.items()}==stamp["sha256"], "input bytes")
    proof = json.loads(blobs["cargo.json"])
    cases = list(map(json.loads,blobs["cases.jsonl"].splitlines()))
    candidates = list(map(json.loads,blobs["candidate_patches.jsonl"].splitlines()))
    require(proof["corpus_sha256"]==digest(parent) and proof["replay_sha256"]==digest(blobs["cases.jsonl"])
            and set(proof["results"])=={c["id"] for c in cases}
            and len({c["source"] for c in cases})==len(proof["results"])==len(cases)==44, "case coverage")
    originals = {r["id"]:r for r in map(json.loads,parent.splitlines())}
    frequencies, rows, codes, links, anchors = Counter(), [], set(), {}, []
    for case,row in zip(cases,candidates,strict=True):
        uid,kind = case["id"],case["kind"]
        check = proof["results"][uid]
        err = check["diagnostics"][0]
        source = case["defective"]
        good = restore(source,case["patch"])
        original = originals[case["source"]]["messages"][-1]["content"]
        require(good in re.findall(r"```rust\s+([\s\S]*?)```",original)
                and digest(good.encode())==case["corrected_sha256"] and "/v4rl/" not in good, "source "+uid)
        changed = [i for i,(a,b) in enumerate(zip(source.splitlines(),good.splitlines(),strict=True),1) if a!=b]
        require(changed==[case["line"]] and case["before"]=="cargo_test_failed"
                and case["after"]=="cargo_test_ok" and check["passed_after"]>0
                and f"error[{err['code']}] L{err['line']}:{err['column']}" in case["diagnostic"], "Cargo "+uid)
        request,answer = row["messages"]
        require(uid==row["id"] and uid not in originals and kind==row["topic"]
                and (request["role"],answer["role"])==("user","assistant")
                and request["content"].endswith(case["diagnostic"]+"\n```rust\n"+source+"\n```")
                and json.loads(answer["content"])==case["patch"], "candidate "+uid)
        patch = anchored(case,good,frequencies[kind]==1)
        require(restore(source,patch)==good,"changed repair "+uid)
        if patch!=case["patch"]:
            anchors.append(uid)
            answer["content"]=json.dumps(patch,ensure_ascii=False)
        if uid in FOCUSED:
            lines=source.splitlines()
            start=max(0,min(case["line"],err["line"])-13)
            stop=min(len(lines),max(case["line"],err["line"])+10)
            excerpt="\n".join(lines[start:stop])
            require(excerpt.count(patch["search"])==1 and start<err["line"]<=stop, "missing scope "+uid)
            request["content"]=request["content"].split("\n```rust\n",1)[0]+(
                f"\nExcerpt of src/lib.rs, lines {start+1} through {stop}. Keep the rest of the file intact.\n"
                "```rust\n"+excerpt+"\n```")
        links[uid]=case["source"]
        rows.append(row)
        codes.add(err["code"])
        frequencies[kind]+=1
    require(set(frequencies.values())=={2} and len(frequencies)==FAMILIES
            and OBSERVED<=codes==set(stamp["exercised_codes"]) and len(anchors)==6, "family or diagnostic coverage")
    return rows, dict(receipt=LOCK, parent=digest(parent), count=len(rows), codes=sorted(codes),
                      source_by_id=links, context_expanded=anchors, focused=sorted(FOCUSED), families=dict(frequencies))
