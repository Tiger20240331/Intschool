# IntSchool+ teacher workbench

A portable skill and starter kit for a teacher-facing dashboard that combines timetable, attendance, class analytics, risk triage, and Student Log selection.

## Included

- A single-file HTML/CSS/JS workbench with English/Chinese UI.
- A Python 3 data adapter and localhost server.
- A config example, setup helper, launcher, data notes, and empty optional message snapshot.
- A DSH skill that explains setup, data sources, customisation, privacy, and verification.

## Setup

1. Install the skill bundle in DSH.
2. Open the skill and follow its quick start.
3. Create `workbench-config.json` from the example.
4. Run `python3 -m pip install openpyxl`, then `./start_real.sh`.
5. Open `http://127.0.0.1:8768/`.

The kit intentionally ships no student data. The HTML uses `Student 01` placeholders; live names come from the teacher's own IntSchool/Radar exports.

## Data

The server reads a timetable `.ics`, IntSchool rosters through `/course/students` or Radar `phase2.json`, Radar class means, Workbuddy brief/early-warning/student-log files, and course Scope & Sequence workbooks. See `kit/REAL_DATA.md` and the skill body for the exact contract.

## Limitations

- Attendance is local JSON only; there is no IntSchool writeback.
- Messages are an optional WeCom snapshot; Outlook and Teams connectors are deliberately not included.
- The skill does not create or modify IntSchool data.
- The local server has no authentication; use localhost only.

## Customisation

The workbench is deliberately plain HTML/CSS/JS so a teacher or colleague can edit labels, colours, layout, 5E templates, and data adapters without a build pipeline. Fork the repository and change `kit/`; the DSH registration only wraps `skills/intschool-teacher-workbench/SKILL.md`.
