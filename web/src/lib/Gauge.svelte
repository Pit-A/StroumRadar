<script>
  // NZZ-style semicircular gauge: colored zones along the arc, needle at value.
  export let value = null; // number or null (unknown)
  export let min = 0;
  export let max = 100;
  export let label = '';
  export let unit = '';
  export let zones = []; // [{ from, to, color }] in value units
  export let caption = '';
  export let format = (v) => (v == null ? '—' : Math.round(v).toLocaleString());

  const CX = 100;
  const CY = 95;
  const R = 75; // zone/track radius
  const NEEDLE_R = 60;

  function point(f, r) {
    // f in [0,1] -> angle 180deg..0deg over the top of the semicircle
    const theta = Math.PI * (1 - f);
    return [CX + r * Math.cos(theta), CY - r * Math.sin(theta)];
  }
  function arc(f1, f2) {
    const [x1, y1] = point(f1, R);
    const [x2, y2] = point(f2, R);
    return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${R} ${R} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
  }

  $: span = max - min || 1;
  $: frac = (v) => Math.min(Math.max((v - min) / span, 0), 1);
  $: needleF = value == null ? null : frac(value);
  $: needle = needleF == null ? null : point(needleF, NEEDLE_R);
  $: zoneArcs = zones.map((z) => ({ d: arc(frac(z.from), frac(z.to)), color: z.color }));
</script>

<div class="gauge">
  <svg viewBox="0 0 200 150" role="img" aria-label={label}>
    <path d={arc(0, 1)} fill="none" stroke="#e5e7eb" stroke-width="15" stroke-linecap="round" />
    {#each zoneArcs as z}
      <path d={z.d} fill="none" stroke={z.color} stroke-width="15" />
    {/each}
    {#if needle}
      <line
        x1={CX}
        y1={CY}
        x2={needle[0]}
        y2={needle[1]}
        stroke="#1f2933"
        stroke-width="3"
        stroke-linecap="round"
      />
      <circle cx={CX} cy={CY} r="5.5" fill="#1f2933" />
    {/if}
    <text x={CX} y="126" text-anchor="middle" class="gauge-value">{format(value)}</text>
    <text x={CX} y="142" text-anchor="middle" class="gauge-unit">{unit}</text>
  </svg>
  <p class="gauge-label">{label}</p>
  {#if caption}<p class="gauge-caption">{caption}</p>{/if}
</div>

<style>
  .gauge {
    text-align: center;
  }
  svg {
    width: 100%;
    max-width: 250px;
  }
  .gauge-value {
    font-size: 25px;
    font-weight: 700;
    fill: #1f2933;
    font-variant-numeric: tabular-nums;
  }
  .gauge-unit {
    font-size: 11px;
    fill: #6b7280;
  }
  .gauge-label {
    margin: 0.25rem 0 0;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: #6b7280;
  }
  .gauge-caption {
    margin: 0.2rem 0 0;
    font-size: 0.8rem;
    color: #6b7280;
  }
</style>
