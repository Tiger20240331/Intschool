#!/usr/bin/env python3
"""Create workbench-config.json from command-line paths or copy the example."""
import argparse, json, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE / "workbench-config.example.json"

def main():
    ap = argparse.ArgumentParser(description="Configure the IntSchool+ teacher workbench.")
    ap.add_argument("--docs", help="Folder containing course folders and Scope & Sequence files")
    ap.add_argument("--workbuddy", help="Workbuddy folder containing the timetable ICS")
    ap.add_argument("--radar", help="Radar_Kit folder (data/phase2.json, token.txt)")
    ap.add_argument("--work", help="work folder (brief/, reports/)")
    ap.add_argument("--ics", help="Timetable .ics file")
    ap.add_argument("--token", help="IntSchool token.txt file")
    ap.add_argument("--force", action="store_true", help="Overwrite an existing config")
    args = ap.parse_args()
    out = HERE / "workbench-config.json"
    if out.exists() and not args.force:
        raise SystemExit(f"{out} already exists; pass --force to replace it")
    cfg = json.loads(EXAMPLE.read_text())
    if args.docs: cfg["docsRoot"] = str(Path(args.docs).expanduser().resolve())
    if args.workbuddy: cfg["workbuddyRoot"] = str(Path(args.workbuddy).expanduser().resolve())
    if args.radar: cfg["radarRoot"] = str(Path(args.radar).expanduser().resolve())
    if args.work: cfg["workRoot"] = str(Path(args.work).expanduser().resolve())
    if args.ics: cfg["timetableIcs"] = str(Path(args.ics).expanduser().resolve())
    if args.token: cfg["intschoolToken"] = str(Path(args.token).expanduser().resolve())
    out.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    print(f"Wrote {out}")
    print("Edit courses/courseIds/special/scopeFiles in that file to match your timetable and IntSchool courses.")

if __name__ == "__main__":
    main()
