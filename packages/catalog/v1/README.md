# Pentad catalog v1

`index.json` is the shipped index; `catalog.schema.json` describes its shape.
The strict runtime validators are `quickshell/logic/catalog.mjs` and
`tools/pentad_catalog.py`. The whole file is at most 512 KiB, with at most
1000 entries and unique ids. Bad entries are dropped independently.

Every entry has id, kind, name, summary, author, HTTPS git url, relative folder
path (empty for the root), full reviewed 40-hex commit, SPDX license identifier
and a spotlight boolean. Optional minPentad is a three-part minimum version;
optional icon is a bundled icon name. Spotlight is true only for widgets.
Translation ids are their language codes (including tags such as `pt-BR`); themes and widgets have
matching ids in their downloaded manifests. No scripts, HTML or remote pictures.

Send additions as pull requests, with evidence of a compatible license and a
review of the exact commit and its actual permissions. Listing is not a safety
guarantee. Run `node --test tests/quickshell/catalog.test.mjs`; it rejects zero
commits, duplicate ids and any entry the runtime would drop. Zero seed hashes
are deliberate placeholders and must be replaced before release.

Hosting, cache, consent and installation: [Catalog](../../../docs/development/catalog.md).

## Store in Settings

The existing catalog page is now **Store**. The catalog URL and v1 manifest
format are unchanged. A package is reviewed at its pinned commit, and the
inspection shows its declared widget version and API, slots, execution type,
capabilities and credentials, plus the actual PATH evidence for declared
programs. A missing dependency is not installed silently; no minimum version
is guessed when the catalog does not declare one. A listed QML widget runs
with the user's rights, not in a sandbox. Themes preview their declared accent
and apply separately after installation. The existing managed-file ownership,
consent hash, update, and removal mechanisms still apply.

The Automations filter adds two bundled recipes, `pentad.private-presentation`
(existing automatic Do not disturb rules) and `pentad.low-motion` (motion and
blur options). Each is a frozen v1 list in `quickshell/logic/store-templates.mjs`;
only these IDs select recipes. They are never downloaded or interpreted as
scripts. Review shows the exact old and new values before a single revision-
checked Config write. Undo checks the written revision and refuses to replace
intervening changes; the regular change journal also records each save. The
screen sharing mechanism and critical/important notification policy remain
those of the existing shell. There is no general automation scripting engine,
remote automation installation, community submission service or promise of
full desktop compatibility in this phase.
