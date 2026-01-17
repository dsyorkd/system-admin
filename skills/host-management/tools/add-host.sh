#!/usr/bin/env bash
#
# add-host.sh - Tool for adding hosts to the inventory
#
# This tool OWNS the state management for host inventory.
# It creates directory structures and initializes JSON files directly.
# The LLM should orchestrate this tool, then READ the output for context.
#
# Usage: add-host.sh --hostname <name> [--ip <address>] [--ssh-user <user>] [--gather-facts]
#
# Output: JSON to stdout with operation result and host state path

set -euo pipefail

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
HOSTS_DIR="$PROJECT_ROOT/context/hosts"

# Default values
HOSTNAME=""
IP_ADDRESS=""
SSH_USER=""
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
        --gather-facts)
            GATHER_FACTS=true
            shift
            ;;
        -h|--help)
            cat <<EOF
Usage: add-host.sh --hostname <name> [OPTIONS]

Options:
    --hostname <name>      Hostname for the new host (required)
    --ip <address>         IP address of the host
    --ssh-user <user>      SSH username for remote access
    --gather-facts         Automatically gather system facts from the host
    -h, --help             Show this help message

Example:
    add-host.sh --hostname webserver01 --ip 192.168.1.10 --ssh-user admin --gather-facts

Output:
    JSON object with operation status and host state path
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
    echo '{"success": false, "error": "hostname is required", "usage": "add-host.sh --hostname <name>"}'
    exit 1
fi

# Sanitize hostname (alphanumeric, dash, underscore only)
SANITIZED_HOSTNAME=$(echo "$HOSTNAME" | tr -cd '[:alnum:]-_')
if [[ "$SANITIZED_HOSTNAME" != "$HOSTNAME" ]]; then
    echo "{\"success\": false, \"error\": \"Invalid hostname. Use only alphanumeric, dash, and underscore characters\", \"provided\": \"$HOSTNAME\"}"
    exit 1
fi

# Check if host already exists
HOST_DIR="$HOSTS_DIR/$HOSTNAME"
if [[ -d "$HOST_DIR" ]]; then
    echo "{\"success\": false, \"error\": \"Host already exists\", \"hostname\": \"$HOSTNAME\", \"path\": \"$HOST_DIR\"}"
    exit 1
fi

# Create host directory structure
mkdir -p "$HOST_DIR"

# Initialize facts.json
cat > "$HOST_DIR/facts.json" <<EOF
{
  "hostname": "$HOSTNAME",
  "fqdn": "",
  "last_updated": "$TIMESTAMP",
  "os": {
    "type": "",
    "version": "",
    "kernel": "",
    "architecture": "",
    "distribution": ""
  },
  "services": {},
  "network": {
    "hostname": "$HOSTNAME",
    "interfaces": [],
    "primary_ip": "$IP_ADDRESS"
  },
  "packages": {},
  "resources": {
    "cpu_cores": 0,
    "total_memory_gb": 0,
    "total_disk_gb": 0
  },
  "connection": {
    "ssh_user": "$SSH_USER",
    "ip_address": "$IP_ADDRESS",
    "method": "ssh"
  },
  "metadata": {
    "first_seen": "$TIMESTAMP",
    "session_count": 0,
    "tags": []
  }
}
EOF

# Initialize issues.json
cat > "$HOST_DIR/issues.json" <<EOF
{
  "hostname": "$HOSTNAME",
  "issues": [],
  "resolved": [],
  "metadata": {
    "total_issues": 0,
    "avg_resolution_time_minutes": 0,
    "last_updated": "$TIMESTAMP"
  }
}
EOF

# Initialize commands.json
cat > "$HOST_DIR/commands.json" <<EOF
{
  "hostname": "$HOSTNAME",
  "commands": [],
  "metadata": {
    "total_commands": 0,
    "success_rate": 0,
    "last_updated": "$TIMESTAMP"
  }
}
EOF

# Initialize health-history.json
cat > "$HOST_DIR/health-history.json" <<EOF
{
  "hostname": "$HOSTNAME",
  "checks": [],
  "metadata": {
    "total_checks": 0,
    "last_check": null,
    "health_score": 100
  }
}
EOF

# Gather facts if requested and connection info is available
FACTS_GATHERED=false
if [[ "$GATHER_FACTS" == true ]] && [[ -n "$IP_ADDRESS" ]] && [[ -n "$SSH_USER" ]]; then
    # Attempt to gather facts via SSH
    if command -v ssh &> /dev/null; then
        # Test SSH connection first
        if ssh -o ConnectTimeout=5 -o BatchMode=yes -o StrictHostKeyChecking=no "$SSH_USER@$IP_ADDRESS" "echo connected" &> /dev/null; then
            # Gather basic facts
            OS_TYPE=$(ssh -o ConnectTimeout=5 "$SSH_USER@$IP_ADDRESS" "uname -s" 2>/dev/null || echo "")
            OS_VERSION=$(ssh -o ConnectTimeout=5 "$SSH_USER@$IP_ADDRESS" "uname -r" 2>/dev/null || echo "")
            ARCH=$(ssh -o ConnectTimeout=5 "$SSH_USER@$IP_ADDRESS" "uname -m" 2>/dev/null || echo "")
            FQDN=$(ssh -o ConnectTimeout=5 "$SSH_USER@$IP_ADDRESS" "hostname -f" 2>/dev/null || echo "$HOSTNAME")

            # Update facts.json with gathered info
            if [[ -n "$OS_TYPE" ]]; then
                jq --arg os "$OS_TYPE" \
                   --arg ver "$OS_VERSION" \
                   --arg arch "$ARCH" \
                   --arg fqdn "$FQDN" \
                   '.os.type = $os | .os.version = $ver | .os.architecture = $arch | .fqdn = $fqdn' \
                   "$HOST_DIR/facts.json" > "$HOST_DIR/facts.json.tmp" && \
                mv "$HOST_DIR/facts.json.tmp" "$HOST_DIR/facts.json"
                FACTS_GATHERED=true
            fi
        fi
    fi
fi

# Output success result as JSON
cat <<EOF
{
  "success": true,
  "hostname": "$HOSTNAME",
  "host_dir": "$HOST_DIR",
  "files_created": [
    "$HOST_DIR/facts.json",
    "$HOST_DIR/issues.json",
    "$HOST_DIR/commands.json",
    "$HOST_DIR/health-history.json"
  ],
  "facts_gathered": $FACTS_GATHERED,
  "connection": {
    "ip_address": "$IP_ADDRESS",
    "ssh_user": "$SSH_USER"
  },
  "timestamp": "$TIMESTAMP"
}
EOF
