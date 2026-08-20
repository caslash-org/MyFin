# A4 · Watch it offline

```yaml
id: A4
type: Epic
title: "Watch it offline"
parent: null
labels: []
```

## Context

Downloads, for planes, trains and anywhere the server is not reachable. "Smart Downloads"
is a prioritised feature from the gap analysis: auto-fetch the next episode, auto-delete
what has been watched, and a background queue.

Two decisions shape this epic, and both add engineering rather than removing it.

**Per-download quality choice.** The user picks a quality per download, from a
reduced-bitrate variant up to the untouched original. Original is a byte-for-byte copy via
`GET /Items/{id}/Download` and costs the server nothing. A reduced-bitrate variant requires
a **server-side transcode held alive for the duration of the download** — which brings
failure modes, background-survival requirements and two-phase progress reporting that the
original path simply does not have. This is a scope increase, not a toggle, and it carries
the majority of this epic's engineering risk.

**Offline Original playback uses the fallback engine.** An Original download is a Matroska
`.mkv` and AVPlayer cannot open it. Online this never surfaces because Jellyfin remuxes to
fMP4 on the fly; offline there is no server to do that. Offline playback of an Original
therefore routes to VLCKit/MPVKit regardless of its audio and subtitle formats, giving up
native Dolby Vision, AirPlay and PiP for those items.

## Scope

- A4-S1 Choose what to download
- A4-S2 Get it onto the device
- A4-S3 Keep downloads current
- A4-S4 Watch and manage offline

## References

Decisions doc §3a, §5d, open questions 3 and 11; story map activity `A4`

---

# A4-S1 · Choose what to download

```yaml
id: A4-S1
type: Feature
title: "Choose what to download"
parent: A4
labels: []
```

## Context

The selection moment. The client already knows both the source profile and the profile it
would produce, so the choice can be expressed in terms the user actually cares about —
roughly how much space it takes and what survives — rather than in bitrate numbers.

## Scope

- A4-S1-T01 Download from an item or an episode
- A4-S1-T02 Quality picker labelled by size and what is preserved, not by bitrate
- A4-S1-T03 Compute the profile diff at selection time

## References

Decisions doc §3a; story map step `A4-S1`

---

# A4-S1-T01 · Download from an item or an episode

```yaml
id: A4-S1-T01
type: Story
title: "Download from an item or an episode"
parent: A4-S1
labels: []
```

## Context

The entry point. A download action on a film, on an episode, and in the episode list —
wherever the user is when they decide they want something offline.

## Requirements

1. A download action MUST be available on movie detail (A2-S4-T01), on episode detail, and
   on episodes within a season list (A2-S4-T02).
2. Selecting it MUST present the quality picker (A4-S1-T02) rather than starting a download
   at an assumed quality.
3. Download state MUST be visible wherever the item appears — not downloaded, queued,
   downloading with progress, downloaded, or failed.
4. An item already downloaded MUST offer delete (A4-S4-T04) rather than a second download.
5. An in-progress download MUST offer pause and cancel from the same place (A4-S2-T06).
6. Starting a download MUST NOT block the UI or interrupt anything playing.
7. The client MUST refuse, with a stated reason, when there is insufficient free space for
   the selected quality — checked before starting, not discovered part-way through.
8. Download records MUST persist across app launches and termination.

## Acceptance Criteria

- [ ] The download action is present on movie detail, episode detail and in an episode list
- [ ] It opens the quality picker rather than starting immediately
- [ ] Download state is visible on the item wherever it appears, and updates live
- [ ] A downloaded item offers delete instead of download
- [ ] An in-progress download offers pause and cancel
- [ ] Starting a download does not interrupt playback or block the UI
- [ ] Selecting a quality larger than the free space is refused up front with the reason stated
- [ ] Download records survive app termination

## References

Story map `A4-S1-T01`

---

# A4-S1-T02 · Quality picker labelled by size and what is preserved, not by bitrate

```yaml
id: A4-S1-T02
type: Story
title: "Quality picker labelled by size and what is preserved, not by bitrate"
parent: A4-S1
labels: []
```

## Context

The quality ladder should express what the user actually cares about — approximate file
size and what is preserved — rather than raw bitrate numbers. **"Original (58 GB, Dolby
Vision + TrueHD)" is a more useful label than "80 Mbps."** The client already knows both
profiles at selection time, so the difference is free to compute (A4-S1-T03).

There is a second thing the picker has to say. An Original download is a Matroska file and
plays offline through the **fallback engine**, not AVPlayer — so choosing Original trades
AirPlay, PiP and native Dolby Vision for offline playback of that download. That is a real
tradeoff and it belongs at the point of choosing, not as a surprise on a plane.

## Requirements

1. The picker MUST offer a ladder from a reduced-bitrate variant up to the untouched
   original.
2. Every option MUST be labelled with an **approximate file size** and **what is
   preserved** — video range, audio format, subtitle formats. Raw bitrate MUST NOT be the
   primary label.
3. Approximate size MUST be derived from the source's size and the target bitrate, and MUST
   be presented as approximate rather than as an exact figure.
