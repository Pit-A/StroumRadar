import { base } from '$app/paths';

/**
 * Static-JSON API contract — see docs/api-contract.md.
 * The app only ever reads these files; later this module can be swapped for a
 * real HTTP API (e.g. on a VPS) without touching the UI.
 */

async function getJson(path) {
  const res = await fetch(`${base}/data/${path}`);
  if (!res.ok) throw new Error(`could not load data/${path} (HTTP ${res.status})`);
  return res.json();
}

export const getNow = () => getJson('now.json');
export const getHistory48h = () => getJson('history-48h.json');
export const getSeries = (slug) => getJson(`series/${slug}.json`);
