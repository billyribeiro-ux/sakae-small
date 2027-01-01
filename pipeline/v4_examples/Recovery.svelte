<script lang="ts">
  interface Props { submit: (name: string, signal: AbortSignal) => Promise<void> }
  let { submit }: Props = $props();
  let name = $state('');
  let status = $state<'idle' | 'saving' | 'failed' | 'saved'>('idle');
  let request: AbortController | undefined;
  $effect(() => { return () => request?.abort(); });
  async function save(event: SubmitEvent) {
    event.preventDefault();
    if (status === 'saving' || !name.trim()) return;
    const current = request = new AbortController();
    status = 'saving';
    try {
      await submit(name.trim(), current.signal);
      if (!current.signal.aborted) status = 'saved';
    } catch {
      if (!current.signal.aborted) status = 'failed';
    }
  }
</script>
<form onsubmit={save}>
  <label>Project name<input bind:value={name} required readonly={status === 'saving'} oninput={() => status = 'idle'} /></label>
  <button type="submit" disabled={!name.trim() || status === 'saving'}>
    {status === 'failed' ? 'Try again' : status === 'saving' ? 'Saving…' : 'Save'}
  </button>
  <output aria-live="polite">{status === 'failed' ? 'Save failed. Your draft is still here.' : status === 'saved' ? 'Project saved' : ''}</output>
</form>
<style>
  form { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:end; gap:1rem; padding:1.5rem; color:#16392f; background:#faf8ef; font:1rem/1.5 system-ui }
  label { display:grid; gap:.4rem; min-width:0 }
  button,input { min-width:0; min-height:48px; box-sizing:border-box; font:inherit; padding:.5rem .75rem; border-radius:.4rem; border:1px solid #61736a }
  button { color:white; background:#153e34; cursor:pointer }
  button:disabled { background:#556962; cursor:default }
  output { grid-column:1/-1; min-height:1.5em }
  :focus-visible { outline:3px solid #a63718; outline-offset:3px }
  @media (max-width:32rem) { form { grid-template-columns:minmax(0,1fr) } }
</style>
