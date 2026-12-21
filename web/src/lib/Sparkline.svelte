<script>
  export let points = []; // [{ ts, v }]
  export let color = '#0b5d3b';
  export let height = 90;

  $: values = points.map((p) => p.v).filter((v) => v != null);
  $: min = values.length ? Math.min(...values) : 0;
  $: max = values.length ? Math.max(...values) : 1;
  $: span = max - min || 1;
  $: path = points
    .map((p, i) => {
      const x = (i / Math.max(points.length - 1, 1)) * 100;
      const y = 100 - ((p.v - min) / span) * 100;
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(' ');
</script>

{#if points.length}
  <svg
    viewBox="0 0 100 100"
    preserveAspectRatio="none"
    style="height: {height}px; width: 100%;"
    role="img"
    aria-label="time series chart"
  >
    <path
      d={path}
      fill="none"
      stroke={color}
      stroke-width="1.5"
      vector-effect="non-scaling-stroke"
      stroke-linejoin="round"
    />
  </svg>
{:else}
  <p class="muted small">No data in this window yet.</p>
{/if}
