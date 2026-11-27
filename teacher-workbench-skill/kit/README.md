# IntSchool+ teacher workbench kit

This is the portable copy of the workbench. It is a Python server plus a single-file HTML/CSS/JS app.

## Run

```bash
python3 -m pip install openpyxl
cp workbench-config.example.json workbench-config.json
# edit workbench-config.json
./start_real.sh
# http://127.0.0.1:8768/
```

Or generate the first pass:

```bash
python3 setup.py --docs /path/to/docs --workbuddy /path/to/Workbuddy \
  --radar /path/to/Radar_Kit --work /path/to/work \
  --ics /path/to/classes.ics --token /path/to/token.txt
```

Then edit `courses`, `courseIds`, `special`, and `scopeFiles` in `workbench-config.json`.

## Requirements

- Python 3.9+
- `openpyxl` for Scope & Sequence files
- An IntSchool token in `Radar_Kit/token.txt` for live `/course/students` rosters
- Radar `data/phase2.json` and `data/class_means.json`
- A timetable `.ics`
- Optional Workbuddy `brief/latest.json`, `reports/early_warning.json`, `reports/student_log_entries.csv`

If a source is missing, that part of the page is empty; the server does not invent student data.

## Files

- `v16_live.html` — UI. Edit CSS/JS inline.
- `real_server.py` — data adapter and server.
- `workbench-config.example.json` — data contract.
- `setup.py` — config helper.
- `start_real.sh` — launcher.
- `messages.json` — empty optional messages snapshot.

## Privacy

Do not commit `workbench-config.json`, student data, attendance JSON, tokens, parent emails, or Student Log exports. The server listens on localhost only.
