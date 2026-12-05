#!/usr/bin/env python3
"""AppQuest task tracker: one task list, one generated page.

Source of truth: docs/appquest/tasks.json. Generated: TASKS.html (repo root) and the
README.md progress section (via scripts/update_progress.py).

    python scripts/tasks.py mine Tayeb                 # what is on me, in order
    python scripts/tasks.py start FE-02                # mark in progress
    python scripts/tasks.py done FE-02 --evidence "sign-in works in mock + live, PR #12"
    python scripts/tasks.py block BE-05 --note "waiting for Applink approval"
    python scripts/tasks.py review QA-02
    python scripts/tasks.py status                     # team summary
    python scripts/tasks.py render                     # regenerate TASKS.html

Every status change regenerates TASKS.html and the README progress section. Commit them with your work.

Commit-message tags also update status, without running anything:
    git commit -m "feat(mobile): sign-in screen [done FE-02]"
Tags: [start ID] [review ID] [block ID] [done ID]. `render` replays them from git history
(newest event wins over an older JSON status).

Standard library only. Exit code 1 on bad input.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "appquest" / "tasks.json"
PAGE = ROOT / "TASKS.html"
PAGE_TEMPLATE = Path(__file__).with_name("task_tracker.html")

STATUSES = ["todo", "in_progress", "blocked", "review", "done"]
LABEL = {"todo": "To do", "in_progress": "In progress", "blocked": "Blocked", "review": "In review", "done": "Done"}
TAG = re.compile(r"\[(start|review|block|done)\s+([A-Z]{2,4}-\d{2})\]", re.IGNORECASE)
TAG_STATUS = {"start": "in_progress", "review": "review", "block": "blocked", "done": "done"}


# ---------------------------------------------------------------------------- data

def load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(data: dict) -> None:
    DATA.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def find(data: dict, task_id: str) -> dict:
    task_id = task_id.upper()
    for task in data["tasks"]:
        if task["id"] == task_id:
            return task
    sys.exit(f"Unknown task id: {task_id}. Run `python scripts/tasks.py status` to list ids.")


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def task_weight(task: dict) -> int:
    return int(task.get("weight", 1))


def weighted_progress(tasks: list[dict]) -> tuple[int, int, int]:
    total = sum(task_weight(task) for task in tasks)
    done = sum(task_weight(task) for task in tasks if task["status"] == "done")
    return done, total, round(100 * done / total) if total else 0


def commit_events() -> list[dict]:
    """Status tags in commit messages on the current branch, oldest first. [] without git."""
    fmt = "%H%x1f%h%x1f%an%x1f%aI%x1f%s%x1f%b%x1e"
    try:
        out = subprocess.run(["git", "log", "--reverse", f"--format={fmt}"], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    events = []
    for record in out.split("\x1e"):
        parts = record.strip("\n").split("\x1f")
        if len(parts) < 6:
            continue
        sha, short, author, when, subject, body = parts
        for verb, task_id in TAG.findall(subject + "\n" + body):
            events.append({"id": task_id.upper(), "status": TAG_STATUS[verb.lower()], "sha": sha,
                           "short": short, "author": author, "at": when, "subject": subject})
    return events


def effective(data: dict) -> dict:
    """tasks.json plus commit tags; for each task the newest event wins."""
    merged = json.loads(json.dumps(data))
    by_id = {t["id"]: t for t in merged["tasks"]}
    repo = merged.get("repo_url", "").rstrip("/")
    for ev in commit_events():
        task = by_id.get(ev["id"])
        if task is None:
            continue
        if _parse_time(ev["at"]) <= _parse_time(task["updated_at"]):
            continue
        task["status"] = ev["status"]
        task["updated_at"] = ev["at"]
        link = f"{repo}/commit/{ev['sha']}" if repo else ""
        note = f"commit {ev['short']} by {ev['author']}: {ev['subject']}"
        entry = f"{note} | {link}" if link else note
        if ev["status"] == "done" and entry not in task["evidence"]:
            task["evidence"].append(entry)
    return merged


# ---------------------------------------------------------------------------- render

def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _evidence(item: str) -> str:
    text, _, link = item.partition(" | ")
    if link.startswith("https://"):
        return f'<li><a href="{_e(link)}" target="_blank" rel="noopener">{_e(text)}</a></li>'
    return f"<li>{_e(item)}</li>"


def render_html(data: dict) -> str:
    tasks = data["tasks"]
    by_id = {t["id"]: t for t in tasks}
    people = data["people"]
    total = len(tasks)
    done = sum(t["status"] == "done" for t in tasks)
    last = max(t["updated_at"] for t in tasks)

    def person_card(p: dict) -> str:
        mine = [t for t in tasks if t["owner"] == p["name"]]
        d = sum(t["status"] == "done" for t in mine)
        _, _, pct = weighted_progress(mine)
        active = [t for t in mine if t["status"] in ("in_progress", "review", "blocked")]
        upcoming = sorted((t for t in mine if t["status"] == "todo"), key=lambda t: t["due"])
        now_line = ", ".join(f'{_e(t["id"])} ({LABEL[t["status"]].lower()})' for t in active) or "nothing started"
        next_line = _e(upcoming[0]["id"] + " — " + upcoming[0]["title"]) if upcoming else "all picked up"
        return f"""
      <button class="person" data-person="{_e(p['name'])}" aria-pressed="false">
        <span class="person-head"><strong>{_e(p['name'])}</strong><span class="muted">{_e(p['role'])}</span></span>
        <span class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct}"><span style="width:{pct}%"></span></span>
        <span class="small">{pct}% weighted · {d} of {len(mine)} tasks done</span>
        <span class="small"><span class="muted">Now:</span> {now_line}</span>
        <span class="small"><span class="muted">Next:</span> {next_line}</span>
      </button>"""

    def deps(t: dict) -> str:
        if not t["depends_on"]:
            return ""
        chips = []
        for dep in t["depends_on"]:
            other = by_id.get(dep)
            state = other["status"] if other else "todo"
            chips.append(f'<a class="dep s-{_e(state)}" href="#{_e(dep)}" title="{_e(LABEL[state])}">{_e(dep)}</a>')
        waiting = [d for d in t["depends_on"] if by_id.get(d, {}).get("status") != "done"]
        hint = f'<span class="waiting">waiting on {", ".join(_e(w) for w in waiting)}</span>' if waiting and t["status"] != "done" else ""
        return f'<div class="row"><span class="muted">Needs</span> {" ".join(chips)} {hint}</div>'

    def card(t: dict) -> str:
        ev = "".join(_evidence(x) for x in t["evidence"])
        evidence = f'<details><summary>Evidence ({len(t["evidence"])})</summary><ul>{ev}</ul></details>' if t["evidence"] else ""
        notes = f'<p class="note">{_e(t["notes"])}</p>' if t["notes"] else ""
        haystack = " ".join([t["id"], t["title"], t["owner"], t["done_when"], t["notes"]]).lower()
        details = ''.join(f'        {line}\n' for line in (deps(t), notes, evidence) if line)
        return f"""
      <article class="task" id="{_e(t['id'])}" data-owner="{_e(t['owner'])}" data-status="{_e(t['status'])}" data-due="{_e(t['due'])}" data-text="{_e(haystack)}">
        <header>
          <span class="id">{_e(t['id'])}</span>
          <span class="pill s-{_e(t['status'])}">{_e(LABEL[t['status']])}</span>
          <span class="due" data-due="{_e(t['due'])}">due {_e(t['due'])}</span>
        </header>
        <h3>{_e(t['title'])}</h3>
        <p><span class="muted">Done when:</span> {_e(t['done_when'])}</p>
        <div class="row"><span class="muted">Owner</span> {_e(t['owner'])} <span class="muted">· {_e(t.get('priority', ''))} · weight {_e(t.get('weight', 1))}</span></div>
{details}      </article>"""

    sections = []
    for p in people:
        mine = sorted((t for t in tasks if t["owner"] == p["name"]), key=lambda t: (t["status"] == "done", t["due"], t["id"]))
        sections.append(f'<section class="group" data-group="{_e(p["name"])}"><h2>{_e(p["role"])} · {_e(p["name"])}</h2>{"".join(card(t) for t in mine)}</section>')

    deadlines = "".join(f'<li data-date="{_e(d["date"])}"><span class="date">{_e(d["date"])}</span> {_e(d["label"])}</li>' for d in data["deadlines"])
    status_chips = "".join(f'<button class="chip" data-status="{s}" aria-pressed="false">{LABEL[s]}</button>' for s in STATUSES)
    pct_all = round(100 * done / total) if total else 0
    submission = next((d["date"] for d in data["deadlines"] if "Submission" in d["label"]), "")

    return Template(PAGE_TEMPLATE.read_text(encoding="utf-8")).substitute(
        project=_e(data["project"]),
        done=done,
        total=total,
        pct_all=pct_all,
        submission=_e(submission),
        deadlines=deadlines,
        people="".join(person_card(p) for p in people),
        status_chips=status_chips,
        sections="".join(sections),
        last=_e(last),
    )


def render() -> None:
    import update_progress

    data = effective(load())
    PAGE.write_text(render_html(data), encoding="utf-8", newline="\n")
    update_progress.write(data)


# ---------------------------------------------------------------------------- commands

def set_status(task_id: str, status: str, evidence: str | None, note: str | None) -> None:
    data = load()
    task = find(data, task_id)
    if status == "done" and not evidence and not task["evidence"]:
        sys.exit(f"{task['id']}: add --evidence saying what proves it is done ({task['done_when']}).")
    if status == "blocked" and not note:
        sys.exit(f"{task['id']}: add --note saying what it is blocked on.")
    task["status"] = status
    task["updated_at"] = now()
    if evidence:
        task["evidence"].append(evidence)
    if note:
        task["notes"] = note
    save(data)
    render()
    print(f"{task['id']} → {LABEL[status]}. Updated docs/appquest/tasks.json, TASKS.html and README.md; commit all three.")


def cmd_mine(name: str) -> None:
    data = effective(load())
    by_id = {t["id"]: t for t in data["tasks"]}
    mine = [t for t in data["tasks"] if t["owner"].lower() == name.lower()]
    if not mine:
        sys.exit(f"No tasks for {name}. Owners: {', '.join(p['name'] for p in data['people'])}")
    for t in sorted(mine, key=lambda t: (t["status"] == "done", t["due"], t["id"])):
        waiting = [d for d in t["depends_on"] if by_id.get(d, {}).get("status") != "done"]
        extra = f"  (waiting on {', '.join(waiting)})" if waiting and t["status"] != "done" else ""
        print(f"{t['id']:6} {LABEL[t['status']]:12} due {t['due']}  {t['title']}{extra}")
        if t["status"] != "done":
            print(f"{'':6} done when: {t['done_when']}")


def cmd_status() -> None:
    data = effective(load())
    tasks = data["tasks"]
    print(f"{sum(t['status'] == 'done' for t in tasks)}/{len(tasks)} done")
    for p in data["people"]:
        mine = [t for t in tasks if t["owner"] == p["name"]]
        counts = {s: sum(t["status"] == s for t in mine) for s in STATUSES}
        summary = ", ".join(f"{LABEL[s].lower()} {n}" for s, n in counts.items() if n)
        _, _, pct = weighted_progress(mine)
        print(f"  {p['name']:9} {p['role']:26} {pct:3}%  {summary}")


def cmd_check() -> None:
    data = effective(load())
    expected = render_html(data)
    actual = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    if actual != expected:
        sys.exit("TASKS.html is out of date. Run: python scripts/tasks.py render")
    import update_progress
    if not update_progress.is_current(data):
        sys.exit("README.md progress section is out of date. Run: python scripts/tasks.py render")
    print("TASKS.html and the README.md progress section are up to date.")


def main(argv: list[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="AppQuest task tracker")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("render", help="regenerate TASKS.html")
    sub.add_parser("status", help="team summary")
    sub.add_parser("check", help="exit 1 if TASKS.html is stale")
    p = sub.add_parser("mine", help="list one person's tasks")
    p.add_argument("name")
    for verb in ("start", "review", "block", "done", "reopen"):
        p = sub.add_parser(verb, help=f"mark a task {verb}")
        p.add_argument("id")
        p.add_argument("--evidence")
        p.add_argument("--note")
    args = parser.parse_args(argv)

    if args.cmd == "render":
        render()
        print("Wrote TASKS.html")
    elif args.cmd == "status":
        cmd_status()
    elif args.cmd == "check":
        cmd_check()
    elif args.cmd == "mine":
        cmd_mine(args.name)
    else:
        status = {"start": "in_progress", "review": "review", "block": "blocked", "done": "done", "reopen": "todo"}[args.cmd]
        set_status(args.id, status, args.evidence, args.note)


if __name__ == "__main__":
    main()
