---
description: Manage disks (usage, partitions, cleanup, mount)
---

# Disk Management Command

Manage disk storage using the `disk_management.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's disk management tool.

**Architecture**:
- The **tool** provides disk information and performs operations
- You **read the tool's output** to understand disk status
- You **DO NOT** run df/lsblk directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: usage, partitions, cleanup, mount, unmount
   - Target path or device
   - Options: --threshold, --dry-run

2. **Invoke the disk_management.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/disk_management.py <action> [OPTIONS]
   ```

3. **Read the output** and report disk information

## Examples

**Check disk usage**:
```
User: /disk-management usage

Run: python3 ./skills/system-admin/scripts/disk_management.py usage
Report usage per partition with percentages
```

**List partitions**:
```
User: /disk-management partitions

Run: python3 ./skills/system-admin/scripts/disk_management.py partitions
Show all partitions with sizes and mount points
```

**Cleanup old files**:
```
User: /disk-management cleanup /var/log --days 30

Run: python3 ./skills/system-admin/scripts/disk_management.py cleanup /var/log --days 30
Remove files older than 30 days and report space freed
```

**Find large files**:
```
User: /disk-management find-large /home --size 100M

Run: python3 ./skills/system-admin/scripts/disk_management.py find-large /home --size 100M
List files larger than 100MB
```

## Supported Actions

- `usage` - Show disk usage summary
- `partitions` - List all partitions
- `cleanup` - Remove old files
- `find-large` - Find large files
- `mount` - Mount a filesystem
- `unmount` - Unmount a filesystem

## Options

- `--threshold <percent>` - Alert if usage above threshold
- `--days <N>` - Target files older than N days
- `--size <size>` - Size threshold (e.g., 100M, 1G)
- `--dry-run` - Preview cleanup without deleting

## Important Reminders

- Always use `--dry-run` before cleanup
- Check what's using space before deleting
- Mount operations require root
- Never cleanup system directories without review
