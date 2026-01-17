---
description: Manage user accounts (create, delete, modify, list)
---

# Manage Users Command

Manage Linux user accounts using the `manage_users.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's user management tool.

**Architecture**:
- The **tool** executes user management commands and returns structured output
- You **read the tool's output** to understand the result
- You **DO NOT** run useradd/usermod directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: create, delete, modify, list
   - Username
   - Options: --groups, --shell, --home, --keep-home

2. **Invoke the manage_users.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/manage_users.py <action> [username] [OPTIONS]
   ```

3. **Read the output** and report to user

## Examples

**Create a new user**:
```
User: /manage-users create alice --groups sudo,docker

Run: python3 ./skills/system-admin/scripts/manage_users.py create alice --groups sudo,docker
Report user created with group memberships
```

**List all users**:
```
User: /manage-users list

Run: python3 ./skills/system-admin/scripts/manage_users.py list
Display user list
```

**Delete user (keep home)**:
```
User: /manage-users delete bob --keep-home

Run: python3 ./skills/system-admin/scripts/manage_users.py delete bob --keep-home
Report user deleted, home directory preserved
```

**Modify user groups**:
```
User: /manage-users modify alice --groups sudo,docker,developers

Run: python3 ./skills/system-admin/scripts/manage_users.py modify alice --groups sudo,docker,developers
Report updated group memberships
```

## Supported Actions

- `create` - Create new user account
- `delete` - Delete user account
- `modify` - Modify existing user
- `list` - List all users

## Options

- `--groups <group1,group2>` - Set group memberships
- `--shell <path>` - Set login shell
- `--home <path>` - Set home directory
- `--keep-home` - Keep home directory on delete
- `--no-create-home` - Don't create home directory

## Important Reminders

- User creation typically requires root/sudo
- Use `--keep-home` when deleting to preserve user data
- Always verify group names exist before adding
