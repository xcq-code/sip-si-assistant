import json, collections
d=json.load(open("out/board4l_fixed.json",encoding="utf-8"))
c=collections.Counter(t["net"] for t in d["tracks"])
print(c.most_common(12))
print("widths", collections.Counter(t["w"] for t in d["tracks"]).most_common(6))
