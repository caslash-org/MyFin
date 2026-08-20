# A3 · Watch it

```yaml
id: A3
type: Epic
title: "Watch it"
parent: null
labels: []
```

## Context

The playback layer, and the reason this client exists. The user's library is UHD Blu-ray
rips: Matroska containers, HEVC Main 10, Dolby Vision, TrueHD Atmos or DTS-HD MA, PGS
subtitles. Existing Jellyfin clients handle that badly — silently downgrading Dolby Vision
to HDR10, or transcoding when they did not need to.

The architecture is settled. **AVPlayer is the primary engine for all online video**,
including Dolby Vision Profiles 5 and 8.1, and it brings SharePlay, AirPlay, PiP, native
Dolby Vision and Now Playing with it. A secondary engine (VLCKit or MPVKit) exists only
for lossless audio decode, PGS subtitle rendering, and offline playback of Original
downloads. **Engine selection happens at `PlaybackInfo` time from `MediaStream` metadata,
never on playback failure.**

Two failure modes dominate this epic, and both are silent. A `DeviceProfile` that fails to
declare `DOVI` causes the server to transcode Profile 5 to 4K SDR with no error anywhere.
A profile that under-reports capability triggers the server's Dolby Vision strip and
delivers HDR10 instead. Neither shows up as a failure — they show up as a picture that is
quietly worse than it should be, which is why several tickets here have acceptance
criteria that read the server's own log.

## Scope

- A3-S1 Start playback
- A3-S2 Get the best picture
- A3-S3 Get the best sound
- A3-S4 Control playback
- A3-S5 Send it to another screen
- A3-S6 Finish and keep going

## References

Decisions doc §3, §5a, §5b, §6, §8, §8a; story map activity `A3`

---

# A3-S1 · Start playback

```yaml
id: A3-S1
type: Feature
title: "Start playback"
parent: A3
labels: []
```

## Context

Everything between pressing play and the first frame. The client sends a `DeviceProfile`
describing what it can handle, the server replies with a direct-play, remux or transcode
decision, and the client picks an engine from what it learned.

The profile is the highest-leverage object in the codebase. It determines picture quality,
audio quality, whether the OptiPlex has to transcode 4K, and which engine plays the file —
and when it is wrong, nothing reports an error.

## Scope

- A3-S1-T01 Request PlaybackInfo with a DeviceProfile
- A3-S1-T02 Declare DOVI in the requested video range types
- A3-S1-T03 Resolve the profile from device capability plus session mode
- A3-S1-T04 Play the HLS master.m3u8 or the direct file
- A3-S1-T05 Send all video to AVPlayer
- A3-S1-T06 Use the fallback engine only for lossless audio or PGS subtitles
- A3-S1-T07 Loading, buffering and error states

## References

Decisions doc §3, §6; story map step `A3-S1`

---

# A3-S1-T01 · Request PlaybackInfo with a DeviceProfile

```yaml
id: A3-S1-T01
type: Story
title: "Request PlaybackInfo with a DeviceProfile"
parent: A3-S1
labels: [needs-server]
```

## Context

`POST /Items/{id}/PlaybackInfo` is where the client tells the server what it can handle
and the server replies with how it intends to deliver the file: direct play, remux, or
transcode.

The profile must be **honest about what the current configuration can handle**, because
engine selection falls out of it (A3-S1-T06). A profile that claims capabilities the
active engine does not have produces a stream nothing can play; one that under-claims
produces a silent quality downgrade and needless load on the OptiPlex.

## Requirements

1. The client MUST call `POST /Items/{id}/PlaybackInfo` with a `DeviceProfile` before
   starting any playback, and MUST NOT construct stream URLs without doing so.
2. The request MUST include the `UserId`, `MaxStreamingBitrate`, `StartTimeTicks` for a
   resume, and the selected `AudioStreamIndex` / `SubtitleStreamIndex` where the user has
   chosen them.
3. The `DeviceProfile` MUST be produced by `resolveProfile` (A3-S1-T03) — it MUST NOT be a
   literal constructed at the call site.
4. The client MUST parse the response's `MediaSources`, and for the chosen source MUST read
   `SupportsDirectPlay`, `SupportsDirectStream`, `SupportsTranscoding`, `TranscodingUrl`
   and `TranscodeReasons`.
5. The resulting `PlaySessionId` MUST be captured and used on every subsequent progress
   report (A3-S6-T01) and on the stop report.
6. The server's decision — direct play, remux or transcode, and any `TranscodeReasons` —
   MUST be logged client-side at a level the developer can read without a debugger
   attached. This is the primary diagnostic for the silent-downgrade failure modes in
   A3-S2.
7. A `PlaybackInfo` response containing no playable media source MUST surface a real error
   (A3-S1-T07), not an indefinite spinner.
8. The request MUST be re-issued when the session mode changes (A5-S2-T03), never reused
   across modes.

## Acceptance Criteria

- [ ] Pressing play issues exactly one `PlaybackInfo` request before any stream URL is fetched
- [ ] The request body carries the resolved profile, `UserId`, bitrate ceiling and, on a resume, `StartTimeTicks`
- [ ] `DeviceProfile` is never constructed inline — it always comes from `resolveProfile`
- [ ] The response's play method and `TranscodeReasons` are logged legibly for every playback start
- [ ] `PlaySessionId` is captured and appears on progress and stop reports
- [ ] An item with no playable source produces a stated error, not a spinner
- [ ] Switching into a shared session issues a fresh `PlaybackInfo` rather than reusing the solo one

## References

Decisions doc §3, §6; story map `A3-S1-T01`

---

# A3-S1-T02 · Declare DOVI in the requested video range types

```yaml
id: A3-S1-T02
type: Story
title: "Declare DOVI in the requested video range types"
parent: A3-S1
labels: [risk:high, needs-server]
```

## Context

**The single highest-consequence line in the whole device profile, and a hard requirement
rather than an optimisation.**

Jellyfin PR #16362 made the server emit a spec-compliant `dvh1` HLS variant for Dolby
Vision Profile 5. The guard added during that PR's review is:

```csharp
state.GetRequestedRangeTypes(state.VideoStream.Codec).Contains("DOVI")
```

The `dvh1` variant is emitted **only for clients that explicitly declare DOVI support**.
Per the PR author, a client that fails to declare a DOVI range type causes the server to
reject the copy and **transcode Profile 5 to SDR**.

The failure mode is what makes this dangerous. It is not an error, and it is not the
familiar green-and-purple picture. It is a **silent 4K SDR transcode** — the user gets a
worse picture, the OptiPlex burns CPU it did not need to, and nothing in the app reports
anything wrong.

## Requirements

1. The `DeviceProfile` MUST declare `DOVI` in its requested video range types for HEVC,
   in **every** session mode. Solo and shared both direct-play Dolby Vision 8.1 after the
   library conversion, so there is no mode in which omitting DOVI is correct.
2. The declaration MUST sit in `resolveProfile` (A3-S1-T03) alongside the rest of the
   profile, and MUST be covered by a test that fails if it is ever removed. This is the
   line most likely to be lost in a future refactor and the least likely to be noticed.
3. The declared range types MUST also cover the other ranges the client genuinely
   supports — `SDR`, `HDR10`, `HLG`, `HDR10PLUS` — so declaring DOVI does not narrow
   anything else.
4. The client MUST verify the effect end to end against the server, not merely assert the
   field is present in the request body.
5. The server's chosen play method for a Profile 5 title MUST be checked as part of this
   ticket: a transcode where a copy was expected means the declaration is not taking
   effect, regardless of what the request body looks like.
6. The server MUST be confirmed to be running a build containing PR #16362 — that is,
   12.x. On 10.11.x the fix is absent (A1-S1-T03 warns about exactly this) and this
   ticket cannot be validated.

## Acceptance Criteria

- [ ] The outbound `PlaybackInfo` body contains `DOVI` in the requested video range types for HEVC
- [ ] `SDR`, `HDR10`, `HLG` and `HDR10PLUS` are also declared
- [ ] The declaration is present in both `.solo` and `.shared` resolved profiles
- [ ] A test asserts the DOVI declaration and fails if it is removed
- [ ] Playing a DV Profile 5 title, the server log shows a **copy**, not a transcode
- [ ] The HLS master manifest for that title contains a `dvh1` variant
- [ ] The rendered picture is Dolby Vision, confirmed on an Apple TV, not SDR
- [ ] The server version under test is confirmed to contain PR #16362

## References

Decisions doc §3, §5a; story map `A3-S1-T02`

---

# A3-S1-T03 · Resolve the profile from device capability plus session mode

```yaml
id: A3-S1-T03
type: Story
title: "Resolve the profile from device capability plus session mode"
parent: A3-S1
labels: []
```

## Context

**The playback profile is a resolved value, not a device constant.**

```
resolveProfile(deviceCapabilities, sessionMode) -> DeviceProfile
```

Solo mode advertises full hardware capability — DV 8.1, TrueHD and DTS-HD MA via the
fallback engine, PGS subtitles. Shared mode advertises the AVPlayer-safe subset — fMP4,
DV 8.1, E-AC-3 JOC, text subtitles.

**Video is identical in both modes** after the library conversion to Profile 8.1: DV 8.1
direct-plays either way. Only audio and subtitles differ. That is a significant
simplification over the original design, where the two modes had different video paths.

The function must be **pure**, so that capability intersection across watch-party
participants can be added later without restructuring anything.

## Requirements

1. `resolveProfile(deviceCapabilities, sessionMode) -> DeviceProfile` MUST be a **pure
   function**: no I/O, no global state, no singletons, no current-date or network reads.
   Same inputs, same output, always.
