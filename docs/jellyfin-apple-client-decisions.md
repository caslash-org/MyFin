# Jellyfin Apple Client — Decision Record

**Status:** Pre-development. Architecture decisions made; no code written.
**Purpose of this document:** Hand-off context for a Claude Code session that will produce a user story map (Jeff Patton style: backbone activities → steps → tasks → release slices).

---

## 1. Context

### Why this project exists

Plex has moved remote streaming of personal media behind a paid tier. As of April 2026 the requirement covers effectively every client platform, including web, mobile, Roku, Fire TV, Apple TV, smart TVs and consoles. Free Plex is now a LAN-only product. Jellyfin covers the same use case for free, but its clients lag commercial streaming apps in playback polish and session features.

### 1a. Server version decision

**Decision: migrate the server to Jellyfin 12.0 (currently RC) rather than staying on 10.11.x.**

Reasons:

- **PR #16362 (P5 `dvh1` manifest fix) is only in 12.x.** It merged to `master` on 28 Mar 2026. A 10.11.x backport was requested but never happened — 10.11.11's server changelog contains exactly one PR (#16944, a UserManager lockhelper). Staying on 10.11.x means no working P5 path.
- **12.0 is the API surface this client will ship against.** Developing against 10.11.x risks writing auth code that 12.0 rejects (see below). Jellyfin has stated that further breaking API changes are deferred to 13.0, so 12.0 is a stable target.

Practical notes:

- RCs are not delivered via the normal Apt repo or the Docker `latest` tag. Use the `12.0-rc5` or `preview` Docker tags, or select "Stable Preview" for non-Docker installs.
- Major migration: database changes, several minutes of migrations on first start, plugins must be reinstalled from the unstable repository. **Downgrade is not supported** without restoring a pre-upgrade backup.
- Verify whether 12.0 has gone stable before migrating — it was at RC5 (11 Aug 2026) at the time of this decision.

### Scope

- **v1 target:** Apple ecosystem only — iOS, iPadOS, tvOS, on Apple silicon hardware in the OS 26 support window.
- **Explicitly unsupported in v1:** Intel Macs and Apple TV HD (non-4K). Both are capability outliers (no Dolby Vision; limited or absent HEVC Main 10 hardware decode) and neither is worth designing around for personal use.
- **v1 audience:** Single user (the author), personal server.
- **Possible later scope:** broader release, additional platforms. Architecture should not actively prevent this, but no work is spent on it in v1.

### Server environment

- Dell OptiPlex running Jellyfin (currently alongside Plex; Plex to be dropped).
- **Target server version: Jellyfin 12.0 (RC5 as of Aug 2026), migrating as soon as practical.** Rationale in §1a.
- Library will consist of UHD Blu-ray rips produced with MakeMKV — Matroska containers, HEVC Main 10, Dolby Vision Profile 7 as ripped (see §5a for conversion), TrueHD Atmos / DTS-HD MA, PGS subtitles. No media has been ripped yet.
- Remote access is DIY (reverse proxy or Tailscale) — the client must not assume a relay or account-brokered connection.

### Explicitly out of scope for v1

- Non-Apple platforms
- Recommendation / personalization features requiring behavioral modeling
- Live TV and DVR
- Server administration UI
- Library management, metadata editing, collection curation

---

## 2. Feature scope (prioritized in)

These were selected from a broader gap analysis against Netflix / Disney+ style apps.

| Feature | Notes |
|---|---|
| Handoff | Cross-device resume. Two mechanisms, both used. |
| Casting | AirPlay; Chromecast out of scope for Apple-only v1. Apple TV is on the same LAN as the server, so URL-handoff AirPlay works. |
| Smart Downloads | Auto-fetch next episode, auto-delete watched, background queue. **Per-download quality choice**, from a reduced-bitrate variant up to the untouched original (§7 Q3). |
| Smart Continue Watching | Cross-season next-up, dedupe, drop abandoned series. |
| Better search | Typo tolerance, people and genre search, incremental results. |
| Autoplay next with credits-aware countdown | Shrink-to-corner + timer pattern. |
| HDR10 / Dolby Vision support | Best available quality per item. Client supports DV Profiles 5 and 8.1; library target is 8.1 (§5a). |
| Lossless audio support | Achievable via software decode to multichannel LPCM — see §5b. User chooses lossless channels or Atmos objects. |
| SharePlay (replacing SyncPlay) | See §4. |

### Deferred (identified, not in v1)

