#!/usr/bin/env python3
import json, os, re, csv, time, datetime, base64, http.server, socketserver, urllib.parse, urllib.request, mimetypes, threading, html, subprocess
from pathlib import Path
try:
    from openpyxl import load_workbook
except Exception:
    load_workbook = None

APP_DIR = Path(__file__).resolve().parent
CFG_PATH = APP_DIR / "workbench-config.json"
CFG = {}
try:
    if CFG_PATH.exists():
        CFG = json.loads(CFG_PATH.read_text())
except Exception as e:
    print(f"Config error: {e}")

def _path(value, fallback=""):
    value = value or fallback
    return Path(value).expanduser() if value else Path("")

BASE = APP_DIR
DOCS = _path(CFG.get("docsRoot"), str(APP_DIR))
LIVE_V16 = APP_DIR / "v16_live.html"
WD = _path(CFG.get("workbuddyRoot"), str(APP_DIR / "data"))
RADAR = _path(CFG.get("radarRoot"), str(APP_DIR / "radar"))
WORK = _path(CFG.get("workRoot"), str(APP_DIR / "work"))

ICS = Path(CFG["timetableIcs"]).expanduser() if CFG.get("timetableIcs") else WD / "timetable.ics"
MEANS = Path(CFG["classMeans"]).expanduser() if CFG.get("classMeans") else RADAR / "data" / "class_means.json"
PHASE2 = Path(CFG["phase2"]).expanduser() if CFG.get("phase2") else RADAR / "data" / "phase2.json"
BRIEF = Path(CFG["brief"]).expanduser() if CFG.get("brief") else WORK / "brief" / "latest.json"
EW = Path(CFG["earlyWarning"]).expanduser() if CFG.get("earlyWarning") else WORK / "reports" / "early_warning.json"
LOGS = Path(CFG["studentLog"]).expanduser() if CFG.get("studentLog") else WORK / "reports" / "student_log_entries.csv"
MESSAGES = APP_DIR / "messages.json"
INT_TOKEN = Path(CFG["intschoolToken"]).expanduser() if CFG.get("intschoolToken") else RADAR / "token.txt"
RADAR_REPORT = Path(CFG["radarReport"]).expanduser() if CFG.get("radarReport") else RADAR / "output" / "Radar.html"
ATTENDANCE_DIR = Path(CFG["attendanceDir"]).expanduser() if CFG.get("attendanceDir") else WD / "attendance"
ENABLE_APP_SYNC = bool(CFG.get("enableAppSync", False))
COURSE_IDS = CFG.get("courseIds", {})
_int_roster_cache={"at":0,"data":{}}

SCOPE_FILES = {}
for key, row in (CFG.get("scopeFiles") or {}).items():
    if isinstance(row, list) and row:
        SCOPE_FILES[key] = (Path(row[0]).expanduser(), row[1] if len(row) > 1 else "Sheet1")

COURSES = {}
for key, row in (CFG.get("courses") or {}).items():
    if isinstance(row, list) and len(row) >= 3:
        COURSES[key] = (row[0], row[1], row[2])
if not COURSES:
    # Safe starter mapping; replace via workbench-config.json.
    COURSES = {
        "Course 1": ("c1", "Course 1", "Course 1"),
        "Course 2": ("c2", "Course 2", "Course 2"),
    }
SPECIAL = {}
for key, row in (CFG.get("special") or {}).items():
    if isinstance(row, list) and len(row) >= 2:
        SPECIAL[key] = (row[0], row[1])
DAYS = ["Mon","Tue","Wed","Thu","Fri"]

_cache = {"key": None, "data": None}
_lock = threading.Lock()

def mtime(p):
    try: return p.stat().st_mtime
    except Exception: return 0

def parse_ics(path):
    raw = path.read_text(errors="ignore").splitlines()
    lines=[]
    for ln in raw:
        if ln.startswith(" ") and lines: lines[-1]+=ln[1:]
        else: lines.append(ln)
    events=[]; cur=None
    for ln in lines:
        if ln=="BEGIN:VEVENT": cur={}
        elif ln=="END:VEVENT" and cur is not None:
            events.append(cur); cur=None
        elif cur is not None and ":" in ln:
            k,v=ln.split(":",1); cur[k]=v
    out=[]
    for e in events:
        ds=e.get("DTSTART;TZID=Asia/Shanghai") or e.get("DTSTART","")
        de=e.get("DTEND;TZID=Asia/Shanghai") or e.get("DTEND","")
        m=re.match(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})",ds)
        if not m: continue
        start=datetime.datetime(*map(int,m.groups()))
        m2=re.match(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})",de)
        end=datetime.datetime(*map(int,m2.groups())) if m2 else start+datetime.timedelta(minutes=45)
        summary=e.get("SUMMARY","").replace("\\,",",").strip()
        loc=e.get("LOCATION","").replace("\\,",",").strip()
        out.append({"start":start,"end":end,"summary":summary,"location":loc})
    return out

