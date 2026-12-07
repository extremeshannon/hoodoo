from app.database import SessionLocal
import app.models
from app.mfg.connections import client_for
db=SessionLocal(); c=client_for(db,"manufacturing",unrestricted=True)
P="/Hoodoo Forge/Development Status/Cursor/Performance/"
for n in ("PERFORMANCE_BASELINE.md","PERFORMANCE_FINDINGS.md","PERFORMANCE_OPTIMIZATION_REPORT.md","PERFORMANCE_METRICS.json","PERFORMANCE_ACCEPTANCE_REPORT.md"):
    data=open(f"/tmp/perfrep2/{n}","rb").read()
    c.upload(P+n, data, mode="overwrite"); print("ok",n)
c.upload("/Hoodoo Forge/Forge Command/ChatGPT/PERFORMANCE_PHASE2_COMPLETION_2026-12-07.md", open("/tmp/perfrep2/PERFORMANCE_ACCEPTANCE_REPORT.md","rb").read(), mode="overwrite"); print("ok forge command copy")
