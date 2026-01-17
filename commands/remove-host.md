---
description: Remove a host from the inventory
---

# Remove Host Command

Remove a host from the system inventory by deleting its directory at `context/hosts/{hostname}/`.

## How This Command Works

This command orchestrates the `host-management` skill to remove hosts from the inventory.

**Architecture**:
- The **skill's tool** deletes directories and files
- You **read the tool's JSON output** to see what was removed
- You **DO NOT** delete files directly - let the tool manage state

## Workflow

1. **Gather information from user or $ARGUMENTS**:
   - Hostname (required)
   - Whether to create a backup before removal

2. **Invoke the host-management skill's remove-host.sh tool**:
   ```bash
   ./skills/host-management/tools/remove-host.sh --hostname <name> [--backup]
   ```

3. **Read the JSON output from the tool** to see:
   - Success/failure status
   - Path that was removed
   - Number of files removed
   - Backup path if created

4. **Report to the user**:
   - If successful: confirm host was removed
   - Show backup location if created
   - If failed: explain the error from the tool's output

## Examples

**Example 1: Remove host without backup**
```
User: /remove-host oldserver

1. Run: ./skills/host-management/tools/remove-host.sh --hostname oldserver
2. Read JSON output
3. Report: "Removed oldserver from inventory (4 files deleted)"
```

**Example 2: Remove host with backup**
```
User: /remove-host webserver01 --backup

1. Run: ./skills/host-management/tools/remove-host.sh --hostname webserver01 --backup
2. Read JSON output
3. Report: "Removed webserver01 from inventory. Backup saved to context/backups/webserver01_2026-01-05T12:00:00Z.tar.gz"
```

## Important Reminders

- **NEVER delete host directories or files directly**
- **ALWAYS use the skill's tool for state management**
- **READ the tool's output to understand what was removed**
- **Consider using --backup flag for important hosts**

This ensures data integrity and provides recovery options if needed.
