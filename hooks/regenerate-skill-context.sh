#!/bin/bash

# regenerate-skill-context.sh
# Reads all context files and updates SKILL.md with learned knowledge
# Preserves the main skill description while appending system-specific context

set -euo pipefail

# Determine paths
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
CONTEXT_DIR="$PROJECT_ROOT/context"
SKILL_DIR="$PROJECT_ROOT/skills/system-admin"
SKILL_FILE="$SKILL_DIR/SKILL.md"

# Context file paths
SYSTEM_FACTS="$CONTEXT_DIR/system-facts.json"
DOMAIN_KNOWLEDGE="$CONTEXT_DIR/domain-knowledge.md"
USER_PREFS="$CONTEXT_DIR/user-preferences.json"

# Ensure skill file exists
if [[ ! -f "$SKILL_FILE" ]]; then
    echo "Error: SKILL.md not found at $SKILL_FILE" >&2
    exit 1
fi

# Marker for system-specific context section
CONTEXT_MARKER="## System-Specific Context"

# Function to extract base skill content (everything before the marker)
extract_base_content() {
    if grep -q "^${CONTEXT_MARKER}" "$SKILL_FILE"; then
        # Extract everything before the marker
        sed -n "1,/^${CONTEXT_MARKER}/p" "$SKILL_FILE" | sed '$d'
    else
        # No marker found, return entire file
        cat "$SKILL_FILE"
    fi
}

