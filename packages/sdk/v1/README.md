# Pentad Developer SDK v1

The developer CLI loads the same canonical **manifest and Studio data validators**
as Pentad. It never imports a widget's QML/JavaScript, starts a helper declared
by a widget, installs dependencies, extracts a package or accesses the network.
Metadata validation is **not a security audit**. Widget API v1 QML is unsandboxed
and executes with the user's permissions when loaded into the shell. Read the
source and trust the exact version before installing it; `--safe-mode` disables
external widgets. Studio cards are a separate restricted data format with no
executable entry, permissions, scripts or external data source.

## Start a real widget

Install Node.js 20+ for these optional developer commands (ordinary Pentad use
requires no Node). In a working Pentad checkout, `./scripts/pentad sdk` works the
same as `pentad sdk` from an installed release carrying this SDK.

```sh
pentad sdk init widget ./greeting --id example.greeting --name Greeting
pentad sdk validate ./greeting
pentad sdk pack ./greeting ./greeting.tar
pentad sdk inspect ./greeting.tar
```

The scaffold is the shipped, working Greeting widget: a greeting, editable name,
optional wave count, a button, and five required host properties. It uses no
external capabilities. SDK `init` refuses existing paths. `validate`/`inspect`
report the manifest version, API, placement slots/sections, settings keys,
declared capability/credential **names**, required programs, tool execution type,
Spotlight source IDs, file SHA-256 hashes and trust warning. Inspecting proves no
source behavior or dependency availability. New widgets must declare `pentads`
and `apiVersion: 1`; runtime accepts legacy manifests without pentads but SDK
expects the current convention. See [Widget API v1](../../widget-api/v1/README.md),
[Create a widget](../../../docs/development/create-a-widget.md),
[manifest JSON Schema](../../widget-api/v1/manifest.schema.json) and
[TypeScript contracts](../../widget-api/v1/contracts.d.ts).

The deterministic uncompressed `.tar` package is a **review artifact**, not an
installer or catalog entry. It contains ordinary files only (no symlinks, hard
links, devices, special mode bits, hidden paths or likely secret-key
files), with sorted names, normalized owner/time/mode, 100-byte ASCII relative
path names, 2,000 files, 5 MiB per file, 256 KiB manifest and 20 MiB payload limit.
The SDK's `inspect` reads regular tar entries without extracting anything. It
rejects corrupt headers, invalid paths, links, duplicate paths and oversized
archives. It is intentionally stricter than the runtime widget file tree. It
cannot reliably detect every secret in a file; keep credentials and private
material outside the widget project. Pack output must not already exist and
must be outside the input directory.

To try **your own reviewed** widget, copy its folder to a new directory under
`$XDG_CONFIG_HOME/pentad/plugins` (defaults to `~/.config/pentad/plugins`). Then
open Settings → Widgets and explicitly place the widget. Do not copy untrusted
widget folders: loading QML is code execution. A remote widget is installed
through the existing Git source inspector or reviewed Store entry, not by
extracting a SDK tar. A Store addition uses the existing
[catalog v1](../../catalog/v1/README.md) with its pinned commit, license and
inspection/permission flow; no automatic publication is provided.

## Start a headless extension

    pentad sdk init extension ./example.hello --id example.hello --name "Hello extension"

This creates an offline, no-op action and a separately opt-in silent background tick. The same
validate, pack and inspect commands work for extensions and widgets with contributions.
See [Create an extension](../../../docs/development/create-an-extension.md) for installing,
enabling and handling events without a visible widget.

## Start a safe Studio card

```sh
pentad sdk init studio ./card.json --id studio.first-card --name 'First card'
pentad sdk validate ./card.json
pentad sdk pack ./card.json ./card-reviewed.json
pentad sdk inspect ./card-reviewed.json
pentad studio preview ./card-reviewed.json
pentad studio apply ./card-reviewed.json --confirm
```

Studio's `pack` writes canonical JSON (not a tar) accepted by the same native
renderer and browser editor. It has only the documented text, clock, date and
manual meter blocks; the preview/apply commands require the running shell.
The SDK alone needs no running shell or display. See [Studio card v1](../../studio/v1/README.md)
and [schema](../../studio/v1/card.schema.json). [Desktop setup v1](../../desktop/v1/README.md)
is for a complete portable theme/layout, not widget code or Studio card contents.

## Core is a separate interface

[Core source package 0.1.0](https://github.com/maxxxbond/pentad-core/tree/ceaa7730611fa2b023609ead45fb4812eb72c7a8)
was checked at this exact commit. Core has its own independent wire protocol
and desktop provider contract versions, both v1. The source package is not an
already-published npm/PyPI package, it does not install a daemon, Qt, compositor
integration or any provider. Python 3.9+ builders and Node 20+ JS modules operate
locally. A trusted host implements process lifecycle and grants, advertises
operations from the worker v1 hello, sends unique IDs and accepts a matching
terminal result. Cancellation/denial are final; never silently reroute a denied
capture or replay a dispatched operation. Desktop-action probe returns capability
availability, not proof of permission or platform support. Native providers
must be implemented and tested independently. See pinned
[worker/Tools protocol v1](https://github.com/maxxxbond/pentad-core/blob/ceaa7730611fa2b023609ead45fb4812eb72c7a8/docs/protocol-v1.md)
and [desktop boundary v1](https://github.com/maxxxbond/pentad-core/blob/ceaa7730611fa2b023609ead45fb4812eb72c7a8/docs/desktop.md).

The pinned Core reference was verified with 40 JS tests, 5 Python tests, and
its actual `examples/worker-roundtrip.mjs` checksum test against the Pentad v1
worker in an isolated temporary directory. No desktop provider was installed.

The machine-readable [SDK index](index.json) identifies exact schema and source
versions. Every version is independent of the Pentad application's release
number. No new Core protocol version or additional capability is claimed here.
