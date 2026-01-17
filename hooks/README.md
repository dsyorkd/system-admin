# System Admin Hooks

This directory contains hooks for the system-admin plugin that inject system context before skill execution and capture learnings after conversations end.

## Hook Configuration

The `hooks.json` file configures hooks that run at specific lifecycle points:

### SkillInvoke Hook

Triggers before the `system-admin` skill runs, injecting current system state as context.

```json
{
  "filter": {
    "skill": "system-admin"
  },
  "hooks": [
    {
      "type": "script",
      "script": "./inject-system-context.sh",
      "inject": "prepend"
    }
  ]
}
```

## Scripts

### inject-system-context.sh

Gathers comprehensive system information including:
- Operating system details (OS type, version, kernel, architecture)
- CPU information
- Memory status
- Disk usage
- Network configuration
- Active services (systemd/launchctl)
- Accumulated context from the `context/` directory

**Cross-platform support:**
- macOS (Darwin)
- Linux (various distributions)

**Features:**
- Gracefully handles missing commands
- Safely reads context files with defaults
- Formats output for Claude consumption
- Works without requiring sudo/root privileges

## Context Directory

The `../context/` directory stores accumulated knowledge that persists across skill invocations:

### system-facts.json
Stores discovered facts about the system (empty initially).

Example:
```json
{
  "webserver": "nginx",
  "database": "postgresql-14",
  "firewall": "ufw"
}
```

### user-preferences.json
Stores user preferences for system administration tasks (empty initially).

Example:
```json
{
  "preferred_package_manager": "apt",
  "auto_restart_services": false,
  "backup_configs": true
}
```

### command-results.json
Caches results from recent command executions (empty initially).

Example:
```json
{
  "last_service_check": {
    "timestamp": "2026-01-03T18:00:00Z",
    "failed_services": ["service1", "service2"]
  }
}
```

### domain-knowledge.md
Freeform markdown documentation for system-specific knowledge.

## Usage

The hook system automatically activates when you invoke the system-admin skill. The injected context appears before the skill's main prompt, providing Claude with current system state.

### Testing

Test the inject-system-context.sh script manually:

```bash
./inject-system-context.sh
```

### Customization

You can add custom context by editing the files in the `context/` directory:

```bash
# Add a system fact
echo '{"webserver": "nginx"}' > ../context/system-facts.json

# Add domain knowledge
echo "## Important Notes" >> ../context/domain-knowledge.md
echo "The nginx config is in /etc/nginx/" >> ../context/domain-knowledge.md
```

## Dependencies

The inject-system-context.sh script uses standard POSIX utilities available on macOS and Linux:
- `uname` - System information
- `uptime` - System uptime
- `df` - Disk usage
- `ifconfig` or `ip` - Network configuration
- `systemctl` or `launchctl` - Service management
- `jq` (optional) - JSON formatting

All dependencies are handled gracefully if missing.

---

## Learning System (ConversationEnd Hook)

The system-admin skill includes an automatic learning system that captures knowledge at the end of conversations. This helps build a persistent knowledge base that improves future sessions.

### How It Works

When a conversation using the system-admin skill ends:

1. **Analysis Phase** - A prompt hook analyzes the entire conversation to extract:
   - **System Facts**: OS details, services, network config, packages, configurations
   - **Domain Knowledge**: Patterns, troubleshooting approaches, system quirks
   - **User Preferences**: Preferred tools, workflows, naming conventions
   - **Command Results**: Successful commands, error resolutions, diagnostics

2. **Merging Phase** - `update-skill-context.sh` intelligently merges new learnings:
   - Deep merges JSON objects (preserves existing data)
   - Appends to markdown with deduplication
   - Updates timestamps
   - Maintains command history (last 100 entries)

3. **Regeneration Phase** - `regenerate-skill-context.sh` updates SKILL.md:
   - Preserves original skill description
   - Appends "System-Specific Context" section
   - Includes all learned knowledge
   - Adds metadata and timestamps

### Architecture

```
Conversation End
       ↓
ConversationEnd Prompt Hook (analyzes session, outputs JSON)
       ↓
update-skill-context.sh (merges with existing context)
       ↓
regenerate-skill-context.sh (updates SKILL.md)
```

