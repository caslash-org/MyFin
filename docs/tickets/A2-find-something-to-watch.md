# A2 · Find something to watch

```yaml
id: A2
type: Epic
title: "Find something to watch"
parent: null
labels: []
```

## Context

Everything between opening the app and pressing play. Browsing a personal UHD library,
picking up a half-watched series, searching for something specific, and deciding whether
a given title is the one — including whether it is the Dolby Vision, Atmos version worth
watching on the good screen.

This is where the client is measured against Netflix and Disney+ rather than against other
Jellyfin clients, and where the gap analysis put most of its weight: Smart Continue
Watching and better search are both prioritised features, not incidental browsing.

## Scope

- A2-S1 Browse my library
- A2-S2 Pick up where I left off
- A2-S3 Search for something
- A2-S4 Decide what to watch

## References

Decisions doc §2; story map activity `A2`

---

# A2-S1 · Browse my library

```yaml
id: A2-S1
type: Feature
title: "Browse my library"
parent: A2
labels: []
```

## Context

The default surface of the app. A personal library of UHD rips is small in item count but
heavy in artwork, and it has to feel immediate on a TV over a remote link as well as on a
phone on the LAN.

## Scope

- A2-S1-T01 Home screen with library rows
- A2-S1-T02 Poster grid using /Items/{id}/Images/Primary
- A2-S1-T03 Lazy-load and paginate a large library
- A2-S1-T04 Cache artwork on device
- A2-S1-T05 Focus-engine navigation (tvOS)

## References

Story map step `A2-S1`

---

# A2-S1-T01 · Home screen with library rows

```yaml
id: A2-S1-T01
type: Story
title: "Home screen with library rows"
parent: A2-S1
labels: []
```

## Context

The landing surface after launch. Rows of the user's actual libraries — Movies, TV Shows,
whatever else the server exposes — plus Continue Watching (A2-S2-T01) at the top, because
resuming is the most common thing the user does.

## Requirements

1. The home screen MUST fetch the user's views (`GET /UserViews`) and render one row per
   library, in the server's configured order.
2. Continue Watching (A2-S2-T01) MUST be the first row when it is non-empty, and MUST be
   absent rather than shown empty.
3. Rows MUST render progressively — a row appears as its data arrives, rather than the
   screen blocking on the slowest request.
4. The screen MUST handle the empty case: a server with no libraries, or libraries with no
   items, gets an explanatory state rather than a blank screen or a spinner.
5. Pull-to-refresh (iOS/iPadOS) and an equivalent refresh affordance (tvOS) MUST re-fetch.
6. The layout MUST adapt across iPhone, iPad and Apple TV rather than scaling one design —
   row heights, poster sizes and item counts differ per platform.
7. The screen MUST be usable offline, showing cached content and downloads (A4-S4-T01)
   with the offline state visible (A1-S3-T04).

## Acceptance Criteria

- [ ] Every library configured on the server appears as a row, in the server's order
- [ ] Continue Watching is the top row when non-empty and is absent when empty
- [ ] A slow library row does not prevent the others from rendering
- [ ] A server with no libraries shows an explanatory state, not a blank screen
- [ ] Refreshing re-fetches views and row contents
- [ ] The screen is checked on iPhone, iPad and Apple TV and is laid out appropriately on each
- [ ] Launching offline shows cached rows and downloaded items rather than an error screen

## References

Story map `A2-S1-T01`

---

# A2-S1-T02 · Poster grid using /Items/{id}/Images/Primary

```yaml
id: A2-S1-T02
type: Story
title: "Poster grid using /Items/{id}/Images/Primary"
parent: A2-S1
labels: [blocked]
blocked_by: [A1-S3-T01]
```

## Context

Artwork is most of what the browse experience is. Posters come from
`/Items/{id}/Images/Primary`, sized by query parameters so the client is not pulling
full-resolution art onto a phone.

**Blocked on the media-request authentication spike (A1-S3-T01).** Image URLs are one of
the three URL classes that conventionally carry `api_key` as a query parameter. If 12.0
rejects that, image loading needs the `Authorization` header, which changes how images are
fetched — the image loader must go through the app's authenticated session rather than a
plain URL. Do not build this on the assumption that a query token works.

## Requirements

1. Posters MUST be fetched from `/Items/{id}/Images/Primary`, requesting a size
   appropriate to the display — `maxWidth`/`maxHeight` and `quality` set per platform and
   per cell size, never the unbounded original.
2. Image requests MUST authenticate using whatever mechanism A1-S3-T01 resolves. The
   fetching path MUST be a single injectable component so that swapping mechanisms is one
   change.
3. The client MUST send the item's `ImageTags` value as the `tag` parameter, so that
   server-side artwork changes invalidate correctly and caching stays sound.
4. Items with no primary image MUST render a placeholder carrying the title, not a broken
   image or an empty cell.
