# Multi-System Context Architecture

This directory implements a scalable, intelligent learning system for managing thousands of systems with dynamic context loading and pattern recognition.

## Architecture Overview

The learning system operates in three modes with per-host context storage and cross-system intelligence:

```
context/
├── hosts/              # Per-system learning (scales to thousands)
├── patterns/           # Cross-system intelligence
├── fleet/              # Aggregate analytics
└── meta/               # Index and configuration
```

## Directory Structure

### `/hosts/` - Per-Host Context

Each managed system has its own directory with isolated context:

```
hosts/
├── localhost/
│   ├── facts.json          # OS, services, network, packages
│   ├── issues.json         # Problems encountered
│   ├── commands.json       # Command history
│   └── health-history.json # Resource trends
├── web01.example.com/
│   └── [same structure]
└── db01.example.com/
    └── [same structure]
```

**Schema: facts.json**
```json
{
  "hostname": "web01",
  "fqdn": "web01.example.com",
  "last_updated": "2026-01-04T00:00:00Z",
  "os": {
    "type": "linux",
    "version": "22.04",
    "kernel": "5.15.0",
    "architecture": "x86_64",
    "distribution": "ubuntu"
  },
  "services": {
    "nginx": {
      "status": "active",
      "port": 80,
      "config_path": "/etc/nginx/nginx.conf",
      "version": "1.24.0"
    }
  },
  "packages": {
    "nginx": {
      "version": "1.24.0",
      "installed": true,
      "vulnerabilities": 0
    }
  }
}
```

**Schema: issues.json**
```json
{
  "hostname": "web01",
  "issues": [
    {
      "signature": "abc123...",
      "service": "nginx",
      "description": "Worker process crashed with SIGSEGV",
      "severity": "high",
      "timestamp": "2026-01-03T10:30:00Z",
      "resolved": false
    }
  ],
  "resolved": [...]
}
```

**Schema: commands.json**
```json
{
  "hostname": "web01",
  "commands": [
    {
      "command": "systemctl restart nginx",
      "exit_code": 0,
      "output": "...",
      "timestamp": "2026-01-03T10:35:00Z"
    }
  ]
}
```

### `/patterns/` - Cross-System Intelligence

Pattern recognition analyzes all hosts to detect recurring issues:

**recurring-issues.json** - Issues affecting 3+ hosts
```json
{
  "patterns": [
    {
      "error_signature": "nginx_worker_sigsegv",
      "affected_hosts": ["web01", "web02", "web03"],
      "count": 5,
      "first_seen": "2026-01-01T00:00:00Z",
      "severity": "high",
      "resolutions": ["downgrade to 1.23.4", "disable custom module"]
    }
  ]
}
```

**common-fixes.json** - Solutions with >70% success rate
```json
{
  "fixes": [
    {
      "solution": "Increase worker_processes to match CPU cores",
      "issue_pattern": "high_cpu_nginx",
      "success_rate": 0.85,
      "applied_count": 12,
      "affected_hosts": ["web01", "web02", ...]
    }
  ]
}
```

**anti-patterns.json** - Approaches that consistently fail
```json
{
  "anti_patterns": [
    {
      "command": "service nginx reload",
      "failure_count": 8,
      "affected_hosts": ["web03", "web04"],
      "common_errors": ["command not found"]
    }
  ]
}
```

**vulnerability-tracking.json** - Security issues across fleet
```json
{
  "vulnerabilities": [
    {
      "package": "openssl",
      "version": "1.1.1f",
      "vulnerability_count": 3,
      "affected_hosts": ["web01", "web02", "db01"],
      "severity": "critical"
    }
  ]
}
```

### `/fleet/` - Aggregate Analytics

Fleet-wide inventory and drift detection:

**service-inventory.json** - All services across all hosts
```json
{
  "services": {
    "nginx": ["web01", "web02", "web03"],
    "postgresql": ["db01", "db02"],
    "redis": ["cache01", "cache02"]
  },
  "summary": {
    "total_hosts": 10,
    "unique_services": 15
  }
}
```

**drift-detection.json** - Hosts deviating from baseline
```json
{
  "drifts": [
    {
      "hostname": "web05",
      "config": "nginx worker_processes",
      "expected": "4",
      "actual": "1",
      "impact": "high"
    }
  ]
}
```

### `/meta/` - Index and Configuration

**host-index.json** - Quick lookup of all managed hosts
```json
{
  "hosts": {
    "web01": {
      "fqdn": "web01.example.com",
      "first_seen": "2026-01-01T00:00:00Z",
      "tags": ["production", "web"],
      "active": true
    }
  }
}
```

**pattern-triggers.json** - When to inject pattern context
```json
{
  "triggers": {
    "nginx_crashes": {
      "keywords": ["nginx", "crash", "segfault"],
      "load_patterns": ["recurring-issues"],
      "load_hosts": "affected"
    }
  }
}
```