2. `sessionMode` MUST be an enum with `.solo` and `.shared`, and MUST be extensible to
   further modes without changing call sites.
3. `.solo` MUST advertise DV 8.1, TrueHD and DTS-HD MA (playable via the fallback engine),
   and PGS subtitles.
4. `.shared` MUST advertise the AVPlayer-safe subset: fMP4, DV 8.1, E-AC-3 JOC, and text
   subtitles only.
5. Both modes MUST declare `DOVI` in the requested video range types (A3-S1-T02) and MUST
   produce **identical video capability**. A test MUST assert that the video portions of
   the two resolved profiles are equal.
6. `deviceCapabilities` MUST be derived from the actual device — platform, supported
   codecs, HDR capability, audio output — and MUST NOT be a hardcoded per-platform literal.
7. Engine selection (A3-S1-T06) MUST be derived from the resolved profile plus the
   `MediaStream` metadata, not decided independently elsewhere.
8. Because `resolveProfile` is pure, it MUST be unit-tested across the matrix of platform
   × session mode × content type, with the resulting profiles snapshot-tested so that
   accidental changes are visible in review.

## Acceptance Criteria

- [ ] `resolveProfile` performs no I/O and reads no global state, verified by inspection and by tests running without a server
- [ ] Calling it twice with identical inputs yields identical profiles
- [ ] `.solo` advertises TrueHD, DTS-HD MA and PGS; `.shared` advertises neither lossless audio nor PGS
- [ ] A test asserts the video capability sections of `.solo` and `.shared` are identical
- [ ] Both modes declare `DOVI`
- [ ] Device capabilities are probed rather than hardcoded per platform
- [ ] Snapshot tests cover iOS, iPadOS and tvOS across both session modes
- [ ] Adding a hypothetical third session mode requires no change at call sites

## References

Decisions doc §6, open question 5; story map `A3-S1-T03`

---

# A3-S1-T04 · Play the HLS master.m3u8 or the direct file

```yaml
id: A3-S1-T04
type: Story
title: "Play the HLS master.m3u8 or the direct file"
parent: A3-S1
labels: [blocked]
blocked_by: [A1-S3-T01]
```

## Context

Turning the `PlaybackInfo` decision into an actual stream: either the direct file URL, or
the HLS `master.m3u8` the server produced for a remux or transcode.

**Blocked on A1-S3-T01.** HLS manifest URLs and HLS segment URLs are two of the three URL
classes that conventionally carry `api_key` as a query parameter. If 12.0 rejects that,
AVPlayer needs headers on requests it issues internally — which it does not do natively —
and the answer is either an `AVAssetResourceLoaderDelegate` in the hot path of every
segment fetch, or a loopback proxy. That is an architectural choice, and the playback
layer must not be built before it is made.

## Requirements

1. The stream URL MUST come from the `PlaybackInfo` response — `TranscodingUrl` for a
   remux or transcode, or the direct file path for a direct play. It MUST NOT be
   hand-constructed.
2. Media request authentication MUST follow the mechanism A1-S3-T01 resolves, applied to
   the manifest **and** to every segment request.
3. The authentication mechanism MUST live behind a single abstraction, so that changing it
   is one change rather than one per call site.
4. Direct play MUST be used whenever the server offers it. The client MUST NOT request a
   transcode it was not given.
5. The player MUST honour `StartTimeTicks` for a resume, seeking before playback begins
   rather than starting at zero and then jumping.
6. The client MUST handle the transcode start-up delay — the server may need time before
   the manifest has segments — with a buffering state (A3-S1-T07), not an error.
7. Playback teardown MUST stop the server-side transcode via `DELETE /Videos/ActiveEncodings`
   with the `PlaySessionId`, so an abandoned session does not leave the OptiPlex encoding.

## Acceptance Criteria

- [ ] The URL played is the one returned by `PlaybackInfo`, verified by traffic capture
- [ ] Manifest and segment requests both authenticate by A1-S3-T01's mechanism
- [ ] A direct-play title plays the file directly, with no `master.m3u8` fetched
- [ ] Resuming starts at the resume position with no visible jump from zero
- [ ] A transcode that takes several seconds to produce segments shows buffering, not an error
- [ ] Closing the player stops the server-side transcode, verified in the server's active-encodings state
- [ ] Swapping the authentication mechanism touches one component

## References

Decisions doc §3, §3b; story map `A3-S1-T04`; blocked by `A1-S3-T01`

---

# A3-S1-T05 · Send all video to AVPlayer

```yaml
id: A3-S1-T05
type: Story
title: "Send all video to AVPlayer"
parent: A3-S1
labels: []
```

## Context

**AVPlayer is the primary engine for all online video, including Dolby Vision Profiles 5
and 8.1.** It brings SharePlay coordination, AirPlay, PiP, native Dolby Vision and Now
Playing integration at no cost. Every one of those has to be re-implemented by hand in the
fallback engine (A3-S4-T07), which is the whole reason the fallback engine's remit is kept
as narrow as it is.

Jellyfin issue #16179 — the reason earlier designs routed Profile 5 to a secondary
engine — is fixed upstream by PR #16362. Profile 5 does not need the fallback engine.

## Requirements

1. All **online** video playback MUST go through `AVPlayer` / `AVPlayerViewController`,
   including DV Profile 5, DV Profile 8.1, HDR10, HDR10+, HLG and SDR.
2. The fallback engine MUST NOT be used for online video under any circumstances — not for
   Profile 5, and not as a recovery path when AVPlayer fails.
3. The AVPlayer path MUST have SharePlay coordination (A5-S1-T02), AirPlay (A3-S5-T01),
   PiP (A3-S4-T04) and Now Playing (A3-S4-T03) wired, since these are what it exists to
   provide.
4. Where the fallback engine is used for its audio or subtitle remit (A3-S1-T06), the
   video still decodes in that engine as a consequence — this is the accepted cost of that
   path and MUST be documented, not worked around by splitting streams between engines.
5. Offline playback of an Original download is the one exception and routes to the fallback
   engine (A4-S4-T01, decisions doc §5d). That exception MUST be explicit in code, keyed on
   the download's container, not a general failure fallback.
6. Player configuration — `automaticallyWaitsToMinimizeStalling`, preferred peak bitrate,
   external playback — MUST be set deliberately and documented, rather than left default by
   omission.

## Acceptance Criteria

- [ ] DV Profile 5, DV 8.1, HDR10, HLG and SDR titles all play through AVPlayer online
- [ ] No code path routes online video to the fallback engine, verified by inspection
- [ ] There is no "AVPlayer failed, retry in VLC" recovery path
- [ ] SharePlay, AirPlay, PiP and Now Playing all function on the AVPlayer path
- [ ] The offline-Original exception is keyed on container and is explicitly commented
- [ ] Player configuration choices are set explicitly with rationale in comments

## References

Decisions doc §5b, §5d; story map `A3-S1-T05`

---

# A3-S1-T06 · Use the fallback engine only for lossless audio or PGS subtitles

```yaml
id: A3-S1-T06
type: Story
title: "Use the fallback engine only for lossless audio or PGS subtitles"
parent: A3-S1
labels: []
```

## Context

A secondary engine — VLCKit or MPVKit — exists for exactly two online reasons: decoding
TrueHD or DTS-HD MA to multichannel LPCM (A3-S3-T02), and rendering PGS bitmap subtitles
(A3-S4-T06). Never for video.

**Engine selection happens at `PlaybackInfo` time, derived from `MediaStream` metadata —
not on playback failure.** That distinction matters: a failure-driven fallback means the
user watches something break before it works, and it makes the engine in use unpredictable.
A metadata-driven decision is deterministic and testable before a frame is drawn.

## Requirements

1. Engine selection MUST be a function of the resolved profile (A3-S1-T03), the item's
   `MediaStream` metadata, and the user's audio preference (A3-S3-T03) — evaluated at
   `PlaybackInfo` time, before playback starts.
2. The client MUST NOT select an engine, or switch engines, in response to a playback
   failure. There MUST be no "try the other engine" recovery path.
3. The fallback engine MUST be selected only when, in `.solo` mode, either:
   - the user's audio preference is lossless **and** the chosen audio track is TrueHD or
     DTS-HD MA; or
   - the chosen subtitle track is PGS.
4. In `.shared` mode the fallback engine MUST NEVER be selected, because the shared profile
   is always AVPlayer-compatible (A5-S2-T02).
5. Dolby Vision Profile 5 MUST NOT select the fallback engine. Issue #16179 is fixed
   upstream and Profile 5 direct-plays on AVPlayer given the DOVI declaration (A3-S1-T02).
6. The engine choice MUST be logged with its reason at every playback start, so an
   unexpected engine is diagnosable from the log alone.
7. Stream-metadata interpretation MUST be shared with badge derivation (A2-S4-T03) — one
   implementation, so what the badge claims and what the engine selector concludes cannot
   diverge.
8. The choice of VLCKit versus MPVKit MUST be made and recorded with rationale, covering
   TrueHD/DTS-HD MA decode, PGS rendering, tvOS support and licensing.

## Acceptance Criteria

- [ ] Engine selection happens before playback starts, derived from metadata — verified by log ordering
- [ ] No code path changes engine after a playback failure
- [ ] A TrueHD title with the lossless preference selects the fallback engine; the same title with the Atmos preference selects AVPlayer
- [ ] A PGS subtitle selection routes to the fallback engine; a text subtitle selection does not
- [ ] `.shared` mode never selects the fallback engine, under any content
- [ ] A DV Profile 5 title selects AVPlayer
- [ ] Every playback start logs the engine and the reason
- [ ] Badge derivation and engine selection share one metadata interpreter
- [ ] The VLCKit-versus-MPVKit decision is written down with rationale

