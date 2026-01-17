#!/bin/bash
# health-check.sh - Run health checks on a host and log results to health-history.json
#
# Usage: health-check.sh --host <hostname> [--quick]
#
# This hook is designed to be called:
# - Before executing operations on a host (validate connectivity)
# - After operations to verify system state
# - Periodically for fleet-wide health monitoring

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CONTEXT_DIR="$PROJECT_ROOT/context"
HOSTS_DIR="$CONTEXT_DIR/hosts"
SCRIPTS_DIR="$PROJECT_ROOT/skills/system-admin/scripts"
SSH_EXEC="$PROJECT_ROOT/skills/host-management/tools/ssh-exec.sh"

# Default values
HOSTNAME=""
QUICK_MODE=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --host|-h)
            HOSTNAME="$2"
            shift 2
            ;;
        --quick|-q)
            QUICK_MODE=true
            shift
            ;;
        *)
            echo "{\"success\": false, \"error\": \"Unknown argument: $1\"}"
            exit 1
            ;;
    esac
done

if [[ -z "$HOSTNAME" ]]; then
    echo "{\"success\": false, \"error\": \"--host is required\"}"
    exit 1
fi

HOST_DIR="$HOSTS_DIR/$HOSTNAME"
HEALTH_FILE="$HOST_DIR/health-history.json"

# Initialize health file if needed
if [[ ! -f "$HEALTH_FILE" ]]; then
    mkdir -p "$HOST_DIR"
    jq -n --arg hostname "$HOSTNAME" '{
        hostname: $hostname,
        checks: [],
        metadata: {
            total_checks: 0,
            last_check: null,
            health_score: null
        }
    }' > "$HEALTH_FILE"
fi

# Run health check based on mode
if [[ "$QUICK_MODE" == "true" ]]; then
    # Quick connectivity check only
    if [[ "$HOSTNAME" == "localhost" ]]; then
        CHECK_RESULT=$(jq -n '{
            reachable: true,
            latency_ms: 0,
            method: "local"
        }')
    else
        # Get host IP
        HOST_IP=$(jq -r '.connection.ip_address // .network.primary_ip // empty' "$HOST_DIR/facts.json" 2>/dev/null)

        if [[ -z "$HOST_IP" ]]; then
            CHECK_RESULT=$(jq -n '{
                reachable: false,
                error: "No IP address configured",
                method: "ping"
            }')
        else
            # Ping test
            if ping -c 1 -W 2 "$HOST_IP" > /dev/null 2>&1; then
                LATENCY=$(ping -c 1 "$HOST_IP" 2>/dev/null | grep 'time=' | sed 's/.*time=\([0-9.]*\).*/\1/')
                CHECK_RESULT=$(jq -n \
                    --argjson reachable true \
                    --arg latency "${LATENCY:-0}" \
                    '{
                        reachable: $reachable,
                        latency_ms: ($latency | tonumber),
                        method: "ping"
                    }')
            else
                CHECK_RESULT=$(jq -n '{
                    reachable: false,
                    error: "Host unreachable",
                    method: "ping"
                }')
            fi
        fi
    fi
else
    # Full health check using monitor_system.py
    if [[ "$HOSTNAME" == "localhost" ]]; then
        RAW_OUTPUT=$(python3 "$SCRIPTS_DIR/monitor_system.py" --all --json 2>&1) || true
    else
        RAW_OUTPUT=$("$SSH_EXEC" --host "$HOSTNAME" --script "$SCRIPTS_DIR/monitor_system.py" -- --all --json 2>&1) || true
    fi

    # Parse the output
    if echo "$RAW_OUTPUT" | jq -e '.cpu' > /dev/null 2>&1; then
        CHECK_RESULT=$(echo "$RAW_OUTPUT" | jq '{
            reachable: true,
            cpu_percent: .cpu.percent,
            memory_percent: .memory.percent,
            disk_percent: .disk.percent,
            load_average: .cpu.load_average[0],
            method: "full"
        }')
    elif echo "$RAW_OUTPUT" | jq -e '.output' > /dev/null 2>&1; then
        # Parse from SSH wrapper output
        INNER=$(echo "$RAW_OUTPUT" | jq -r '.output // .stdout // empty')
        if echo "$INNER" | jq -e '.cpu' > /dev/null 2>&1; then
            CHECK_RESULT=$(echo "$INNER" | jq '{
                reachable: true,
                cpu_percent: .cpu.percent,
                memory_percent: .memory.percent,
                disk_percent: .disk.percent,
                load_average: .cpu.load_average[0],
                method: "full"
            }')
        else
            CHECK_RESULT=$(jq -n --arg error "Failed to parse health data" '{
                reachable: false,
                error: $error,
                method: "full"
            }')
        fi
    else
        CHECK_RESULT=$(jq -n --arg error "Health check failed" --arg raw "$RAW_OUTPUT" '{
            reachable: false,
            error: $error,
            raw_output: $raw,
            method: "full"
        }')
    fi
fi

# Create check record
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
CHECK_RECORD=$(echo "$CHECK_RESULT" | jq --arg ts "$TIMESTAMP" '. + {timestamp: $ts}')

# Append to health history
jq --argjson check "$CHECK_RECORD" '
    .checks = ([$check] + .checks)[:100] |
    .metadata.total_checks += 1 |
    .metadata.last_check = $check.timestamp |
    .metadata.health_score = (
        if $check.reachable then
            if $check.cpu_percent then
                (100 - (($check.cpu_percent + $check.memory_percent + $check.disk_percent) / 3)) | floor
            else
                100
            end
        else
            0
        end
    )
' "$HEALTH_FILE" > "$HEALTH_FILE.tmp" && mv "$HEALTH_FILE.tmp" "$HEALTH_FILE"

# Output result
echo "$CHECK_RECORD" | jq --arg hostname "$HOSTNAME" '. + {hostname: $hostname}'