4. The Original option MUST state that it plays offline through the fallback engine, and
   that this costs AirPlay, PiP and native Dolby Vision for that download.
5. The picker MUST show what each reduced option **loses** relative to the original, using
   the computed diff (A4-S1-T03) — not a generic "lower quality" label.
6. Options that would exceed available storage MUST be marked as such rather than silently
   offered and then refused.
7. The ladder MUST adapt to the source: a title with no lossless audio MUST NOT advertise
   preserving lossless audio at any tier.
8. The chosen quality MUST be recorded on the download so that offline engine selection
   (A4-S4-T01) and the downloads screen (A4-S4-T03) can both use it.

## Acceptance Criteria

- [ ] Each option reads as size plus what is preserved, e.g. "Original (58 GB, Dolby Vision + TrueHD Atmos)"
- [ ] No option is labelled primarily by bitrate
- [ ] Sizes are presented as approximate and are within a sensible margin of the actual result
- [ ] The Original option states the fallback-engine consequence, naming AirPlay, PiP and Dolby Vision
- [ ] Each reduced option names what it loses relative to the original
- [ ] Options exceeding free space are marked before selection
- [ ] A title with only lossy audio never advertises lossless preservation
- [ ] The selected quality is persisted on the download record

## References

Decisions doc §3a, §5d, open questions 3 and 11; story map `A4-S1-T02`

---

# A4-S1-T03 · Compute the profile diff at selection time

```yaml
id: A4-S1-T03
type: Story
title: "Compute the profile diff at selection time"
parent: A4-S1
labels: []
```

## Context

The client already knows the source's streams and the profile each quality tier would
produce, so **the diff is free to compute**. This is the same computation the watch-party
messaging uses (A5-S3-T01) — state the actual delta, not a vague quality label.

## Requirements

1. A reusable function MUST compute the difference between two media profiles and return a
   structured, human-presentable delta: video range change, audio format and channel
   change, subtitle format change, approximate size change.
2. The same function MUST serve both the download picker (A4-S1-T02) and the watch-party
   messaging (A5-S3-T01). There MUST NOT be two implementations of "what changes".
3. The diff MUST name specifics — "Dolby Vision → HDR10", "TrueHD Atmos 7.1 → Dolby
   Digital+ 5.1" — never a generic "reduced quality".
4. Where nothing material changes, the function MUST return an empty delta so callers can
   show nothing (A5-S3-T02).
5. Computation MUST be local and synchronous, using metadata the client already holds. It
   MUST NOT require an extra server round trip.
6. The function MUST be pure and unit-tested across representative combinations.
7. Presentation MUST be separated from computation, so the same delta can be rendered
   differently in a picker and in a watch-party message.

## Acceptance Criteria

- [ ] A single diff function exists and is called by both the download picker and the watch-party messaging
- [ ] A DV + TrueHD source against an E-AC-3 tier yields a delta naming both changes specifically
- [ ] Identical profiles yield an empty delta
- [ ] The computation requires no additional network request
- [ ] The function is pure and covered by unit tests over representative combinations
- [ ] Rendering is separate from computation, verified by the two different presentations

## References

Decisions doc §3a, §6; story map `A4-S1-T03`

---

# A4-S2 · Get it onto the device

```yaml
id: A4-S2
type: Feature
title: "Get it onto the device"
parent: A4
labels: []
```

## Context

The transfer itself, and where the engineering risk in this epic concentrates.

Two mechanisms, with very different cost profiles:

| Choice | Mechanism | Cost |
|---|---|---|
| Original | `GET /Items/{id}/Download` — byte-for-byte file copy | None server-side. Can be 60 GB+ for a UHD remux. |
| Reduced bitrate | Server-side transcode to a target bitrate, then download | Holds a transcode alive for the duration |

The reduced-bitrate path brings failure modes the original path does not have: the
transcode can outlive the app session, it can fail or be reaped mid-download, progress
spans two server-side phases that do not map onto one bar, and server load becomes
user-triggered in a way it otherwise is not — a 4K transcode on the OptiPlex for a download
costs the same as one for playback.

## Scope

- A4-S2-T01 Original file via /Items/{id}/Download
- A4-S2-T02 Reduced-bitrate download via a server-side transcode
- A4-S2-T03 Background URLSession that survives termination
- A4-S2-T04 Handle a transcode that fails or is reaped mid-download
- A4-S2-T05 Progress across both the transcode and the transfer phase
- A4-S2-T06 Pause, resume and cancel

## References

Decisions doc §3a; story map step `A4-S2`

---

# A4-S2-T01 · Original file via /Items/{id}/Download

```yaml
id: A4-S2-T01
type: Story
title: "Original file via /Items/{id}/Download"
parent: A4-S2
labels: []
```

## Context

The simple path: a byte-for-byte file copy, no server-side cost, **and none of the failure
modes the transcoded path has**. It can also be 60 GB+ for a UHD remux.

What lands on the device is a Matroska `.mkv`, so the download record must persist enough
metadata for the offline engine selection (A4-S4-T01) to work with no server to ask.

## Requirements

