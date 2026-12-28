// Display the host's structured grants. Never interpret package-supplied icons, paths or
// permission prompts as presentation code. An unknown scope is visible but cannot be enabled.
const nonEmpty = value => typeof value === 'string' && value.trim().length > 0;
const known = (list, values) => Array.isArray(list) && new Set(list).size === list.length && list.every(v => values.includes(v));
export function actionScope(action, t) {
    const kinds = action?.kinds, fields = action?.fields;
    if (!known(kinds, ['app', 'file']) || !kinds.length || !known(fields, ['desktopId', 'path'])
        || (fields.length && (fields.length !== 1 || kinds.length !== 1))
        || (fields.includes('desktopId') && !kinds.includes('app')) || (fields.includes('path') && !kinds.includes('file')))
        return { known: false, text: t('This version of Pentad cannot review this permission.') };
    const usesId = fields.includes('desktopId'), usesPath = fields.includes('path');
    const data = usesPath ? 'Shares the selected file path when used.'
        : usesId ? 'Shares the selected app ID when used.' : 'Shares only the result type.';
    const target = kinds.includes('app') && kinds.includes('file') ? 'Apps and files'
        : kinds.includes('file') ? 'Files' : 'Apps';
    return { known: true, text: t('{targets} · {data}', { targets: t(target), data: t(data) }) };
}

export function backgroundScope(background, t) {
    const seconds = background?.intervalSeconds;
    if (!Number.isSafeInteger(seconds) || seconds < 60 || seconds > 86400)
        return { known: false, text: t('This version of Pentad cannot review this permission.') };
    const interval = seconds % 3600 === 0 ? t('{n} h', { n: seconds / 3600 })
        : seconds % 60 === 0 ? t('{n} min', { n: seconds / 60 }) : t('{n} s', { n: seconds });
    return { known: true, text: t('Every {interval}. No Spotlight selection is shared.', { interval }) };
}

export function itemStatus(item, t) {
    if (item?.reason === 'changed') return t('Package changed. Review permissions again.');
    if (item?.reason === 'invalid') return t('Invalid extension. Its permissions are unavailable.');
    if (item?.reason === 'missing') return t('This extension is no longer installed.');
    if (!item || item.available !== true || !nonEmpty(item.ownerId) || !nonEmpty(item.revision))
        return t('Extension unavailable');
    return '';
}

export function grantError(code, t) {
    switch (code) {
        case 'changed': return t('The extension changed. Refresh and review it again.');
        case 'missing': return t('This extension is no longer installed.');
        case 'invalid': return t('Invalid extension. Its permissions are unavailable.');
        case 'denied': return t('Permission change denied.');
        case 'cancelled': return t('Permission change cancelled.');
        case 'timeout': return t('No response. Refresh to check the saved permission.');
        case 'busy': return t('Another change is in progress. Try again.');
        case 'unavailable': return t('Extension service unavailable');
        default: return t('Could not save this permission. Refresh and try again.');
    }
}
