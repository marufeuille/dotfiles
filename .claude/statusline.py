#!/usr/bin/env python3
"""Claude Code statusline.

表示: 🤖: モデル | 🌿 branch | 5h/7d 使用率 | 💰 コスト | ⏱️ 経過時間 | 📅 次の予定

カレンダーは gws CLI で取得し、~/.claude/cache/statusline-calendar.json に
CACHE_TTL_SEC 秒キャッシュする(statusline は高頻度で呼ばれるため毎回は叩かない)。
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

CACHE_FILE = Path.home() / ".claude" / "cache" / "statusline-calendar.json"
CACHE_TTL_SEC = 300
GWS_TIMEOUT_SEC = 5


def get_git_branch(cwd):
    try:
        return subprocess.check_output(
            ["git", "branch", "--show-current"],
            cwd=cwd or None,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).strip()
    except (subprocess.SubprocessError, OSError):
        return ""


def fetch_next_event():
    """gws で直近の予定を1件取得する。失敗時は None。"""
    params = {
        "calendarId": "primary",
        "timeMin": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "maxResults": 1,
        "singleEvents": True,
        "orderBy": "startTime",
    }
    result = subprocess.run(
        ["gws", "calendar", "events", "list", "--params", json.dumps(params)],
        capture_output=True,
        text=True,
        check=True,
        timeout=GWS_TIMEOUT_SEC,
    )
    items = json.loads(result.stdout).get("items", [])
    if not items:
        return None
    event = items[0]
    return {
        "summary": event.get("summary", "タイトルなし"),
        "start": event.get("start", {}),
    }


def get_next_event():
    """キャッシュ済みの予定を返す。TTL 切れなら再取得してキャッシュを更新する。"""
    cache = {}
    try:
        cache = json.loads(CACHE_FILE.read_text())
    except (OSError, ValueError):
        pass

    age = datetime.now(timezone.utc).timestamp() - cache.get("fetched_at", 0)
    if age < CACHE_TTL_SEC:
        return cache.get("event")

    try:
        event = fetch_next_event()
    except (subprocess.SubprocessError, OSError, ValueError):
        # 失敗時は前回の予定を使い回し、TTL 分だけ再試行を遅らせる
        event = cache.get("event")

    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({
            "fetched_at": datetime.now(timezone.utc).timestamp(),
            "event": event,
        }, ensure_ascii=False))
        tmp.replace(CACHE_FILE)
    except OSError:
        pass
    return event


def format_event(event):
    start = event.get("start", {})
    if "dateTime" in start:
        try:
            dt = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00"))
            dt = dt.astimezone()
            today = datetime.now().astimezone().date()
            when = dt.strftime("%H:%M") if dt.date() == today else dt.strftime("%m/%d %H:%M")
        except ValueError:
            when = start["dateTime"][:16].replace("T", " ")
    else:
        when = start.get("date", "")
    return f"📅 {event['summary']} ({when})"


def format_remaining(resets_at):
    """Unix epoch 秒の resets_at から残り時間文字列を返す。無効・過去なら None。"""
    try:
        resets_at = float(resets_at)
    except (TypeError, ValueError):
        return None
    remaining = int(resets_at - datetime.now(timezone.utc).timestamp())
    if remaining <= 0:
        return None
    hours = remaining // 3600
    minutes = (remaining % 3600) // 60
    return f"{hours}h {minutes}min"


def format_five_hour(five_hour):
    """5h 使用率表示。resets_at が未来なら残り時間を括弧付きで付ける。"""
    used = five_hour.get("used_percentage")
    if used is None:
        return None
    remaining = format_remaining(five_hour.get("resets_at"))
    if remaining:
        return f"5h: {used:.0f}% ({remaining})"
    return f"5h: {used:.0f}%"


def build_statusline(data):
    parts = [f"🤖: {data['model']['display_name']}"]

    workspace = data.get("workspace", {}).get("current_dir") or data.get("cwd")
    branch = get_git_branch(workspace)
    if branch:
        parts.append(f"🌿 {branch}")

    rate = data.get("rate_limits") or {}
    five = format_five_hour(rate.get("five_hour") or {})
    if five:
        parts.append(five)
    week = (rate.get("seven_day") or {}).get("used_percentage")
    if week is not None:
        parts.append(f"7d: {week:.0f}%")

    cost = data.get("cost", {}).get("total_cost_usd") or 0
    duration_sec = (data.get("cost", {}).get("total_duration_ms") or 0) // 1000
    parts.append(f"💰 ${cost:.2f}")
    parts.append(f"⏱️ {duration_sec // 60}m {duration_sec % 60}s")

    event = get_next_event()
    if event:
        parts.append(format_event(event))

    return " | ".join(parts)


def main():
    data = json.load(sys.stdin)
    print(build_statusline(data))


if __name__ == "__main__":
    main()
