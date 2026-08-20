# A1 · Get connected

```yaml
id: A1
type: Epic
title: "Get connected"
parent: null
labels: []
```

## Context

Everything else in the product sits on top of this activity. The user has a Jellyfin
server on a Dell OptiPlex behind DIY remote access — a reverse proxy or Tailscale, with
no relay and no account-brokered connection — and needs the client to find it, trust it,
authenticate against it, and stay authenticated across launches and network changes.

Two things make this more than boilerplate. The client ships against the **Jellyfin 12.0**
API surface, which drops deprecated authorization mechanisms, so the auth path has to be
right from the start rather than migrated later. And one blocking unknown lives here:
how media requests (HLS manifests, HLS segments, images) authenticate under 12.0, which
must be resolved before the playback layer is built.

## Scope

- A1-S1 Add my server
- A1-S2 Sign in
- A1-S3 Stay reachable away from home

## References

Decisions doc §1a, §3, §3b; story map activity `A1`

---

# A1-S1 · Add my server

```yaml
id: A1-S1
type: Feature
title: "Add my server"
parent: A1
labels: []
```

## Context

Getting from a fresh install to a known-good, trusted, persisted server connection. There
is no Jellyfin account service to broker this — the user supplies the address, or the
client finds the server on the LAN, and the client verifies it can actually talk to it.

Server version matters here rather than later: the client relies on server behaviour that
exists only in 12.x, so a 10.11.x server must be caught at connect time, not diagnosed
from a broken playback session.

## Scope

- A1-S1-T01 Enter a server URL by hand
- A1-S1-T02 Discover the server on the LAN
- A1-S1-T03 Check reachability and server version
- A1-S1-T04 Trust self-signed or reverse-proxy TLS
- A1-S1-T05 Store server config in the Keychain

## References

Decisions doc §1a, §5a; story map step `A1-S1`

---

# A1-S1-T01 · Enter a server URL by hand

```yaml
id: A1-S1-T01
type: Story
title: "Enter a server URL by hand"
parent: A1-S1
labels: []
```

## Context

The baseline way in, and the only one that works remotely — LAN discovery (A1-S1-T02)
is useless over Tailscale or through a reverse proxy. The user types an address; the
client normalises it into something it can make requests against.

Jellyfin servers are commonly reached at a subpath (`https://host/jellyfin`) as well as
at a bare host, on non-default ports, and over both schemes. Getting normalisation wrong
produces failures that look like server problems.

## Requirements

1. The user MUST be able to enter a server address as free text and submit it.
2. The client MUST normalise the input before use:
   - default the scheme to `https` when none is given, and retry `http` only if the user
     is offered and accepts it;
   - preserve a path component as a base path, so `https://host/jellyfin` yields request
     URLs under `/jellyfin/...`;
   - preserve an explicit port;
   - strip trailing slashes and surrounding whitespace.
3. The normalised base URL MUST be the single value every later request is built from.
   No component may reconstruct a server URL from raw user input.
4. Submitting MUST trigger the reachability and version check (A1-S1-T03) before the
   server is treated as added.
5. Input that cannot be parsed as a URL MUST be rejected inline, before any network call,
   with a message naming what is wrong.
6. On tvOS the field MUST be usable with the on-screen keyboard, and MUST NOT
   autocapitalise or autocorrect.

## Acceptance Criteria

- [ ] Entering `myserver.example.com` produces requests against `https://myserver.example.com`
- [ ] Entering `https://host.example.com/jellyfin` produces `/jellyfin/System/Info/Public`, not `/System/Info/Public`
- [ ] Entering `http://192.168.1.50:8096` is honoured verbatim, port and scheme preserved
- [ ] Trailing slashes and leading/trailing whitespace do not change the resulting request URLs
- [ ] Garbage input (`not a url`, empty string) is rejected without a network call
- [ ] A successful submission hands off to A1-S1-T03 rather than persisting immediately
- [ ] The field is operable end to end on tvOS with the Siri Remote

## References

Story map `A1-S1-T01`

---

# A1-S1-T02 · Discover the server on the LAN

```yaml
id: A1-S1-T02
type: Story
title: "Discover the server on the LAN"
parent: A1-S1
labels: []
```

## Context

At home the user should not have to type an IP address, particularly on tvOS where text
entry is the worst part of setup. Jellyfin servers answer a UDP broadcast auto-discovery
probe on port 7359, and also advertise over mDNS.

This is a convenience path, never the only path — it cannot work remotely, and it must
degrade to manual entry (A1-S1-T01) rather than blocking setup.

## Requirements

1. The client MUST attempt LAN discovery when the user is adding a server, and MUST
   present any servers found as selectable options alongside manual entry.
