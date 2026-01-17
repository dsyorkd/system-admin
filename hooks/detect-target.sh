#!/bin/bash
# detect-target.sh - Detect target host(s) and operating mode from user request

# Parse command-line arguments or STDIN
REQUEST="${1:-$(cat)}"

# Default values
MODE="single"
HOSTNAME="localhost"
ISSUE=""
FILTERS=""

# Detect mode keywords
if echo "$REQUEST" | grep -iE '\-\-fleet|fleet-wide|all (hosts|servers|systems)' > /dev/null; then
    MODE="fleet"
elif echo "$REQUEST" | grep -iE 'troubleshoot|debug|investigate|pattern|multiple (hosts|servers)' > /dev/null; then
    MODE="troubleshoot"
fi

# Extract hostname from common patterns
# Patterns: "on web01", "web01:", "host web01", "server: web01"
EXTRACTED_HOST=$(echo "$REQUEST" | grep -oiE '(on|host|server:?)\s+([a-z0-9][a-z0-9\.\-]+)' | awk '{print $NF}' | head -1)

if [ -n "$EXTRACTED_HOST" ]; then
    HOSTNAME="$EXTRACTED_HOST"
fi

# Extract issue keywords for troubleshoot mode
if [ "$MODE" = "troubleshoot" ]; then
    # Common issue patterns
    ISSUE=$(echo "$REQUEST" | grep -oiE '(nginx|postgresql|mysql|apache|redis|memory|cpu|disk|crash|slow|down|error|fail)' | tr '\n' ',' | sed 's/,$//')
fi

# Build jq filter based on mode
case "$MODE" in
    single)
        FILTERS=".hostname == \"$HOSTNAME\""
        ;;
    fleet)
        FILTERS="true"  # No filter, load aggregated data
        ;;
    troubleshoot)
        if [ -n "$ISSUE" ]; then
            # Filter hosts with matching issues
            FILTERS=".issues[] | select(.service | IN(\"${ISSUE//,/\",\"}\"))"
        else
            FILTERS="true"
        fi
        ;;
esac

# Output structured JSON
jq -n \
    --arg mode "$MODE" \
    --arg hostname "$HOSTNAME" \
    --arg issue "$ISSUE" \
    --arg filters "$FILTERS" \
    '{
        mode: $mode,
        target_hostname: $hostname,
        issue_keywords: ($issue | split(",") | map(select(length > 0))),
        jq_filter: $filters,
        timestamp: now | todate
    }'
