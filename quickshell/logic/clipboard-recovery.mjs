// A list failure is distinct from an empty search. Keep this vocabulary independent of Qt.
export function clipboardRecovery(reply, watching = false) {
  if (reply?.ok) {
    if (reply.reason !== 'clipboard-empty') return '';
    return reply.watcher === false && !watching ? 'start' : 'empty';
  }
  return ({ 'clipboard-missing': 'missing', 'clipboard-timeout': 'timeout',
    'clipboard-permission': 'permission', denied: 'denied' })[reply?.reason] || 'failed';
}

export function recoveryAction(state, watching = false) {
  if (state === 'missing') return 'setup';
  if (state === 'start' && !watching) return 'start';
  return state && state !== 'denied' ? 'retry' : '';
}
