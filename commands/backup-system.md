---
description: Manage backups (create, restore, list, verify)
---

# Backup System Command

Manage system backups using the `backup_system.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's backup management tool.

**Architecture**:
- The **tool** handles backup creation, restoration, and verification
- You **read the tool's output** to understand backup status
- You **DO NOT** run tar/rsync directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: create, restore, list, verify
   - Source/destination paths
   - Options: --compress, --incremental, --retention

2. **Invoke the backup_system.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/backup_system.py <action> [paths] [OPTIONS]
   ```

3. **Read the output** and report backup status

## Examples

**Create a backup**:
```
User: /backup-system create /var/www /backup/www

Run: python3 ./skills/system-admin/scripts/backup_system.py create /var/www /backup/www
Report backup created with size and checksum
```

**Restore from backup**:
```
User: /backup-system restore /backup/www-2026-01-03.tar.gz /var/www

Run: python3 ./skills/system-admin/scripts/backup_system.py restore /backup/www-2026-01-03.tar.gz /var/www
Report files restored
```

**List available backups**:
```
User: /backup-system list /backup

Run: python3 ./skills/system-admin/scripts/backup_system.py list /backup
Show all backups with dates and sizes
```

**Verify backup integrity**:
```
User: /backup-system verify /backup/www-2026-01-03.tar.gz

Run: python3 ./skills/system-admin/scripts/backup_system.py verify /backup/www-2026-01-03.tar.gz
Check backup integrity and report status
```

## Supported Actions

- `create` - Create new backup
- `restore` - Restore from backup
- `list` - List available backups
- `verify` - Verify backup integrity
- `cleanup` - Remove old backups per retention policy

## Options

- `--compress` - Enable compression (gzip)
- `--incremental` - Only backup changed files
- `--retention <days>` - Keep backups for N days
- `--exclude <pattern>` - Exclude files matching pattern
- `--dry-run` - Preview without creating backup

## Important Reminders

- Always verify backups after creation
- Test restore process regularly
- Use `--incremental` for large directories
- Store backups on separate storage
