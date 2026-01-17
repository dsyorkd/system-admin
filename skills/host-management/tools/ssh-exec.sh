#!/usr/bin/env bash
#
# ssh-exec.sh - Execute commands on remote hosts via SSH
#
# This tool OWNS remote command execution. It handles:
# - Host lookup from inventory
# - SSH connection management
# - Command execution with proper error handling
# - Structured JSON output
#
# Usage: ssh-exec.sh --host <hostname> --command <cmd> [OPTIONS]
#        ssh-exec.sh --host <hostname> --script <script_path> [SCRIPT_ARGS]
#
# Output: JSON to stdout with command results

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
HOSTS_DIR="$PROJECT_ROOT/context/hosts"

# Default values
HOSTNAME=""
COMMAND=""
SCRIPT_PATH=""
SCRIPT_ARGS=""
TIMEOUT=60
LOCAL_MODE=false
SUDO=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --host)
            HOSTNAME="$2"
            shift 2
            ;;
        --command|-c)
            COMMAND="$2"
            shift 2
            ;;
        --script|-s)
            SCRIPT_PATH="$2"
            shift 2
            ;;
        --timeout)
            TIMEOUT="$2"
            shift 2
            ;;
        --local)
            LOCAL_MODE=true
            shift
            ;;
        --sudo)
            SUDO=true
            shift
            ;;
        -h|--help)
            cat <<EOF
Usage: ssh-exec.sh --host <hostname> --command <cmd> [OPTIONS]
       ssh-exec.sh --host <hostname> --script <script_path> [-- SCRIPT_ARGS]

Execute commands or scripts on remote hosts via SSH.

Options:
    --host <hostname>      Target host from inventory or 'localhost'
    --command <cmd>        Command to execute
    --script <path>        Local script to copy and execute on remote
    --timeout <seconds>    SSH timeout (default: 60)
    --local                Force local execution (ignore host)
    --sudo                 Run command with sudo
    -h, --help             Show this help message

Examples:
    ssh-exec.sh --host webserver01 --command "systemctl status nginx"
    ssh-exec.sh --host dbserver --script ./scripts/backup.sh -- --full
    ssh-exec.sh --host localhost --command "df -h"

Output:
    JSON object with execution results
EOF
            exit 0
            ;;
        --)
            shift
            SCRIPT_ARGS="$*"
            break
            ;;
        *)
            if [[ -n "$SCRIPT_PATH" ]]; then
                SCRIPT_ARGS="$*"
                break
            fi
            echo "{\"success\": false, \"error\": \"Unknown argument: $1\"}"
            exit 1
            ;;
    esac
done

# Validate inputs
if [[ -z "$HOSTNAME" ]]; then
    echo '{"success": false, "error": "hostname is required"}'
    exit 1
fi

if [[ -z "$COMMAND" ]] && [[ -z "$SCRIPT_PATH" ]]; then
    echo '{"success": false, "error": "command or script is required"}'
    exit 1
fi