2. Discovery MUST NOT block the manual-entry path. Manual entry stays available and
   usable while discovery is running or after it has found nothing.
3. Discovery MUST time out within a few seconds and report "nothing found" rather than
   spinning indefinitely.
4. Selecting a discovered server MUST feed its address through the same normalisation and
   the same reachability/version check (A1-S1-T03) as a hand-typed address. Discovery
   grants no shortcuts.
5. The client MUST handle the required local-network permission prompts on iOS/iPadOS and
   tvOS, and MUST fall back to manual entry cleanly when permission is denied.
6. Discovery results MUST be de-duplicated when the same server answers on multiple
   interfaces or via both mechanisms.

## Acceptance Criteria

- [ ] With the server on the same LAN, it appears in the discovery list without typing
- [ ] Selecting a discovered server reaches the same verified-and-persisted end state as manual entry
- [ ] With no server on the LAN, discovery reports empty within its timeout and manual entry still works
- [ ] Denying the local-network permission does not break setup — manual entry proceeds
- [ ] A server reachable by both mDNS and UDP broadcast appears once, not twice
- [ ] Discovery is not attempted, or fails silently, when the device is on cellular

## References

Story map `A1-S1-T02`

---

# A1-S1-T03 · Check reachability and server version

```yaml
id: A1-S1-T03
type: Story
title: "Check reachability and server version"
parent: A1-S1
labels: [needs-server]
```

## Context

Before a server is accepted, the client confirms it is a Jellyfin server, that it can be
reached, and that it is a version this client can actually work with.

The version check is not hygiene. This client ships against the 12.0 API surface, and
relies on server behaviour introduced by PR #16362 (the spec-compliant `dvh1` variant for
Dolby Vision Profile 5), which exists only in 12.x — the 10.11.x backport was requested
and never happened. On 10.11.x there is no working P5 path. Catching this at connect time
turns an obscure playback failure into a plain statement at setup.

## Requirements

1. The client MUST call the unauthenticated public info endpoint (`GET /System/Info/Public`)
   against the normalised base URL and parse `Version`, `ServerName` and `Id`.
2. A response that is not a Jellyfin public-info payload MUST be reported as "not a
   Jellyfin server", distinctly from a network failure.
3. Version handling MUST be:
   - **12.0 or newer** — accept.
   - **10.11.x or older** — warn explicitly, naming the consequence: Dolby Vision
     Profile 5 titles will not play correctly because PR #16362 is not present. Allow the
     user to continue anyway; do not hard-refuse.
   - **Unparseable version** — warn and allow, treating it as unknown rather than failing.
4. Network, DNS, TLS and HTTP-status failures MUST be distinguished from one another in
   the message shown. "Could not connect" for all four is not acceptable.
5. A TLS failure MUST hand off to the trust flow (A1-S1-T04) rather than dead-ending.
6. The check MUST have a bounded timeout and MUST be cancellable by the user.
7. The resolved server version MUST be persisted with the server record, so later code can
   branch on it without re-probing.

## Acceptance Criteria

- [ ] Against a 12.0 server, the check passes and `Version`, `ServerName` and `Id` are captured
- [ ] Against a 10.11.x server, the warning names Dolby Vision Profile 5 and PR #16362, and continuing is possible
- [ ] Pointing at a non-Jellyfin HTTP server yields "not a Jellyfin server", not a network error
- [ ] An unreachable host, an unresolvable hostname, a TLS failure and an HTTP 502 produce four distinguishable messages
- [ ] A TLS failure routes into A1-S1-T04 rather than terminating setup
- [ ] The persisted server record contains the version string after a successful check

## References

Decisions doc §1a, §5a; story map `A1-S1-T03`

---

# A1-S1-T04 · Trust self-signed or reverse-proxy TLS

```yaml
id: A1-S1-T04
type: Story
title: "Trust self-signed or reverse-proxy TLS"
parent: A1-S1
labels: []
```

## Context

Remote access is DIY. There is no relay and no account-brokered connection, so the user's
server may be behind a reverse proxy with a certificate the device does not trust — a
self-signed cert, or an internal CA. Refusing outright makes the client unusable for the
setup it was built for; trusting silently makes TLS decorative.

The middle path: the user is shown what they are trusting and decides once, per server.

## Requirements

1. On a TLS validation failure during the reachability check, the client MUST present the
   certificate's fingerprint (SHA-256), subject, issuer and validity dates, and ask the
   user to trust it or cancel.
2. An accepted certificate MUST be pinned to that specific server record by fingerprint,
   and stored in the Keychain alongside it (A1-S1-T05).
