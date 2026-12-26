#!/usr/bin/env python3
"""在执行端只读监控一个作业，输出 JSON Lines。仅依赖 Python 3 标准库。"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import stat
import time

ALIASES = {"success": "succeeded", "completed": "succeeded", "done": "succeeded",
           "error": "failed", "canceled": "cancelled", "pending": "queued"}
TERMINAL = {"succeeded": 0, "failed": 1, "cancelled": 1}
STATES = {"queued", "running", "paused", "starting", "stopping", *TERMINAL}


def read_status(path):
    """每次只读一个小快照。不解析日志，不回传原始错误或未知字段。"""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return {"state": "unknown", "reason": "not_regular_file"}, None
        with path.open("rb") as f:
            modified = os.fstat(f.fileno()).st_mtime
            raw = f.read(65537)
        if len(raw) > 65536:
            return {"state": "unknown", "reason": "too_large"}, None
        row = json.loads(raw)
    except FileNotFoundError:
        return {"state": "unknown", "reason": "missing"}, None
    except OSError:
        return {"state": "unknown", "reason": "unreadable"}, None
    except (ValueError, RecursionError):
        return {"state": "unknown", "reason": "invalid_json"}, None
    if not isinstance(row, dict):
        return {"state": "unknown", "reason": "invalid_record"}, None
    label = str(row.get("state", row.get("status", ""))).strip().lower()
    state = ALIASES.get(label, label)
    if row.get("error"):
        state = "failed"
    elif not label and row.get("complete") is True:
        state = "succeeded"
    if state not in STATES:
        return {"state": "unknown", "reason": "unknown_state"}, None
    result = {"state": state}
    for key in ("job_id", "stage", "progress"):
        value = row.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            if isinstance(value, float) and not math.isfinite(value):
                continue
            if key == "job_id":
                if len(str(value)) > 128:
                    return {"state": "unknown", "reason": "invalid_job_id"}, None
                result[key] = str(value)
            else:
                result[key] = value[:96] if isinstance(value, str) else value
    return result, modified


def watch(args):
    deadline = time.monotonic() + args.timeout
    job, previous = args.job_id, None
    while True:
        row, modified = read_status(args.path)
        if modified is not None:
            job = job or row.get("job_id")
            if job and row.get("job_id") != job:
                row = {"state": "unknown", "reason": "job_mismatch"}
            elif args.stale_after and row["state"] not in TERMINAL:
                if time.time() - modified >= args.stale_after:
                    row["stale"] = True

        # 阶段、状态、异常或恢复才通知。进度数字和心跳不触发消息。
        key = tuple(row.get(k) for k in ("state", "job_id", "stage", "reason", "stale"))
        remaining = deadline - time.monotonic()
        code = TERMINAL.get(row["state"])
        expired = remaining <= 0 and code is None and not args.once
        if previous != key or expired:
            event = "timeout" if expired else ("snapshot" if previous is None else "change")
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            print(json.dumps(dict(at=now, event=event, **row), separators=(",", ":")), flush=True)
            previous = key
        if code is not None:
            return code
        if row.get("reason") == "job_mismatch":
            return 3
        if args.once:
            return 3 if row["state"] == "unknown" or row.get("stale") else 0
        if expired:
            return 4
        time.sleep(min(args.interval, remaining))


def seconds(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise argparse.ArgumentTypeError("请输入正数秒")
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="""每次运行用独立文件，建议原子替换。
state 取 queued/running/paused/starting/stopping/succeeded/failed/cancelled。
可选 job_id、stage、progress。兼容 status、complete=true 和非空 error。
首条为快照，后续只报状态或阶段变化、异常与恢复。退出码 0 成功或有效单次查询，
1 失败或取消，3 标识不符或查询未知，4 等待超时。监控退出不操作作业。""")
    parser.add_argument("path", type=Path, help="执行端单作业 JSON 文件，最大 64 KiB")
    parser.add_argument("--once", action="store_true", help="只取一次快照")
    parser.add_argument("--job-id", help="校验 job_id，防止误读前一次运行")
    parser.add_argument("--interval", type=seconds, default=30, help="轮询秒数，默认 30")
    parser.add_argument("--timeout", type=seconds, default=3600, help="最长等待秒数，默认 3600")
    parser.add_argument("--stale-after", type=seconds, help="有心跳时才设置，按文件修改时间告警")
    return watch(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
