#!/bin/bash
# aggregate-fleet-status.sh - Aggregate health and status across all hosts
#
# Usage: aggregate-fleet-status.sh [--output-file <path>]
#
# Collects health data from all hosts and generates a fleet-wide summary

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CONTEXT_DIR="$PROJECT_ROOT/context"
HOSTS_DIR="$CONTEXT_DIR/hosts"
FLEET_FILE="$CONTEXT_DIR/fleet-status.json"

# Parse arguments
OUTPUT_FILE=""
while [[ $# -gt 0 ]]; do
    case $1 in
        --output-file|-o)
            OUTPUT_FILE="$2"
            shift 2
            ;;
        *)
            shift
            ;;
    esac
done

if [[ -n "$OUTPUT_FILE" ]]; then
    FLEET_FILE="$OUTPUT_FILE"
fi

# Initialize aggregation
TOTAL_HOSTS=0
HEALTHY_HOSTS=0
WARNING_HOSTS=0
CRITICAL_HOSTS=0
UNREACHABLE_HOSTS=0
TOTAL_ISSUES=0
CRITICAL_ISSUES=0

HOST_SUMMARIES=()

# Aggregate from each host
for host_dir in "$HOSTS_DIR"/*/; do
    [[ -d "$host_dir" ]] || continue

    HOSTNAME=$(basename "$host_dir")
    TOTAL_HOSTS=$((TOTAL_HOSTS + 1))

    # Get health status
    HEALTH_FILE="$host_dir/health-history.json"
    ISSUES_FILE="$host_dir/issues.json"
    FACTS_FILE="$host_dir/facts.json"

    # Default values
    HEALTH_SCORE=null
    LAST_CHECK=null
    REACHABLE=null
    ISSUE_COUNT=0
    HOST_CRITICAL_ISSUES=0
    OS_TYPE="unknown"

    # Read facts
    if [[ -f "$FACTS_FILE" ]]; then
        OS_TYPE=$(jq -r '.os.name // .os.type // "unknown"' "$FACTS_FILE" 2>/dev/null)
    fi

    # Read health
    if [[ -f "$HEALTH_FILE" ]]; then
        HEALTH_DATA=$(jq -r '.metadata // {}' "$HEALTH_FILE" 2>/dev/null)
        HEALTH_SCORE=$(echo "$HEALTH_DATA" | jq -r '.health_score // null')
        LAST_CHECK=$(echo "$HEALTH_DATA" | jq -r '.last_check // null')

        # Get reachability from latest check
        LATEST_CHECK=$(jq -r '.checks[0] // {}' "$HEALTH_FILE" 2>/dev/null)
        REACHABLE=$(echo "$LATEST_CHECK" | jq -r '.reachable // null')
    fi

    # Read issues
    if [[ -f "$ISSUES_FILE" ]]; then
        ISSUE_COUNT=$(jq -r '[.issues[] | select(.resolved == false)] | length' "$ISSUES_FILE" 2>/dev/null || echo 0)
        HOST_CRITICAL_ISSUES=$(jq -r '[.issues[] | select(.resolved == false and .severity == "critical")] | length' "$ISSUES_FILE" 2>/dev/null || echo 0)
        TOTAL_ISSUES=$((TOTAL_ISSUES + ISSUE_COUNT))
        CRITICAL_ISSUES=$((CRITICAL_ISSUES + HOST_CRITICAL_ISSUES))
    fi

    # Determine host status
    if [[ "$REACHABLE" == "false" ]]; then
        STATUS="unreachable"
        UNREACHABLE_HOSTS=$((UNREACHABLE_HOSTS + 1))
    elif [[ "$HOST_CRITICAL_ISSUES" -gt 0 ]] || [[ "$HEALTH_SCORE" != "null" && "$HEALTH_SCORE" -lt 50 ]]; then
        STATUS="critical"
        CRITICAL_HOSTS=$((CRITICAL_HOSTS + 1))
    elif [[ "$ISSUE_COUNT" -gt 0 ]] || [[ "$HEALTH_SCORE" != "null" && "$HEALTH_SCORE" -lt 75 ]]; then
        STATUS="warning"
        WARNING_HOSTS=$((WARNING_HOSTS + 1))
    else
        STATUS="healthy"
        HEALTHY_HOSTS=$((HEALTHY_HOSTS + 1))
    fi

    # Build host summary
    HOST_SUMMARY=$(jq -n \
        --arg hostname "$HOSTNAME" \
        --arg status "$STATUS" \
        --argjson health_score "$HEALTH_SCORE" \
        --arg last_check "$LAST_CHECK" \
        --argjson issue_count "$ISSUE_COUNT" \
        --argjson critical_issues "$HOST_CRITICAL_ISSUES" \
        --arg os_type "$OS_TYPE" \
        '{
            hostname: $hostname,
            status: $status,
            health_score: $health_score,
            last_check: (if $last_check == "null" then null else $last_check end),
            open_issues: $issue_count,
            critical_issues: $critical_issues,
            os: $os_type
        }')

    HOST_SUMMARIES+=("$HOST_SUMMARY")
done

# Calculate fleet health score
if [[ $TOTAL_HOSTS -gt 0 ]]; then
    FLEET_HEALTH_SCORE=$(( (HEALTHY_HOSTS * 100 + WARNING_HOSTS * 50) / TOTAL_HOSTS ))
else
    FLEET_HEALTH_SCORE=0
fi

# Generate timestamp
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Build fleet summary
FLEET_STATUS=$(jq -n \
    --argjson total "$TOTAL_HOSTS" \
    --argjson healthy "$HEALTHY_HOSTS" \
    --argjson warning "$WARNING_HOSTS" \
    --argjson critical "$CRITICAL_HOSTS" \
    --argjson unreachable "$UNREACHABLE_HOSTS" \
    --argjson total_issues "$TOTAL_ISSUES" \
    --argjson critical_issues "$CRITICAL_ISSUES" \
    --argjson fleet_health "$FLEET_HEALTH_SCORE" \
    --arg timestamp "$TIMESTAMP" \
    '{
        summary: {
            total_hosts: $total,
            healthy: $healthy,
            warning: $warning,
            critical: $critical,
            unreachable: $unreachable,
            total_open_issues: $total_issues,
            critical_issues: $critical_issues,
            fleet_health_score: $fleet_health
        },
        timestamp: $timestamp,
        hosts: []
    }')

# Add host summaries
if [[ ${#HOST_SUMMARIES[@]} -gt 0 ]]; then
    HOSTS_JSON=$(printf '%s\n' "${HOST_SUMMARIES[@]}" | jq -s '.')
    FLEET_STATUS=$(echo "$FLEET_STATUS" | jq --argjson hosts "$HOSTS_JSON" '.hosts = $hosts')
fi

# Write to file
mkdir -p "$(dirname "$FLEET_FILE")"
echo "$FLEET_STATUS" | jq '.' > "$FLEET_FILE"

# Output summary
echo "$FLEET_STATUS"
