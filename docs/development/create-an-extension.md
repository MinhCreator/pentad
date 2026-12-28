# Create an extension

An extension can add a command to Spotlight, run a periodic background job, or do both.
There is no bar slot, empty widget or QML controller to keep alive. An existing external widget
can use the same `contributes` block in its own manifest. Its view and legacy capabilities
are unchanged. Use an ordinary widget when you need to draw a surface.

## Try it locally

```sh
pentad sdk init extension ./example.hello --id example.hello --name 'Hello extension'
pentad sdk validate ./example.hello
pentad sdk pack ./example.hello ./hello-reviewed.tar
pentad sdk inspect ./hello-reviewed.tar
```

Review the source. Copy the **directory** into a new
`$XDG_CONFIG_HOME/pentad/plugins/example.hello/` (default: `~/.config/pentad/plugins/example.hello/`).
The folder name must exactly match the ID. The SDK never installs or executes it. The existing
Git source installer also recognizes extension manifests. No Store publication is implied.

1. Open Settings → Store → Extensions, choose the package and allow **Say hello**.
2. Select an application or a file in Spotlight, then choose its secondary action.
   Normal Enter still opens the selected result. Browsing does not call an extension.
3. Separately allow the heartbeat if you want it. The first call is after five minutes, not on
   installation or shell startup. Disable it to cancel a running tick. Neither switch affects
   the other, and the example writes nothing or contacts anyone.
4. Edit the worker, then Refresh in Settings: both permissions need review again. Even without
   refreshing, an action or tick checks the on-disk fingerprint before starting. Remove the
   directory to uninstall; the registry withdraws its contributions.

## Manifest and worker contract

See the [example package](../../packages/widget-api/v1/examples/extension/), [headless schema](../../packages/widget-api/v1/extension.schema.json)
and [TypeScript contracts](../../packages/widget-api/v1/contracts.d.ts). `apiVersion: 1` is a package
version and `contributes.apiVersion: 1` versions this hook contract separately. Authors choose
namespaced, non-reserved IDs. Action IDs need only be unique within the package.
A headless package cannot declare a widget entry, controller, legacy automatic source, credentials
or raw shell command. Older hosts reject it without loading any code, and ignore new contributions
on legacy widgets.

The host recognizes exactly these contributions in v1:

| Hook | Runs when | What the worker receives |
| --- | --- | --- |
| `hooks["spotlight.result"]` | Someone invokes an enabled action for its declared result kinds | `{"apiVersion":1,"event":"spotlight.result","actionId":"hello","context":{"kind":"app"}}` |
| `background` | Its independently allowed interval expires | `{"apiVersion":1,"event":"background.tick"}` |

An action lists one or both kinds (`app`, `file`). `fields: []` is the default. **App-only**
actions may request `["desktopId"]`; **file-only** actions may request `["path"]`, the absolute
path selected by the user. Data is JSON on stdin, never executable arguments. Neither kind receives
search text, content, URLs, window titles, clipboard data or the complete result. Declaring a new
point does not make one available: future surfaces must implement a host, data projection, review UI
and tests before accepting it. Symbolic icon names are hints; unavailable icons use a host fallback.

`worker` is one flat, package-local Python file. Keep its logic self-contained. Pentad checks the
installed package, then runs the verified file bytes in a fresh isolated-mode Python interpreter,
with no user/site imports. It does not import third-party code into the shell. Read one JSON record
from stdin; exit 0 on success and nonzero on failure. stdout and stderr are discarded. Do not fork
a daemon, write into the installation directory, wait for UI input, or expect a persistent process.
Put state in the extension's own XDG state directory, and never rely on the current working directory.

## Consent, bounds and limits

A grant covers one action or one background job in one installation, pinned to its content. A new
or replaced package starts disabled. File names, contents, change timestamps and installation identity
are checked. Only local trusted files are allowed; links and special files are refused. Catalog
lookups and Settings previews do not execute workers. Safe mode and shell preview suppress
contributions and cancel active requests. No system service, global environment, VPN or firewall
is changed by installing or enabling the example. Permissions live outside ordinary importable settings; applying a layout or theme cannot grant execution.

There are at most 32 contributing packages per host snapshot, eight actions per owner, one run per
owner and two runs total. An individual worker gets five seconds. The scheduler uses one timer
only if a periodic job is enabled, with intervals between 60 seconds and 24 hours; missed ticks
are not replayed. Each request owns its process group, which is terminated on timeout, cancellation
or exit. Grants are per-user local state (`$XDG_STATE_HOME/pentad/extension-grants-v1.json`).

**Not a sandbox.** A trusted worker has the ordinary user's filesystem, network and session rights.
Field grants constrain what **Pentad passes**, not what arbitrary code could find on its own.
Do not install or enable unreviewed code. A malicious program could evade process-group cleanup;
legacy widget QML still runs with the same trust as before. Do not use these extensions as a
privilege boundary or an alternative to an OS sandbox, VM or isolated network launcher.
