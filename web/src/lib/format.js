/** Display helpers. All timestamps are stored in UTC; shown in Europe/Luxembourg. */

export function formatTime(iso) {
  if (!iso) return '—';
  return new Intl.DateTimeFormat(undefined, {
    timeZone: 'Europe/Luxembourg',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(iso));
}

export function formatValue(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return '—';
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
}

/** Human-readable age, computed live in the browser (never baked at collect time). */
export function formatAge(minutes) {
  if (minutes == null || Number.isNaN(minutes) || minutes < 0) return '—';
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${Math.round(minutes)} min ago`;
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m ? `${h} h ${m} min ago` : `${h} h ago`;
}
