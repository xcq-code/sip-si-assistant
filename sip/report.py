"""HTML 报告生成：内联 SVG 曲线，不依赖任何绘图库。"""
from __future__ import annotations

import html
import math

# ---------------------------------------------------------------- SVG 基元
_PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2"]


def line_chart(series, xlabel, ylabel, title, xlim=None, ylim=None,
               width=560, height=330, hlines=()):
    """series: [(name, [(x,y),...]), ...]；hlines: [(y, label)] 水平参考线。"""
    ml, mr, mt, mb = 62, 18, 34, 46
    pw, ph = width - ml - mr, height - mt - mb
    xs = [p[0] for _, pts in series for p in pts]
    ys = [p[1] for _, pts in series for p in pts]
    x0, x1 = xlim or (min(xs), max(xs))
    y0, y1 = ylim or (min(ys) * 0.95, max(ys) * 1.05)
    if x1 <= x0:
        x1 = x0 + 1

    def sx(v):
        return ml + (v - x0) / (x1 - x0) * pw

    def sy(v):
        return mt + (1 - (v - y0) / (y1 - y0)) * ph

    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" style="max-width:{width}px">']
    out.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="#fff"/>')
    out.append(f'<text x="{ml}" y="20" font-size="13" font-weight="600" fill="#111">{html.escape(title)}</text>')

    # 网格与刻度
    for i in range(5):
        yv = y0 + (y1 - y0) * i / 4
        yy = sy(yv)
        out.append(f'<line x1="{ml}" y1="{yy:.1f}" x2="{ml+pw}" y2="{yy:.1f}" stroke="#eef0f3"/>')
        out.append(f'<text x="{ml-8}" y="{yy+4:.1f}" font-size="10" fill="#666" text-anchor="end">{yv:.1f}</text>')
    for i in range(5):
        xv = x0 + (x1 - x0) * i / 4
        xx = sx(xv)
        out.append(f'<line x1="{xx:.1f}" y1="{mt}" x2="{xx:.1f}" y2="{mt+ph}" stroke="#eef0f3"/>')
        out.append(f'<text x="{xx:.1f}" y="{mt+ph+16}" font-size="10" fill="#666" text-anchor="middle">{xv:.2f}</text>')

    # 参考线
    for yv, lab in hlines:
        if y0 <= yv <= y1:
            yy = sy(yv)
            out.append(f'<line x1="{ml}" y1="{yy:.1f}" x2="{ml+pw}" y2="{yy:.1f}" stroke="#f59e0b" stroke-dasharray="5 4"/>')
            out.append(f'<text x="{ml+pw-4}" y="{yy-5:.1f}" font-size="10" fill="#b45309" text-anchor="end">{html.escape(lab)}</text>')

    for i, (name, pts) in enumerate(series):
        color = _PALETTE[i % len(_PALETTE)]
        d = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in pts)
        out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="2.2"/>')
        for x, y in pts:
            out.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="2.6" fill="{color}"/>')
        ly = mt + 12 + i * 15
        out.append(f'<text x="{ml+pw-6}" y="{ly}" font-size="10.5" fill="{color}" text-anchor="end">{html.escape(name)}</text>')

    out.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" stroke="#9ca3af"/>')
    out.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#9ca3af"/>')
    out.append(f'<text x="{ml+pw/2}" y="{height-8}" font-size="11" fill="#374151" text-anchor="middle">{html.escape(xlabel)}</text>')
    out.append(f'<text x="14" y="{mt+ph/2}" font-size="11" fill="#374151" text-anchor="middle" transform="rotate(-90 14 {mt+ph/2})">{html.escape(ylabel)}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------- 页面
_CSS = """
:root{--ink:#111827;--sub:#4b5563;--line:#e5e7eb;--bg:#f8fafc;--acc:#1d4ed8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,"Segoe UI","Noto Sans SC",sans-serif;line-height:1.65}
.wrap{max-width:1020px;margin:0 auto;padding:32px 20px 80px}
h1{font-size:26px;margin:0 0 6px}
h2{font-size:19px;margin:34px 0 12px;padding-left:10px;border-left:4px solid var(--acc)}
h3{font-size:15px;margin:20px 0 8px}
p,li{font-size:14px;color:#1f2937}
.sub{color:var(--sub);font-size:13px}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin:14px 0}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0;background:#fff}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left}
th{background:#f1f5f9;font-weight:600;color:#334155}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:760px){.grid{grid-template-columns:1fr}}
.tag{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11.5px;margin-left:6px}
.ok{background:#dcfce7;color:#166534}
.warn{background:#fef3c7;color:#92400e}
.bad{background:#fee2e2;color:#991b1b}
.kpi{display:flex;gap:18px;flex-wrap:wrap}
.kpi div{flex:1;min-width:140px;background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi b{display:block;font-size:22px;color:var(--acc);font-variant-numeric:tabular-nums}
.kpi span{font-size:12px;color:var(--sub)}
code{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:12.5px}
.note{background:#f1f5f9;border-left:3px solid #94a3b8;padding:10px 14px;font-size:13px;color:#334155;border-radius:0 6px 6px 0}
"""


def page(title, body, subtitle=""):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{_CSS}</style></head>
<body><div class="wrap">
<h1>{html.escape(title)}</h1>
<div class="sub">{subtitle}</div>
{body}
</div></body></html>"""


def table(headers, rows, num_cols=()):
    th = "".join(
        f'<th class="{"num" if i in num_cols else ""}">{html.escape(str(h))}</th>'
        for i, h in enumerate(headers)
    )
    body = []
    for r in rows:
        tds = "".join(
            f'<td class="{"num" if i in num_cols else ""}">{"" if c is None else html.escape(str(c))}</td>'
            for i, c in enumerate(r)
        )
        body.append(f"<tr>{tds}</tr>")
    return f"<table><thead><tr>{th}</tr></thead><tbody>{''.join(body)}</tbody></table>"
