#!/bin/bash
# alert-thresholds.sh - Check health data against thresholds and create alerts
#
# Usage: alert-thresholds.sh [--host <hostname>] [--check-all]
#
# Reads health-history.json and creates alerts in issues.json when thresholds are exceeded

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CONTEXT_DIR="$PROJECT_ROOT/context"
HOSTS_DIR="$CONTEXT_DIR/hosts"

# Default thresholds (can be overridden via environment)
CPU_THRESHOLD="${CPU_THRESHOLD:-80}"
MEMORY_THRESHOLD="${MEMORY_THRESHOLD:-85}"
DISK_THRESHOLD="${DISK_THRESHOLD:-90}"
LOAD_THRESHOLD="${LOAD_THRESHOLD:-4}"

# Parse arguments
HOSTNAME=""
CHECK_ALL=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --host|-h)
            HOSTNAME="$2"
            shift 2
            ;;
        --check-all)
            CHECK_ALL=true
            shift
            ;;
        *)
            shift
            ;;
    esac
done

check_host_thresholds() {
    local host="$1"
    local host_dir="$HOSTS_DIR/$host"
    local health_file="$host_dir/health-history.json"
    local issues_file="$host_dir/issues.json"

    if [[ ! -f "$health_file" ]]; then
        return 0
    fi

    # Get latest health check
    LATEST=$(jq -r '.checks[0] // empty' "$health_file")

    if [[ -z "$LATEST" ]] || [[ "$LATEST" == "null" ]]; then
        return 0
    fi

    # Check if reachable
    REACHABLE=$(echo "$LATEST" | jq -r '.reachable // true')
    if [[ "$REACHABLE" == "false" ]]; then
        create_alert "$host" "connectivity" "Host unreachable" "critical"
        return 0
    fi

    # Check CPU
    CPU=$(echo "$LATEST" | jq -r '.cpu_percent // 0')
    if (( $(echo "$CPU > $CPU_THRESHOLD" | bc -l 2>/dev/null || echo 0) )); then
        create_alert "$host" "cpu" "CPU usage at ${CPU}% (threshold: ${CPU_THRESHOLD}%)" "warning"
    fi

    # Check Memory
    MEMORY=$(echo "$LATEST" | jq -r '.memory_percent // 0')
    if (( $(echo "$MEMORY > $MEMORY_THRESHOLD" | bc -l 2>/dev/null || echo 0) )); then
        create_alert "$host" "memory" "Memory usage at ${MEMORY}% (threshold: ${MEMORY_THRESHOLD}%)" "warning"
    fi

    # Check Disk
    DISK=$(echo "$LATEST" | jq -r '.disk_percent // 0')
    if (( $(echo "$DISK > $DISK_THRESHOLD" | bc -l 2>/dev/null || echo 0) )); then
        local severity="warning"
        if (( $(echo "$DISK > 95" | bc -l 2>/dev/null || echo 0) )); then
            severity="critical"
        fi
        create_alert "$host" "disk" "Disk usage at ${DISK}% (threshold: ${DISK_THRESHOLD}%)" "$severity"
    fi

    # Check Load
    LOAD=$(echo "$LATEST" | jq -r '.load_average // 0')
    if (( $(echo "$LOAD > $LOAD_THRESHOLD" | bc -l 2>/dev/null || echo 0) )); then
        create_alert "$host" "load" "Load average at ${LOAD} (threshold: ${LOAD_THRESHOLD})" "warning"
    fi
}

create_alert() {
    local host="$1"
    local service="$2"
    local description="$3"
    local severity="$4"

    local host_dir="$HOSTS_DIR/$host"
    local issues_file="$host_dir/issues.json"

    # Generate signature
    local signature=$(echo "${service}:${description}" | md5 2>/dev/null || echo "${service}:${description}" | md5sum | awk '{print $1}')

    # Check if similar alert already exists (within last hour)
    if [[ -f "$issues_file" ]]; then
        local existing=$(jq --arg sig "$signature" '
            .issues[] | select(.signature == $sig and .resolved == false)
        ' "$issues_file" 2>/dev/null)

        if [[ -n "$existing" ]]; then
            # Update existing alert timestamp
            jq --arg sig "$signature" '
                .issues |= map(
                    if .signature == $sig and .resolved == false then
                        .last_seen = (now | todate) |
                        .occurrence_count = ((.occurrence_count // 1) + 1)
                    else
                        .
                    end
                )
            ' "$issues_file" > "$issues_file.tmp" && mv "$issues_file.tmp" "$issues_file"
            return 0
        fi
    else
        # Initialize issues file
        mkdir -p "$host_dir"
        jq -n --arg hostname "$host" '{
            hostname: $hostname,
            issues: [],
            resolved: [],
            metadata: {total_issues: 0, last_updated: (now | todate)}
        }' > "$issues_file"
    fi

    # Create new alert
    local timestamp=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
    jq --arg sig "$signature" \
       --arg svc "$service" \
       --arg desc "$description" \
       --arg sev "$severity" \
       --arg ts "$timestamp" '
        .issues += [{
            signature: $sig,
            service: $svc,
            description: $desc,
            severity: $sev,
            timestamp: $ts,
            last_seen: $ts,
            occurrence_count: 1,
            resolved: false,
            source: "threshold_monitor"
        }] |
        .metadata.total_issues += 1 |
        .metadata.last_updated = $ts
    ' "$issues_file" > "$issues_file.tmp" && mv "$issues_file.tmp" "$issues_file"

    echo "{\"host\": \"$host\", \"alert\": \"$service\", \"severity\": \"$severity\", \"description\": \"$description\"}"
}

# Main execution
ALERTS=()

if [[ "$CHECK_ALL" == "true" ]]; then
    for host_dir in "$HOSTS_DIR"/*/; do
        host=$(basename "$host_dir")
        result=$(check_host_thresholds "$host" 2>/dev/null) || true
        if [[ -n "$result" ]]; then
            ALERTS+=("$result")
        fi
    done
elif [[ -n "$HOSTNAME" ]]; then
    result=$(check_host_thresholds "$HOSTNAME" 2>/dev/null) || true
    if [[ -n "$result" ]]; then
        ALERTS+=("$result")
    fi
else
    echo "{\"success\": false, \"error\": \"--host or --check-all required\"}"
    exit 1
fi

# Output results
if [[ ${#ALERTS[@]} -gt 0 ]]; then
    printf '%s\n' "${ALERTS[@]}" | jq -s '{
        success: true,
        alerts_generated: length,
        alerts: .
    }'
else
    echo '{"success": true, "alerts_generated": 0, "alerts": []}'
fi