3. Trust MUST be scoped to the server the user was adding. It MUST NOT relax validation
   for any other host, and MUST NOT be implemented as a global
   `NSAllowsArbitraryLoads` / blanket delegate that accepts everything.
4. If a previously trusted server later presents a **different** certificate, the client
   MUST fail the connection and surface the fingerprint change to the user rather than
   silently re-trusting.
5. The user MUST be able to revoke a trusted certificate from server settings, which
   returns that server to normal validation.
6. Plain `http://` servers MUST be permitted but flagged as unencrypted at the point of
   adding them.

## Acceptance Criteria

- [ ] Connecting to a server with a self-signed certificate shows fingerprint, subject, issuer and dates before any credential is entered
- [ ] Accepting pins that fingerprint; subsequent launches connect without re-prompting
- [ ] Trusting server A does not allow an untrusted certificate on server B or any other host
- [ ] Replacing the server's certificate causes a hard failure naming the fingerprint change, not a silent re-trust
- [ ] Revoking trust in settings restores normal validation and re-prompts on next connect
- [ ] The app contains no blanket ATS exception and no unconditional `URLAuthenticationChallenge` acceptance
- [ ] Adding an `http://` server succeeds and is visibly marked unencrypted

## References

Decisions doc §1 (server environment); story map `A1-S1-T04`

---

# A1-S1-T05 · Store server config in the Keychain

```yaml
id: A1-S1-T05
type: Story
title: "Store server config in the Keychain"
parent: A1-S1
labels: []
```

## Context

The server record — base URL, server id and name, version, pinned certificate
fingerprint, `DeviceId`, and later the access token — has to survive app launches. Tokens
and pinned fingerprints are credentials, so the Keychain is the store, not
`UserDefaults`.

## Requirements

1. The client MUST persist the server record to the Keychain, keyed by server `Id`.
2. The access token (A1-S2-T01) and the pinned certificate fingerprint (A1-S1-T04) MUST
   be stored in the Keychain. Neither may be written to `UserDefaults`, a plist, or a log.
3. Keychain items MUST use an accessibility class that survives reboot without requiring
   an unlock the platform cannot provide — `kSecAttrAccessibleAfterFirstUnlock` on
   iOS/iPadOS. tvOS Keychain behaviour MUST be verified rather than assumed, since tvOS
   has no user passcode and its Keychain semantics differ.
4. The storage layer MUST expose read, write and delete for a server record, and delete
   MUST remove every associated item — token, fingerprint and `DeviceId` — leaving nothing
   orphaned.
5. Keychain failures MUST surface as recoverable errors, not crashes.
6. The schema MUST accommodate more than one server record even though multi-server
   switching is a later slice, so that adding it does not require a migration.

## Acceptance Criteria

- [ ] A server added, then the app force-quit and relaunched, is still present with its URL, version and fingerprint
- [ ] The token and fingerprint are readable from the Keychain and absent from `UserDefaults` and any on-disk plist
- [ ] Deleting a server removes its token, fingerprint and `DeviceId`; a Keychain dump for the app shows no leftovers
- [ ] Persistence and retrieval verified on a physical tvOS device, with the chosen accessibility class documented in the code
- [ ] Two server records can coexist in storage without collision
- [ ] A simulated Keychain write failure produces a surfaced error, not a crash

## References

Story map `A1-S1-T05`

---

# A1-S2 · Sign in

```yaml
id: A1-S2
type: Feature
title: "Sign in"
parent: A1
labels: []
```

## Context

Authenticating against the server and staying authenticated. Under Jellyfin 12.0 this is
narrower than it used to be: the modern `Authorization: MediaBrowser` header is the only
accepted mechanism, and the legacy SHA1 `Password` field is gone in favour of plaintext
`Pw` over TLS.

Quick Connect is in v1 rather than deferred for one reason: entering a password on tvOS
with a remote is a genuinely bad experience, and it is the first thing the user does.

## Scope

- A1-S2-T01 Sign in with username and password
- A1-S2-T02 Quick Connect sign-in (tvOS)
- A1-S2-T03 Generate and persist a stable DeviceId
- A1-S2-T04 Send the MediaBrowser auth header on every request
- A1-S2-T05 Restore the session on launch from the Keychain
- A1-S2-T06 Recover from an expired or revoked token

## References

Decisions doc §3; story map step `A1-S2`

---

# A1-S2-T01 · Sign in with username and password

```yaml
id: A1-S2-T01
type: Story
title: "Sign in with username and password"
parent: A1-S2
labels: []
```

## Context

The primary sign-in path on iOS and iPadOS, and the fallback on tvOS when Quick Connect
is unavailable.

