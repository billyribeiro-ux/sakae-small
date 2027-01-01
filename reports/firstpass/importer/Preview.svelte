<script lang="ts">
  import { onDestroy } from 'svelte'

  let version = 0
  let status = $state('Select a text file.')
  let text = $state('')
  let pending = $state(false)

  // File.text() has no signal parameter. Only the current read owns the UI.
  onDestroy(() => { version++ })

  async function choose(event: Event & { currentTarget: HTMLInputElement }) {
    const input = event.currentTarget
    const file = input.files?.[0]
    if (!file) return
    input.value = ''
    const ticket = ++version
    text = ''
    status = 'Reading ' + file.name
    pending = true
    try {
      const content = await file.text()
      if (ticket !== version) return
      text = content
      status = 'Ready: ' + file.name
    } catch {
      if (ticket !== version) return
      status = 'Could not read ' + file.name + '. Select it again to retry.'
    } finally {
      if (ticket === version) pending = false
    }
  }
</script>

<label>Preview a text file
  <input type="file" accept="text/*" onchange={choose} />
</label>
<p role="status" aria-atomic="true">{status}</p>
<pre aria-busy={pending}>{text}</pre>

<style>
  label {display: grid; gap: .5rem}
  input {max-width: 100%; min-height: 44px}
  input:focus-visible {outline: 2px solid currentColor; outline-offset: 3px}
  pre {white-space: pre-wrap; overflow-wrap: anywhere}
</style>