- Trickplay thumbnail scrubbing
- Mid-stream adaptive bitrate — **priority raised if watch parties matter; see §5c**
- Audio normalization / dialogue boost
- Hero billboard with autoplaying trailer
- Hover/focus tile preview
- Kids profiles as distinct UI
- Transcode transparency panel ("why is this transcoding?") — noted as a genuine gap no client fills well; strong candidate for a later release

---

## 3. API integration decisions

### Client lifecycle

1. `POST /Users/AuthenticateByName` — send `Pw` (plaintext), not the legacy `Password` SHA1 field. Send `DeviceId` on this request.
2. Every subsequent call carries `Authorization: MediaBrowser Client="…", Device="…", DeviceId="…", Version="…", Token="…"`.
3. Browse via `GET /Items`; artwork via `/Items/{id}/Images/Primary`.
4. `POST /Items/{id}/PlaybackInfo` with a `DeviceProfile` — server responds with direct-play / remux / transcode decision.
5. Stream: direct file, or HLS `master.m3u8`.
6. Report state: `/Sessions/Playing`, `/Sessions/Playing/Progress` (~10s interval), `/Sessions/Playing/Stopped`. Required for resume to function.
7. WebSocket `/socket` for live session events and remote control.

### Additional decisions

- **Quick Connect** (`/QuickConnect/Initiate`) to be implemented — password entry on tvOS with a remote is a poor experience.
- **Authorization: use the modern `Authorization: MediaBrowser ...` header exclusively.** 12.0 stops accepting deprecated authorization mechanisms by default. See §3b for the consequence this has for AVPlayer.
- **`DeviceProfile` must declare `DOVI` in its requested video range types.** Without it, the server will not emit the P5 `dvh1` HLS variant and will transcode P5 content to SDR (§5a). This is the single highest-consequence line in the profile.
- **Generate the API client from the OpenAPI spec** rather than hand-writing DTOs. `BaseItemDto` alone makes hand-authoring impractical. Source of truth is the running server's `/api-docs/openapi.json`, not the published stable spec, to guarantee version match.
- Reference implementations to consult: Swiftfin (SwiftUI, uses `jellyfin-sdk-swift`), Finamp (Flutter), jellyfin-web.

---

## 3b. Authenticating media requests under 12.0

**Open architectural question, not yet resolved.** Flagged early because the answer shapes the playback layer.

### The problem

Jellyfin clients conventionally append `api_key=` as a **query parameter** on URLs fetched by components that can't easily carry custom headers — image URLs, HLS manifest URLs, and HLS segment URLs. Jellyfin 12.0 stops accepting deprecated authorization mechanisms by default. If query-parameter tokens are among them, every media URL needs the `Authorization` header instead.

### Why this is an AVPlayer problem specifically

`AVURLAsset` does not offer a clean public API for attaching custom headers to the segment requests AVPlayer issues internally. The workable approaches:

| Approach | Notes |
|---|---|
| `AVAssetResourceLoaderDelegate` | Intercept and re-issue requests with headers. Standard, but adds a component in the hot path of every segment fetch. |
| Local HTTP proxy | Loopback server that injects headers. Heavier; also what some third-party clients do for remuxing. |
| Query-parameter token | Simplest — **only if 12.0 still permits it.** |

This is an architectural decision, not a configuration tweak. Resolve it before the playback layer is built.

### What to verify

- Precisely which authorization mechanisms 12.0 rejects, and whether query-parameter `api_key` is among them.
- **Enforcement was temporarily reverted during the RC testing phase** while official Jellyfin clients completed their migration. This means the RC may accept what stable will reject — do not infer 12.0 stable's behavior from RC5 behavior.

---

**Decision:** the user picks a quality per download, ranging from a reduced-bitrate variant up to the untouched original.

### Two distinct mechanisms

| Choice | Mechanism | Cost |
|---|---|---|
| Original | `GET /Items/{id}/Download` — byte-for-byte file copy | None server-side. Can be 60GB+ for a UHD remux. |
| Reduced bitrate | Server-side transcode to a target bitrate, then download | Holds a transcode alive for the duration |

### Why this is a scope increase, not a toggle

Original-only was originally preferred precisely because it avoids the second path. Adding reduced-quality downloads brings real complexity:

- The transcode may outlive the app session — the download must survive backgrounding and app termination (`URLSession` background configuration).
- The transcode can fail or be reaped mid-download, which is a failure mode the original-file path simply doesn't have.
- Progress reporting spans two server-side phases (transcode + transfer), which don't map cleanly onto one progress bar.
- Server load becomes user-triggered in a way it otherwise isn't — a 4K transcode on the OptiPlex for a download is the same cost as one for playback.