def display_name(raw):
    # "Pan, Zhenyu 潘振煜 (Jordan)" -> "Jordan Pan"
    m=re.search(r"\(([^)]+)\)\s*$", raw or "")
    nick=m.group(1).strip() if m else ""
    m2=re.match(r"([^,]+),\s*([^\s]+)", raw or "")
    last=m2.group(1).strip() if m2 else ""
    first=m2.group(2).strip() if m2 else ""
    if nick and last: return f"{nick} {last}"
    if last and first: return f"{first} {last}"
    return raw or "Student"

# ---------- real Scope & Sequence ----------
_MONTHS={m:i for i,m in enumerate(["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"],1)}
_scope_cache={"key":None,"rows":None}

def _parse_range(label, academic_year=2026):
    """'Nov 16 - Nov 22' -> (date(2026,11,16), date(2026,11,22))."""
    if not label: return None
    found=re.findall(r"([A-Za-z]{3})[a-z]*\s*(\d{1,2})", str(label))
    if not found: return None
    m1,d1=found[0]; m1=_MONTHS.get(m1.lower())
    if not m1: return None
    y=academic_year if m1>=8 else academic_year+1
    start=datetime.date(y,m1,int(d1))
    if len(found)>1:
        m2,d2=found[1]; m2=_MONTHS.get(m2.lower()) or m1
        ey=academic_year if m2>=8 else academic_year+1
        end=datetime.date(ey,m2,int(d2))
    else:
        end=start
    if end<start: end=datetime.date(end.year+1,end.month,end.day)
    return start,end

def _scope_rows():
    key=tuple((str(p),mtime(p),sh) for p,sh in SCOPE_FILES.values())
    if _scope_cache["rows"] is not None and _scope_cache["key"]==key:
        return _scope_cache["rows"]
    out={}
    if load_workbook is None:
        _scope_cache.update(key=key,rows=out); return out
    for cid,(path,sheet) in SCOPE_FILES.items():
        rows=[]
        try:
            wb=load_workbook(path,data_only=True,read_only=True)
            ws=wb[sheet] if sheet in wb.sheetnames else wb.worksheets[-1]
            data=list(ws.iter_rows(values_only=True))
            wb.close()
            hdr_i=None
            for i,row in enumerate(data[:15]):
                if row and any(str(c).strip().lower()=="week" for c in row if c is not None):
                    hdr_i=i; break
            if hdr_i is None: out[cid]=rows; continue
            hdr=[str(c).strip() if c is not None else "" for c in data[hdr_i]]
            def col(*names):
                for n in names:
                    for j,h in enumerate(hdr):
                        if n.lower() in h.lower(): return j
                return None
            c_week=col("Week"); c_dates=col("Dates"); c_unit=col("Unit")
            c_topic=col("Topic/Chapter","Topic")
            c_book=col("Book lesson")
            c_obj=col("Key Standards","Objectives")
            c_ass=col("Assessments")
            c_res=col("Resources")
            for row in data[hdr_i+1:]:
                if c_week is None or c_week>=len(row): continue
                wk=row[c_week]
                if wk is None or not str(wk).strip().isdigit(): continue
                rng=_parse_range(row[c_dates] if c_dates is not None and c_dates<len(row) else "")
                if not rng: continue
                def g(i):
                    return str(row[i]).strip() if i is not None and i<len(row) and row[i] is not None else ""
                rows.append({"week":int(str(wk).strip()),"dates":g(c_dates),"start":rng[0],"end":rng[1],
                             "unit":g(c_unit),"topic":g(c_topic),"book":g(c_book),"objective":g(c_obj),
                             "assessments":g(c_ass),"resources":g(c_res)})
        except Exception:
            rows=[]
        out[cid]=rows
    _scope_cache.update(key=key,rows=out)
    return out

def scope_for(cid, day):
    for r in _scope_rows().get(cid,[]):
        if r["start"]<=day<=r["end"]:
            return r
    return None

def short_topic(cid, rec):
    if not rec: return ""
    t=rec.get("topic","") or ""
    book=rec.get("book","") or ""
    if cid=="g7" and book:
        t=re.sub(r"^U\d+\s*L\d+\s*","",book)
    else:
        t=re.sub(r"^Topic\s*\d+\s*:\s*","",t)
        if " — " in t: t=t.split(" — ",1)[1]
        t=re.sub(r"\bL\d+\s*","",t)
        if " · " in t: t=t.split(" · ",1)[0]
    if cid in ("g9a","g9b"):
        t=t.split(",")[0]
    t=re.sub(r"\s*\[NEW\]\s*","",t).strip()
    if cid=="g8":
        if "perception" in t.lower(): t="Senses & the skeleton"
        elif "muscular" in t.lower(): t="Muscles & behaviour"
    if cid=="g6" and t.lower().startswith("filtration"):
        t="Filtration & evaporation"
    t=t.strip()
    if len(t)>52: t=t[:49].rsplit(" ",1)[0]+"…"
    return t

def working_days_after(day, n=5):
    out=[]; d=day
    while len(out)<n:
        d+=datetime.timedelta(days=1)
        if d.weekday()<5: out.append(d)
    return out

