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