5. Image loading MUST be cancelled when a cell is recycled or scrolled out of view.
6. Aspect ratios MUST be respected per item type — posters for movies and series, thumbs
   or 16:9 for episodes — without distortion.
7. Decoding MUST happen off the main thread.

## Acceptance Criteria

- [ ] Posters render in the grid, at a requested size proportionate to the cell rather than full resolution
- [ ] The authentication mechanism matches A1-S3-T01's decision, and lives in one swappable component
- [ ] Requests include the `tag` parameter derived from `ImageTags`
- [ ] An item with no artwork shows a titled placeholder
- [ ] Fast scrolling cancels off-screen image requests, verified by traffic capture
- [ ] Movie posters, series posters and episode thumbs each render at their correct aspect ratio
- [ ] Scrolling a full library stays smooth, with no main-thread image decoding

## References

Story map `A2-S1-T02`; blocked by `A1-S3-T01`

---

# A2-S1-T03 · Lazy-load and paginate a large library

```yaml
id: A2-S1-T03
type: Story
title: "Lazy-load and paginate a large library"
parent: A2-S1
labels: []
```

## Context

Browsing goes through `GET /Items`. Requesting a whole library at once is wasteful on the
LAN and painful remotely, so the client pages through it as the user scrolls.

## Requirements

1. Library contents MUST be fetched via `GET /Items` using `StartIndex` and `Limit`
   paging, never as a single unbounded request.
2. The client MUST request only the `Fields` it actually renders, rather than the full
   `BaseItemDto`.
3. The next page MUST be prefetched before the user reaches the end of the current one, so
   scrolling does not visibly stall.
4. `TotalRecordCount` from the response MUST drive the scroll extent, so the scrollbar and
   any count display are honest before everything is loaded.
5. Concurrent and duplicate page requests for the same range MUST be coalesced.
6. A failed page MUST be retryable in place without discarding pages already loaded.
7. Sort order MUST be applied server-side via `SortBy`/`SortOrder` so paging stays
   coherent across requests.

## Acceptance Criteria

- [ ] Opening a library issues a bounded first request, not one for every item
- [ ] Scrolling to the end of a page loads the next before the user hits the boundary
- [ ] `Fields` is restricted to what is rendered, verified against the outbound request
- [ ] Scroll extent reflects `TotalRecordCount` from the first response
- [ ] Rapid scrolling does not produce duplicate requests for the same `StartIndex`
- [ ] Killing the network mid-scroll allows retrying just the failed page
- [ ] Changing sort order re-pages from the start and stays consistent across page boundaries

## References

Story map `A2-S1-T03`

---

# A2-S1-T04 · Cache artwork on device

```yaml
id: A2-S1-T04
type: Story
title: "Cache artwork on device"
parent: A2-S1
labels: []
```

## Context

Artwork is the same on every launch and it is the bulk of browse traffic. Caching it makes
browsing instant on return, makes remote browsing viable, and is what lets the home screen
render at all when offline.

## Requirements

1. Fetched images MUST be cached to disk, keyed by item id, image type, image tag and
   requested size — so a changed `ImageTags` value produces a miss rather than stale art.
2. The cache MUST have a bounded size with a least-recently-used eviction policy.
3. An in-memory tier MUST sit in front of the disk tier for images currently on screen.
4. Cached artwork MUST be served when offline, so browse and Continue Watching render
   without the server (A1-S3-T04).
5. The cache MUST live in a directory excluded from iCloud/iTunes backup, and marked as
   purgeable where the platform supports it.
6. The user MUST be able to clear the artwork cache from settings, and the amount used
   MUST be shown there.
7. The artwork cache MUST be accounted separately from downloaded media (A4-S4-T03) so the
   two are not confused in storage reporting.

## Acceptance Criteria

- [ ] Second launch renders the home screen artwork with no image requests on the wire
- [ ] Changing a poster on the server produces a new tag and a fresh fetch, not a stale image
- [ ] The cache stops growing at its bound and evicts least-recently-used entries
- [ ] Browsing works offline with previously seen artwork
- [ ] The cache directory is excluded from backup
- [ ] Settings shows cache size and clearing it empties the directory and frees the space
- [ ] Artwork cache size and downloaded-media size are reported as distinct figures

## References

Story map `A2-S1-T04`

---

# A2-S1-T05 · Focus-engine navigation

```yaml
id: A2-S1-T05
type: Story
title: "Focus-engine navigation"
parent: A2-S1
labels: [platform:tvos]
```

## Context

**tvOS.** On Apple TV, navigation *is* the focus engine. A grid that fights it — focus
jumping unpredictably between rows, losing position on return, or trapping the user —
reads as broken in a way no amount of visual polish compensates for.

## Requirements

1. Every interactive element MUST be focusable and reachable with the Siri Remote. No
   element may be actionable only by tap or click.
