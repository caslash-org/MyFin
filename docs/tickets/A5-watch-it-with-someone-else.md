# A5 · Watch it with someone else

```yaml
id: A5
type: Epic
title: "Watch it with someone else"
parent: null
labels: []
```

## Context

Watch parties, built on **SharePlay rather than Jellyfin's SyncPlay**.

`AVPlayerPlaybackCoordinator` handles rate and time coordination, suspension during
buffering and seeking, and participant catch-up automatically. SyncPlay would require
implementing a ping/offset protocol by hand. And SharePlay's "each participant needs their
own access to the content" constraint costs nothing here, because SyncPlay already required
every participant to be a user on the same Jellyfin server.

**Accepted losses:** no cross-platform watch parties — every participant needs this app, on
Apple hardware, in a FaceTime or Messages session — and the server has no knowledge of the
group session.

The architecture is simpler than the original design in one important way. Because the
library is Dolby Vision Profile 8.1, **video is identical in solo and shared modes**; only
audio and subtitles differ. That means the shared profile is always AVPlayer-compatible, so
`AVDelegatingPlaybackCoordinatorDelegate` is **not implemented in v1** — one fewer code
path, and AirPlay and PiP keep working during a party.

If scope ever broadens, SyncPlay is added *alongside* SharePlay, not as a replacement.

## Scope

- A5-S1 Start a watch party
- A5-S2 Stay in sync
- A5-S3 Know what changes

## References

Decisions doc §4, §6; story map activity `A5`

---

# A5-S1 · Start a watch party

```yaml
id: A5-S1
type: Feature
title: "Start a watch party"
parent: A5
labels: []
```

## Context

Getting a group session going: starting one from the app, wiring the playback coordinator
to Jellyfin's item identity, and joining one someone else started.

## Scope

- A5-S1-T01 Start SharePlay from item detail or from playback
- A5-S1-T02 Attach AVPlayerPlaybackCoordinator with the Jellyfin ItemId as identifier
- A5-S1-T03 Join a party someone else started

## References

Decisions doc §4; story map step `A5-S1`

---

# A5-S1-T01 · Start SharePlay from item detail or from playback

```yaml
id: A5-S1-T01
type: Story
title: "Start SharePlay from item detail or from playback"
parent: A5-S1
labels: []
```

## Context

The entry point. **SharePlay replaces Jellyfin SyncPlay entirely in v1.** Both starting
points matter: deciding to watch together before pressing play, and deciding part-way
through something already running.

## Requirements

1. The client MUST define a `GroupActivity` for watching an item, with a title and metadata
   suitable for the FaceTime and Messages UI.
2. Starting a party MUST be possible from item detail (A2-S4-T01) and from within an active
   playback session.
3. The client MUST handle the case where there is no active FaceTime or Messages session,
   guiding the user rather than failing silently.
4. Starting from within playback MUST NOT restart the item when no engine transition is
   required — if playback is already on AVPlayer, the coordinator attaches in place
   (A5-S2-T03).
5. The activity MUST carry the Jellyfin `ItemId` so every participant resolves the same
   item on their own server session.
6. Before starting, the client MUST surface any profile delta the party will cause
   (A5-S3-T01), and MUST show nothing when there is none (A5-S3-T02).
7. Ending the party MUST return the user to normal solo playback without interrupting the
   video.
8. Each participant MUST authenticate to the server independently — **no credential, token
   or stream URL may be transmitted through the SharePlay activity.**

## Acceptance Criteria

- [ ] A watch party can be started from item detail and from active playback
- [ ] Starting from playback, with playback already on AVPlayer, does not restart the video
- [ ] With no FaceTime or Messages session active, the user is guided rather than shown a silent failure
- [ ] The activity carries the Jellyfin `ItemId` and no credentials, verified by inspecting the payload
- [ ] Any profile delta is stated before the party starts, and nothing is shown when there is none
- [ ] Ending the party returns to solo playback without interrupting the video
- [ ] Two devices on separate accounts each authenticate independently to the same server

## References

