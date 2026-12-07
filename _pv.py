import sys, os
sys.path.insert(0, "tools")
import make_video as m
for name in ["sc_title", "sc_boards", "sc_fanout", "sc_protocol"]:
    fn = getattr(m, name)
    img, d = m.base_frame()
    fn(img, d, 8.0 if name != "sc_title" else 2.0, 13.0)
    m.caption(d, "0.5mm pitch 的 eMMC，0.3mm 孔只放得下 3/8——这不是工具的限制，是几何。")
    img.save(f"out/preview_{name}.png")
print("ok")