2. Focus MUST move predictably: left and right within a row, up and down between rows,
   with no dead ends and no traps.
3. Focused items MUST show the standard focus treatment — scale and shadow — so the
   focused element is unmistakable across a room.
4. Returning from item detail to the grid MUST restore focus to the item the user came
   from, not to the start of the row.
5. Focus MUST be restored correctly after a row's contents load asynchronously, without
   snapping away from where the user put it.
6. The Menu button MUST navigate back one level, and MUST reach the home screen rather
   than exiting the app from a nested screen.
7. Long lists MUST support fast scrolling and MUST NOT require dozens of discrete swipes
   to traverse.

## Acceptance Criteria

- [ ] Every interactive element on every tvOS screen is reachable with the remote alone
- [ ] Directional navigation within and between rows behaves predictably, with no trapped focus
- [ ] The focused item is visually unmistakable from normal viewing distance
- [ ] Entering an item and pressing Menu returns focus to that same item
- [ ] A row that finishes loading after focus has moved does not steal it back
- [ ] Menu from a nested screen walks back up rather than exiting the app
- [ ] A library of several hundred items can be traversed without excessive swiping

## References

Story map `A2-S1-T05`

---

# A2-S2 · Pick up where I left off

```yaml
id: A2-S2
type: Feature
title: "Pick up where I left off"
parent: A2
labels: []
```

## Context

"Smart Continue Watching" is one of the prioritised features from the gap analysis, and
the thing commercial apps do noticeably better than Jellyfin clients: next-up across a
season boundary, one entry per series, and series the user has quietly abandoned dropping
off the row instead of sitting there forever.

All of it sits on progress reporting (A3-S6-T01) actually working. Handoff — receiving a
session started on another device — lands here too, because from the user's point of view
it is the same behaviour: carry on from where I was.

## Scope

- A2-S2-T01 Continue Watching row from server resume points
- A2-S2-T02 Next up across a season boundary
- A2-S2-T03 Dedupe repeat entries for one series
- A2-S2-T04 Drop series I abandoned
- A2-S2-T05 Hand off a session from another of my devices

## References

Decisions doc §2; story map step `A2-S2`

---

# A2-S2-T01 · Continue Watching row from server resume points

```yaml
id: A2-S2-T01
type: Story
title: "Continue Watching row from server resume points"
parent: A2-S2
labels: [blocked]
blocked_by: [A3-S6-T01]
```

## Context

The single most-used row in the app: what the user was watching, ready to resume at the
right second, on whichever device they pick up.

This depends entirely on progress reporting (A3-S6-T01) working. The server's resume
points are only as good as what the client reports back to it — if `/Sessions/Playing/Progress`
is not being sent, this row is empty or wrong, and no amount of work here fixes it.

## Requirements

1. The row MUST be built from the server's resume points (`GET /Users/{userId}/Items/Resume`),
   which makes it inherently cross-device.
2. Each entry MUST show progress as a position indicator and MUST resume at the reported
   `PlaybackPositionTicks`, not from the start.
3. Entries MUST be ordered by most recently played first.
4. An item watched to completion MUST leave the row, and for a series MUST be replaced by
   the next episode (A2-S2-T02) rather than simply disappearing.
5. The row MUST refresh when the app returns to the foreground and after playback stops,
   so it is never stale by a session.
6. Series entries MUST display the series name plus the episode identity (season and
   episode number, episode title), not the bare episode title.
7. The row MUST be absent, not empty, when there is nothing to resume.
8. Entries MUST reflect locally queued progress that has not yet synced (A4-S4-T02), so an
   offline session is not visually lost.

## Acceptance Criteria

- [ ] Watching 20 minutes of a film on the iPhone makes it appear on the Apple TV's row at that position
- [ ] Selecting an entry resumes at the reported position, not from zero
- [ ] Entries are ordered most-recently-played first
- [ ] Finishing an episode removes it and surfaces the next episode of that series
- [ ] Backgrounding and returning refreshes the row
- [ ] A series entry reads as series name plus S/E and episode title
- [ ] With nothing in progress, the row is not rendered at all
- [ ] Progress recorded offline appears in the row before it has synced

## References

Story map `A2-S2-T01`; blocked by `A3-S6-T01`

---

# A2-S2-T02 · Next up across a season boundary

```yaml
id: A2-S2-T02
type: Story
title: "Next up across a season boundary"
parent: A2-S2
labels: []
```

## Context

Finishing the last episode of a season should offer the first episode of the next season.
Clients that only look within the current season strand the user at a season boundary,
which is exactly where a series is most likely to be dropped.

## Requirements

1. After the final episode of a season is watched, the next-up entry MUST be the first
   unwatched episode of the following season, when one exists.
2. Next-up resolution MUST use the server's `GET /Shows/NextUp` endpoint rather than a
   hand-rolled traversal of the episode list.
