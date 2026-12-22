<script>
  import { FUEL_COLORS } from './colors';
  import { formatTime, formatValue } from './format';

  export let mix = null; // { ts, total_mw, sources: [{ fuel, mw, share }] }

  const R = 60;
  const C = 2 * Math.PI * R;

  $: sources = mix?.sources ?? [];
  $: segments = (() => {
    let offset = 0;
    return sources.map((s) => {
      const len = (s.share / 100) * C;
      const seg = { ...s, len, offset, color: FUEL_COLORS[s.fuel] ?? FUEL_COLORS.other };
      offset += len;
      return seg;
    });
  })();

  const pretty = (fuel) => fuel.replace(/_/g, ' ');
</script>

{#if mix && sources.length}
  <div class="donut-wrap">
    <svg viewBox="0 0 160 160" class="donut" role="img" aria-label="generation mix donut chart">
      <g transform="rotate(-90 80 80)">
        {#each segments as s}
          <circle
            cx="80"
            cy="80"
            r={R}
            fill="none"
            stroke={s.color}
            stroke-width="24"
            stroke-dasharray="{s.len} {C - s.len}"
            stroke-dashoffset={-s.offset}
          />
        {/each}
      </g>
      <text x="80" y="76" text-anchor="middle" class="donut-total">{formatValue(mix.total_mw, 0)}</text>
      <text x="80" y="94" text-anchor="middle" class="donut-unit">MW domestic</text>
    </svg>
    <ul class="donut-legend">
      {#each sources as s}
        <li>
          <span class="dot" style="background: {FUEL_COLORS[s.fuel] ?? FUEL_COLORS.other}"></span>
          <span class="legend-name">{pretty(s.fuel)}</span>
          <span>{formatValue(s.mw, 0)} MW</span>
          <span class="muted">{formatValue(s.share, 0)}%</span>
        </li>
      {/each}
    </ul>
  </div>
  <p class="muted small">Mix at {formatTime(mix.ts)} — domestic generation only, imports not included.</p>
{:else}
  <p class="muted">No mix data yet.</p>
{/if}

<style>
  .donut-wrap {
    display: flex;
    align-items: center;
    gap: 1rem;
    flex-wrap: wrap;
  }
  .donut {
    width: 170px;
    flex: none;
  }
  .donut-total {
    font-size: 22px;
    font-weight: 700;
    fill: #1f2933;
    font-variant-numeric: tabular-nums;
  }
  .donut-unit {
    font-size: 10px;
    fill: #6b7280;
  }
  .donut-legend {
    list-style: none;
    margin: 0;
    padding: 0;
    font-size: 0.85rem;
    flex: 1;
    min-width: 190px;
  }
  .donut-legend li {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    margin: 0.22rem 0;
    font-variant-numeric: tabular-nums;
  }
  .dot {
    width: 10px;
    height: 10px;
    border-radius: 3px;
    display: inline-block;
    flex: none;
  }
  .legend-name {
    text-transform: capitalize;
    flex: 1;
  }
</style>
