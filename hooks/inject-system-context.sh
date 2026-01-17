#!/usr/bin/env bash

# inject-system-context.sh
# Gathers system information and accumulated context for the system-admin skill
# This hook is triggered before the system-admin skill runs to provide current system state

set -euo pipefail

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTEXT_DIR="${SCRIPT_DIR}/../context"

# Colors for output formatting (optional, can be stripped if needed)
RESET='\033[0m'
BOLD='\033[1m'
BLUE='\033[0;34m'

# Output section header
section_header() {
    echo ""
    echo "=== $1 ==="
    echo ""
}

# Safely read JSON file with default empty object
read_json_file() {
    local file="$1"
    if [[ -f "$file" && -s "$file" ]]; then
        cat "$file"
    else
        echo "{}"
    fi
}

# Safely read markdown file
read_md_file() {
    local file="$1"
    if [[ -f "$file" && -s "$file" ]]; then
        cat "$file"
    else
        echo ""
    fi
}

# Detect OS type
detect_os() {
    case "$(uname -s)" in
        Darwin*)
            echo "macOS"
            ;;
        Linux*)
            echo "Linux"
            ;;
        *)
            echo "Unknown"
            ;;
    esac
}

# Get Linux distribution info
get_linux_distro() {
    if [[ -f /etc/os-release ]]; then
        . /etc/os-release
        echo "$NAME $VERSION"
    elif command -v lsb_release &> /dev/null; then
        lsb_release -ds
    else
        echo "Unknown Linux"
    fi
}

# Get macOS version
get_macos_version() {
    sw_vers -productVersion 2>/dev/null || echo "Unknown"
}

# Get system services (cross-platform)
get_services() {
    local os_type="$1"

    case "$os_type" in
        macOS)
            if command -v launchctl &> /dev/null; then
                echo "Running services (launchctl):"
                launchctl list | head -20 || echo "Unable to list services"
            fi
            ;;
        Linux)
            if command -v systemctl &> /dev/null; then
                echo "Active services (systemd):"
                systemctl list-units --type=service --state=running --no-pager --no-legend | head -20 || echo "Unable to list services"
            elif command -v service &> /dev/null; then
                echo "Services (service command):"
                service --status-all 2>/dev/null | grep '+' | head -20 || echo "Unable to list services"
            fi
            ;;
    esac
}

# Get CPU info
get_cpu_info() {
    local os_type="$1"

    case "$os_type" in
        macOS)
            sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "Unknown CPU"
            ;;
        Linux)
            grep "model name" /proc/cpuinfo | head -1 | cut -d: -f2 | xargs || echo "Unknown CPU"
            ;;
    esac
}

# Get memory info
get_memory_info() {
    local os_type="$1"

    case "$os_type" in
        macOS)
            total_mem=$(sysctl -n hw.memsize 2>/dev/null || echo 0)
            total_gb=$((total_mem / 1024 / 1024 / 1024))
            echo "Total: ${total_gb}GB"
            vm_stat | grep -E "Pages (free|active|inactive|wired)" || true
            ;;
        Linux)
            free -h || echo "Unable to get memory info"
            ;;
    esac
}

# Get disk info
get_disk_info() {
    df -h / 2>/dev/null | tail -1 || echo "Unable to get disk info"
}

# Get network configuration
get_network_info() {
    local os_type="$1"

    case "$os_type" in
        macOS)
            echo "Network interfaces:"
            ifconfig | grep -E "^[a-z]|inet " | head -20 || echo "Unable to get network info"
            ;;
        Linux)
            if command -v ip &> /dev/null; then
                echo "Network interfaces:"
                ip addr show | grep -E "^[0-9]|inet " | head -20 || echo "Unable to get network info"
            else
                echo "Network interfaces:"
                ifconfig | grep -E "^[a-z]|inet " | head -20 || echo "Unable to get network info"
            fi
            ;;
    esac
}

# Main execution
main() {
    echo "# System Context for system-admin"
    echo ""
    echo "This context is automatically gathered before the system-admin skill runs."
    echo "Use this information to understand the current system state."
    echo ""

    # Detect OS
    OS_TYPE=$(detect_os)

    # System Information
    section_header "System Information"
    echo "Operating System: $OS_TYPE"

    if [[ "$OS_TYPE" == "macOS" ]]; then
        echo "Version: $(get_macos_version)"
        echo "Kernel: $(uname -r)"
        echo "Architecture: $(uname -m)"
        echo "Hostname: $(hostname)"
    elif [[ "$OS_TYPE" == "Linux" ]]; then
        echo "Distribution: $(get_linux_distro)"
        echo "Kernel: $(uname -r)"
        echo "Architecture: $(uname -m)"
        echo "Hostname: $(hostname)"
    fi

    echo "Uptime: $(uptime)"

    # CPU Information
    section_header "CPU Information"
    get_cpu_info "$OS_TYPE"

    # Memory Information
    section_header "Memory Information"
    get_memory_info "$OS_TYPE"

    # Disk Information
    section_header "Disk Information"
    get_disk_info

    # Network Configuration
    section_header "Network Configuration"
    get_network_info "$OS_TYPE"

    # Active Services
    section_header "Active Services"
    get_services "$OS_TYPE"

    # Accumulated Context from context/ directory
    if [[ -d "$CONTEXT_DIR" ]]; then
        # System Facts
        local system_facts
        system_facts=$(read_json_file "$CONTEXT_DIR/system-facts.json")
        if [[ "$system_facts" != "{}" ]]; then
            section_header "System Facts (Accumulated)"
            echo "$system_facts" | jq . 2>/dev/null || echo "$system_facts"
        fi

        # User Preferences
        local user_prefs
        user_prefs=$(read_json_file "$CONTEXT_DIR/user-preferences.json")
        if [[ "$user_prefs" != "{}" ]]; then
            section_header "User Preferences"
            echo "$user_prefs" | jq . 2>/dev/null || echo "$user_prefs"
        fi

        # Recent Command Results
        local cmd_results
        cmd_results=$(read_json_file "$CONTEXT_DIR/command-results.json")
        if [[ "$cmd_results" != "{}" ]]; then
            section_header "Recent Command Results"
            echo "$cmd_results" | jq . 2>/dev/null || echo "$cmd_results"
        fi

        # Domain Knowledge
        local domain_knowledge
        domain_knowledge=$(read_md_file "$CONTEXT_DIR/domain-knowledge.md")
        if [[ -n "$domain_knowledge" ]]; then
            section_header "Domain Knowledge"
            echo "$domain_knowledge"
        fi
    fi

    echo ""
    echo "---"
    echo "End of System Context"
    echo ""
}

# Run main function
main
