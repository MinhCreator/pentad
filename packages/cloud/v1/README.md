# Private desktop sync v1

Development candidate only. This client is manual, opt-in and limited to the
same strict portable Desktop v1 appearance/layout allowlist as Share Desktop.
It is not a full device backup, general cloud account, device manager or background
sync daemon. No accounts, widget settings, Studio cards, private paths, files,
notification/clipboard history, secrets from the desktop or device identifiers
are sent as plaintext or included in the encrypted setup. The only name in the
payload is the fixed label `Synced desktop`.

## How to use it (once the backend is available)

Settings → Wallpaper & appearance → Private desktop sync. Create local pairing
credentials, then explicitly upload the setup. Save a private recovery file to
pair another computer. Download opens the existing Share Desktop preview; it
does not change anything until Apply setup is clicked. Its normal revision-checked
undo remains available. Cloud writes do not change local theme/layout. The server
copy is only replaced on an explicit upload and matching last verified revision.
A conflict requires a new authenticated download before replacing the cloud copy.
No automatic conflict resolution or background requests occur.

Equivalent CLI (with optional Python `cryptography` installed):

```sh
pentad cloud init --confirm
pentad desktop export > my-setup.json
pentad cloud push my-setup.json --confirm
pentad cloud export-recovery --confirm
# On a second trusted device, use your own privately transferred recovery file:
pentad cloud pair RECOVERY_FILE --confirm
pentad cloud pull
# Pull saves a unique private setup file and returns its path; review it separately:
pentad desktop preview DOWNLOADED_FILE
pentad desktop apply DOWNLOADED_FILE --confirm
pentad desktop undo --confirm
```

`pentad cloud status` checks local encryption/credential availability only, does
not connect to a server. `pentad cloud delete --confirm` deletes the encrypted
server copy through a revision-checked request and forgets this local pairing
only after confirmed success. `pentad cloud forget --confirm` only removes the
local pairing, not the server copy. Store the recovery file privately before
forgetting. Without your recovery file or the original device's pairing, the
service cannot recover your encryption key. Expiry is 90 days since last write;
reads do not extend it. A brief authenticated expiry grace lets owners know the
copy expired before its token digest is scrubbed; a deleted slot is not reused.

The local credentials and recovery file have mode 0600; the credential directory
`$XDG_STATE_HOME/pentad/cloud-v1/` has mode 0700 (defaults to
`~/.local/state/pentad/cloud-v1/`). Preserve the recovery file's permissions when
transferring between trusted devices. **Never send it publicly**: it contains the
independent encryption key and bearer token. No QR, clipboard copy, account login,
password reset or third-party secret transport is included. The helper does not
return keys to QML or print them. If `cryptography` is absent, sync operations
fail closed; no package is installed automatically (Arch optional
`python-cryptography`).

## Protocol / privacy boundary

The production client exclusively targets `https://pentad.one`; loopback HTTP is
available only through a test-only constructor in the Python test harness, with
no CLI/config/environment URL override. It verifies TLS and rejects redirects.
Every API request uses the opaque random slot ID in the path and an independent
32-byte random bearer credential in the Authorization header. AES-256-GCM uses
an independent 32-byte random client key and fresh random 12-byte nonce; the
standard `cryptography` implementation appends its 16-byte authentication tag to
ciphertext. Authenticated associated data is ASCII
`pentad-sync/v1:{id}:{revision}`, binding the slot and the new revision. Encoding
is canonical unpadded base64url. The Python helper and existing JS desktop
validator both enforce the strict portable Desktop v1 shape. Limits: 64 KiB
plaintext, 64 KiB + 16 ciphertext, 96 KiB request body. Invalid tags, wrong keys,
replayed older revisions and malformed data fail closed before any local review.

The server stores opaque ciphertext/envelope, token SHA-256 digest, revision and
expiry metadata, not the encryption key or raw token. It sees request time,
opaque slot ID, encrypted length and network metadata necessary for rate limiting
(the tested Worker stores keyed time-bucketed network hashes, not raw IP). The
key is never transmitted. Authentication metadata is separate from the encrypted
payload. Server conditional SQL checks expected revision and authentication
before writes/deletes. `POST` creates revision 1 only when expected revision is
0; `GET` reads; `PUT` and `DELETE` require exact current revision. On a lost
response the client does not retry blindly, and can authenticate a fresh GET.
`401/404` authorization/missing, `409` conflict, `410` authenticated expiry,
`429` rate limit and `503` unavailable all fail without applying local settings.
See [protocol constants](protocol.json), [envelope schema](envelope.schema.json)
and [recovery shape](recovery.schema.json). Runtime also checks canonical encoding
and decoded sizes beyond the JSON Schema.

## Production prerequisites / verification

A Cloudflare Worker and D1 binding with reviewed migrations, explicitly enabled
`SYNC_ENABLED` and a private `SYNC_RATE_SALT` are required for the API. No
production credentials or service were created by this development phase. Until
an owner configures and approves deployment, the default Worker fails closed;
there is no claim of production availability. Production rate limits, expiry
and availability must be verified on the deployed service. A disposable local
D1 Worker and real Python client verified create/read/update/delete, authenticated
expiry, non-reuse, stale revision refusal, wrong key/token, tampered ciphertext
and local review/undo. No production resource or user configuration was touched.