3. Season ordering MUST follow the server's index numbers, and specials (season 0) MUST
   NOT be offered as next-up unless they are the only remaining unwatched episodes.
4. When a series has been fully watched, it MUST produce no next-up entry rather than
   looping to the start.
5. When the next season exists on the server but has no episodes, the series MUST NOT
   produce a broken or empty entry.
6. The same resolution MUST drive both the Continue Watching row and autoplay-next
   (A3-S6-T04), so the two never disagree about what comes next.

## Acceptance Criteria

- [ ] Watching the last episode of season 1 surfaces season 2 episode 1 as next up
- [ ] Next-up comes from `GET /Shows/NextUp`, verified by traffic capture
- [ ] A specials season is not offered ahead of the next regular season
- [ ] A fully watched series produces no next-up entry and does not loop
- [ ] A season present but empty on the server yields no entry rather than a broken one
- [ ] The Continue Watching row and autoplay-next resolve to the same episode

## References

Story map `A2-S2-T02`

---

# A2-S2-T03 · Dedupe repeat entries for one series

```yaml
id: A2-S2-T03
type: Story
title: "Dedupe repeat entries for one series"
parent: A2-S2
labels: []
```

## Context

Resume points are per-item, so a series that has been dipped into across several episodes
can produce several entries in the row — a partially watched episode 3, a partially watched
episode 7, and a next-up episode 9. The row should carry one entry per series: the place
the user should actually go back to.

## Requirements

1. The Continue Watching row MUST contain **at most one entry per series**.
2. **Decision made while drafting** — when a series has multiple candidates, the entry
   shown MUST be the **most recently played** one. If that episode is partially watched,
   the entry resumes it; if it was watched to completion, the entry is the series' next-up
   episode (A2-S2-T02).
3. Movies MUST NOT be deduped against one another; the rule applies to series only.
4. Deduping MUST NOT hide progress: selecting the series entry MUST resume the correct
   episode at the correct position.
5. Other partially watched episodes of that series MUST remain reachable from the series
   page (A2-S4-T02), where their progress is still shown.
6. The rule MUST be deterministic — the same server state always produces the same row.

## Acceptance Criteria

- [ ] Partially watching three episodes of one series produces exactly one row entry
- [ ] That entry is the most recently played episode, resuming at its position
- [ ] When the most recent episode was finished, the entry is the next-up episode instead
- [ ] Two different films both in progress both remain in the row
- [ ] The other in-progress episodes still show their progress on the series page
- [ ] Refreshing the row repeatedly against unchanged server state yields the same entry every time

## References

Story map `A2-S2-T03`

---

# A2-S2-T04 · Drop series I abandoned

```yaml
id: A2-S2-T04
type: Story
title: "Drop series I abandoned"
parent: A2-S2
labels: []
```

## Context

A series watched two episodes of a year ago sits in Continue Watching indefinitely,
pushing down the things the user is actually watching. Commercial apps quietly age these
out. Jellyfin's resume points do not, so the client has to.

The story map flags this explicitly: the abandonment heuristic is a product decision the
acceptance criteria must pin down, not leave implicit.

## Requirements

1. **Decision made while drafting** — a series is treated as abandoned, and hidden from
   the Continue Watching row, when **no episode of that series has been played in 45
   days**. The threshold MUST be a single named constant, not scattered literals.
2. The rule MUST apply per series, based on the most recent playback activity across the
   whole series — not per episode.
3. Films MUST use the same 45-day rule, based on their own last-played date.
4. Hiding MUST be **client-side and non-destructive**. Server resume points MUST NOT be
   deleted or modified. The item still appears, with its progress intact, on its own detail
   page and in its library.
5. Playing any episode of a hidden series MUST return it to the row immediately.
6. The user MUST be able to see hidden entries — at minimum, the series page must still
   show its in-progress state, so nothing becomes unreachable.
7. Any item explicitly pinned by the user (A2-S2-T06, later slice) MUST be exempt; the
   implementation MUST leave room for that exemption rather than assuming it never comes.

## Acceptance Criteria

- [ ] A series whose last playback was 46 days ago is absent from the row; one at 44 days is present
- [ ] The threshold exists as one named constant
- [ ] Abandonment is judged on the series' most recent activity, not on individual episodes
- [ ] No server-side resume point is deleted or altered — verified against the server before and after
- [ ] The hidden series still shows its progress on its own detail page
- [ ] Playing one episode returns it to the row on the next refresh
- [ ] The hiding rule has an exemption hook for pinned items

## References

Story map `A2-S2-T04`

---

# A2-S2-T05 · Hand off a session from another of my devices

```yaml
id: A2-S2-T05
type: Story
title: "Hand off a session from another of my devices"
parent: A2-S2
labels: []
related: [A3-S5-T02]
```

## Context

