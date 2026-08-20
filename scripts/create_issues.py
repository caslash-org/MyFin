#!/usr/bin/env python3
"""Create GitHub issues on caslash-org/MyFin from the ticket drafts in docs/tickets/.

Reads the Epic/Feature/Story drafts, creates one issue each, sets the GitHub issue
type, parents them into the Epic -> Feature -> Story hierarchy via the sub-issues
API, and adds every issue to org project #1 with Activity / Slice / Status set.

Idempotent: the map-id -> issue-number lookup is persisted to
docs/tickets/issue-map.json after every create, so a re-run skips what already
exists. Delete an entry from that file to have it recreated.

Usage:
    python3 scripts/create_issues.py            # dry run, prints the plan
    python3 scripts/create_issues.py --apply    # actually creates things
    python3 scripts/create_issues.py --apply --only A1   # one activity at a time
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys

REPO = "caslash-org/MyFin"
OWNER = "caslash-org"
PROJECT_NUMBER = 1
TICKET_DIR = "docs/tickets"
MAP_PATH = os.path.join(TICKET_DIR, "issue-map.json")

LABELS = [
    ("platform:tvos", "5319e7", "Applies to tvOS only"),
    ("platform:ios", "5319e7", "Applies to iOS only"),
    ("platform:ipados", "5319e7", "Applies to iPadOS only"),
    ("risk:high", "b60205", "Silent-failure or scope risk called out in the decisions doc"),
    ("blocked", "d93f0b", "Blocked by another issue"),
    ("needs-server", "0e8a16", "Needs the Jellyfin 12.0 server, or real media, to verify"),
    ("spike", "fbca04", "Time-boxed investigation; produces a decision, not shipped code"),
]

ACTIVITY_OPTION = {
    "A1": "1. Get connected",
    "A2": "2. Find something to watch",
    "A3": "3. Watch it",
    "A4": "4. Watch it offline",
    "A5": "5. Watch it with someone else",
}

TYPE_ORDER = ["Epic", "Feature", "Story", "Spike"]


def run(args, **kw):
    r = subprocess.run(args, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(args)}\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def gql(query, **variables):
    args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for k, v in variables.items():
        args += ["-F", f"{k}={v}"]
    return json.loads(run(args))


# ---------------------------------------------------------------- parsing

def parse_tickets():
    tickets = {}
    order = []
    for path in sorted(glob.glob(os.path.join(TICKET_DIR, "A*.md"))):
        text = open(path).read()
        for chunk in re.split(r"(?m)^# ", text)[1:]:
            m = re.search(r"```yaml\n(.*?)```", chunk, re.S)
            if not m:
                raise SystemExit(f"ticket without a yaml meta block in {path}")
            meta = _parse_meta(m.group(1))
            body = chunk[m.end():].strip()
            meta["body"] = re.sub(r"\n---\s*$", "", body).strip()
            meta["file"] = path
            if meta["id"] in tickets:
                raise SystemExit(f"duplicate ticket id {meta['id']}")
            tickets[meta["id"]] = meta
            order.append(meta["id"])
    return tickets, order


def _parse_meta(block):
    """Minimal YAML subset: scalars, quoted strings, null, and flat [a, b] lists."""
    meta = {}
    for line in block.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, raw = line.partition(":")
        key, raw = key.strip(), raw.strip()
        if raw.startswith("[") and raw.endswith("]"):
            inner = raw[1:-1].strip()
            meta[key] = [x.strip() for x in inner.split(",") if x.strip()] if inner else []
        elif raw in ("null", "~", ""):
            meta[key] = None
        else:
            meta[key] = raw.strip('"').strip("'")
    return meta


def render_body(meta, numbers):
    """Body plus a resolved cross-reference block. Placeholders become real numbers."""
    parts = [meta["body"]]
    refs = []
    for label, key in (("Blocked by", "blocked_by"), ("Blocks", "blocks"), ("Related to", "related")):
        ids = meta.get(key) or []
        resolved = [f"#{numbers[i]}" for i in ids if i in numbers]
        unresolved = [i for i in ids if i not in numbers]
        if resolved or unresolved:
            refs.append(f"**{label}:** " + ", ".join(resolved + unresolved))
    # Children are linked natively via the sub-issues API, so no checklist here.
    if refs:
        parts.append("---\n\n" + "\n\n".join(refs))
    parts.append(f"<sub>Story map ID `{meta['id']}` — generated from `{meta['file']}`</sub>")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- github

def ensure_labels(apply):
    existing = {l["name"] for l in json.loads(
        run(["gh", "label", "list", "-R", REPO, "--limit", "200", "--json", "name"]))}
    for name, color, desc in LABELS:
        if name in existing:
            continue
        print(f"  label: create {name}")
        if apply:
            run(["gh", "label", "create", name, "-R", REPO, "--color", color, "--description", desc])


def issue_type_ids():
    data = json.loads(run(["gh", "api", f"orgs/{OWNER}/issue-types"]))
    return {t["name"]: t["node_id"] for t in data if t["is_enabled"]}


def project_fields():
    q = """query($login:String!,$number:Int!){
      organization(login:$login){ projectV2(number:$number){ id
        fields(first:50){ nodes{
          ... on ProjectV2SingleSelectField { id name options{ id name } } } } } } }"""
    p = gql(q, login=OWNER, number=PROJECT_NUMBER)["data"]["organization"]["projectV2"]
    fields = {f["name"]: f for f in p["fields"]["nodes"] if f}
    return p["id"], fields


def create_issue(meta, apply):
    if not apply:
        return None
    args = ["gh", "issue", "create", "-R", REPO, "--title",
            f"{meta['id']} · {meta['title']}", "--body", "(pending)"]
    for label in meta.get("labels") or []:
        args += ["--label", label]
    url = run(args)
    return int(url.rstrip("/").rsplit("/", 1)[-1])


def issue_node_and_db_id(number):
    d = json.loads(run(["gh", "api", f"repos/{REPO}/issues/{number}"]))
    return d["node_id"], d["id"]


def set_issue_type(node_id, type_id):
    q = """mutation($issueId:ID!,$typeId:ID!){
      updateIssue(input:{id:$issueId, issueTypeId:$typeId}){ issue{ number } } }"""
    gql(q, issueId=node_id, typeId=type_id)


def add_sub_issue(parent_number, child_db_id):
    run(["gh", "api", f"repos/{REPO}/issues/{parent_number}/sub_issues",
         "-F", f"sub_issue_id={child_db_id}"])


def add_to_project(project_id, node_id):
    q = """mutation($p:ID!,$c:ID!){
      addProjectV2ItemById(input:{projectId:$p, contentId:$c}){ item{ id } } }"""
    return gql(q, p=project_id, c=node_id)["data"]["addProjectV2ItemById"]["item"]["id"]


def set_single_select(project_id, item_id, field, option_name):
    option = next((o for o in field["options"] if o["name"] == option_name), None)
    if option is None:
        raise SystemExit(f"no option {option_name!r} on field {field['name']!r}")
    q = """mutation($p:ID!,$i:ID!,$f:ID!,$v:String!){
      updateProjectV2ItemFieldValue(input:{projectId:$p,itemId:$i,fieldId:$f,
        value:{singleSelectOptionId:$v}}){ projectV2Item{ id } } }"""
    gql(q, p=project_id, i=item_id, f=field["id"], v=option["id"])


def patch_body(number, body):
    run(["gh", "issue", "edit", str(number), "-R", REPO, "--body", body])


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="actually create things")
    ap.add_argument("--only", help="restrict to one activity, e.g. A3")
    args = ap.parse_args()
    apply = args.apply

    global TICKETS
    TICKETS, order = parse_tickets()
    if args.only:
        order = [i for i in order if i.split("-")[0] == args.only]
    selected = [TICKETS[i] for i in order]

    numbers = json.load(open(MAP_PATH)) if os.path.exists(MAP_PATH) else {}

    print(f"{'APPLY' if apply else 'DRY RUN'}: {len(selected)} tickets "
          f"({sum(1 for t in selected if t['type']=='Epic')} epics, "
          f"{sum(1 for t in selected if t['type']=='Feature')} features, "
          f"{sum(1 for t in selected if t['type'] in ('Story','Spike'))} stories)")
    print(f"  {sum(1 for t in selected if t['id'] in numbers)} already created")

    ensure_labels(apply)

    type_ids = issue_type_ids() if apply else {}
    project_id, fields = project_fields() if apply else (None, {})

    # Pass 1 - create every issue, parents before children.
    for level in TYPE_ORDER:
        for meta in [t for t in selected if t["type"] == level]:
            if meta["id"] in numbers:
                continue
            print(f"  create {meta['type']:<7} {meta['id']} · {meta['title']}")
            n = create_issue(meta, apply)
            if apply:
                numbers[meta["id"]] = n
                json.dump(numbers, open(MAP_PATH, "w"), indent=2, sort_keys=True)
                node_id, db_id = issue_node_and_db_id(n)
                set_issue_type(node_id, type_ids[meta["type"]])
                parent = meta.get("parent")
                if parent and parent in numbers:
                    add_sub_issue(numbers[parent], db_id)
                item_id = add_to_project(project_id, node_id)
                set_single_select(project_id, item_id, fields["Activity"],
                                  ACTIVITY_OPTION[meta["id"].split("-")[0]])
                set_single_select(project_id, item_id, fields["Slice"], "v1")
                set_single_select(project_id, item_id, fields["Status"], "To Do")

    # Pass 2 - bodies, now that every cross-referenced number exists.
    for meta in selected:
        if meta["id"] not in numbers:
            continue
        body = render_body(meta, numbers)
        print(f"  body   {meta['id']} -> #{numbers[meta['id']]}")
        if apply:
            patch_body(numbers[meta["id"]], body)

    if not apply:
        print("\nnothing was created. re-run with --apply")


if __name__ == "__main__":
    sys.exit(main())
