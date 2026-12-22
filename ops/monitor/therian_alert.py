#!/usr/bin/env python3
"""Send a short operational alert to the configured webhook without exposing secrets."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ops.monitor.therian_monitor import MonitorError, send_alert


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--message", required=True)
    parser.add_argument("--webhook-env", default="THERIAN_ALERT_WEBHOOK")
    args = parser.parse_args()
    webhook = os.environ.get(args.webhook_env)
    if not webhook:
        print(f"Missing webhook environment variable {args.webhook_env}", file=sys.stderr)
        return 2
    try:
        send_alert(webhook, "THERIAN operations failure\n" + args.message)
        return 0
    except (MonitorError, OSError) as exc:
        print(f"Could not send THERIAN alert: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
