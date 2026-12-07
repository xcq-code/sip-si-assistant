import json
rows=json.load(open("out/vendor_verify.json",encoding="utf-8"))
for r in rows:
    print("="*20, r["model"], r["passed"], r["verdict_ok"], r["has_number"])
    print((r["final"] or "")[:260].replace("\n"," "))
