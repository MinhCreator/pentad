// Spotlight's local file-query grammar. No command, provider, or URL interpolation.
// A structured query is a different intent: it must never be ranked by another source.
export const MAX_FILTER_QUERY = 256;
export const filterExamples = Object.freeze([
  { key: 'kind', example: 'kind:pdf', label: 'File type', hint: 'PDF, image, video, audio, folder, archive, text, document' },
  { key: 'ext', example: 'ext:png,jpg', label: 'Extension', hint: 'Extensions separated by commas' },
  { key: 'name', example: 'name:"summer trip"', label: 'File name', hint: 'Exact phrase in the file name' },
  { key: 'in', example: 'in:Downloads', label: 'Folder', hint: 'Folder inside your home directory' },
  { key: 'modified', example: 'modified:today', label: 'Modified', hint: 'Today, yesterday, week, YYYY-MM-DD or date range' },
  { key: 'size', example: 'size:>100MB', label: 'File size', hint: 'Use >, >=, <, <= or = with a size' },
  { key: 'exclude', example: 'kind:image -draft', label: 'Exclude', hint: 'Exclude a word or negate a filter' },
]);
const aliases = { type: 'kind', extension: 'ext', folder: 'in', path: 'in', date: 'modified', mtime: 'modified' };
const kinds = { files: 'file', file: 'file', folders: 'folder', folder: 'folder', directory: 'folder', directories: 'folder', images: 'image', image: 'image', picture: 'image', pictures: 'image', photo: 'image', photos: 'image', video: 'video', videos: 'video', audio: 'audio', music: 'audio', pdf: 'pdf', pdfs: 'pdf', archive: 'archive', archives: 'archive', text: 'text', code: 'text', document: 'document', documents: 'document', other: 'other' };
const units = { b: 1, kb: 1000, mb: 1000000, gb: 1000000000, tb: 1000000000000, kib: 1024, mib: 1048576, gib: 1073741824, tib: 1099511627776 };
function own(table, key) { return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : undefined; }
function tokenize(source) {
  const tokens = [];
  let value = '', quote = false, started = false;
  for (let i = 0; i < source.length; i++) {
    const c = source[i];
    if (c === '"') { quote = !quote; started = true; continue; }
    if (c === '\\' && quote && source[i + 1] === '"') { value += source[++i]; continue; }
    if (/\s/.test(c) && !quote) {
      if (started || value) tokens.push(value);
      value = ''; started = false;
    } else { value += c; started = true; }
  }
  if (started || value) tokens.push(value);
  return { tokens, unclosed: quote };
}
function day(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const year = Number(m[1]), month = Number(m[2]), date = Number(m[3]);
  if (year < 1970 || year > 9998) return null;
  const d = new Date(year, month - 1, date);
  if (d.getFullYear() !== year || d.getMonth() !== month - 1 || d.getDate() !== date) return null;
  return d;
}
function step(date, days) { const result = new Date(date.getTime()); result.setDate(result.getDate() + days); return result.getTime(); }
function dateRange(key, value, now) {
  const base = new Date(now); base.setHours(0, 0, 0, 0);
  const word = value.toLowerCase();
  if (key === 'before' || key === 'after') {
    const d = day(value); if (!d) return null;
    return key === 'before' ? { max: d.getTime() } : { min: d.getTime() };
  }
  if (word === 'today') return { min: base.getTime(), max: step(base, 1) };
  if (word === 'yesterday') return { min: step(base, -1), max: base.getTime() };
  if (word === 'week') return { min: step(base, -6), max: step(base, 1) };
  const parts = value.split('..');
  if (parts.length > 2) return null;
  const first = day(parts[0]), last = day(parts[1] || parts[0]);
  if (!first || !last || last.getTime() < first.getTime()) return null;
  return { min: first.getTime(), max: step(last, 1) };
}
export function parseFileQuery(query, now = Date.now()) {
  const source = typeof query === 'string' ? query.trim() : '';
  // Ordinary queries, URLs and explicit modes retain their existing semantics.
  const explicit = /(?:^|\s)-?[a-zA-Z][a-zA-Z0-9_-]*:(?!\/\/)/.test(source) || /(?:^|\s)"/.test(source) || /(?:^|\s)-[^\s-]/.test(source);
  if (!explicit || /^[=?>:]|^cb(?:\s|$)|^ask(?:\s|:|$)|^\//i.test(source)) return { local: false };
  const invalid = (key = '') => ({ local: true, ok: false, key });
  if (source.length > MAX_FILTER_QUERY || /[\u0000-\u001f\u007f]/.test(source)) return invalid();
  const parsed = tokenize(source);
  if (parsed.unclosed) return Object.assign(invalid(), { unclosed: true });
  if (!parsed.tokens.length || parsed.tokens.length > 16) return invalid();
  const filters = [];
  for (let term of parsed.tokens) {
    const negate = term.startsWith('-') && term.length > 1;
    if (negate) term = term.slice(1);
    const m = /^([a-zA-Z][a-zA-Z0-9_-]*):(.*)$/.exec(term);
    let key = m ? m[1].toLowerCase() : 'term';
    let value = m ? m[2] : term;
    key = own(aliases, key) || key;
    if (!value || value.length > 192) return invalid(key);
    if (key === 'kind') {
      value = own(kinds, value.toLowerCase()); if (!value) return invalid(key);
    } else if (key === 'ext') {
      value = value.toLowerCase().split(',').map(part => part.replace(/^\./, ''));
      if (!value.length || value.length > 12 || value.some(part => !/^[a-z0-9][a-z0-9+_-]{0,15}$/.test(part))) return invalid(key);
    } else if (key === 'size') {
      const s = /^(>=|<=|>|<|=)?(\d+(?:\.\d+)?)\s*(b|kb|mb|gb|tb|kib|mib|gib|tib)?$/i.exec(value);
      if (!s) return invalid(key);
      const bytes = Math.round(Number(s[2]) * units[(s[3] || 'b').toLowerCase()]);
      if (!Number.isSafeInteger(bytes) || bytes < 0) return invalid(key);
      value = { op: s[1] || '=', bytes };
    } else if (['modified', 'before', 'after'].includes(key)) {
      value = dateRange(key, value, now); if (!value) return invalid(key);
      key = 'modified';
    } else if (key === 'in') {
      value = value.replace(/^~\//, '').replace(/\/$/, '');
      if (!value || value.startsWith('/') || value.split('/').some(part => !part || part.startsWith('.') || part === 'node_modules' || part === '__pycache__')) return invalid(key);
    } else if (key !== 'name' && key !== 'term') return invalid(key);
    filters.push({ key, value, negate });
  }
  return { local: true, ok: true, filters };
}

// A lone slash is the discoverable menu (absolute paths with more characters remain ordinary).
// `/ kind` is a search inside the menu, not a local filesystem query.
export function filterMenu(query) { return /^\s*\/(?:\s.*)?$/.test(query); }
export function assistantText(query) {
  const match = /^\s*ask(?::|\s|$)(.*)$/i.exec(query);
  return match ? match[1].trim() : null;
}
export function filterSuggestionEntries(query) {
  const menu = filterMenu(query), parsed = parseFileQuery(query);
  if (!menu && (!parsed.local || parsed.ok)) return [];
  const needle = menu ? query.trim().slice(1).trim().toLowerCase() : '';
  const key = parsed.key || '';
  const extras = [
    { key: 'ask', example: 'ask: ', label: 'Ask Pentad', hint: 'Open a question draft in chat' },
    { key: 'commands', example: '> ', label: 'Commands', hint: 'Find built-in actions and settings' },
    { key: 'calculator', example: '= ', label: 'Calculator', hint: 'Evaluate an expression locally' },
    { key: 'clipboard', example: 'cb ', label: 'Clipboard', hint: 'Search clipboard history' },
  ];
  const kindsList = ['pdf', 'image', 'video', 'audio', 'folder', 'document', 'archive', 'text'].map(kind => Object.assign({}, filterExamples[0], { example: 'kind:' + kind }));
  const dates = ['today', 'yesterday', 'week', '2026-01-01..2026-01-31'].map(value => Object.assign({}, filterExamples[4], { example: 'modified:' + value }));
  let entries = key === 'kind' ? kindsList : key === 'modified' || key === 'before' || key === 'after' ? dates : filterExamples.slice();
  if (menu) entries = entries.concat(extras);
  else entries = entries.filter(entry => entry.key === key).concat(entries.filter(entry => entry.key !== key));
  if (menu && needle) entries = entries.filter(e => (e.key + ' ' + e.label + ' ' + e.example).toLowerCase().includes(needle));
  // When the final token is incomplete, replace just that token. An early invalid
  // token or unmatched quote cannot be safely patched; show standalone examples instead.
  const source = query.trim();
  const tail = /(^|\s)(-?[a-zA-Z][a-zA-Z0-9_-]*:)[^\s"]*$/.exec(source);
  const prefix = !menu && !parsed.unclosed && tail && parseFileQuery(source.slice(0, tail.index)).ok !== false
    ? source.slice(0, tail.index).trim() : '';
  return entries.map(e => Object.assign({}, e, { query: prefix && (e.key === key || key === 'before' || key === 'after') ? prefix + ' ' + e.example : e.example }));
}