The receiving half of Handoff. Two mechanisms are in scope, and both are used: Apple's
`NSUserActivity` Handoff for the immediate, physically-adjacent case, and server-side
resume points for everything else.

They are complementary. Server resume points always work but are only as fresh as the last
progress report; `NSUserActivity` is instant and second-accurate but only works between
nearby signed-in Apple devices. The sending half is A3-S5-T02.

## Requirements

1. The client MUST advertise a receiving `NSUserActivity` for playback, so a session
   broadcast by another of the user's devices appears as a Handoff affordance on this one.
2. The activity's user info MUST carry, at minimum, the Jellyfin `ItemId`, the playback
   position, and the selected audio and subtitle tracks by **language and characteristic**,
   never by index.
3. Accepting a Handoff MUST open the item and resume at the carried position — not at the
   server's last reported position, which will be staler.
4. Handoff MUST degrade cleanly: if the item is unavailable on this device's server, or
   the activity is malformed, the client MUST show a clear message rather than failing
   silently or crashing.
5. Where Handoff is unavailable, the server resume point path MUST already deliver the
   same outcome at coarser fidelity, via Continue Watching (A2-S2-T01).
6. Accepting a Handoff MUST NOT create a duplicate playback session on the server; the
   sending device's session MUST be stopped or superseded.
7. The activity type identifier MUST be declared in the app's Info.plist and MUST be
   consistent across iOS, iPadOS and tvOS.

## Acceptance Criteria

- [ ] Playing on the iPhone surfaces a Handoff affordance on a nearby iPad and Apple TV
- [ ] Accepting resumes the same item within a second or two of the source position
- [ ] The audio and subtitle selections carry across, matched by language and characteristic
- [ ] A malformed or stale activity produces a clear message, not a crash
- [ ] With Handoff disabled, Continue Watching still delivers the same resume at coarser fidelity
- [ ] The server does not end up with two concurrent sessions for the same item
- [ ] The activity type is declared and identical across all three platforms

## References

Decisions doc §2; story map `A2-S2-T05`; sending half `A3-S5-T02`

---

# A2-S3 · Search for something

```yaml
id: A2-S3
type: Feature
title: "Search for something"
parent: A2
labels: []
```

## Context

"Better search" is a prioritised feature: typo tolerance, people and genre search, and
results that appear as the user types. Jellyfin's server-side search is exact-ish and
unforgiving, which is most noticeable on tvOS where every character costs a swipe.

## Scope

- A2-S3-T01 Results appear incrementally as I type
- A2-S3-T02 Search titles
- A2-S3-T03 Search by person: actor, director
- A2-S3-T04 Search by genre
- A2-S3-T05 Tolerate typos

## References

Decisions doc §2; story map step `A2-S3`

---

# A2-S3-T01 · Results appear incrementally as I type

```yaml
id: A2-S3-T01
type: Story
title: "Results appear incrementally as I type"
parent: A2-S3
labels: []
```

## Context

Search should answer before the user finishes typing. On tvOS this matters more than
anywhere else: every additional character is a swipe and a click, so results after three
characters can save the user ten interactions.

## Requirements

1. Results MUST update as the user types, without requiring a submit action.
2. Input MUST be debounced (~250–300 ms) so that a burst of keystrokes issues one request,
   not one per character.
3. In-flight requests MUST be cancelled when superseded, and a late response MUST NOT
   overwrite results for a newer query.
4. Searching MUST begin at a minimum query length (2 characters), below which the client
   shows recent or default content rather than querying.
5. The results list MUST show a loading state that does not clear the previous results
   underneath it, so the view does not flash empty between queries.
6. An empty result set MUST be stated explicitly, distinctly from "still searching".
7. Search MUST remain responsive over a remote link — the UI never blocks on the network.

## Acceptance Criteria

- [ ] Typing produces results without pressing enter or a search button
- [ ] Typing a 10-character query quickly issues a small number of requests, not ten
- [ ] A slow early response never replaces results for a later query
- [ ] A single character does not trigger a request
- [ ] Results do not flash empty between successive queries
- [ ] Zero matches shows "no results", clearly distinct from the loading state
- [ ] Typing remains smooth on tvOS over a remote connection

## References

Story map `A2-S3-T01`

---

# A2-S3-T02 · Search titles

```yaml
id: A2-S3-T02
type: Story
title: "Search titles"
parent: A2-S3
labels: []
```

## Context

The base case: find a film or series by name. Everything else in this step layers on top.

## Requirements

1. The client MUST search item names via `GET /Items` with `SearchTerm`, scoped to the
   user's libraries.
2. Results MUST include movies, series, episodes and seasons, and MUST be visually
   distinguishable by type.
3. Matching MUST cover both `Name` and `OriginalTitle`, so a film known by either name is
   found.
4. Results MUST be ranked with the most relevant first — prefix matches on the title above
   substring matches, and matches on a series above matches on its individual episodes.
