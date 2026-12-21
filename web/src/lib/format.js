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
