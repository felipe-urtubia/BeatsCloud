// Read-only collection of provider-specific obligations.
export async function collectObligations(fetchPage, signal, maxPages = 1000) {
  const rows = [], seen = new Set();
  for (let page = 1; page <= maxPages; page++) {
    signal?.throwIfAborted();
    const data = await fetchPage(page);
    signal?.throwIfAborted();
    if (!data || !Array.isArray(data.rows) || typeof data.more !== 'boolean') throw new Error('Invalid obligations page');
    for (const item of data.rows) {
      if (!item || typeof item.key !== 'string' || !item.key || !Number.isSafeInteger(item.reportId) || item.reportId < 1 || seen.has(item.key)) throw new Error('Invalid or duplicate obligation');
      seen.add(item.key); rows.push(item);
    }
    if (!data.more) return rows;
    if (!data.rows.length) throw new Error('Incomplete obligations page');
  }
  throw new Error('Obligations pagination limit reached');
}
export function paginateObligations(rows, page, size = 20) {
  if (!Number.isSafeInteger(page) || page < 1 || !Number.isSafeInteger(size) || size < 1) throw new Error('Invalid pagination');
  const seen = new Set();
  for (const item of rows) {
    if (!item || typeof item.key !== 'string' || !item.key || !Number.isSafeInteger(item.reportId) || item.reportId < 1 || seen.has(item.key)) throw new Error('Invalid or duplicate obligation');
    seen.add(item.key);
  }
  const sorted = [...rows].sort((a,b) => b.reportId - a.reportId || a.key.localeCompare(b.key));
  return {rows: sorted.slice((page-1)*size,page*size), more: sorted.length > page*size};
}