5. Selecting a result MUST navigate to the appropriate detail screen: a series result to
   the series page, an episode result to that episode.
6. Results MUST render artwork using the same cached, size-appropriate path as browse
   (A2-S1-T02, A2-S1-T04).
7. Search MUST be paginated on the same terms as browse (A2-S1-T03) rather than fetching
   an unbounded result set.

## Acceptance Criteria

- [ ] Typing a film's name returns it
- [ ] Movie, series and episode results are visually distinguishable
- [ ] A film searched by its original-language title is found
- [ ] A prefix match ranks above a mid-string match; a series ranks above its episodes
- [ ] Selecting a series result opens the series page, and an episode result opens that episode
- [ ] Result artwork comes from the shared image cache
- [ ] A query matching many items pages rather than fetching everything

## References

Story map `A2-S3-T02`

---

# A2-S3-T03 · Search by person: actor, director

```yaml
id: A2-S3-T03
type: Story
title: "Search by person: actor, director"
parent: A2-S3
labels: []
```

## Context

"What else has she been in" is a real way people navigate a library, and one Jellyfin
clients generally do badly. Searching a person's name should find the person, and the
person should lead to their titles.

## Requirements

1. Searching MUST match `Person` items as well as media items, and people MUST appear in
   results as a distinct, labelled group.
2. Selecting a person MUST show the titles in the user's library featuring them,
   retrieved via `GET /Items` filtered by `PersonIds`.
3. The person's titles MUST be grouped or labelled by role where the server provides it —
   acted in, versus directed.
4. People with no titles in the user's library MUST NOT appear in results.
5. Person results MUST show the person's image where the server has one, and a labelled
   placeholder where it does not.
6. Searching a person's name MUST also surface titles whose own metadata matches that
   string, so the person path never hides a direct title match.

## Acceptance Criteria

- [ ] Searching an actor's name returns that person as a labelled result
- [ ] Selecting them lists the library titles they appear in
- [ ] A director's titles are distinguishable from titles they merely acted in
- [ ] A person with no library titles does not appear
- [ ] Person results show an image, or a titled placeholder
- [ ] A query that matches both a person and a title returns both

## References

Decisions doc §2; story map `A2-S3-T03`

---

# A2-S3-T04 · Search by genre

```yaml
id: A2-S3-T04
type: Story
title: "Search by genre"
parent: A2-S3
labels: []
```

## Context

Genre is the other axis people search on when they do not have a specific title in mind.
Typing "sci-fi" should be a way into the library, not a dead end.

## Requirements

1. Searching MUST match genres, presented as a distinct labelled group in the results.
2. Selecting a genre MUST list the user's library items in it, via `GET /Items` filtered
   by `GenreIds`.
3. Genre matching MUST be case-insensitive and MUST tolerate the common punctuation
   variants — "sci-fi" and "Sci-Fi", "film-noir" and "Film Noir".
4. Genres with no items in the user's library MUST NOT appear.
5. A genre listing MUST support the same sorting and paging as a library browse
   (A2-S1-T03).
6. Genres MUST also be browsable from item detail (A2-S4-T01), so a genre shown on a title
   is a way into more of the same.

## Acceptance Criteria

- [ ] Typing a genre name returns it as a labelled genre result
- [ ] Selecting it lists the library items in that genre
- [ ] "sci-fi", "Sci-Fi" and "scifi" all find the same genre
- [ ] A genre with no items in the library does not appear
- [ ] A genre listing sorts and pages like a library
- [ ] Tapping a genre on an item detail screen opens that genre's listing

## References

Decisions doc §2; story map `A2-S3-T04`

---

# A2-S3-T05 · Tolerate typos

```yaml
id: A2-S3-T05
type: Story
title: "Tolerate typos"
parent: A2-S3
labels: []
```

## Context

Server-side search does not do typo tolerance well — a transposed letter returns nothing.
On tvOS, where each character is a swipe, returning nothing for "Intersteller" is a
meaningful failure.

The story map explicitly requires the acceptance criteria to state whether tolerance is
client-side over a fetched index or a server query strategy, rather than leaving it
implicit.

## Requirements

1. **Decision made while drafting: a client-side fuzzy match over a locally cached
   lightweight index, layered behind the server query.** Rationale: this is a personal
   single-user library of a few thousand items at most, the index is small, it works
   offline, and it does not depend on server search behaviour the client cannot change.
2. The index MUST be lightweight — item id, name, original title, sort name, type, year,
   plus person and genre names — never full `BaseItemDto` records.
3. The index MUST be refreshed on a defined schedule (at launch and on manual refresh, at
   minimum) and MUST be persisted so it survives relaunch.
4. Query flow MUST be: issue the server query first; if it returns few or no results,
   supplement with fuzzy matches from the local index. Server results MUST always rank
   above fuzzy ones.