Jellyfin's authenticate endpoint historically accepted a SHA1 hash in a `Password` field.
That is the legacy path and this client does not use it: it sends the plaintext `Pw`
field over TLS, which is what 12.0 expects. `DeviceId` must be on this request, because
the server keys the resulting session off it.

## Requirements

1. The client MUST authenticate via `POST /Users/AuthenticateByName`.
2. The request body MUST send the password in the **`Pw`** field as plaintext. It MUST
   NOT send the legacy SHA1 `Password` field.
3. The request MUST carry the `Authorization: MediaBrowser` header including `DeviceId`
   (A1-S2-T03, A1-S2-T04), with an empty `Token`, since no token exists yet.
4. On success the client MUST persist `AccessToken`, `User.Id` and `User.Name` to the
   Keychain against the server record (A1-S1-T05).
5. Bad credentials (HTTP 401) MUST be reported as such and MUST be distinguishable from a
   network or server failure. The password field MUST be cleared and focus returned to it.
6. The password MUST NOT be persisted anywhere, logged, or included in any error report.
   Only the resulting token is stored.
7. The client MUST support the case where the user's account has an empty password,
   which Jellyfin permits.
8. The password field MUST support the platform password manager (`textContentType`
   `.password`, AutoFill) on iOS and iPadOS.

## Acceptance Criteria

- [ ] Capturing the outbound request shows `Pw` populated and no `Password` field present
- [ ] The request carries an `Authorization: MediaBrowser` header with a populated `DeviceId` and an empty `Token`
- [ ] A successful sign-in stores token, user id and username in the Keychain, and the app reaches the home screen
- [ ] A wrong password shows an explicit "incorrect username or password", clears the field, and is distinct from "could not reach server"
- [ ] An account with an empty password authenticates successfully
- [ ] No log output, crash report or persisted file contains the plaintext password
- [ ] iOS Password AutoFill offers a saved credential for the field

## References

Decisions doc §3; story map `A1-S2-T01`

---

# A1-S2-T02 · Quick Connect sign-in

```yaml
id: A1-S2-T02
type: Story
title: "Quick Connect sign-in"
parent: A1-S2
labels: [platform:tvos]
```

## Context

**tvOS.** Typing a password with a Siri Remote is the worst interaction in the whole
product, and it is the very first thing a new user does. Quick Connect replaces it: the
TV shows a short code, the user approves it from an already-signed-in device, and the TV
receives a token.

This is the reason Quick Connect is in v1 rather than deferred.

## Requirements

1. The client MUST offer Quick Connect as the default sign-in method on tvOS, with
   username/password (A1-S2-T01) available as a secondary option.
2. The flow MUST be: `POST /QuickConnect/Initiate` to obtain a `Code` and `Secret`;
   display the `Code` prominently; poll `GET /QuickConnect/Connect?secret=…` until
   `Authenticated` is true; then exchange the secret for a token via
   `POST /Users/AuthenticateWithQuickConnect`.
3. Polling MUST use a bounded interval (no tighter than ~2s) and MUST stop on success,
   on user cancellation, on expiry, and when the app leaves the foreground.
4. The screen MUST tell the user where to approve the code — the Jellyfin web dashboard
   or another signed-in client — not merely display a number.
5. Expiry MUST be handled explicitly: when the code lapses, say so and offer to request a
   new one, rather than polling forever.
6. If the server reports Quick Connect is disabled, the client MUST say so plainly and
   fall back to username/password rather than showing a broken code screen.
7. On success the token MUST be persisted exactly as in A1-S2-T01, reaching the same end
   state.

## Acceptance Criteria

- [ ] On tvOS, Quick Connect is the first sign-in option presented
- [ ] `Initiate` returns a code, the code is legible from across a room, and instructions name where to approve it
- [ ] Approving from the web dashboard signs the TV in without any text entry
- [ ] Polling stops on success, on cancel, and when the app is backgrounded — verified by traffic capture
- [ ] Letting the code expire shows an expiry message with a "get a new code" action, and polling has ceased
- [ ] With Quick Connect disabled server-side, the client explains this and offers password sign-in
- [ ] The resulting Keychain state is identical to a password sign-in

## References

Decisions doc §3; story map `A1-S2-T02`

---

# A1-S2-T03 · Generate and persist a stable DeviceId

```yaml
id: A1-S2-T03
type: Story
title: "Generate and persist a stable DeviceId"
parent: A1-S2
labels: []
```

## Context

`DeviceId` identifies this installation to the server. Sessions, resume points, remote
control and the device list in the server dashboard all key off it. If it changes
unpredictably, the server accumulates phantom devices and sessions do not line up with
the device the user is actually holding.

It needs one defined lifecycle, chosen deliberately, rather than whatever
`identifierForVendor` happens to return after a reinstall.