**Map this as its own task, not as a variation on "download an episode."** It carries the majority of the download feature's engineering risk.

### Design note

The quality ladder should express what the user actually cares about — approximate file size and what's preserved — rather than raw bitrate numbers. "Original (58 GB, Dolby Vision + TrueHD)" is a more useful label than "80 Mbps." The client already knows both profiles at selection time, so the diff is free to compute.

---

## 4. SharePlay replaces SyncPlay

**Decision:** Use SharePlay. Do not implement Jellyfin's SyncPlay protocol in v1.

**Rationale:**
- `AVPlayerPlaybackCoordinator` handles rate/time coordination, suspension during buffering and seeking, and participant catch-up automatically. SyncPlay would require implementing a ping/offset protocol client-side.
- SyncPlay already requires every participant to be a user on the same Jellyfin server. SharePlay's "each participant needs their own access to the content" constraint therefore costs nothing.

**Accepted losses:**
- No cross-platform watch parties (SharePlay requires all participants on this app, on Apple hardware, in a FaceTime or Messages session).
- Server has no knowledge of the group session.

**If scope broadens:** add SyncPlay as a fallback path alongside SharePlay, not as a replacement.

**Implementation note:** attach the coordinator with `identifierFor(_ playerItem:)` returning the Jellyfin `ItemId`.

---

## 5. Library preparation and playback engine

### 5a. Library preparation decision (prerequisite to everything below)

**Decision: convert the library from Dolby Vision Profile 7 to Profile 8.1 at rip time. Keep the MKV container.**

Rationale:

- **No Apple device plays Profile 7 in any form**, MEL or FEL. Apple TV supports DV Profile 5 and 8.1 only. FEL decoding is limited to a short list of niche players (Ugoos AM6B+ on CoreELEC, Vero V on OSMC).
- Left as P7, an Apple client gets the HDR10 base layer with static metadata. Converted to 8.1, it gets Dolby Vision with dynamic per-scene metadata.
- **The conversion is therefore a strict upgrade on Apple hardware for every disc, FEL or MEL.** The MEL/FEL distinction does not gate this decision.
- Non-Apple clients are unaffected: 8.1 carries an HDR10-compatible base layer.

**Where the conversion happens:** offline, on the server host, as a step in the rip pipeline — before the file enters the Jellyfin library.

```
disc → MakeMKV → dovi_tool / dovi_convert (P7 → 8.1) → library folder → Jellyfin scans
```

It is **not** an on-device operation and **not** an on-the-fly server operation. Jellyfin can only *strip* DV during remux; it cannot convert profiles mid-playback. Practical consequences: the rip workflow gains a step, and the host needs working disk headroom during conversion (tools typically want ~3× the file size).

### v1 Dolby Vision scope: Profiles 5 and 8.1

The **library target** is 8.1 — that's the P7-vs-8.1 choice, resolved by converting at rip time. But the **client** supports both 5 and 8.1, since P5 arrives naturally with streaming-sourced content.

| Source | v1 behavior |
|---|---|
| DV Profile 8.1 | Direct play with full DV. The library target. |
| DV Profile 5 | Supported. Requires its own signalling path — see below. |
| DV Profile 7 | **Not handled by the client.** Convert at rip time (§5a) before it enters the library. |
| HDR10 / HDR10+ / HLG | Normal support. |
| SDR (H.264, HEVC, etc.) | Normal support. |

### P5 needs a separate signalling path, and it's the unforgiving one

The two profiles need *opposite* sample-entry tags, and P5 has no safety net:

| | Profile 8.1 | Profile 5 |
|---|---|---|
| Sample entry | `hvc1` | `dvh1` |
| Manifest `CODECS` | `hvc1...` | `dvh1`/`dvhe...` |
| DV box | `dvvC` | `dvcC` |
| If signalling is wrong | Falls back to HDR10 — degraded but watchable | **Green-and-purple garbage.** P5's picture is IPT-PQc2, not YCbCr, and there is no HDR10 base layer to fall back to. |

Both still require `-strict unofficial` for the DV box (§8a).

### Jellyfin issue #16179 — FIXED upstream (PR #16362, merged 28 Mar 2026)

