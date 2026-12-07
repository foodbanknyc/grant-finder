"""Record repository activity every 25 days, independently of collection success."""
import datetime as dt
import json
from pathlib import Path
import subprocess


def due(last,now):
    return not last or (now-dt.datetime.fromisoformat(last)).total_seconds()>=25*86400

if __name__=='__main__':
    path=Path('.github/heartbeat.json');now=dt.datetime.now(dt.timezone.utc)
    last=json.loads(path.read_text()).get('checked') if path.exists() else None
    if due(last,now):
        path.write_text(json.dumps({'checked':now.isoformat(),'purpose':'Scheduled refresh maintenance heartbeat'},indent=2)+'\n')
        subprocess.run(['git','add',str(path)],check=True)
        subprocess.run(['git','commit','-m','Record scheduled refresh maintenance heartbeat'],check=True)
        for attempt in range(3):
            subprocess.run(['git','fetch','origin','main'],check=True)
            subprocess.run(['git','rebase','origin/main'],check=True)
            if subprocess.run(['git','push','origin','HEAD:main']).returncode==0:break
        else:raise RuntimeError('Heartbeat could not be saved')
        print('Maintenance heartbeat saved; no source data changed.')
    else:print('Recent heartbeat already present.')
