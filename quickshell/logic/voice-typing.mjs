const apps = [
  { id: 'handy', name: 'Handy', guide: 'https://github.com/cjpais/Handy#linux-notes' },
  { id: 'voxtype', name: 'Voxtype', guide: 'https://github.com/peteonrails/voxtype/blob/dev/docs/INSTALL.md' },
];

export function choices(status, preferred) {
  const desktops = String(status?.desktop || '').toLowerCase().split(':');
  const tiling = desktops.some(name => ['hyprland', 'sway', 'river', 'niri', 'mangowc'].includes(name));
  const graphical = desktops.some(name => ['kde', 'plasma', 'gnome'].includes(name));
  const recommended = tiling ? 'voxtype' : graphical ? 'handy' : '';
  const installed = status?.ok === false || !Array.isArray(status?.installed) ? [] : status.installed;
  const selected = installed.includes(preferred) ? preferred : recommended;
  return apps.map(app => {
    const details = status?.providers?.[app.id];
    const state = !installed.includes(app.id) ? 'missing' : details?.state || 'unknown';
    const option = status?.ok === true && status.install?.[app.id];
    const method = ['repo', 'terminal', 'aur'].includes(option?.method) ? option.method : '';
    const packageName = typeof option?.package === 'string' && /^[a-z0-9][a-z0-9._+-]{0,127}$/.test(option.package) ? option.package : '';
    const canInstall = state === 'missing' && !!method && !!packageName;
    return Object.assign({}, app, {
      installed: installed.includes(app.id), recommended: app.id === recommended, state,
      service: details?.service === true, configure: app.id === 'handy' || details?.configure === true,
      installMethod: canInstall ? method : '', installPackage: canInstall ? packageName : '',
      installReason: typeof option?.reason === 'string' ? option.reason : '', canInstall,
      available: state === 'available', binding: details?.binding || '', bindingSource: details?.bindingSource || '',
    });
  }).sort((a, b) => Number(b.installed) - Number(a.installed)
    || Number(b.id === selected) - Number(a.id === selected));
}

// Auto can choose another available provider, but never silently override an explicit preference.
export function activeProvider(status, preferred) {
  if (!status || status.ok !== true || preferred === 'off') return '';
  const options = choices(status, preferred);
  if (preferred && preferred !== 'auto') return options.find(app => app.id === preferred && app.available)?.id || '';
  return options.find(app => app.available)?.id || '';
}
