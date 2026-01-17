---
description: Add a new host to the inventory
---

# Add Host Command

Add a new host to the system inventory at `context/hosts/{hostname}/`.

## How This Command Works

This command orchestrates the `host-management` skill to add hosts to the inventory.

**Architecture**:
- The **skill's tool** creates all directories and state files
- You **read the tool's JSON output** to understand what was created
- You **DO NOT** create files directly - let the tool manage state

## Workflow

1. **Gather information from user or $ARGUMENTS**:
   - Hostname (required)
   - IP address (optional)
   - SSH username (optional)
   - Whether to gather facts automatically (optional)

2. **Invoke the host-management skill's add-host.sh tool**:
   ```bash
   ./skills/host-management/tools/add-host.sh --hostname <name> [--ip <address>] [--ssh-user <user>] [--gather-facts]
   ```

3. **Read the JSON output from the tool** to see:
   - Success/failure status
   - Path to created host directory
   - Files that were created
   - Whether facts were gathered

4. **Report to the user**:
   - If successful: confirm host was added and show the path
   - If failed: explain the error from the tool's output
   - Optionally read `context/hosts/{hostname}/facts.json` to show initial state

## Examples

**Example 1: Basic host addition**
```
User: /add-host webserver01

1. Run: ./skills/host-management/tools/add-host.sh --hostname webserver01
2. Read JSON output
3. Report: "Added webserver01 to inventory at context/hosts/webserver01"
```

**Example 2: Host with connection details**
```
User: /add-host dbserver --ip 192.168.1.20 --ssh-user admin

1. Run: ./skills/host-management/tools/add-host.sh --hostname dbserver --ip 192.168.1.20 --ssh-user admin
2. Read JSON output
3. Report: "Added dbserver (192.168.1.20) to inventory"
```

**Example 3: Host with fact gathering**
```
User: /add-host appserver --ip 10.0.1.5 --ssh-user deploy --gather-facts

1. Run: ./skills/host-management/tools/add-host.sh --hostname appserver --ip 10.0.1.5 --ssh-user deploy --gather-facts
2. Read JSON output (check "facts_gathered": true/false)
3. Read context/hosts/appserver/facts.json to show discovered facts
4. Report: "Added appserver with system facts: Ubuntu 22.04, x86_64"
```

## Important Reminders

- **NEVER create host directories or JSON files directly**
- **ALWAYS use the skill's tool for state management**
- **READ the tool's output to understand what happened**
- **Let the tool handle all file creation and data population**

This ensures data integrity and prevents errors from manual LLM translation of data.
