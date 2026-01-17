# Learning System Quick Reference

## At a Glance

The system-admin skill now **automatically learns** from every conversation. No manual work required!

## What Gets Learned

- **System Facts**: OS, services, network, packages, configs
- **Domain Knowledge**: Patterns, troubleshooting approaches, insights
- **User Preferences**: Preferred tools, workflows, coding style
- **Command Results**: Command history, outputs, error resolutions

## File Locations

```
/Users/spenceryork/Projects/system-admin/
├── context/
│   ├── system-facts.json       # System info
│   ├── domain-knowledge.md     # Insights
│   └── user-preferences.json   # Preferences
├── hooks/
│   ├── update-skill-context.sh
│   └── regenerate-skill-context.sh
└── skills/system-admin/SKILL.md  # Auto-updated
```

## Common Commands

### View What's Been Learned

```bash
# System facts
jq '.' /Users/spenceryork/Projects/system-admin/context/system-facts.json

# Domain knowledge
cat /Users/spenceryork/Projects/system-admin/context/domain-knowledge.md

# User preferences
jq '.' /Users/spenceryork/Projects/system-admin/context/user-preferences.json

# Updated skill
cat /Users/spenceryork/Projects/system-admin/skills/system-admin/SKILL.md
```

### Manual Operations

```bash
cd /Users/spenceryork/Projects/system-admin/hooks

# Test with sample data
cat > /tmp/test.json <<'EOF'
{
  "system_facts": {"os": {"type": "darwin"}},
  "domain_knowledge": ["Test insight"]
}
EOF
cat /tmp/test.json | ./update-skill-context.sh

# Manually regenerate SKILL.md
./regenerate-skill-context.sh
```

### Add Knowledge Manually

```bash
cd /Users/spenceryork/Projects/system-admin/context

# Add a system fact
jq '.services.myapp = {"status": "running", "port": 3000}' \
  system-facts.json > tmp.json && mv tmp.json system-facts.json

# Add domain knowledge
echo -e "\n---\n\n### $(date '+%Y-%m-%d %H:%M:%S')\n\nCustom insight here" \
  >> domain-knowledge.md

# Regenerate SKILL.md
../hooks/regenerate-skill-context.sh
```

### Clear Context (Use Carefully!)

```bash
cd /Users/spenceryork/Projects/system-admin/context

# Reset everything
echo '{"metadata": {"version": "1.0.0"}}' > system-facts.json
echo '{"metadata": {"version": "1.0.0"}}' > user-preferences.json
echo '# Domain Knowledge' > domain-knowledge.md

# Regenerate
../hooks/regenerate-skill-context.sh
```

## How It Works (30 Second Version)

1. **Conversation ends** → ConversationEnd hook fires
2. **Prompt analyzes** → Extracts learnings as JSON
3. **Script merges** → Intelligently combines with existing data
4. **SKILL.md updates** → Adds "System-Specific Context" section
5. **Next session** → Has all learned knowledge available

## Merging Behavior

```bash
# First session learns:
{"os": {"type": "darwin", "version": "25.0.0"}}

# Second session adds:
{"os": {"architecture": "arm64"}}

# Result (deep merged):
{"os": {"type": "darwin", "version": "25.0.0", "architecture": "arm64"}}
```

**No data loss!** Existing knowledge is always preserved.

## Troubleshooting

### jq not found
```bash
brew install jq  # macOS
```

### Scripts not executable
```bash
chmod +x /Users/spenceryork/Projects/system-admin/hooks/*.sh
```

### Context not updating
```bash
# Check hook config
cat /Users/spenceryork/Projects/system-admin/hooks/hooks.json

# Run manually for testing
cd /Users/spenceryork/Projects/system-admin/hooks
echo '{"system_facts":{"os":{"type":"test"}}}' | ./update-skill-context.sh
```

## Security Note

Context files may contain sensitive data (IPs, hostnames, configs). Consider:

```bash
# Restrict permissions
chmod 600 /Users/spenceryork/Projects/system-admin/context/*

# Add to .gitignore
echo "context/" >> /Users/spenceryork/Projects/system-admin/.gitignore
```

## Documentation

- **Full Details**: `/Users/spenceryork/Projects/system-admin/LEARNING_SYSTEM.md`
- **Hook Guide**: `/Users/spenceryork/Projects/system-admin/hooks/README.md`

## Dependencies

- **jq** (required) - JSON processing
- **bash 4.0+** (recommended) - Modern features

## Key Features

- Automatic learning on conversation end
- Intelligent deep merging (no data loss)
- Timestamped entries
- Command history (last 100)
- Array deduplication
- Atomic file updates
- Cross-platform (macOS, Linux)

## Testing

The system was fully tested and verified:
- ✅ JSON merging without data loss
- ✅ Array deduplication
- ✅ Markdown appending
- ✅ SKILL.md preservation
- ✅ Timestamp updates
- ✅ Command history ring buffer

**Status**: Production ready!
