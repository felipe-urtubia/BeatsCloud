// Read-only pagination shared by the artist membership history.
export async function collectHistoryPages(fetchPage, signal, maxPages = 1000) {
  const rows = [], seen = new Set();
  for (let page = 1; page <= maxPages; page++) {
    signal?.throwIfAborted();
    const data = await fetchPage(page);
    signal?.throwIfAborted();
    if (!data || !Array.isArray(data.rows) || typeof data.more !== 'boolean') throw new Error('Invalid history page');
    for (const row of data.rows) {
      if (!row || typeof row.key !== 'string' || !row.key || !Number.isFinite(Date.parse(row.time)) || seen.has(row.key)) throw new Error('Invalid or duplicate history record');
      seen.add(row.key); rows.push(row);
    }
    if (!data.more) return rows;
    if (data.rows.length === 0) throw new Error('Incomplete history page');
  }
  throw new Error('History pagination limit reached');
}
export function paginateHistory(rows, page, size = 20) {
  if (!Number.isSafeInteger(page) || page < 1 || !Number.isSafeInteger(size) || size < 1) throw new Error('Invalid pagination');
  const seen = new Set();
  for (const row of rows) {
    if (!row || typeof row.key !== 'string' || !row.key || !Number.isFinite(Date.parse(row.time)) || seen.has(row.key)) throw new Error('Invalid or duplicate history record');
    seen.add(row.key);
  }
  const sorted = [...rows].sort((a,b) => Date.parse(b.time)-Date.parse(a.time) || a.key.localeCompare(b.key));
  return { rows: sorted.slice((page-1)*size,page*size), more: sorted.length > page*size };
}