## References

Decisions doc §5a, §5b; story map `A3-S1-T06`

---

# A3-S1-T07 · Loading, buffering and error states

```yaml
id: A3-S1-T07
type: Story
title: "Loading, buffering and error states"
parent: A3-S1
labels: []
```

## Context

Between pressing play and the first frame there are several seconds of server work —
`PlaybackInfo`, possibly a transcode starting, the first segments arriving. Over a remote
link there is more. The user needs to know something is happening, and when something has
gone wrong they need to know what.

## Requirements

1. The player MUST show a distinct **loading** state from pressing play until the first
   frame renders.
2. A mid-playback stall MUST show a **buffering** indicator distinct from the initial
   loading state, and MUST clear as soon as playback resumes.
3. Errors MUST be specific and actionable rather than generic. At minimum these MUST be
   distinguishable: server unreachable; item has no playable source; authentication failed
   (routing to A1-S2-T06); transcode failed to start; playback failed after starting.
4. Every surfaced error MUST carry an underlying diagnostic — the server's
   `TranscodeReasons`, the HTTP status, or the `AVPlayerItem` error — available to the
   developer without attaching a debugger.
5. An error MUST offer a route out: retry, or back. The player MUST NOT strand the user on
   a black screen.
6. States MUST be reachable and legible on tvOS at viewing distance as well as on a phone.
7. A transcode that has not yet produced segments MUST be treated as buffering, not as a
   failure, up to a defined timeout — after which it becomes a stated error.

## Acceptance Criteria

- [ ] Pressing play shows loading until the first frame
- [ ] Throttling the network mid-playback shows a buffering indicator that clears on recovery
- [ ] The five listed failure categories produce five distinguishable messages
- [ ] Each error's underlying diagnostic is logged and retrievable without a debugger
- [ ] Every error state offers retry or back
- [ ] All states are legible on an Apple TV at viewing distance
- [ ] A slow-starting transcode buffers rather than erroring, until its timeout

## References

Story map `A3-S1-T07`

---

# A3-S2 · Get the best picture

```yaml
id: A3-S2
type: Feature
title: "Get the best picture"
parent: A3
labels: []
```

## Context

Delivering the best picture the hardware allows, and — just as important — **proving** it.
The characteristic failure in this area is silent: Dolby Vision degrading to HDR10, or
Profile 5 transcoding to SDR, with no error surfaced anywhere in the client. The user sees
a picture, it just is not the picture they should be seeing.

That is why several tickets here have acceptance criteria that read the server's own
ffmpeg and playback logs. Visual confirmation alone is not enough — an HDR10 fallback of a
Dolby Vision title looks fine until compared side by side.

## Scope

- A3-S2-T01 Direct play HEVC Main 10 with DV Profile 8.1
- A3-S2-T02 Direct play DV Profile 5 via the dvh1 variant
- A3-S2-T03 HDR10, HDR10+ and HLG
- A3-S2-T04 SDR H.264 and everything else
- A3-S2-T05 Confirm direct play in the server log, not a silent SDR transcode

## References

Decisions doc §5a, §8, §8a; story map step `A3-S2`

---

# A3-S2-T01 · Direct play HEVC Main 10 with DV Profile 8.1

```yaml
id: A3-S2-T01
type: Story
title: "Direct play HEVC Main 10 with DV Profile 8.1"
parent: A3-S2
labels: [needs-server]
```

## Context

**The library target.** Rips are converted from Dolby Vision Profile 7 to 8.1 offline at
rip time, so effectively everything in the library arrives here.

Three claims must agree, and AVPlayer cross-checks them:

| Element | Correct value | Why |
|---|---|---|
| Sample entry | `hvc1` — **not** `dvh1` | The 8.1 base layer is genuinely plain-HEVC-compatible. The `dvvC` box performs the upgrade. Tagging `dvh1` would deny the HDR10 fallback that makes 8.1 worth having. |
| DV box | `dvvC` present | Requires `-strict unofficial`. These are Dolby's spec, not ISO's, so ffmpeg's movenc refuses to write them by default. Without it, the output is HDR10 with extra bytes. |
| Manifest `CODECS` | `hvc1...` | Must match the sample entry. |
| Manifest `SUPPLEMENTAL-CODECS` | `dvh1.08.XX/db1p` | Where 8.1 declares Dolby Vision. Jellyfin already emits this correctly. |

Profile 8.1 was never affected by issue #16179 — `hvc1` plus `SUPPLEMENTAL-CODECS` is
correct for it and Jellyfin already gets it right. The risk here is the `-strict
unofficial` trigger, which is **client-side and under our control**: Swiftfin issue #1852
is exactly this bug, and the profile is what causes the server to pass the flag.

## Requirements

1. A DV Profile 8.1 HEVC Main 10 title MUST direct-play or remux to fMP4, and MUST NOT be
   transcoded.
2. The `DeviceProfile` MUST cause the server to pass `-strict unofficial` (`-strict -2`)
   to ffmpeg, so the `dvvC` box is written into the fMP4 output.
3. The sample entry MUST be `hvc1`, and the manifest `CODECS` MUST match it. Neither may be
   `dvh1` for Profile 8.1.
4. The manifest MUST carry `SUPPLEMENTAL-CODECS` of the form `dvh1.08.XX/db1p`.
5. Playback MUST render as Dolby Vision on a DV-capable display, and MUST fall back to
   HDR10 rather than failing on a display without DV.
6. Matroska remux to fMP4 MUST be treated as a non-issue in itself — it is a container
   change at near-zero CPU cost, not a re-encode. The client MUST NOT avoid it or treat it
   as a degraded path.

## Acceptance Criteria

- [ ] Verify against the server's ffmpeg log that `-strict unofficial` (`-strict -2`) is emitted; without it the `dvvC` box is silently dropped and the output is HDR10 with extra bytes (Swiftfin issue #1852 is this bug — our profile must trigger it correctly)
- [ ] The server log shows a copy/remux for a DV 8.1 title, not a video transcode
- [ ] The fMP4 init segment contains a `dvvC` box and an `hvc1` sample entry
- [ ] The HLS manifest's `CODECS` starts `hvc1` and is not `dvh1`
- [ ] The manifest carries `SUPPLEMENTAL-CODECS` matching `dvh1.08.XX/db1p`
- [ ] An Apple TV connected to a Dolby Vision display reports Dolby Vision during playback
- [ ] The same title on a non-DV display plays as HDR10 rather than failing

## References

Decisions doc §8a; story map `A3-S2-T01`

---

# A3-S2-T02 · Direct play DV Profile 5 via the dvh1 variant

```yaml
id: A3-S2-T02
type: Story
title: "Direct play DV Profile 5 via the dvh1 variant"
parent: A3-S2
labels: [risk:high, needs-server, blocked]
blocked_by: [A3-S1-T02]
```

## Context

Profile 5 needs the **opposite** signalling from 8.1, and it has no safety net.

| | Profile 8.1 | Profile 5 |
|---|---|---|
| Sample entry | `hvc1` | `dvh1` |
| Manifest `CODECS` | `hvc1...` | `dvh1`/`dvhe...` |
| DV box | `dvvC` | `dvcC` |
| If signalling is wrong | Falls back to HDR10 — degraded but watchable | **Green-and-purple garbage** |

Profile 5's picture is IPT-PQc2, not YCbCr, and there is no HDR10 base layer to fall back
to — which is why it needs `dvh1` in the *primary* `CODECS` field rather than in
`SUPPLEMENTAL-CODECS`. There is nothing to supplement.

Profile 5 is in v1 even though the library target is 8.1, because P5 arrives naturally with
streaming-sourced content. Jellyfin PR #16362 fixed the server side: it now **adds** a
`dvh1` variant ahead of the `hvc1` one, both pointing at the same stream, so spec-compliant
clients match `dvh1` first while legacy clients fall through.

**Blocked on A3-S1-T02.** Without the DOVI declaration the server never emits the `dvh1`
variant at all, and instead silently transcodes to 4K SDR.

## Requirements

1. A DV Profile 5 title MUST direct-play through AVPlayer with Dolby Vision, using the
   `dvh1` variant emitted by the server.
2. The `DeviceProfile` MUST declare `DOVI` (A3-S1-T02) — without it this ticket cannot
   pass, and the failure will be a silent SDR transcode rather than an error.
3. The client MUST NOT route Profile 5 to the fallback engine. Issue #16179 is fixed
   upstream and the fallback engine's remit does not include video.
4. The server MUST be running a build containing PR #16362; on 10.11.x there is no working
   Profile 5 path at all.
5. The client MUST detect and report the green-and-purple failure condition to the extent
   it can — at minimum, when the manifest's primary `CODECS` for the selected variant is
   `hvc1` while the bitstream is tagged `dvh1`, the mismatch MUST be logged loudly.
6. Where Profile 5 cannot be delivered correctly, the client SHOULD prefer a stated
   failure over rendering garbage.

## Acceptance Criteria

- [ ] A DV Profile 5 title plays with correct colour — no green-and-purple picture
- [ ] The HLS master manifest contains a `dvh1` variant listed ahead of the `hvc1` one
- [ ] The selected variant's `CODECS` is `dvh1`/`dvhe`, not `hvc1`
- [ ] The init segment carries a `dvcC` box and a `dvh1` sample entry
- [ ] The server log shows a copy, not a transcode, and not an SDR conversion
- [ ] An Apple TV on a DV display reports Dolby Vision for the Profile 5 title
- [ ] Playback goes through AVPlayer, never the fallback engine
- [ ] A `CODECS`/sample-entry mismatch is logged loudly rather than passing silently

