// Public, versioned contribution points. A new point needs a real host, context projection
// and trust review; an arbitrary string can never register itself as a system hook.
export const resultPoint = 'spotlight.result';
export const backgroundId = '@background';
// The registry describes *implemented* host points. New surfaces add their own kinds and
// disclosure policy here and a matching native handler; legacy widgets need no migration.
export const pointContracts = Object.freeze({
    [resultPoint]: Object.freeze({ fields: Object.freeze({app:'desktopId', file:'path'}) })
});
export const supportedPoints = Object.freeze(Object.keys(pointContracts));
const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
const plain = o => !!o && typeof o === 'object' && !Array.isArray(o);
const keys = (o, allowed) => plain(o) && Object.keys(o).every(k=>allowed.includes(k));
const label = s => typeof s === 'string' && s === s.trim() && s.length > 0 && s.length <= 64 && !/[<>\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/.test(s);
const symbol = s => typeof s === 'string' && /^[a-z][a-z0-9-]{0,47}$/.test(s) && !own(Object.prototype,s);
const kinds = Object.freeze(Object.keys(pointContracts[resultPoint].fields));
const workerPath = s => typeof s === 'string' && s.length <= 100 && /^[A-Za-z0-9_][A-Za-z0-9_-]*\.py$/.test(s);
export const validOwner = s => typeof s === 'string' && s.length <= 100 && /^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$/.test(s)
    && s !== 'pentad' && !s.startsWith('pentad.') && !own(Object.prototype,s);
export function contributionErrors(m) {
    const c = m.contributes;
    if (!validOwner(m.id) || !label(m.name) || typeof m.version !== 'string' || m.version.length > 80) return ['Invalid extension owner, name or version'];
    if (!keys(c,['apiVersion','worker','hooks','background']) || c.apiVersion !== 1 || !workerPath(c.worker))
        return ['contributes requires version 1 and one local .py worker'];
    const h = c.hooks === undefined ? {} : c.hooks;
    if (!keys(h,supportedPoints)) return ['Unsupported extension hook'];
    const actions = own(h,resultPoint) ? h[resultPoint] : [];
    if (!Array.isArray(actions) || actions.length > 8 || (!actions.length && !own(c,'background')))
        return ['An extension needs 1–8 actions or a background job'];
    const ids = new Set();
    for (const a of actions) {
        if (!keys(a,['id','title','icon','kinds','fields']) || !symbol(a.id) || ids.has(a.id) || !label(a.title)
            || (own(a,'icon') && !symbol(a.icon)) || !Array.isArray(a.kinds) || !a.kinds.length || a.kinds.length > 2
            || new Set(a.kinds).size !== a.kinds.length || !a.kinds.every(k=>kinds.includes(k))) return ['Invalid or duplicate Spotlight action'];
        const fields = own(a,'fields') ? a.fields : [];
        if (!Array.isArray(fields) || fields.length > 1 || (fields.length && (a.kinds.length !== 1
            || fields[0] !== pointContracts[resultPoint].fields[a.kinds[0]]))) return ['Unsupported result context fields'];
        ids.add(a.id);
    }
    if (own(c,'background') && (!keys(c.background,['title','intervalSeconds']) || !label(c.background.title)
        || !Number.isInteger(c.background.intervalSeconds) || c.background.intervalSeconds < 60 || c.background.intervalSeconds > 86400))
        return ['Background work requires a title and an interval from 60 to 86400 seconds'];
    return [];
}
export function headlessErrors(m) {
    if (!keys(m,['$schema','kind','id','name','version','apiVersion','contributes']) || m.apiVersion !== 1 || (own(m,'$schema') && typeof m.$schema !== 'string'))
        return ['Headless extensions cannot declare widget UI, controllers or unrestricted services'];
    return contributionErrors(m);
}
// Never return the package object, worker path, command, full result, or current query.
export function actionsFor(items, point, kind) {
    if (!own(pointContracts,point) || !own(pointContracts[point].fields,kind)) return [];
    const result = [];
    for (const p of items) {
        if (!p.available) continue;
        for (const a of p.actions) {
            if (a.enabled && a.kinds.includes(kind)) result.push({ownerId:p.ownerId, ownerName:p.title, actionId:a.id,
                title:a.title, icon:a.icon, revision:p.revision, fields:a.fields.slice()});
        }
    }
    return result;
}
export function projectContext(a, context) {
    if (!plain(context) || !a || !a.kinds.includes(context.kind)) return null;
    const out = {kind: context.kind};
    for (const field of a.fields) {
        const value = context[field];
        if (typeof value !== 'string' || /[\u0000-\u001f\u007f]/.test(value)) return null;
        if (field === 'desktopId') {
            if (value.length > 255 || !/^[a-zA-Z0-9_][a-zA-Z0-9_.+-]*\.desktop$/.test(value)) return null;
        } else if (field === 'path') {
            if (value.length > 4096 || !value.startsWith('/') || value.startsWith('//')) return null;
        } else return null;
        out[field] = value;
    }
    return out;
}
