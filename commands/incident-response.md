---
description: Handle security incidents (collect evidence, analyze, contain)
---

# Incident Response Command

Handle security incidents using the `incident_response.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's incident response tool.

**Architecture**:
- The **tool** collects evidence and performs incident handling
- You **read the tool's output** to understand incident status
- You **DO NOT** run forensic commands directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Action: collect, analyze, contain, report
   - Target: host, user, process, network
   - Options: --output-dir, --preserve-evidence

2. **Invoke the incident_response.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/incident_response.py <action> [OPTIONS]
   ```

3. **Read the output** and guide incident handling

## Examples

**Collect system evidence**:
```
User: /incident-response collect --output-dir /tmp/evidence

Run: python3 ./skills/system-admin/scripts/incident_response.py collect --output-dir /tmp/evidence
Report collected artifacts (logs, processes, connections)
```

**Analyze suspicious process**:
```
User: /incident-response analyze --pid 12345

Run: python3 ./skills/system-admin/scripts/incident_response.py analyze --pid 12345
Report process details, open files, network connections
```

**Contain compromised user**:
```
User: /incident-response contain --user suspicious_user

Run: python3 ./skills/system-admin/scripts/incident_response.py contain --user suspicious_user
Lock account, kill sessions, report actions taken
```

**Generate incident report**:
```
User: /incident-response report --incident-id INC-001

Run: python3 ./skills/system-admin/scripts/incident_response.py report --incident-id INC-001
Generate timeline and findings report
```

## Supported Actions

- `collect` - Gather system evidence
- `analyze` - Analyze suspicious activity
- `contain` - Isolate threat
- `report` - Generate incident report
- `snapshot` - Create system state snapshot

## Evidence Collected

- Running processes and open files
- Network connections and listening ports
- Recent logins and authentication logs
- Modified files and timestamps
- System logs and audit trails

## Important Reminders

- Preserve evidence before making changes
- Document all actions taken
- Use `--preserve-evidence` to maintain chain of custody
- Coordinate with security team before containment
