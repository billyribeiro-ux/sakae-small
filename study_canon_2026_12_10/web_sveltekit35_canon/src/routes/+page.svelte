<script lang="ts">
  import { PUBLIC_APP_NAME } from '$app/env/public';
  import { goto, refreshAll } from '$app/navigation';
  import { page } from '$app/state';
  import { useInterval } from 'runed';
  import { fadeReveal, focusRingProps } from '#lib/attachments.ts';
  import { getTelemetryTheme, hasTelemetryTheme } from '#lib/context.ts';
  import { createIncidentForm, listIncidents } from './incidents/data.remote.ts';

  let ticks = $state(0);
  let severityFilter = $state<'all' | 'sev1' | 'sev2' | 'sev3'>('all');
  const theme = hasTelemetryTheme()
    ? getTelemetryTheme()
    : { accent: 'oklch(0.68 0.16 245)', density: 'comfortable' as const };

  const ticker = useInterval(1000, {
    immediate: false,
    callback: () => {
      ticks += 1;
    },
  });

  async function selectFilter(next: 'all' | 'sev1' | 'sev2' | 'sev3') {
    severityFilter = next;
    await goto(`${page.url.pathname}?severity=${next}`, { shallow: true, replace: true });
  }
</script>

<main class="dashboard" style:--accent={theme.accent} {@attach fadeReveal(0.3)}>
  <header class="topbar">
    <div>
      <p class="eyebrow">{PUBLIC_APP_NAME}</p>
      <h1>Active Incidents</h1>
    </div>
    <div class="actions">
      <button type="button" {...focusRingProps()} onclick={() => void refreshAll()}>
        Refresh
      </button>
      <button type="button" onclick={() => (ticker.isActive ? ticker.pause() : ticker.resume())}>
        {ticker.isActive ? `Pause (${ticks}s)` : `Monitor (${ticks}s)`}
      </button>
    </div>
  </header>

  <nav class="filters" aria-label="Severity filter">
    {#each ['all', 'sev1', 'sev2', 'sev3'] as level (level)}
      {const isActive = $derived(severityFilter === level)}
      <button
        type="button"
        class={['chip', isActive && 'chip-active']}
        onclick={() => void selectFilter(level as 'all' | 'sev1' | 'sev2' | 'sev3')}
      >
        {level.toUpperCase()}
      </button>
    {/each}
  </nav>

  <section class="grid">
    <svelte:boundary>
      {#snippet pending()}
        <p class="muted">Loading incident stream...</p>
      {/snippet}

      {#snippet failed(err, reset)}
        <div class="error-card" role="alert">
          <p>Could not load incidents: {String(err)}</p>
          <button type="button" onclick={reset}>Retry</button>
        </div>
      {/snippet}

      {const incidents = $derived(await listIncidents())}
      {const visible = $derived(
        severityFilter === 'all'
          ? incidents
          : incidents.filter((item) => item.severity === severityFilter),
      )}

      <ul class="incident-list">
        {#each visible as item (item.id)}
          {let expanded = $state(false)}
          <li class="incident-card">
            <div class="incident-head">
              <strong>{item.title}</strong>
              <span class="badge">{item.severity}</span>
            </div>
            <p class="muted">Service: {item.service}</p>
            <button type="button" onclick={() => (expanded = !expanded)}>
              {expanded ? 'Hide detail' : 'Show detail'}
            </button>
            {#if expanded}
              <p class="detail">On-call paging: {item.notifyOnCall ? 'enabled' : 'disabled'}</p>
            {/if}
          </li>
        {/each}
      </ul>
    </svelte:boundary>

    <form {...createIncidentForm} class="panel">
      <h2>Log Incident</h2>
      <label>
        <span>Title</span>
        <input {...createIncidentForm.fields.title.as('text')} />
      </label>
      <label>
        <span>Service</span>
        <input {...createIncidentForm.fields.service.as('text')} />
      </label>
      <label>
        <span>Severity</span>
        <select {...createIncidentForm.fields.severity.as('select')}>
          <option value="sev1">SEV1</option>
          <option value="sev2">SEV2</option>
          <option value="sev3">SEV3</option>
        </select>
      </label>
      <label class="checkbox-row">
        <input {...createIncidentForm.fields.notifyOnCall.as('checkbox')} />
        <span>Notify on-call engineer</span>
      </label>
      <button type="submit" class="primary">Submit Incident</button>
    </form>
  </section>
</main>

<style>
  .dashboard {
    max-width: 68rem;
    margin: 0 auto;
    padding: 2rem 1.25rem;
    container-type: inline-size;
  }

  .topbar {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 1rem;
    margin-bottom: 1.5rem;
  }

  .eyebrow {
    font-size: 0.75rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--accent);
    margin: 0 0 0.25rem;
  }

  h1,
  h2 {
    margin: 0;
  }

  .filters,
  .actions {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
  }

  .filters {
    margin-bottom: 1.25rem;
  }

  .grid {
    display: grid;
    grid-template-columns: 1fr;
    gap: 1.25rem;
  }

  @container (min-width: 48rem) {
    .grid {
      grid-template-columns: 1.4fr 1fr;
    }
  }

  .incident-list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.75rem;
  }

  .incident-card,
  .panel,
  .error-card {
    background: oklch(0.19 0.02 255);
    border: 1px solid oklch(0.32 0.03 255);
    border-radius: 0.75rem;
    padding: 1rem;

    @starting-style {
      opacity: 0;
      transform: translateY(6px);
    }
  }

  .incident-head {
    display: flex;
    justify-content: space-between;
    gap: 0.5rem;
  }

  .panel {
    display: grid;
    gap: 0.75rem;
    align-content: start;
  }

  label {
    display: grid;
    gap: 0.25rem;
  }

  .checkbox-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }

  button {
    cursor: pointer;
    padding: 0.45rem 0.8rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(0.38 0.03 255);
    background: oklch(0.24 0.02 255);
    color: inherit;
  }

  .chip-active,
  .primary {
    background: var(--accent);
    color: oklch(0.12 0.02 255);
    border-color: transparent;
    font-weight: 600;
  }

  .badge {
    text-transform: uppercase;
    font-size: 0.75rem;
    color: var(--accent);
  }

  .muted,
  .detail {
    color: oklch(0.75 0.02 255);
    margin: 0.35rem 0;
  }
</style>
