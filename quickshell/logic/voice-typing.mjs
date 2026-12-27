const apps = [
  { id: 'handy', name: 'Handy', guide: 'https://github.com/cjpais/Handy#linux-notes' },
  { id: 'voxtype', name: 'Voxtype', guide: 'https://github.com/peteonrails/voxtype#quick-start' },
];

export function choices(status, preferred) {
  const desktops = String(status?.desktop || '').toLowerCase().split(':');
  const tiling = desktops.some(name => ['hyprland', 'sway', 'river', 'niri'].includes(name));
  const graphical = desktops.some(name => ['kde', 'plasma', 'gnome'].includes(name));
  const recommended = tiling ? 'voxtype' : graphical ? 'handy' : '';
  const installed = status?.installed || [];
  const selected = installed.includes(preferred) ? preferred : recommended;
  return apps.map(app => Object.assign({}, app, {
    installed: installed.includes(app.id), recommended: app.id === recommended,
  })).sort((a, b) => Number(b.installed) - Number(a.installed)
    || Number(b.id === selected) - Number(a.id === selected));
}
