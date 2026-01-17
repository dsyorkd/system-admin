#!/bin/bash
# inject-system-context-v2.sh - Smart context injection with host detection and mode switching

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT_DIR="$(cd "$SCRIPT_DIR/../context" && pwd)"
LIB_DIR="$(cd "$SCRIPT_DIR/../lib" && pwd)"

# Source jq filter library
source "$LIB_DIR/jq-filters.sh"

# Detect target and mode from user request (passed as argument or via environment)
USER_REQUEST="${1:-${USER_REQUEST:-}}"

if [ -z "$USER_REQUEST" ]; then
    # If no request provided, assume localhost single mode
    TARGET_INFO=$(jq -n '{mode: "single", target_hostname: "localhost", issue_keywords: [], jq_filter: ".hostname == \"localhost\""}')
else
    # Detect from user request
    TARGET_INFO=$(echo "$USER_REQUEST" | "$SCRIPT_DIR/detect-target.sh")
fi

MODE=$(echo "$TARGET_INFO" | jq -r '.mode')
HOSTNAME=$(echo "$TARGET_INFO" | jq -r '.target_hostname')
ISSUE_KEYWORDS=$(echo "$TARGET_INFO" | jq -r '.issue_keywords[]' 2>/dev/null || true)

echo "=== System Context (Mode: $MODE) ==="
echo ""

case "$MODE" in
    single)
        inject_single_host_context "$HOSTNAME"
        ;;
    fleet)
        inject_fleet_context
        ;;
    troubleshoot)
        inject_troubleshoot_context "$ISSUE_KEYWORDS"
        ;;
    *)
        echo "Unknown mode: $MODE, defaulting to single host"
        inject_single_host_context "localhost"
        ;;
esac

echo ""
echo "=== End System Context ==="

# Function: Inject single host context (token-efficient)
inject_single_host_context() {
    local target_host="$1"
    local host_dir="$CONTEXT_DIR/hosts/$target_host"

    echo "## Target Host: $target_host"
    echo ""

    if [ ! -d "$host_dir" ]; then
        echo "⚠️  No context found for host '$target_host' (new system)"
        echo "Creating initial context..."
        mkdir -p "$host_dir"
        # Will be populated by session-end hook
        return
    fi

    # Load lightweight facts
    echo "### System Facts"
    jq -c '{
        hostname,
        os: .os.type + " " + .os.version,
        architecture: .os.architecture,
        services: (.services | keys),
        last_updated
    }' "$host_dir/facts.json" 2>/dev/null || echo "{}"
    echo ""

    # Load recent issues (last 7 days, max 5)
    echo "### Recent Issues (Last 7 Days)"
    jq -c --arg cutoff "$(date -v-7d -Iseconds 2>/dev/null || date -d '7 days ago' -Iseconds)" '
        .issues
        | map(select(.timestamp > $cutoff))
        | sort_by(.timestamp) | reverse | .[0:5]
        | map({service, severity, summary: .description[0:80], timestamp})
    ' "$host_dir/issues.json" 2>/dev/null || echo "[]"
    echo ""

    # Load recent successful commands (last 5)
    echo "### Recent Successful Commands"
    jq -c '
        .commands | map(select(.exit_code == 0)) | .[-5:]
        | map({command: .command[0:60], timestamp})
    ' "$host_dir/commands.json" 2>/dev/null || echo "[]"
    echo ""
}

# Function: Inject fleet-wide context (pattern insights)
inject_fleet_context() {
    echo "## Fleet Overview"
    echo ""

    # Host count
    echo "### Managed Hosts"
    jq -c '{
        total: .metadata.total_hosts,
        active: .metadata.active_hosts,
        hosts: (.hosts | keys)
    }' "$CONTEXT_DIR/meta/host-index.json" 2>/dev/null || echo "{}"
    echo ""

    # Service inventory summary
    echo "### Service Inventory"
    jq -c '.summary' "$CONTEXT_DIR/fleet/service-inventory.json" 2>/dev/null || echo "{}"
    echo ""

    # Recurring issues (top 5)
    echo "### Recurring Issues (Top 5)"
    jq -c '.patterns | sort_by(.count) | reverse | .[0:5] | map({
        pattern: .error_signature[0:60],
        affected_hosts: (.affected_hosts | length),
        count,
        severity
    })' "$CONTEXT_DIR/patterns/recurring-issues.json" 2>/dev/null || echo "[]"
    echo ""

    # Configuration drift
    echo "### Configuration Drift"
    jq -c '{
        total_drifts: .metadata.total_drifts,
        critical: ([.drifts[] | select(.impact == "high")] | length)
    }' "$CONTEXT_DIR/fleet/drift-detection.json" 2>/dev/null || echo "{}"
    echo ""
}

# Function: Inject troubleshoot context (filtered multi-host)
inject_troubleshoot_context() {
    local issue_keywords="$1"

    echo "## Troubleshooting Mode"
    echo "Keywords: $issue_keywords"
    echo ""

    if [ -z "$issue_keywords" ]; then
        echo "⚠️  No issue keywords detected, showing all recent issues"
        issue_keywords=".*"
    fi

    # Find affected hosts
    echo "### Affected Hosts"
    find "$CONTEXT_DIR/hosts" -name "issues.json" -exec \
        jq -c --arg keywords "$issue_keywords" '
            select(.issues[] | .service + " " + .description | test($keywords; "i"))
            | {hostname, relevant_issues: [.issues[] | select(.service + " " + .description | test($keywords; "i"))] | .[0:3]}
        ' {} \; 2>/dev/null
    echo ""

    # Common patterns for this issue
    echo "### Known Patterns"
    jq -c --arg keywords "$issue_keywords" '
        .patterns
        | map(select(.error_signature | test($keywords; "i")))
        | .[0:5]
        | map({pattern: .error_signature[0:80], affected_hosts: (.affected_hosts | length), count})
    ' "$CONTEXT_DIR/patterns/recurring-issues.json" 2>/dev/null || echo "[]"
    echo ""

    # Recommended fixes
    echo "### Recommended Fixes"
    jq -c --arg keywords "$issue_keywords" '
        .fixes
        | map(select(.issue_pattern | test($keywords; "i")))
        | sort_by(.success_rate) | reverse | .[0:3]
        | map({fix: .solution[0:100], success_rate, applied_count})
    ' "$CONTEXT_DIR/patterns/common-fixes.json" 2>/dev/null || echo "[]"
    echo ""
}