def load_intschool_rosters(force=False):
    """Live all/class roster from IntSchool /course/students (the source behind
    the teacher portal), with a short cache so page builds stay fast."""
    now=time.time()
    if not force and _int_roster_cache["data"] and now-_int_roster_cache["at"]<300:
        return _int_roster_cache["data"]
    if not INT_TOKEN.exists(): return {}
    try:
        token=INT_TOKEN.read_text().strip()
        if not token: return {}
        payload=token.split(".")[1]; payload+="="*(-len(payload)%4)
        school=(json.loads(base64.urlsafe_b64decode(payload)).get("schoolIds") or [2])[0]
        headers={"X-Token":token,"X-SchoolId":str(school),"X-Locale":"en","Accept":"application/json"}
        out={}
        for cn,cid in COURSE_IDS.items():
            url=f"https://teacher.intschool.cn/api/course/students?courseId={cid}&pageCurrent=1&pageSize=500"
            req=urllib.request.Request(url,headers=headers)
            with urllib.request.urlopen(req,timeout=20) as r:
                d=json.load(r)
            names=[]
            for item in d.get("items",[]):
                nm=display_name(item.get("name",""))
                if nm and nm not in names: names.append(nm)
            if names: out[cn]=sorted(names)
        if out:
            _int_roster_cache.update(at=now,data=out)
            return out
    except Exception:
        pass
    return {}

def load_phase2():
    d=json.loads(PHASE2.read_text())
    meta={str(k):v for k,v in (d.get("taskMeta") or {}).items()}
    ttypes={t.get("name",""):t for t in (d.get("taskTypes") or [])}
    weights=d.get("courseWeights") or {}
    rosters={k:set() for k in COURSES}
    tasks={k:{} for k in COURSES}
    for st in d.get("students",[]):
        name_by_course={c.get("course",""):display_name(c.get("name","")) for c in st.get("courses",[])}
        gender=(st.get("info",{}) or {}).get("gender","")
        for c in st.get("courses",[]):
            cn=c.get("course","")
            if cn in COURSES:
                rosters[cn].add(display_name(c.get("name","")))
        for sec in st.get("sections",[]):
            cn=sec.get("course","")
            if cn not in COURSES: continue
            sname=name_by_course.get(cn) or display_name(sec.get("label","Student"))
            for t in sec.get("tasks",[]):
                tid=t.get("id")
                if tid is None: continue
                rec=tasks[cn].setdefault(tid,{"id":tid,"name":t.get("name",""),"type":t.get("type",""),"end":t.get("end"),"tops":[],"scores":[],"students":{}})
                if t.get("top") is not None: rec["tops"].append(t["top"])
                if t.get("pct") is not None:
                    rec["scores"].append(t["pct"])
                    rec["students"][sname]={"name":sname,"pct":t["pct"],"score":t.get("score"),"gender":gender}
    out={}
    for cn,ts in tasks.items():
        cid=COURSES[cn][0]
        arr=[]
        for rec in ts.values():
            end=rec.get("end")
            due=""
            if end:
                try: due=datetime.datetime.fromtimestamp(end/1000).strftime("%m/%d")
                except Exception: due=""
            tt=ttypes.get(rec["type"],{})
            desc=(meta.get(str(rec["id"]),{}) or {}).get("de","") or ""
            arr.append({"id":rec["id"],"name":rec["name"],"type":rec["type"],
                        "code":tt.get("abbr","H"),"color":tt.get("colour",""),
                        "weight":(weights.get(cn,{}) or {}).get(rec["type"],tt.get("weight",0)),
                        "included":not ((meta.get(str(rec["id"]),{}) or {}).get("it") is False),
                        "end":rec.get("end"),
                        "due":due,"desc":desc[:700],
                        "students":sorted(rec.get("students",{}).values(),key=lambda x:x["name"]),
                        "top":round(sum(rec["tops"])/len(rec["tops"]),1) if rec["tops"] else None,
                        "avg":round(sum(rec["scores"])/len(rec["scores"]),1) if rec["scores"] else None})
        arr.sort(key=lambda x: x["due"] or "99/99", reverse=True)
        out[cn]=arr[:60]
    # IntSchool all/class is the authoritative current roster.
    live=load_intschool_rosters()
    for cn,names in live.items():
        if cn in rosters: rosters[cn]=names
    # Keep task/grade distributions aligned with the current FLG roster and
    # recompute the class average after moved students are removed.
    for cn,arr in out.items():
        valid=set(rosters.get(cn,[]))
        for t in arr:
            t["students"]=[s for s in t["students"] if s.get("name") in valid]
            pcts=[s["pct"] for s in t["students"] if s.get("pct") is not None]
            t["avg"]=round(sum(pcts)/len(pcts),1) if pcts else None
    return out, {cn:sorted(v) for cn,v in rosters.items()}


def load_means():
    d=json.loads(MEANS.read_text())
    out={}
    for cn,rec in d.items():
        if cn not in COURSES: continue
        means=rec.get("means",{})
        win="Q1P" if "Q1P" in means else ("S1P" if "S1P" in means else next(iter(means),""))
        out[COURSES[cn][0]]={"course":cn,"courseId":rec.get("courseId"),"means":means,"window":win,"mean":means.get(win)}
    return out