1. Original downloads MUST use `GET /Items/{id}/Download`, a byte-for-byte copy with no
   server-side processing.
2. The download MUST persist a record containing: item id, container, video codec and Dolby
   Vision profile, audio codecs and channel layouts, subtitle formats and languages, file
   size, and the selected quality tier. **Offline engine selection has no `PlaybackInfo`
   call to derive from, so this metadata is the only source.**
3. The file MUST be stored in a directory excluded from iCloud/iTunes backup, and MUST NOT
   be placed anywhere the system may purge without the client knowing.
4. Transfers MUST support HTTP range requests so an interrupted download resumes from where
   it stopped rather than restarting a 60 GB copy.
5. Integrity MUST be verified on completion — at minimum the transferred size against the
   expected size — and a mismatch MUST mark the download failed rather than leaving a
   corrupt file marked complete.
6. The download MUST authenticate with the standard `Authorization` header (A1-S2-T04).
7. Free space MUST be checked before starting and monitored during; running out MUST fail
   cleanly with the reason stated and MUST NOT leave a partial file consuming space
   indefinitely.
8. This path MUST NOT hold any server-side transcode open.

## Acceptance Criteria

- [ ] An Original download fetches via `/Items/{id}/Download` with no transcode started on the server
- [ ] The persisted record contains container, video codec, DV profile, audio codecs, subtitle formats and size
- [ ] The file lands in a backup-excluded directory
- [ ] Killing the network mid-download and resuming continues from the previous offset rather than restarting
- [ ] A truncated transfer is detected and marked failed, not marked complete
- [ ] Filling the disk mid-download fails cleanly and cleans up the partial file
- [ ] The server's active-encodings state is empty throughout

## References

Decisions doc §3a, §5d; story map `A4-S2-T01`

---

# A4-S2-T02 · Reduced-bitrate download via a server-side transcode

```yaml
id: A4-S2-T02
type: Story
title: "Reduced-bitrate download via a server-side transcode"
parent: A4-S2
labels: [risk:high, needs-server]
```

## Context

**This is a scope increase, not a variation on "download an episode", and it carries the
majority of the download feature's engineering risk.**

A reduced-bitrate download requires the server to transcode to a target bitrate and hold
that transcode alive for the duration of the transfer. Concretely, that means:

- the transcode may outlive the app session, so the download must survive backgrounding
  and app termination (A4-S2-T03);
- the transcode can fail or be reaped mid-download — a failure mode the original-file path
  simply does not have (A4-S2-T04);
- progress spans two server-side phases that do not map cleanly onto one progress bar
  (A4-S2-T05);
- **server load becomes user-triggered in a way it otherwise is not.** A 4K transcode on
  the OptiPlex for a download costs exactly the same as one for playback.

## Requirements

1. A reduced-bitrate download MUST request a server-side transcode at the selected target
   bitrate and transfer the result.
2. The client MUST hold and track the resulting `PlaySessionId` or transcode identifier for
   the download's whole lifetime, so the transcode can be monitored and stopped.
3. The transcode MUST be explicitly stopped when the download completes, fails or is
   cancelled — the client MUST NOT leave the OptiPlex encoding for an abandoned download.
4. The client MUST limit how many transcoding downloads run concurrently. **Decision made
   while drafting: at most one concurrent transcoding download**, because a single 4K
   transcode already saturates the target hardware and a second would degrade any live
   playback. Original downloads are not subject to this limit — they cost the server
   nothing.
5. Starting a transcoding download while playback is active MUST be surfaced to the user as
   something that may affect playback, rather than silently competing for the server.
6. The target profile MUST come from the quality tier the user selected (A4-S1-T02) and
   MUST be recorded on the download record.
7. The resulting file MUST be in a container and codec set the client can play offline —
   for reduced tiers this means an AVPlayer-compatible result, so reduced downloads do
   **not** need the fallback engine (contrast A4-S4-T01).
8. Failures at any stage MUST be distinguishable: transcode failed to start, transcode
   failed mid-way, transfer failed.

## Acceptance Criteria

- [ ] Selecting a reduced tier starts a server-side transcode at that bitrate, verified in the server's active encodings
- [ ] The transcode identifier is tracked for the download's whole lifetime
- [ ] Completing, failing or cancelling the download stops the transcode — verified as absent from active encodings afterwards
- [ ] A second transcoding download queues rather than starting concurrently
- [ ] Original downloads are not blocked by the concurrency limit
- [ ] Starting a transcoding download during playback warns the user
- [ ] The resulting file plays offline through AVPlayer, not the fallback engine
- [ ] The three failure categories produce three distinguishable states

## References

Decisions doc §3a; story map `A4-S2-T02`

---

# A4-S2-T03 · Background URLSession that survives termination

```yaml
id: A4-S2-T03
type: Story
title: "Background URLSession that survives termination"
parent: A4-S2
labels: [blocked]
blocked_by: [A4-S2-T02]
```

## Context

A 60 GB download does not finish while the user watches the screen. **The transcode may
outlive the app session, and the download must survive backgrounding *and* app
termination.** That means a `URLSession` background configuration, not an in-process
download that dies with the app.