Decisions doc §4; story map `A5-S1-T01`

---

# A5-S1-T02 · Attach AVPlayerPlaybackCoordinator with the Jellyfin ItemId as identifier

```yaml
id: A5-S1-T02
type: Story
title: "Attach AVPlayerPlaybackCoordinator with the Jellyfin ItemId as identifier"
parent: A5-S1
labels: []
```

## Context

The mechanism that makes SharePlay work. `AVPlayerPlaybackCoordinator` needs a stable
identifier that means "the same content" across participants — and the Jellyfin `ItemId` is
exactly that, since every participant is a user on the same server.

`identifierFor(_ playerItem:)` returns the Jellyfin `ItemId`.

## Requirements

1. The client MUST implement `AVPlayerPlaybackCoordinatorDelegate`'s
   `identifierFor(_ playerItem:)`, returning the Jellyfin `ItemId` for the item being
   played.
2. The coordinator MUST be attached to the `AVPlayer` instance used for playback, and MUST
   be coordinated with the active `GroupSession`.
3. **`AVDelegatingPlaybackCoordinatorDelegate` MUST NOT be implemented in v1.** The shared
   profile is always AVPlayer-compatible (A5-S2-T02), which removes the need for it, keeps
   AirPlay and PiP working during parties, and leaves one playback path to debug.
4. Participants playing different media sources of the same Jellyfin item — different
   bitrates, different audio tracks — MUST still coordinate correctly, because the
   identifier is the item, not the stream.
5. Coordinator lifecycle MUST be managed cleanly: attached when the group session becomes
   active, detached when it ends, with no retain cycles or leaks across repeated parties.
6. Autoplay of the next episode (A3-S6-T04) during a party MUST update the identifier to the
   new item so coordination follows the group.
7. Coordinator state changes MUST be logged, so desync is diagnosable.

## Acceptance Criteria

- [ ] `identifierFor(_ playerItem:)` returns the Jellyfin `ItemId`
- [ ] Two participants playing the same item coordinate correctly
- [ ] Two participants on different media sources of the same item still coordinate
- [ ] `AVDelegatingPlaybackCoordinatorDelegate` is not implemented anywhere in the codebase
- [ ] AirPlay and PiP remain available during an active party
- [ ] Starting and ending five parties in a session leaks no coordinators or players
- [ ] Autoplaying the next episode during a party updates the identifier and keeps the group together
- [ ] Coordinator state transitions appear in the log

## References

Decisions doc §4, §6; story map `A5-S1-T02`

---

# A5-S1-T03 · Join a party someone else started

```yaml
id: A5-S1-T03
type: Story
title: "Join a party someone else started"
parent: A5-S1
labels: []
```

## Context

The receiving side. An invitation arrives through FaceTime or Messages, and joining should
land the participant in the right item at the right position with the least friction
possible.

Every participant needs their own access to the content — which, since they are all users
on the same Jellyfin server, is a constraint that costs nothing.

## Requirements

1. The client MUST listen for incoming `GroupActivity` sessions and MUST offer to join when
   one arrives.
2. Joining MUST resolve the Jellyfin `ItemId` from the activity and open that item on the
   participant's own server session.
3. The joining participant MUST request their **own** `PlaybackInfo` with their own resolved
   shared-mode profile (A5-S2-T02). Stream URLs MUST NOT be shared between participants.
4. Joining MUST place the participant at the group's current position, coordinated by
   `AVPlayerPlaybackCoordinator` rather than by a hand-rolled seek.
5. If the item is not available to the joining participant — not on their server, or not
   permitted to them — the client MUST say so specifically rather than failing generically.
6. Joining MUST work whether the participant is idle, browsing, or already playing something
   else; an existing session MUST be stopped cleanly and reported (A3-S6-T01).
7. Joining a party MUST show the joining participant their own profile delta (A5-S3-T01) if
   there is one.
8. Leaving a party MUST return to solo playback of the same item at the same position, not
   stop playback.

## Acceptance Criteria

