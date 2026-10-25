import io
import json
import zipfile
from pathlib import Path

from garmin_login import login

OUT = Path("data/raw")
OUT.mkdir(parents=True, exist_ok=True)

client = login()
activities = client.get_activities(0, 5)
runs = [a for a in activities if "running" in a["activityType"]["typeKey"]]
for a in runs:
    print(
        a["activityId"],
        a["startTimeLocal"],
        a["activityType"]["typeKey"],
        f"{a['distance'] / 1000:.2f} km",
    )
run = runs[0]
aid = run["activityId"]
(OUT / f"{aid}_summary.json").write_text(json.dumps(run, indent=2, ensure_ascii=False))


data = client.download_activity(aid, dl_fmt=client.ActivityDownloadFormat.ORIGINAL)
with zipfile.ZipFile(io.BytesIO(data)) as z:
    print("\nContenu du zip :", z.namelist())
    z.extractall(OUT)

for f in OUT.iterdir():
    print(f"{f.name} — {f.stat().st_size / 1024:.0f} Ko")