## Requirements

1. All downloads MUST use a `URLSession` with a **background configuration**, so transfers
   continue when the app is backgrounded and resume after termination.
2. The app MUST implement `handleEventsForBackgroundURLSession` and MUST correctly complete
   or re-attach to transfers when relaunched by the system.
3. Download state MUST be persisted outside the session — on relaunch the client MUST
   reconcile persisted records against the session's live tasks, adopting tasks still
   running and re-queuing those that are not.
4. Completion handling MUST be idempotent, so a transfer completing during a relaunch is
   not processed twice.
5. For transcoding downloads (A4-S2-T02), the client MUST re-establish its knowledge of the
   server-side transcode on relaunch — including recognising that the transcode was reaped
   while the app was gone (A4-S2-T04).
6. The background session MUST be configured with sensible discretionary and cellular
   policies, and MUST NOT silently consume cellular data where the user would not expect it.
7. Files MUST be moved from the session's temporary location to their final destination
   promptly on completion, since the system deletes the temporary file after the delegate
   call returns.
8. The client MUST handle the system suspending or throttling background transfers without
   treating it as a failure.

## Acceptance Criteria

- [ ] A download continues while the app is backgrounded
- [ ] Force-quitting the app and relaunching finds the download continued or correctly resumed
- [ ] The system relaunching the app for a completed background transfer completes it correctly
- [ ] Persisted records reconcile against live tasks on launch, with no orphans and no duplicates
- [ ] Completion processing is idempotent under a repeated callback
- [ ] A transcoding download whose transcode was reaped while the app was terminated is detected on relaunch
- [ ] Cellular behaviour matches the configured policy
- [ ] The completed file is moved out of the temporary location before the delegate returns
- [ ] System throttling shows as slow, not as failed

## References

Decisions doc §3a; story map `A4-S2-T03`; blocked by `A4-S2-T02`

---

# A4-S2-T04 · Handle a transcode that fails or is reaped mid-download

```yaml
id: A4-S2-T04
type: Story
title: "Handle a transcode that fails or is reaped mid-download"
parent: A4-S2
labels: [blocked]
blocked_by: [A4-S2-T02]
```

## Context

**A failure mode the original-file path simply does not have.** A server-side transcode
held open for a download can be killed by a server restart, reaped by the server's own
inactivity handling, or fail outright — mid-transfer, and possibly while the app is not
even running.

The failure needs to be recognised as a transcode failure rather than a network error,
because the recovery is different: a network error resumes; a reaped transcode cannot be
resumed and needs a new one.

## Requirements

1. The client MUST detect a failed or reaped transcode distinctly from a network failure,
   and MUST NOT retry it as though the bytes were still there.
2. Detection MUST cover: the transfer returning an error or unexpected EOF, the server
   reporting the encoding no longer active, and the app relaunching to find the transcode
   gone (A4-S2-T03).
3. On detection the client MUST mark the download failed with a stated, specific reason —
   not a generic "download failed".
4. Partial data from a reaped transcode MUST be discarded. It MUST NOT be treated as a
   resumable partial file, because the new transcode's output will not align with it.
5. Retry MUST start a **new** transcode from the beginning, and MUST be an explicit action
   or a bounded automatic retry — never an unbounded loop that repeatedly loads the server.
6. Repeated failures on the same item MUST stop retrying and tell the user, rather than
   hammering the OptiPlex.
7. The client SHOULD offer the Original download as an alternative when a transcoding
   download fails repeatedly, since that path has none of these failure modes.
8. Failed downloads MUST leave no partial files consuming storage.

## Acceptance Criteria

- [ ] Restarting the server mid-download marks the download failed with a transcode-specific reason
- [ ] The failure is distinguishable from a network drop in both the UI and the log
- [ ] Partial data from the reaped transcode is discarded, not resumed
- [ ] Retrying starts a fresh transcode from the beginning
- [ ] Automatic retries are bounded, and repeated failure stops with a message
- [ ] Repeated failure offers the Original download as an alternative
- [ ] No partial file remains on disk after a failure, verified by inspecting the download directory
- [ ] A transcode reaped while the app was terminated is detected and reported on relaunch

## References

Decisions doc §3a; story map `A4-S2-T04`; blocked by `A4-S2-T02`

---

# A4-S2-T05 · Progress across both the transcode and the transfer phase

```yaml
id: A4-S2-T05
type: Story
title: "Progress across both the transcode and the transfer phase"
parent: A4-S2
labels: [blocked]
blocked_by: [A4-S2-T02]
```

## Context

A transcoding download has **two server-side phases that do not map cleanly onto one
progress bar**. The server is encoding, and the client is transferring, and they overlap
in ways a single percentage cannot honestly express. The story map is explicit that the
acceptance criteria must decide what the user actually sees during phase one.

## Requirements

1. **Decision made while drafting: show two labelled phases, never one blended
   percentage.**
   - **Phase 1, "Preparing on server"** — shown from the moment the transcode is requested
     until the transfer has meaningful throughput. Where the server reports transcode
     progress, show it; where it does not, show an indeterminate indicator with the phase
     label. Never fabricate a percentage.
   - **Phase 2, "Downloading"** — a determinate percentage of bytes transferred against
     expected size, with a transfer rate.
   A single blended bar is prohibited: it either stalls at a low number or jumps, and both
   read as broken.