- [ ] An incoming SharePlay invitation is detected and offers to join
- [ ] Joining opens the correct item, resolved from the `ItemId`
- [ ] The joining device issues its own `PlaybackInfo` — verified by traffic capture on both devices
- [ ] No stream URL is transmitted between participants
- [ ] The participant lands at the group's current position via the coordinator
- [ ] An item unavailable to the participant produces a specific message
- [ ] Joining while already playing something else stops and reports the previous session
- [ ] Leaving the party continues solo playback at the same position

## References

Decisions doc §4; story map `A5-S1-T03`

---

# A5-S2 · Stay in sync

```yaml
id: A5-S2
type: Feature
title: "Stay in sync"
parent: A5
labels: []
```

## Context

Keeping participants together, and handling the one case where joining a party requires
tearing something down: a solo session running on the fallback engine.

The important simplification: **if solo playback is already on AVPlayer, no transition is
needed at all** — the coordinator attaches in place. The transition sequence only exists for
sessions using lossless audio or PGS subtitles.

## Scope

- A5-S2-T01 Rate and time coordination, suspension on buffer or seek
- A5-S2-T02 Resolve the shared, always AVPlayer-safe profile
- A5-S2-T03 Solo to shared handover: capture position and track selection first
- A5-S2-T04 Map tracks by language and characteristic, never by index
- A5-S2-T05 Seek to the captured position before attaching the coordinator

## References

Decisions doc §4, §6; story map step `A5-S2`

---

# A5-S2-T01 · Rate and time coordination, suspension on buffer or seek

```yaml
id: A5-S2-T01
type: Story
title: "Rate and time coordination, suspension on buffer or seek"
parent: A5-S2
labels: []
```

## Context

`AVPlayerPlaybackCoordinator` handles rate and time coordination, suspension during
buffering and seeking, and participant catch-up **automatically**. **This is the reason
SyncPlay was dropped**: implementing it would mean a hand-written ping/offset protocol.

The work here is therefore mostly about not fighting the framework: use its suspension
mechanism for anything that interrupts playback, rather than pausing the player directly.

## Requirements

1. Play, pause, seek and rate changes by any participant MUST propagate to all participants
   via the coordinator.
2. Any local interruption that stops playback MUST be expressed as a **coordinator
   suspension** with the appropriate reason — buffering, seeking, audio session
   interruption, user pause — rather than by pausing the player directly behind the
   coordinator's back.
3. Suspensions MUST be ended promptly when the condition clears, so the group is not held
   by a stale suspension.
4. Participant catch-up MUST be left to the coordinator. The client MUST NOT implement its
   own drift correction or time-offset protocol.
5. **Jellyfin's SyncPlay protocol MUST NOT be implemented in v1**, in any form.
6. Progress reporting to the server (A3-S6-T01) MUST continue independently per participant
   — the server has no knowledge of the group session, so each device reports its own.
7. A participant leaving MUST NOT disrupt the remaining participants.
8. Desync beyond a tolerance MUST be logged, so a real coordination problem is
   distinguishable from a perceived one.

## Acceptance Criteria

- [ ] One participant pausing pauses all of them
- [ ] Seeking on one device moves all of them to the new position
- [ ] A participant stalling on buffering suspends the group and resumes it on recovery
- [ ] Suspensions end promptly, verified by the group resuming without manual intervention
- [ ] No hand-written drift correction or ping/offset code exists
- [ ] No SyncPlay protocol implementation exists
- [ ] Each participant independently reports progress to the server
- [ ] One participant leaving does not disturb the others
- [ ] Measured desync between two devices stays within a stated tolerance over an hour

## References

Decisions doc §4; story map `A5-S2-T01`

---

# A5-S2-T02 · Resolve the shared, always AVPlayer-safe profile

```yaml
id: A5-S2-T02
type: Story
title: "Resolve the shared, always AVPlayer-safe profile"
parent: A5-S2
labels: []
```

## Context

In a party, `resolveProfile` is called with `sessionMode = .shared` (A3-S1-T03), which
advertises the AVPlayer-safe subset: fMP4, DV 8.1, E-AC-3 JOC, text subtitles.