## References

Decisions doc §5a, §8a; story map `A3-S2-T02`; blocked by `A3-S1-T02`

---

# A3-S2-T03 · HDR10, HDR10+ and HLG

```yaml
id: A3-S2-T03
type: Story
title: "HDR10, HDR10+ and HLG"
parent: A3-S2
labels: []
```

## Context

Not everything is Dolby Vision. HDR10 is the common case for non-DV UHD sources, HDR10+
appears on some discs, and HLG turns up in broadcast-sourced content. All three must play
at their correct dynamic range rather than being tone-mapped to SDR by the server.

## Requirements

1. HDR10, HDR10+ and HLG content MUST direct-play or remux, and MUST NOT be transcoded or
   tone-mapped to SDR by the server.
2. The `DeviceProfile` MUST declare `HDR10`, `HDR10PLUS` and `HLG` alongside `DOVI` in its
   requested video range types (A3-S1-T02).
3. The client MUST NOT trigger the server's `DynamicHdrMetadataRemovalPlan` for these
   formats — no `hevc_metadata=remove_dovi=1` and no HDR10+ removal path.
4. Playback MUST render in HDR on an HDR-capable display, and MUST render acceptably on an
   SDR display via the platform's own handling.
5. HDR10+ content MUST at minimum play as HDR10 where the display cannot use the dynamic
   metadata, rather than falling to SDR.
6. The delivered dynamic range MUST be reflected accurately in the badge derivation
   (A2-S4-T03).

## Acceptance Criteria

- [ ] An HDR10 title direct-plays with the server log showing a copy, not a transcode
- [ ] An HDR10+ title plays as HDR, at minimum as HDR10
- [ ] An HLG title plays at correct dynamic range
- [ ] The profile declares `HDR10`, `HDR10PLUS` and `HLG`
- [ ] The server's HDR metadata removal plan is not triggered for any of the three
- [ ] An Apple TV on an HDR display reports HDR for each
- [ ] The same titles play acceptably on an SDR display

## References

Decisions doc §5a, §8; story map `A3-S2-T03`

---

# A3-S2-T04 · SDR H.264 and everything else

```yaml
id: A3-S2-T04
type: Story
title: "SDR H.264 and everything else"
parent: A3-S2
labels: []
```

## Context

The unglamorous majority of a mixed library: SDR H.264 and HEVC, older codecs, odd
containers, files that predate the UHD ripping project. These should play without drama,
and should transcode only when they genuinely have to.

## Requirements

1. SDR H.264 and SDR HEVC content MUST play, direct-playing or remuxing where the codec is
   supported.
2. The `DeviceProfile` MUST accurately declare every codec, profile and level the device
   supports, so the server transcodes only when it must.
3. Content the device genuinely cannot decode — an unsupported codec — MUST transcode
   successfully rather than failing, and the reason MUST be logged from
   `TranscodeReasons`.
4. Container variety MUST be handled: MKV via remux, MP4 and MOV directly, and anything
   else via whatever the server offers.
5. Unusual but valid inputs MUST not break the player: very high frame rates, non-standard
   resolutions, and files with multiple video streams.
6. Interlaced content MUST be handled by whatever path the server provides rather than
   rendering combed.

## Acceptance Criteria

- [ ] An SDR H.264 MP4 direct-plays with no transcode
- [ ] An SDR HEVC MKV remuxes to fMP4 with no video transcode
- [ ] A file in a codec the device cannot decode transcodes and plays, with the reason logged
- [ ] The declared codec/profile/level list matches the device's actual capability
- [ ] A high-frame-rate file and a non-standard-resolution file both play
- [ ] An interlaced source renders without combing

## References

Story map `A3-S2-T04`

---

# A3-S2-T05 · Confirm direct play in the server log, not a silent SDR transcode

```yaml
id: A3-S2-T05
type: Story
title: "Confirm direct play in the server log, not a silent SDR transcode"
parent: A3-S2
labels: [risk:high, needs-server]
```

## Context

Since Jellyfin 10.11 the reported field problem is Dolby Vision being stripped **too
aggressively**. Devices genuinely capable of a profile receive HDR10 because their
`DeviceProfile` under-reports capability — an NVIDIA Shield Pro capable of Profile 7 gets
HDR10 because its profile declares no enhancement-layer support. Earlier server versions
passed the file through and let the device sort it out.

**A profile that under-reports produces a silent quality downgrade with no error surfaced
anywhere.** No exception, no message, no visual glitch — just a worse picture. This ticket
exists to make that failure detectable, by verifying against the server's own logs rather
than trusting the client's view of itself.

## Requirements

1. A documented verification procedure MUST exist for confirming, from the server's
   playback and ffmpeg logs, that solo-mode playback of a Dolby Vision title is a **direct
   play or remux** and not a transcode.
2. The verification MUST cover DV Profile 8.1, DV Profile 5, HDR10 and SDR content, and
   MUST record the observed play method for each.
3. The client MUST log the server's reported play method and `TranscodeReasons` for every
   playback start (A3-S1-T01), so a regression is visible without server access.
4. **The client SHOULD surface an unexpected transcode to the developer** — a title
   expected to direct-play that transcodes instead is a defect, and it should not require
   reading server logs to notice it.
5. The procedure MUST be repeatable after any change to `resolveProfile`, and SHOULD be
   part of the release checklist, since this is a regression the client cannot detect for
   itself.
6. Findings MUST be recorded — if solo mode does trigger the strip, that is a profile
   defect to be fixed here, not an accepted behaviour.

## Acceptance Criteria

- [ ] Confirm via the server playback log that solo mode reports direct play, not remux and not transcode
- [ ] Confirm the `DynamicHdrMetadataRemovalPlan` is not triggered in solo mode — no `hevc_metadata=remove_dovi=1` and no `dovi_rpu=strip=1` in the ffmpeg command line
- [ ] The verification is written down as a repeatable procedure, not performed ad hoc
- [ ] DV 8.1, DV 5, HDR10 and SDR are each checked and their play methods recorded
- [ ] The client logs the play method and `TranscodeReasons` on every playback start
- [ ] An unexpected transcode is surfaced to the developer without needing server access
- [ ] The procedure is referenced from the release checklist

## References

Decisions doc §8 finding 2; story map `A3-S2-T05`

---

# A3-S3 · Get the best sound

```yaml
id: A3-S3
type: Feature
title: "Get the best sound"
parent: A3
labels: []
```

## Context

The audio story here rests on a corrected understanding: **tvOS exposes no bitstream
passthrough for TrueHD or DTS-HD MA.** Apple TV decodes on-device and outputs Dolby MAT or
multichannel LPCM. Passthrough is not an option and never was.

But lossless is still achievable. A software decoder can decode TrueHD or DTS-HD MA locally
and output **multichannel LPCM**, which is bit-accurate up to 7.1 at 48 kHz — and
effectively every commercial TrueHD and DTS-HD MA track is mastered at 48 kHz. Infuse does
exactly this.

So the real tradeoff is **lossless channels versus Atmos objects**, not lossless versus
lossy:

| Path | Delivered to receiver |
|---|---|
| AVPlayer + E-AC-3 JOC | Lossy, Atmos objects preserved |
| Fallback engine, software decode → LPCM | Lossless channels, Atmos objects lost |
| Bitstream passthrough | Unavailable on tvOS |

Neither dominates, which is why it is exposed as a user setting rather than a fixed policy.

## Scope

- A3-S3-T01 E-AC-3 JOC with Atmos objects through AVPlayer
- A3-S3-T02 Software-decode TrueHD and DTS-HD MA to multichannel LPCM
- A3-S3-T03 Setting: lossless channels or Atmos objects
- A3-S3-T04 Pick an audio track by language

## References

Decisions doc §5b, open question 8; story map step `A3-S3`

---

# A3-S3-T01 · E-AC-3 JOC with Atmos objects through AVPlayer

```yaml
id: A3-S3-T01
type: Story
title: "E-AC-3 JOC with Atmos objects through AVPlayer"
parent: A3-S3
labels: [needs-server]
```

## Context

**The v1 default.** Lossy, but Atmos objects are preserved, and it keeps playback on
AVPlayer with everything that comes with it — SharePlay, AirPlay, PiP, Now Playing.

There is a known defect to verify rather than assume. jellyfin-ffmpeg issue #584 reports
that copying E-AC-3 JOC into fMP4 omits the Atmos signalling in the `dec3` box
(`complexity_index_type_a = 0`), which causes AVFoundation to render multichannel **without
Atmos** — the objects are in the stream but the receiver never engages Atmos. A June 2025
ffmpeg change reportedly fixed this for MKV→fMP4 HLS on iOS. It needs confirming on the
build actually running.

## Requirements

1. E-AC-3 JOC MUST be the default audio path, delivered through AVPlayer.
2. The `DeviceProfile` MUST declare E-AC-3 support such that the server transcodes TrueHD
   or DTS-HD MA to E-AC-3 JOC when the Atmos preference is active (A3-S3-T03), preserving
   Atmos objects.
3. Where a source already carries an E-AC-3 JOC track, it MUST be copied rather than
   re-encoded.
4. Atmos MUST actually engage on the receiver — the metadata must survive the remux, not
   merely be present in the source.
