import test from 'node:test';
import assert from 'node:assert/strict';
import { gameRecapInks } from '../../quickshell/logic/game-recap-palette.mjs';
import { resolveTheme, contrastLc, contrastLevels, isHexColor } from '../../quickshell/logic/theme.mjs';

for (const appearance of ['light', 'dark']) {
  for (const accent of ['#869677', '#648AA6', '#BE4C6A', '#6145A8', '#777777', '#CBE32B']) {
    test(`recap's two editorial inks fit ${appearance} ${accent}`, () => {
      const tokens = resolveTheme({ appearance, accent, palette: 'own', fontFamily: 'Geist', reducedMotion: true });
      const inks = gameRecapInks(tokens);
      assert.notEqual(inks.week, inks.recap);
      for (const color of Object.values(inks)) {
        assert.ok(isHexColor(color));
        assert.ok(contrastLc(color, tokens.surfaceRaised) >= contrastLevels.body, color);
      }
    });
  }
}