## Operating Modes

### Mode 1: Single-System (Default)

**When**: User targets a specific host

**Context Loaded**:
- Target host's facts.json (~2KB)
- Recent issues from that host (last 7 days)
- Recent successful commands (last 5)

**Token Usage**: ~3-5KB (highly efficient)

**Example**:
```
User: /system-admin check nginx on web01

Context: Only web01's data
```

### Mode 2: Fleet Operations

**When**: User uses `--fleet` or mentions "all hosts"

**Context Loaded**:
- Host index summary
- Service inventory summary
- Top recurring issues (top 5)
- Configuration drift summary

**Token Usage**: ~15-20KB

**Example**:
```
User: /system-admin --fleet show service inventory

Context: Aggregated data from all hosts
```

### Mode 3: Troubleshooting

**When**: Keywords like "troubleshoot", "debug", "multiple hosts"

**Context Loaded** (jq-filtered):
- Hosts with matching issues
- Known patterns for this issue
- Recommended fixes with success rates

**Token Usage**: ~10-15KB (filtered by issue)

**Example**:
```
User: /system-admin troubleshoot nginx crashes

Context: Only nginx-related issues from affected hosts
```

## Data Flow

### Session Start

1. `detect-target.sh` parses user request
   - Extracts hostname, mode, issue keywords
   - Returns JSON with target info

2. `inject-system-context-v2.sh` loads context
   - Calls jq-filters.sh functions
   - Loads only relevant data based on mode
   - Outputs formatted context (< 20KB)

### Session End

1. Learning hook extracts session knowledge
   - System facts discovered
   - Issues encountered
   - User preferences observed

2. `update-skill-context.sh` stores per-host data
   - Merges with existing context
   - Updates localhost (or target host)

3. `analyze-patterns.sh` runs asynchronously
   - Finds recurring issues
   - Identifies common fixes
   - Detects anti-patterns

4. `update-fleet-analytics.sh` runs asynchronously
   - Rebuilds service inventory
   - Detects configuration drift

## Scalability

### Token Efficiency

| Mode | Hosts Analyzed | Context Loaded | Token Usage |
|------|----------------|----------------|-------------|
| Single | 1 | 1 host | ~3-5KB |
| Fleet | All | Aggregated summary | ~15-20KB |
| Troubleshoot | Filtered | Matching hosts only | ~10-15KB |

### Storage Efficiency

- Per-host: ~50KB (facts + issues + commands + health)
- 1,000 hosts: ~50MB total
- 10,000 hosts: ~500MB total

### Performance

- **Context injection**: < 100ms (jq filters are fast)
- **Pattern analysis**: < 5s for 1,000 hosts (runs async)
- **Fleet analytics**: < 2s for 1,000 hosts (runs async)

## jq Filters

The `lib/jq-filters.sh` library provides efficient queries:

```bash
# Load recent issues (last 7 days)
filter_recent_issues 7

# Find hosts with specific issue
find_hosts_with_issue "nginx_worker_crash"

# Get hosts with high memory usage
find_high_resource_hosts memory 80

# Load common fixes for an issue
get_common_fixes "nginx"
```

## Pattern Recognition

### Issue Signatures

Issues are identified by hash of `service:error_pattern`:

```bash
# Example: nginx worker crash
signature = md5("nginx:worker process crashed with SIGSEGV")
```

### Pattern Thresholds

- **Recurring issue**: 3+ hosts with same signature
- **Common fix**: >70% success rate
- **Anti-pattern**: <30% success rate
- **Analysis window**: 30 days (configurable)

### Pattern Analysis Triggers

Runs automatically:
- After every session (ConversationEnd hook)
- Asynchronously to not block user

## Best Practices

### Adding New Hosts

Hosts are added automatically when first referenced:

```
User: /system-admin check nginx on newhost.com

→ Creates context/hosts/newhost.com/ directory
→ Populates with session learnings
```

### Capturing Issues

Use `capture-issue.sh` to manually log issues:

```bash
./hooks/capture-issue.sh web01 nginx "Worker crashed" high
```

### Running Pattern Analysis

Manually trigger analysis:

```bash
./hooks/analyze-patterns.sh
```

### Fleet Analytics

Update fleet inventory:

```bash
./hooks/update-fleet-analytics.sh
```

## Migration from Old Structure

Old context files are preserved:
- `system-facts.json` → `hosts/localhost/facts.json`
- `user-preferences.json` → `meta/user-preferences.json` (global)
- `command-results.json` → `hosts/localhost/commands.json`

## Future Enhancements

- **Time-series storage**: Track resource trends over time
- **Predictive analytics**: Forecast issues before they occur
- **Auto-remediation**: Suggest fixes based on patterns
- **Cross-datacenter analysis**: Compare patterns across regions
- **Compliance tracking**: Monitor regulatory compliance across fleet
