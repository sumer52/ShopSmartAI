// Keep catalog claims grounded in validated server/cached values.
export const CATALOG_SLOW_MS = 5000;
export const CATALOG_TIMEOUT_MS = 45000;
export function normalizeCatalogCategories(input) {
  if (!Array.isArray(input)) throw new TypeError('Invalid catalog categories');
  const seen = new Set();
  const rows = input.map(row => {
    const name = typeof row?.name === 'string' ? row.name.trim() : '';
    const count = Number(row?.count);
    if (!name || row.count == null || (typeof row.count !== 'number' && !(typeof row.count === 'string' && /^\d+$/.test(row.count))) || !Number.isSafeInteger(count) || count < 0 || seen.has(name.toLowerCase())) throw new TypeError('Invalid catalog category');
    seen.add(name.toLowerCase());
    return { name, count };
  });
  if (!Number.isSafeInteger(rows.reduce((total, row) => total + row.count, 0))) throw new TypeError('Invalid catalog total');
  return rows.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}
export function catalogCountText(rows) {
  const count = rows.reduce((sum, row) => sum + row.count, 0);
  return `${count.toLocaleString('en-IN')} recorded ${count === 1 ? 'product' : 'products'} in ${rows.length} ${rows.length === 1 ? 'category' : 'categories'}`;
}