**Because the shared profile is always AVPlayer-compatible,
`AVDelegatingPlaybackCoordinatorDelegate` is NOT implemented in v1.** That removes a whole
code path and keeps AirPlay and PiP working during parties.

Video is identical to solo mode — DV 8.1 direct-plays either way. Only audio and subtitles
differ.

## Requirements

1. Entering a shared session MUST re-resolve the profile with `sessionMode = .shared` and
   MUST request a new `PlaybackInfo` with it (A3-S1-T01).
2. The shared profile MUST advertise fMP4, DV 8.1, E-AC-3 JOC and text subtitles only. It
   MUST NOT advertise TrueHD, DTS-HD MA or PGS.
3. The shared profile MUST declare `DOVI` (A3-S1-T02) — video capability is identical to
   solo mode and must not be narrowed by entering a party.
4. Engine selection in shared mode MUST always resolve to AVPlayer (A3-S1-T06). A test MUST
   assert that no combination of content and settings selects the fallback engine in shared
   mode.
5. `AVDelegatingPlaybackCoordinatorDelegate` MUST NOT be implemented.
6. AirPlay (A3-S5-T01) and PiP (A3-S4-T04) MUST remain available throughout a party.
7. Leaving a party MUST re-resolve with `sessionMode = .solo`, restoring the user's full
   capability — including lossless audio or PGS if that was their configuration.
8. Profile resolution MUST remain pure (A3-S1-T03) so capability intersection across
   participants can be added later without restructuring.

## Acceptance Criteria

- [ ] Entering a party re-resolves the profile as `.shared` and issues a fresh `PlaybackInfo`
- [ ] The shared profile advertises E-AC-3 and text subtitles, and does not advertise TrueHD, DTS-HD MA or PGS
- [ ] The shared profile declares `DOVI`, and a DV 8.1 title still direct-plays in a party
- [ ] A test proves no content and settings combination selects the fallback engine in shared mode
- [ ] `AVDelegatingPlaybackCoordinatorDelegate` appears nowhere in the codebase
- [ ] AirPlay and PiP work during an active party
- [ ] Leaving the party restores solo capability, including lossless audio where configured
- [ ] `resolveProfile` remains pure

## References

Decisions doc §6; story map `A5-S2-T02`

---

# A5-S2-T03 · Solo to shared handover: capture position and track selection first

```yaml
id: A5-S2-T03
type: Story
title: "Solo to shared handover: capture position and track selection first"
parent: A5-S2
labels: []
```

## Context

**Only required when the solo session is using the fallback engine** — that is, the item has
lossless audio or PGS subtitles selected. **If solo playback is already on AVPlayer, no
transition is needed at all: attach the coordinator in place.**

When a transition *is* required, the sequence matters:

1. Capture position, active audio track, subtitle selection **before** teardown.
2. Map tracks **by language and characteristic**, never by index (A5-S2-T04).
3. Tear down the fallback engine.
4. Re-resolve the profile with `sessionMode = .shared`; request new `PlaybackInfo`.
5. Seek to the captured position **before** attaching the coordinator (A5-S2-T05).

The tvOS HDMI renegotiation flash that used to accompany this no longer applies — video
stays DV 8.1 across the transition, so there is no display-mode change.

## Requirements

1. The client MUST determine whether a transition is needed by checking the active engine.
   **If playback is already on AVPlayer, the coordinator MUST be attached in place with no
   teardown, no new `PlaybackInfo` and no seek.**
2. When a transition is required, the sequence above MUST be followed in that exact order.
3. Position, active audio track and subtitle selection MUST be captured **before** any
   teardown begins. Capturing after teardown loses them.
4. The fallback engine MUST be torn down completely before the AVPlayer session is created —
   no overlapping audio output, no two engines holding the audio session.
5. The transition MUST be atomic from the user's point of view: a brief, clearly indicated
   interruption, not a visible sequence of failures.
6. A failure at any step MUST leave the user in a coherent state — either back in solo
   playback or in the party — never in a half-torn-down session.
