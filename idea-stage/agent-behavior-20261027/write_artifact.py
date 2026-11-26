from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import shutil

def write(path,text):
 p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
 stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
 version=p.with_name(p.stem+'_'+stamp+p.suffix)
 n=2
 while version.exists():
  version=p.with_name(p.stem+'_'+stamp+f'_{n}'+p.suffix);n+=1
 version.write_text(text,encoding='utf-8');shutil.copy2(version,p)
 return str(version)
