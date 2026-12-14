<script lang="ts">
  import type { Snippet } from 'svelte';
  import { setTelemetryTheme } from '#lib/context.ts';

  let { children }: { children: Snippet } = $props();

  setTelemetryTheme({
    accent: 'oklch(0.68 0.16 245)',
    density: 'comfortable',
  });
</script>

<div class="app-frame">
  {@render children()}
</div>

<style>
  @property --surface-glow {
    syntax: '<color>';
    inherits: false;
    initial-value: oklch(0.22 0.03 250);
  }

  .app-frame {
    min-height: 100dvh;
    background: radial-gradient(circle at top right, var(--surface-glow), oklch(0.14 0.02 255));
    color: oklch(0.95 0.01 255);
    font-family: system-ui, -apple-system, sans-serif;
  }
</style>