2. The phase MUST be visible wherever download progress is shown — item detail, downloads
   screen, and any queue view.
3. Original downloads (A4-S2-T01) MUST show **only** phase 2, since they have no preparation
   phase. The UI MUST NOT show an empty phase 1 for them.
4. An estimated time remaining MUST only be shown when it can be estimated honestly — in
   phase 2 once a rate is established, not during phase 1.
5. Progress MUST continue updating while the app is backgrounded, and MUST be accurate on
   return rather than jumping from a stale value.
6. A stalled transfer MUST be distinguishable from a slow one, with a stall surfaced after a
   defined period rather than showing a frozen bar indefinitely.
7. Expected size MUST come from the tier estimate (A4-S1-T02) where the server does not
   provide a content length, and MUST be corrected once the real size is known.

## Acceptance Criteria

- [ ] A transcoding download shows "Preparing on server" then "Downloading", as two labelled phases
- [ ] No single blended percentage spans both phases
- [ ] Phase 1 shows server-reported progress where available and an indeterminate indicator otherwise, never an invented number
- [ ] An Original download shows only the downloading phase
- [ ] Time remaining appears only in phase 2 once a rate is established
- [ ] Backgrounding and returning shows current progress, not a stale value
- [ ] A stalled transfer is reported as stalled after the defined period
- [ ] Progress is consistent across item detail, downloads screen and queue view

## References

Decisions doc §3a; story map `A4-S2-T05`; blocked by `A4-S2-T02`

---

# A4-S2-T06 · Pause, resume and cancel

```yaml
id: A4-S2-T06
type: Story
title: "Pause, resume and cancel"
parent: A4-S2
labels: []
```

## Context

Basic control over a transfer that may run for an hour. It behaves differently on the two
paths, and the difference has to be handled rather than papered over: an Original download
pauses and resumes by byte offset, while a transcoding download's server-side transcode may
not survive a long pause at all.

## Requirements

1. The user MUST be able to pause, resume and cancel any download, from item detail and
   from the downloads screen.
2. Pausing an **Original** download MUST preserve the partial file and resume from its byte
   offset via a range request (A4-S2-T01).
3. Pausing a **transcoding** download MUST be handled explicitly: either the transcode is
   kept alive, or it is stopped and resuming starts a new one. **Decision made while
   drafting: stop the transcode on pause and start a new one on resume**, because holding a
   4K transcode open indefinitely for a paused download is exactly the server load this
   epic is trying to avoid. The consequence — resuming restarts the transfer — MUST be
   stated to the user when they pause.
4. Cancelling MUST stop any server-side transcode, delete the partial file, and remove the
   download record.
5. Cancelling MUST be confirmed where meaningful progress would be lost.
6. Pause, resume and cancel MUST work while the app is backgrounded and after relaunch
   (A4-S2-T03).
7. Automatic pausing MUST occur when a required condition is lost — the server becomes
   unreachable, or authentication fails (A1-S2-T06) — with automatic resume when it returns,
   rather than failing the download.
8. State transitions MUST be atomic; a download MUST never be left in an indeterminate
   state after an interrupted transition.

## Acceptance Criteria

- [ ] Pause, resume and cancel are available from item detail and the downloads screen
- [ ] Pausing an Original download and resuming continues from the previous offset
- [ ] Pausing a transcoding download stops the server-side transcode, verified in active encodings
- [ ] The user is told, at pause time, that resuming a transcoding download restarts the transfer
- [ ] Cancelling stops the transcode, deletes the partial file and removes the record
- [ ] Cancelling a substantially complete download asks for confirmation
- [ ] Pause and resume work across backgrounding and relaunch
- [ ] Losing the server pauses rather than failing, and reconnecting resumes
- [ ] Interrupting the app mid-transition leaves a coherent state on relaunch

## References

Story map `A4-S2-T06`

---

# A4-S3 · Keep downloads current

```yaml
id: A4-S3
type: Feature
title: "Keep downloads current"
parent: A4
labels: []
```

## Context

The "smart" in Smart Downloads: the next episode is there before the user asks, watched
episodes clear themselves out, and the whole thing runs in the background without being
babysat.

## Scope

- A4-S3-T01 Auto-fetch the next episode
- A4-S3-T02 Auto-delete watched downloads
- A4-S3-T03 Background download queue

## References

Decisions doc §2; story map step `A4-S3`

---

# A4-S3-T01 · Auto-fetch the next episode

```yaml
id: A4-S3-T01
type: Story
title: "Auto-fetch the next episode"
parent: A4-S3
labels: []
```

## Context

Finishing a downloaded episode should leave the next one already on the device. The
mechanic every commercial app uses, and the reason downloads stop being a chore.

## Requirements

1. When the user finishes a downloaded episode, the client MUST enqueue the next-up episode
   (A2-S2-T02) for download.
