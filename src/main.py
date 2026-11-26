import sys, re, shutil, subprocess
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import *

IMAGE_EXTS={".jpg",".jpeg",".tif",".tiff",".heic",".heif",".png",".webp"}
VIDEO_EXTS={".mp4",".mov",".m4v",".3gp",".avi",".mkv",".mts",".m2ts"}
ALL_EXTS=IMAGE_EXTS|VIDEO_EXTS

BUILTIN=[
 re.compile(r'(?<!\d)(20\d{2})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})(?:[.,_-](\d{1,3}))?(?!\d)'),
 re.compile(r'(?<!\d)(20\d{2})[-_.](\d{1,2})[-_.](\d{1,2})[T _-]+(\d{1,2})[-_:_.](\d{1,2})[-_:_.](\d{1,2})(?:[.,](\d{1,3}))?(?!\d)'),
 re.compile(r'(?<!\d)(20\d{2})(\d{2})(\d{2})[-_ ]+(\d{2})[-_:](\d{2})[-_:](\d{2})(?:[.,](\d{1,3}))?(?!\d)')
]
TOKENS={"yyyy":r"(?P<year>20\d{2})","MM":r"(?P<month>\d{2})","dd":r"(?P<day>\d{2})",
        "HH":r"(?P<hour>\d{2})","mm":r"(?P<minute>\d{2})","ss":r"(?P<second>\d{2})",
        "fff":r"(?P<millisecond>\d{1,3})"}

def make_dt(y,mo,d,h,mi,se,frac=""):
 try: return datetime(int(y),int(mo),int(d),int(h),int(mi),int(se)),(frac or "").ljust(3,"0")[:3]
 except (ValueError,TypeError): return None,None

def parse_custom(stem, formats):
 for fmt in formats:
  parts=[]; i=0
  while i<len(fmt):
   tok=next((t for t in ("yyyy","fff","MM","dd","HH","mm","ss") if fmt.startswith(t,i)),None)
   if tok: parts.append(TOKENS[tok]); i+=len(tok)
   else: parts.append(re.escape(fmt[i])); i+=1
  try:
   m=re.search("".join(parts),stem)
   if not m: continue
   g=m.groupdict()
   keys=("year","month","day","hour","minute","second")
   if all(g.get(k) is not None for k in keys):
    return make_dt(g["year"],g["month"],g["day"],g["hour"],g["minute"],g["second"],g.get("millisecond") or "")
  except re.error: pass
 return None,None

def parse_timestamp(path, formats):
 stem=path.stem
 for pat in BUILTIN:
  m=pat.search(stem)
  if m: return make_dt(*m.groups())
 m=re.search(r'(?<!\d)(\d{1,2})[-_.](\d{1,2})[-_.](20\d{2})[ T_-]+(\d{1,2})[-_:](\d{1,2})[-_:](\d{1,2})(?:[.,](\d{1,3}))?(?!\d)',stem)
 if m:
  a,b,y,h,mi,se,*frac=m.groups(); a,b=int(a),int(b)
  if a>12 and b<=12: return make_dt(y,b,a,h,mi,se,*(frac or [""]))
  if b>12 and a<=12: return make_dt(y,a,b,h,mi,se,*(frac or [""]))
 return parse_custom(stem,formats)

def exiftool():
 base=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))
 for p in (base/"vendor/exiftool/exiftool.exe",base/"exiftool.exe",
           Path(__file__).resolve().parent.parent/"vendor/exiftool/exiftool.exe"):
  if p.exists(): return [str(p)]
 found=shutil.which("exiftool") or shutil.which("exiftool.exe")
 return [found] if found else None

def write_args(path,dt,sub,tz):
 stamp=dt.strftime("%Y:%m:%d %H:%M:%S")
 args=[f"-DateTimeOriginal={stamp}",f"-CreateDate={stamp}",f"-ModifyDate={stamp}",f"-FileModifyDate={stamp}"]
 if sub: args += [f"-SubSecTimeOriginal={sub}",f"-SubSecTimeDigitized={sub}",f"-SubSecTime={sub}"]
 if path.suffix.lower() in VIDEO_EXTS:
  args += [f"-QuickTime:CreateDate={stamp}",f"-QuickTime:TrackCreateDate={stamp}",
           f"-QuickTime:MediaCreateDate={stamp}",f"-QuickTime:ModifyDate={stamp}",
           f"-QuickTime:TrackModifyDate={stamp}",f"-QuickTime:MediaModifyDate={stamp}"]
 if tz=="UTC":
  args += ["-OffsetTimeOriginal=+00:00","-OffsetTimeDigitized=+00:00","-OffsetTime=+00:00"]
  if path.suffix.lower() in VIDEO_EXTS: args += ["-api","QuickTimeUTC=1"]
 elif tz=="Local offset":
  z=datetime.now().astimezone().strftime("%z"); off=z[:3]+":"+z[3:] if len(z)==5 else "+00:00"
  args += [f"-OffsetTimeOriginal={off}",f"-OffsetTimeDigitized={off}",f"-OffsetTime={off}"]
 return args

