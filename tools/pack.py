import pathlib
import zipfile

ROOT = pathlib.Path(".")
INCLUDE = [
    "README.md", "SKILL.md", "验收表.md", "开发记录.md", "模型兼容性.md", "pyproject.toml", "cli.py", "build_report.py", "mcp_server.py",
    "sip/__init__.py", "sip/core.py", "sip/fdm.py", "sip/jlc.py", "sip/engine.py",
    "sip/eda.py", "sip/board.py", "sip/plane.py", "sip/xtalk.py", "sip/report.py",
    "sip/budget.py", "sip/protocol.py", "sip/fanout.py", "sip/diff.py", "sip/ddr.py", "sip/via.py",
    "sip/jitter.py", "sip/ibis.py", "sip/cache.py",
    "tools/plan_stitch.py", "tools/fix_stitch.py", "tools/draw_stitch.py",
    "tools/verify_vendors.py", "tools/make_video.py", "tools/draw_split.py", "tools/draw_xtalk.py", "tools/draw_link.py", "tools/scan_real.py", "tools/compare.py", "tools/baseline.py", "tools/make_eye_plot.py", "tools/make_baseline_plot.py", "tools/make_voice14.py", "tools/make_video14.py", "tools/make_voice15.py", "tools/make_video15.py", "tools/make_degrade.py", "tools/make_readme_card.py", "tools/make_close_overlay.py",
    ".github/workflows/test.yml",
    "eda/export_geometry.js", "eda/read_stackup.js", "eda/apply_stitch.js",
    "eda/delete_vias.js", "eda/upgrade_4layer.py", "eda/build_split_board.js",
    "eda/clean_split_board.js", "eda/export_pads.js", "eda/apply_width.js",
    "tests/test_xtalk.py", "tests/test_board.py", "tests/test_plane.py", "tests/test_budget.py",
    "tests/test_protocol.py", "tests/test_fanout.py", "tests/test_diff.py",
    "tests/test_ddr.py", "tests/test_via.py", "tests/test_jitter.py", "tests/test_baseline.py",
    "tests/test_conv.py", "tests/test_cache.py", "tests/test_offset.py",
    "tests/fixture.json", "tests/fixture_xt.json", "tests/test_drv.ibs",
    "out/p_rk3566.json", "out/baseline.csv",
    "docs/CLI边界.md",
]
missing = [f for f in INCLUDE if not (ROOT / f).exists()]
assert not missing, missing
with zipfile.ZipFile("sip-v1.4.0.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in INCLUDE:
        z.write(ROOT / f, f)
print(len(INCLUDE), "files,", pathlib.Path("sip-v1.4.0.zip").stat().st_size, "bytes")