2. The client MUST maintain a configurable number of episodes ahead. **Decision made while
   drafting: the default is 1 episode ahead**, because the library is UHD remuxes and even a
   reduced tier is large; the user can raise it.
3. Auto-fetched downloads MUST use the same quality tier the user chose for the previous
   episode of that series, so the choice is not re-asked every time.
4. Auto-fetch MUST be enabled per series, not globally-on. Downloading one episode of a
   series MUST be the signal that opts that series in, and the user MUST be able to turn it
   off.
5. Auto-fetch MUST respect available storage and MUST NOT fill the device; it MUST stop and
   report rather than failing repeatedly.
6. Auto-fetch MUST cross season boundaries, using the same next-up resolution as everything
   else.
7. It MUST stop at the end of a series rather than looping.
8. Auto-fetched downloads MUST be distinguishable from user-requested ones on the downloads
   screen, since they are the ones auto-delete (A4-S3-T02) will manage.

## Acceptance Criteria

- [ ] Finishing a downloaded episode enqueues the next one automatically
- [ ] The configured depth is respected, defaulting to one episode ahead
- [ ] Auto-fetched episodes use the same quality tier as the previous episode of that series
- [ ] Auto-fetch applies only to series the user has downloaded from, and can be turned off per series
- [ ] Low storage stops auto-fetch with a message rather than repeated failures
- [ ] A season boundary is crossed automatically
- [ ] The end of a series stops auto-fetch without looping
- [ ] Auto-fetched downloads are visually distinguishable from manual ones

## References

Decisions doc §2; story map `A4-S3-T01`

---

# A4-S3-T02 · Auto-delete watched downloads

```yaml
id: A4-S3-T02
type: Story
title: "Auto-delete watched downloads"
parent: A4-S3
labels: []
```

## Context

The other half of keeping downloads current. A UHD library fills a device quickly, and
episodes the user has finished have no reason to stay.

Deleting a user's data automatically deserves care: the rule must be predictable, visible,
and overridable.

## Requirements

1. A downloaded episode MUST be deleted automatically once it has been **watched to
   completion**, using the same completion threshold the server uses for marking watched.
2. **Decision made while drafting: deletion MUST be deferred, not immediate.** The download
   is removed on the next queue run after completion, not the instant the credits roll —
   so that a user who backs out and re-watches immediately does not have to re-download.
3. Auto-delete MUST apply only to **auto-fetched** downloads by default (A4-S3-T01).
   User-requested downloads MUST be kept unless the user opts them in, because an explicit
   download is an explicit intent to keep.
4. The user MUST be able to disable auto-delete entirely, and MUST be able to exempt an
   individual download.
5. Films MUST NOT be auto-deleted by default — they are far more likely to be deliberate,
   long-lived downloads.
6. Deletion MUST free the storage immediately and MUST update the downloads screen
   (A4-S4-T03).
7. Auto-delete MUST NOT run while the item is playing, and MUST NOT delete a partially
   watched item under any circumstances.
8. Every automatic deletion MUST be logged, so unexpected disappearances are diagnosable.

## Acceptance Criteria

- [ ] An auto-fetched episode watched to completion is removed on the next queue run
- [ ] Deletion is deferred, not instant — re-watching immediately after finishing does not require a re-download
- [ ] A user-requested download is not auto-deleted unless opted in
- [ ] Auto-delete can be disabled globally and per download
- [ ] Films are never auto-deleted by default
- [ ] Deleted downloads free their storage and disappear from the downloads screen
- [ ] A partially watched item is never deleted
- [ ] Each automatic deletion appears in the log

## References

Decisions doc §2; story map `A4-S3-T02`

---

# A4-S3-T03 · Background download queue

```yaml
id: A4-S3-T03
type: Story
title: "Background download queue"
parent: A4-S3
labels: []
```

## Context

The scheduler underneath everything else in this step. Downloads are queued rather than all
started at once, ordered sensibly, and constrained by the concurrency rules the transcoding
path imposes (A4-S2-T02).

## Requirements

1. Downloads MUST be managed by a persistent queue that survives backgrounding, termination
   and relaunch (A4-S2-T03).
2. The queue MUST enforce concurrency limits: at most one transcoding download at a time
   (A4-S2-T02), with a separate, higher limit for Original downloads.
3. Queue order MUST be deterministic and visible: user-requested downloads MUST take
   priority over auto-fetched ones, and within each group, earlier requests first.
4. The user MUST be able to see the queue, reorder it, and remove items from it.
5. The queue MUST pause as a whole when a global condition fails — no network, server
   unreachable, storage exhausted — and resume when it clears, without losing order.
6. The queue MUST retry transient failures with backoff, and MUST hand permanent failures to
   the failure handling in A4-S2-T04 rather than retrying indefinitely.
7. Queue state changes MUST be observable by the UI, so progress and state are consistent
   everywhere they appear.
8. The queue MUST NOT start work that would obviously fail — an item whose size exceeds free
   space MUST be held with the reason stated rather than started and failed.

## Acceptance Criteria

