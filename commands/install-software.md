---
description: Install and manage software packages
---

# Install Software Command

Install software using the `install_software.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's software installation tool.

**Architecture**:
- The **tool** handles package installation across package managers
- You **read the tool's output** to understand installation status
- You **DO NOT** run apt/yum/brew directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: install, remove, info
   - Package name(s)
   - Options: --version, --yes

2. **Invoke the install_software.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/install_software.py <action> <package> [OPTIONS]
   ```

3. **Read the output** and report installation status

## Examples

**Install a package**:
```
User: /install-software install nginx

Run: python3 ./skills/system-admin/scripts/install_software.py install nginx
Report installation success and version
```

**Install specific version**:
```
User: /install-software install nodejs --version 18

Run: python3 ./skills/system-admin/scripts/install_software.py install nodejs --version 18
Install specific version
```

**Remove a package**:
```
User: /install-software remove apache2

Run: python3 ./skills/system-admin/scripts/install_software.py remove apache2
Report package removed
```

**Get package info**:
```
User: /install-software info docker

Run: python3 ./skills/system-admin/scripts/install_software.py info docker
Show package details and dependencies
```

**Install multiple packages**:
```
User: /install-software install nginx postgresql redis

Run: python3 ./skills/system-admin/scripts/install_software.py install nginx postgresql redis
Install multiple packages
```

## Supported Actions

- `install` - Install package(s)
- `remove` - Remove package(s)
- `info` - Show package information
- `search` - Search for packages

## Options

- `--version <ver>` - Specific version
- `--yes` - Skip confirmation
- `--dry-run` - Preview without installing

## Supported Package Managers

- apt (Debian/Ubuntu)
- yum/dnf (RHEL/CentOS)
- brew (macOS)
- pacman (Arch)

## Important Reminders

- Use `info` to check dependencies first
- Use `--dry-run` to preview changes
- Specify version for reproducibility
- Check compatibility before installing
