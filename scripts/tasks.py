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

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "appquest" / "tasks.json"
PAGE = ROOT / "TASKS.html"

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
        total_w = sum(t.get("weight", 1) for t in mine)
        done_w = sum(t.get("weight", 1) for t in mine if t["status"] == "done")
        pct = round(100 * done_w / total_w) if total_w else 0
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

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OrderFit Task Tracker</title>
<!-- GENERATED by scripts/tasks.py from docs/appquest/tasks.json. Do not edit by hand. -->
<style>
:root {{
  --bg:#f6f7f9; --panel:#ffffff; --text:#14171c; --muted:#5d6470; --line:#e2e5ea; --accent:#1f6feb;
  --todo:#6b7280; --progress:#1f6feb; --blocked:#c62828; --review:#9a6700; --done:#1a7f37; --late:#c62828;
  color-scheme: light;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --bg:#0e1116; --panel:#161b22; --text:#e6edf3; --muted:#9aa4b2; --line:#2a313c; --accent:#58a6ff;
    --todo:#9aa4b2; --progress:#58a6ff; --blocked:#ff6b6b; --review:#d4a72c; --done:#3fb950; --late:#ff6b6b;
    color-scheme: dark;
  }}
}}
:root[data-theme="dark"] {{
  --bg:#0e1116; --panel:#161b22; --text:#e6edf3; --muted:#9aa4b2; --line:#2a313c; --accent:#58a6ff;
  --todo:#9aa4b2; --progress:#58a6ff; --blocked:#ff6b6b; --review:#d4a72c; --done:#3fb950; --late:#ff6b6b;
  color-scheme: dark;
}}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }}
main {{ max-width:1100px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ font-size:26px; margin:0 0 4px; }}
h2 {{ font-size:18px; margin:28px 0 10px; }}
h3 {{ font-size:16px; margin:6px 0; }}
p {{ margin:4px 0; }}
a {{ color:var(--accent); }}
.muted {{ color:var(--muted); }}
.small {{ font-size:13px; display:block; }}
.top {{ display:grid; gap:16px; grid-template-columns:2fr 1fr; align-items:start; }}
.panel {{ background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:16px; }}
.big {{ font-size:34px; font-weight:700; line-height:1.1; }}
.bar {{ display:block; height:8px; background:var(--line); border-radius:99px; overflow:hidden; margin:8px 0 4px; }}
.bar > span {{ display:block; height:100%; background:var(--done); border-radius:99px; }}
ul.deadlines {{ list-style:none; padding:0; margin:8px 0 0; }}
ul.deadlines li {{ padding:4px 0; border-top:1px solid var(--line); font-size:14px; }}
ul.deadlines li.past {{ color:var(--muted); text-decoration:line-through; }}
.date {{ font-variant-numeric:tabular-nums; font-weight:600; margin-right:6px; }}
.people {{ display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); margin-top:16px; }}
.person {{ text-align:left; font:inherit; color:inherit; background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:14px; cursor:pointer; display:flex; flex-direction:column; gap:2px; }}
.person[aria-pressed="true"] {{ border-color:var(--accent); box-shadow:0 0 0 2px color-mix(in srgb, var(--accent) 30%, transparent); }}
.person-head {{ display:flex; justify-content:space-between; gap:8px; }}
.filters {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:20px 0 4px; }}
.chip {{ font:inherit; font-size:13px; color:inherit; background:var(--panel); border:1px solid var(--line); border-radius:99px; padding:4px 12px; cursor:pointer; }}
.chip[aria-pressed="true"] {{ background:var(--accent); border-color:var(--accent); color:#fff; }}
input[type=search] {{ font:inherit; flex:1 1 200px; min-width:0; padding:6px 12px; border-radius:99px; border:1px solid var(--line); background:var(--panel); color:var(--text); }}
.task {{ background:var(--panel); border:1px solid var(--line); border-left:4px solid var(--todo); border-radius:12px; padding:12px 14px; margin:10px 0; }}
.task[data-status="in_progress"] {{ border-left-color:var(--progress); }}
.task[data-status="blocked"] {{ border-left-color:var(--blocked); }}
.task[data-status="review"] {{ border-left-color:var(--review); }}
.task[data-status="done"] {{ border-left-color:var(--done); opacity:.8; }}
.task header {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; }}
.id {{ font-family:ui-monospace,Consolas,monospace; font-weight:700; }}
.pill {{ font-size:12px; font-weight:600; padding:1px 10px; border-radius:99px; color:#fff; background:var(--todo); }}
.pill.s-in_progress {{ background:var(--progress); }} .pill.s-blocked {{ background:var(--blocked); }}
.pill.s-review {{ background:var(--review); }} .pill.s-done {{ background:var(--done); }}
.due {{ font-size:13px; color:var(--muted); margin-left:auto; font-variant-numeric:tabular-nums; }}
.due.late {{ color:var(--late); font-weight:700; }}
.row {{ font-size:13px; margin-top:4px; display:flex; flex-wrap:wrap; gap:6px; align-items:center; }}
.dep {{ font-family:ui-monospace,Consolas,monospace; font-size:12px; padding:0 8px; border-radius:6px; border:1px solid var(--line); text-decoration:none; color:var(--text); }}
.dep.s-done {{ border-color:var(--done); color:var(--done); }}
.waiting {{ color:var(--review); font-size:12px; }}
.note {{ font-size:13px; color:var(--muted); font-style:italic; }}
details {{ font-size:13px; margin-top:6px; }}
details ul {{ margin:4px 0; padding-left:18px; overflow-wrap:anywhere; }}
.howto code {{ font-family:ui-monospace,Consolas,monospace; font-size:13px; background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:1px 6px; overflow-wrap:anywhere; }}
.howto pre {{ background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:10px; overflow-x:auto; font-size:13px; }}
.hidden {{ display:none !important; }}
footer {{ margin-top:32px; font-size:12px; color:var(--muted); }}
@media (max-width: 720px) {{ .top {{ grid-template-columns:1fr; }} .due {{ margin-left:0; }} }}
</style>
</head>
<body>
<main>
  <h1>{_e(data['project'])}</h1>
  <p class="muted">Tap a person to see only their tasks. Status comes from <code>docs/appquest/tasks.json</code> and <code>[done ID]</code> tags in commit messages.</p>

  <div class="top">
    <div class="panel">
      <div class="big">{done} / {total}</div>
      <div class="muted">tasks done ({pct_all}%)</div>
      <span class="bar"><span style="width:{pct_all}%"></span></span>
      <div class="small" id="countdown" data-date="{_e(submission)}"></div>
    </div>
    <div class="panel">
      <strong>Key dates</strong>
      <ul class="deadlines">{deadlines}</ul>
    </div>
  </div>

  <div class="people">{"".join(person_card(p) for p in people)}</div>

  <div class="filters">
    {status_chips}
    <button class="chip" data-late="1" aria-pressed="false">Overdue</button>
    <input type="search" id="q" placeholder="Search tasks" aria-label="Search tasks">
  </div>

  {"".join(sections)}

  <section class="panel howto" style="margin-top:32px">
    <h2 style="margin-top:0">How to update your tasks</h2>
    <p>Run from the repo root. Each command updates <code>tasks.json</code> and regenerates this page. Commit both with your work.</p>
<pre>python scripts/tasks.py mine YourName
python scripts/tasks.py start FE-02
python scripts/tasks.py done FE-02 --evidence "what proves it: test, screenshot, PR link"
python scripts/tasks.py block BE-05 --note "why"</pre>
    <p>Or tag a commit: <code>git commit -m "feat(mobile): sign-in screen [done FE-02]"</code>. Tags: <code>[start ID]</code> <code>[review ID]</code> <code>[block ID]</code> <code>[done ID]</code>.</p>
    <p>Mark a task done only when its "Done when" is true and you can point to evidence.</p>
  </section>

  <footer>Generated by scripts/tasks.py. Last status change: {_e(last)}.</footer>
</main>
<script>
(() => {{
  const today = new Date(); today.setHours(0,0,0,0);
  const day = s => {{ const [y,m,d] = s.split('-').map(Number); return new Date(y, m-1, d); }};
  document.querySelectorAll('.task').forEach(t => {{
    if (t.dataset.status !== 'done' && day(t.dataset.due) < today) {{
      t.dataset.late = '1'; const d = t.querySelector('.due'); d.classList.add('late'); d.textContent = 'overdue · ' + t.dataset.due;
    }}
  }});
  document.querySelectorAll('ul.deadlines li').forEach(li => {{ if (day(li.dataset.date) < today) li.classList.add('past'); }});
  const cd = document.getElementById('countdown');
  if (cd.dataset.date) {{
    const days = Math.round((day(cd.dataset.date) - today) / 864e5);
    cd.textContent = days > 0 ? days + ' days to submission (' + cd.dataset.date + ')' : days === 0 ? 'Submission is today' : 'Submission deadline passed';
  }}
  const state = {{ person: null, statuses: new Set(), late: false, q: '' }};
  const apply = () => {{
    document.querySelectorAll('.task').forEach(t => {{
      const show = (!state.person || t.dataset.owner === state.person)
        && (!state.statuses.size || state.statuses.has(t.dataset.status))
        && (!state.late || t.dataset.late === '1')
        && (!state.q || t.dataset.text.includes(state.q));
      t.classList.toggle('hidden', !show);
    }});
    document.querySelectorAll('.group').forEach(g => g.classList.toggle('hidden', !g.querySelector('.task:not(.hidden)')));
  }};
  document.querySelectorAll('.person').forEach(b => b.addEventListener('click', () => {{
    const on = state.person !== b.dataset.person; state.person = on ? b.dataset.person : null;
    document.querySelectorAll('.person').forEach(x => x.setAttribute('aria-pressed', String(x === b && on)));
    try {{ localStorage.setItem('tracker.person', state.person || ''); }} catch (e) {{}}
    apply();
  }}));
  document.querySelectorAll('.chip[data-status]').forEach(b => b.addEventListener('click', () => {{
    const s = b.dataset.status; state.statuses.has(s) ? state.statuses.delete(s) : state.statuses.add(s);
    b.setAttribute('aria-pressed', String(state.statuses.has(s))); apply();
  }}));
  document.querySelector('.chip[data-late]').addEventListener('click', e => {{
    state.late = !state.late; e.currentTarget.setAttribute('aria-pressed', String(state.late)); apply();
  }});
  document.getElementById('q').addEventListener('input', e => {{ state.q = e.target.value.trim().toLowerCase(); apply(); }});
  try {{
    const saved = localStorage.getItem('tracker.person');
    const btn = saved && document.querySelector('.person[data-person="' + CSS.escape(saved) + '"]');
    if (btn) btn.click();
  }} catch (e) {{}}
}})();
</script>
</body>
</html>
"""


def render() -> None:
    PAGE.write_text(render_html(effective(load())), encoding="utf-8", newline="\n")
    import update_progress
    update_progress.write()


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
        total_w = sum(t.get("weight", 1) for t in mine)
        done_w = sum(t.get("weight", 1) for t in mine if t["status"] == "done")
        pct = round(100 * done_w / total_w) if total_w else 0
        print(f"  {p['name']:9} {p['role']:26} {pct:3}%  {summary}")


def cmd_check() -> None:
    expected = render_html(effective(load()))
    actual = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    if actual != expected:
        sys.exit("TASKS.html is out of date. Run: python scripts/tasks.py render")
    import update_progress
    if not update_progress.is_current():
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