- [ ] Queued downloads start in order and survive backgrounding, termination and relaunch
- [ ] Two transcoding downloads never run concurrently; multiple Original downloads may, up to their limit
- [ ] A user-requested download queued after an auto-fetched one starts first
- [ ] The queue is visible, reorderable, and items can be removed
- [ ] Losing the network pauses the whole queue and reconnecting resumes it in the same order
- [ ] Transient failures retry with backoff; permanent ones stop and report
- [ ] Queue state is consistent across item detail, downloads screen and queue view
- [ ] An item too large for free space is held with the reason stated, not started

## References

Decisions doc §2; story map `A4-S3-T03`

---

# A4-S4 · Watch and manage offline

```yaml
id: A4-S4
type: Feature
title: "Watch and manage offline"
parent: A4
labels: []
```

## Context

Using what has been downloaded, with the server entirely absent — not merely slow. This is
where the offline-engine decision lands, and where progress recorded on a plane has to
survive until there is a server to tell.

## Scope

- A4-S4-T01 Play a download with no server reachable
- A4-S4-T02 Queue progress reports and sync on reconnect
- A4-S4-T03 Downloads screen showing storage used
- A4-S4-T04 Delete a download to free space

## References

Decisions doc §5d; story map step `A4-S4`

---

# A4-S4-T01 · Play a download with no server reachable

```yaml
id: A4-S4-T01
type: Story
title: "Play a download with no server reachable"
parent: A4-S4
labels: []
related: [A4-S1-T02, A4-S2-T01, A3-S4-T07]
```

## Context

**Must work with the server entirely unreachable, not merely slow.** No `PlaybackInfo`
call, no image fetches, no progress reporting — nothing that assumes a server.

**Resolved decision (decisions doc §5d).** An Original download is a byte-for-byte `.mkv`
and **AVPlayer cannot open Matroska**. Online this never surfaces, because Jellyfin remuxes
to fMP4 on the fly; offline there is no server to do that. Offline playback of an Original
therefore routes to the **fallback engine** regardless of its audio and subtitle formats.
Reduced-bitrate downloads were transcoded server-side to the client's own profile and play
on AVPlayer offline as normal.

Accepted losses on offline Originals: no native Dolby Vision, no AirPlay, no PiP, and Now
Playing wired by hand (A3-S4-T07).

## Requirements

1. Playing a download MUST work with the server entirely unreachable — no network calls of
   any kind on the playback path.
2. **Engine selection offline MUST come from the download's persisted metadata** (A4-S2-T01),
   not from a `PlaybackInfo` call:
   - Matroska container (an Original download) → **fallback engine**, regardless of audio
     and subtitle formats;
   - AVPlayer-compatible container (a reduced-bitrate download) → **AVPlayer**.
3. The engine rule MUST be keyed on the persisted container, not on a playback failure.
   There MUST be no "AVPlayer failed, try VLC" path.
4. Offline playback MUST resume from the locally recorded position, and MUST record
   progress locally for later sync (A4-S4-T02).
5. Audio and subtitle track selection MUST work offline on both engines, using the persisted
   stream metadata rather than a server query.
6. Artwork MUST come from the on-device cache (A2-S1-T04); a missing image MUST render a
   placeholder rather than blocking playback.
7. Where a capability is unavailable because the item is on the fallback engine — AirPlay,
   PiP, native Dolby Vision — the control MUST be hidden and the reason discoverable, matching
   what the quality picker warned about (A4-S1-T02).
8. Now Playing and remote commands MUST work on the offline fallback path via A3-S4-T07.

## Acceptance Criteria

- [ ] With the device in airplane mode, a downloaded Original plays from start to finish
- [ ] Traffic capture during offline playback shows zero network requests
- [ ] An Original download plays through the fallback engine; a reduced-bitrate download plays through AVPlayer
- [ ] Engine selection is derived from the persisted container before playback starts
- [ ] There is no failure-triggered engine switch anywhere in the offline path
- [ ] Offline playback resumes at the locally recorded position and records new progress locally
- [ ] Audio and subtitle tracks can be selected offline on both engines
- [ ] Artwork renders from cache, with a placeholder where absent
- [ ] AirPlay and PiP controls are hidden for an offline Original, with the reason discoverable
- [ ] Lock-screen controls work during offline fallback-engine playback

## References

Decisions doc §5d, open question 11; story map `A4-S4-T01`

---

# A4-S4-T02 · Queue progress reports and sync on reconnect

```yaml
id: A4-S4-T02
type: Story
title: "Queue progress reports and sync on reconnect"
parent: A4-S4
labels: []
related: [A3-S6-T01]
```

## Context

Watching three episodes on a plane should not be invisible to the server. Progress recorded
offline is queued locally and replayed when there is a server again — so Continue Watching
(A2-S2-T01) reflects the flight, and the other devices catch up.

## Requirements

1. Playback state changes made while offline — playing, progress, stopped, watched, favourite
   (A2-S4-T04) — MUST be recorded to a persistent local queue.
2. The queue MUST survive app termination and relaunch.
3. On reconnect (A1-S3-T04), the queue MUST be replayed to the server in chronological
   order.
