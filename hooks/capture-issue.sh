#!/bin/bash
# capture-issue.sh - Capture issues to host-specific context

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT_DIR="$(cd "$SCRIPT_DIR/../context" && pwd)"

# Parse parameters
HOSTNAME="${1:-localhost}"
SERVICE="${2:-unknown}"
DESCRIPTION="${3:-}"
SEVERITY="${4:-medium}"

# Generate issue signature (hash of service + error pattern)
SIGNATURE=$(echo "${SERVICE}:${DESCRIPTION}" | md5 2>/dev/null || echo "${SERVICE}:${DESCRIPTION}" | md5sum | awk '{print $1}')

# Create issue JSON
ISSUE=$(jq -n \
    --arg signature "$SIGNATURE" \
    --arg service "$SERVICE" \
    --arg description "$DESCRIPTION" \
    --arg severity "$SEVERITY" \
    --arg timestamp "$(date -Iseconds)" \
    '{
        signature: $signature,
        service: $service,
        description: $description,
        severity: $severity,
        timestamp: $timestamp,
        resolved: false
    }')

# Append to host's issues.json
HOST_DIR="$CONTEXT_DIR/hosts/$HOSTNAME"
mkdir -p "$HOST_DIR"

if [ ! -f "$HOST_DIR/issues.json" ]; then
    jq -n --arg hostname "$HOSTNAME" '{hostname: $hostname, issues: [], resolved: [], metadata: {total_issues: 0, avg_resolution_time_minutes: 0, last_updated: (now | todate)}}' > "$HOST_DIR/issues.json"
fi

jq --argjson issue "$ISSUE" '.issues += [$issue] | .metadata.total_issues += 1 | .metadata.last_updated = (now | todate)' "$HOST_DIR/issues.json" > "$HOST_DIR/issues.json.tmp"
mv "$HOST_DIR/issues.json.tmp" "$HOST_DIR/issues.json"

echo "✓ Issue captured for $HOSTNAME: $SERVICE - $DESCRIPTION"