7. The transition MUST report the previous session stopped and the new one playing
   (A3-S6-T01), with a fresh `PlaySessionId`.
8. The audio and subtitle change the transition causes MUST have been stated to the user
   beforehand (A5-S3-T01).

## Acceptance Criteria

- [ ] Starting a party from AVPlayer playback attaches the coordinator in place, with no teardown, no new `PlaybackInfo` and no seek
- [ ] Starting a party from fallback-engine playback follows the five-step sequence in order
- [ ] Position and track selections are captured before teardown, verified by log ordering
- [ ] The fallback engine is fully torn down before AVPlayer starts — no overlapping audio
- [ ] The transition presents as one brief indicated interruption
- [ ] Forcing a failure mid-transition leaves a coherent state, not a half-torn-down session
- [ ] The transition reports stopped and playing with a fresh `PlaySessionId`
- [ ] No display-mode change or HDMI renegotiation occurs on tvOS during the transition

## References

Decisions doc §6; story map `A5-S2-T03`

---

# A5-S2-T04 · Map tracks by language and characteristic, never by index

```yaml
id: A5-S2-T04
type: Story
title: "Map tracks by language and characteristic, never by index"
parent: A5-S2
labels: [blocked]
blocked_by: [A5-S2-T03]
```

## Context

**The shared variant has fewer streams, and indices will not survive the remux.** A solo
session on a UHD remux may have eight audio tracks and six subtitle tracks; the shared
variant has a fraction of that. Track index 4 in one is not track index 4 in the other.

Mapping must therefore be by **language and characteristic** — `.forcedNarrative`, SDH,
commentary — never by position.

## Requirements

1. Track mapping across a session-mode change MUST match on language and characteristic. It
   MUST NOT use stream index as the identity.
2. Characteristics that MUST be preserved in matching include forced-narrative, SDH/hearing-impaired,
   commentary, and default.
3. Where an exact match does not exist in the target, the client MUST degrade by a stated
   rule. **Decision made while drafting: match language first, then characteristic; if the
   language exists but the characteristic does not, take the closest track in that language
   and state the change; if the language does not exist, fall back to the target's default
   track and state that.**
4. Where a track has no counterpart at all — a PGS-only subtitle selection entering a party
   (A5-S3-T03) — the loss MUST be stated, not silent.
5. The same by-language-and-characteristic discipline MUST apply everywhere track selection
   is persisted or carried: Handoff (A2-S2-T05, A3-S5-T02), autoplay-next (A3-S6-T04) and
   ordinary track selection (A3-S3-T04, A3-S4-T05).
6. The mapping MUST be a shared, unit-tested function rather than reimplemented per call
   site.
7. Mapping decisions MUST be logged, including any degradation, so an unexpected track is
   diagnosable.

## Acceptance Criteria

- [ ] Transitioning to a shared session preserves the English track selection despite differing indices
- [ ] A forced-narrative subtitle selection maps to the forced-narrative track in the target, not to index-equivalent
- [ ] No code path uses stream index as track identity across a mode change
- [ ] A missing characteristic degrades by the stated rule and the change is surfaced
- [ ] A missing language falls back to the default track and says so
- [ ] A PGS-only subtitle selection entering a party states the loss explicitly
- [ ] One shared mapping function serves transitions, Handoff and autoplay, covered by unit tests
- [ ] Mapping decisions and degradations appear in the log

## References

Decisions doc §6; story map `A5-S2-T04`; blocked by `A5-S2-T03`

---

# A5-S2-T05 · Seek to the captured position before attaching the coordinator

```yaml
id: A5-S2-T05
type: Story
title: "Seek to the captured position before attaching the coordinator"
parent: A5-S2
labels: [blocked]
blocked_by: [A5-S2-T03]
```

## Context

**Order matters.** Attaching the coordinator first causes it to observe a rate change at
position zero and **broadcast it to every participant** — dragging the whole party back to
the start of the item.

This is a one-line ordering constraint with a highly visible failure, which is exactly the
kind of thing that gets reordered during a refactor by someone who does not know why it was
that way.