The server now emits a spec-compliant `dvh1` variant for P5. Rather than altering the existing variant, it **adds** a `dvh1` variant ahead of the `hvc1` one, both pointing at the same stream URL. Spec-compliant clients match `dvh1` first and take the DV path; legacy clients reject it, fall through to `hvc1`, and detect DV from the init segment's `dvvC` box.

**Critical client-side requirement.** The guard added during review is:

```csharp
state.GetRequestedRangeTypes(state.VideoStream.Codec).Contains("DOVI")
```

The `dvh1` variant is emitted **only for clients that explicitly declare DOVI support**. Per the PR author, a client that fails to declare a DOVI range type causes the server to reject copy and **transcode P5 to SDR** — not green-and-purple, but a silent 4K SDR transcode. Neither DV nor a cheap remux.

→ **Our `DeviceProfile` must declare DOVI in its requested range types.** This is a hard requirement, not an optimization.

**Deployment caveat:** merged to `master`, not confirmed backported to 10.11.x. A backport was requested but left to maintainer discretion. Verify the fix is present in whatever release the server actually runs.

**Consequence:** the fallback engine does **not** need a DV Profile 5 job. It remains scoped to lossless audio and PGS subtitles only (§5b).

Caveats:

- The RPU is *rewritten* to be 8.1-compatible, not copied. For FEL sources this is effectively FEL → MEL → 8.1. Tools like `dovi_convert` analyze first and skip files where conversion is unsafe, so some sources will not survive cleanly. **Spot-check converted output against source rather than assuming.**
- **Convert the video profile only. Do not flatten the container.** Tools such as `dvmkv2mp4` also transcode TrueHD/DTS-HD MA to E-AC-3 and OCR PGS to SRT as part of producing an MP4. That permanently discards lossless audio and bitmap subtitles for no benefit — Jellyfin remuxes MKV to fMP4 on the fly at near-zero cost.
- **Archival:** keep the original P7 rip (or the full disc ISO) alongside the converted copy if FEL data may matter later. Roughly 2× storage per title. Convert-in-place is irreversible.

### 5b. Remaining AVPlayer constraints after conversion

Of the four original failure layers, the video layer is resolved by 5a. Three remain:

| Layer | Rip contains | AVPlayer | Resolution |
|---|---|---|---|
| Container | Matroska (.mkv) | Unsupported — MP4/MOV/fMP4/HLS only | Jellyfin remuxes to fMP4. No re-encode, near-zero CPU. Non-issue. |
| Video | HEVC Main 10, DV Profile 8.1 *(after 5a)* | Supported — direct play with full DV | **Resolved.** P5 also direct-plays, provided the profile declares DOVI (§5a). |
| Audio | TrueHD Atmos / DTS-HD MA | Neither decodable nor passthrough-able | Transcode to E-AC-3 JOC (lossy), or use fallback engine. |
| Subtitles | PGS bitmap | WebVTT, TTML/IMSC, CEA-608/708 only | Expose text tracks only, or use fallback engine. Burn-in forces a full video transcode — avoid. |

### Engine decision

