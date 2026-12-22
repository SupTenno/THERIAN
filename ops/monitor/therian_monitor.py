#!/usr/bin/env python3
"""One-shot Paper monitor: RCON TPS/MSPT, process memory, new plugin errors and webhook alerts."""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen


class MonitorError(RuntimeError):
    pass


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        chunk = sock.recv(size - len(chunks))
        if not chunk:
            raise MonitorError("RCON connection closed before the full packet arrived")
        chunks.extend(chunk)
    return bytes(chunks)


def _send_packet(sock: socket.socket, request_id: int, packet_type: int, body: str) -> None:
    payload = struct.pack("<ii", request_id, packet_type) + body.encode("utf-8") + b"\0\0"
    sock.sendall(struct.pack("<i", len(payload)) + payload)


def _read_packet(sock: socket.socket) -> tuple[int, int, str]:
    length = struct.unpack("<i", _recv_exact(sock, 4))[0]
    if length < 10 or length > 65536:
        raise MonitorError(f"Invalid RCON packet length: {length}")
    payload = _recv_exact(sock, length)
    request_id, packet_type = struct.unpack("<ii", payload[:8])
    return request_id, packet_type, payload[8:-2].decode("utf-8", "replace")


class RconClient:
    def __init__(self, host: str, port: int, password: str, timeout: float = 4.0):
        self.host, self.port, self.password, self.timeout = host, port, password, timeout

    def command(self, command: str) -> str:
        with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            _send_packet(sock, 1, 3, self.password)
            auth_id, _, _ = _read_packet(sock)
            if auth_id == -1:
                raise MonitorError("Paper RCON authentication failed")
            _send_packet(sock, 2, 2, command)
            for _ in range(4):
                response_id, _, response = _read_packet(sock)
                if response_id == 2:
                    return response
            raise MonitorError(f"RCON did not return a response for command: {command}")


def _metric_values(label: str, text: str) -> list[float]:
    match = re.search(
        rf"\b{re.escape(label)}\b[^:\n]*:\s*"
        r"([0-9]+(?:\.[0-9]+)?(?:\s*,\s*[0-9]+(?:\.[0-9]+)?){0,2})",
        text,
        re.IGNORECASE,
    )
    if not match:
        raise MonitorError(f"Could not parse {label} from Paper response")
    return [float(value.strip()) for value in match.group(1).split(",")]


def _parse_mspt_1m(text: str) -> float:
    # Paper 1.21.11 reports avg/min/max triples for 5s, 10s and 1m.
    paper_match = re.search(
        r"Server tick times\s*\(avg/min/max\)\s*from last 5s, 10s, 1m:\s*(.+)",
        text,
        re.IGNORECASE,
    )
    if paper_match:
        windows = re.findall(
            r"([0-9]+(?:\.[0-9]+)?)\s*/\s*"
            r"([0-9]+(?:\.[0-9]+)?)\s*/\s*"
            r"([0-9]+(?:\.[0-9]+)?)",
            paper_match.group(1),
        )
        if len(windows) == 3:
            return float(windows[-1][0])

    # Older Paper forks and monitoring wrappers may label the three windows directly.
    try:
        return _metric_values("MSPT", text)[0]
    except MonitorError:
        average_match = re.search(
            r"Average tick:\s*([0-9]+(?:\.[0-9]+)?)ms,\s*"
            r"([0-9]+(?:\.[0-9]+)?)ms,\s*"
            r"([0-9]+(?:\.[0-9]+)?)ms",
            text,
            re.IGNORECASE,
        )
        if average_match:
            return float(average_match.group(3))
        raise MonitorError("Could not parse one-minute MSPT from Paper response")


def parse_paper_metrics(tps_response: str, mspt_response: str) -> dict[str, float]:
    tps_values = _metric_values("TPS", tps_response)
    mspt_1m = _parse_mspt_1m(mspt_response)
    return {"tps_1m": tps_values[0], "mspt_1m": mspt_1m}


def read_process_memory_mb(pid: int) -> float:
    if pid <= 0:
        raise MonitorError("Paper PID must be positive")
    proc_status = Path(f"/proc/{pid}/status")
    if proc_status.is_file():
        for line in proc_status.read_text(encoding="ascii", errors="replace").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024.0
        raise MonitorError(f"VmRSS is unavailable for PID {pid}")

    if os.name == "nt":
        command = [
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            f"(Get-Process -Id {pid} -ErrorAction Stop).WorkingSet64",
        ]
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=5)
        return int(result.stdout.strip()) / (1024.0 * 1024.0)

    result = subprocess.run(
        ["ps", "-o", "rss=", "-p", str(pid)],
        check=True, capture_output=True, text=True, timeout=5,
    )
    value = result.stdout.strip()
    if not value:
        raise MonitorError(f"Process {pid} was not found")
    return int(value) / 1024.0


