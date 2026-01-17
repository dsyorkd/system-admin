#!/bin/bash
# analyze-patterns.sh - Pattern recognition engine for multi-system intelligence

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT_DIR="$(cd "$SCRIPT_DIR/../context" && pwd)"

MIN_OCCURRENCES=3  # Minimum hosts to qualify as a pattern
ANALYSIS_WINDOW_DAYS=30

echo "=== Pattern Analysis Started ==="
echo "Analyzing issues from last $ANALYSIS_WINDOW_DAYS days across all hosts..."

# Calculate cutoff timestamp
CUTOFF=$(date -v-${ANALYSIS_WINDOW_DAYS}d -Iseconds 2>/dev/null || date -d "${ANALYSIS_WINDOW_DAYS} days ago" -Iseconds)

# 1. Find Recurring Issues
echo "Finding recurring issues..."
find "$CONTEXT_DIR/hosts" -name "issues.json" -print0 | \
xargs -0 jq -s --arg cutoff "$CUTOFF" --argjson min_occ "$MIN_OCCURRENCES" '
    [.[] | .hostname as $host | .issues[] | select(.timestamp > $cutoff) | . + {hostname: $host}]
    | group_by(.signature)
    | map(select(length >= $min_occ))
    | map({
        error_signature: .[0].signature,
        affected_hosts: [.[] | .hostname] | unique,
        count: length,
        first_seen: (min_by(.timestamp) | .timestamp),
        last_seen: (max_by(.timestamp) | .timestamp),
        services: [.[] | .service] | unique,
        severity: (
            [.[] | .severity]
            | if (index("critical") or index("high")) then "high"
              elif index("medium") then "medium"
              else "low" end
        ),
        sample_description: .[0].description,
        resolutions: [.[] | select(.resolved == true) | .resolution] | unique
    })
    | sort_by(.count) | reverse
' > "$CONTEXT_DIR/patterns/recurring-issues.json.tmp" 2>/dev/null || echo '[]' > "$CONTEXT_DIR/patterns/recurring-issues.json.tmp"

jq --arg timestamp "$(date -Iseconds)" \
    --argjson min_occ "$MIN_OCCURRENCES" \
    --argjson window "$ANALYSIS_WINDOW_DAYS" \
'{
    patterns: .,
    metadata: {
        min_occurrences: $min_occ,
        analysis_window_days: $window,
        last_analyzed: $timestamp,
        total_patterns: (. | length)
    }
}' "$CONTEXT_DIR/patterns/recurring-issues.json.tmp" > "$CONTEXT_DIR/patterns/recurring-issues.json"

rm "$CONTEXT_DIR/patterns/recurring-issues.json.tmp"
echo "✓ Pattern analysis complete"
