# IntSchool+ teacher workbench

A local, bilingual teacher workbench built from your own **IntSchool** and **Radar** exports. It is a single-file HTML/CSS/JS interface plus a small Python server; no framework, database, or build step.

![IntSchool+ icon](icon-180.png)

## What it gives a teacher

- Today / next teaching day timetable, including weekend and holiday carry-forward.
- Next five teaching days with previous/next navigation anchored to the week card.
- Attendance roster with per-student status; after class starts, opening attendance marks unmarked students present and saves immediately.
- Checkbox selection in the attendance roster and a **Student Log** action for the selected students.
- Five class-mean cards and an inline task-average chart with Scroll.
- Grade-distribution popup showing every student in a band, without internal scrolling.
- Risk & celebration triage with evidence, next steps, and class filtering.
- Scope & Sequence topic/objective of the day, plus 5E and lab templates.
- Bilingual English/Chinese UI, adjustable font scale.

## Install from DSH

```bash
dsh plugin --profile desktop add github:Tiger20240331/Intschool#path:/teacher-workbench-skill
```

Restart DSH after installing. The skill **IntSchool+ teacher workbench** appears in the skill catalog.

## Run the kit

```bash
cd "$(dsh plugin path intschool-teacher-workbench-skill 2>/dev/null || true)/kit"
python3 -m pip install openpyxl
cp workbench-config.example.json workbench-config.json
# edit workbench-config.json
./start_real.sh
# open http://127.0.0.1:8768/
```

Or use the path printed by the installed skill, or clone this repository and use `teacher-workbench-skill/kit`.

`setup.py` can fill the common paths:

```bash
python3 setup.py --docs /path/to/docs --workbuddy /path/to/Workbuddy \
  --radar /path/to/Radar_Kit --work /path/to/work \
  --ics /path/to/classes.ics --token /path/to/token.txt
```

Then set `courses`, `courseIds`, `special`, and `scopeFiles` in `workbench-config.json`.

## Architecture

- `kit/real_server.py` injects the teacher's data as `window.__REAL__` before the page boots.
- `kit/v16_live.html` contains the design and all client behaviour inline.
- The server exposes `/api/dashboard`, `/api/attendance`, `/api/messages`, and `/radar`.
- Rosters come from IntSchool `/course/students` when a token is available; otherwise Radar `phase2.json`.
- Attendance is stored in local JSON; it is **not** written back to IntSchool.

## Privacy

This repository ships **anonymised placeholders**, not student data. Do not commit tokens, `workbench-config.json`, attendance exports, parent emails, or Student Log data. The server binds to `127.0.0.1` only.

## Status

Version **0.1.0**, first public skill package. The workbench is a local teaching aid, not an official school record. See the skill body for the detailed data contract and verification steps.

MIT licensed.
