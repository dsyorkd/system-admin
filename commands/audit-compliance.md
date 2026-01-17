---
description: Run security compliance audits (CIS, PCI-DSS, HIPAA)
---

# Audit Compliance Command

Run security compliance audits using the `audit_compliance.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's compliance auditing tool.

**Architecture**:
- The **tool** runs security checks and generates compliance reports
- You **read the tool's output** to understand compliance status
- You **DO NOT** run security checks directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Framework: cis, pci-dss, hipaa, all
   - Options: --severity-threshold, --output-format, --report-dir

2. **Invoke the audit_compliance.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/audit_compliance.py --framework <framework> [OPTIONS]
   ```

3. **Read the output** and report compliance status with remediation guidance

## Examples

**Run CIS benchmark audit**:
```
User: /audit-compliance cis

Run: python3 ./skills/system-admin/scripts/audit_compliance.py --framework cis
Report compliance score and failed checks
```

**Run PCI-DSS audit with HTML report**:
```
User: /audit-compliance pci-dss --html

Run: python3 ./skills/system-admin/scripts/audit_compliance.py --framework pci-dss --output-format html --report-dir /tmp
Report findings and provide link to HTML report
```

**Run all frameworks, high severity only**:
```
User: /audit-compliance all --severity high

Run: python3 ./skills/system-admin/scripts/audit_compliance.py --framework all --severity-threshold high
Report critical and high severity findings only
```

**Dry run to preview checks**:
```
User: /audit-compliance cis --dry-run

Run: python3 ./skills/system-admin/scripts/audit_compliance.py --framework cis --dry-run
List checks that would run without executing
```

## Supported Frameworks

- `cis` - CIS Benchmarks for Linux
- `pci-dss` - Payment Card Industry Data Security Standard
- `hipaa` - HIPAA Security Rule baselines
- `all` - Run all frameworks

## Severity Levels

- `critical` - Must fix immediately
- `high` - Should fix soon
- `medium` - Recommended to fix
- `low` - Nice to have
- `info` - Informational only

## Output Formats

- `json` - Machine-readable JSON
- `html` - Human-readable HTML report
- `text` - Plain text summary

## Important Reminders

- Run with `--dry-run` first to preview checks
- Use `--severity-threshold high` for focused remediation
- HTML reports include detailed remediation guidance
- Some checks require root privileges