def load_risks():
    risks=[]; celebs=[]
    try:
        b=json.loads(BRIEF.read_text())
        for a in b.get("attention",[]):
            cls=COURSES.get(a.get("course"),("",""))[0]
            flags=a.get("flags",[])
            sev=3 if "missing-work" in flags else 2
            risks.append({"name":display_name(a.get("name","")),"cls":cls,"flag":", ".join(flags).replace("-"," "),
                          "why":"; ".join(flags).replace("-"," "),"sev":sev,"source":"Early warning"})
        for g in b.get("gaps",[]):
            cn=g.get("course","")
            cls,short=COURSES.get(cn,("",""))[:2]
            risks.append({"name":(short+" · class-wide") if short else cn,"cls":cls,"flag":"Weekly compliance gap","why":"Missing HW this week","sev":2,"source":"Weekly guard"})
    except Exception: pass
    try:
        e=json.loads(EW.read_text())
        for a in e.get("alerts",[])[:10]:
            cls=COURSES.get(a.get("class",""),("",""))[0]
            risks.append({"name":display_name(a.get("student","")),"cls":cls,"flag":"Alert","why":a.get("reason",""),"sev":3,"source":"Radar alert"})
        for c in e.get("celebrations",[])[:10]:
            cls=COURSES.get(c.get("class",""),("",""))[0]
            if not cls:
                # match class labels like G6-A
                prefix=c.get("class","")
                for cn,(cid,short,_) in COURSES.items():
                    if prefix.startswith(("G6","G7","G8","G9")) and prefix[:2].lower()==cid[:2]:
                        cls=cid; break
            celebs.append({"name":display_name(c.get("student","")),"cls":cls,"flag":f"Trend +{c.get('trend',0)}","why":f"Weighted {c.get('weighted','')}","points":c.get("trend",0),"source":"Radar"})
    except Exception: pass
    return risks, celebs

def load_logs():
    rows=[]
    try:
        with LOGS.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if not r.get("date"): continue
                rows.append({"date":r["date"],"student":display_name(r.get("student","")),
                             "class":r.get("class",""),"type":r.get("type",""),
                             "desc":(r.get("description") or "")[:160],"points":r.get("points","")})
    except Exception: pass
    rows.sort(key=lambda x:x["date"], reverse=True)
    return rows[:20]

_msg_cache={"at":0,"messages":[],"status":{}}

def _snapshot_messages():
    try:
        if MESSAGES.exists():
            d=json.loads(MESSAGES.read_text())
            if isinstance(d,list): return d
    except Exception:
        pass
    return []