# Function to generate system facts section
generate_system_facts_section() {
    if [[ ! -f "$SYSTEM_FACTS" ]] || [[ ! -s "$SYSTEM_FACTS" ]]; then
        return
    fi

    # Check if there's meaningful data (more than just empty objects)
    local has_data=$(jq '
        [.os, .services, .network, .packages, .configurations, .custom] |
        map(select(. != null and . != {} and . != [])) |
        length
    ' "$SYSTEM_FACTS" 2>/dev/null || echo "0")

    if [[ "$has_data" -eq 0 ]]; then
        return
    fi

    echo "### System Facts"
    echo ""
    echo "The following system information has been learned during previous sessions:"
    echo ""

    # OS Information
    local os_data=$(jq -r '.os // {} | if . == {} then empty else . end' "$SYSTEM_FACTS")
    if [[ -n "$os_data" ]]; then
        echo "**Operating System:**"
        echo '```json'
        echo "$os_data" | jq '.'
        echo '```'
        echo ""
    fi

    # Services
    local services_data=$(jq -r '.services // {} | if . == {} then empty else . end' "$SYSTEM_FACTS")
    if [[ -n "$services_data" ]]; then
        echo "**Services:**"
        echo '```json'
        echo "$services_data" | jq '.'
        echo '```'
        echo ""
    fi

    # Network Configuration
    local network_data=$(jq -r '.network // {} | if . == {} then empty else . end' "$SYSTEM_FACTS")
    if [[ -n "$network_data" ]]; then
        echo "**Network Configuration:**"
        echo '```json'
        echo "$network_data" | jq '.'
        echo '```'
        echo ""
    fi

    # Packages
    local packages_data=$(jq -r '.packages // {} | if . == {} then empty else . end' "$SYSTEM_FACTS")
    if [[ -n "$packages_data" ]]; then
        echo "**Installed Packages:**"
        echo '```json'
        echo "$packages_data" | jq '.'
        echo '```'
        echo ""
    fi

    # Configurations
    local config_data=$(jq -r '.configurations // {} | if . == {} then empty else . end' "$SYSTEM_FACTS")
    if [[ -n "$config_data" ]]; then
        echo "**System Configurations:**"
        echo '```json'
        echo "$config_data" | jq '.'
        echo '```'
        echo ""
    fi

    # Command History (last 10 commands)
    local cmd_history=$(jq -r '.custom.command_history // [] | if . == [] then empty else .[-10:] end' "$SYSTEM_FACTS")
    if [[ -n "$cmd_history" ]]; then
        echo "**Recent Command Results:**"
        echo '```json'
        echo "$cmd_history" | jq '.'
        echo '```'
        echo ""
    fi
}

# Function to generate user preferences section
generate_user_prefs_section() {
    if [[ ! -f "$USER_PREFS" ]] || [[ ! -s "$USER_PREFS" ]]; then
        return
    fi

    # Check if there's meaningful data
    local has_data=$(jq '
        [.preferred_tools, .workflow_preferences, .naming_conventions, .coding_style, .custom] |
        map(select(. != null and . != {} and . != [])) |
        length
    ' "$USER_PREFS" 2>/dev/null || echo "0")

    if [[ "$has_data" -eq 0 ]]; then
        return
    fi

    echo "### User Preferences"
    echo ""
    echo "The following preferences have been learned from previous interactions:"
    echo ""

    # Preferred Tools
    local tools=$(jq -r '.preferred_tools // [] | if . == [] then empty else . end' "$USER_PREFS")
    if [[ -n "$tools" ]]; then
        echo "**Preferred Tools:**"
        echo '```json'
        echo "$tools" | jq '.'
        echo '```'
        echo ""
    fi

    # Workflow Preferences
    local workflow=$(jq -r '.workflow_preferences // {} | if . == {} then empty else . end' "$USER_PREFS")
    if [[ -n "$workflow" ]]; then
        echo "**Workflow Preferences:**"
        echo '```json'
        echo "$workflow" | jq '.'
        echo '```'
        echo ""
    fi

    # Naming Conventions
    local naming=$(jq -r '.naming_conventions // {} | if . == {} then empty else . end' "$USER_PREFS")
    if [[ -n "$naming" ]]; then
        echo "**Naming Conventions:**"
        echo '```json'
        echo "$naming" | jq '.'
        echo '```'
        echo ""
    fi

    # Coding Style
    local style=$(jq -r '.coding_style // {} | if . == {} then empty else . end' "$USER_PREFS")
    if [[ -n "$style" ]]; then
        echo "**Coding Style:**"
        echo '```json'
        echo "$style" | jq '.'
        echo '```'
        echo ""
    fi
}

# Function to include domain knowledge
generate_domain_knowledge_section() {
    if [[ ! -f "$DOMAIN_KNOWLEDGE" ]] || [[ ! -s "$DOMAIN_KNOWLEDGE" ]]; then
        return
    fi

    # Check if there's content beyond the header
    local line_count=$(wc -l < "$DOMAIN_KNOWLEDGE")
    if [[ "$line_count" -le 5 ]]; then
        return
    fi

    echo "### Domain Knowledge"
    echo ""
    echo "The following patterns and practices have been learned:"
    echo ""

    # Include everything after the header
    sed -n '/^## Learned Patterns and Practices/,$p' "$DOMAIN_KNOWLEDGE" | tail -n +2
    echo ""
}

# Generate the new SKILL.md content
generate_new_skill_content() {
    local temp_file="${SKILL_FILE}.tmp"

    {
        # Include base content
        extract_base_content

        # Add system-specific context section
        echo ""
        echo "$CONTEXT_MARKER"
        echo ""
        echo "This section contains knowledge learned from previous sessions. It helps the system-admin skill provide more context-aware assistance."
        echo ""

        # Generate each subsection
        generate_system_facts_section
        generate_user_prefs_section
        generate_domain_knowledge_section

        # Add metadata
        echo "---"
        echo ""
        echo "*Last updated: $(date '+%Y-%m-%d %H:%M:%S')*"
        echo "*This section is automatically generated from context files in \`context/\`*"

    } > "$temp_file"

    # Atomic replace
    mv "$temp_file" "$SKILL_FILE"
}

# Main execution
echo "Regenerating SKILL.md with learned context..." >&2

# Check if jq is available
if ! command -v jq &> /dev/null; then
    echo "Warning: jq is not installed. Cannot process JSON context files." >&2
    echo "Install jq with: brew install jq (macOS) or apt-get install jq (Linux)" >&2
    exit 1
fi

# Generate new content
generate_new_skill_content

echo "SKILL.md updated successfully!" >&2
echo "Updated file: $SKILL_FILE" >&2
