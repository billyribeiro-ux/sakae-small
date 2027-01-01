"""Docker controls for RL operation coverage, separate from task-specific acceptance."""
import json
import re
import sys
from pathlib import Path

from v4_rust_fixture import SOURCE, fence
import v4_smoke_relay as wire

SOURCES = {
    'jwt12':'v2_u_rs_1_v1_surg_rs24_jwt_01_device_gate',
    'argon2_garde':'v18_rs_argon2_secrecy_auth',
    'tokio_tsrs':'v4_rust_tsrs_001',
}


def examples():
    path = wire.ROOT/'data/sakae_mini_v4_ready/sft_train.jsonl'
    picks = {row['id']:re.search(r'```rust\s+([\s\S]*?)```',row['messages'][-1]['content'])[1]
             for row in map(json.loads,path.read_text().splitlines()) if row['id'] in SOURCES.values()}
    return {kind:picks[name] for kind,name in SOURCES.items()}


def specimen(task, snippets):
    """Exercise function detection with real APIs, without claiming to solve each brief."""
    num,kind = task['id'].split('_',3)[2:]
    if kind=='axum_sem':
        return SOURCE.replace('v4r_01','v4r_'+num)
    code=snippets[kind]
    if kind=='tokio_tsrs':
        return code.replace('publish','dispatch_v4r_'+num)
    if kind=='jwt12':
        code=code.replace('use jsonwebtoken::{','use jsonwebtoken::{TokenData, ')
        code=code.replace('issue_and_verify','mint_token_v4r_'+num)
        code=code.replace('    let dec_key = DecodingKey::from_secret(key_bytes)?;\n','')
        return code.replace('    let validation = Validation',f'''    verify_token_v4r_{num}(token, key_bytes)
}}

pub fn verify_token_v4r_{num}(token:String,key_bytes:&[u8])->Result<DeviceGateClaims,jsonwebtoken::errors::Error>{{
    let dec_key = DecodingKey::from_secret(key_bytes)?;
    let validation = Validation''').replace('.map(|data| data.claims)', '.map(|data:TokenData<DeviceGateClaims>| data.claims)')
    change=f'''
#[derive(garde::Validate)]
struct Person {{ #[garde(email)] email:String }}

async fn register_v4r_{num}(secret:SecretString)->Result<String, PasswordError> {{
    let user=Person{{email:"person@example.org".into()}};
    garde::Validate::validate(&user).map_err(|_|PasswordError::HashFailed)?;
    tokio::task::spawn_blocking(move ||hash_password(&secret))
        .await.map_err(|_|PasswordError::HashFailed)?
}}

'''
    code=code.replace('#[cfg(test)]',change+'#[cfg(test)]')
    return code.replace('#[test]\n    fn hashes','#[tokio::test]\n    async fn hashes').replace(
        'let hashed = hash_password(&secret);',
        f'let hashed = register_v4r_{num}(SecretString::from(secret.expose_secret().to_string())).await;')


def controls(image):
    snippets=examples()
    results={}
    for task in json.loads(wire.contracts()).values():
        if task['track']!='rust_2024':
            continue
        unrelated='#[tokio::test] async fn unrelated(){assert_eq!(2+2,4)}'
        inert='#![forbid(unsafe_code)]\n// '+' '.join(task['required_substrings'])+'\n'+unrelated
        live=specimen(task,snippets)
        hidden=live.split('#[cfg(test)]')[0]+unrelated
        row={}
        for case,code in [('comments',inert),('unused',hidden),('called',live)]:
            verdict=wire.evaluate(image,wire.payload(task,fence(code)))
            row[case]=verdict['reason']
            if verdict['passed']!=(case=='called') or (
                    case=='unused' and verdict['reason']!='untested_rust_entrypoint'):
                raise RuntimeError((task['id'],case,row,verdict['diagnostics']))
        results[task['id']]=row
        print(task['id'],row,flush=True)
    if len(results)!=32:
        raise ValueError('Missing coverage controls')
    return results


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('Usage: v4_rust_probe.py IMAGE_DIGEST NEW_REPORT')
    from v4_preflight import RUST_DRIVERS, fingerprint, verify_rust_coverage
    results=dict(image=sys.argv[1],drivers={p:fingerprint(wire.ROOT/p) for p in RUST_DRIVERS},
                 results=controls(sys.argv[1]))
    verify_rust_coverage(results)
    with Path(sys.argv[2]).open('x') as f:
        json.dump(results,f,indent=2,sort_keys=True)