5. The client MUST verify jellyfin-ffmpeg issue #584 on the running build, and MUST record
   the finding. If the defect is present, it MUST be recorded as a known limitation with
   its consequence stated, rather than being silently accepted.
6. Channel layout MUST be correct — 5.1 and 7.1 beds MUST map to the right channels, with
   no phantom or swapped channels.

## Acceptance Criteria

- [ ] Verify jellyfin-ffmpeg issue #584 on the running build: copying E-AC-3 JOC into fMP4 reportedly omits Atmos signalling in the `dec3` box (`complexity_index_type_a = 0`), causing AVFoundation to render multichannel without Atmos. A June 2025 ffmpeg change reportedly fixed this for MKV→fMP4 HLS on iOS. Confirm rather than assume, and record the result.
- [ ] An Atmos receiver reports Dolby Atmos while playing a TrueHD Atmos title with the Atmos preference active
- [ ] The `dec3` box in the fMP4 output is inspected and its `complexity_index_type_a` value recorded
- [ ] A source with an existing E-AC-3 JOC track is copied, not re-encoded — confirmed in the server log
- [ ] 5.1 and 7.1 content map to correct channels with no swaps
- [ ] Playback stays on AVPlayer, with SharePlay, AirPlay and PiP all available

## References

Decisions doc §5b; story map `A3-S3-T01`

---

# A3-S3-T02 · Software-decode TrueHD and DTS-HD MA to multichannel LPCM

```yaml
id: A3-S3-T02
type: Story
title: "Software-decode TrueHD and DTS-HD MA to multichannel LPCM"
parent: A3-S3
labels: [needs-server]
```

## Context

**tvOS exposes no bitstream passthrough for TrueHD or DTS-HD MA. Passthrough is not an
option.** What is possible: a software decoder in the fallback engine decodes the track
locally and outputs **multichannel LPCM**, bit-accurate up to 7.1 at 48 kHz. Effectively
all commercial TrueHD and DTS-HD MA tracks are mastered at 48 kHz, so this is lossless in
practice. Infuse does exactly this.

The tradeoff is lossless channels versus Atmos objects, **not** lossless versus lossy — the
Atmos height objects are lost because LPCM is a channel format.

This is the path that makes the fallback engine necessary at all, and it is why the
fallback engine has to re-implement Now Playing and remote controls by hand (A3-S4-T07).

## Requirements

1. When the user's preference is lossless (A3-S3-T03) and the selected track is TrueHD or
   DTS-HD MA, playback MUST use the fallback engine and decode the track in software to
   multichannel LPCM.
2. The server MUST deliver the lossless track un-transcoded — the `.solo` profile advertises
   TrueHD and DTS-HD MA support (A3-S1-T03), so the server copies rather than converts.
3. Output MUST be up to 7.1 channels at the source sample rate, and the client MUST NOT
   downmix to stereo when a multichannel output is available.
4. Channel mapping MUST be correct end to end — front, centre, LFE, surrounds and rears in
   the right places.
5. Audio/video sync MUST hold through software decode; drift MUST NOT accumulate over a
   feature-length title.
6. Where the source is **not** 48 kHz, the client MUST state that LPCM output may not be
   bit-exact rather than claiming lossless unconditionally.
7. The user MUST be able to tell which path is active during playback — the lossless claim
   should be visible, not assumed.

## Acceptance Criteria

- [ ] Re-check current Apple documentation on tvOS 26 audio passthrough scope. Contemporary community reading was that it covers lossy Atmos only, not TrueHD or DTS:X, but that was beta-period speculation and tvOS 26 has since shipped. Record the finding.
- [ ] A TrueHD title with the lossless preference plays through the fallback engine, with the receiver reporting multichannel LPCM
- [ ] A DTS-HD MA title does the same
- [ ] The server log shows the lossless track copied, not transcoded
- [ ] 7.1 content outputs 7.1, not a stereo downmix
- [ ] Channel mapping verified with a channel-identification test signal or a known-layout clip
- [ ] A/V sync holds at the end of a two-hour title
- [ ] A non-48 kHz source is handled and its caveat stated rather than claimed lossless
- [ ] The active audio path is visible to the user during playback

## References

Decisions doc §5b; story map `A3-S3-T02`

---

# A3-S3-T03 · Setting: lossless channels or Atmos objects

```yaml
id: A3-S3-T03
type: Story
title: "Setting: lossless channels or Atmos objects"
parent: A3-S3
labels: []
```

## Context

Neither audio path dominates. Some content is better served by Atmos objects — anything
with a strong height mix — and some by lossless channels. That is why this is a user
setting rather than a fixed policy.

v1 ships a **global default**. A per-title override is the natural second half of this and
is deliberately in a later slice (A3-S3-T05).

## Requirements

1. A setting MUST let the user choose between **Atmos objects** (AVPlayer, E-AC-3 JOC,
   lossy) and **lossless channels** (fallback engine, software decode to LPCM).
2. The setting MUST be phrased in terms of the actual tradeoff, not in technical shorthand.
   It MUST make clear that lossless loses Atmos height objects, and that Atmos is lossy —
   and that selecting lossless means playback loses AirPlay, PiP and native Now Playing,
   since it moves to the fallback engine.
3. **Decision made while drafting:** the default MUST be **Atmos objects**, matching the
   decisions doc's "the v1 default" for E-AC-3 JOC. It keeps playback on AVPlayer, where
   every platform feature works.
4. The setting MUST feed `resolveProfile` (A3-S1-T03) and engine selection (A3-S1-T06),
   and MUST be read at `PlaybackInfo` time rather than after playback has begun.
5. Changing the setting MUST NOT affect a session already playing; it MUST apply to the
   next playback start.
6. The setting MUST have no effect when the title has no lossless track — the client MUST
   NOT present a choice that changes nothing.
7. The setting MUST persist across launches and MUST be per-device, since audio hardware
   differs between an Apple TV and an iPhone.
8. The design MUST leave room for a per-title override without restructuring.

## Acceptance Criteria

- [ ] The setting exists with two clearly explained options and defaults to Atmos objects
- [ ] The explanation names both losses — Atmos objects lost on lossless, AirPlay/PiP/Now Playing lost with the fallback engine
- [ ] Selecting lossless causes a TrueHD title to play through the fallback engine on the next start
- [ ] Selecting Atmos causes the same title to play through AVPlayer with E-AC-3 JOC
- [ ] Changing the setting mid-playback does not disturb the current session
- [ ] A title with no lossless track behaves identically under both settings
- [ ] The setting persists across relaunch and is independent per device
- [ ] The storage shape accommodates a future per-title override

## References

Decisions doc §5b, open question 8; story map `A3-S3-T03`

---

# A3-S3-T04 · Pick an audio track by language

```yaml
id: A3-S3-T04
type: Story
title: "Pick an audio track by language"
parent: A3-S3
labels: []
```

## Context

UHD rips carry several audio tracks — a lossless original, a lossy compatibility track,
commentaries, other languages. The user needs to pick, and the choice needs to be
described usefully: "English TrueHD Atmos 7.1" tells them something; "Track 2" does not.

Track identity must be handled by **language and characteristic, never by index** — the
same discipline the watch-party transition requires (A5-S2-T04), because indices do not
survive a remux with fewer streams.

## Requirements

1. The player MUST list the item's audio tracks and let the user select one during
   playback.
2. Each track MUST be labelled with language, codec, channel layout and any Atmos or
   lossless characteristic — derived from `MediaStreams`, using the shared interpreter
   (A2-S4-T03).
3. Selecting a track MUST be applied by requesting a new `PlaybackInfo` with the chosen
   `AudioStreamIndex` where the change requires it, and MUST resume at the current position
   rather than restarting.
4. Track selection MUST be stored and referenced by **language and characteristic**, never
   by bare index, so it survives a remux or a mode change.
5. The client MUST default to the user's preferred language where the server or the system
   locale provides one, and MUST fall back to the item's default track otherwise.
6. Selecting a lossless track when the audio preference is Atmos (A3-S3-T03) MUST behave
   predictably — the client MUST state which path it will take rather than silently
   overriding the user.
7. Commentary and descriptive tracks MUST be identifiable from their metadata rather than
   presented as unlabelled duplicates.

## Acceptance Criteria

- [ ] All audio tracks are listed with language, codec, channels and Atmos/lossless characteristics
- [ ] Switching track continues from the current position, not from the start
- [ ] Selections are persisted by language and characteristic, verified by inspecting stored state
- [ ] A title defaults to the preferred-language track where one exists
- [ ] Selecting a lossless track under the Atmos preference produces stated, predictable behaviour
- [ ] Commentary tracks are labelled as such
- [ ] Track labels come from the same metadata interpreter as the detail-screen badges

## References

Decisions doc §5b, §6; story map `A3-S3-T04`

---

# A3-S4 · Control playback

```yaml
id: A3-S4
type: Feature
title: "Control playback"
parent: A3
labels: []
```

## Context

The controls, and the place where the cost of the fallback engine becomes concrete. On
AVPlayer, Now Playing, the lock screen, Control Center and PiP come essentially free from
`AVPlayerViewController`. On the fallback engine every one of them is hand-wired
(A3-S4-T07) — real engineering, invoked whenever the user has chosen lossless audio or is
watching a PGS-subtitled title.

## Scope

- A3-S4-T01 Play, pause, seek and scrub
- A3-S4-T02 Siri Remote gestures (tvOS)
- A3-S4-T03 Now Playing, lock screen and Control Center
- A3-S4-T04 Picture in Picture (iOS, iPadOS)
- A3-S4-T05 Pick a subtitle track from the text tracks
- A3-S4-T06 Render PGS bitmap subtitles in the fallback engine
- A3-S4-T07 Wire Now Playing info and remote command centre by hand in the fallback engine

