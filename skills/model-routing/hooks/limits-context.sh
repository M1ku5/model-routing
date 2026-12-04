#!/usr/bin/env bash
# Hook Claude Code (SessionStart, UserPromptSubmit, PostToolUse po Agent/delegate_task).
# Jedna linia kontekstu: limity subskrypcji z migawek T3 (~/.t3/caches/<dostawca>.json), tempo
# zużycia tygodnia i routing z docs/agents/routing/routing.json (skill model-routing) z korektą
# według tempa. Brak plików lub błąd → milczy, nigdy nie blokuje.
# Szablon ze skilla model-routing; projekt trzyma kopię w tools/hooks/limits-context.sh.
set -uo pipefail
input=$(cat 2>/dev/null || true)
root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
python3 -I - "$HOME/.t3/caches" "$root/docs/agents/routing/routing.json" "$input" <<'PY' || exit 0
import json, os, sys
from datetime import datetime, timezone

caches, routing_path, raw = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    event = json.loads(raw).get("hook_event_name") or "UserPromptSubmit"
except Exception:
    event = "UserPromptSubmit"
now = datetime.now(timezone.utc)
try:
    routing = json.load(open(routing_path))
except Exception:
    sys.exit(0)

lim = {"week_block": 85, "session_no_parallel": 80, "session_block": 100, **(routing.get("limits") or {})}
pace_cfg = routing.get("pace") or {}
subs = routing.get("subscriptions") or {}
providers = list(subs) or ["claudeAgent", "codex"]


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def read(provider):
    try:
        u = json.load(open(os.path.join(caches, provider + ".json"))).get("usageLimits") or {}
    except Exception:
        return None
    ses = [w for w in u.get("windows", []) if w.get("kind") == "session"]
    wk = [w for w in u.get("windows", []) if w.get("kind") == "weekly"]
    st = {"session": max((w.get("usedPercent") or 0 for w in ses), default=None),
          "week": max((w.get("usedPercent") or 0 for w in wk), default=None), "elapsed": None}
    main = max(wk, key=lambda w: w.get("usedPercent") or 0) if wk else None
    try:
        dur = main["windowDurationMins"] * 60
        left = (ts(main["resetsAt"]) - now).total_seconds()
        st["elapsed"] = max(0.0, min(100.0, 100 * (dur - left) / dur))
    except Exception:
        pass
    try:
        st["age"] = int((now - ts(u["checkedAt"])).total_seconds() // 60)
    except Exception:
        st["age"] = None
    return st


def desc(c):
    m = c["model"].replace("claude-", "").replace("gpt-", "GPT-")
    return f"{m} {c['effort']}" if c.get("effort") else m


parts, adjust, blocked = [], [], []
for p in providers:
    st = read(p)
    if st is None:
        parts.append(f"{p}: brak migawki")
        blocked.append(p)
        continue
    f = lambda v: "?" if v is None else f"{v:.0f}%"
    line = f"{p} sesja {f(st['session'])}, tydz. {f(st['week'])}"
    mode = None
    if st["elapsed"] is not None and st["week"] is not None:
        line += f" przy {st['elapsed']:.0f}% tygodnia"
        slack = st["elapsed"] - st["week"]
        if slack >= pace_cfg.get("headroom_points", 1e9):
            mode = "headroom"
        elif -slack >= pace_cfg.get("tight_points", 1e9):
            mode = "tight"
    if (st["week"] or 0) > lim["week_block"] or (st["session"] or 0) >= lim["session_block"]:
        blocked.append(p)
        line += " → ZABLOKOWANY (bez nowych delegacji)"
    elif (st["session"] or 0) > lim["session_no_parallel"]:
        line += " → bez równoległych zadań"
        mode = mode or "tight"
    if mode:
        ch = (pace_cfg.get(mode) or {}).get(p) or {}
        if ch:
            label = "zapas → podnieś" if mode == "headroom" else "ciasno → obniż"
            adjust.append(f"{p} {label}: " + ", ".join(f"{k} → {desc(c)}" for k, c in ch.items()))
    parts.append(line)

msg = "Limity: " + "; ".join(parts) + f". Routing ({(routing.get('snapshot_fetched_at') or '?')[:10]}): {routing.get('summary', '?')}."
if adjust:
    msg += " Korekta według tempa: " + "; ".join(adjust) + "."
if blocked:
    msg += f" Zablokowani: {', '.join(blocked)} — używaj zapasu z innej rodziny; obaj zablokowani → zapisz stan i handoff."
print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": msg}}, ensure_ascii=False))
PY
