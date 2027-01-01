"""Direct MLX generation on the pinned Qwen base. No task-specific instructions or repairs."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Decoding:
    temperature: float
    top_p: float
    top_k: int
    presence_penalty: float


# The first preset is the published Qwen3.5-9B general instruct configuration.
PRESETS = {
    "instruct": Decoding(.7, .8, 20, 1.5),
    "precise": Decoding(.2, .9, 20, .35),
}


def prompt(tokenizer, request):
    kwargs = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": False}
    if "tools" in request:
        kwargs["tools"] = request["tools"]
    rendered = tokenizer.apply_chat_template(
        [{"role": "user", "content": request["prompt"]}], **kwargs)
    if not rendered.endswith("<think>\n\n</think>\n\n"):
        raise ValueError("Unexpected instruct template")
    return tokenizer.encode(rendered, add_special_tokens=False)


def load_pinned(folder: Path):
    import mlx.core as mx
    from mlx_lm import load
    from v4_local_smoke import check_model
    info = check_model(folder)
    mx.set_memory_limit(49 * 1024**3)
    mx.set_cache_limit(1024**3)
    model, tok = load(str(folder))
    return model, tok, info


def penalty(prompt_length, amount):
    """Apply the presence penalty only to previously generated tokens in this sequence."""
    def apply(tokens, logits):
        # MLX passes the prompt including the last input token at the first step.
        if tokens.size > prompt_length:
            logits[:, tokens.reshape(-1)[prompt_length:]] -= amount
        return logits
    return apply


def generate(model, tok, inputs, modes, limit, seed):
    """Yield the final, unmodified completion of each request as soon as it stops."""
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler

    if not 0 < len(inputs) == len(modes) <= 24 or limit <= 0:
        raise ValueError("Invalid batch")
    mx.random.seed(seed)
    samplers = {k: make_sampler(temp=PRESETS[k].temperature, top_p=PRESETS[k].top_p,
                                top_k=PRESETS[k].top_k) for k in set(modes)}
    processors = [[penalty(len(ids), PRESETS[m].presence_penalty)]
                  for ids, m in zip(inputs, modes, strict=True)]
    batch = BatchGenerator(model, stop_tokens=[[t] for t in tok.eos_token_ids],
                           prefill_step_size=512, prefill_batch_size=1,
                           completion_batch_size=len(inputs))
    try:
        uids = batch.insert([list(ids) for ids in inputs], [limit] * len(inputs),
                            samplers=[samplers[m] for m in modes], logits_processors=processors)
        buffers = {uid: [] for uid in uids}
        while responses := batch.next_generated():
            for output in responses:
                ids = buffers[output.uid]
                if output.finish_reason != "stop":
                    ids.append(output.token)
                if output.finish_reason is not None:
                    del buffers[output.uid]
                    yield uids.index(output.uid), ids, output.finish_reason
        if buffers:
            raise RuntimeError("Lost batch item")
    finally:
        batch.close()
        mx.clear_cache()

