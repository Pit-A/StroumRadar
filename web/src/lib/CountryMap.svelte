<script>
  import { geoMercator, geoPath } from 'd3-geo';
  import geo from './countries.json';
  import { formatValue } from './format';
  import { VERDICT_COLORS } from './colors';

  export let countries = {}; // now.countries: { LU: {...}, DE: {...}, FR, BE, NL }
  export let thresholds = null;

  let metric = 'co2'; // 'co2' | 'price'

  const W = 640;
  const H = 400;
  // Fixed Western-Europe extent: overseas territories (filtered out at build
  // time) can never distort the projection.
  const EXTENT = {
    type: 'Feature',
    properties: {},
    geometry: {
      type: 'Polygon',
      coordinates: [[[-6, 41], [17, 41], [17, 56], [-6, 56], [-6, 41]]]
    }
  };

  $: projection = geoMercator().fitExtent([
    [16, 16],
    [W - 16, H - 16]
  ], EXTENT);
  $: path = geoPath(projection);
  $: features = geo.features.map((f) => ({
    code: f.properties.code,
    name: f.properties.name,
    d: path(f),
    centroid: path.centroid(f)
  }));

  $: priceCheap = thresholds?.price_cheap_max ?? 60;
  $: priceExp = thresholds?.price_expensive_min ?? 120;
  $: co2Clean = thresholds?.co2_clean_max ?? 100;
  $: co2Mod = thresholds?.co2_moderate_max ?? 300;

  const NAMES = { LU: 'Luxembourg', DE: 'Germany', FR: 'France', BE: 'Belgium', NL: 'Netherlands' };

  function valueFor(code) {
    const c = countries[code];
    if (!c) return null;
    return metric === 'co2' ? (c.co2_g_co2eq_kwh ?? null) : (c.price_eur_mwh ?? null);
  }
  function colorFor(code) {
    const v = valueFor(code);
    if (v == null) return '#e5e7eb';
    if (metric === 'co2') {
      return v <= co2Clean
        ? VERDICT_COLORS.clean
        : v <= co2Mod
          ? VERDICT_COLORS.moderate
          : VERDICT_COLORS.dirty;
    }
    return v <= priceCheap
      ? VERDICT_COLORS.cheap
      : v >= priceExp
        ? VERDICT_COLORS.expensive
        : VERDICT_COLORS.moderate;
  }
  function labelFor(code) {
    const v = valueFor(code);
    if (v == null) return 'no data';
    return metric === 'co2' ? formatValue(v, 0) + ' gCO₂/kWh' : formatValue(v, 0) + ' €/MWh';
  }
</script>

<div class="map-toggle" role="group" aria-label="map metric">
  <button class:active={metric === 'co2'} on:click={() => (metric = 'co2')}>CO₂ intensity</button>
  <button class:active={metric === 'price'} on:click={() => (metric = 'price')}>Wholesale price</button>
</div>

<svg viewBox="0 0 {W} {H}" class="map" role="img" aria-label="country comparison map">
  {#each features as f}
    <path d={f.d} fill={colorFor(f.code)} stroke="#ffffff" stroke-width="1.2">
      <title>{NAMES[f.code] ?? f.name} — {labelFor(f.code)}</title>
    </path>
    {#if f.centroid[0] === f.centroid[0]}
      <text x={f.centroid[0]} y={f.centroid[1]} text-anchor="middle" class="country-label">
        {f.code}
      </text>
    {/if}
  {/each}
</svg>

<table class="country-table">
  <thead>
    <tr><th>Country</th><th>Wholesale €/MWh</th><th>CO₂ g/kWh</th><th>Flags</th></tr>
  </thead>
  <tbody>
    {#each ['LU', 'DE', 'FR', 'BE', 'NL'] as code}
      <tr>
        <td>{NAMES[code]}</td>
        <td>{countries[code]?.price_eur_mwh != null ? formatValue(countries[code].price_eur_mwh, 0) : '—'}</td>
        <td>{countries[code]?.co2_g_co2eq_kwh != null ? formatValue(countries[code].co2_g_co2eq_kwh, 0) : '—'}</td>
        <td class="muted">{countries[code]?.co2_flags?.length ? countries[code].co2_flags.join(', ') : ''}</td>
      </tr>
    {/each}
  </tbody>
</table>

<p class="muted small">
  LU = blended consumption mix (domestic + imports) · neighbors = domestic generation mix ·
  DE &amp; LU share the DE-LU price zone · coupled zones (FR/BE/NL/DE-LU) show identical prices
  when interconnectors are unconstrained (market coupling) · NL has no direct power link to LU.
  Boundaries: Natural Earth (public domain).
</p>

<style>
  .map-toggle {
    display: flex;
    gap: 0.5rem;
    margin-bottom: 0.75rem;
  }
  .map-toggle button {
    border: 1px solid #e5e7eb;
    background: #fff;
    border-radius: 999px;
    padding: 0.3rem 0.9rem;
    font-size: 0.85rem;
    cursor: pointer;
    color: #1f2933;
  }
  .map-toggle button.active {
    background: #0b5d3b;
    color: #fff;
    border-color: #0b5d3b;
  }
  .map {
    width: 100%;
    height: auto;
    background: #eef2f5;
    border-radius: 8px;
  }
  .country-label {
    font-size: 15px;
    font-weight: 700;
    fill: #1f2933;
    paint-order: stroke;
    stroke: #ffffff;
    stroke-width: 3px;
    pointer-events: none;
  }
  .country-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 0.75rem;
    font-size: 0.85rem;
  }
  .country-table th,
  .country-table td {
    text-align: left;
    padding: 0.3rem 0.5rem;
    border-bottom: 1px solid #e5e7eb;
    font-variant-numeric: tabular-nums;
  }
  .country-table th {
    color: #6b7280;
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
</style>
