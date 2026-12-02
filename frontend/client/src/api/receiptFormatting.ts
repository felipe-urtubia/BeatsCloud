// Display helpers; never change the original payment evidence.
const genres: Record<string, string> = {'1':'Pop','2':'Rock','3':'Hip-Hop','4':'Electronica','5':'Reggaeton','6':'R&B','7':'Jazz','8':'Metal','9':'Soul'};
export function receiptGenre(value: unknown): string {
  const name = typeof value === 'string' || typeof value === 'number' ? String(value).trim() : '';
  return Object.prototype.hasOwnProperty.call(genres,name) ? genres[name] : /^\d+$/.test(name) || !name ? 'No informado' : name;
}
export function receiptDate(value: string | null | undefined): string {
  if (!value || !Number.isFinite(Date.parse(value))) return 'No disponible';
  const parts = new Intl.DateTimeFormat('es-CL', {timeZone:'America/Santiago',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date(value));
  const get = (type: string) => parts.find(p => p.type === type)?.value ?? '';
  return `${get('day')}/${get('month')}/${get('year')} - ${get('hour')}:${get('minute')}:${get('second')} (Chile)`;
}
export function downloadReceipt(text: string, filename: string) {
  const url = URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url; link.download = filename;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url),1000);
}
// Only the receipt is printed, not the surrounding application or other orders.
export function printReceipt(title: string, text: string) {
  const frame = document.createElement('iframe');
  frame.title = 'Impresion de comprobante';
  frame.style.cssText = 'position:fixed;width:1px;height:1px;bottom:0;right:0;border:0;opacity:0;pointer-events:none';
  document.body.appendChild(frame);
  const doc = frame.contentDocument, win = frame.contentWindow;
  if (!doc || !win) { frame.remove(); throw new Error('No se pudo preparar la impresion.'); }
  doc.title = title;
  const style = doc.createElement('style');
  style.textContent = '@page{margin:18mm}body{font:12pt Arial,sans-serif;color:#161616;margin:0}h1{font-size:20pt}pre{font:11pt Arial,sans-serif;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5}';
  doc.head.appendChild(style);
  const heading = doc.createElement('h1'); heading.textContent = title;
  const body = doc.createElement('pre'); body.textContent = text;
  doc.body.replaceChildren(heading, body);
  win.addEventListener('afterprint', () => frame.remove(), {once:true});
  try { win.focus(); win.print(); } catch (error) { frame.remove(); throw error; }
}
