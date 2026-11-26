---
name: windows-pc-diagnostics
description: >-
  Run a read-only local Windows PC health and hardware diagnostics check (CPU, memory,
  storage space & disk health, battery, Windows security, update history, GPU, and system info)
  using only Python standard library and Windows PowerShell 5.1. Use this skill when the user
  asks to inspect their Windows PC status, check why their PC is slow, verify disk/memory/battery
  health, or diagnose local system issues without installing third-party tools or modifying settings.
---

# Windows PC Diagnostics

Perform a safe, read-only local diagnostics snapshot of a Windows 10/11 PC and summarize actionable findings.

## Safety & Design Guarantees

- **Read-only**: Never downloads, uploads, cleans files, changes system settings, or elevates to Administrator.
- **Zero external dependencies**: Uses only Python 3.10+ standard library and built-in Windows PowerShell 5.1.
- **Timeout-isolated sections**: Each diagnostic probe runs in an isolated PowerShell job with a timeout, so stalled WMI/CIM queries never hang the run.
- **No silent stale fallback**: Every run writes to a fresh temporary directory; failed or cancelled runs never masquerade as fresh results.
- **Privacy-by-design**: Does **not** collect hostnames, usernames, IP/MAC addresses, Windows product keys, process command-line arguments, executable file paths, or Windows Event Log message bodies. Exception messages that might contain local user paths are intentionally omitted.

## Usage

### 1. Run a fresh diagnostic check

Execute [pc_diagnose.py](./scripts/pc_diagnose.py):

```powershell
python <SKILL_DIR>/scripts/pc_diagnose.py
```

### 2. Useful options

- **JSON output** (for structured parsing or saving):
  ```powershell
  python <SKILL_DIR>/scripts/pc_diagnose.py --format json
  ```
- **Save report to a specific directory** (instead of `%LOCALAPPDATA%\PC_Health_App\reports`):
  ```powershell
  python <SKILL_DIR>/scripts/pc_diagnose.py --output-dir ./pc_reports
  ```
- **Analyze an existing `PC_Report.json`** without re-running PowerShell probes:
  ```powershell
  python <SKILL_DIR>/scripts/pc_diagnose.py --from-json path/to/PC_Report.json
  ```
- **Custom timeout** (default: 300 seconds):
  ```powershell
  python <SKILL_DIR>/scripts/pc_diagnose.py --timeout 180
  ```

## How to Present Results to the User

1. Lead with the top-level **Summary** (`headline` and `body`) and any prioritized **Recommended Actions** (e.g., backup warning if disk health is flagged, low battery, disabled Defender features, low disk space, high CPU/memory).
2. Summarize the three primary indicators: **CPU load**, **Memory availability**, and **Storage capacity**.
3. Mention any sections reported as `未確認` (unverified) transparently—never guess values that PowerShell could not retrieve due to permissions or hardware differences.
4. For details on what each probe measures and its limitations, consult [CHECK_NOTES.txt](./references/CHECK_NOTES.txt).

## Validation

- Confirm exit code is `0` and the output includes a non-empty `Measured at` timestamp.
- If PowerShell probes fail or return `未確認` across all sections inside a restricted sandbox, inform the user that running outside the sandbox (or directly on the host PowerShell) is required to query Windows CIM/WMI counters.