## Requirements

1. On a solo-to-shared transition, the new AVPlayer session MUST be seeked to the captured
   position **before** the playback coordinator is attached.
2. The seek MUST complete before attachment — attaching while a seek is in flight MUST NOT
   occur.
3. The ordering MUST be enforced structurally, not by convention: the attachment call MUST
   be unreachable except after a completed seek.
4. A comment at the call site MUST record why the order matters, naming the consequence —
   the coordinator observing a rate change at zero and broadcasting it.
5. A test MUST assert the ordering and fail if attachment can precede the seek.
6. The same ordering MUST apply when joining a party (A5-S1-T03) if a local position is
   being restored.
7. If the seek fails, the coordinator MUST NOT be attached, and the client MUST recover
   rather than joining the party at the wrong position.

## Acceptance Criteria

- [ ] The transition seeks to the captured position before attaching the coordinator, verified by log ordering
- [ ] Attachment never occurs while a seek is in flight
- [ ] The ordering is structurally enforced, not merely conventional
- [ ] The call site carries a comment naming the consequence of the wrong order
- [ ] A test fails if attachment is moved before the seek
- [ ] Transitioning a party mid-film does not drag other participants back to position zero
- [ ] A failed seek prevents attachment and recovers cleanly

## References

Decisions doc §6; story map `A5-S2-T05`; blocked by `A5-S2-T03`

---

# A5-S3 · Know what changes

```yaml
id: A5-S3
type: Feature
title: "Know what changes"
parent: A5
labels: []
```

## Context

Telling the user what a watch party actually costs them, in specifics.

Both profiles are resolved at that moment, so **the diff is free to compute** — which means
there is no excuse for a vague message. And because video is identical in both modes after
the library conversion, most titles have no delta at all, so most of the time the correct
thing to show is nothing.

## Scope

- A5-S3-T01 Name the actual delta, not a vague compatibility message
- A5-S3-T02 Show nothing when the two profiles are identical
- A5-S3-T03 Text subtitles only in a party, never burn in

## References

Decisions doc §6; story map step `A5-S3`

---

# A5-S3-T01 · Name the actual delta, not a vague compatibility message

```yaml
id: A5-S3-T01
type: Story
title: "Name the actual delta, not a vague compatibility message"
parent: A5-S3
labels: []
```

## Context

**State the actual delta, not "compatibility."** Both profiles are resolved at that moment,
so the diff is free to compute.

- **Good:** "Watch party will restart this with Dolby Digital+ audio instead of TrueHD."
- **Bad:** "Starting a watch party will use a compatible format."

The difference matters because the first lets the user decide — some will happily accept
lossy audio to watch together, others will not — and the second tells them nothing.

## Requirements

1. Before a party starts or is joined, the client MUST compute the delta between the
   resolved solo and shared profiles and state it specifically.
2. The message MUST name the concrete change — the specific audio format before and after,
   the specific subtitle loss — never a generic compatibility phrase.
3. The delta MUST be computed by the shared diff function (A4-S1-T03), not by a separate
   implementation.
4. Where the transition will also restart playback (A5-S2-T03), the message MUST say so, so
   the interruption is expected.
5. The message MUST cover audio format and channel changes, and subtitle availability
   changes — including PGS becoming unavailable (A5-S3-T03).
6. It MUST NOT mention video, which is identical in both modes after the library conversion.
   A message claiming a video change would be wrong.
7. The user MUST be able to proceed or cancel from the message.
8. Where there is no delta, nothing MUST be shown (A5-S3-T02).

## Acceptance Criteria

- [ ] A TrueHD title starting a party states specifically that audio will change from TrueHD to Dolby Digital+
- [ ] A PGS-subtitled title states that those subtitles will be unavailable
- [ ] No message uses generic phrasing such as "a compatible format"
- [ ] The delta comes from the shared diff function used by the download picker
- [ ] Where playback will restart, the message says so
- [ ] No message ever claims a video or dynamic-range change
- [ ] The user can proceed or cancel from the message
- [ ] An E-AC-3, text-subtitled title shows no message at all