def read_new_error_count(log_path: Path, state_path: Path) -> int:
    """Count only newly appended ERROR/SEVERE/FATAL/Exception lines; never sends log contents."""
    if not log_path.is_file():
        raise MonitorError(f"Paper log not found: {log_path}")
    info = log_path.stat()
    state = {}
    if state_path.is_file():
        try:
            loaded = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                state = loaded
        except (OSError, json.JSONDecodeError):
            state = {}
    state_valid = (
        type(state.get("offset")) is int
        and state.get("offset", -1) >= 0
        and "inode" in state
    )
    # A corrupt state file is treated like a first run to avoid replaying the
    # entire historical log as a burst of fresh critical alerts.
    first_run = not state_valid
    same_file = state.get("inode") == getattr(info, "st_ino", 0)
    offset = info.st_size if first_run else (state["offset"] if same_file else 0)
    if offset > info.st_size:
        offset = 0
    with log_path.open("rb") as stream:
        stream.seek(offset)
        new_data = stream.read()
        new_offset = stream.tell()
    patterns = re.compile(rb"\b(ERROR|SEVERE|FATAL)\b|\b[A-Za-z0-9_.]+Exception\b")
    count = sum(1 for line in new_data.splitlines() if patterns.search(line))
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({
        "inode": getattr(info, "st_ino", 0),
        "offset": new_offset,
        "log": log_path.name,
    }) + "\n", encoding="utf-8")
    return count


def evaluate(metrics: dict[str, float], memory_mb: float, new_errors: int,
             min_tps: float, max_mspt: float, max_memory_mb: float) -> list[str]:
    alerts = []
    if metrics["tps_1m"] < min_tps:
        alerts.append(f"TPS below threshold: {metrics['tps_1m']:.2f} < {min_tps:.2f}")
    if metrics["mspt_1m"] > max_mspt:
        alerts.append(f"MSPT above threshold: {metrics['mspt_1m']:.2f} > {max_mspt:.2f}")
    if memory_mb > max_memory_mb:
        alerts.append(f"Paper RSS above threshold: {memory_mb:.0f} MiB > {max_memory_mb:.0f} MiB")
    if new_errors:
        alerts.append(f"New plugin/server error lines: {new_errors}")
    return alerts


def send_alert(webhook_url: str, message: str, timeout: float = 8.0) -> None:
    payload = json.dumps({"content": message, "text": message}).encode("utf-8")
    request = Request(
        webhook_url, data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "THERIAN-Monitor/1.0"},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        if response.status < 200 or response.status >= 300:
            raise MonitorError(f"Alert webhook returned HTTP {response.status}")


def run(args: argparse.Namespace) -> int:
    password = os.environ.get(args.rcon_password_env)
    if not password:
        raise MonitorError(f"RCON password environment variable {args.rcon_password_env} is not set")
    rcon = RconClient(args.rcon_host, args.rcon_port, password)
    metrics = parse_paper_metrics(rcon.command(args.tps_command), rcon.command(args.mspt_command))
    pid_text = args.pid_file.read_text(encoding="ascii").strip()
    if not pid_text.isdigit():
        raise MonitorError("Paper PID file must contain one positive integer")
    memory_mb = read_process_memory_mb(int(pid_text))
    new_errors = read_new_error_count(args.log_file, args.state_file)
    alerts = evaluate(metrics, memory_mb, new_errors, args.min_tps, args.max_mspt, args.max_memory_mb)
    report = {
        "status": "critical" if alerts else "healthy",
        "tps_1m": metrics["tps_1m"],
        "mspt_1m": metrics["mspt_1m"],
        "process_rss_mb": round(memory_mb, 1),
        "new_error_lines": new_errors,
        "alerts": alerts,
    }
    print(json.dumps(report, ensure_ascii=False))
    if alerts:
        webhook = os.environ.get(args.webhook_env)
        if not webhook:
            raise MonitorError(f"Alert webhook environment variable {args.webhook_env} is not set")
        send_alert(webhook, "THERIAN server alert\n" + "\n".join(alerts))
        # A delivered threshold alert is a successful monitoring run. Non-zero
        # exit is reserved for monitor failures and is handled by systemd OnFailure.
        return 0
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rcon-host", default="127.0.0.1")
    parser.add_argument("--rcon-port", type=int, default=25575)
    parser.add_argument("--rcon-password-env", default="THERIAN_RCON_PASSWORD")
    parser.add_argument("--webhook-env", default="THERIAN_ALERT_WEBHOOK")
    parser.add_argument("--tps-command", default="tps")
    parser.add_argument("--mspt-command", default="mspt")
    parser.add_argument("--pid-file", type=Path, required=True)
    parser.add_argument("--log-file", type=Path, required=True)
    parser.add_argument("--state-file", type=Path, required=True)
    parser.add_argument("--min-tps", type=float, default=18.0)
    parser.add_argument("--max-mspt", type=float, default=50.0)
    parser.add_argument("--max-memory-mb", type=float, default=8192.0)
    return parser


def main() -> int:
    try:
        return run(build_parser().parse_args())
    except (MonitorError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"THERIAN monitor error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
