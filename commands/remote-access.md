---
description: Configure remote access (SSH settings, keys, access controls)
---

# Remote Access Command

Configure remote access using the `remote_access.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's remote access configuration tool.

**Architecture**:
- The **tool** manages SSH and remote access settings
- You **read the tool's output** to understand current configuration
- You **DO NOT** edit sshd_config directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: configure, harden, add-key, remove-key, status
   - Options: settings to change, user, key file

2. **Invoke the remote_access.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/remote_access.py <action> [OPTIONS]
   ```

3. **Read the output** and report configuration changes

## Examples

**Check SSH status**:
```
User: /remote-access status

Run: python3 ./skills/system-admin/scripts/remote_access.py status
Report SSH configuration and security status
```

**Harden SSH configuration**:
```
User: /remote-access harden

Run: python3 ./skills/system-admin/scripts/remote_access.py harden
Apply security best practices and report changes
```

**Add SSH key for user**:
```
User: /remote-access add-key --user alice --key-file /tmp/alice.pub

Run: python3 ./skills/system-admin/scripts/remote_access.py add-key --user alice --key-file /tmp/alice.pub
Add public key to user's authorized_keys
```

**Configure specific setting**:
```
User: /remote-access configure --disable-root-login

Run: python3 ./skills/system-admin/scripts/remote_access.py configure --disable-root-login
Disable root login and restart SSH
```

## Supported Actions

- `status` - Show current SSH configuration
- `harden` - Apply security hardening
- `configure` - Change specific settings
- `add-key` - Add SSH public key
- `remove-key` - Remove SSH public key

## Hardening Options

- Disable root login
- Disable password authentication
- Set MaxAuthTries
- Enable key-only authentication
- Configure allowed users/groups

## Important Reminders

- Always keep a backup session when changing SSH config
- Test new configuration before closing current session
- Use `--dry-run` to preview changes
- Keep at least one way to access the system
