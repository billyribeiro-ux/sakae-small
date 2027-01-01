"""Qwen's native general reasoning profile. No task routing, token forcing or retries."""
import v4_inference as direct

SETTINGS = direct.Decoding(1., .95, 20, 1.5)
LIMIT = 12288


def prompt(tok, task):
    extra = {'tools': task['tools']} if 'tools' in task else {}
    s = tok.apply_chat_template([dict(role='user', content=task['prompt'])],
                                tokenize=False, add_generation_prompt=True, enable_thinking=True, **extra)
    if not s.endswith('<think>\n'):
        raise ValueError('Missing reasoning boundary')
    return tok.encode(s, add_special_tokens=False)


def answer(decoded):
    _, boundary, final = decoded.partition('</think>')
    return final if boundary else ''


def generate(model, tok, inputs, seed):
    # Pass a separate preset map so this profile never affects other requests.
    from mlx_lm.generate import BatchGenerator
    import mlx.core as mx
    from mlx_lm.sample_utils import make_sampler
    mx.random.seed(seed)
    sampler = make_sampler(temp=SETTINGS.temperature, top_p=SETTINGS.top_p, top_k=SETTINGS.top_k)
    generator = BatchGenerator(model, sampler=sampler, stop_tokens=[[t] for t in tok.eos_token_ids],
                               prefill_step_size=512, prefill_batch_size=1, completion_batch_size=len(inputs))
    try:
        uids = generator.insert([list(ids) for ids in inputs], [LIMIT] * len(inputs),
                                logits_processors=[[direct.penalty(len(x), SETTINGS.presence_penalty)] for x in inputs])
        tokens = {uid: [] for uid in uids}
        while chunk := generator.next_generated():
            for event in chunk:
                if event.finish_reason != 'stop':
                    tokens[event.uid].append(event.token)
                if event.finish_reason is not None:
                    yield uids.index(event.uid), tokens.pop(event.uid), event.finish_reason
        if tokens:
            raise RuntimeError('Missing completion')
    finally:
        generator.close()
        mx.clear_cache()