5. Fuzzy matching MUST tolerate at least: single-character transposition, one insertion or
   deletion, and a missing accent or diacritic. The matching algorithm and its distance
   threshold MUST be named in code.
6. The threshold MUST be tight enough that a fuzzy match is plausible — a query must not
   return an unrelated title merely because both are short.
7. Fuzzy-matched results MUST be visually distinguished from exact matches, so the user
   understands why an apparently unrelated result appeared.
8. Fuzzy search MUST work offline against the persisted index.

## Acceptance Criteria

- [ ] "Intersteller" finds *Interstellar*; "Godfathr" finds *The Godfather*
- [ ] A query with a missing accent finds the accented title
- [ ] The index holds only the lightweight fields listed, verified by inspecting the stored data
- [ ] The index persists across relaunch and refreshes at launch
- [ ] Exact server results always rank above fuzzy ones, verified with a query matching both
- [ ] An unrelated three-letter query does not return arbitrary short titles
- [ ] Fuzzy results are visually marked as approximate
- [ ] Fuzzy search returns results with the server unreachable

## References

Decisions doc §2; story map `A2-S3-T05`

---

# A2-S4 · Decide what to watch

```yaml
id: A2-S4
type: Feature
title: "Decide what to watch"
parent: A2
labels: []
```

## Context

The moment before pressing play. For this user, the decision includes a dimension most
clients skip: *which* version this is. A UHD remux with Dolby Vision and a TrueHD Atmos
track is a different proposition on the living-room TV than on a phone over cellular, and
the client already holds the metadata to say so.

## Scope

- A2-S4-T01 Item detail: synopsis, cast, runtime, artwork
- A2-S4-T02 Season and episode list for a series
- A2-S4-T03 Badge what is available: DV, HDR10, Atmos, lossless
- A2-S4-T04 Mark watched or unwatched, favourite

## References

Story map step `A2-S4`

---

# A2-S4-T01 · Item detail: synopsis, cast, runtime, artwork

```yaml
id: A2-S4-T01
type: Story
title: "Item detail: synopsis, cast, runtime, artwork"
parent: A2-S4
labels: []
```

## Context

The screen a user lands on from browse, search, or Continue Watching, and the launch point
for playback and downloads. It has to answer "is this the thing I want" quickly.

## Requirements

1. The screen MUST show title, year, runtime, official rating, community rating, genres,
   synopsis, and backdrop plus poster artwork.
2. Cast and crew MUST be shown with images where available, and selecting a person MUST
   navigate to their titles (A2-S3-T03).
3. A primary action MUST be present and unambiguous — **Play** for an unwatched item,
   **Resume** with position for an in-progress one, with **Start over** available
   alongside Resume.
4. Genres MUST be selectable, navigating to that genre's listing (A2-S3-T04).
5. The screen MUST request only the `Fields` it renders, and MUST tolerate missing
   metadata — an item with no synopsis, no cast or no artwork MUST lay out sensibly rather
   than leaving holes.
6. Download (A4-S1-T01) and watched/favourite (A2-S4-T04) actions MUST be reachable from
   this screen.
7. Layout MUST be appropriate per platform, and on tvOS MUST be fully focus-navigable
   (A2-S1-T05).

## Acceptance Criteria

- [ ] All listed metadata renders for a fully populated item
- [ ] Cast members show images and navigate to their titles
- [ ] An unwatched item shows Play; an in-progress item shows Resume with its position, plus Start over
- [ ] Selecting a genre opens that genre's listing
- [ ] An item with no synopsis, cast or artwork still lays out cleanly
- [ ] Download and watched/favourite actions are present and functional
- [ ] The screen is fully navigable with the Siri Remote on tvOS

## References

Story map `A2-S4-T01`

---

# A2-S4-T02 · Season and episode list for a series

```yaml
id: A2-S4-T02
type: Story
title: "Season and episode list for a series"
parent: A2-S4
labels: []
```

## Context

The series equivalent of item detail: pick a season, see its episodes, see which have been
watched and which are part-way through, and start any of them.

## Requirements

1. A series page MUST list its seasons, and selecting a season MUST list that season's
   episodes in index order.
2. Each episode MUST show its number, title, runtime, thumbnail, and synopsis where
   available.
3. Watched state MUST be visible per episode, and in-progress episodes MUST show their
   progress — including those hidden from Continue Watching by deduping (A2-S2-T03).
4. The series page MUST surface the next-up episode (A2-S2-T02) as its primary action.
5. Specials (season 0) MUST be listed where present, and MUST be ordered after the regular
   seasons rather than first.
6. Episodes MUST be individually playable, downloadable (A4-S1-T01) and markable
   watched/unwatched (A2-S4-T04).
7. Episode lists MUST page like any other library listing (A2-S1-T03) rather than fetching
   a whole series at once.

## Acceptance Criteria