### Learning Scripts

#### update-skill-context.sh

Merges new learnings with existing context files using intelligent algorithms:

- **JSON Merging**: Deep merge for objects, unique append for arrays
- **Markdown Appending**: Timestamped sections with deduplication
- **Command History**: Ring buffer (keeps last 100 entries)
- **Atomic Updates**: Uses temp files and atomic moves

Usage:
```bash
echo '{"system_facts": {...}, "domain_knowledge": [...]}' | ./update-skill-context.sh
```

#### regenerate-skill-context.sh

Rebuilds SKILL.md with current context:

- Preserves original skill description
- Adds "System-Specific Context" section
- Includes system facts, preferences, domain knowledge
- Formats data readably with code blocks

Usage:
```bash
./regenerate-skill-context.sh
```

### Learned Context Files

The learning system updates these files in `../context/`:

#### system-facts.json

Structured system information:
```json
{
  "metadata": {
    "version": "1.0.0",
    "last_updated": "2024-01-03 12:34:56"
  },
  "os": {"type": "darwin", "version": "25.0.0"},
  "services": {"nginx": {"status": "running"}},
  "network": {"hostname": "server-01"},
  "packages": {"jq": "1.6"},
  "configurations": {"firewall": "ufw enabled"},
  "custom": {
    "command_history": [
      {"command": "...", "result": "...", "timestamp": "..."}
    ]
  }
}
```

#### domain-knowledge.md

Timestamped insights and patterns:
```markdown
# Domain Knowledge

## Learned Patterns and Practices

---

### 2024-01-03 12:34:56

When troubleshooting nginx, always check both error log and systemctl status.

---

### 2024-01-03 14:22:10

Custom backup script runs daily at 2 AM, retention is 7 days.
```

#### user-preferences.json

User workflow preferences:
```json
{
  "metadata": {"version": "1.0.0", "last_updated": "..."},
  "preferred_tools": ["vim", "htop"],
  "workflow_preferences": {"backup_before_changes": true},
  "naming_conventions": {"services": "kebab-case"},
  "coding_style": {"shell": "bash strict mode"}
}
```

### Benefits

- **Continuous Learning**: Knowledge accumulates over time
- **Better Context**: Future sessions have learned information
- **Data Preservation**: Intelligent merging prevents data loss
- **Reduced Repetition**: System remembers previous discoveries

### Manual Testing

Test the learning system:

```bash
# Create test input
cat > /tmp/test-learning.json <<'EOF'
{
  "system_facts": {
    "os": {"type": "darwin", "version": "25.0.0"},
    "services": {"nginx": {"status": "running"}}
  },
  "domain_knowledge": [
    "Always check nginx error logs before restarting"
  ],
  "user_preferences": {
    "preferred_tools": ["vim", "htop"]
  }
}
EOF

# Run the update
cat /tmp/test-learning.json | ./update-skill-context.sh

# View results
cat ../context/system-facts.json
cat ../context/domain-knowledge.md
cat ../skills/system-admin/SKILL.md
```

### Troubleshooting Learning System

**Context not updating:**
```bash
# Check script permissions
ls -la *.sh
# Should show -rwxr-xr-x

# Fix if needed
chmod +x update-skill-context.sh regenerate-skill-context.sh
```

**jq not found:**
```bash
# macOS
brew install jq

# Linux
sudo apt-get install jq  # Ubuntu/Debian
sudo yum install jq      # RHEL/CentOS
```

**Manual regeneration:**
```bash
./regenerate-skill-context.sh
```

### Security Considerations

The learning system may capture sensitive information:

- IP addresses and hostnames
- Service configurations
- Command outputs

**Recommended practices:**
```bash
# Restrict context file permissions
chmod 600 ../context/*.json ../context/*.md

# Add to .gitignore if needed
echo "context/" >> ../.gitignore
```

### Dependencies (Learning System)

- **jq** - Required for JSON processing
- **bash 4.0+** - Modern bash features
- Standard POSIX utilities (sed, grep, mv, etc.)
