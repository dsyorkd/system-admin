---
description: Track installed software and packages
---

# Software Inventory Command

Track installed software using the `software_inventory.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's software inventory tool.

**Architecture**:
- The **tool** scans and reports installed software
- You **read the tool's output** to understand what's installed
- You **DO NOT** query package managers directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: list, search, outdated, vulnerabilities
   - Options: --format, --filter

2. **Invoke the software_inventory.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/software_inventory.py <action> [OPTIONS]
   ```

3. **Read the output** and report software status

## Examples

**List all packages**:
```
User: /software-inventory list

Run: python3 ./skills/system-admin/scripts/software_inventory.py list
Show all installed packages
```

**Search for package**:
```
User: /software-inventory search nginx

Run: python3 ./skills/system-admin/scripts/software_inventory.py search nginx
Find packages matching 'nginx'
```

**List outdated packages**:
```
User: /software-inventory outdated

Run: python3 ./skills/system-admin/scripts/software_inventory.py outdated
Show packages with available updates
```

**Check for vulnerabilities**:
```
User: /software-inventory vulnerabilities

Run: python3 ./skills/system-admin/scripts/software_inventory.py vulnerabilities
Report packages with known CVEs
```

**Export inventory**:
```
User: /software-inventory list --format json > inventory.json

Run: python3 ./skills/system-admin/scripts/software_inventory.py list --format json
Export full inventory as JSON
```

## Supported Actions

- `list` - List all installed packages
- `search` - Search for packages
- `outdated` - Show packages needing updates
- `vulnerabilities` - Check for security issues
- `export` - Export inventory to file

## Options

- `--format json|csv|text` - Output format
- `--filter <pattern>` - Filter by name
- `--details` - Include version and description

## Important Reminders

- Run `outdated` regularly for security
- Check `vulnerabilities` before deployments
- Export inventory for compliance audits
- Compare inventories across systems
