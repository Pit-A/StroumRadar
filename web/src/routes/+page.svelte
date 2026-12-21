<script>
  import { onMount } from 'svelte';
  import { getNow, getHistory48h } from '$lib/api';
  import { formatTime, formatValue } from '$lib/format';
  import Sparkline from '$lib/Sparkline.svelte';

  let now = null;
  let history = null;
  let error = null;

  onMount(async () => {
    try {
      const [n, h] = await Promise.all([getNow(), getHistory48h()]);
      now = n;
      history = h;
    } catch (e) {
      error = e.message;
    }
  });

  const COLORS = {
    clean: '#1a7f37',
    moderate: '#b7791f',
    dirty: '#c0392b',
    cheap: '#1a7f37',
    expensive: '#c0392b',
    unknown: '#6b7280'
  };

  $: priceSeries = history?.series?.['day_ahead_price__DE-LU__-__-']?.points ?? [];
  $: co2Series = history?.series?.['co2_intensity__LU__-__-']?.points ?? [];
</script>

<svelte:head>
  <title>StroumRadar — Luxembourg electricity, right now</title>
</svelte:head>

<header>
  <h1>StroumRadar</h1>
  <p class="tagline">How clean and how cheap is Luxembourg's electricity right now?</p>
</header>

<main>
  {#if error}
    <div class="card banner warn">Could not load data: {error}</div>
  {:else if !now}
    <div class="card banner">Loading…</div>
  {:else if now.placeholder}
    <div class="card banner">
      {now.message ?? 'Waiting for the first data collection.'}
    </div>
  {:else}
    {#if now.demo}
      <div class="card banner warn">
        DEMO DATA — synthetic values for pipeline testing only, not real measurements.
      </div>
    {/if}

    <section class="grid">
      <div class="card">
        <h2>Day-ahead price (DE-LU)</h2>
        {#if now.price}
          <p class="big">
            {formatValue(now.price.value)} <span class="unit">{now.price.unit}</span>
          </p>
          <p class="muted small">{formatTime(now.price.ts)}</p>
          <Sparkline points={priceSeries} color="#2563eb" />
        {:else}
          <p class="muted">No price data yet.</p>
        {/if}
      </div>

      <div class="card">
        <h2>CO₂ intensity (blended)</h2>
        {#if now.co2_intensity}
          <p class="big">
            {formatValue(now.co2_intensity.value)}
            <span class="unit">{now.co2_intensity.unit}</span>
          </p>
          <p class="muted small">
            {formatTime(now.co2_intensity.ts)}
            {#if now.co2_intensity.flags?.length}
              · flagged: {now.co2_intensity.flags.join(', ')}
            {/if}
          </p>
          <Sparkline points={co2Series} color="#0b5d3b" />
        {:else}
          <p class="muted">No intensity data yet.</p>
        {/if}
      </div>

      <div class="card">
        <h2>Verdict</h2>
        <p>
          <span
            class="badge"
            style="background: {COLORS[now.verdict.cleanliness] ?? COLORS.unknown}"
          >
            {now.verdict.cleanliness}
          </span>
          <span
            class="badge"
            style="background: {COLORS[now.verdict.price_level] ?? COLORS.unknown}"
          >
            {now.verdict.price_level}
          </span>
        </p>
        {#if now.thresholds}
          <p class="muted small">
            clean ≤ {now.thresholds.co2_clean_max} gCO₂/kWh · cheap ≤ {formatValue(now.thresholds.price_cheap_max)} €/MWh
            ({now.thresholds.price_basis})
          </p>
        {/if}
      </div>

      <div class="card">
        <h2>Best hours ahead</h2>
        {#if now.best_hours?.length}
          <ul class="hours">
            {#each now.best_hours as h}
              <li>{formatTime(h.ts)} — {formatValue(h.price_eur_mwh)} €/MWh</li>
            {/each}
          </ul>
        {:else}
          <p class="muted">No cheap hours in the next 24 h (or no forward prices yet).</p>
        {/if}
      </div>
    </section>

    <p class="muted small">
      Snapshots generated {formatTime(now.generated_at)}
      {#if now.data_age_minutes != null}
        · latest measurement is {now.data_age_minutes} min old
      {/if}
    </p>
  {/if}
</main>

<footer>
  <p>
    Independent project. Not affiliated with Creos, StroumMonitor, the NZZ or electricityMap.
    Methodology and thresholds: see the project docs.
  </p>
</footer>