## References

Decisions doc §5b; story map step `A3-S4`

---

# A3-S4-T01 · Play, pause, seek and scrub

```yaml
id: A3-S4-T01
type: Story
title: "Play, pause, seek and scrub"
parent: A3-S4
labels: []
```

## Context

The irreducible controls. They must behave identically on both engines, because the user
has no reason to care which one is running.

## Requirements

1. Play, pause, seek to a position, and skip forward/backward by a fixed interval MUST all
   work on both the AVPlayer and fallback engine paths, with identical semantics.
2. Scrubbing MUST show the target position as the user scrubs, and MUST seek on release.
3. Seeking MUST be accurate to the frame where the format allows, and MUST NOT drift from
   the requested position.
4. Seek behaviour on a transcoded stream MUST be handled — the server may need to produce
   segments at the new position, which MUST show as buffering rather than as a stall.
5. Controls MUST auto-hide during playback and reappear on interaction, on both platforms'
   idioms.
6. Position and duration MUST be displayed, including remaining time.
7. Every control action MUST emit the corresponding progress report (A3-S6-T01) so the
   server's session state stays accurate — particularly pause and seek.
8. Controls MUST be operable via the system remote command centre (A3-S4-T03, A3-S4-T07).

## Acceptance Criteria

- [ ] Play, pause, seek and skip behave identically on the AVPlayer and fallback paths
- [ ] Scrubbing previews the position and seeks on release
- [ ] Seeking to a known timestamp lands there without drift
- [ ] Seeking within a transcoded stream shows buffering and resumes at the target
- [ ] Controls auto-hide and return on interaction on both iOS and tvOS
- [ ] Elapsed, remaining and total time are all shown
- [ ] Pausing and seeking each produce a progress report reflecting the new state

## References

Story map `A3-S4-T01`

---

# A3-S4-T02 · Siri Remote gestures

```yaml
id: A3-S4-T02
type: Story
title: "Siri Remote gestures"
parent: A3-S4
labels: [platform:tvos]
```

## Context

**tvOS.** The Siri Remote has strong platform conventions and users have deep muscle
memory for them. Diverging from what Apple TV apps do is worse than having fewer gestures.

## Requirements

1. The touch surface MUST support the standard conventions: click to play/pause, swipe
   left/right to skip by a fixed interval, and swipe down to reveal the info/track panel.
2. Scrubbing MUST work by touch-and-drag on the surface, with a position preview.
3. The Menu button MUST exit playback and return to the previous screen, reporting playback
   stopped (A3-S6-T01).
4. The play/pause hardware button MUST toggle playback regardless of where focus is.
5. Gestures MUST NOT conflict with the focus engine when the control overlay is visible —
   directional swipes move focus between controls, not the playhead.
6. Skip intervals MUST match tvOS conventions and MUST be consistent with the on-screen
   controls' skip buttons.
7. The panel revealed by swipe-down MUST expose audio and subtitle track selection
   (A3-S3-T04, A3-S4-T05) without leaving playback.

## Acceptance Criteria

- [ ] Click toggles play/pause; swipe left and right skip by the standard interval
- [ ] Touch-and-drag scrubs with a visible position preview
- [ ] Menu exits playback and reports stopped to the server
- [ ] The hardware play/pause button works from any focus position
- [ ] With the control overlay visible, directional swipes move focus rather than the playhead
- [ ] Swipe-down reveals audio and subtitle selection without interrupting playback
- [ ] Gesture behaviour matches a reference tvOS video app side by side

## References

Story map `A3-S4-T02`

---

# A3-S4-T03 · Now Playing, lock screen and Control Center

```yaml
id: A3-S4-T03
type: Story
title: "Now Playing, lock screen and Control Center"
parent: A3-S4
labels: []
related: [A3-S4-T07]
```

## Context

System playback integration: artwork and metadata on the lock screen, working controls in
Control Center, correct behaviour with AirPods and car controls.

**This comes essentially free with `AVPlayerViewController`.** This ticket exists to make
that explicit — and to stand in contrast to A3-S4-T07, where the identical result on the
fallback engine is hand-wired from scratch. The cost asymmetry between the two engines is
the reason the fallback engine's remit is kept as narrow as it is.

## Requirements

1. The AVPlayer path MUST populate `MPNowPlayingInfoCenter` with title, series and episode
   identity where applicable, artwork, duration and current position.
2. `MPRemoteCommandCenter` play, pause, skip forward, skip backward and change-playback-position
   commands MUST all function from the lock screen, Control Center and connected accessories.
3. The audio session MUST be configured for video playback with the correct category and
   mode, so that backgrounding, interruptions and route changes behave correctly.
4. Now Playing position MUST stay accurate — it MUST NOT drift from the actual playback
   position over a long title.
5. Interruptions (a phone call, another app taking the session) MUST pause and resume
   correctly, and MUST report the state change to the server (A3-S6-T01).
6. Route changes — headphones unplugged, AirPlay engaged — MUST be handled per platform
   convention rather than silently continuing to a disconnected output.
7. Where `AVPlayerViewController` provides a behaviour for free, it MUST NOT be
   reimplemented.

## Acceptance Criteria

- [ ] The lock screen shows the correct title, episode identity, artwork, duration and position
- [ ] Play, pause, skip and scrub from Control Center all control playback
- [ ] AirPods controls work
- [ ] Now Playing position matches actual position after 90 minutes of playback
- [ ] An incoming call pauses playback and resuming restores it, with both reported to the server
- [ ] Unplugging headphones pauses per platform convention
- [ ] No hand-rolled reimplementation of behaviour `AVPlayerViewController` already provides

## References

Story map `A3-S4-T03`; contrast `A3-S4-T07`

---

# A3-S4-T04 · Picture in Picture

```yaml
id: A3-S4-T04
type: Story
title: "Picture in Picture"
parent: A3-S4
labels: [platform:ios, platform:ipados]
```

## Context

**iOS and iPadOS.** PiP is table stakes for a video app on iPhone and iPad, and — like Now
Playing — it comes with `AVPlayerViewController` rather than being built.

## Requirements

1. PiP MUST be available on iOS and iPadOS on the AVPlayer path, both from an explicit
   control and automatically when the app is backgrounded.
2. Playback MUST continue uninterrupted through the transition into and out of PiP, with no
   restart and no position jump.
3. Restoring from PiP MUST return to the full player at the correct position, with the
   player's state intact.
4. Progress reporting (A3-S6-T01) MUST continue while in PiP.
5. The audio session MUST be configured to allow background playback so PiP survives
   backgrounding.
6. PiP MUST be correctly unavailable on the fallback engine path, and its control MUST be
   hidden rather than shown and broken. The user MUST be able to understand why — this is
   one of the stated costs of the lossless-audio choice (A3-S3-T03).
7. PiP MUST interact correctly with AirPlay (A3-S5-T01) and SharePlay (A5-S1-T01) rather
   than conflicting with either.

## Acceptance Criteria

- [ ] PiP starts from an explicit control and automatically on backgrounding
- [ ] Playback continues through the transition without restarting or jumping
- [ ] Restoring returns to the full player at the correct position
- [ ] Progress reports continue while in PiP, verified by traffic capture
- [ ] On the fallback engine path, the PiP control is hidden rather than broken
- [ ] The reason PiP is unavailable is discoverable by the user
- [ ] PiP behaves correctly alongside an active AirPlay or SharePlay session

## References

Decisions doc §5b; story map `A3-S4-T04`

---

# A3-S4-T05 · Pick a subtitle track from the text tracks

```yaml
id: A3-S4-T05
type: Story
title: "Pick a subtitle track from the text tracks"
parent: A3-S4
labels: []
```

## Context

AVPlayer supports **WebVTT, TTML/IMSC and CEA-608/708 only**. Those are the tracks
selectable on the AVPlayer path. PGS bitmap subtitles are a different path entirely
(A3-S4-T06).

**Never burn in subtitles.** Burn-in forces a full video transcode — on a 4K UHD source
that is the most expensive thing the client could ask the OptiPlex to do, and it destroys
direct play.

## Requirements

1. The player MUST list the item's text subtitle tracks and let the user select one or
   turn subtitles off, during playback.
2. Only formats AVPlayer supports — WebVTT, TTML/IMSC, CEA-608/708 — MUST be offered on the
   AVPlayer path. PGS tracks MUST be handled by A3-S4-T06, not offered here as if they
   would work.
3. Where the server can convert a text-based subtitle format to a supported one without
   transcoding video, the client MAY use that; where it cannot, the track MUST NOT be
   offered on this path.
4. **Subtitle burn-in MUST NOT be requested under any circumstances.** The `DeviceProfile`
   MUST NOT contain any configuration that leads the server to burn subtitles into the
   video.
5. Track labels MUST show language and characteristics — forced, SDH, commentary — derived
   from `MediaStreams`.
6. Forced-narrative tracks MUST be identifiable and SHOULD be selected automatically when
   the audio language differs from the subtitle language, per platform convention.
7. Selection MUST be stored by language and characteristic, never by index (A5-S2-T04).
8. Subtitle appearance MUST respect the system's accessibility caption styling where the
   platform provides it.

## Acceptance Criteria

- [ ] Text subtitle tracks are listed with language and characteristics, and can be selected or turned off mid-playback
- [ ] PGS tracks are not offered on the AVPlayer path as if selectable
- [ ] No profile configuration or request ever results in burned-in subtitles — verified against the server's ffmpeg command line
- [ ] Forced-narrative tracks are labelled as such
- [ ] Selections persist by language and characteristic, not by index
- [ ] System caption styling is honoured
- [ ] Selecting a subtitle does not trigger a video transcode — confirmed in the server log