## Requirements

1. The client MUST generate a `DeviceId` on first launch and persist it in the Keychain.
2. **Decision made while drafting:** the `DeviceId` MUST be a client-generated UUID stored
   in the Keychain, *not* `identifierForVendor`. `identifierForVendor` resets when the last
   app from the vendor is removed, and differs across platforms; a Keychain-stored UUID
   gives one deliberate rule. Reinstall behaviour then follows Keychain persistence, which
   is documented rather than accidental.
3. The same `DeviceId` MUST be sent on `AuthenticateByName`, on Quick Connect, and in the
   `Authorization` header of every subsequent request.
4. The `DeviceId` MUST be stable across app launches, OS updates and network changes.
5. Each physical device MUST have a distinct `DeviceId`; an iPhone and an Apple TV signed
   into the same account MUST NOT collide.
6. Deleting the server record MUST NOT rotate the `DeviceId` unless the user explicitly
   signs out of everything; the rule chosen MUST be documented in code.
7. The client MUST also send a human-readable `Device` name (the device's name where
   available, otherwise the model) so the server dashboard is legible.

## Acceptance Criteria

- [ ] First launch generates a UUID; it is present in the Keychain and absent from `UserDefaults`
- [ ] The same value appears in the auth request and in the `Authorization` header of every later request
- [ ] Force-quitting and relaunching does not change it
- [ ] An iPhone and an Apple TV signed into the same account appear as two distinct devices in the server dashboard
- [ ] The server dashboard shows a readable device name, not a bare UUID
- [ ] Reinstall behaviour is exercised once and the observed result is written down in code comments

## References

Story map `A1-S2-T03`

---

# A1-S2-T04 · Send the MediaBrowser auth header on every request

```yaml
id: A1-S2-T04
type: Story
title: "Send the MediaBrowser auth header on every request"
parent: A1-S2
labels: []
```

## Context

Jellyfin 12.0 stops accepting deprecated authorization mechanisms by default. The modern
`Authorization: MediaBrowser` header is the only mechanism this client uses — everywhere,
including on the pre-token authenticate request.

This is a single cross-cutting piece of infrastructure. Done once in the networking layer,
every call inherits it; done per-call, something will be missed and it will fail only
under 12.0 stable.

Media URLs — HLS manifests, HLS segments, images — are the hard case, because AVPlayer
and image loaders do not attach custom headers natively. That is A1-S3-T01's subject and
is deliberately out of scope here.

## Requirements

1. Every API request the client issues MUST carry
   `Authorization: MediaBrowser Client="…", Device="…", DeviceId="…", Version="…", Token="…"`.
2. The header MUST be applied centrally — in the generated client's request adapter or a
   `URLSession` middleware — not by individual call sites.
3. The client MUST NOT send `api_key` as a query parameter on API requests, and MUST NOT
   send the legacy `X-Emby-Authorization` / `X-MediaBrowser-Token` headers.
4. Header field values MUST be quoted and escaped correctly; a device name containing a
   quote, a comma or a non-ASCII character MUST NOT corrupt the header.
5. `Client` MUST be a fixed product name and `Version` the app's version, so the server
   dashboard and logs identify this client.
6. Before authentication, `Token` MUST be sent empty rather than omitted.
7. The token value MUST be redacted from any logging of requests.

## Acceptance Criteria

- [ ] A traffic capture across a full session — auth, browse, item detail, PlaybackInfo, progress reporting — shows the header on every request
- [ ] No request in that capture contains an `api_key` query parameter or a legacy Emby header
- [ ] A device renamed to `Cam's "TV", 4K` produces a well-formed header the server accepts
- [ ] The server dashboard shows this client's name and version
- [ ] The authenticate request carries the header with `Token=""`
- [ ] Verbose request logging shows the token redacted

## References

Decisions doc §3, §3b; story map `A1-S2-T04`

---

# A1-S2-T05 · Restore the session on launch from the Keychain

```yaml
id: A1-S2-T05
type: Story
title: "Restore the session on launch from the Keychain"
parent: A1-S2
labels: []
```

## Context

The user signs in once. Every launch after that should land on the home screen, not a
login form. On tvOS especially, being asked to sign in again is expensive.

## Requirements

1. On launch the client MUST read the stored server record and token from the Keychain
   and attempt to restore the session without user interaction.
2. The client MUST validate the restored token with a cheap authenticated call — `GET
   /Users/Me` — before treating the session as live.
3. A valid token MUST take the user straight to the home screen.
4. A rejected token (401) MUST route into the recovery flow (A1-S2-T06), not to a generic
   error.
