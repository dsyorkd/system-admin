---
description: Manage processes (list, kill, monitor, analyze)
---

# Process Management Command

Manage system processes using the `process_management.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's process management tool.

**Architecture**:
- The **tool** monitors and manages system processes
- You **read the tool's output** to understand process status
- You **DO NOT** run ps/kill directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: list, kill, top, find, tree
   - Target: PID, process name, user
   - Options: --user, --sort, --limit

2. **Invoke the process_management.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/process_management.py <action> [OPTIONS]
   ```

3. **Read the output** and report process information

## Examples

**List all processes**:
```
User: /process-management list

Run: python3 ./skills/system-admin/scripts/process_management.py list
Show all processes with CPU/memory usage
```

**Find process by name**:
```
User: /process-management find nginx

Run: python3 ./skills/system-admin/scripts/process_management.py find nginx
Show all nginx processes
```

**Kill a process**:
```
User: /process-management kill 12345

Run: python3 ./skills/system-admin/scripts/process_management.py kill 12345
Terminate process and report status
```

**Top CPU consumers**:
```
User: /process-management top --sort cpu --limit 10

Run: python3 ./skills/system-admin/scripts/process_management.py top --sort cpu --limit 10
Show top 10 CPU-consuming processes
```

**Show process tree**:
```
User: /process-management tree

Run: python3 ./skills/system-admin/scripts/process_management.py tree
Display process hierarchy
```

## Supported Actions

- `list` - List all processes
- `find` - Find processes by name
- `kill` - Terminate a process
- `top` - Show top resource consumers
- `tree` - Show process tree
- `info` - Detailed process info

## Options

- `--user <user>` - Filter by user
- `--sort cpu|memory` - Sort by resource
- `--limit <N>` - Limit output to N processes
- `--signal <SIG>` - Signal to send (default: TERM)

## Important Reminders

- Use `find` before `kill` to verify PID
- Use SIGKILL (-9) only as last resort
- Check process owner before killing
- Some processes require root to kill
