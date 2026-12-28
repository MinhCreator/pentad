# Studio card v1 (data only)

This is a portable visual design, not an executable widget package. The envelope
uses `manifest` metadata (ID, name, version and widget API version), but is not a
normal SDK manifest: an entry/controller, dependencies, capabilities, credentials,
network sources or arbitrary code are forbidden. The canonical strict validator
is `quickshell/logic/studio-card-contract.mjs`, shared with the web editor.
`card.schema.json` describes the four supported block types. The runtime also
checks UTF-8 byte limit (16 KiB), trimmed UTF-16 lengths and malformed Unicode.

Use Settings → Widgets → Studio → Choose file to preview the actual native card
with Geist and the local clock before adding it. Every import adds one instance
of the bundled `pentad.studio-card` renderer to the right menu, after existing
widgets, up to the normal nine-widget section limit. Add and Undo use the normal
revision-checked Config store; the change journal records the save, and Undo
refuses intervening layout changes. Remove or reorder through ordinary Widgets.

```
pentad studio preview downloaded-card.json
pentad studio apply downloaded-card.json --confirm
pentad studio undo --confirm
```

Only text, clock, date and a manual integer meter can be rendered. The meter is
static user content, not telemetry; calendar time is local. Nothing is fetched,
installed, executed, or uploaded. The card's text is explicitly authored data;
avoid entering private information in designs you intend to publish. The old
layout export and public desktop setup formats intentionally omit Studio cards
and their design text. Web authoring and local export are independent of any
future reviewed catalog submission API.
