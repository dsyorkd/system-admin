#!/bin/bash
# jq-filters.sh - Reusable jq filter functions for efficient context queries

CONTEXT_DIR="${CONTEXT_DIR:-$(dirname "$0")/../context}"

# Filter issues from last N days
filter_recent_issues() {
    local days="${1:-7}"
    local cutoff=$(date -v-${days}d -Iseconds 2>/dev/null || date -d "${days} days ago" -Iseconds)

    jq -c --arg cutoff "$cutoff" '
        .issues
        | map(select(.timestamp > $cutoff))
        | sort_by(.timestamp)
        | reverse
    '
}

# Filter by service name
filter_by_service() {
    local service="$1"

    jq -c --arg service "$service" '
        .issues
        | map(select(.service == $service or (.tags // [] | index($service))))
    '
}

# Find all hosts with a specific issue signature
find_hosts_with_issue() {
    local signature="$1"

    find "$CONTEXT_DIR/hosts" -name "issues.json" -exec \
        jq -c --arg sig "$signature" '
            select(.issues[] | .signature == $sig)
            | {hostname, matching_issues: [.issues[] | select(.signature == $sig)]}
        ' {} \; 2>/dev/null
}

# Aggregate patterns across hosts
aggregate_patterns() {
    find "$CONTEXT_DIR/hosts" -name "issues.json" -print0 | \
    xargs -0 jq -s '
        [.[] | .issues[]]
        | group_by(.signature)
        | map({
            signature: .[0].signature,
            affected_hosts: [.[] | .hostname] | unique,
            count: length,
            first_seen: (min_by(.timestamp) | .timestamp),
            last_seen: (max_by(.timestamp) | .timestamp),
            services: [.[] | .service] | unique
        })
        | sort_by(.count)
        | reverse
    ' 2>/dev/null
}

# Get host summary (lightweight facts only)
get_host_summary() {
    local hostname="$1"
    local host_dir="$CONTEXT_DIR/hosts/$hostname"

    if [ -d "$host_dir" ]; then
        jq -c '{
            hostname: .hostname,
            os: .os.type,
            services: (.services | keys),
            last_updated: .last_updated
        }' "$host_dir/facts.json" 2>/dev/null
    fi
}

# Get fleet service inventory (cached)
get_fleet_services() {
    jq -c '.services' "$CONTEXT_DIR/fleet/service-inventory.json" 2>/dev/null || echo '{}'
}

# Find hosts with high resource usage
find_high_resource_hosts() {
    local resource="${1:-memory}"  # memory, cpu, disk
    local threshold="${2:-80}"

    find "$CONTEXT_DIR/hosts" -name "health-history.json" -exec \
        jq -c --arg resource "$resource" --argjson threshold "$threshold" '
            .snapshots[-5:] as $recent
            | ($recent | map(.["\($resource)_percent"]) | add / length) as $avg
            | select($avg > $threshold)
            | {hostname, resource: $resource, avg_percent: $avg, threshold: $threshold}
        ' {} \; 2>/dev/null
}

# Get common fixes for an issue
get_common_fixes() {
    local issue_pattern="$1"

    jq -c --arg pattern "$issue_pattern" '
        .fixes
        | map(select(.issue_pattern | test($pattern; "i")))
        | sort_by(.success_rate)
        | reverse
    ' "$CONTEXT_DIR/patterns/common-fixes.json" 2>/dev/null || echo '[]'
}

# Load only recent commands (last N)
load_recent_commands() {
    local hostname="$1"
    local limit="${2:-10}"

    jq -c --argjson limit "$limit" '
        .commands[-$limit:]
    ' "$CONTEXT_DIR/hosts/$hostname/commands.json" 2>/dev/null || echo '[]'
}

# Export functions for use in other scripts
export -f filter_recent_issues
export -f filter_by_service
export -f find_hosts_with_issue
export -f aggregate_patterns
export -f get_host_summary
export -f get_fleet_services
export -f find_high_resource_hosts
export -f get_common_fixes
export -f load_recent_commands
