# System-Admin Learning System

This document provides a high-level overview of the learning system implemented for the system-admin skill.

## Quick Start

The learning system is **fully automatic**. When you end a conversation that used the system-admin skill:

1. The system analyzes what was learned
2. Knowledge is merged into context files
3. SKILL.md is updated with learned context
4. Future sessions benefit from accumulated knowledge

No manual intervention required!

## What Gets Learned

### System Facts
- Operating system details (type, version, kernel, architecture)
- Running services and their configurations
- Network configuration (hostnames, interfaces)
- Installed packages and versions
- System configurations (firewall, cron, etc.)

### Domain Knowledge
- Troubleshooting patterns and approaches
- System-specific quirks and issues
- Integration patterns between services
- Security considerations
- Performance tuning insights

### User Preferences
- Preferred command-line tools
- Workflow preferences (e.g., backup before changes)
- Naming conventions
- Coding/scripting style preferences

### Command Results
- Successful commands and outputs
- Error patterns and their resolutions
- Diagnostic information

## File Structure

```
system-admin/
├── context/                    # Learned knowledge storage
│   ├── system-facts.json       # Structured system info
│   ├── domain-knowledge.md     # Patterns and insights
│   └── user-preferences.json   # User workflow prefs
├── hooks/                      # Learning hooks
│   ├── hooks.json              # Hook configuration
│   ├── update-skill-context.sh # Merge learnings
│   └── regenerate-skill-context.sh # Update SKILL.md
└── skills/system-admin/
    └── SKILL.md                # Skill with learned context
```

## How It Works

### 1. Conversation Ends
When a conversation using system-admin ends, a `ConversationEnd` hook triggers.

### 2. Analysis
A prompt hook analyzes the entire conversation and extracts learnings in JSON format:

```json
{
  "system_facts": {
    "os": {"type": "darwin", "version": "25.0.0"},
    "services": {"nginx": {"status": "running"}}
  },
  "domain_knowledge": [
    "Pattern or insight learned during session"
  ],
  "user_preferences": {
    "preferred_tools": ["vim", "htop"]
  }
}
```

### 3. Merging
`update-skill-context.sh` intelligently merges the new data:

- **Objects**: Deep merge (new fields added, existing preserved)
- **Arrays**: Unique append (no duplicates)
- **Timestamps**: Automatically updated
- **Command History**: Ring buffer (last 100 entries)

### 4. Regeneration
`regenerate-skill-context.sh` rebuilds SKILL.md:

- Preserves original skill description
- Appends "System-Specific Context" section
- Includes all learned knowledge
- Adds metadata and timestamps

## Benefits

### Continuous Improvement
Each conversation makes the system smarter. Knowledge accumulates over time.

### Better Context
Future sessions have access to:
- System configuration details
- Previously discovered issues
- Proven troubleshooting approaches
- Your preferred workflow

### No Data Loss
Intelligent merging ensures existing knowledge isn't overwritten:

```bash
# First session learns:
{"os": {"type": "darwin", "version": "25.0.0"}}

# Second session adds:
{"os": {"architecture": "arm64"}}

# Result (merged):
{"os": {"type": "darwin", "version": "25.0.0", "architecture": "arm64"}}
```

### Reduced Repetition
The system remembers:
- What commands you've run before
- What issues were encountered
- How problems were solved

## Testing

### Test the Learning Flow

```bash
cd /Users/spenceryork/Projects/system-admin/hooks

# Create test data
cat > /tmp/test.json <<'EOF'
{
  "system_facts": {
    "os": {"type": "darwin"},
    "services": {"nginx": {"status": "running"}}
  },
  "domain_knowledge": [
    "Test insight"
  ]
}
EOF

# Run the update
cat /tmp/test.json | ./update-skill-context.sh

# View results
cat ../context/system-facts.json
cat ../skills/system-admin/SKILL.md
```

### Test Merging Behavior

```bash
# Add more data
cat > /tmp/merge-test.json <<'EOF'
{
  "system_facts": {
    "os": {"architecture": "arm64"},
    "network": {"hostname": "server-01"}
  }
}
EOF

# Merge it
cat /tmp/merge-test.json | ./update-skill-context.sh

# Verify merge (should have both os fields)
jq '.os' ../context/system-facts.json
# Expected: {"type": "darwin", "architecture": "arm64"}
```

## Verification

The system was tested and verified to:

1. ✅ Create context directory and initialize files
2. ✅ Merge JSON data without data loss
3. ✅ Append to markdown with deduplication
4. ✅ Update SKILL.md preserving original content
5. ✅ Handle arrays correctly (unique values)
6. ✅ Deep merge nested objects
7. ✅ Maintain command history ring buffer
8. ✅ Update timestamps automatically

## Example Output

After a few sessions, your SKILL.md will contain:

```markdown
## System-Specific Context

### System Facts

**Operating System:**
```json
{
  "type": "darwin",
  "version": "25.0.0",
  "kernel": "Darwin",
  "architecture": "arm64"
}
```

**Services:**
```json
{
  "nginx": {
    "status": "active",
    "port": 80,
    "config": "/etc/nginx/nginx.conf"
  }
}
```

### User Preferences

**Preferred Tools:**
```json
["vim", "htop", "tmux", "curl", "git"]
```

**Workflow Preferences:**
```json
{
  "test_before_deploy": true,
  "backup_before_changes": true
}
```

### Domain Knowledge

---

### 2026-01-03 18:10:20

When troubleshooting nginx, always check both the error log
(/var/log/nginx/error.log) and systemctl status.
```

## Manual Operations

### View Learned Context

```bash
# View all system facts
jq '.' context/system-facts.json

# View domain knowledge
cat context/domain-knowledge.md

# View user preferences
jq '.' context/user-preferences.json
```

### Manually Add Knowledge

```bash
# Add a system fact
jq '.services.custom_app = {"status": "running", "port": 8080}' \
  context/system-facts.json > /tmp/tmp.json && \
  mv /tmp/tmp.json context/system-facts.json

# Regenerate SKILL.md
hooks/regenerate-skill-context.sh
```

### Clear All Context

```bash
# Reset to initial state (use with caution!)
cd context
echo '{}' > system-facts.json
echo '{}' > user-preferences.json
echo '# Domain Knowledge' > domain-knowledge.md

# Regenerate
../hooks/regenerate-skill-context.sh
```

## Security Considerations

### Sensitive Data

The learning system may capture:
- IP addresses and hostnames
- Service configurations
- Command outputs (potentially containing credentials)

### Recommended Practices

```bash
# Restrict context file permissions
chmod 600 context/*.json context/*.md

# Add to .gitignore
echo "context/" >> .gitignore

# Review context files periodically
cat context/system-facts.json | jq '.'
```

### Before Sharing

If you share this repository, review and sanitize:
- `context/system-facts.json` - May contain IPs, hostnames
- `context/domain-knowledge.md` - May reference internal systems
- `context/user-preferences.json` - Generally safe
- `skills/system-admin/SKILL.md` - Contains merged context

## Dependencies

### Required
- **jq** - JSON processing
  - macOS: `brew install jq`
  - Ubuntu/Debian: `apt-get install jq`
  - RHEL/CentOS: `yum install jq`

### Optional
- **bash 4.0+** - For modern features (macOS has 3.x by default, but scripts are compatible)

## Troubleshooting

### "jq: command not found"

```bash
# Install jq
brew install jq  # macOS
```

### Context not updating

```bash
# Check script permissions
ls -la hooks/*.sh
# Should show: -rwxr-xr-x

# Fix if needed
chmod +x hooks/*.sh
```

### SKILL.md not regenerating

```bash
# Run manually
hooks/regenerate-skill-context.sh

# Check for errors
echo $?  # Should be 0
```

### Duplicate entries

Deduplication uses exact string matching. Slightly different text will be added as separate entries. This is intentional to preserve nuance.

## Architecture Decisions

### Why JSON for Facts and Preferences?
- Structured data is easier to merge programmatically
- Query with jq
- Machine-readable for potential future automation

### Why Markdown for Domain Knowledge?
- Human-readable and editable
- Flexible format for free-form insights
- Easy to review and share

### Why Separate Files?
- Different data types (structured vs. free-form)
- Independent update cadence
- Easier to manage and review

### Why Deep Merge?
- Preserves existing knowledge
- Allows incremental learning
- Prevents accidental data loss

## Future Enhancements

Potential improvements:

- **Multi-Environment Support**: Track context per environment (dev/staging/prod)
- **Expiry Policies**: Age out old learnings automatically
- **User Confirmation**: Review/approve learnings before merging
- **Export/Import**: Share context between systems
- **Analytics**: Track knowledge growth over time
- **Encryption**: Encrypt sensitive context at rest

## Credits

Designed for the system-admin skill to provide persistent, context-aware assistance across conversation sessions.

**Version**: 1.0.0
**Last Updated**: 2026-01-03