**AVPlayer is the primary engine for all online video, including DV Profiles 5 and 8.1.** A secondary engine (VLCKit or MPVKit) exists for lossless audio playback, PGS subtitle rendering, **and offline playback of "Original" downloads** — never for online video. (Issue #16179 is fixed upstream, so P5 does not require the fallback engine; see §5a.)

- Engine selection happens at `PlaybackInfo` time, derived from MediaStream metadata — **not** on playback failure.
- Offline playback has no `PlaybackInfo` call to derive from; engine selection there is driven by the download's recorded container and quality tier (§5d).
- AVPlayer gets: SharePlay coordination, AirPlay, PiP, native Dolby Vision, Now Playing integration.
- Fallback engine costs manual AirPlay / PiP / Now Playing work, and is invoked far less often than originally scoped.

### Audio: lossless is achievable, but not via passthrough

**Corrected understanding.** tvOS exposes no bitstream passthrough for TrueHD or DTS-HD MA; Apple TV decodes on-device and outputs Dolby MAT or multichannel LPCM. Passthrough is not an option.

However, a software decoder can decode TrueHD / DTS-HD MA locally and output **multichannel LPCM**, which is bit-accurate up to 7.1 at 48 kHz. Effectively all commercial TrueHD and DTS-HD MA tracks are mastered at 48 kHz, so this is lossless in practice. Infuse does exactly this.

The real tradeoff is therefore **lossless channels vs. Atmos objects**, not lossless vs. lossy:

| Path | Delivered to receiver |
|---|---|
| AVPlayer + E-AC-3 JOC | Lossy, Atmos objects preserved |
| Fallback engine, software decode → LPCM | Lossless channels, Atmos objects lost |
| Bitstream passthrough | Unavailable on tvOS |

**Design implication:** this may warrant a per-title or per-user preference rather than a fixed policy. Some content is better served by Atmos objects, some by lossless channels.

**Known defect to verify:** jellyfin-ffmpeg issue #584 reports that copying E-AC-3 JOC into fMP4 omits Atmos signaling in the `dec3` box (`complexity_index_type_a = 0`), causing AVFoundation to render multichannel without Atmos. A June 2025 ffmpeg change reportedly fixed this for MKV→fMP4 HLS on iOS. Confirm on the running build.

**Also verify:** tvOS 26 was announced at WWDC 2025 with audio passthrough support. Contemporary community reading was that it covers lossy Atmos only, not TrueHD or DTS:X — but that was beta-period speculation and tvOS 26 has since shipped. Check current Apple documentation.

---

### 5d. Offline playback engine for "Original" downloads

**Decision: offline playback of an "Original" download uses the fallback engine (VLCKit / MPVKit), regardless of its audio and subtitle formats.**

The problem this resolves: an "Original" download is a byte-for-byte copy via `GET /Items/{id}/Download` (§3a), so what lands on device is a Matroska `.mkv`. **AVPlayer cannot open Matroska.** Online this never surfaces, because Jellyfin remuxes MKV to fMP4 on the fly at near-zero cost (§5b). Offline there is no server to do that.

Alternatives rejected:

| Option | Why not |
|---|---|
| Drop "Original" from the download quality picker | Removes the single most valuable offline case — keeping the untouched remux on an iPad. |
| Remux MKV → fMP4 on device at download time | Preserves AVPlayer and everything that comes with it, but needs an on-device remuxer plus transient disk headroom on a 60 GB file. Most engineering by a wide margin, for a benefit that only applies offline. |

**Accepted losses.** For offline originals specifically: no native Dolby Vision through AVPlayer, no AirPlay, no PiP, and Now Playing must be wired by hand (which the fallback engine already requires — see §5b). This widens the fallback engine's remit beyond the lossless-audio-and-PGS scope set above; the engine ships either way, so the cost is scope, not a new dependency.

**Reduced-bitrate downloads are unaffected.** They are produced by a server-side transcode (§3a), so their container and codecs are already whatever the client's profile asked for. Those play on AVPlayer offline.

**Design implication:** the download record must persist enough metadata — container, video codec and DV profile, audio codecs, subtitle formats — to select the engine offline without contacting the server.

### 5c. Participant capability in shared sessions

Codec capability is near-universal on hardware new enough to run OS 26. The shared profile (fMP4/HLS, HEVC Main 10, DV 8.1, E-AC-3) is unremarkable for modern Apple silicon — every iPhone in the iOS 26 support window has hardware HEVC Main 10 decode and Dolby Vision.

Two genuine capability gaps, worth confirming rather than assuming:

- ~~**Intel Macs.**~~ Out of scope for v1 (§1).
- ~~**Apple TV HD (non-4K).**~~ Out of scope for v1 (§1).

With both excluded, no supported device is a capability outlier: every Apple silicon device in the OS 26 window handles the shared profile.

### The reframing

**The realistic watch-party failure is participant bandwidth, not decode capability.** A device can decode 4K HEVC perfectly and still stall on a 60–80 Mbps UHD remux over cellular or weak wifi.

Bandwidth is dynamic, so a static capability intersection would not catch it. The correct mitigation is **adaptive bitrate**, currently on the deferred list (§2). If watch parties matter in practice, ABR's priority should rise accordingly — it addresses the failure mode that will actually occur, whereas profile intersection addresses one that probably will not.

---

## 6. Session-aware profile resolution

**Decision:** Playback profile is a resolved value, not a device constant.

```
resolveProfile(deviceCapabilities, sessionMode) -> DeviceProfile
```

- `sessionMode = .solo` → advertise full hardware capability (DV 8.1, TrueHD and DTS-HD MA via fallback engine, PGS).
- `sessionMode = .shared` → advertise the AVPlayer-safe subset (fMP4, DV 8.1, E-AC-3 JOC, text subtitles).

**Video is identical in both modes** after the §5a library conversion — DV 8.1 direct-plays either way. Only audio and subtitles differ. This is a significant simplification over the original design, where the two modes had different video paths.

Engine selection falls out of the resolved profile rather than being decided independently. `PlaybackInfo` requests are therefore always honest about what the current configuration can handle.

### Consequence: SharePlay uses AVPlayer only

Because the shared profile is always AVPlayer-compatible, `AVDelegatingPlaybackCoordinatorDelegate` is **not implemented in v1**. This removes a whole code path, keeps AirPlay and PiP working during watch parties, and leaves one playback path to debug. It can be added later if the audio downgrade proves unacceptable.

### Transition handling (solo → SharePlay mid-playback)

Only required when the solo session is using the fallback engine — i.e. the item has lossless audio or PGS subtitles selected. **If solo playback is already on AVPlayer, no transition is needed at all**: attach the coordinator in place.

When a transition is required:

1. Capture position, active audio track, subtitle selection **before** teardown.
2. Map tracks **by language and characteristic** (e.g. `.forcedNarrative`), never by index — the shared variant has fewer streams and indices will not survive the remux.
3. Tear down the fallback engine.
4. Re-resolve profile with `sessionMode = .shared`; request new `PlaybackInfo`.
5. Seek to captured position **before** attaching the coordinator. Attaching first causes the coordinator to observe a rate change at position zero and broadcast it.

Note: the tvOS HDMI renegotiation flash previously listed here no longer applies — video stays DV 8.1 across the transition, so there is no display-mode change.

### User-facing messaging

State the actual delta, not "compatibility." Both profiles are resolved at that moment, so the diff is free to compute. Show nothing when the profiles are identical.

- Good: "Watch party will restart this with Dolby Digital+ audio instead of TrueHD."
- Bad: "Starting a watch party will use a compatible format."

---

## 7. Open questions

| # | Question | Blocking? |
|---|---|---|
| 1 | ~~Does Jellyfin's ffmpeg cleanly strip the DV enhancement layer?~~ **RESOLVED — see §8.** Superseded by the §5a conversion decision; the strip is no longer relied upon. | Closed |
| 2 | ~~tvOS support for TrueHD / DTS-HD MA~~ **RESOLVED — see §5b.** No passthrough, but software decode to multichannel LPCM is lossless in practice. Residual: confirm tvOS 26 passthrough scope, and the `dec3` Atmos signalling defect (jellyfin-ffmpeg #584). | Mostly closed |
| 2a | ~~Does Jellyfin's remux write valid DV boxes?~~ **RESOLVED — see §8a.** Yes, but only when the client `DeviceProfile` triggers `-strict unofficial`. This is a client-side bug we control. Residual: verify against the server's ffmpeg log during implementation. | Closed |
| 3 | ~~Download strategy?~~ **DECIDED: per-download quality choice**, spanning reduced-bitrate variants through the untouched original. Original uses `/Items/{id}/Download`; reduced variants require a server-side transcode. **Note: this is a scope increase over original-only** — see §3a. | Closed |
| 4 | ~~AirPlay server reachability?~~ **DECIDED: non-issue.** The Apple TV is hardwired on the same LAN as the server, so URL-handoff AirPlay works. Revisit only if scope broadens to users whose AirPlay target lacks server access. | Closed |
| 5 | ~~Group profile as capability intersection across participants?~~ **DECIDED: not needed in v1 — see §5c.** Intel Macs and Apple TV HD are out of scope, which removes the only real capability outliers; everything else in the OS 26 window handles the shared profile. The realistic watch-party failure is participant bandwidth, which needs adaptive bitrate rather than profile negotiation. Keep profile resolution a pure function so intersection can be added later. | Closed |
| 6 | ~~Subtitles in SharePlay sessions?~~ **DECIDED: accept the loss.** Expose text tracks only in shared mode; forced-narrative subs are unavailable on PGS-only titles during watch parties. Never burn in — it forces a full 4K transcode. | Closed |
| 7 | ~~Where does P7→8.1 conversion happen?~~ **DECIDED: offline, server-side, at rip time — see §5a.** Not on-device, and not on-the-fly (Jellyfin can only strip DV during remux, not convert profiles). **Library target is 8.1**; the client supports both P5 and 8.1, and does not handle P7 (see §5a). Archival policy (keep originals / ISOs vs. convert in place) remains an open storage decision. | Mostly closed |
| 8 | ~~Lossless channels vs. Atmos objects?~~ **DECIDED: user preference.** Neither dominates, so expose it as a setting rather than a fixed policy. See §5b. | Closed |
| 9 | ~~Jellyfin server version?~~ **DECIDED: migrate to 12.0 — see §1a.** PR #16362 is only in 12.x; no 10.11.x backport exists. 12.0 is also the API surface the client will ship against. Residual: confirm whether 12.0 has gone stable before migrating. | Closed |
| 10 | **How are media requests authenticated under 12.0?** If query-parameter `api_key` is rejected, HLS segment and image requests need the `Authorization` header, which AVPlayer does not attach natively — see §3b. Resolve before building the playback layer. | **Yes — blocks playback layer** |
| 11 | ~~Which engine plays an "Original" download offline?~~ **DECIDED: the fallback engine — see §5d.** An Original download is a byte-for-byte `.mkv` and AVPlayer cannot open Matroska; offline there is no server to remux. Accepted losses: no native DV, AirPlay or PiP for offline originals. | Closed |

---

## 8. Investigation: Dolby Vision handling in jellyfin-ffmpeg

### Finding 1 — DV removal is a server-native feature

`MediaBrowser.Controller/MediaEncoding/EncodingHelper.cs` implements a `DynamicHdrMetadataRemovalPlan`. For HEVC it emits `hevc_metadata=remove_dovi=1`, falling back to `dovi_rpu=strip=1` when the running ffmpeg build lacks that bitstream filter option. An equivalent path exists for AV1, and a separate plan handles HDR10+ removal. Jellyfin-ffmpeg 7.0.2-4 added direct DV removal.

**Implication:** the §6 shared-mode strip is not a risk. It is supported, tested, and driven by the client's `DeviceProfile`.

### Finding 2 — The real risk is inverted

Since Jellyfin 10.11, the reported field problem is DV being stripped *too aggressively*. Devices genuinely capable of Profile 7 (e.g. NVIDIA Shield Pro) receive HDR10 because their profile reports no enhancement-layer support. Prior versions passed the file through and let the device handle it internally.

**Revised open question:** will the solo-mode `DeviceProfile` correctly avoid triggering the strip? A profile that under-reports capability produces a silent quality downgrade with no error. This needs an explicit verification step — confirm via the server's playback log that solo mode reports direct play, not remux.

### Finding 3 — Profile 8.1 conversion collapses the problem (decision made, see §5a)

Apple TV supports Dolby Vision **Profile 8.1**. `dovi_tool -m 2` converts a P7 RPU to be 8.1-compatible; `dovi_convert` automates this for Blu-ray rips, analyzing files first and converting only where safe.

**The decisive fact: no Apple device plays Profile 7 in any form.** FEL decoding is limited to niche hardware (Ugoos AM6B+ on CoreELEC, Vero V on OSMC). The FEL residual is therefore unreachable on the target platform whether or not the file is converted — so conversion discards nothing AVPlayer could have rendered, and gains dynamic metadata over the HDR10 fallback. This makes the MEL/FEL distinction irrelevant to the decision.

Community FEL/MEL references, retained for archival planning rather than for the conversion decision:

- `github.com/iammarxg/FEL` — per-title list, archived from CoreELEC forums
- blu-ray.com forum thread 276448 — the long-running original source
- Studio heuristics (indicative, 2019–2024 vintage, verify anything recent): Paramount, Universal, Lionsgate, Criterion, Kino Lorber lean FEL; Warner, Disney, Sony lean MEL. Notable exceptions: *2001: A Space Odyssey*, *Black Panther*. One estimate puts FEL at ~30–40% of DV discs.

**Unresolved claim worth a second source:** R_volution's support documentation states that the MKV container does not correctly carry FEL — that metadata is only partially preserved and base/enhancement layer synchronization can be disturbed, because FEL was specified for the UHD Blu-ray ISO/BDMV structure. This comes from a hardware vendor explaining their own players' behavior. Counter-evidence: `dovi_tool` explicitly supports demuxing single-track dual-layer P7 from MKV, suggesting the data survives structurally. If the R_volution claim holds, MakeMKV rips lose meaningful FEL fidelity regardless, and only full disc ISOs constitute a real archive.

---

## 8a. Investigation: Dolby Vision signalling through Jellyfin's remux (resolves Q2a)

**Answer: Jellyfin can preserve DV through fMP4/HLS remux, but only when the client's `DeviceProfile` causes the server to pass `-strict unofficial` (`-strict -2`) to ffmpeg.**

### Evidence

- Swiftfin issue #1852 (Dec 2025, server 10.11.5): remuxing MKV→fMP4 HLS, ffmpeg logs `Not writing 'dvcC'/'dvvC' box. Requires -strict unofficial`. Result: P5 renders green/purple, P8 falls back to HDR10, P7 falls back to HDR. The issue title attributes this to the server not being informed of the client's DV compatibility.
- Jellyfin transcode logs from Safari and WebOS paths in the same period show `-codec:v:0 copy -tag:v:0 dvh1 -strict -2` being emitted correctly. The server is capable; the trigger is client-side.

**Conclusion: this is a client-side profile bug, under our control.** Swiftfin currently gets it wrong; our profile must get it right. Add an explicit verification step against the server's ffmpeg log.

### Three claims must agree for AVPlayer

The HLS manifest `CODECS` attribute, the sample entry fourcc, and the `dvcC`/`dvvC` box all describe the same track, and AVPlayer cross-checks them.

For **DV Profile 8.1** specifically:

| Element | Correct value | Why |
|---|---|---|
| Sample entry | `hvc1` — **not** `dvh1` | The 8.1 base layer is genuinely plain-HEVC-compatible. The `dvvC` box performs the upgrade. Tagging `dvh1` would deny the HDR10 fallback that makes 8.1 worth having. |
| DV box | `dvvC` present | Requires `-strict unofficial`. These are Dolby's spec, not ISO's, so ffmpeg's movenc refuses to write them by default. Without it, the output is HDR10 with extra bytes. |
| Manifest `CODECS` | `hvc1...` | Must match the sample entry. |
| Manifest `SUPPLEMENTAL-CODECS` | `dvh1.08.XX/db1p` | This is where 8.1 declares Dolby Vision. `db4h` for 8.4. Jellyfin already emits this correctly. |

Profile 5 is the only case where the **primary** `CODECS` field must be `dvh1`, precisely because it has no compatible base layer to supplement — there is nothing to put in `SUPPLEMENTAL-CODECS`. See §5a for the resolved handling and the mandatory DOVI declaration.

Contrast with **Profile 5**, which needs `dvh1` in the primary `CODECS` field (its picture is IPT-PQc2; an `hvc1` entry produces the familiar green-and-purple). Jellyfin issue #16179 documented Apple TV dropping to HDR because the manifest declared `hvc1` while the bitstream was tagged `dvh1`. **Fixed upstream by PR #16362, merged 28 Mar 2026** — see §5a for the client-side requirement it introduces.

**Implication:** the 8.1 library target was never affected by #16179 — `hvc1` plus `SUPPLEMENTAL-CODECS` is correct for 8.1 and Jellyfin already emits it. P5 was the affected case, and is now fixed upstream. Both profiles are viable on AVPlayer, contingent on the server running a build containing PR #16362 and on our profile declaring DOVI.

---

- **Persona is the author**: software engineer, Swift and TypeScript primary. Runs a home Jellyfin server on an OptiPlex. Plans to build a UHD Blu-ray rip library (does not currently have one). Watches on iPhone, iPad, and Apple TV, both at home and remotely.
- **Narrative candidate**: "Watch my own library at the best quality my hardware allows, on any of my Apple devices, at home or away — and occasionally with someone else."
- Backbone activities should be **user behaviors**, not modules. Resist mapping "authentication," "playback engine," "download manager" — those are implementation. Map what the user does.
- Sections 3–6 are implementation constraints that shape *tasks*, not activities. They belong in the lower rows of the map, and several belong below the v1 release line.
- **§5a is a library-preparation decision, not a client feature.** It does not belong on the map as user-facing work, but it is a prerequisite that shapes what the client must handle.
- Open questions 1, 2 and 2a are resolved (§8, §5b, §8a). **One blocking unknown remains: question 10** (media-request authentication under 12.0, §3b). It does not block mapping, but it must be resolved before the playback layer is built, and it should appear as a spike in the first slice. The residual verification items (DV box emission, `dec3` Atmos signalling, tvOS 26 passthrough scope) are implementation-time checks, not design gates, and belong as acceptance criteria on the relevant playback tasks rather than as spikes.
- Questions 3–8 are open design choices, not unknowns. Several are natural release-line decisions: question 8 (lossless vs. Atmos) in particular reads as a v1 default plus a later preference toggle.
- **The client can be built entirely without any ripped media.** Auth, browsing, `PlaybackInfo`, progress reporting, SharePlay, downloads and search are all independent of Dolby Vision. HDR/DV verification is a later slice, not a blocker on starting.
- **§5a is now decided**, so the solo/shared video split and the fallback engine's video role are already out of scope. Do not map them. The fallback engine appears only in tasks about lossless audio and PGS subtitles.
