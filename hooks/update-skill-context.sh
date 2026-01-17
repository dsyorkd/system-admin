#!/bin/bash

# update-skill-context.sh
# Takes JSON input from prompt hook and merges with existing context files
# Usage: echo '{"system_facts": {...}, "domain_knowledge": [...], "user_preferences": {...}}' | ./update-skill-context.sh

set -euo pipefail

# Determine script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
CONTEXT_DIR="$PROJECT_ROOT/context"

# Context file paths
SYSTEM_FACTS="$CONTEXT_DIR/system-facts.json"
DOMAIN_KNOWLEDGE="$CONTEXT_DIR/domain-knowledge.md"
USER_PREFS="$CONTEXT_DIR/user-preferences.json"

# Ensure context directory exists
mkdir -p "$CONTEXT_DIR"

# Read JSON input from stdin
INPUT_JSON=$(cat)

# Function to safely merge JSON objects using jq
merge_json() {
    local file="$1"
    local new_data="$2"
    local temp_file="${file}.tmp"

    # If file doesn't exist, create with basic structure
    if [[ ! -f "$file" ]]; then
        echo "$new_data" | jq '.' > "$file"
        return
    fi

    # Merge new data with existing, updating timestamp
    jq -s '
        .[0] as $existing |
        .[1] as $new |
        $existing * $new |
        .metadata.last_updated = (now | strftime("%Y-%m-%d %H:%M:%S"))
    ' "$file" <(echo "$new_data") > "$temp_file"

    # Atomic replace
    mv "$temp_file" "$file"
}

# Function to deep merge nested JSON structures
deep_merge_json() {
    local file="$1"
    local path="$2"
    local new_data="$3"
    local temp_file="${file}.tmp"

    if [[ ! -f "$file" ]]; then
        echo "{}" | jq --argjson data "$new_data" --arg path "$path" 'setpath($path | split("."); $data)' > "$file"
        return
    fi

    # Deep merge at specific path
    jq --argjson data "$new_data" --arg path "$path" '
        . as $root |
        ($path | split(".")) as $pathArray |
        getpath($pathArray) as $existing |
        if ($existing | type) == "object" and ($data | type) == "object" then
            setpath($pathArray; $existing * $data)
        elif ($existing | type) == "array" and ($data | type) == "array" then
            setpath($pathArray; ($existing + $data | unique))
        else
            setpath($pathArray; $data)
        end |
        .metadata.last_updated = (now | strftime("%Y-%m-%d %H:%M:%S"))
    ' "$file" > "$temp_file"

    mv "$temp_file" "$file"
}

# Function to append to markdown file with deduplication
append_to_markdown() {
    local file="$1"
    local content="$2"

    if [[ ! -f "$file" ]]; then
        echo -e "# Domain Knowledge\n\nThis file contains domain-specific knowledge learned during conversations.\n\n## Learned Patterns and Practices\n" > "$file"
    fi

    # Only append if content doesn't already exist (simple deduplication)
    if ! grep -Fq "$content" "$file" 2>/dev/null; then
        echo -e "\n---\n\n### $(date '+%Y-%m-%d %H:%M:%S')\n\n$content" >> "$file"
    fi
}

# Extract and process system facts
SYSTEM_FACTS_DATA=$(echo "$INPUT_JSON" | jq -r '.system_facts // empty')
if [[ -n "$SYSTEM_FACTS_DATA" && "$SYSTEM_FACTS_DATA" != "null" ]]; then
    echo "Merging system facts..." >&2

    # Process each category separately for better merging
    for category in os services network packages configurations custom; do
        CATEGORY_DATA=$(echo "$SYSTEM_FACTS_DATA" | jq -r ".$category // empty")
        if [[ -n "$CATEGORY_DATA" && "$CATEGORY_DATA" != "null" && "$CATEGORY_DATA" != "{}" ]]; then
            deep_merge_json "$SYSTEM_FACTS" "$category" "$CATEGORY_DATA"
        fi
    done
fi

# Extract and process domain knowledge
DOMAIN_KNOWLEDGE_DATA=$(echo "$INPUT_JSON" | jq -r '.domain_knowledge // empty')
if [[ -n "$DOMAIN_KNOWLEDGE_DATA" && "$DOMAIN_KNOWLEDGE_DATA" != "null" ]]; then
    echo "Appending domain knowledge..." >&2

    # Handle both array and string formats
    if echo "$DOMAIN_KNOWLEDGE_DATA" | jq -e 'type == "array"' >/dev/null 2>&1; then
        echo "$DOMAIN_KNOWLEDGE_DATA" | jq -r '.[]' | while IFS= read -r entry; do
            if [[ -n "$entry" ]]; then
                append_to_markdown "$DOMAIN_KNOWLEDGE" "$entry"
            fi
        done
    else
        append_to_markdown "$DOMAIN_KNOWLEDGE" "$DOMAIN_KNOWLEDGE_DATA"
    fi
fi

# Extract and process user preferences
USER_PREFS_DATA=$(echo "$INPUT_JSON" | jq -r '.user_preferences // empty')
if [[ -n "$USER_PREFS_DATA" && "$USER_PREFS_DATA" != "null" ]]; then
    echo "Merging user preferences..." >&2

    # Process each preference category
    for category in preferred_tools workflow_preferences naming_conventions coding_style custom; do
        CATEGORY_DATA=$(echo "$USER_PREFS_DATA" | jq -r ".$category // empty")
        if [[ -n "$CATEGORY_DATA" && "$CATEGORY_DATA" != "null" && "$CATEGORY_DATA" != "{}" && "$CATEGORY_DATA" != "[]" ]]; then
            deep_merge_json "$USER_PREFS" "$category" "$CATEGORY_DATA"
        fi
    done
fi

# Extract and process command results (stored in system facts under custom.command_history)
COMMAND_RESULTS=$(echo "$INPUT_JSON" | jq -r '.command_results // empty')
if [[ -n "$COMMAND_RESULTS" && "$COMMAND_RESULTS" != "null" ]]; then
    echo "Recording command results..." >&2

    # Store in custom.command_history with timestamp
    TIMESTAMPED_RESULTS=$(echo "$COMMAND_RESULTS" | jq --arg ts "$(date -u +%Y-%m-%dT%H:%M:%SZ)" '. + {timestamp: $ts}')

    # Append to command history array (keep last 100 entries)
    jq --argjson result "$TIMESTAMPED_RESULTS" '
        .custom.command_history = ((.custom.command_history // []) + [$result] | .[-100:]) |
        .metadata.last_updated = (now | strftime("%Y-%m-%d %H:%M:%S"))
    ' "$SYSTEM_FACTS" > "${SYSTEM_FACTS}.tmp"

    mv "${SYSTEM_FACTS}.tmp" "$SYSTEM_FACTS"
fi

echo "Context update complete. Regenerating skill context..." >&2

# Call regenerate script
"$SCRIPT_DIR/regenerate-skill-context.sh"

echo "Knowledge captured successfully!" >&2
