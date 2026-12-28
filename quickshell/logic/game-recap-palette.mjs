import { hexToOklch, oklchToHex, clamp } from './oklab.mjs';
import { isHexColor, pentadAccent, palettes, raisedOn, deepenedOn, contrastLevels } from './theme.mjs';

// The current-week counter and completed-week postcard have their own editorial inks.
// Derive them from the user's hue, not a second fixed theme. Keep them within sRGB and
// readable on the host's actual raised surface in light and dark appearances.
export function gameRecapInks(tokens = {}) {
  const seed = isHexColor(tokens.accent) ? tokens.accent : pentadAccent;
  const surface = isHexColor(tokens.surfaceRaised) ? tokens.surfaceRaised : palettes.dark.surfaceRaised;
  const [, chroma, hue] = hexToOklch(seed);
  const [, , fallbackHue] = hexToOklch(pentadAccent);
  const baseHue = chroma > 0.015 ? hue : fallbackHue;
  const dark = hexToOklch(surface)[0] < 0.6;
  const richer = clamp(chroma * 1.4, 0.13, 0.18);
  function ink(offset) {
    const color = oklchToHex(dark ? 0.78 : 0.43, richer, baseHue + offset * Math.PI / 180);
    return dark ? raisedOn(color, [surface], contrastLevels.body) : deepenedOn(color, surface, contrastLevels.body);
  }
  return { week: ink(55), recap: ink(145) };
}

// A weekly editorial is deliberately not another accent-tinted settings surface. Keep the
// violet / peach illustration identity recognizable and let the user's theme gently steer
// its hue and contrast. The palette is scoped to the story, ledger, and exported picture.
export function gameStoryPalette(tokens = {}) {
  const seed = isHexColor(tokens.accent) ? tokens.accent : pentadAccent;
  const surface = isHexColor(tokens.surfaceRaised) ? tokens.surfaceRaised : palettes.dark.surfaceRaised;
  const [lightness] = hexToOklch(surface);
  const [, chroma, hue] = hexToOklch(seed);
  const [, , fallbackHue] = hexToOklch(pentadAccent);
  const shift = chroma > 0.015 ? clamp(Math.atan2(Math.sin(hue - fallbackHue), Math.cos(hue - fallbackHue)) * 0.10, -0.15, 0.15) : 0;
  const dark = lightness < 0.6;
  const tint = (L, C, h) => oklchToHex(L, C, h * Math.PI / 180 + shift);
  const canvas = tint(dark ? 0.145 : 0.978, 0.006, 275);
  const violet = tint(dark ? 0.58 : 0.60, 0.235, 280);
  const peach = tint(dark ? 0.80 : 0.72, 0.132, 43);
  const chart = tint(dark ? 0.72 : 0.54, 0.16, 280);
  const today = dark ? peach : tint(0.55, 0.14, 43);
  const ink = (color) => dark ? raisedOn(color, [canvas], contrastLevels.body) : deepenedOn(color, canvas, contrastLevels.body);
  const foreground = tint(dark ? 0.975 : 0.19, 0.008, 270);
  const tileInk = tint(0.16, 0.015, 280), buttonInk = tint(0.16, 0.015, 43);
  return {
    canvas, foreground, violet, peach, chart, today,
    trend: ink(peach), muted: ink(tint(dark ? 0.78 : 0.49, 0.01, 270)),
    divider: tint(dark ? 0.44 : 0.75, 0.015, 270),
    tile: raisedOn(tint(dark ? 0.75 : 0.69, 0.15, 280), [tileInk], contrastLevels.content),
    buttonFill: raisedOn(peach, [buttonInk], contrastLevels.content),
    tileInk, buttonInk,
    quietFill: tint(dark ? 0.25 : 0.91, 0.01, 270),
  };
}
