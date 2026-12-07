import json
r=json.load(open("out/vendor_verify.json",encoding="utf-8"))[0]
print("rounds",r["rounds"],"err",r["err"])
for c in r["tool_calls"]: print("  CMD:",c["args"],"|",c["out_head"][:90])
print("FINAL:", (r["final"] or "")[:600])
