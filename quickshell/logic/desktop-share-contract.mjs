// Public, browser-safe v1 contract. No services, config, network or filesystem dependencies.
export const format = 'pentad-desktop';
export const version = 1;
export const fonts = Object.freeze(['Geist', 'Noto Sans', 'DejaVu Sans', 'Liberation Sans', 'Sans Serif']);
export const modules = Object.freeze({
  'pentad.activity': ['center'], 'pentad.audio-mixer': ['left', 'right', 'right-menu'],
  'pentad.clock': ['left', 'right', 'right-menu'], 'pentad.focus': ['left', 'right'],
  'pentad.pinned-tiles': ['left', 'right'], 'pentad.player': ['center', 'right-menu'],
  'pentad.shelf': ['left', 'right'], 'pentad.status': ['left', 'right'],
  'pentad.telemetry': ['left', 'right', 'right-menu'], 'pentad.tools': ['left', 'right'],
  'pentad.tray': ['left', 'right'], 'pentad.weather': ['left', 'right', 'right-menu'],
  'pentad.work': ['left', 'right'], 'pentad.workspaces': ['right-menu'],
});
// These are the sizes the built-in widgets actually draw, not the generic
// layout slot sizes. A fixed-size widget must omit size.
export function sizeOptions(moduleId, zone) {
  if (moduleId === 'pentad.weather' && ['left', 'right'].includes(zone))
    return ['icon', 'label', 'full'];
  if (['pentad.clock', 'pentad.telemetry'].includes(moduleId) && zone === 'right-menu')
    return ['icon', 'row', 'tile'];
  if (moduleId === 'pentad.player' && zone === 'center') return ['XXL'];
  return [];
}
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
const exact = (value, keys, required = keys) => object(value)
  && Object.keys(value).every(key => keys.includes(key)) && required.every(key => own(value, key));
const enums = values => value => values.includes(value);
const integer = (low, high) => value => Number.isInteger(value) && low <= value && value <= high;
const boolean = value => typeof value === 'boolean';
export const layoutFields = Object.freeze({
  barHeight: integer(28, 40), barEdge: enums(['top', 'bottom', 'left', 'right']),
  barAutoHide: boolean, barTransparent: boolean, showActiveTitle: boolean,
  showWorkspaces: boolean, showSeconds: boolean, clockLayout: enums(['stacked', 'emphasis', 'inline']),
  clockSize: integer(14, 22), clockFormat: enums(['24h', '12h']),
  clockDate: enums(['day-month', 'month-day', 'hidden']), trayIcons: enums(['soft', 'color', 'monochrome']),
  showBatteryPercent: boolean, showDeviceBattery: boolean, workspaceCount: integer(1, 8),
});
const frameFields = {
  margin: enums([0, 4, 8, 12, 16]), padding: enums([0, 4, 8, 12]),
  background: enums(['none', 'subtle', 'solid']),
};
const nameOK = value => typeof value === 'string' && value === value.trim() && value.length >= 1 && value.length <= 64
  && !/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(value);
const frameKeys = Object.keys(frameFields);
export const layoutKeys = Object.keys(layoutFields);
const themeKeys = ['appearance', 'accent', 'motionStyle', 'fontFamily'];
const fail = reason => ({ ok: false, reason });
const openZoneIds = Object.freeze(['left', 'center', 'right', 'right-menu']);
const isHexColor = value => typeof value === 'string' && /^#[a-f0-9]{6}$/i.test(value);
export function parseDesktop(value) {
  if (!exact(value, ['format', 'version', 'name', 'theme', 'layout'])
      || value.format !== format || value.version !== version || !nameOK(value.name))
    return fail('invalid-desktop');
  const theme = value.theme, layout = value.layout;
  if (!exact(theme, themeKeys, themeKeys.slice(0, 3))
      || !['dark', 'light', 'auto'].includes(theme.appearance)
      || !isHexColor(theme.accent) || !['jelly', 'smooth'].includes(theme.motionStyle)
      || (own(theme, 'fontFamily') && !fonts.includes(theme.fontFamily))) return fail('invalid-theme');
  if (!exact(layout, layoutKeys.concat(['zones'])) || !layoutKeys.every(key => layoutFields[key](layout[key]))
      || !exact(layout.zones, openZoneIds)) return fail('invalid-layout');
  for (const zone of openZoneIds) {
    const list = layout.zones[zone];
    const seen = new Set();
    if (!Array.isArray(list) || list.length > 9) return fail('invalid-layout');
    for (const item of list) {
      if (!exact(item, ['moduleId', 'size', 'frame'], ['moduleId'])
          || typeof item.moduleId !== 'string' || !own(modules, item.moduleId) || !modules[item.moduleId].includes(zone)
          || seen.has(item.moduleId)) return fail('invalid-widget');
      seen.add(item.moduleId);
      const sizes = sizeOptions(item.moduleId, zone);
      if (own(item, 'size') && !sizes.includes(item.size)) return fail('invalid-size');
      if (own(item, 'frame') && (!exact(item.frame, frameKeys, [])
          || !Object.keys(item.frame).length || !Object.keys(item.frame).every(key => frameFields[key](item.frame[key]))))
        return fail('invalid-frame');
    }
  }
  return { ok: true, file: JSON.parse(JSON.stringify(value)) };
}
