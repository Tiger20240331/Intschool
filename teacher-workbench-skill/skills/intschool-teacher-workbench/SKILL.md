---
name: intschool-teacher-workbench
description: Build, run, and customize a local IntSchool+ teacher workbench from a teacher's own IntSchool and Radar exports. The kit serves a bilingual timetable, class rosters, attendance, gradebook analytics, risk/celebration triage, five-day navigation, and Student Log selection.
whenToUse: Use when a teacher wants to set up, adapt, or extend the IntSchool+ teacher workbench (timetable + attendance + class analytics + risk/celebration + Student Log), or needs help connecting their own IntSchool/Radar/Workbuddy data to it.
---

# IntSchool+ teacher workbench

This skill ships a complete local workbench, not a mockup. It is a small Python server plus a static HTML/CSS/JS app. The server injects the teacher's own data as `window.__REAL__`; the page never pretends that demo rows are live.

The packaged kit is at:

`{{KIT_DIR}}`

Start by reading `{{KIT_DIR}}/README.md`, then copy the kit to a normal working folder before editing. Do not edit files inside the installed DSH plugin directory; updates replace that directory.

## What is included

| File | Purpose |
|---|---|
| `kit/v16_live.html` | The IntSchool+ workbench UI. CSS and JS are inline so it can be changed without a build step. |
| `kit/real_server.py` | Python 3 server: serves the UI, injects data, exposes `/api/dashboard`, `/api/attendance`, `/api/messages`, and `/radar`. |
| `kit/workbench-config.example.json` | The only file most colleagues need to edit. |
| `kit/setup.py` | Writes a config from paths you pass. |
| `kit/start_real.sh` | Starts the server on `127.0.0.1:8768`. |
| `kit/REAL_DATA.md` | Data-source and feature notes to adapt. |
| `kit/messages.json` | Optional WeCom-only local snapshot; empty by default. |

The HTML uses no framework and no build. It is intentionally a single file so a teacher or colleague can edit a label, colour, layout, or interaction directly.

## Quick start

1. Copy `{{KIT_DIR}}` to a folder the teacher can edit, for example `~/Teaching/workbench`.
2. Create the config:

```bash
cd ~/Teaching/workbench
python3 setup.py \
  --docs "/path/to/teaching-documents" \
  --workbuddy "/path/to/Workbuddy" \
  --radar "/path/to/Radar_Kit" \
  --work "/path/to/work" \
  --ics "/path/to/Workbuddy/Teacher_2026-2027_Classes.ics" \
  --token "/path/to/Radar_Kit/token.txt"
```

Or copy `workbench-config.example.json` to `workbench-config.json` and edit it. The setup command only fills the common roots; you still set `courses`, `courseIds`, `special`, and `scopeFiles` to match the teacher's timetable and IntSchool account.

3. Install Python dependencies:

```bash
python3 -m pip install openpyxl
```

4. Start:

```bash
./start_real.sh
# open http://127.0.0.1:8768/
```

If the server stops, `./start_real.sh` is the only command needed to bring it back. Keep that terminal open.

## Data contract

The server reads the teacher's existing exports; it does not change IntSchool.

| Feature | Source |
|---|---|
| Timetable | An `.ics` export from the teacher's calendar. Course names in `CFG["courses"]` must match the ICS `SUMMARY` values. |
| Rosters | IntSchool `/course/students` using `intschoolToken`; falls back to the Radar `phase2.json` course membership. |
| Class means | Radar `class_means.json` (`means` per window). |
| Tasks, weights, colours, student task marks | Radar `phase2.json` (`students`, `sections`, `taskTypes`, `courseWeights`). |
| Risk / celebration rail | Workbuddy `brief/latest.json`, `reports/early_warning.json`, filtered to the live roster. |
| Student Log entries | Workbuddy `reports/student_log_entries.csv`. |
| Scope & Sequence topic/objective | Course `.xlsx` files listed in `scopeFiles`. |
| Attendance | Server-owned JSON under `attendanceDir`; it is **not** written back to IntSchool. |
| Messages | WeCom snapshot only; empty by default. Outlook and Teams are deliberately not part of this package. |