class Scanner(QThread):
 done=Signal(list)
 def __init__(self,folder,recursive,formats): super().__init__(); self.folder=folder; self.recursive=recursive; self.formats=formats
 def run(self):
  base=Path(self.folder); it=base.rglob("*") if self.recursive else base.iterdir(); rows=[]
  for p in it:
   if p.is_file() and p.suffix.lower() in ALL_EXTS:
    dt,sub=parse_timestamp(p,self.formats)
    rows.append({"path":p,"dt":dt,"sub":sub,"status":"Ready" if dt else "Skipped — no safe timestamp"})
  rows.sort(key=lambda x:str(x["path"]).lower()); self.done.emit(rows)

class Writer(QThread):
 progress=Signal(int,int,str); done=Signal(int,int,list)
 def __init__(self,rows,backup,tz): super().__init__(); self.rows=rows; self.backup=backup; self.tz=tz
 def run(self):
  tool=exiftool()
  if not tool: self.done.emit(0,len(self.rows),["ExifTool missing"]); return
  ok=bad=0; errors=[]
  for i,r in enumerate(self.rows,1):
   p,dt=r["path"],r["dt"]
   try:
    if self.backup:
     b=p.parent/"_TimestampFix_Backup"; b.mkdir(exist_ok=True); dest=b/p.name
     if not dest.exists(): shutil.copy2(p,dest)
    res=subprocess.run(tool+["-overwrite_original"]+write_args(p,dt,r["sub"],self.tz)+[str(p)],capture_output=True,text=True,encoding="utf-8",errors="replace")
    tag="QuickTime:CreateDate" if p.suffix.lower() in VIDEO_EXTS else "DateTimeOriginal"
    ver=subprocess.run(tool+["-s3",f"-{tag}",str(p)],capture_output=True,text=True,encoding="utf-8",errors="replace")
    expected=dt.strftime("%Y:%m:%d %H:%M:%S"); actual=(ver.stdout or "").strip().splitlines()
    if res.returncode==0 and ver.returncode==0 and actual and actual[0].startswith(expected) and "Error" not in (res.stderr or ""):
     ok+=1; r["status"]="Updated & verified"
    else:
     bad+=1; errors.append(f"{p.name}: {(res.stderr or res.stdout or 'Verification mismatch')[:350]}"); r["status"]="Failed"
   except Exception as e: bad+=1; errors.append(f"{p.name}: {e}"); r["status"]="Failed"
   self.progress.emit(i,len(self.rows),p.name)
  self.done.emit(ok,bad,errors)

