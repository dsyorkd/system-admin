---
description: Update system packages and apply security patches
---

# Update System Command

Update system packages using the `update_system.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's system update tool.

**Architecture**:
- The **tool** manages package updates and returns structured output
- You **read the tool's output** to understand what was updated
- You **DO NOT** run apt/yum directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Mode: --check, --security-only, --full
   - Options: --dry-run, --reboot-if-needed

2. **Invoke the update_system.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/update_system.py [OPTIONS]
   ```

3. **Read the output** and report updates applied

## Examples

**Check for available updates**:
```
User: /update-system --check

Run: python3 ./skills/system-admin/scripts/update_system.py --check
List available updates without installing
```

**Apply security updates only**:
```
User: /update-system --security-only

Run: python3 ./skills/system-admin/scripts/update_system.py --security-only
Apply only security patches
```

**Full system update**:
```
User: /update-system

Run: python3 ./skills/system-admin/scripts/update_system.py --full
Apply all available updates
```

**Dry run to preview**:
```
User: /update-system --dry-run

Run: python3 ./skills/system-admin/scripts/update_system.py --full --dry-run
Show what would be updated without making changes
```

## Options

- `--check` - List available updates only
- `--security-only` - Apply security patches only
- `--full` - Apply all updates
- `--dry-run` - Preview without applying
- `--reboot-if-needed` - Reboot after kernel updates
- `--yes` - Skip confirmation prompts

## Important Reminders

- Always use `--check` first to review pending updates
- Use `--security-only` for minimal-risk updates
- Use `--dry-run` before `--full` on production systems
- Some updates may require a reboot to take effect
