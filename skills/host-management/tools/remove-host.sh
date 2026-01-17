#!/usr/bin/env bash
#
# remove-host.sh - Tool for removing hosts from the inventory
#
# This tool OWNS the state management for host removal.
# It deletes host directories and all associated files.
# The LLM should orchestrate this tool, then READ the output for context.
#
# Usage: remove-host.sh --hostname <name> [--backup]
#
# Output: JSON to stdout with operation result

set -euo pipefail

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
HOSTS_DIR="$PROJECT_ROOT/context/hosts"
BACKUP_DIR="$PROJECT_ROOT/context/backups"

# Default values
HOSTNAME=""
CREATE_BACKUP=false
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --hostname)
            HOSTNAME="$2"
            shift 2
            ;;
        --backup)
            CREATE_BACKUP=true
            shift
            ;;
        -h|--help)
            cat <<EOF
Usage: remove-host.sh --hostname <name> [OPTIONS]

Options:
    --hostname <name>      Hostname of the host to remove (required)
    --backup               Create backup before removing
    -h, --help             Show this help message

Example:
    remove-host.sh --hostname webserver01 --backup

Output:
    JSON object with operation status and removed host info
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
    echo '{"success": false, "error": "hostname is required", "usage": "remove-host.sh --hostname <name>"}'
    exit 1
fi

# Check if host exists
HOST_DIR="$HOSTS_DIR/$HOSTNAME"

if [[ ! -d "$HOST_DIR" ]]; then
    echo "{\"success\": false, \"error\": \"Host does not exist\", \"hostname\": \"$HOSTNAME\"}"
    exit 1
fi

# Create backup if requested
BACKUP_PATH=""
if [[ "$CREATE_BACKUP" == true ]]; then
    mkdir -p "$BACKUP_DIR"
    BACKUP_NAME="${HOSTNAME}_${TIMESTAMP}.tar.gz"
    BACKUP_PATH="$BACKUP_DIR/$BACKUP_NAME"

    tar -czf "$BACKUP_PATH" -C "$HOSTS_DIR" "$HOSTNAME" 2>/dev/null || {
        echo "{\"success\": false, \"error\": \"Failed to create backup\", \"hostname\": \"$HOSTNAME\"}"
        exit 1
    }
fi

# Count files before removal
FILE_COUNT=$(find "$HOST_DIR" -type f | wc -l | tr -d ' ')

# Remove the host directory
rm -rf "$HOST_DIR"

# Verify removal
if [[ -d "$HOST_DIR" ]]; then
    echo "{\"success\": false, \"error\": \"Failed to remove host directory\", \"hostname\": \"$HOSTNAME\"}"
    exit 1
fi

# Output success result as JSON
cat <<EOF
{
  "success": true,
  "hostname": "$HOSTNAME",
  "removed_path": "$HOST_DIR",
  "files_removed": $FILE_COUNT,
  "backup_created": $CREATE_BACKUP,
  "backup_path": "$BACKUP_PATH",
  "timestamp": "$TIMESTAMP"
}
EOF
