"""Configuration: YAML defaults + database overrides (from the dashboard) + environment secrets."""
from __future__ import annotations

import copy
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "channel.yaml"


def _load_dotenv(path: Path):
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if v and k not in os.environ:
            os.environ[k] = v


_load_dotenv(ROOT / ".env")


def data_dir() -> Path:
    p = Path(os.environ.get("YTAUTO_DATA_DIR", "data"))
    if not p.is_absolute():
        p = ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def secret(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def save_secret(name: str, value: str):
    """Persist a secret obtained at runtime (e.g. the YouTube refresh token from the dashboard OAuth flow)
    to <data_dir>/secrets.env with owner-only permissions. Never written to the repository."""
    path = data_dir() / "secrets.env"
    lines = [ln for ln in (path.read_text().splitlines() if path.exists() else []) if not ln.startswith(name + "=")]
    lines.append(f"{name}={value}")
    path.write_text("\n".join(lines) + "\n")
    os.chmod(path, 0o600)
    os.environ[name] = value


@lru_cache(maxsize=1)
def _yaml() -> dict:
    return yaml.safe_load(CONFIG_FILE.read_text())


def _deep_merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    """Effective config = YAML merged with overrides saved from the dashboard."""
    cfg = _yaml()
    try:
        from . import db
        overrides = db.get_setting("config_overrides", {})
        if overrides:
            cfg = _deep_merge(cfg, overrides)
    except Exception:
        pass
    return cfg


def get(path: str, default: Any = None) -> Any:
    cur: Any = load()
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def set_override(path: str, value: Any):
    from . import db
    overrides = db.get_setting("config_overrides", {})
    cur = overrides
    parts = path.split(".")
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value
    db.set_setting("config_overrides", overrides)
    db.log_decision("settings", f"{path} = {json.dumps(value)}", {"path": path, "value": value})


_load_dotenv(data_dir() / "secrets.env")


_GUN = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def local_time(iso: str | None, with_us: bool = False) -> str:
    """A UTC ISO time as the owner reads it: '10.12.2026 Perşembe 23:00' (Türkiye by default),
    optionally followed by the audience time ('ABD Doğu 15:00')."""
    if not iso:
        return "-"
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    try:
        dt = datetime.fromisoformat(str(iso))
    except ValueError:
        return str(iso)[:16]
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    o = dt.astimezone(ZoneInfo(get("channel.timezone_owner", "Europe/Istanbul")))
    out = f"{o:%d.%m.%Y} {_GUN[o.weekday()]} {o:%H:%M}"
    if with_us:
        a = dt.astimezone(ZoneInfo(get("channel.timezone_audience", "America/New_York")))
        out += f" Türkiye saati (ABD Doğu {a:%H:%M})"
    return out
