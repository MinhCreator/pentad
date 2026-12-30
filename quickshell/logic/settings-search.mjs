import { orEnglish } from './i18n.mjs';

const normalize = (value) => String(value).normalize('NFKC').toLocaleLowerCase().replace(/[’'ʼ]/g, '');

const queryWords = query => normalize(query).trim().split(/\s+/);
const matchesWords = (words, haystack) => words.every(word => haystack.includes(word));

export function matches(query, text) {
    const haystack = normalize(text);
    return matchesWords(queryWords(query), haystack);
}

const extraWords = (t, id) => typeof t.keywords === 'function' ? t.keywords(id) : [];
const labelWords = (t, label, args, list) => [label, label === undefined ? '' : t.text(label, args), ...(list ?? []),
    ...(list ?? []).map(word => t.text(word))];

function hitFor(page, section, item) {
    const hit = { pageId: page.id, sectionId: section.id, key: item.key, label: item.label };
    if (item.labelArgs !== undefined) hit.labelArgs = item.labelArgs;
    if (section.tab !== undefined) hit.tabId = section.tab;
    return hit;
}

// Matches the English label and keywords, their translation by `tr` (services.i18n) and the
// catalog's extra keywords. Hits carry the English label; the view translates it.
export function search(pages, query, tr) {
    const trimmed = String(query ?? '').trim();
    if (trimmed === '') return [];
    const terms = queryWords(trimmed);
    const t = orEnglish(tr);
    const results = [];
    for (const page of pages) {
        const pageText = [...labelWords(t, page.label, page.labelArgs, page.keywords), ...extraWords(t, 'page:' + page.id)];
        for (const section of page.sections ?? []) {
            for (const item of section.items ?? []) {
                const text = [...pageText, ...labelWords(t, item.label, item.labelArgs, item.keywords), ...extraWords(t, 'item:' + item.key)].join(' ');
                if (matchesWords(terms, normalize(text))) {
                    results.push(hitFor(page, section, item));
                }
            }
        }
    }
    return results;
}

// The few hits worth showing outside Settings (the left panel's search): settings whose own name or
// keywords match come first, then those found only through their page or section, in catalog order.
export function bestHits(pages, query, tr, limit = 4) {
    const t = orEnglish(tr);
    const terms = queryWords(String(query ?? ''));
    const items = new Map();
    for (const page of pages)
        for (const section of page.sections ?? [])
            for (const item of section.items ?? []) items.set(item.key, item);
    const own = hit => {
        const item = items.get(hit.key);
        if (!item) return 1;
        const words = [item.label, t.text(item.label, item.labelArgs), ...(item.keywords ?? []),
            ...(item.keywords ?? []).map(word => t.text(word)),
            ...(typeof t.keywords === 'function' ? t.keywords('item:' + item.key) : [])];
        return matchesWords(terms, normalize(words.join(' '))) ? 0 : 1;
    };
    return search(pages, query, tr)
        .map((hit, index) => ({ hit, index, rank: own(hit) }))
        .sort((a, b) => a.rank - b.rank || a.index - b.index)
        .slice(0, limit)
        .map(entry => entry.hit);
}

// A search view owns this disposable catalog index while it has a query. Rebuild whenever the
// catalog/translator changes; do not retain query text or assume a language stays the same.
export function compileSearch(pages, tr) {
    const t = orEnglish(tr);
    const entries = [];
    const ownByKey = new Map();
    for (const page of pages) {
        const pageText = [...labelWords(t, page.label, page.labelArgs, page.keywords), ...extraWords(t, 'page:' + page.id)];
        for (const section of page.sections ?? []) {
            for (const item of section.items ?? []) {
                const own = [...labelWords(t, item.label, item.labelArgs, item.keywords), ...extraWords(t, 'item:' + item.key)];
                // The old ranker uses the last occurrence of a key and calls text(undefined) for
                // a missing label. Preserve those semantics, even for an injected test catalog.
                const rank = item.label === undefined ? own.slice() : own;
                if (item.label === undefined) rank[1] = t.text(item.label, item.labelArgs);
                ownByKey.set(item.key, normalize(rank.join(' ')));
                entries.push({ text: normalize([...pageText, ...own].join(' ')), hit: hitFor(page, section, item) });
            }
        }
    }
    for (const entry of entries) entry.own = ownByKey.get(entry.hit.key);
    return entries;
}

export function searchCompiled(index, query) {
    const trimmed = String(query ?? '').trim();
    if (!trimmed) return [];
    const terms = queryWords(trimmed);
    const results = [];
    for (const entry of index)
        if (matchesWords(terms, entry.text)) results.push(Object.assign({}, entry.hit));
    return results;
}

export function bestHitsCompiled(index, query, limit = 4) {
    const trimmed = String(query ?? '').trim();
    if (!trimmed || limit === 0) return [];
    const terms = queryWords(trimmed);
    const ownTerms = queryWords(String(query ?? ''));
    const own = [], inherited = [];
    // Only the two rank buckets exist. Keep the same stable catalog order; a normal positive
    // integer limit lets us stop as soon as the highest-priority bucket is full.
    const bounded = Number.isInteger(limit) && limit > 0;
    for (const entry of index) {
        if (!matchesWords(terms, entry.text)) continue;
        if (matchesWords(ownTerms, entry.own)) {
            own.push(entry.hit);
            if (bounded && own.length >= limit) break;
        } else if (!bounded || inherited.length < limit) inherited.push(entry.hit);
    }
    return own.concat(inherited).slice(0, limit).map(hit => Object.assign({}, hit));
}