The single most important configuration rule: `courses` maps an ICS `SUMMARY` to `[class id, short name, course folder]`. For example:

```json
"courses": {
  "G7 Biology CPA": ["g7", "G7 Biology", "G7 Biology_CPA"]
}
```

Use stable short ids (`g6`, `g7`, `g8`, `g9a`, `g9b`). They are referenced by the HTML's colours, 5E templates, and attendance records. If a teacher has different classes, add new ids and update the `COLORS` / `BY` expectations in `v16_live.html` if the UI needs class-specific styling.

`courseIds` maps the same course name to the IntSchool `courseId` used by `/course/students`. If the token is absent, the server still starts but rosters come from `phase2.json`.

## What the page does

- **Today / next teaching day**: if today is a weekend or holiday with no timetable events, the next teaching day is shown and labelled as such. Attendance for that day is saved under the teaching date.
- **Next 5 teaching days**: previous/next arrows page by five teaching days and stay anchored to the week card.
- **Attendance**: selecting a lesson opens a roster with per-student status. Once the lesson has started, opening attendance marks unmarked students present and saves immediately. Each row has a checkbox; `Student Log` uses the selected students. Teacher changes are saved per click.
- **Class analytics**: five mean cards, one inline task bar chart, a compact per-band student popup, and a This week block.
- **Risk & celebration**: hover a row for evidence and next steps; select students for email/Student Log.

## Customizing

- **Labels, colours, spacing**: edit the CSS at the top of `v16_live.html`. The `A+` control uses the `--fs` variable.
- **Demo content**: the packaged HTML has anonymised placeholders (`Student 01`, `Teacher`). Keep real names out of the HTML; live names come from the server.
- **Class list**: add entries to `courses` and `courseIds`, then restart the server.
- **5E/lab templates**: edit `PREP` and `PREP_EN` in `v16_live.html`. The page labels these as course-plan templates; the real Scope & Sequence supplies topic/objective.
- **Server data**: edit `real_server.py` or add a small adapter that writes the same JSON shape. The page only needs `window.__REAL__` with `today`, `week`, `classes`, `tasks`, `rosters`, `risks`, `celebrations`, `attendance`, and optional `messages`.
- **Messages**: deliberately WeCom-only and optional. Keep `messages.json` empty unless the teacher has a local WeCom export; do not add Outlook/Teams code to this package without a working connector.

## Privacy and safety

- **No student data or school tokens are shipped.** The kit contains anonymised demo placeholders and empty messages.
- Never commit `workbench-config.json`, `attendance/*.json`, `token.txt`, `phase2.json`, `class_means.json`, parent emails, or Student Log exports. The included `.gitignore` covers the main cases.
- The server binds to `127.0.0.1` only. Do not expose it on a LAN without adding authentication.
- Attendance is saved to the server's own JSON, not back to IntSchool. Say this to the teacher; do not claim a writeback.
- The page is a local teaching aid, not an official school record. Check the school's data policy before loading student data.

## Verification

After configuring:

```bash
python3 -m py_compile real_server.py
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8768/
curl -s http://127.0.0.1:8768/api/dashboard | python3 -m json.tool | head
```

In the page check:

- Today shows a lesson or an explicit `No lessons today … showing …` line.
- A class card's `n` matches the configured roster length.
- Opening attendance lists every roster student once.
- Hovering a distribution bar opens a popup with all students in that band.
- Clicking previous/next five days returns to the week card, not the top of the page.
- Student Log opens with exactly the checked names.
- No real name or token appears in the packaged files or git diff.

## Updating

Keep the skill's `package.json` version in step with the kit. For a new version:

1. Edit `kit/` and this skill body.
2. Bump `package.json`.
3. Reinstall or update the plugin in DSH.
4. Re-run the verification above.

A colleague can fork the git repository and change `kit/` directly; the DSH skill registration is only a thin wrapper around `skills/intschool-teacher-workbench/SKILL.md`.
