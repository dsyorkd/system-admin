#!/usr/bin/env bash
#
# update-host.sh - Tool for updating host information in the inventory
#
# This tool OWNS the state management for updating hosts.
# It modifies existing host JSON files directly.
# The LLM should orchestrate this tool, then READ the output for context.
#
# Usage: update-host.sh --hostname <name> [OPTIONS]
#
# Output: JSON to stdout with operation result

set -euo pipefail

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
HOSTS_DIR="$PROJECT_ROOT/context/hosts"

# Default values
HOSTNAME=""
IP_ADDRESS=""
SSH_USER=""
FQDN=""
TAGS=""
GATHER_FACTS=false
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --hostname)
            HOSTNAME="$2"
            shift 2
            ;;
        --ip)
            IP_ADDRESS="$2"
            shift 2
            ;;
        --ssh-user)
            SSH_USER="$2"
            shift 2
            ;;
        --fqdn)
            FQDN="$2"
            shift 2
            ;;
        --tags)
            TAGS="$2"
            shift 2
            ;;
        --gather-facts)
            GATHER_FACTS=true
            shift
            ;;
        -h|--help)
            cat <<EOF
Usage: update-host.sh --hostname <name> [OPTIONS]

Options:
    --hostname <name>      Hostname of the host to update (required)
    --ip <address>         Update IP address
    --ssh-user <user>      Update SSH username
    --fqdn <fqdn>          Update FQDN
    --tags <tag1,tag2>     Update tags (comma-separated)
    --gather-facts         Re-gather system facts from the host
    -h, --help             Show this help message

Example:
    update-host.sh --hostname webserver01 --ip 192.168.1.11 --tags production,web

Output:
    JSON object with operation status and updated fields
EOF
            exit 0
            ;;
        *)
            echo "ERROR: Unknown argument: $1" >&2
            exit 1
            ;;
    esac
done

# Validate required parameters
if [[ -z "$HOSTNAME" ]]; then
    echo '{"success": false, "error": "hostname is required", "usage": "update-host.sh --hostname <name>"}'
    exit 1
fi

# Check if host exists
HOST_DIR="$HOSTS_DIR/$HOSTNAME"
FACTS_FILE="$HOST_DIR/facts.json"

if [[ ! -d "$HOST_DIR" ]]; then
    echo "{\"success\": false, \"error\": \"Host does not exist\", \"hostname\": \"$HOSTNAME\"}"
    exit 1
fi

if [[ ! -f "$FACTS_FILE" ]]; then
    echo "{\"success\": false, \"error\": \"facts.json not found for host\", \"hostname\": \"$HOSTNAME\"}"
    exit 1
fi

# Track what was updated
UPDATED_FIELDS=()

# Update IP address if provided
if [[ -n "$IP_ADDRESS" ]]; then
    jq --arg ip "$IP_ADDRESS" \
       '.network.primary_ip = $ip | .connection.ip_address = $ip' \
       "$FACTS_FILE" > "$FACTS_FILE.tmp" && mv "$FACTS_FILE.tmp" "$FACTS_FILE"
    UPDATED_FIELDS+=("ip_address")
fi

# Update SSH user if provided
if [[ -n "$SSH_USER" ]]; then
    jq --arg user "$SSH_USER" \
       '.connection.ssh_user = $user' \
       "$FACTS_FILE" > "$FACTS_FILE.tmp" && mv "$FACTS_FILE.tmp" "$FACTS_FILE"
    UPDATED_FIELDS+=("ssh_user")
fi

# Update FQDN if provided
if [[ -n "$FQDN" ]]; then
    jq --arg fqdn "$FQDN" \
       '.fqdn = $fqdn' \
       "$FACTS_FILE" > "$FACTS_FILE.tmp" && mv "$FACTS_FILE.tmp" "$FACTS_FILE"
    UPDATED_FIELDS+=("fqdn")
fi

# Update tags if provided
if [[ -n "$TAGS" ]]; then
    # Convert comma-separated tags to JSON array
    IFS=',' read -ra TAG_ARRAY <<< "$TAGS"
    TAG_JSON=$(printf '%s\n' "${TAG_ARRAY[@]}" | jq -R . | jq -s .)
    jq --argjson tags "$TAG_JSON" \
       '.metadata.tags = $tags' \
       "$FACTS_FILE" > "$FACTS_FILE.tmp" && mv "$FACTS_FILE.tmp" "$FACTS_FILE"
    UPDATED_FIELDS+=("tags")
fi

# Update last_updated timestamp
jq --arg ts "$TIMESTAMP" \
   '.last_updated = $ts' \
   "$FACTS_FILE" > "$FACTS_FILE.tmp" && mv "$FACTS_FILE.tmp" "$FACTS_FILE"

# Gather facts if requested
FACTS_GATHERED=false
if [[ "$GATHER_FACTS" == true ]]; then
    # Read current connection info
    CURRENT_IP=$(jq -r '.connection.ip_address // ""' "$FACTS_FILE")
    CURRENT_USER=$(jq -r '.connection.ssh_user // ""' "$FACTS_FILE")

    if [[ -n "$CURRENT_IP" ]] && [[ -n "$CURRENT_USER" ]]; then
        if command -v ssh &> /dev/null; then
            if ssh -o ConnectTimeout=5 -o BatchMode=yes -o StrictHostKeyChecking=no "$CURRENT_USER@$CURRENT_IP" "echo connected" &> /dev/null; then
                # Gather facts
                OS_TYPE=$(ssh -o ConnectTimeout=5 "$CURRENT_USER@$CURRENT_IP" "uname -s" 2>/dev/null || echo "")
                OS_VERSION=$(ssh -o ConnectTimeout=5 "$CURRENT_USER@$CURRENT_IP" "uname -r" 2>/dev/null || echo "")
                ARCH=$(ssh -o ConnectTimeout=5 "$CURRENT_USER@$CURRENT_IP" "uname -m" 2>/dev/null || echo "")
                HOST_FQDN=$(ssh -o ConnectTimeout=5 "$CURRENT_USER@$CURRENT_IP" "hostname -f" 2>/dev/null || echo "$HOSTNAME")

                if [[ -n "$OS_TYPE" ]]; then
                    jq --arg os "$OS_TYPE" \
                       --arg ver "$OS_VERSION" \
                       --arg arch "$ARCH" \
                       --arg fqdn "$HOST_FQDN" \
                       '.os.type = $os | .os.version = $ver | .os.architecture = $arch | .fqdn = $fqdn' \
                       "$FACTS_FILE" > "$FACTS_FILE.tmp" && mv "$FACTS_FILE.tmp" "$FACTS_FILE"
                    FACTS_GATHERED=true
                    UPDATED_FIELDS+=("system_facts")
                fi
            fi
        fi
    fi
fi

# Build updated fields JSON array
FIELDS_JSON="[]"
if [[ ${#UPDATED_FIELDS[@]} -gt 0 ]]; then
    FIELDS_JSON=$(printf '%s\n' "${UPDATED_FIELDS[@]}" | jq -R . | jq -s .)
fi

# Output success result as JSON
cat <<EOF
{
  "success": true,
  "hostname": "$HOSTNAME",
  "host_dir": "$HOST_DIR",
  "updated_fields": $FIELDS_JSON,
  "facts_gathered": $FACTS_GATHERED,
  "timestamp": "$TIMESTAMP"
}
EOF