# Function to execute locally
execute_local() {
    local cmd="$1"
    local start_time=$(date +%s)

    if [[ "$SUDO" == true ]]; then
        cmd="sudo $cmd"
    fi

    local output
    local exit_code

    output=$(eval "$cmd" 2>&1) && exit_code=0 || exit_code=$?

    local end_time=$(date +%s)
    local duration=$((end_time - start_time))

    # Escape output for JSON
    local escaped_output
    escaped_output=$(echo "$output" | jq -Rs '.')

    cat <<EOF
{
  "success": $([ $exit_code -eq 0 ] && echo "true" || echo "false"),
  "hostname": "$HOSTNAME",
  "execution_mode": "local",
  "command": $(echo "$cmd" | jq -Rs '.'),
  "exit_code": $exit_code,
  "output": $escaped_output,
  "duration_seconds": $duration,
  "timestamp": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
EOF
}

# Function to execute via SSH
execute_ssh() {
    local host_ip="$1"
    local ssh_user="$2"
    local cmd="$3"
    local start_time=$(date +%s)

    if [[ "$SUDO" == true ]]; then
        cmd="sudo $cmd"
    fi

    local output
    local exit_code

    output=$(ssh -o ConnectTimeout="$TIMEOUT" \
                 -o BatchMode=yes \
                 -o StrictHostKeyChecking=accept-new \
                 "$ssh_user@$host_ip" "$cmd" 2>&1) && exit_code=0 || exit_code=$?

    local end_time=$(date +%s)
    local duration=$((end_time - start_time))

    # Escape output for JSON
    local escaped_output
    escaped_output=$(echo "$output" | jq -Rs '.')

    cat <<EOF
{
  "success": $([ $exit_code -eq 0 ] && echo "true" || echo "false"),
  "hostname": "$HOSTNAME",
  "host_ip": "$host_ip",
  "ssh_user": "$ssh_user",
  "execution_mode": "ssh",
  "command": $(echo "$cmd" | jq -Rs '.'),
  "exit_code": $exit_code,
  "output": $escaped_output,
  "duration_seconds": $duration,
  "timestamp": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
EOF
}

# Function to copy and execute script via SSH
execute_script_ssh() {
    local host_ip="$1"
    local ssh_user="$2"
    local script="$3"
    local args="$4"
    local start_time=$(date +%s)

    # Generate remote temp path
    local remote_script="/tmp/$(basename "$script").$$"

    # Copy script to remote
    scp -o ConnectTimeout="$TIMEOUT" \
        -o BatchMode=yes \
        -o StrictHostKeyChecking=accept-new \
        "$script" "$ssh_user@$host_ip:$remote_script" 2>/dev/null

    if [[ $? -ne 0 ]]; then
        echo "{\"success\": false, \"error\": \"Failed to copy script to remote host\", \"hostname\": \"$HOSTNAME\"}"
        exit 1
    fi

    # Make executable and run
    local cmd="chmod +x $remote_script && $remote_script $args; rm -f $remote_script"

    if [[ "$SUDO" == true ]]; then
        cmd="sudo bash -c '$cmd'"
    fi

    local output
    local exit_code

    output=$(ssh -o ConnectTimeout="$TIMEOUT" \
                 -o BatchMode=yes \
                 -o StrictHostKeyChecking=accept-new \
                 "$ssh_user@$host_ip" "$cmd" 2>&1) && exit_code=0 || exit_code=$?

    local end_time=$(date +%s)
    local duration=$((end_time - start_time))

    local escaped_output
    escaped_output=$(echo "$output" | jq -Rs '.')

    cat <<EOF
{
  "success": $([ $exit_code -eq 0 ] && echo "true" || echo "false"),
  "hostname": "$HOSTNAME",
  "host_ip": "$host_ip",
  "ssh_user": "$ssh_user",
  "execution_mode": "ssh_script",
  "script": "$script",
  "script_args": "$args",
  "exit_code": $exit_code,
  "output": $escaped_output,
  "duration_seconds": $duration,
  "timestamp": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
EOF
}

# Main execution logic
if [[ "$HOSTNAME" == "localhost" ]] || [[ "$LOCAL_MODE" == true ]]; then
    # Local execution
    if [[ -n "$SCRIPT_PATH" ]]; then
        if [[ ! -f "$SCRIPT_PATH" ]]; then
            echo "{\"success\": false, \"error\": \"Script not found: $SCRIPT_PATH\"}"
            exit 1
        fi
        execute_local "$SCRIPT_PATH $SCRIPT_ARGS"
    else
        execute_local "$COMMAND"
    fi
else
    # Remote execution - look up host from inventory
    HOST_DIR="$HOSTS_DIR/$HOSTNAME"
    FACTS_FILE="$HOST_DIR/facts.json"

    if [[ ! -f "$FACTS_FILE" ]]; then
        echo "{\"success\": false, \"error\": \"Host not found in inventory\", \"hostname\": \"$HOSTNAME\", \"hint\": \"Use /add-host to add this host first\"}"
        exit 1
    fi

    # Extract connection info from facts.json
    HOST_IP=$(jq -r '.connection.ip_address // .network.primary_ip // empty' "$FACTS_FILE")
    SSH_USER=$(jq -r '.connection.ssh_user // empty' "$FACTS_FILE")

    if [[ -z "$HOST_IP" ]]; then
        echo "{\"success\": false, \"error\": \"No IP address configured for host\", \"hostname\": \"$HOSTNAME\", \"hint\": \"Use /update-host to set IP address\"}"
        exit 1
    fi

    if [[ -z "$SSH_USER" ]]; then
        SSH_USER=$(whoami)
    fi

    # Execute remotely
    if [[ -n "$SCRIPT_PATH" ]]; then
        if [[ ! -f "$SCRIPT_PATH" ]]; then
            echo "{\"success\": false, \"error\": \"Script not found: $SCRIPT_PATH\"}"
            exit 1
        fi
        execute_script_ssh "$HOST_IP" "$SSH_USER" "$SCRIPT_PATH" "$SCRIPT_ARGS"
    else
        execute_ssh "$HOST_IP" "$SSH_USER" "$COMMAND"
    fi
fi