def _http_json(url, token, timeout=8):
    req=urllib.request.Request(url, headers={"Authorization":"Bearer "+token,
        "Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def _strip_html(v):
    import html as _html, re as _re
    return _re.sub(r"\s+"," ",_html.unescape(_re.sub(r"<[^>]+>"," ",v or ""))).strip()

def _iso_time(v):
    try:
        d=datetime.datetime.fromisoformat(v.replace("Z","+00:00")).astimezone()
        return d.strftime("%a %d %b · %H:%M")
    except Exception:
        return v or ""

def _connect_messages():
    """Optional live connectors. Configure tokens/exports via environment.
    Without credentials each source stays in snapshot mode."""
    status={}
    live=[]
    # Teams — Microsoft Graph channel messages (Activities-style feed)
    tt=os.environ.get("TEAMS_ACCESS_TOKEN","")
    team=os.environ.get("TEAMS_TEAM_ID","")
    channel=os.environ.get("TEAMS_CHANNEL_ID","")
    if tt and team and channel:
        try:
            j=_http_json(f"https://graph.microsoft.com/v1.0/teams/{team}/channels/{channel}/messages?$top=10", tt)
            for m in j.get("value",[])[:10]:
                live.append({"id":"teams-"+str(m.get("id","")),
                    "source":"Teams","channel":"Teams · Activities",
                    "from":((m.get("from") or {}).get("user") or {}).get("displayName","Microsoft Teams"),
                    "subject":m.get("subject") or "Teams activity",
                    "text":_strip_html(((m.get("body") or {}).get("content","")))[:700],
                    "time":_iso_time(m.get("createdDateTime","")),"unread":False,"activity":True})
            status["Teams"]={"state":"live","detail":"Microsoft Graph channel messages"}
        except Exception as e:
            status["Teams"]={"state":"error","detail":str(e)[:160]}
    else:
        status["Teams"]={"state":"snapshot","detail":"Set TEAMS_ACCESS_TOKEN + TEAMS_TEAM_ID + TEAMS_CHANNEL_ID"}
    # Outlook — Microsoft Graph inbox
    ot=os.environ.get("OUTLOOK_ACCESS_TOKEN","")
    if ot:
        try:
            url=("https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages"
                 "?$top=10&$select=subject,from,receivedDateTime,bodyPreview,isRead")
            j=_http_json(url,ot)
            for m in j.get("value",[])[:10]:
                live.append({"id":"outlook-"+str(m.get("id","")),
                    "source":"Outlook","channel":"Inbox",
                    "from":((m.get("from") or {}).get("emailAddress") or {}).get("name","Outlook"),
                    "subject":m.get("subject") or "(no subject)",
                    "text":m.get("bodyPreview",""),"time":_iso_time(m.get("receivedDateTime","")),
                    "unread":not bool(m.get("isRead")),"activity":False})
            status["Outlook"]={"state":"live","detail":"Microsoft Graph inbox"}
        except Exception as e:
            status["Outlook"]={"state":"error","detail":str(e)[:160]}
    else:
        status["Outlook"]={"state":"snapshot","detail":"Set OUTLOOK_ACCESS_TOKEN"}
    # WeCom — local export file supplied by a connector
    wf=os.environ.get("WECOM_MESSAGES_FILE","")
    if wf and Path(wf).exists():
        try:
            arr=json.loads(Path(wf).read_text())
            for m in (arr if isinstance(arr,list) else [])[:10]:
                m=dict(m); m["source"]="WeCom"; m.setdefault("activity",False); live.append(m)
            status["WeCom"]={"state":"live","detail":wf}
        except Exception as e:
            status["WeCom"]={"state":"error","detail":str(e)[:160]}
    else:
        status["WeCom"]={"state":"snapshot","detail":"Set WECOM_MESSAGES_FILE to a JSON export"}
    return live, status

TEAMS_JS=BASE/"workbench-design/teams_activity.js"
WECOM_JS=BASE/"workbench-design/wecom_inbox.js"
OUTLOOK_JS=BASE/"workbench-design/outlook_inbox.js"
APP_SPECS=[
    ("企业微信","企业微信","/Applications/企业微信.app/Contents/MacOS/企业微信",WECOM_JS,"WeCom"),
]
_app_sync={"last":0,"status":"idle","detail":""}
_app_sync_lock=threading.Lock()

def _run_jxa(path, timeout=20):
    try:
        if not path.exists(): return []
        r=subprocess.run(["osascript","-l","JavaScript",str(path)],capture_output=True,text=True,timeout=timeout)
        raw=(r.stdout or "").strip()
        if not raw: return []
        d=json.loads(raw)
        return d if isinstance(d,list) else []
    except Exception:
        return []

def app_ui_messages():
    """Read the visible app message feeds through macOS Accessibility."""
    out=[]; status={}
    for name,proc,path,script,source in APP_SPECS:
        if not _app_running(path): continue
        rows=_run_jxa(script)
        if rows:
            out.extend(rows)
            detail="Accessibility UI"
            if source=="Teams": detail="Activity tab · Accessibility"
            elif source=="Outlook": detail="Inbox · Accessibility"
            else: detail="Message list · Accessibility"
            status[source]={"state":"live","detail":detail}
    return out,status

def _app_running(path):
    try:
        return subprocess.run(["pgrep","-f",path],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    except Exception:
        return False

def run_app_sync():
    """Check Outlook (via the dsh-outlook bridge when available) and WeCom,
    one app at a time, then quit the app before moving on. Teams is ignored."""
    if not _app_sync_lock.acquire(blocking=False):
        return get_messages(False)
    try:
        _app_sync.update(status="checking",detail="Checking Outlook / WeCom")
        conn_msgs,status=_connect_messages()
        conn_msgs=[m for m in conn_msgs if m.get("source")=="WeCom"]
        status={k:v for k,v in status.items() if k=="WeCom"}
        app_msgs=[]; app_status={}
        for name,proc,path,script,source in APP_SPECS:
            # Open one app, check it, quit it, then move to the next app.
            was_running=_app_running(path)
            try:
                if not was_running:
                    subprocess.Popen(["open","-a",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    time.sleep(5)
                subprocess.run(["osascript","-e",f'tell application "{name}" to activate'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8)
                subprocess.run(["osascript","-l","JavaScript","-e",
                    f"Application('System Events').processes.byName('{proc}').frontmost = true"],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3)
                time.sleep(float(os.environ.get("MESSAGE_APP_WAIT","10")))
                rows=_run_jxa(script)
                if rows:
                    app_msgs.extend(rows)
                    app_status[source]={"state":"live","detail":"Message list · Accessibility"}
                else:
                    app_status[source]={"state":"snapshot","detail":"No readable window"}
            except Exception as e:
                app_status[source]={"state":"error","detail":str(e)[:160]}
            finally:
                try: subprocess.run(["osascript","-e",f'tell application "{name}" to quit'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4)
                except Exception: pass
                if not was_running:
                    try: subprocess.run(["pkill","-f",path],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3)
                    except Exception: pass
        for source,st in app_status.items(): status[source]=st
        app_sources={m.get("source") for m in app_msgs}
        msgs=app_msgs+[m for m in conn_msgs if m.get("source") not in app_sources]
        status["lastCheck"]=datetime.datetime.now().strftime("%a %d %b · %H:%M")
        status["appSync"]="checked"
        snap=[m for m in _snapshot_messages() if m.get("source")=="WeCom"]
        have={m.get("source") for m in msgs}
        out=msgs+[m for m in snap if m.get("source") not in have]
        _msg_cache.update(at=time.time(),messages=out,status=status)
        try: _cache["key"]=None
        except Exception: pass
        _app_sync.update(last=time.time(),status="done",detail=status.get("lastCheck",""))
        return out,status
    finally:
        _app_sync_lock.release()
        if _app_sync.get("status")=="checking":
            _app_sync.update(status="done")

def app_sync_loop():
    interval=float(os.environ.get("MESSAGE_AUTO_SYNC_SECONDS","10800"))
    if interval<=0: return
    while True:
        time.sleep(interval)
        try: run_app_sync()
        except Exception as e:
            _app_sync.update(status="error",detail=str(e)[:160])

def get_messages(force=False):
    now=time.time()
    ttl=float(os.environ.get("MESSAGE_CACHE_SECONDS","10800"))
    if not force and now-_msg_cache["at"]<ttl and _msg_cache["messages"]:
        return _msg_cache["messages"], _msg_cache["status"]
    snap=[m for m in _snapshot_messages() if m.get("source")=="WeCom"]
    live,status=_connect_messages()
    live=[m for m in live if m.get("source")=="WeCom"]
    status={k:v for k,v in status.items() if k=="WeCom"}
    have={m.get("source") for m in live}
    out=live+[m for m in snap if m.get("source") not in have]
    _msg_cache.update(at=now,messages=out,status=status)
    return out,status

def load_messages():
    return get_messages(False)[0]

def resources_for(cid):
    folder=next((f for cn,(i,s,f) in COURSES.items() if i==cid), None)
    p=DOCS/folder
    files=[]
    if p.exists():
        for f in p.rglob("*"):
            if f.is_file() and f.suffix.lower() in {".pptx",".pdf",".docx",".xlsx",".zip",".png",".jpg"}:
                files.append({"name":f.name,"rel":str(f.relative_to(DOCS)),"size":f.stat().st_size})
                if len(files)>=8: break
    files.sort(key=lambda x:x["name"].lower())
    return files

def event_for(e, d):
    cn=e["summary"]
    if cn in COURSES:
        cid,short,_=COURSES[cn]
        sc=scope_for(cid,d)
        return {"time":e["start"].strftime("%H:%M"),"end":e["end"].strftime("%H:%M"),
                "cls":cid,"title":(short_topic(cid,sc) or short),"course":short,
                "unit":(sc or {}).get("unit",""),"topic":(sc or {}).get("topic",""),
                "objective":(sc or {}).get("objective",""),"assessments":(sc or {}).get("assessments",""),
                "location":e["location"]}
    if cn in SPECIAL:
        cid,short=SPECIAL[cn]
        return {"time":e["start"].strftime("%H:%M"),"end":e["end"].strftime("%H:%M"),
                "cls":cid,"title":short,"course":short,"location":e["location"]}
    return None

ATT_DIR = ATTENDANCE_DIR
TOPICS = APP_DIR / "topic_overrides.json"

def load_topics():
    try:
        d=json.loads(TOPICS.read_text())
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}

def save_topics(d):
    tmp=TOPICS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d,ensure_ascii=False,indent=1))
    os.replace(tmp,TOPICS)
    _cache["data"]=None

def topic_override(day, rec):
    """Apply a teacher's saved topic/5E edit to one timetable event."""
    ov=load_topics().get(f"{day}|{rec['time']}|{rec['cls']}")
    if not ov: return rec
    out=dict(rec)
    if ov.get("title"): out["title"]=ov["title"]
    if ov.get("title_en"): out["title_en"]=ov["title_en"]
    if ov.get("prep"): out["prep"]=ov["prep"]; out["prepEdited"]=True
    if ov.get("prep_en"): out["prep_en"]=ov["prep_en"]
    return out

def _clean_prep(p):
    keys=("engage","explore","explain","elaborate","eval","lab")
    if not isinstance(p,dict): raise ValueError("prep must be an object")
    out={}
    for k in keys:
        v=p.get(k)
        if v is None: continue
        if not isinstance(v,str): raise ValueError(f"prep.{k} must be text")
        out[k]=v[:4000]
    return out

def attendance_path(day):
    return ATT_DIR/(str(day)+".json")

def load_attendance(day):
    p=attendance_path(day)
    try:
        if p.exists():
            d=json.loads(p.read_text())
            return d if isinstance(d,dict) else {}
    except Exception:
        pass
    return {}

def _clean_attendance(records):
    out={}
    if not isinstance(records,dict): return out
    for name,rec in records.items():
        if not isinstance(name,str) or not name.strip() or len(name)>120: continue
        if not isinstance(rec,dict): continue
        state=str(rec.get("state","present"))
        if state not in ("present","late","absent"): state="present"
        clean={"state":state,"marked":bool(rec.get("marked")),"locked":bool(rec.get("locked"))}
        for k in ("reason","reasonType","note"):
            v=rec.get(k)
            if v is not None and str(v).strip():
                clean[k]=str(v)[:500]
        out[name.strip()]=clean
    return out

def save_attendance(day, cls, records):
    ATT_DIR.mkdir(parents=True, exist_ok=True)
    p=attendance_path(day)
    data={}
    if p.exists():
        try: data=json.loads(p.read_text())
        except Exception: data={}
    if not isinstance(data,dict): data={}
    data[cls]=_clean_attendance(records)
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=1))
    os.replace(tmp,p)
    _cache["data"]=None

def build(week_start=None):
    now=datetime.datetime.now()
    today=now.date()
    ev=parse_ics(ICS)
    by_date={}
    for e in ev:
        by_date.setdefault(e["start"].date(),[]).append(e)
    teaching=[d for d in sorted(by_date) if d.weekday()<5]

    def first_on_or_after(d):
        for x in teaching:
            if x>=d: return x
        return None

    # On a weekend/holiday, Today shows the next teaching day's timetable.
    schedule_day=today if today in by_date and today.weekday()<5 else first_on_or_after(today)
    if schedule_day is None:
        schedule_day=today
    if teaching:
        if week_start:
            try:
                req=datetime.date.fromisoformat(week_start)
                start=first_on_or_after(req) or teaching[-1]
            except Exception:
                req=None
                start=None
        else:
            start=None
        if start is None:
            idx=teaching.index(schedule_day) if schedule_day in teaching else -1
            start=teaching[idx+1] if 0<=idx<len(teaching)-1 else teaching[0]
        i=teaching.index(start) if start in teaching else 0
        days=teaching[i:i+5]
        prev_start=teaching[i-5] if i>=5 else None
        next_start=teaching[i+5] if i+5<len(teaching) else None
    else:
        days=[]; prev_start=None; next_start=None

    week=[]; by_day={}
    for d in days:
        key=d.isoformat()
        events=[]
        for e in by_date.get(d,[]):
            rec=event_for(e,d)
            if rec: events.append(topic_override(key,rec))
        events.sort(key=lambda x:(x["time"],x["cls"]))
        week.append({"key":key,"date":d.strftime("%m/%d"),"wd":d.strftime("%a"),
                     "iso":d.isocalendar()[1],"events":events})
    today_events=[]
    for e in by_date.get(schedule_day,[]):
        rec=event_for(e,schedule_day)
        if rec: today_events.append(topic_override(schedule_day.isoformat(),rec))
    today_events.sort(key=lambda x:(x["time"],x["cls"]))
    tasks,rosters=load_phase2()
    means=load_means()
    risks,celebs=load_risks()
    # FLG moves change course membership. Drop stale people from the risk /
    # celebration rail and re-point anyone whose course changed.
    valid_pairs=set()
    for cn,arr in rosters.items():
        cid=COURSES[cn][0]
        for n in arr: valid_pairs.add((n,cid))
    risks=[r for r in risks if (r.get("name"),r.get("cls")) in valid_pairs]
    celebs=[c for c in celebs if (c.get("name"),c.get("cls")) in valid_pairs]
    logs=load_logs()
    classes=[]
    for cn,(cid,short,folder) in COURSES.items():
        m=means.get(cid,{})
        sc=scope_for(cid,schedule_day) or {}
        sc_next=scope_for(cid,days[0]) if days else sc
        sc_next=sc_next or {}
        classes.append({"id":cid,"name":cn,"short":short,"window":m.get("window"),"mean":m.get("mean"),
                        "means":m.get("means",{}),"n":len(rosters.get(cn,[])),"tasks":len(tasks.get(cn,[])),
                        "resources":resources_for(cid),
                        "scope":{"week":sc.get("week"),"unit":sc.get("unit",""),"topic":sc.get("topic",""),
                                 "short":short_topic(cid,sc),"objective":sc.get("objective",""),
                                 "assessments":sc.get("assessments",""),"resources":sc.get("resources","")},
                        "nextScope":{"week":sc_next.get("week"),"unit":sc_next.get("unit",""),
                                     "topic":sc_next.get("topic",""),"short":short_topic(cid,sc_next),
                                     "objective":sc_next.get("objective","")}})
    tasks_by_cid={COURSES[cn][0]:arr for cn,arr in tasks.items()}
    rosters_by_cid={COURSES[cn][0]:arr for cn,arr in rosters.items()}
    sources=[]
    for p in [ICS,MEANS,PHASE2,BRIEF,EW,LOGS]:
        sources.append({"file":str(p),"mtime":datetime.datetime.fromtimestamp(mtime(p)).strftime("%Y-%m-%d %H:%M") if mtime(p) else "missing"})
    return {
        "generatedAt":now.strftime("%Y-%m-%d %H:%M:%S"),
        "today":{"date":today.isoformat(),"label":today.strftime("%a %d %b"),
                 "scheduleDate":schedule_day.isoformat(),"scheduleLabel":schedule_day.strftime("%a %d %b"),
                 "isTeachingDay":schedule_day==today,"events":today_events},
        "week":week,
        "weekNav":{"start":week[0]["key"] if week else None,
                   "end":week[-1]["key"] if week else None,
                   "prevStart":prev_start.isoformat() if prev_start else None,
                   "nextStart":next_start.isoformat() if next_start else None,
                   "academicStart":teaching[0].isoformat() if teaching else None,
                   "academicEnd":teaching[-1].isoformat() if teaching else None},
        "classes":classes,"tasks":tasks_by_cid,"rosters":rosters_by_cid,
        "risks":risks,"celebrations":celebs,"logs":logs,"sources":sources,
        "attendance":load_attendance(schedule_day.isoformat()),
        "messages":get_messages(False)[0],
        "messageStatus":dict({k:v for k,v in get_messages(False)[1].items() if k=="WeCom"}, appSync=_app_sync["status"], appSyncDetail=_app_sync["detail"]),
    }

def get_data(force=False, week_start=None):
    with _lock:
        key=(week_start, int(time.time()//300), mtime(ATT_DIR), mtime(TOPICS), tuple(mtime(p) for p in [ICS,MEANS,PHASE2,BRIEF,EW,LOGS,MESSAGES,INT_TOKEN]+[p for p,_ in SCOPE_FILES.values()]))
        if not force and _cache["data"] is not None and _cache["key"]==key:
            return _cache["data"], True
        data=build(week_start)
        _cache["data"]=data; _cache["key"]=key
        return data, False

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*a,**k): super().__init__(*a,directory=str(BASE),**k)
    def log_message(self,*a): pass
    def do_GET(self):
        u=urllib.parse.urlparse(self.path)
        if u.path=="/api/dashboard":
            q=urllib.parse.parse_qs(u.query)
            data,cached=get_data(force=("refresh" in q),week_start=(q.get("week",[None])[0]))
            body=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(200); self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body))); self.send_header("X-Cache","hit" if cached else "miss")
            self.end_headers(); self.wfile.write(body); return
        if u.path in ("/","/index.html"):
            q=urllib.parse.parse_qs(u.query)
            data,_=get_data(force=("refresh" in q),week_start=(q.get("week",[None])[0]))
            raw=LIVE_V16.read_text()
            inject="window.__REAL__="+json.dumps(data,ensure_ascii=False)+";"
            body=raw.replace("/*__REAL_DATA__*/",inject).encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/simple":
            body=LIVE_V16.read_bytes()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/api/messages":
            q=urllib.parse.parse_qs(u.query)
            msgs,st=(run_app_sync() if ("refresh" in q and ENABLE_APP_SYNC) else get_messages(False))
            body=json.dumps({"messages":msgs,"status":st},ensure_ascii=False).encode()
            self.send_response(200); self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/radar":
            rp=RADAR_REPORT
            if not rp.exists():
                self.send_error(404,"Radar report card not found"); return
            body=rp.read_bytes()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        return super().do_GET()

    def do_POST(self):
        u=urllib.parse.urlparse(self.path)
        try:
            n=int(self.headers.get("Content-Length","0") or 0)
            payload=json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            valid_cls={cid for cid,_,_ in COURSES.values()}|{"study"}
            if u.path=="/api/attendance":
                day=payload.get("date") or datetime.date.today().isoformat()
                datetime.date.fromisoformat(day)
                cls=str(payload.get("cls",""))
                if cls not in valid_cls: raise ValueError("unknown class")
                records=payload.get("records")
                if not isinstance(records,dict): raise ValueError("records must be an object")
                save_attendance(day,cls,records)
                out={"ok":True,"date":day,"cls":cls,"n":len(records)}
            elif u.path=="/api/topic":
                day=str(payload.get("date") or "")
                datetime.date.fromisoformat(day)
                tm=str(payload.get("time") or "")
                if not re.fullmatch(r"\d{2}:\d{2}",tm): raise ValueError("unknown lesson time")
                cls=str(payload.get("cls") or "")
                if cls not in valid_cls: raise ValueError("unknown class")
                title=str(payload.get("title") or "").strip()
                if not title or len(title)>250: raise ValueError("topic must be 1-250 characters")
                prep=_clean_prep(payload.get("prep") or {})
                prep_en=_clean_prep(payload["prepEn"]) if payload.get("prepEn") else None
                title_en=str(payload.get("titleEn") or "")[:250] or None
                store=load_topics()
                key=f"{day}|{tm}|{cls}"
                rec={"title":title,"prep":prep}
                if prep_en: rec["prep_en"]=prep_en
                if title_en: rec["title_en"]=title_en
                store[key]=rec
                save_topics(store)
                out={"ok":True,"date":day,"time":tm,"cls":cls}
            else:
                self.send_error(404); return
            body=json.dumps(out,ensure_ascii=False).encode()
            self.send_response(200); self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store"); self.send_header("Content-Length",str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        except Exception as e:
            body=json.dumps({"ok":False,"error":str(e)},ensure_ascii=False).encode()
            self.send_response(400); self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return

if __name__=="__main__":
    os.chdir(BASE)
    port=int(os.environ.get("PORT","8768"))
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address=True
        daemon_threads=True
    if ENABLE_APP_SYNC:
        threading.Thread(target=app_sync_loop,daemon=True).start()
    with Server(("127.0.0.1",port),H) as httpd:
        print(f"IntSchool+ real data: http://127.0.0.1:{port}")
        httpd.serve_forever()
