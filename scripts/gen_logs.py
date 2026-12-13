# scripts/gen_logs.py
import random
from datetime import datetime, timedelta

random.seed(7)
t = datetime(2026, 12, 9, 12, 0, 0)
lines = []
while t < datetime(2026, 12, 9, 16, 0, 0):
    incident = datetime(2026, 12, 9, 14, 20) <= t < datetime(2026, 12, 9, 14, 30)
    ts = t.strftime("%Y-%m-%dT%H:%M:%SZ")
    if incident and random.random() < 0.5:
        lines.append(f"{ts} ERROR payment-service QueuePool limit of size 5 overflow 10 reached")
        lines.append("Traceback (most recent call last):\n  File \"/app/payment/service.py\", line 88, in authorize\n    conn = pool.acquire()")
    else:
        lines.append(f"{ts} INFO payment-service Authorizing order=ORD-{random.randint(1000, 9999)} amount={random.randint(5, 900)}.00")
    t += timedelta(seconds=random.randint(3, 12))
open("data/samples/logs/payment-service-big.log", "w").write("\n".join(lines) + "\n")
