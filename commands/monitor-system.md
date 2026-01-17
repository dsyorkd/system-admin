---
description: Monitor system resources (CPU, memory, disk, network, load)
---

# Monitor System Command

Monitor system resources using the `monitor_system.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's monitoring tool.

**Architecture**:
- The **tool** gathers system metrics and returns structured output
- You **read the tool's output** to understand resource usage
- You **DO NOT** run system commands directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Resource type: --all, --cpu, --memory, --disk, --network, --load
   - Thresholds: --cpu-threshold, --memory-threshold
   - Output format: --output json/csv

2. **Invoke the monitor_system.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/monitor_system.py [OPTIONS]
   ```

3. **Read the output** and report to user with any alerts

## Examples

**Check all resources**:
```
User: /monitor-system

Run: python3 ./skills/system-admin/scripts/monitor_system.py --all
Report CPU, memory, disk, network, and load status
```

**Check memory with threshold**:
```
User: /monitor-system memory --threshold 80

Run: python3 ./skills/system-admin/scripts/monitor_system.py --memory --memory-threshold 80
Report memory usage and alert if above 80%
```

**Get JSON output for parsing**:
```
User: /monitor-system --json

Run: python3 ./skills/system-admin/scripts/monitor_system.py --all --output json
Return structured JSON data
```

**Check disk usage**:
```
User: /monitor-system disk

Run: python3 ./skills/system-admin/scripts/monitor_system.py --disk
Report disk usage per partition
```

## Metrics Monitored

- **CPU**: Usage percentage, per-core stats
- **Memory**: Used, available, swap usage
- **Disk**: Per-partition usage, available space
- **Network**: Interface stats, I/O rates
- **Load**: 1/5/15 minute load averages

## Important Reminders

- Use `--all` for comprehensive system health check
- Set thresholds to trigger alerts for high usage
- Use `--output json` for machine-readable output
- Combine with cron or watch for continuous monitoring
