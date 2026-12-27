const BASE = '';

async function getJSON(path) {
  const res = await fetch(BASE + path);
  if (!res.ok) throw new Error(`${path} -> HTTP ${res.status}`);
  return res.json();
}

export const fetchOverview = () => getJSON('/api/overview');
export const fetchAssets = () => getJSON('/api/assets');
export const fetchAssetHealth = (assetId) =>
  getJSON(`/api/assets/${encodeURIComponent(assetId)}/health`);
export const fetchHistory = (assetId, limit = 100) =>
  getJSON(`/api/readings/${encodeURIComponent(assetId)}/history?limit=${limit}`);
export const fetchAlerts = (limit = 50) => getJSON(`/api/alerts?limit=${limit}`);
export const fetchLatestPredictions = (limit = 20) =>
  getJSON(`/api/predictions/latest?limit=${limit}`);