## References

Decisions doc §6; story map `A5-S3-T01`

---

# A5-S3-T02 · Show nothing when the two profiles are identical

```yaml
id: A5-S3-T02
type: Story
title: "Show nothing when the two profiles are identical"
parent: A5-S3
labels: []
```

## Context

**Video is identical in both modes after the library conversion**, so for most titles there
is no delta and no message should appear. A warning that says nothing changed trains the
user to dismiss warnings, which then costs them the one that mattered.

## Requirements

1. When the resolved solo and shared profiles produce no material difference, the client
   MUST show **no** message, no dialog and no banner.
2. "No material difference" MUST be determined by the diff function returning an empty
   delta (A4-S1-T03), not by a heuristic or a content-type guess.
3. The party MUST start directly in this case, with no extra confirmation step.
4. Purely cosmetic differences MUST NOT trigger a message — only changes the user would
   actually notice: audio format or channel count, and subtitle availability.
5. This MUST be verified against the common case: a DV 8.1 title with an E-AC-3 track and
   text subtitles is the library's expected shape after conversion, and it MUST produce no
   message.
6. The absence of a message MUST NOT mean the delta was not computed — the computation still
   runs, it simply produces nothing to show.

## Acceptance Criteria

- [ ] A DV 8.1 title with E-AC-3 audio and text subtitles starts a party with no message
- [ ] The empty-delta determination comes from the diff function, not a heuristic
- [ ] The party starts directly, with no extra confirmation step
- [ ] A cosmetic-only profile difference produces no message
- [ ] A TrueHD title still produces its message, confirming suppression is not blanket
- [ ] The diff is still computed in the no-message case, verified by log

## References

Decisions doc §6; story map `A5-S3-T02`

---

# A5-S3-T03 · Text subtitles only in a party, never burn in

```yaml
id: A5-S3-T03
type: Story
title: "Text subtitles only in a party, never burn in"
parent: A5-S3
labels: []
```

## Context

**Accepted loss:** forced-narrative subtitles are unavailable on PGS-only titles during
watch parties. The shared profile advertises text subtitles only, because PGS requires the
fallback engine and the shared profile is always AVPlayer-compatible.

**Never burn in.** Burning subtitles into the video forces a full 4K transcode — the most
expensive thing this client could ask the OptiPlex to do, and it would destroy direct play
for every participant simultaneously.

## Requirements

1. In shared mode, only text subtitle tracks — WebVTT, TTML/IMSC, CEA-608/708 — MUST be
   offered and selectable.
2. PGS tracks MUST NOT be offered in shared mode, and MUST NOT be silently substituted with
   a different track.
3. **Subtitle burn-in MUST NOT be requested in shared mode under any circumstances**, and
   the shared `DeviceProfile` MUST contain no configuration that could lead the server to
   burn in.
4. Where a title's only subtitles are PGS, the loss MUST be stated to the user before the
   party starts (A5-S3-T01) — including the specific case of forced-narrative subtitles on a
   foreign-language title.
5. A PGS subtitle active in solo playback MUST be handled on transition (A5-S2-T04): it has
   no counterpart, and that MUST be surfaced rather than silently dropped.
6. Leaving the party MUST restore PGS availability in solo mode, and SHOULD restore the
   user's previous PGS selection.
7. Where the server can convert a text-based format to a supported one without a video
   transcode, that MAY be used; where it cannot, the track is simply unavailable.

## Acceptance Criteria

- [ ] In a party, only text subtitle tracks are listed and selectable
- [ ] A PGS track is neither offered nor silently substituted
- [ ] The server's ffmpeg command line during a party shows no subtitle burn-in and no video transcode
- [ ] A PGS-only title states the subtitle loss before the party starts
- [ ] A foreign-language title with forced-narrative PGS states that specific loss
- [ ] An active PGS selection at transition time is surfaced, not silently dropped
- [ ] Leaving the party restores PGS availability and the previous selection

## References

Decisions doc §6, open question 6; story map `A5-S3-T03`
