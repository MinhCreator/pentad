# Pentad public desktop setup v1

A public desktop setup is different from the private backup format. The file is
a JSON object (format: pentad-desktop, version: 1). It contains a name,
appearance, an explicit color, motion style, optionally a known public font,
bar geometry and the four editable sections of built-in widgets. The schema
is desktop.schema.json; quickshell/logic/desktop-share-contract.mjs also
checks semantic restrictions, such as duplicate widgets in a section.

No app or device names, network endpoints, paths, wallpaper assets, account
details, secrets, location, window titles, clipboard, history, screenshots,
custom widget settings or widget sources are exported. The name is explicitly
chosen by the user. Nothing in this format downloads, installs or runs code.

In Pentad: Settings → Wallpaper & appearance → Share desktop. Export saves a
local JSON file in your home directory (nothing is uploaded). Choose a setup
file to review its appearance and widgets, then Apply. Undo is available for
the last setup in this running shell if the target documents have not changed.
The change journal also records successful writes.

From a terminal, with Pentad running:

```sh
pentad desktop export --name 'My desktop' > pentad-desktop.json
pentad desktop preview pentad-desktop.json
pentad desktop apply pentad-desktop.json --confirm
pentad desktop undo --confirm
```

The preview command does not write. The apply command requires explicit
confirmation and uses revision-checked Config writes; it reports the final
receipt, not just acceptance into a queue. A conflict does not overwrite later
changes. If the second write fails, the first is reverted only against its
exact saved revision; an unsafe compensation reports partial. This is not
a crash-atomic multi-file transaction. When the shell is unavailable, the
request fails instead of editing configuration behind its back.

The color becomes the recipient's own color (no wallpaper path travels).
Unsupported fonts stay unchanged. Local accessibility choices, independently
installed widgets, app integrations, widget data and unrelated settings remain
local. Wide sections draw in their compositor slot order; an impossible or
full arrangement fails rather than silently dropping a requested widget.
