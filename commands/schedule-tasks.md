---
description: Manage scheduled tasks and cron jobs
---

# Schedule Tasks Command

Manage scheduled tasks using the `schedule_tasks.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's task scheduling tool.

**Architecture**:
- The **tool** manages cron jobs and scheduled tasks
- You **read the tool's output** to understand current schedules
- You **DO NOT** edit crontab directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: list, add, remove, enable, disable
   - Schedule expression and command
   - Options: --user, --name

2. **Invoke the schedule_tasks.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/schedule_tasks.py <action> [OPTIONS]
   ```

3. **Read the output** and report task status

## Examples

**List all cron jobs**:
```
User: /schedule-tasks list

Run: python3 ./skills/system-admin/scripts/schedule_tasks.py list
Show all scheduled tasks
```

**Add a daily backup job**:
```
User: /schedule-tasks add --schedule "0 2 * * *" --command "/opt/backup.sh" --name daily-backup

Run: python3 ./skills/system-admin/scripts/schedule_tasks.py add --schedule "0 2 * * *" --command "/opt/backup.sh" --name daily-backup
Report job added
```

**Remove a job**:
```
User: /schedule-tasks remove --name daily-backup

Run: python3 ./skills/system-admin/scripts/schedule_tasks.py remove --name daily-backup
Report job removed
```

**List jobs for specific user**:
```
User: /schedule-tasks list --user www-data

Run: python3 ./skills/system-admin/scripts/schedule_tasks.py list --user www-data
Show cron jobs for www-data user
```

## Supported Actions

- `list` - List scheduled tasks
- `add` - Add new cron job
- `remove` - Remove cron job
- `enable` - Enable a disabled job
- `disable` - Disable a job

## Options

- `--schedule <cron>` - Cron schedule expression
- `--command <cmd>` - Command to run
- `--name <name>` - Job identifier
- `--user <user>` - User to run as

## Cron Schedule Format

```
* * * * *
│ │ │ │ └── Day of week (0-7)
│ │ │ └──── Month (1-12)
│ │ └────── Day of month (1-31)
│ └──────── Hour (0-23)
└────────── Minute (0-59)
```

## Important Reminders

- Use descriptive names for jobs
- Test commands manually before scheduling
- Check logs for job execution status
- Use absolute paths in commands
