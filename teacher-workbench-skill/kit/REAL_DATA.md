# Data sources

The workbench reads local exports only. It never writes to IntSchool.

| Feature | Source | Notes |
|---|---|---|
| Timetable | `timetableIcs` | Course `SUMMARY` values must match `courses`. |
| Rosters | IntSchool `/course/students` | Uses `intschoolToken`; falls back to Radar `phase2.json`. |
| Class means | Radar `class_means.json` | Windows: Q1P/Q1E/Q1F/Q2P/S1M/S1P. |
| Tasks / weights / colours | Radar `phase2.json` | Task meta and student marks. |
| Risk / celebration | Workbuddy brief + early warning | Filtered by current roster and class. |
| Student Log | `reports/student_log_entries.csv` | Read-only in this kit. |
| Scope & Sequence | `scopeFiles` | Topic, unit, objective, assessments. |
| Attendance | `attendanceDir/*.json` | Local only; no IntSchool writeback. |
| Messages | `messages.json` | Empty WeCom snapshot; optional. |

## Setup notes

- `courses` maps ICS `SUMMARY` -> `[id, short, folder]`.
- `courseIds` maps course -> IntSchool course id.
- `special` maps fixed timetable blocks.
- `scopeFiles` maps class id -> `[xlsx path, sheet]`.
- Keep `enableAppSync` false unless the teacher explicitly wants the macOS app check.

## Features

- Weekend/holiday Today shows the next teaching day.
- Next 5 teaching days supports previous/next with a week anchor.
- Attendance auto-marks present after class start; teacher changes save immediately.
- Attendance checkboxes + Student Log selection.
- Grade distribution popup contains all students in the band.
- Risk/celebration is filtered to the live roster.