- [ ] Seasons list in order; selecting one lists its episodes in index order
- [ ] Episodes show number, title, runtime, thumbnail and synopsis
- [ ] Watched and partially watched episodes are distinguishable, and progress shows for the latter
- [ ] The series page's primary action is the next-up episode
- [ ] A specials season appears after the numbered seasons
- [ ] An individual episode can be played, downloaded and marked watched from the list
- [ ] A long-running series pages rather than loading every episode at once

## References

Story map `A2-S4-T02`

---

# A2-S4-T03 · Badge what is available: DV, HDR10, Atmos, lossless

```yaml
id: A2-S4-T03
type: Story
title: "Badge what is available: DV, HDR10, Atmos, lossless"
parent: A2-S4
labels: []
```

## Context

For a library of UHD Blu-ray rips, "which version is this" is part of the decision. The
client already holds the `MediaStream` metadata at browse time, so surfacing Dolby Vision,
HDR10, Atmos and lossless audio costs nothing extra.

The same metadata drives engine selection at playback time (A3-S1-T06). Deriving both from
one place keeps the badges honest: what the badge claims and what the player does come from
the same source.

## Requirements

1. Badges MUST be derived from the item's `MediaStreams` metadata, using the same
   derivation the engine selector uses (A3-S1-T06). There MUST be exactly one place that
   interprets stream metadata.
2. Video badges MUST distinguish **Dolby Vision**, **HDR10**, **HDR10+**, **HLG** and
   **SDR**, and MUST show the DV **profile** where it is Dolby Vision, since Profile 5,
   8.1 and 7 behave differently on this platform.
3. Audio badges MUST distinguish **Atmos** (E-AC-3 JOC or TrueHD Atmos), **TrueHD**,
   **DTS-HD MA**, and lossy formats.
4. Badges MUST indicate where an available track is **lossless**, since that is the
   distinction that drives the user's audio setting (A3-S3-T03).
5. Subtitle availability MUST be indicated, distinguishing **PGS bitmap** from **text**
   tracks, because the two take different playback paths (A3-S4-T05, A3-S4-T06).
6. Badges MUST reflect what is *in the file*, not what will be delivered. Where the two
   differ materially, the delta belongs to the watch-party messaging (A5-S3-T01), not here.
7. Missing or unparseable stream metadata MUST render no badge rather than a wrong one.
8. Badges MUST be legible on tvOS from viewing distance and MUST NOT rely on colour alone
   to carry meaning.

## Acceptance Criteria

- [ ] A DV Profile 8.1 title badges as Dolby Vision with its profile shown
- [ ] A DV Profile 5 title badges distinctly from an 8.1 one
- [ ] HDR10, HDR10+, HLG and SDR titles each badge correctly
- [ ] A TrueHD Atmos track badges as both Atmos and lossless
- [ ] An E-AC-3 JOC track badges as Atmos but not as lossless
- [ ] PGS and text subtitle availability are distinguishable
- [ ] Badge derivation and engine selection call the same code, verified by inspection
- [ ] An item with absent stream metadata shows no badges rather than incorrect ones
- [ ] Badges are legible at TV viewing distance and carry meaning without colour

## References

Decisions doc §5b; story map `A2-S4-T03`

---

# A2-S4-T04 · Mark watched or unwatched, favourite

```yaml
id: A2-S4-T04
type: Story
title: "Mark watched or unwatched, favourite"
parent: A2-S4
labels: []
```

## Context

Manual overrides for the state the server tracks automatically. Marking an episode watched
is how a user gets Continue Watching and next-up back on track after watching something
elsewhere.

## Requirements

1. The client MUST be able to mark an item watched (`POST /UserItems/{id}/Played`) and
   unwatched (`DELETE`), and favourite/unfavourite
   (`POST`/`DELETE /UserItems/{id}/Favorites`).
2. State changes MUST apply optimistically in the UI and MUST roll back visibly if the
   request fails.
3. Marking watched MUST clear any resume point for that item, and MUST update Continue
   Watching (A2-S2-T01) and next-up (A2-S2-T02) accordingly.
4. Marking a season or series watched MUST apply to all its episodes.
5. Marking unwatched MUST NOT restore a previous resume position — the item returns to
   unwatched from the start.
6. These actions MUST be available from item detail, from an episode list, and from a
   library grid item without navigating into it.
7. While offline, these actions MUST be queued and replayed on reconnect, on the same path
   as queued progress reports (A4-S4-T02).

## Acceptance Criteria

- [ ] Marking an item watched updates the server, verified from the web dashboard
- [ ] A failing request rolls the UI state back visibly
- [ ] Marking watched clears the resume point and removes the item from Continue Watching
- [ ] Marking a season watched marks every episode in it
- [ ] Marking unwatched leaves the item at zero progress, not at its old position
- [ ] The actions are reachable from detail, episode list and grid
- [ ] Actions taken offline apply on reconnect

## References

Story map `A2-S4-T04`
