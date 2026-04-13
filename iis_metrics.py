"""
Datadog IIS/ASP.NET Metrics Collector — Python
================================================
Reads Windows Performance Counters and sends 11 IIS/ASP.NET metrics
to Datadog every 15 seconds via DogStatsD (UDP port 8125).

Requirements:
  - Python 3.8 or later  (https://www.python.org/downloads/)
  - No extra packages    (uses only built-in socket and subprocess)
  - Windows only         (uses typeperf.exe, built into every Windows Server)

How to run:
  python iis_metrics.py

How to install as a background service:
  See README.md
"""

import socket
import subprocess
import time
import sys

# ─── CONFIGURE THESE ──────────────────────────────────────────────────────────
TAGS     = "env:production,app:your-app,tech:aspnet,tech:iis,collector:python"
INTERVAL = 15        # seconds between metric collections
STATSD   = ("127.0.0.1", 8125)   # Datadog Agent DogStatsD address
# ──────────────────────────────────────────────────────────────────────────────


def send_gauge(metric, value):
    """Send one metric to Datadog via DogStatsD UDP."""
    payload = "{}:{}|g|#{}".format(metric, value, TAGS)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(payload.encode("utf-8"), STATSD)
        s.close()
    except Exception as e:
        sys.stderr.write("UDP send error [{}]: {}\n".format(metric, e))


def read_counter(counter_path):
    """
    Read one Windows Performance Counter using typeperf.exe.
    typeperf is a built-in Windows tool — no installation needed.
    Returns a float value, or None if the counter is unavailable.
    """
    try:
        result = subprocess.run(
            ["typeperf", counter_path, "-sc", "1"],
            capture_output=True, text=True, timeout=15
        )
        for line in result.stdout.splitlines():
            # typeperf output looks like:  "2026-04-13 07:42:57.000","150.000000"
            # Skip the header line that starts with "(PDH..."
            if "," in line and not line.startswith('"(PDH'):
                parts = line.strip().split(",")
                if len(parts) >= 2:
                    val_str = parts[-1].strip().strip('"')
                    if val_str.strip():
                        try:
                            return float(val_str)
                        except ValueError:
                            pass
        return None
    except Exception as e:
        sys.stderr.write("Counter read error [{}]: {}\n".format(counter_path, e))
        return None


def collect():
    """Read all 11 counters and send them to Datadog."""

    # ── ASP.NET v4 counters ────────────────────────────────────────────────────
    aspnet_counters = [
        ("aspnet.requests.current",      "\\ASP.NET v4.0.30319\\Requests Current"),
        ("aspnet.requests.queued",        "\\ASP.NET v4.0.30319\\Requests Queued"),
        ("aspnet.requests.rejected",      "\\ASP.NET v4.0.30319\\Requests Rejected"),
        ("aspnet.request.execution_time", "\\ASP.NET v4.0.30319\\Request Execution Time"),
        ("aspnet.request.wait_time",      "\\ASP.NET v4.0.30319\\Request Wait Time"),
        ("aspnet.requests.in_queue",      "\\ASP.NET v4.0.30319\\Requests In Native Queue"),
    ]
    for metric, path in aspnet_counters:
        v = read_counter(path)
        if v is not None:
            send_gauge(metric, v)

    # ── IIS Web Service counters ───────────────────────────────────────────────
    # _Total means all IIS sites combined
    iis_counters = [
        ("iis.connections.current", "\\Web Service(_Total)\\Current Connections"),
        ("iis.requests.get",        "\\Web Service(_Total)\\Total Get Requests"),
        ("iis.requests.post",       "\\Web Service(_Total)\\Total Post Requests"),
    ]
    for metric, path in iis_counters:
        v = read_counter(path)
        if v is not None:
            send_gauge(metric, v)

    # ── w3wp IIS worker process ────────────────────────────────────────────────
    # There can be multiple w3wp instances (one per app pool).
    # We sum all of them: w3wp, w3wp#1, w3wp#2 ... w3wp#7
    w3wp_cpu = 0.0
    w3wp_mem = 0.0
    found    = False
    for i in range(8):
        inst = "w3wp" if i == 0 else "w3wp#{}".format(i)
        cpu  = read_counter("\\Process({})\\% Processor Time".format(inst))
        mem  = read_counter("\\Process({})\\Working Set".format(inst))
        if cpu is not None:
            w3wp_cpu += cpu
            w3wp_mem += (mem or 0.0)
            found = True
    if found:
        send_gauge("w3wp.cpu_pct",      w3wp_cpu)
        send_gauge("w3wp.memory_bytes", w3wp_mem)


if __name__ == "__main__":
    sys.stdout.write("Datadog IIS metrics collector starting\n")
    sys.stdout.write("Sending to {}:{} every {}s\n".format(STATSD[0], STATSD[1], INTERVAL))
    sys.stdout.flush()

    while True:
        try:
            collect()
        except Exception as e:
            sys.stderr.write("Unexpected error in collect(): {}\n".format(e))
        time.sleep(INTERVAL)