5. A server that is unreachable at launch MUST NOT sign the user out. The session stays
   restored, the connection state shows offline (A1-S3-T04), and downloaded content
   remains playable (A4-S4-T01).
6. Launch MUST NOT block on the validation call — the UI appears immediately and
   reconciles when the call returns.
7. With no stored session, the client MUST present the add-server flow (A1-S1).

## Acceptance Criteria

- [ ] Relaunching after a successful sign-in lands on the home screen with no interaction
- [ ] The restore path issues exactly one validation call, not a full re-authentication
- [ ] Launching with the server switched off leaves the user signed in and shows offline state
- [ ] Launching in airplane mode leaves downloads playable
- [ ] A server-side session revocation causes launch to route into A1-S2-T06
- [ ] Cold launch shows UI before the validation call completes

## References

Story map `A1-S2-T05`

---

# A1-S2-T06 · Recover from an expired or revoked token

```yaml
id: A1-S2-T06
type: Story
title: "Recover from an expired or revoked token"
parent: A1-S2
labels: []
```

## Context

Tokens end. The user can revoke a device from the server dashboard, the server can be
restored from a backup, or the account's password can change. When that happens the
client must recover into a signed-in state without losing the server configuration, and
without a wall of 401 errors from whatever calls happened to be in flight.

## Requirements

1. The client MUST detect HTTP 401 from any authenticated request and treat it as session
   invalidation, centrally, in the same layer that attaches the auth header (A1-S2-T04).
2. On invalidation the client MUST clear the stored token, retain the server record
   (URL, id, version, pinned certificate, `DeviceId`), and present sign-in for that
   server — not the add-server flow.
3. Concurrent in-flight requests MUST collapse to a single invalidation. The user MUST NOT
   see repeated prompts or repeated errors from a burst of 401s.
4. After a successful re-authentication, the client SHOULD return the user to where they
   were rather than to the home screen.
5. Playback in progress MUST be paused, not torn down, and MUST be resumable after
   re-authentication at the same position.
6. Active downloads MUST be paused rather than failed, and resumed after
   re-authentication (A4-S2-T06).
7. Repeated 401s immediately following a successful re-authentication MUST be surfaced as
   an error rather than looping the sign-in prompt.

## Acceptance Criteria

- [ ] Revoking the device from the server dashboard, then using the app, produces one sign-in prompt for that server
- [ ] The server URL and pinned certificate survive; the user is not asked to re-add the server
- [ ] Firing several authenticated requests simultaneously against a revoked token yields exactly one prompt
- [ ] Re-authenticating from a detail screen returns to that screen
- [ ] A revocation during playback pauses rather than closing the player, and resumes at the same position
- [ ] An in-flight download pauses and resumes rather than restarting from zero
- [ ] A server that returns 401 unconditionally produces a surfaced error, not an infinite prompt loop

## References

Story map `A1-S2-T06`

---

# A1-S3 · Stay reachable away from home

```yaml
id: A1-S3
type: Feature
title: "Stay reachable away from home"
parent: A1
labels: []
```

## Context

The client must work identically at home and away, over a reverse proxy or Tailscale,
with no relay to fall back on. This step also holds the project's foundational
infrastructure work — the generated API client — and its one blocking unknown, the
media-request authentication spike.

## Scope

- A1-S3-T01 SPIKE: how are media requests authenticated under 12.0?
- A1-S3-T02 Generate the API client from the running server openapi.json
- A1-S3-T03 Reach the server over a reverse proxy or Tailscale, no relay
- A1-S3-T04 Show connection state: local, remote, offline

## References

Decisions doc §3, §3b; story map step `A1-S3`

---

# A1-S3-T01 · SPIKE: how are media requests authenticated under 12.0?

```yaml
id: A1-S3-T01
type: Spike
title: "SPIKE: how are media requests authenticated under 12.0?"
parent: A1-S3
labels: [spike, risk:high, needs-server]
blocks: [A2-S1-T02, A3-S1-T04]
```

## Context

**This is the project's one blocking unknown, and it must be resolved before the playback
layer is built.**

Jellyfin clients conventionally append `api_key=` as a **query parameter** on URLs fetched
by components that cannot easily carry custom headers: image URLs, HLS manifest URLs, and
HLS segment URLs. Jellyfin 12.0 stops accepting deprecated authorization mechanisms by
default. If query-parameter tokens are among them, every one of those URLs needs the
`Authorization` header instead — and `AVURLAsset` offers no clean public API for
attaching custom headers to the segment requests AVPlayer issues internally.

The answer is architectural, not a configuration tweak. Getting it wrong means every HLS
manifest, every segment and every image breaks on the upgrade to 12.0 stable, and the fix
lands after the playback layer is already built.