class Window(QMainWindow):
 def __init__(self):
  super().__init__(); self.setWindowTitle("TimestampFix 2.0"); self.resize(1160,740); self.rows=[]
  w=QWidget(); self.setCentralWidget(w); lay=QVBoxLayout(w); lay.setContentsMargins(22,20,22,18); lay.setSpacing(12)
  title=QLabel("TimestampFix 2.0"); title.setObjectName("title"); lay.addWidget(title)
  sub=QLabel("Bulk repair existing photo and video timestamps using filenames as the source of truth."); sub.setObjectName("sub"); lay.addWidget(sub)
  row=QHBoxLayout(); self.folder=QLineEdit(); self.folder.setPlaceholderText("Select media folder…")
  b=QPushButton("Browse"); b.clicked.connect(self.browse); scan=QPushButton("Scan folder"); scan.setObjectName("primary"); scan.clicked.connect(self.scan)
  self.rec=QCheckBox("Include subfolders"); self.rec.setChecked(True)
  row.addWidget(self.folder,1); row.addWidget(b); row.addWidget(self.rec); row.addWidget(scan); lay.addLayout(row)
  opts=QHBoxLayout(); opts.addWidget(QLabel("Timezone:")); self.tz=QComboBox(); self.tz.addItems(["Unspecified (recommended)","Local offset","UTC"]); opts.addWidget(self.tz)
  self.backup=QCheckBox("Back up originals"); self.backup.setChecked(True); opts.addWidget(self.backup); opts.addStretch(); lay.addLayout(opts)
  cr=QHBoxLayout(); cr.addWidget(QLabel("Custom filename formats:")); self.formats=QLineEdit()
  self.formats.setPlaceholderText("yyyyMMdd_HHmmss, dd-MM-yyyy_HH-mm-ss (comma-separated)")
  cr.addWidget(self.formats,1); lay.addLayout(cr)
  hint=QLabel("Tokens: yyyy MM dd HH mm ss fff. Ambiguous dates and filenames without a complete timestamp are skipped."); hint.setObjectName("hint"); lay.addWidget(hint)
  self.table=QTableWidget(0,4); self.table.setHorizontalHeaderLabels(["File","Detected capture time","Type","Status"])
  self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
  for c in (1,2,3): self.table.horizontalHeader().setSectionResizeMode(c,QHeaderView.ResizeToContents)
  self.table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectRows); lay.addWidget(self.table,1)
  bottom=QHBoxLayout(); self.summary=QLabel("Choose a folder and scan."); self.bar=QProgressBar(); self.bar.setMaximumWidth(220)
  self.apply=QPushButton("Repair all recognised files"); self.apply.setObjectName("primary"); self.apply.setEnabled(False); self.apply.clicked.connect(self.repair)
  bottom.addWidget(self.summary,1); bottom.addWidget(self.bar); bottom.addWidget(self.apply); lay.addLayout(bottom)
  self.setStyleSheet("""
  QWidget{background:#11151d;color:#e7edf5;font-family:Segoe UI;font-size:10pt}
  QLabel#title{font-size:25pt;font-weight:700;color:#f5f7fb} QLabel#sub,QLabel#hint{color:#9ba9bb}
  QLineEdit,QComboBox,QTableWidget{background:#1a2230;border:1px solid #303b4c;border-radius:7px;padding:8px}
  QHeaderView::section{background:#202b3a;color:#cbd5e1;padding:9px;border:0}
  QPushButton{background:#263244;border:1px solid #39475b;border-radius:7px;padding:9px 15px}
  QPushButton#primary{background:#3978e8;border-color:#3978e8;color:white;font-weight:600}
  QProgressBar{background:#1a2230;border:1px solid #303b4c;border-radius:6px;text-align:center}
  QProgressBar::chunk{background:#3978e8;border-radius:4px}
  """)
 def browse(self):
  d=QFileDialog.getExistingDirectory(self,"Select media folder")
  if d:self.folder.setText(d)
 def scan(self):
  d=self.folder.text().strip()
  if not d or not Path(d).is_dir(): QMessageBox.warning(self,"Folder required","Choose an existing folder."); return
  fm=[x.strip() for x in self.formats.text().split(",") if x.strip()]
  self.apply.setEnabled(False); self.summary.setText("Scanning…")
  self.scanner=Scanner(d,self.rec.isChecked(),fm); self.scanner.done.connect(self.show_rows); self.scanner.start()
 def show_rows(self,rows):
  self.rows=rows; self.table.setRowCount(len(rows)); good=0
  for i,r in enumerate(rows):
   p,dt=r["path"],r["dt"]; vals=[str(p),dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "—",p.suffix[1:].upper(),r["status"]]
   for c,v in enumerate(vals):
    item=QTableWidgetItem(v)
    if c==0:item.setToolTip(str(p))
    self.table.setItem(i,c,item)
   good+=bool(dt)
  self.summary.setText(f"{len(rows)} files · {good} recognised · {len(rows)-good} skipped"); self.apply.setEnabled(good>0); self.bar.setValue(0)
 def repair(self):
  rows=[r for r in self.rows if r["dt"] and r["status"] in ("Ready","Failed")]
  if not rows:return
  if not exiftool(): QMessageBox.critical(self,"ExifTool missing","Install ExifTool as described in README.md."); return
  ans=QMessageBox.question(self,"Confirm repair",f"Update {len(rows)} files? Backups are enabled: {self.backup.isChecked()}",QMessageBox.Yes|QMessageBox.No)
  if ans!=QMessageBox.Yes:return
  tz=self.tz.currentText(); tz="Unspecified" if tz.startswith("Unspecified") else tz
  self.apply.setEnabled(False); self.bar.setMaximum(len(rows)); self.bar.setValue(0)
  self.writer=Writer(rows,self.backup.isChecked(),tz); self.writer.progress.connect(self.tick); self.writer.done.connect(self.finished); self.writer.start()
 def tick(self,i,n,name): self.bar.setMaximum(n); self.bar.setValue(i); self.summary.setText(f"Processing {i}/{n}: {name}")
 def finished(self,ok,bad,errors):
  for i,r in enumerate(self.rows): self.table.setItem(i,3,QTableWidgetItem(r["status"]))
  self.summary.setText(f"Finished · {ok} updated & verified · {bad} failed")
  self.apply.setEnabled(any(r["dt"] and r["status"] in ("Ready","Failed") for r in self.rows))
  if errors: QMessageBox.warning(self,"Finished with errors",f"{ok} verified, {bad} failed.\n\n"+"\n".join(errors[:12]))
  else: QMessageBox.information(self,"Complete",f"Updated and verified {ok} files.")

def main():
 app=QApplication(sys.argv); win=Window(); win.show(); sys.exit(app.exec())
if __name__=="__main__":main()