## References

Decisions doc §5b; story map `A3-S4-T05`

---

# A3-S4-T06 · Render PGS bitmap subtitles in the fallback engine

```yaml
id: A3-S4-T06
type: Story
title: "Render PGS bitmap subtitles in the fallback engine"
parent: A3-S4
labels: []
```

## Context

UHD Blu-ray rips carry PGS subtitles — bitmap images, not text. **AVPlayer cannot render
them.** The alternatives are burning them into the video, which forces a full 4K transcode
and is ruled out, or rendering them in the fallback engine.

This is one of the two reasons the fallback engine exists at all, and selecting a PGS track
therefore moves the whole session onto it — with the costs that entails (A3-S4-T07).

## Requirements

1. Selecting a PGS subtitle track MUST route playback to the fallback engine, decided at
   `PlaybackInfo` time (A3-S1-T06), not after a rendering failure.
2. PGS subtitles MUST render correctly — positioned, timed and scaled to the video, with
   correct transparency.
3. The server MUST deliver the PGS track un-transcoded; the `.solo` profile advertises PGS
   support (A3-S1-T03) so it is copied, not burned in or converted.
4. **PGS MUST never be burned into the video** (A3-S4-T05).
5. The user MUST be told, before or at the point of selecting a PGS track, that doing so
   changes the playback path and costs AirPlay, PiP and native Now Playing.
6. Switching between a PGS and a text track MUST be possible, and MUST be handled as an
   engine change with position preserved.
7. In `.shared` mode PGS MUST NOT be available — text tracks only (A5-S3-T03) — and the
   loss MUST be stated rather than silent.

## Acceptance Criteria

- [ ] Selecting a PGS track routes playback to the fallback engine before playback starts
- [ ] PGS subtitles render with correct position, timing, scale and transparency
- [ ] The server log shows the PGS track copied, with no video transcode and no burn-in
- [ ] The user is told what selecting PGS costs before the switch happens
- [ ] Switching from PGS to a text track changes engine while preserving position
- [ ] PGS is unavailable in a watch party, and the loss is stated
- [ ] Rendering verified on both iOS and tvOS

## References

Decisions doc §5b; story map `A3-S4-T06`

---

# A3-S4-T07 · Wire Now Playing info and remote command centre by hand in the fallback engine

```yaml
id: A3-S4-T07
type: Story
title: "Wire Now Playing info and remote command centre by hand in the fallback engine"
parent: A3-S4
labels: []
related: [A3-S3-T02, A3-S4-T06]
```

## Context

Everything `AVPlayerViewController` provides for free on the AVPlayer path (A3-S4-T03) has
to be built here. **This is real engineering, not configuration**, and it is invoked
whenever the user has chosen lossless audio (A3-S3-T02) or is watching a PGS-subtitled
title (A3-S4-T06) — which, for a library of UHD Blu-ray rips, is not a rare case.

Offline playback of Original downloads also runs on this engine (A4-S4-T01, decisions doc
§5d), so this work covers that path too.

## Requirements

1. The fallback engine path MUST populate `MPNowPlayingInfoCenter` with title, episode
   identity, artwork, duration and current position, updated as playback proceeds.
2. `MPRemoteCommandCenter` play, pause, skip forward, skip backward and
   change-playback-position MUST be registered and MUST control the fallback engine.
3. The audio session MUST be configured for video playback, and interruptions and route
   changes MUST be handled explicitly — none of this is inherited.
4. Background playback MUST be handled explicitly, including what happens when the app is
   backgrounded during a fallback-engine session.
5. Now Playing state MUST be cleared correctly on stop, so a stale entry does not persist
   on the lock screen.
6. Where a capability genuinely cannot be provided on this engine — AirPlay video, PiP —
   the corresponding control MUST be hidden rather than shown and broken, and the reason
   MUST be discoverable by the user.
7. The behaviour delivered MUST be verified against the AVPlayer path side by side, so the
   two are as close as the engine allows.
8. This work MUST apply to offline Original playback as well as to online lossless and PGS
   sessions.

## Acceptance Criteria

- [ ] Lock screen shows correct title, episode identity, artwork, duration and position during fallback-engine playback
- [ ] Play, pause, skip and scrub from Control Center and accessories all control the fallback engine
- [ ] An incoming call pauses and resumes correctly, and the state change is reported to the server
- [ ] A route change is handled per platform convention
- [ ] Backgrounding behaves deliberately rather than incidentally
- [ ] Stopping clears the Now Playing entry with no stale lock-screen state
- [ ] AirPlay and PiP controls are hidden on this path, with the reason discoverable
- [ ] A side-by-side comparison with the AVPlayer path shows no unexplained differences
- [ ] Offline Original playback gets the same Now Playing and remote-command behaviour

## References

Decisions doc §5b, §5d; story map `A3-S4-T07`

---

# A3-S5 · Send it to another screen

```yaml
id: A3-S5
type: Feature
title: "Send it to another screen"
parent: A3
labels: []
```

## Context

Moving a session to a different device. AirPlay to the Apple TV, and Handoff to whichever
device the user picks up next. Chromecast is out of scope for an Apple-only v1.

The AirPlay reachability question is settled: the Apple TV is hardwired on the same LAN as
the server, so URL-handoff AirPlay works. That is only revisited if scope broadens to users
whose AirPlay target cannot reach the server.

## Scope

- A3-S5-T01 AirPlay by URL handoff to the Apple TV
- A3-S5-T02 Hand the session off to another of my devices

## References

Decisions doc open question 4; story map step `A3-S5`

---

# A3-S5-T01 · AirPlay by URL handoff to the Apple TV

```yaml
id: A3-S5-T01
type: Story
title: "AirPlay by URL handoff to the Apple TV"
parent: A3-S5
labels: []
```

## Context

Start something on the phone, send it to the TV. Because the Apple TV is on the same LAN
as the server, AirPlay can hand over the **URL** and let the Apple TV fetch the stream
itself — rather than mirroring, which re-encodes and looks worse.

## Requirements

1. AirPlay MUST be available from the player on the AVPlayer path, using the standard
   route-picker control.
2. AirPlay MUST hand off the stream **URL** so the Apple TV fetches the media directly, not
   mirror the device's screen.
3. Media request authentication (A1-S3-T01) MUST work from the AirPlay receiver's own
   requests. If the resolved mechanism is header injection, this ticket MUST establish
   whether URL-handoff AirPlay still works, since the receiver issues its own requests —
   and if it does not, the limitation MUST be recorded.
4. Playback position MUST carry across, and progress reporting (A3-S6-T01) MUST continue
   while playing on the AirPlay target.
5. Ending AirPlay MUST return playback to the device at the correct position.
6. AirPlay MUST be correctly unavailable on the fallback engine path, hidden rather than
   broken (A3-S4-T07).
7. The client MUST NOT assume the AirPlay target can always reach the server; where the
   handoff fails, it MUST report that rather than appearing to work.

## Acceptance Criteria

- [ ] The route picker appears in the player and lists the Apple TV
- [ ] Selecting it plays on the Apple TV via URL handoff, not screen mirroring — verified by picture quality and by the server seeing a request from the Apple TV
- [ ] Position carries across the handoff
- [ ] Progress reports continue while playing on the AirPlay target
- [ ] Ending AirPlay returns playback to the device at the right position
- [ ] Authentication of the receiver's own media requests is verified against A1-S3-T01's mechanism, and any limitation is recorded
- [ ] AirPlay is hidden on the fallback engine path
- [ ] A target that cannot reach the server produces a stated failure

## References

Decisions doc open question 4; story map `A3-S5-T01`

---

# A3-S5-T02 · Hand the session off to another of my devices

```yaml
id: A3-S5-T02
type: Story
title: "Hand the session off to another of my devices"
parent: A3-S5
labels: []
related: [A2-S2-T05]
```

## Context

The sending half of Handoff. This device advertises what it is playing, so another of the
user's devices can pick it up (A2-S2-T05).

Two mechanisms, both used: `NSUserActivity` for the immediate nearby case, and server-side
resume points via progress reporting for everything else.

## Requirements

1. During playback the client MUST publish an `NSUserActivity` describing the session, and
   MUST keep it current as playback proceeds.
2. The activity's user info MUST carry the Jellyfin `ItemId`, the current position, and the
   selected audio and subtitle tracks **by language and characteristic**, never by index.
3. The activity MUST be marked eligible for Handoff, and MUST be invalidated when playback
   stops.
4. Position in the activity MUST be updated at a sensible cadence — frequent enough to be
   useful, not so frequent as to churn.
5. The activity type MUST match the one the receiving side expects (A2-S2-T05) and MUST be
   declared in Info.plist.
6. Handoff MUST work from both the AVPlayer and fallback engine paths, since the receiving
   device resolves its own engine independently.
7. Server-side progress reporting (A3-S6-T01) MUST continue regardless, so the coarser
   resume path works when Handoff does not.
8. The activity MUST NOT carry credentials — no token, no server password. The receiving
   device authenticates on its own.

## Acceptance Criteria

- [ ] Playing on the iPhone makes a Handoff affordance appear on a nearby iPad and Apple TV
- [ ] The published activity carries item id, position and track selections by language and characteristic
- [ ] Position updates as playback proceeds
- [ ] Stopping playback invalidates the activity and removes the affordance
- [ ] Handoff works from both engine paths
- [ ] Server resume points remain correct independently of Handoff
- [ ] The activity payload contains no token or credential, verified by inspection

