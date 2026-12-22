<script>
  import { onMount } from 'svelte';
  import { getNow, getHistory48h } from '$lib/api';
  import { formatAge, formatTime, formatValue } from '$lib/format';
  import { VERDICT_COLORS } from '$lib/colors';
  import Gauge from '$lib/Gauge.svelte';
  import MixDonut from '$lib/MixDonut.svelte';
  import Sparkline from '$lib/Sparkline.svelte';
  import CountryMap from '$lib/CountryMap.svelte';

  let now = null;
  let history = null;
  let error = null;
  let clock = Date.now();

  onMount(async () => {
    // Live clock so data age is computed against the viewer's now,
    // never baked in at collect time.
    const timer = setInterval(() => (clock = Date.now()), 30000);
    try {
      const [n, h] = await Promise.all([getNow(), getHistory48h()]);
      now = n;
      history = h;
    } catch (e) {
      error = e.message;
    }
    return () => clearInterval(timer);
  });

  $: priceSeries = history?.series?.['day_ahead_price__DE-LU__-__-']?.points ?? [];
  $: co2Series = history?.series?.['co2_intensity__LU__-__-']?.points ?? [];

  // --- gauge configuration derived from the snapshot ---
  $: co2Th = now?.thresholds;
  $: co2Max = Math.max(600, (now?.co2_intensity?.value ?? 0) * 1.25);
  $: co2Zones = co2Th
    ? [
        { from: 0, to: co2Th.co2_clean_max, color: VERDICT_COLORS.clean },
        { from: co2Th.co2_clean_max, to: co2Th.co2_moderate_max, color: VERDICT_COLORS.moderate },
        { from: co2Th.co2_moderate_max, to: co2Max, color: VERDICT_COLORS.dirty }
      ]
    : [];

  $: priceCheap = now?.thresholds?.price_cheap_max ?? 60;
  $: priceExp = now?.thresholds?.price_expensive_min ?? 120;
  $: priceMax = Math.max(400, priceExp * 2, (now?.price?.value ?? 0) * 1.2);
  $: priceZones = [
    { from: -100, to: priceCheap, color: VERDICT_COLORS.cheap },
    { from: priceCheap, to: priceExp, color: VERDICT_COLORS.moderate },
    { from: priceExp, to: priceMax, color: VERDICT_COLORS.expensive }
  ];

  $: tradeAbs = Math.max(
    1500,
    Math.abs(now?.trade?.net_mw ?? 0) * 1.3,
    Math.abs(now?.trade?.imports_mw ?? 0) * 1.2
  );
  $: tradeZones = [
    { from: -tradeAbs, to: -200, color: '#2a9d8f' },
    { from: -200, to: 200, color: '#adb5bd' },
    { from: 200, to: tradeAbs, color: '#b7791f' }
  ];

  $: co2Caption =
    now?.verdict?.cleanliness +
    (now?.co2_intensity?.flags?.length ? ' · ' + now.co2_intensity.flags.join(', ') : '');
  $: tradeCaption = !now?.trade
    ? 'no flow data'
    : now.trade.net_mw == null
      ? (now.trade.flags?.join(', ') ?? 'incomplete data')
      : (now.trade.net_mw >= 0
          ? 'net importing ' + formatValue(now.trade.net_mw, 0) + ' MW'
          : 'net exporting ' + formatValue(-now.trade.net_mw, 0) + ' MW') +
        (now.trade.flags?.length ? ' · ' + now.trade.flags.join(', ') : '');

  // --- live data age (viewer's clock vs. newest data timestamp) ---
  $: latestTs = [
    now?.price?.ts,
    now?.co2_intensity?.ts,
    now?.mix?.ts,
    now?.trade?.ts
  ]
    .filter(Boolean)
    .sort()
    .pop() ?? null;
  $: ageMin = latestTs ? Math.max(0, (clock - new Date(latestTs).getTime()) / 60000) : null;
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
    <div class="card banner">{now.message ?? 'Waiting for the first data collection.'}</div>
  {:else}
    {#if now.demo}
      <div class="card banner warn">
        DEMO DATA — synthetic values for pipeline testing only, not real measurements.
      </div>
    {/if}

    <section class="gauges">
      <div class="card">
        <Gauge
          value={now.co2_intensity?.value ?? null}
          min={0}
          max={co2Max}
          zones={co2Zones}
          label="CO₂ intensity · blended"
          unit="gCO₂eq/kWh"
          caption={co2Caption}
          format={(v) => (v == null ? '—' : formatValue(v, 0))}
        />
      </div>
      <div class="card">
        <Gauge
          value={now.price?.value ?? null}
          min={-100}
          max={priceMax}
          zones={priceZones}
          label="Wholesale price · DE-LU zone"
          unit="€/MWh"
          caption={now.verdict.price_level + ' · day-ahead wholesale, not the retail bill'}
          format={(v) => (v == null ? '—' : formatValue(v, 0))}
        />
      </div>
      <div class="card">
        <Gauge
          value={now.trade?.net_mw ?? null}
          min={-tradeAbs}
          max={tradeAbs}
          zones={tradeZones}
          label="Trade balance · net flow"
          unit="MW"
          caption={tradeCaption}
          format={(v) => (v == null ? '—' : formatValue(v, 0))}
        />
      </div>
    </section>

    <section class="charts-row">
      <div class="card map-card">
        <h2>Compare with neighbors</h2>
        <CountryMap countries={now.countries ?? {}} thresholds={now.thresholds} />
      </div>
    </section>

    <section class="charts-row">
      <div class="card">
        <h2>Luxembourg generation mix</h2>
        <MixDonut mix={now.mix} />
      </div>
      <div class="card">
        <h2>Last 48 hours</h2>
        <div class="chart-block">
          <h3>Day-ahead price (€/MWh)</h3>
          <Sparkline points={priceSeries} color="#2563eb" />
        </div>
        <div class="chart-block">
          <h3>CO₂ intensity blended (gCO₂eq/kWh)</h3>
          <Sparkline points={co2Series} color="#0b5d3b" />
        </div>
      </div>
    </section>

    <section class="charts-row">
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
      <div class="card">
        <h2>Data freshness</h2>
        <p class="muted small">
          Snapshots generated {formatTime(now.generated_at)}
          <br />Latest measurement: <b>{formatAge(ageMin)}</b>
          {#if latestTs}<br />Data timestamp: {formatTime(latestTs)}{/if}
          {#if now.price}<br />Price at {formatTime(now.price.ts)}{/if}
          {#if now.co2_intensity}<br />Intensity at {formatTime(now.co2_intensity.ts)}{/if}
        </p>
        <p class="muted small">
          Prices are <b>wholesale day-ahead</b> (DE-LU bidding zone) — household bills add grid
          fees, taxes and VAT, which differ per country. Collector runs hourly when GitHub's
          scheduler fires; sources publish daily to hourly.
        </p>
      </div>
    </section>
  {/if}
</main>

<footer>
  <p>
    Independent project. Not affiliated with Creos, StroumMonitor, the NZZ or electricityMap.
    Methodology and thresholds: see the project docs.
  </p>
</footer>
