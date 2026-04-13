# Datadog IIS Monitoring with Python

Collect IIS and ASP.NET performance metrics from a Windows Server and send them to Datadog automatically — **without changing your application code**.

This script reads Windows built-in performance counters and sends 11 metrics to Datadog every 15 seconds.

---

## What metrics you will see in Datadog

| Metric | What it shows |
|---|---|
| `aspnet.requests.current` | Requests being processed right now |
| `aspnet.requests.queued` | Requests waiting to be processed |
| `aspnet.requests.rejected` | Requests dropped because the queue was full |
| `aspnet.requests.in_queue` | Requests in the Windows kernel queue |
| `aspnet.request.execution_time` | Average time to process a request (ms) |
| `aspnet.request.wait_time` | Average time a request waits before starting (ms) |
| `iis.connections.current` | Active HTTP connections right now |
| `iis.requests.get` | Total GET requests served |
| `iis.requests.post` | Total POST requests served |
| `w3wp.cpu_pct` | CPU % used by the IIS worker process |
| `w3wp.memory_bytes` | Memory used by the IIS worker process |

---

## How it works

```
IIS / ASP.NET  (your existing app — nothing changes)
      |
      | Windows collects performance data automatically
      v
 iis_metrics.py  ← this script (runs every 15 seconds)
      |
      | UDP → 127.0.0.1:8125
      v
 Datadog Agent  (already on your server)
      |
      | HTTPS
      v
 Datadog
```

---

## Before you start

Make sure you have:

- [ ] Windows Server 2016, 2019, or 2022
- [ ] IIS installed and running
- [ ] Datadog Agent 7 installed on the same server
- [ ] PowerShell open as Administrator

> **Note:** This works when `infrastructure_mode: basic` is set in `datadog.yaml`.
> That mode blocks native integrations but DogStatsD (UDP port 8125) still works — which is exactly what this script uses.

---

## Step 1 — Open PowerShell as Administrator

Click **Start** → type `PowerShell` → right-click **Windows PowerShell** → click **Run as administrator**.

Run all commands from this guide in that window.

---

## Step 2 — Confirm the Datadog Agent is ready

```powershell
netstat -an | findstr ":8125"
```

You should see this line:
```
UDP    127.0.0.1:8125    *:*
```

This confirms the Datadog Agent is listening for metrics.

**If nothing appears**, restart the Agent:
```powershell
Restart-Service datadogagent
```
Then run the `netstat` command again.

---

## Step 3 — Create a folder for the script

```powershell
New-Item -ItemType Directory -Path "C:\DatadogMetrics" -Force
```

---

## Step 4 — Install Python

Check if Python is already installed:
```powershell
python --version
```

If you see `Python 3.x.x` — skip to Step 5.

If you get an error, install Python now:
```powershell
# Download the Python installer
Invoke-WebRequest `
    -Uri "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe" `
    -OutFile "C:\DatadogMetrics\python-installer.exe"

# Install silently for all users
Start-Process "C:\DatadogMetrics\python-installer.exe" `
    -ArgumentList "/quiet InstallAllUsers=1 PrependPath=1 TargetDir=C:\Python311" `
    -Wait

# Confirm
C:\Python311\python.exe --version
```

Expected output: `Python 3.11.9`

---

## Step 5 — Download the script

```powershell
Invoke-WebRequest `
    -Uri "https://raw.githubusercontent.com/eranrh86/datadog-iis-python/main/iis_metrics.py" `
    -OutFile "C:\DatadogMetrics\iis_metrics.py"
```

---

## Step 6 — Set your tags

Open the script in Notepad:
```powershell
notepad C:\DatadogMetrics\iis_metrics.py
```

Find this line near the top and change it to match your environment:
```python
TAGS = "env:production,app:your-app,tech:aspnet,tech:iis,collector:python"
```

For example:
```python
TAGS = "env:production,app:my-website,tech:aspnet,tech:iis,collector:python"
```

Save and close Notepad.

**What are tags?**
Tags let you filter and group metrics in Datadog. `env` identifies your environment (production, staging, etc.) and `app` identifies which application these metrics belong to.

---

## Step 7 — Test the script manually (optional but recommended)

Run the script once to see if it works before setting it up as a background task:
```powershell
C:\Python311\python.exe C:\DatadogMetrics\iis_metrics.py
```

You should see output like:
```
Datadog IIS metrics collector starting
Sending to 127.0.0.1:8125 every 15s
```

If you see that — it is working. Press `Ctrl+C` to stop. Now go to Datadog → Metrics Explorer and search for `iis.requests.get` — it should appear within 30 seconds.

---

## Step 8 — Install as a Scheduled Task (runs automatically)