## References

Decisions doc §2; story map `A3-S5-T02`; receiving half `A2-S2-T05`

---

# A3-S6 · Finish and keep going

```yaml
id: A3-S6
type: Feature
title: "Finish and keep going"
parent: A3
labels: []
```

## Context

The end of one thing and the start of the next. Progress reporting lives here, and it is
load-bearing for the whole product: **every Continue Watching behaviour in A2-S2 sits on
top of it**, and resume does not function at all without it.

The credits-aware countdown and autoplay-next are the "one more episode" mechanics that
commercial apps do well and Jellyfin clients generally do not.

## Scope

- A3-S6-T01 Report Playing, Progress every 10s, and Stopped
- A3-S6-T02 Subscribe to /socket for live session events
- A3-S6-T03 Credits-aware countdown that shrinks to the corner
- A3-S6-T04 Autoplay the next episode

## References

Decisions doc §3; story map step `A3-S6`

---

# A3-S6-T01 · Report Playing, Progress every 10s, and Stopped

```yaml
id: A3-S6-T01
type: Story
title: "Report Playing, Progress every 10s, and Stopped"
parent: A3-S6
labels: []
```

## Context

**Required for resume to function at all.** The server's resume points, the Continue
Watching row, next-up, cross-device handoff and the watched state all derive from what the
client reports back. If this is wrong, everything in A2-S2 is wrong, and no amount of work
there will fix it.

## Requirements

1. The client MUST report `POST /Sessions/Playing` when playback starts, including
   `ItemId`, `PlaySessionId`, `MediaSourceId`, and the selected audio and subtitle stream
   indices.
2. The client MUST report `POST /Sessions/Playing/Progress` at approximately **10-second**
   intervals during playback, carrying the current position, paused state, volume and
   playback rate.
3. The client MUST report progress **immediately on state change** — pause, resume, seek,
   track change — in addition to the interval reports, rather than waiting for the next
   tick.
4. The client MUST report `POST /Sessions/Playing/Stopped` when playback ends, whether by
   the user leaving, the item finishing, an error, or the app being backgrounded or
   terminated.
5. Reporting MUST work identically on both engine paths. The fallback engine MUST report
   exactly as AVPlayer does.
6. Progress reports MUST NOT be sent while paused at a rate that churns the server — a
   paused session reports its paused state and then holds.
7. When the server is unreachable, reports MUST be **queued locally** and replayed on
   reconnect (A4-S4-T02), not dropped.
8. An item watched past the server's completion threshold MUST end up marked watched, with
   its resume point cleared.
9. Reporting MUST NOT block playback or the UI.

## Acceptance Criteria

- [ ] Starting playback produces a `Playing` report with item, session, source and stream indices
- [ ] Progress reports arrive at roughly 10-second intervals, verified by traffic capture
- [ ] Pausing, seeking and changing track each produce an immediate report
- [ ] Every exit path — user exit, item end, error, background, termination — produces a `Stopped` report
- [ ] Fallback engine playback produces reports identical in shape to AVPlayer's
- [ ] A paused session does not flood the server
- [ ] Reports made with the server unreachable are queued and replayed on reconnect
- [ ] Watching a title to the end marks it watched and clears its resume point on the server
- [ ] Playback and UI remain smooth during reporting

## References

Decisions doc §3; story map `A3-S6-T01`

---

# A3-S6-T02 · Subscribe to /socket for live session events

```yaml
id: A3-S6-T02
type: Story
title: "Subscribe to /socket for live session events"
parent: A3-S6
labels: []
```

## Context

The WebSocket at `/socket` carries live session events — library updates, session state,
and the remote-control messages that let another device drive this one. Remote control
itself is a later slice, but the connection is v1 because live session state and library
refresh depend on it.

## Requirements

1. The client MUST connect to the server's `/socket` WebSocket after authentication, using
   `wss://` when the base URL is `https://` and honouring any base path (A1-S3-T03).
2. The connection MUST authenticate using the same mechanism as API calls (A1-S2-T04).
3. The client MUST send the periodic keep-alive the server expects, and MUST respond to
   server pings, so the connection is not reaped.
4. Disconnections MUST trigger automatic reconnection with exponential backoff and a cap,
   without spinning when the server is down.
5. The connection MUST be torn down on backgrounding where the platform requires it, and
   re-established on foregrounding, without leaking sockets.
6. Received messages MUST be dispatched to typed handlers, and unknown message types MUST
   be ignored gracefully rather than failing.
7. Library-change events MUST be able to refresh affected views, so the library does not go
   stale during a session.
8. The client MUST function fully without the WebSocket — it is an enhancement, and its
   loss MUST NOT break browsing or playback.

## Acceptance Criteria

- [ ] The socket connects after sign-in and stays connected through an idle period
- [ ] It connects through a reverse proxy using `wss://` and the correct base path
- [ ] Keep-alives are sent and server pings answered, verified by traffic capture
- [ ] Killing the server causes backoff-limited reconnection attempts, not a tight loop
- [ ] Backgrounding and foregrounding leaves exactly one live socket
- [ ] An unknown message type is ignored without error
- [ ] A library change on the server refreshes the affected view
- [ ] Blocking the socket entirely leaves browsing and playback fully functional

## References

Decisions doc §3; story map `A3-S6-T02`

---

# A3-S6-T03 · Credits-aware countdown that shrinks to the corner

```yaml
id: A3-S6-T03
type: Story
title: "Credits-aware countdown that shrinks to the corner"
parent: A3-S6
labels: []
```

## Context

The shrink-to-corner-plus-timer pattern every commercial streaming app uses: as the credits
start, the video shrinks into a corner and a countdown to the next episode appears. It is
one of the prioritised gap-analysis features, and it is what makes autoplay (A3-S6-T04)
feel intentional rather than abrupt.

## Requirements

1. As an episode reaches its credits, the client MUST shrink the video into a corner and
   present the next episode with a visible countdown.
2. Credits detection MUST use the server's chapter or media-segment markers where present.
   Where they are absent, the client MUST fall back to a fixed offset from the end, and the
   fallback MUST be a named constant.
3. The countdown MUST be dismissible — the user can cancel it and keep watching the credits
   full-screen — and cancelling MUST NOT re-trigger for that item.
4. The user MUST be able to start the next episode immediately rather than waiting out the
   countdown.
5. Audio MUST continue during the shrink transition; the transition MUST NOT interrupt
   playback.
6. The countdown MUST NOT appear for the last episode of a series, or where there is no
   next-up (A2-S2-T02).
7. It MUST NOT appear for films unless a next item genuinely exists.
8. The behaviour MUST work on both engine paths, and MUST be operable with the Siri Remote
   on tvOS.
9. It MUST be disableable in settings, for users who do not want it.

## Acceptance Criteria

- [ ] At the credits of an episode, the video shrinks to a corner with a visible countdown of the next episode
- [ ] Marker-based detection is used where markers exist; the fixed-offset fallback is a named constant
- [ ] Dismissing returns to full-screen playback and does not re-trigger for that item
- [ ] The next episode can be started immediately from the overlay
- [ ] Audio continues uninterrupted through the transition
- [ ] The last episode of a series shows no countdown
- [ ] A film with no next item shows no countdown
- [ ] The overlay is fully operable with the Siri Remote
- [ ] Disabling it in settings suppresses it entirely

## References

Decisions doc §2; story map `A3-S6-T03`

---

# A3-S6-T04 · Autoplay the next episode

```yaml
id: A3-S6-T04
type: Story
title: "Autoplay the next episode"
parent: A3-S6
labels: []
```

## Context

The countdown (A3-S6-T03) running out starts the next episode. It has to use the same
next-up resolution as Continue Watching (A2-S2-T02), so what the row promises and what
autoplay does never disagree.

## Requirements

1. When the countdown completes, the client MUST begin playback of the next-up episode
   without further interaction.
2. Next-up resolution MUST use the same path as A2-S2-T02 — `GET /Shows/NextUp` — including
   across a season boundary.
3. The transition MUST report the previous item stopped and the new item playing
   (A3-S6-T01), and MUST establish a new `PlaySessionId`.
4. A new `PlaybackInfo` request MUST be made for the next episode; the previous decision
   MUST NOT be reused, since the next episode may have different streams.
5. Engine selection MUST be re-evaluated for the new item (A3-S1-T06) — the next episode may
   need a different engine than the last.
6. Audio and subtitle selections MUST carry over by **language and characteristic**, never
   by index.
7. Autoplay MUST stop at the end of a season only if there is genuinely no next episode; a
   next season MUST continue.
8. Consecutive autoplays MUST NOT leak player instances or server-side transcodes — each
   transition MUST tear down the previous session cleanly.
9. Autoplay MUST be disableable in settings, independently of the countdown overlay.

## Acceptance Criteria

- [ ] Letting the countdown finish starts the next episode automatically
- [ ] Autoplay and Continue Watching resolve to the same next episode
- [ ] A season boundary is crossed without stopping
- [ ] The transition reports stopped for the old item and playing for the new, with a fresh `PlaySessionId`
- [ ] A new `PlaybackInfo` request is made for each episode
- [ ] An episode requiring the fallback engine following one on AVPlayer switches engines correctly
- [ ] Audio and subtitle selections carry over by language and characteristic
- [ ] Five consecutive autoplays leave no leaked players and no orphaned server transcodes
- [ ] Disabling autoplay in settings stops it while leaving the countdown behaviour configurable

## References

Decisions doc §2; story map `A3-S6-T04`