4. Replay MUST **collapse redundant reports** rather than replaying every 10-second tick
   from a two-hour flight. **Decision made while drafting: for each item, replay the final
   position and any watched-state change; discard intermediate progress ticks.** The server
   only needs the outcome.
5. Conflicts MUST be resolved by a stated rule. **Decision made while drafting: the most
   recent event wins, compared by client timestamp against the server's
   `LastPlayedDate`** — so watching the same episode further on another device is not
   overwritten by an older offline position.
6. Replayed reports MUST be idempotent — replaying twice MUST NOT double-count play counts
   or corrupt state.
7. A failed replay MUST retain the queue entry and retry, and MUST NOT silently discard the
   user's offline viewing.
8. Locally queued progress MUST be reflected in the UI before it syncs (A2-S2-T01), so the
   user does not see their offline viewing vanish.
9. The queue MUST be bounded and MUST NOT grow without limit over a long offline period.

## Acceptance Criteria

- [ ] Watching offline records progress to a persistent local queue
- [ ] The queue survives app termination
- [ ] Reconnecting replays it, and the server's resume points reflect the offline viewing
- [ ] A two-hour offline session replays as a small number of requests, not hundreds of ticks
- [ ] An episode watched further on another device is not regressed by an older offline position
- [ ] Replaying the same queue twice does not double play counts
- [ ] A failed replay retries rather than discarding the entry
- [ ] Continue Watching shows offline progress before it has synced
- [ ] A long offline period does not grow the queue without bound

## References

Decisions doc §3; story map `A4-S4-T02`

---

# A4-S4-T03 · Downloads screen showing storage used

```yaml
id: A4-S4-T03
type: Story
title: "Downloads screen showing storage used"
parent: A4-S4
labels: []
```

## Context

One place to see what is on the device, what it is costing, and what is still coming. With
UHD remuxes at 60 GB each, storage is the constraint that shapes how the feature is used,
so it should be visible rather than discovered when the device is full.

## Requirements

1. A downloads screen MUST list every completed download, every in-progress download with
   its phase and progress (A4-S2-T05), and every queued item (A4-S3-T03).
2. Each item MUST show its size on disk, its quality tier (A4-S1-T02), and whether it is
   user-requested or auto-fetched (A4-S3-T01).
3. The screen MUST show total storage used by downloads, and the device's remaining free
   space.
4. Downloaded-media storage MUST be reported separately from the artwork cache
   (A2-S1-T04) so the two figures are not conflated.
5. Items MUST be groupable by series, so a downloaded season reads as one entry with its
   episodes rather than as a flat list.
6. Delete (A4-S4-T04), pause, resume and cancel (A4-S2-T06) MUST all be available from this
   screen.
7. The screen MUST work fully offline.
8. The client MUST detect and report orphaned files — data on disk with no record, or a
   record with no file — and MUST offer to reconcile rather than leaking storage silently.

## Acceptance Criteria

- [ ] Completed, in-progress and queued downloads all appear, with correct states
- [ ] Each item shows size, quality tier and whether it was auto-fetched
- [ ] Total downloads storage and device free space are both shown
- [ ] Downloads storage and artwork cache size are reported as separate figures
- [ ] A downloaded season groups under its series
- [ ] Delete, pause, resume and cancel all work from this screen
- [ ] The screen is fully functional in airplane mode
- [ ] Manually deleting a file on disk is detected as an orphaned record and offered for reconciliation

## References

Story map `A4-S4-T03`

---

# A4-S4-T04 · Delete a download to free space

```yaml
id: A4-S4-T04
type: Story
title: "Delete a download to free space"
parent: A4-S4
labels: []
```

## Context

Manual removal. Simple, but it has to actually reclaim the space and leave no residue —
particularly when the download being deleted is 60 GB.

## Requirements

1. The user MUST be able to delete any completed download, from the downloads screen and
   from the item's detail screen.
2. Deletion MUST remove the media file, the download record, and any associated
   sidecar data, leaving nothing orphaned.
3. Freed space MUST be reflected immediately in the storage figures (A4-S4-T03).
4. Deleting a download MUST NOT affect server-side watched state or resume points — it is a
   local operation only.
5. Deleting a series or season group MUST delete its episodes, with the number of items and
   total size stated in the confirmation.
6. Deletion MUST be confirmed, and the confirmation MUST state the space that will be
   freed.
7. Deleting an item that is currently playing MUST be handled — either prevented with a
   reason, or handled by stopping playback first. It MUST NOT leave playback reading a
   deleted file.
8. Deletion MUST work offline.

## Acceptance Criteria

- [ ] A download can be deleted from both the downloads screen and item detail
- [ ] The media file and its record are both removed, verified by inspecting the download directory
- [ ] Storage figures update immediately and match the device's actual free space
- [ ] Server-side watched state and resume points are unchanged after deletion
- [ ] Deleting a season deletes its episodes, with count and total size shown in the confirmation
- [ ] The confirmation states the space to be freed
- [ ] Deleting the item currently playing is prevented or handled without a crash
- [ ] Deletion works in airplane mode

## References

Story map `A4-S4-T04`