This installs the script as a background task that starts automatically when the server boots:

```powershell
$action   = New-ScheduledTaskAction `
                -Execute "C:\Python311\python.exe" `
                -Argument "C:\DatadogMetrics\iis_metrics.py"

$trigger  = New-ScheduledTaskTrigger -AtStartup

$settings = New-ScheduledTaskSettingsSet `
                -ExecutionTimeLimit 0 `
                -RestartCount 3 `
                -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask `
    -TaskName "Datadog-IIS-Python" `
    -Action $action `
    -Trigger $trigger `
    -RunLevel Highest `
    -User "SYSTEM" `
    -Settings $settings `
    -Force

# Start it now (don't wait for reboot)
Start-ScheduledTask -TaskName "Datadog-IIS-Python"
```

---

## Step 9 — Confirm it is running

```powershell
(Get-ScheduledTask -TaskName "Datadog-IIS-Python").State
```

Expected output: `Running`

---

## Step 10 — Validate metrics in Datadog

1. Go to [app.datadoghq.com/metric/explorer](https://app.datadoghq.com/metric/explorer)
2. Search for `aspnet.requests.current`
3. All 11 metrics should appear within **30–60 seconds**

**Quick test** — send one metric manually to confirm the pipeline works end to end:
```powershell
C:\Python311\python.exe -c "
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.sendto(b'iis.healthcheck:1|g|#env:production', ('127.0.0.1', 8125))
s.close()
print('Test metric sent')
"
```

Search for `iis.healthcheck` in Metrics Explorer — if it appears, the full pipeline is working.

---

## Day-to-day

### Stop the collector
```powershell
Stop-ScheduledTask -TaskName "Datadog-IIS-Python"
```

### Start the collector
```powershell
Start-ScheduledTask -TaskName "Datadog-IIS-Python"
```

### Restart the collector
```powershell
Stop-ScheduledTask -TaskName "Datadog-IIS-Python"
Start-ScheduledTask -TaskName "Datadog-IIS-Python"
```

### Update tags or settings
```powershell
# 1. Stop
Stop-ScheduledTask -TaskName "Datadog-IIS-Python"

# 2. Edit the script
notepad C:\DatadogMetrics\iis_metrics.py

# 3. Start again
Start-ScheduledTask -TaskName "Datadog-IIS-Python"
```

### Remove everything
```powershell
Stop-ScheduledTask -TaskName "Datadog-IIS-Python" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "Datadog-IIS-Python" -Confirm:$false
Remove-Item "C:\DatadogMetrics" -Recurse -Force
```

---

## Troubleshooting

### No metrics appear in Datadog after 2 minutes

**Check 1 — Is DogStatsD listening?**
```powershell
netstat -an | findstr ":8125"
```
Must show `UDP 127.0.0.1:8125 *:*`.
If not: `Restart-Service datadogagent`

**Check 2 — Is the task running?**
```powershell
(Get-ScheduledTask -TaskName "Datadog-IIS-Python").State
```
Must show `Running`. If not: `Start-ScheduledTask -TaskName "Datadog-IIS-Python"`

**Check 3 — Does the pipeline work at all?**
Run the Quick test from Step 10. If `iis.healthcheck` appears in Datadog, the DogStatsD pipeline is fine and the issue is with reading performance counters.

---

### `w3wp.cpu_pct` and `w3wp.memory_bytes` show no data

IIS shuts down the `w3wp.exe` worker process after **20 minutes of no traffic** (the default idle timeout). When w3wp is not running, there is nothing to measure.

**Fix** — send some requests to restart the worker:
```powershell
1..10 | ForEach-Object {
    Invoke-WebRequest http://localhost/ -UseBasicParsing | Out-Null
}
```
Metrics will resume within 15 seconds.

**Prevent it in production** — open IIS Manager:
`Application Pools` → right-click your pool → `Advanced Settings` → set **Idle Time-out (minutes)** to `0`

---

### Python not found

If `C:\Python311\python.exe` does not exist, re-run the install command from Step 4.

If Python was installed to a different path, find it:
```powershell
Get-Command python | Select-Object Source
```
Then update the Scheduled Task action to use that path.

---

### ASP.NET counters show no data

The `aspnet.*` counters require at least one ASP.NET 4.x application to be deployed and have received at least one request. If your site is static HTML or uses a different .NET version, these counters may not be populated. The `iis.*` and `w3wp.*` counters will still work.

---

## Files

| File | Purpose |
|---|---|
| `iis_metrics.py` | The metrics collector — edit `TAGS` at the top to customize |
| `C:\DatadogMetrics\iis_metrics.py` | Where the script lives on the server |
