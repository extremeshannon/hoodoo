from app.database import SessionLocal
import app.models
from app.mfg.connections import client_for
db=SessionLocal(); c=client_for(db,"manufacturing",unrestricted=True)
for n in ("PERFORMANCE_BASELINE.md","PERFORMANCE_FINDINGS.md","PERFORMANCE_OPTIMIZATION_REPORT.md","PERFORMANCE_METRICS.json"):
    c.upload(f"/Hoodoo Forge/Development Status/Cursor/Performance/{n}", open(f"/tmp/perfrep/{n}","rb").read(), mode="overwrite"); print("ok",n)