**⚠️ Do not resolve this by testing against the running RC server.** Enforcement of the
deprecated mechanisms was temporarily reverted during the 12.0 RC testing phase, while
official Jellyfin clients completed their migration. RC5 therefore accepts things 12.0
stable is expected to reject. A green result from the RC is not evidence.

## Requirements

1. The spike MUST determine precisely which authorization mechanisms 12.0 rejects, and
   whether query-parameter `api_key` is among them.
2. Evidence MUST come from 12.0 **stable**, the changelog, the release notes, or the
   server source — **not** from observed RC5 behaviour. Any RC observation recorded MUST
   be labelled as non-evidence.
3. The spike MUST evaluate the candidate resolutions, in this preference order:
   - query-parameter token, if still permitted;
   - `AVAssetResourceLoaderDelegate` intercepting and re-issuing requests with headers —
     standard, but adds a component in the hot path of every segment fetch;
   - a local loopback HTTP proxy that injects headers — heavier, and also what some
     third-party clients do for remuxing.
4. The spike MUST cover **all three** URL classes — images, HLS manifests, HLS segments —
   and state whether one mechanism serves all of them or they diverge.
5. The output MUST be a written decision recorded in
   `docs/jellyfin-apple-client-decisions.md`, closing open question 10 and replacing §3b's
   "open architectural question" framing. **The deliverable is a decision, not shipped
   code.**
6. The decision MUST state its blast radius: which tickets change, and what the migration
   looks like if the answer turns out to be wrong.
7. This spike MUST be complete before A3-S1-T04 (play the HLS master or direct file) and
   A2-S1-T02 (poster grid) are started.

## Acceptance Criteria

- [ ] A written answer exists stating whether query-parameter `api_key` is accepted by 12.0 stable
- [ ] Every cited source is 12.0 stable, the changelog, release notes, or server source — no RC5 observation is used as evidence
- [ ] All three URL classes (image, HLS manifest, HLS segment) are addressed explicitly
- [ ] One approach is chosen, with the rejected ones and their reasons recorded
- [ ] `docs/jellyfin-apple-client-decisions.md` §3b is rewritten as resolved, and open question 10 is marked closed
- [ ] The affected tickets (A2-S1-T02, A3-S1-T04, and any others found) are updated with the decision
- [ ] If the answer is header injection, the chosen mechanism is named specifically enough to implement without re-deciding

## References

Decisions doc §3b, open question 10; story map `A1-S3-T01`, `context.unresolved_before_ticketing`

---

# A1-S3-T02 · Generate the API client from the running server openapi.json

```yaml
id: A1-S3-T02
type: Story
title: "Generate the API client from the running server openapi.json"
parent: A1-S3
labels: [needs-server]
```

## Context

Every other ticket in this project depends on being able to call the Jellyfin API with
typed models. `BaseItemDto` alone makes hand-authoring DTOs impractical — it has well over
a hundred fields — so the client is generated.

The source of truth is the **running server's** `/api-docs/openapi.json`, not the
published stable spec. The server is a 12.0 RC and the published spec will not match it;
generating from the actual server guarantees the models line up with the API the client
will actually meet.

## Requirements

1. The API client MUST be generated from the running server's `/api-docs/openapi.json`.
   Hand-authored DTOs are not acceptable.
2. The spec file used for generation MUST be checked into the repository alongside the
   generated code, with the server version it came from recorded, so generation is
   reproducible and diffs are reviewable.
3. Regeneration MUST be a single documented command, so a server upgrade is a re-run and a
   diff review rather than an archaeology exercise.
4. Generated code MUST be committed rather than generated at build time, so the build does
   not require a reachable server.
5. The generated client MUST accept an injected `URLSession` / request middleware, so
   A1-S2-T04's auth header and A1-S1-T04's certificate pinning apply to every call without
   modifying generated code.
6. Generated code MUST NOT be hand-edited. Anything needing adjustment MUST live in
   extensions or wrapper types in hand-written files.
7. The generator choice MUST be recorded with its rationale. Candidates to weigh:
   `swift-openapi-generator` (Apple, first-party, actively maintained), the existing
   `jellyfin-sdk-swift` (used by Swiftfin — evaluate whether depending on it beats
   generating), or `openapi-generator`.
8. The generated client MUST compile for iOS, iPadOS and tvOS.

## Acceptance Criteria

- [ ] `openapi.json` is committed, with the server version it was fetched from recorded next to it
- [ ] A documented one-command regeneration exists and reproduces the committed output
- [ ] The build succeeds with no network access
- [ ] Auth header and certificate pinning are applied via injected middleware, with no edits inside generated files
- [ ] `POST /Users/AuthenticateByName`, `GET /Items`, `POST /Items/{id}/PlaybackInfo` and `POST /Sessions/Playing/Progress` are all callable with typed models
- [ ] The generator choice and its rationale are written down
- [ ] Targets for all three platforms compile against the generated client

