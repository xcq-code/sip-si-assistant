"""截面求解结果的磁盘缓存：同一叠层/线宽重复算时直接复用。

只缓存纯函数式的结果（给定截面几何 → Z0/C/C_air），不改任何数值口径：
命中的条目就是上次算出来的同一组数。求解器一改（网格规则、公式、收敛判据），
把 VERSION 加一，旧条目整体失效，避免拿到过期的数。

位置：%LOCALAPPDATA%\\sip-cache\\sections.db（可用 SIP_CACHE_DIR 覆盖），
关掉缓存设 SIP_NO_CACHE=1。
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path

VERSION = "fdm-v4"          # 网格/公式/阈值一改就 +1（v4：键补上奇偶模 wall）

_conn = None


def enabled() -> bool:
    return not os.environ.get("SIP_NO_CACHE")


def _db_path() -> str:
    root = os.environ.get("SIP_CACHE_DIR")
    if not root:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") \
            or str(Path.home() / ".cache")
        root = os.path.join(base, "sip-cache")
    Path(root).mkdir(parents=True, exist_ok=True)
    return os.path.join(root, "sections.db")


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(_db_path())
        _conn.execute("create table if not exists kv (k text primary key, v text)")
        _conn.commit()
    return _conn


def key_of(sec, refine: int) -> str:
    """截面几何 → 缓存键（含版本号、网格级数与奇偶模边界）。

    wall 必须进键：同一截面奇模（电壁）与偶模（磁壁）是两次不同的求解，
    漏掉它会让偶模命中奇模结果，Zeven 恒等于 2×Zodd、k 恒 1/3。
    """
    payload = [
        VERSION, sec.kind, getattr(sec, "wall", "odd"),
        round(float(sec.trace.w), 6), round(float(sec.trace.t), 6),
        round(float(sec.gap), 6), round(float(sec.taper), 6), int(refine),
        [[round(float(d.t), 6), round(float(d.er), 6)] for d in (sec.below or [])],
        [[round(float(d.t), 6), round(float(d.er), 6)] for d in (sec.above or [])],
    ]
    return hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def get(key: str):
    try:
        row = _db().execute("select v from kv where k = ?", (key,)).fetchone()
    except Exception:                               # noqa: BLE001  缓存坏了就当没有
        return None
    if not row:
        return None
    try:
        return json.loads(row[0])
    except Exception:                               # noqa: BLE001
        return None


def put(key: str, val: dict) -> None:
    try:
        db = _db()
        db.execute("insert or replace into kv (k, v) values (?, ?)",
                   (key, json.dumps(val, separators=(",", ":"))))
        db.commit()
    except Exception:                               # noqa: BLE001  写不进去不影响求解
        pass
