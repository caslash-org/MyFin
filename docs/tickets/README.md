# Ticket drafts

Generated from `docs/story-map.yaml` (v1 slice only) and
`docs/jellyfin-apple-client-decisions.md`. These files are the drafting surface;
`scripts/create-issues.sh` reads them and creates the GitHub issues on
`caslash-org/MyFin` and org project #1.

## Format

Every ticket is one `# ` heading, followed by a fenced `yaml` metadata block,
followed by the issue body. Body sections use `## `. The parser splits on
top-level `# ` headings, so nothing else in a file may start a line with `# `.

```
# A1-S1-T01 · Enter a server URL by hand

```yaml
id: A1-S1-T01
type: Story
title: Enter a server URL by hand
parent: A1-S1
labels: []
```

## Context
...
```

`type` is one of `Epic`, `Feature`, `Story`, `Spike`. `parent` is the map ID of the
containing ticket, or `null` for an Epic. `blocked_by` and `related` hold map IDs;
the create script resolves them to issue numbers in a second pass.

## Conventions

- Constraints carried in the story map's `note:` fields are resolved architecture
  decisions, not preferences. They appear as MUST requirements.
- `ac_hints:` from the map appear as acceptance criteria, per the decisions doc.
- Decisions the map explicitly left to the AC are made here and marked
  **Decision made while drafting** so they are easy to find and argue with.