## References

Decisions doc §3; story map `A1-S3-T02`

---

# A1-S3-T03 · Reach the server over a reverse proxy or Tailscale, no relay

```yaml
id: A1-S3-T03
type: Story
title: "Reach the server over a reverse proxy or Tailscale, no relay"
parent: A1-S3
labels: []
```

## Context

Remote access is DIY. There is no Jellyfin relay and no account-brokered connection, so
whatever the user has set up — a reverse proxy on a public hostname, or a Tailscale tail
address — is the only route in. The client's job is to make no assumptions that break
either one.

Reverse proxies are where this usually goes wrong: subpath deployments, redirects, and
WebSocket upgrades that a naively written client fumbles.

## Requirements

1. The client MUST work against a server reached via a reverse proxy on a public hostname,
   including a subpath deployment (`https://host/jellyfin`).
2. The client MUST work against a Tailscale address with no additional configuration,
   treating it as an ordinary host.
3. The client MUST NOT assume a relay, a discovery service, or any account-brokered
   connection exists.
4. The WebSocket connection (`/socket`, A3-S6-T02) MUST work through a reverse proxy,
   which means honouring the base path and using `wss://` when the base URL is `https://`.
5. The client MUST follow HTTP redirects for API calls, and MUST NOT drop the
   `Authorization` header on a same-host redirect.
6. Long-running requests MUST tolerate proxy-imposed timeouts and idle-connection closure
   by reconnecting rather than failing permanently.
7. Request timeouts MUST be set for a remote link, not a LAN, and MUST NOT be so short
   that a cold server response is treated as a failure.

## Acceptance Criteria

- [ ] Full flow — sign in, browse, start playback, report progress — succeeds against a subpath reverse-proxy deployment
- [ ] The same flow succeeds against a Tailscale address with no extra setup
- [ ] `/socket` connects and delivers events through the reverse proxy, using `wss://` and the correct base path
- [ ] A same-host redirect preserves the `Authorization` header
- [ ] A proxy idle-timeout closing the WebSocket results in reconnection, not a dead session
- [ ] No code path references a relay or a discovery service
- [ ] The same build works unchanged on the LAN and remotely, with only the base URL differing

## References

Decisions doc §1 (server environment); story map `A1-S3-T03`

---

# A1-S3-T04 · Show connection state: local, remote, offline

```yaml
id: A1-S3-T04
type: Story
title: "Show connection state: local, remote, offline"
parent: A1-S3
labels: []
```

## Context

Behaviour differs materially by where the user is. On the LAN a 60–80 Mbps UHD remux
direct-plays; over a weak remote link the same title stalls. Offline, only downloads are
playable. The user should be able to see which of those worlds they are in without
inferring it from a failure.

## Requirements

1. The client MUST expose connection state as one of **local**, **remote** or **offline**,
   as observable app-wide state rather than a per-screen flag.
2. **Decision made while drafting** — classification rules:
   - **offline** — the server did not answer its last reachability probe, or the device
     reports no network path;
   - **local** — the server answered and the device is on a network interface from which
     the server's LAN address is reachable;
   - **remote** — the server answered and it is not classified as local.
   Tailscale addresses classify as **remote**: the link is a tunnel, and its bandwidth
   characteristics are remote-like even when the endpoint is physically nearby.
3. State MUST update on network-path changes (Wi-Fi to cellular, VPN up or down) without
   an app relaunch, and MUST be driven by `NWPathMonitor` rather than polling.
4. The state MUST be visible in the UI, unobtrusively — not a modal, not a banner that
   covers content.
5. Entering **offline** MUST NOT sign the user out (A1-S2-T05) and MUST surface downloaded
   content as still playable (A4-S4-T01).
6. Recovering from **offline** MUST trigger the queued-progress sync (A4-S4-T02).
7. Transitions MUST be debounced so a momentary blip does not flap the indicator.

## Acceptance Criteria

- [ ] On the LAN the state reads local; away from home it reads remote
- [ ] Connected over Tailscale from outside the LAN, the state reads remote
- [ ] Airplane mode switches to offline within a few seconds, without a relaunch
- [ ] Offline keeps the user signed in and downloads playable
- [ ] Returning online triggers the queued progress sync
- [ ] Toggling Wi-Fi off and on produces one settled transition, not a flapping indicator
- [ ] The indicator never obscures content or requires dismissal

## References

Story map `A1-S3-T04`
