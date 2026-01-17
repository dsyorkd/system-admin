# Complete Tool Reference

This document provides comprehensive documentation for all 17 Python scripts in the System Admin Toolkit.

## Table of Contents

- [Complete Tool Reference](#complete-tool-reference)
  - [Table of Contents](#table-of-contents)
  - [Service Management](#service-management)
    - [manage\_service.py](#manage_servicepy)
  - [System Monitoring](#system-monitoring)
    - [monitor\_system.py](#monitor_systempy)
  - [User Management](#user-management)
    - [manage\_users.py](#manage_userspy)
  - [System Updates](#system-updates)
    - [update\_system.py](#update_systempy)
  - [Backup \& Recovery](#backup--recovery)
    - [backup\_system.py](#backup_systempy)
  - [Process Management](#process-management)
    - [process\_management.py](#process_managementpy)
  - [Network Diagnostics](#network-diagnostics)
    - [network\_diagnostics.py](#network_diagnosticspy)
  - [Disk Management](#disk-management)
    - [disk\_management.py](#disk_managementpy)
  - [Log Management](#log-management)
    - [log\_rotation.py](#log_rotationpy)
  - [Task Scheduling](#task-scheduling)
    - [schedule\_tasks.py](#schedule_taskspy)
  - [Firewall Configuration](#firewall-configuration)
    - [configure\_firewall.py](#configure_firewallpy)
  - [Software Installation](#software-installation)
    - [install\_software.py](#install_softwarepy)
  - [Software Inventory](#software-inventory)
    - [software\_inventory.py](#software_inventorypy)
  - [Compliance \& Auditing](#compliance--auditing)
    - [audit\_compliance.py](#audit_compliancepy)
  - [Incident Response](#incident-response)
    - [incident\_response.py](#incident_responsepy)
  - [Remote Access](#remote-access)
    - [remote\_access.py](#remote_accesspy)
  - [Virtualization Management](#virtualization-management)
    - [virtualization\_management.py](#virtualization_managementpy)
  - [Common Exit Codes](#common-exit-codes)
  - [Common Options](#common-options)
  - [Common Dependencies](#common-dependencies)
  - [Security Best Practices](#security-best-practices)
  - [Getting Help](#getting-help)
  - [Error Reporting](#error-reporting)

---

## Service Management

### manage_service.py

**Purpose**: System service management using systemctl with comprehensive logging and safety checks.

**Supported Operations**:

- start, stop, restart, reload
- enable, disable (boot persistence)
- status, is-active, is-enabled (queries)

**Command-Line Options**:

```bash
usage: manage_service.py ACTION SERVICE [SERVICE ...]

positional arguments:
  action                Actions: start, stop, restart, status, enable, disable,
                        is-active, is-enabled, reload
  services              One or more service names to manage

optional arguments:
  -y, --yes             Skip confirmation prompts for destructive actions
  -v, --verbose         Enable verbose/debug output
  -q, --quiet           Suppress non-error output (useful for scripts)
  --dry-run             Print commands without executing them
  --logs                Show service logs (only with 'status' action)
  --lines N             Number of log lines to show (default: 20)
  --no-block            Do not wait for the operation to complete
```

**Return Codes**:

- `0` - All operations successful
- `1` - One or more operations failed

**Output Formats**: Text (default), stdout/stderr from systemctl

**Error Conditions**:

- Service does not exist
- Insufficient privileges
- Service state conflicts
- Timeout waiting for operation

**Dependencies**:

- systemd/systemctl
- journalctl (for logs)
- Python 3.6+

**Example Usage**:

```bash
# Check status
python manage_service.py status nginx

# Start service
python manage_service.py start nginx --yes

# Restart with logs
python manage_service.py restart nginx --logs --lines 50

# Enable at boot
python manage_service.py enable nginx

# Check if running (script-friendly)
python manage_service.py is-active nginx --quiet
```

---

## System Monitoring

### monitor_system.py

**Purpose**: Real-time system health monitoring with configurable thresholds and multiple output formats.

**Capabilities**:

- CPU, memory, disk usage monitoring
- System load average tracking
- Uptime reporting
- Health score calculation
- Alert generation for threshold violations
- Continuous monitoring mode

**Command-Line Options**:

```bash
usage: monitor_system.py [options]

optional arguments:
  -f, --format {text,json,csv}
                        Output format (default: text)
  -o, --output FILE     Output file path (default: stdout)
  -c, --check {cpu,memory,disk,load,uptime} [...]
                        Specific checks to run (default: all)
  --continuous          Run continuous monitoring
  -i, --interval SECONDS
                        Monitoring interval in seconds (default: 60)
  -n, --count N         Number of iterations for continuous mode
  -v, --verbose         Enable verbose logging
  -q, --quiet           Suppress non-essential output

Threshold Options:
  --cpu-warning PCT     CPU warning threshold % (default: 70)
  --cpu-critical PCT    CPU critical threshold % (default: 90)
  --memory-warning PCT  Memory warning threshold % (default: 70)
  --memory-critical PCT Memory critical threshold % (default: 90)
  --disk-warning PCT    Disk warning threshold % (default: 80)
  --disk-critical PCT   Disk critical threshold % (default: 95)
```

**Exit Codes**:

- `0` - All checks passed (healthy)
- `1` - Warning threshold exceeded
- `2` - Critical threshold exceeded
- `3` - Error occurred

**Output Formats**:

- **text**: Human-readable report with colored status indicators
- **json**: Structured JSON with all metrics and details
- **csv**: CSV format for data analysis

**Error Handling**:

- Missing psutil library: Exit with error message
- Permission denied on metrics: Log warning, continue with available data
- Timeout on operations: Graceful handling with partial results

**Dependencies**:

- Python 3.6+
- psutil library (`pip install psutil`)

**Example Usage**:

```bash
# Basic health check
python monitor_system.py

# JSON output with custom thresholds
python monitor_system.py --format json --cpu-warning 70 --cpu-critical 90

# Continuous monitoring every 30 seconds
python monitor_system.py --continuous --interval 30

# Generate detailed report to file
python monitor_system.py --format json --output /var/log/health_report.json

# Monitor specific resources only
python monitor_system.py --check cpu memory
```

---

## User Management

### manage_users.py

**Purpose**: Comprehensive Linux user account management with security policies and audit trails.

**Features**:

- Create, delete, and modify user accounts
- Lock/unlock accounts
- Set password policies
- Manage group memberships
- Bulk operations via CSV/JSON
- Audit logging

**Command-Line Options**:

```bash
usage: manage_users.py COMMAND [options]

commands:
  create               Create a new user account
  delete               Delete a user account
  modify               Modify an existing user
  lock                 Lock a user account
  unlock               Unlock a user account
  list                 List user accounts
  bulk-create          Create multiple users from file

create options:
  -u, --username USER  Username for the new account (required)
  -n, --full-name NAME Full name of the user
  -s, --shell SHELL    Login shell (default: /bin/bash)
  -d, --home-dir PATH  Home directory path
  -g, --groups GROUPS  Comma-separated list of groups
  --system             Create a system user
  --no-create-home     Do not create home directory
  --password-expire N  Password expiration in days (default: 90)
  --uid UID            Specific UID to assign
  --gid GID            Specific primary GID to assign

delete options:
  -u, --username USER  Username to delete (required)
  -r, --remove-home    Remove home directory
  -f, --force          Force deletion without confirmation
  --no-backup          Do not backup home directory before deletion

modify options:
  -u, --username USER  Username to modify (required)
  -s, --shell SHELL    New login shell
  --add-groups GROUPS  Comma-separated list of groups to add
  --remove-groups GROUPS  Comma-separated list of groups to remove
  -d, --home-dir PATH  New home directory
  --move-home          Move home directory contents to new location
  --expire-date DATE   Account expiration date (YYYY-MM-DD)
  --rename NEWNAME     New username

list options:
  --system-users       Include system users
  --no-groups          Do not show group membership

bulk-create options:
  -f, --file FILE      Path to CSV or JSON file (required)

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations without making changes
  --format {table,json,csv}
                       Output format (default: table)
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed
- `130` - Cancelled by user (KeyboardInterrupt)

**Output Formats**:

- **table**: Formatted text table
- **json**: Structured JSON output
- **csv**: CSV format

**Error Conditions**:

- Insufficient privileges (not root)
- Invalid username format
- User already exists (create)
- User does not exist (modify/delete)
- Invalid group names
- System user safety checks

**Security Features**:

- POSIX username validation
- System user protection (UID < 1000)
- Home directory backup before deletion
- Process termination before user deletion
- Password policy enforcement
- Audit logging to `/var/log/user_management/`

**Dependencies**:

- Python 3.6+
- Linux commands: useradd, userdel, usermod, chage, pkill

**Example Usage**:

```bash
# Create a new user
sudo python manage_users.py create --username johndoe --full-name "John Doe"

# Create with specific shell and groups
sudo python manage_users.py create --username johndoe --shell /bin/zsh \
    --groups sudo,docker --password-expire 90

# Delete user and home directory
sudo python manage_users.py delete --username johndoe --remove-home --force

# Modify user's groups
sudo python manage_users.py modify --username johndoe --add-groups docker,www-data

# Lock a user account
sudo python manage_users.py lock --username johndoe

# List all users
sudo python manage_users.py list --system-users --format json

# Bulk create from CSV
sudo python manage_users.py bulk-create --file users.csv
```

---

## System Updates

### update_system.py

**Purpose**: Automated system updates and package management across multiple Linux distributions.

**Supported Package Managers**:

- **apt** (Debian, Ubuntu, Linux Mint)
- **dnf** (Fedora, RHEL 8+, CentOS 8+, Rocky, AlmaLinux)
- **yum** (RHEL 7, CentOS 7, older Fedora)
- **zypper** (openSUSE, SLES)
- **pacman** (Arch Linux, Manjaro)

**Operations**:

- update: Refresh package lists/metadata
- upgrade: Upgrade all installed packages
- full-upgrade: Upgrade with dependency resolution
- install: Install specified packages
- remove: Remove specified packages
- search: Search for packages
- info: Show package information
- list-upgradable: List packages with available updates
- clean: Clean package cache
- autoremove: Remove unused dependencies

**Command-Line Options**:
```bash
usage: update_system.py ACTION [PACKAGES...] [options]

positional arguments:
  action               Package management action to perform
  packages             Packages to install/remove/search (if applicable)

optional arguments:
  -y, --yes            Automatic yes to prompts
  -v, --verbose        Enable verbose/debug output
  -q, --quiet          Suppress non-error output
  --dry-run            Print commands without executing them
  --purge              Remove configuration files (with 'remove' action)
  --package-manager {apt,dnf,yum,zypper,pacman}
                       Override automatic package manager detection
  --security-only      Only install security updates (apt/dnf only)
```

**Return Codes**:

- `0` - Operation successful
- Non-zero - Operation failed (specific to package manager)

**Output Formats**: Package manager native output

**Error Conditions**:

- Package manager not detected
- Unsupported package manager
- Missing package names for install/remove
- Package not found
- Dependency conflicts

**Dependencies**:

- Python 3.6+
- At least one supported package manager

**Example Usage**:

```bash
# Update package lists
python update_system.py update

# Upgrade all packages
python update_system.py upgrade --yes

# Install packages
python update_system.py install nginx postgresql redis

# Remove with purge
python update_system.py remove nginx --purge --yes

# Search for packages
python update_system.py search nginx

# List upgradable
python update_system.py list-upgradable

# Dry run
python update_system.py upgrade --dry-run
```

---

## Backup & Recovery

### backup_system.py

**Purpose**: Production-grade backup and restore utility with compression and integrity verification.

**Features**:

- Full and incremental backups (rsync)
- Archive-based backups (tar)
- Multiple compression formats (gzip, bzip2, xz)
- Backup verification with SHA-256 checksums
- Automatic backup rotation
- Restore functionality
- Metadata tracking

**Command-Line Options**:

```bash
usage: backup_system.py COMMAND [options]

commands:
  backup               Create a backup
  restore              Restore from a backup
  verify               Verify backup integrity
  list                 List available backups
  cleanup              Remove old backups

backup options:
  --source, -s PATH    Source directory to backup (required)
  --dest, -d PATH      Destination directory for backup (required)
  --method, -m {tar,rsync}
                       Backup method (default: tar)
  --compress, -c {none,gzip,bzip2,xz}
                       Compression type (default: gzip)
  --incremental, -i    Create incremental backup (rsync only)
  --exclude, -e PATTERN
                       Exclude pattern (can be specified multiple times)

restore options:
  --backup, -b PATH    Path to backup file or directory (required)
  --dest, -d PATH      Destination directory for restore (required)
  --no-verify          Skip verification before restore

verify options:
  --backup, -b PATH    Path to backup file to verify (required)

list options:
  --backup-dir, -d PATH
                       Directory containing backups (required)

cleanup options:
  --backup-dir, -d PATH
                       Directory containing backups (required)
  --keep-count, -k N   Number of backups to keep (default: 5)
  --keep-days N        Delete backups older than this many days

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations without making changes
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Output Formats**: Text with progress information, JSON metadata

**Error Handling**:

- Invalid paths
- Insufficient disk space
- Permission denied
- Corruption detected (verification)
- Backup file not found

**Dependencies**:

- Python 3.6+
- rsync (for rsync backups)
- tar (for archive backups)
- sha256sum or equivalent

**Example Usage**:

```bash
# Create full backup with gzip
python backup_system.py backup --source /home/user --dest /backup/home --compress gzip

# Create incremental backup
python backup_system.py backup --source /etc --dest /backup/etc \
    --method rsync --incremental

# Restore from backup
python backup_system.py restore --backup /backup/home/backup_20240101.tar.gz \
    --dest /restore/home

# Verify backup
python backup_system.py verify --backup /backup/home/backup_20240101.tar.gz

# List backups
python backup_system.py list --backup-dir /backup/home

# Cleanup old backups
python backup_system.py cleanup --backup-dir /backup/home --keep-count 5

# Dry run
python backup_system.py backup --source /home/user --dest /backup/home --dry-run
```

---

## Process Management

### process_management.py

**Purpose**: Comprehensive process monitoring and management with resource tracking.

**Features**:

- List all processes with filtering
- Monitor processes in real-time
- Search by name, PID, or user
- View detailed process information
- Kill or send signals to processes
- Tree view of process hierarchies
- Resource usage summary

**Command-Line Options**:

```bash
usage: process_management.py COMMAND [options]

commands:
  list                 List processes
  search               Search processes
  info                 Get process information
  monitor              Monitor a process
  kill                 Kill a process
  tree                 Show process tree
  summary              Resource usage summary

list options:
  -s, --sort {cpu,memory,pid,name,threads,rss}
                       Sort field (default: cpu)
  -l, --limit N        Maximum number of processes
  -u, --user USER      Filter by username
  --status STATUS      Filter by status
  --min-cpu PCT        Minimum CPU percent
  --min-memory PCT     Minimum memory percent

search options:
  pattern              Search pattern (required)
  -c, --cmdline        Search in command line (default: true)
  -i, --case-sensitive Case-sensitive search

info options:
  pid                  Process ID (required)
  --children           Include child processes

monitor options:
  pid                  Process ID to monitor (required)
  -i, --interval SECONDS
                       Monitoring interval (default: 1.0)
  -d, --duration SECONDS
                       Total duration

kill options:
  pid                  Process ID to kill
  -n, --name NAME      Process name to kill
  -s, --signal {SIGTERM,SIGKILL,SIGHUP,SIGINT,SIGSTOP,SIGCONT}
                       Signal to send (default: SIGTERM)
  --exact              Exact name match only

tree options:
  pid                  Root process ID (optional)

global options:
  -f, --format {text,json,csv}
                       Output format (default: text)
  -o, --output FILE    Output file
  -v, --verbose        Verbose output
  -q, --quiet          Quiet mode
```

**Exit Codes**:

- `0` - Success
- `1` - Operation failed
- `2` - Error occurred

**Output Formats**:

- **text**: Formatted table
- **json**: Structured JSON
- **csv**: CSV format

**Error Conditions**:

- Process not found
- Access denied
- Invalid signal
- Permission denied

**Dependencies**:

- Python 3.6+
- psutil library

**Example Usage**:

```bash
# List all processes
python process_management.py list

# Top 10 by CPU
python process_management.py list --sort cpu --limit 10

# Search by name
python process_management.py search python

# Process details
python process_management.py info 1234

# Monitor process
python process_management.py monitor 1234 --interval 2

# Kill process
python process_management.py kill 1234 --signal SIGTERM

# Process tree
python process_management.py tree

# Resource summary
python process_management.py summary
```

---

## Network Diagnostics

### network_diagnostics.py

**Purpose**: Comprehensive network troubleshooting and diagnostics toolkit.

**Features**:

- Ping connectivity tests
- DNS resolution (forward and reverse)
- TCP/UDP port connectivity checks
- Traceroute functionality
- Network interface information
- Active connection listing

**Command-Line Options**:

```bash
usage: network_diagnostics.py COMMAND [options]

commands:
  ping                 Ping a host
  dns                  DNS lookup
  port-check           Check if ports are open
  traceroute           Trace route to destination
  interfaces           Show network interfaces
  connections          Show active connections
  diagnose             Run full diagnostic suite

ping options:
  host                 Hostname or IP to ping (required)
  -c, --count N        Number of ping packets (default: 4)

dns options:
  hostname             Hostname or IP to lookup (required)
  -r, --reverse        Perform reverse DNS lookup

port-check options:
  host                 Hostname or IP to check (required)
  ports                Port numbers to check (required)
  -p, --protocol {tcp,udp}
                       Protocol (default: tcp)

traceroute options:
  host                 Destination hostname or IP (required)
  -m, --max-hops N     Maximum number of hops (default: 30)

connections options:
  -k, --kind {inet,inet4,inet6,tcp,udp,all}
                       Connection type (default: inet)

diagnose options:
  host                 Target hostname or IP (required)

global options:
  -f, --format {text,json,csv}
                       Output format (default: text)
  -o, --output FILE    Output file (default: stdout)
  -t, --timeout SECONDS
                       Timeout in seconds (default: 5)
  -v, --verbose        Enable verbose logging
  -q, --quiet          Suppress non-essential output
```

**Exit Codes**:

- `0` - All tests passed
- `1` - Some tests failed
- `2` - Critical error occurred

**Output Formats**:

- **text**: Human-readable report
- **json**: Structured JSON
- **csv**: CSV format

**Error Handling**:

- Invalid host names
- Network timeouts
- Permission denied (raw sockets)
- Command not found (traceroute)

**Dependencies**:

- Python 3.6+
- psutil library
- ping, traceroute commands (system)

**Example Usage**:

```bash
# Ping a host
python network_diagnostics.py ping google.com

# DNS lookup
python network_diagnostics.py dns example.com

# Reverse DNS
python network_diagnostics.py dns 8.8.8.8 --reverse

# Check ports
python network_diagnostics.py port-check 192.168.1.1 22 80 443

# Traceroute
python network_diagnostics.py traceroute 8.8.8.8

# Show interfaces
python network_diagnostics.py interfaces --format json

# Active connections
python network_diagnostics.py connections

# Full diagnostic
python network_diagnostics.py diagnose google.com --format json
```

---

## Disk Management

### disk_management.py

**Purpose**: Production-grade disk partition and filesystem management.

**Features**:

- List disks, partitions, and mount points
- Disk usage and SMART status
- Create, delete, and resize partitions
- Format partitions with various filesystems
- Mount and unmount filesystems
- Filesystem checking and repair

**Command-Line Options**:

```bash
usage: disk_management.py COMMAND [options]

commands:
  list                 List all disks and partitions
  info                 Show detailed disk information
  usage                Show disk usage for mounted filesystems
  format               Format a partition (DANGEROUS)
  mount                Mount a filesystem
  unmount              Unmount a filesystem
  check                Check filesystem integrity
  create-partition     Create a new partition (DANGEROUS)
  delete-partition     Delete a partition (DANGEROUS)

list options:
  --json               Output in JSON format

info options:
  device               Device path (e.g., /dev/sda) (required)

format options:
  device               Partition to format (required)
  --filesystem, -f {ext4,ext3,xfs,btrfs,ntfs,fat32,exfat,swap}
                       Filesystem type (required)
  --label, -l LABEL    Filesystem label

mount options:
  device               Device to mount (required)
  mountpoint           Directory to mount to (required)
  --options, -o OPTIONS
                       Mount options (e.g., 'ro,noexec')
  --type, -t TYPE      Filesystem type

unmount options:
  target               Device or mount point to unmount (required)
  --force, -f          Force unmount (may cause data loss)
  --lazy, -l           Lazy unmount

check options:
  device               Device to check (required)
  --repair, -r         Attempt to repair errors

create-partition options:
  device               Disk device (required)
  --size, -s SIZE      Partition size (e.g., '10G', '500M')
  --type, -t {primary,extended,logical}
                       Partition type (default: primary)

delete-partition options:
  device               Partition to delete (required)

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations without making changes
  --force              Skip confirmation prompts (DANGEROUS)
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Output Formats**:

- Text tables
- JSON (for list and info)

**Error Handling**:

- Invalid device paths
- Permission denied
- Mounted partition (when unsafe)
- System disk protection

**Security Features**:

- Root privilege verification
- Multiple confirmation prompts
- Mounted partition checks
- System disk warnings
- Dry-run mode

**Dependencies**:

- Python 3.6+
- lsblk, fdisk, parted, mkfs.*, mount, umount
- smartctl (optional, for SMART data)

**Example Usage**:

```bash
# List disks
python disk_management.py list

# Detailed info
python disk_management.py info /dev/sda

# Disk usage
python disk_management.py usage

# Format partition
sudo python disk_management.py format /dev/sdb1 --filesystem ext4 --label mydata

# Mount partition
sudo python disk_management.py mount /dev/sdb1 /mnt/data

# Unmount
sudo python disk_management.py unmount /mnt/data

# Check filesystem
sudo python disk_management.py check /dev/sdb1 --repair
```

---

## Log Management

### log_rotation.py

**Purpose**: Production-grade log rotation management with logrotate integration.

**Features**:

- Create and manage logrotate configurations
- Custom rotation policies (size-based, time-based)
- Multiple compression formats
- Log rotation preview and testing
- Direct log rotation without logrotate
- Log cleanup and archival

**Command-Line Options**:

```bash
usage: log_rotation.py COMMAND [options]

commands:
  list                 List logrotate configurations
  status               Show log file status
  create               Create a new logrotate configuration
  delete               Delete a logrotate configuration
  test                 Test a logrotate configuration
  rotate               Force rotation of a log file
  cleanup              Clean up old rotated logs
  archive              Archive old logs

status options:
  logs                 Log files to check (optional)

create options:
  path                 Log file path or glob pattern (required)
  --name, -n NAME      Configuration file name
  --rotate, -r N       Number of rotated files to keep (default: 7)
  --size, -s SIZE      Rotate when file reaches size (e.g., 10M, 100K)
  --daily              Rotate daily
  --weekly             Rotate weekly
  --monthly            Rotate monthly
  --compress, -c {none,gzip,bzip2,xz}
                       Compression (default: gzip)
  --no-delay-compress  Compress immediately instead of on next rotation
  --copy-truncate      Copy and truncate instead of moving
  --post-rotate CMD    Command to run after rotation
  --max-age N          Delete rotated logs older than N days

delete options:
  name                 Configuration file name (required)

test options:
  config               Path to configuration file (required)

rotate options:
  log                  Log file to rotate (required)
  --config PATH        Path to configuration file to use

cleanup options:
  directory            Directory containing logs (required)
  --older-than N       Delete files older than N days (default: 90)
  --pattern PATTERN    Glob pattern for log files (default: *.log*)

archive options:
  directory            Directory containing logs (required)
  --dest, -d PATH      Destination directory for archive (required)
  --older-than N       Archive files older than N days (default: 30)
  --compress, -c {none,gzip,bzip2,xz}
                       Compression (default: gzip)

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations without making changes
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Output Formats**: Text with status information

**Error Conditions**:

- Permission denied
- Configuration syntax errors
- Invalid log paths
- logrotate not found

**Dependencies**:

- Python 3.6+
- logrotate (for managed rotation)
- tar, gzip/bzip2/xz (for archival)

**Example Usage**:

```bash
# List configurations
python log_rotation.py list

# Show status
python log_rotation.py status /var/log/myapp.log

# Create policy
sudo python log_rotation.py create /var/log/myapp.log --rotate 7 --daily --compress gzip

# Test configuration
python log_rotation.py test /etc/logrotate.d/myapp

# Force rotation
sudo python log_rotation.py rotate /var/log/myapp.log

# Cleanup old logs
python log_rotation.py cleanup /var/log/myapp --older-than 90

# Archive logs
python log_rotation.py archive /var/log/myapp --dest /backup/logs --older-than 30
```

---

## Task Scheduling

### schedule_tasks.py

**Purpose**: Cron job management with human-readable scheduling syntax.

**Features**:

- Create, list, and remove cron jobs
- Human-readable schedule syntax
- Validate cron expressions
- Backup crontab before modifications
- Support for special schedules (@hourly, @daily, etc.)

**Command-Line Options**:

```bash
usage: schedule_tasks.py COMMAND [options]

commands:
  list                 List cron jobs
  add                  Add a new cron job
  remove               Remove a cron job
  backup               Backup crontab
  validate             Validate a cron expression

list options:
  --user USER          User whose crontab to list (requires root)

add options:
  --schedule EXPR      Cron schedule expression (e.g., '30 2 * * *' or '@hourly')
  --every FREQ         Human-readable frequency (e.g., 'day', '5 minutes')
  --at TIME            Time for daily/weekly jobs (e.g., '14:30')
  --command, -c CMD    Command to execute (required)
  --comment TEXT       Comment to add before the cron job
  --user USER          User whose crontab to modify (requires root)

remove options:
  --pattern PATTERN    Pattern to match in the cron job
  --line N             Line number to remove (from list output)
  --user USER          User whose crontab to modify (requires root)
  -y, --yes            Skip confirmation prompt

backup options:
  --output, -o FILE    Output file path (auto-generated if not specified)
  --user USER          User whose crontab to backup (requires root)

validate options:
  --schedule, -s EXPR  Cron schedule expression to validate (required)

global options:
  -v, --verbose        Enable verbose output
  -q, --quiet          Suppress non-error output
  --dry-run            Print actions without executing
```

**Special Schedules**:

- `@hourly` - Run once per hour (0 * * * *)
- `@daily` - Run once per day at midnight (0 0 * * *)
- `@weekly` - Run once per week on Sunday (0 0 * * 0)
- `@monthly` - Run once per month on the 1st (0 0 1 * *)
- `@yearly` - Run once per year on Jan 1st (0 0 1 1 *)
- `@reboot` - Run at system startup

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Output Formats**: Text listing with line numbers

**Error Handling**:

- Invalid cron expressions
- crontab command not found
- Permission denied
- Invalid user

**Dependencies**:

- Python 3.6+
- crontab command

**Example Usage**:

```bash
# List cron jobs
python schedule_tasks.py list

# Add hourly job
python schedule_tasks.py add --schedule "@hourly" --command "/path/to/script.sh"

# Add job with time
python schedule_tasks.py add --every "day" --at "03:00" --command "/path/to/backup.sh"

# Add job every 5 minutes
python schedule_tasks.py add --every "5 minutes" --command "/path/to/check.sh"

# Remove by pattern
python schedule_tasks.py remove --pattern "backup.sh"

# Remove by line number
python schedule_tasks.py remove --line 3

# Backup crontab
python schedule_tasks.py backup --output /backup/crontab.txt

# Validate expression
python schedule_tasks.py validate --schedule "30 2 * * *"
```

---

## Firewall Configuration

### configure_firewall.py

**Purpose**: Unified firewall management across multiple backends (ufw, firewalld, iptables).

**Supported Backends**:

- ufw (Uncomplicated Firewall)
- firewalld
- iptables (direct)

**Features**:

- Automatic backend detection
- Add, remove, and list rules
- Enable/disable firewall
- Port management
- IP-based rules
- Service-based rules (firewalld)
- Rule backup and restore

**Command-Line Options**:

```bash
usage: configure_firewall.py COMMAND [options]

commands:
  status               Show firewall status
  enable               Enable firewall
  disable              Disable firewall
  allow                Allow traffic
  deny                 Deny traffic
  list                 List all rules
  backup               Backup current rules
  restore              Restore rules from backup

allow/deny options:
  --port PORT          Port or port range (e.g., 80, 8000-8080)
  --protocol {tcp,udp,both}
                       Protocol (default: tcp)
  --from-ip IP         Source IP or subnet
  --to-ip IP           Destination IP
  --service SERVICE    Service name (firewalld only)

list options:
  --verbose, -v        Show detailed rule information

backup options:
  --output, -o FILE    Output file path (required)

restore options:
  --input, -i FILE     Input file path (required)

global options:
  --backend {ufw,firewalld,iptables}
                       Force specific backend
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations without making changes
  -y, --yes            Skip confirmation prompts
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Output Formats**: Text with rule listings

**Error Handling**:

- Backend not available
- Permission denied
- Invalid port numbers
- Invalid IP addresses
- Lockout prevention

**Security Features**:

- Root privilege verification
- Confirmation for destructive operations
- Automatic backup before changes
- Input validation
- SSH lockout prevention

**Dependencies**:

- Python 3.6+
- One of: ufw, firewalld, iptables

**Example Usage**:

```bash
# Show status
sudo python configure_firewall.py status

# Allow port
sudo python configure_firewall.py allow --port 80 --protocol tcp

# Allow port range
sudo python configure_firewall.py allow --port 8000-8080 --protocol tcp

# Allow from IP
sudo python configure_firewall.py allow --from-ip 192.168.1.100

# Deny IP
sudo python configure_firewall.py deny --from-ip 10.0.0.50

# List rules
sudo python configure_firewall.py list --verbose

# Enable firewall
sudo python configure_firewall.py enable

# Backup rules
sudo python configure_firewall.py backup --output /backup/firewall_rules.json

# Restore rules
sudo python configure_firewall.py restore --input /backup/firewall_rules.json
```

---

## Software Installation

### install_software.py

**Purpose**: Unified software installation across multiple package managers.

**Supported Package Managers**:

- apt/dpkg (Debian, Ubuntu)
- yum/rpm (RHEL 7, CentOS 7)
- dnf (Fedora, RHEL 8+)
- snap
- flatpak

**Features**:

- Auto-detect package manager
- Dependency resolution
- Conflict detection
- Batch installation from manifest
- Pre/post installation hooks
- Rollback support

**Command-Line Options**:

```bash
usage: install_software.py COMMAND [options]

commands:
  install              Install packages
  remove               Remove packages
  update               Update package index
  check-conflicts      Check for package conflicts
  list-managers        List available package managers

install options:
  packages             Package names to install
  --manager {apt,yum,dnf,snap,flatpak}
                       Package manager to use
  --manifest FILE      Install from manifest file (JSON/YAML)
  --yes, -y            Automatic yes to prompts

remove options:
  packages             Package names to remove
  --manager MANAGER    Package manager to use
  --yes, -y            Automatic yes to prompts

check-conflicts options:
  packages             Package names to check

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations
  --log-file FILE      Log file path
```

**Manifest File Format** (JSON):

```json
{
  "packages": [
    {"name": "nginx", "manager": "apt"},
    {"name": "postgresql", "manager": "apt"}
  ]
}
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Error Handling**:

- Package not found
- Dependency conflicts
- Installation failures
- Permission denied

**Dependencies**:

- Python 3.6+
- At least one supported package manager

**Example Usage**:

```bash
# Install single package
sudo python install_software.py install nginx

# Install with specific manager
sudo python install_software.py install --manager apt nginx curl vim

# Install from manifest
sudo python install_software.py install --manifest packages.json

# Check conflicts
python install_software.py check-conflicts nginx apache2

# List managers
python install_software.py list-managers

# Remove package
sudo python install_software.py remove nginx
```

---

## Software Inventory

### software_inventory.py

**Purpose**: Comprehensive software inventory management and tracking.

**Features**:

- Multi-package-manager inventory
- Export in JSON, CSV, YAML formats
- Version tracking
- Change detection
- Diff comparison between inventories
- Package categorization

**Supported Sources**:

- apt/dpkg packages
- rpm/yum/dnf packages
- snap packages
- flatpak packages
- pip packages (Python)

**Command-Line Options**:

```bash
usage: software_inventory.py COMMAND [options]

commands:
  collect              Generate software inventory
  list                 List installed packages
  diff                 Compare two inventories
  report               Generate compliance report
  import               Import inventory for tracking

collect options:
  --output, -o FILE    Output file path
  --format {json,csv,yaml,table}
                       Output format (default: json)
  --manager MANAGER    Only collect from specific manager

list options:
  --filter PATTERN     Filter pattern

diff options:
  old_inventory        Path to old inventory file
  new_inventory        Path to new inventory file

report options:
  --baseline FILE      Baseline/approved packages file

import options:
  inventory            Inventory file to import
  --database FILE      Database file path

global options:
  -v, --verbose        Enable verbose output
  -q, --quiet          Suppress non-essential output
```

**Output Formats**:

- **json**: Structured JSON with full details
- **csv**: CSV format for spreadsheets
- **yaml**: YAML format
- **table**: Human-readable table

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Error Handling**:

- Package manager not available
- File I/O errors
- Invalid inventory format

**Dependencies**:

- Python 3.6+
- Package managers for collection

**Example Usage**:

```bash
# Collect inventory
python software_inventory.py collect --output inventory.json

# Export as CSV
python software_inventory.py collect --format csv --output inventory.csv

# Compare inventories
python software_inventory.py diff inventory_old.json inventory_new.json

# List with filter
python software_inventory.py list --filter "nginx*"

# Compliance report
python software_inventory.py report --baseline approved_packages.json
```

---

## Compliance & Auditing

### audit_compliance.py

**Purpose**: System compliance auditing and security baseline verification.

**Features**:
- Security configuration audits
- CIS benchmark checks
- File permission audits
- Service configuration verification
- Compliance reporting
- Remediation recommendations

**Audit Categories**:
- File permissions
- Service configurations
- User accounts
- Network settings
- Firewall rules
- Package installations

**Command-Line Options**:
```
usage: audit_compliance.py COMMAND [options]

commands:
  audit                Run compliance audit
  report               Generate compliance report
  remediate            Apply remediation actions
  list-checks          List available compliance checks

audit options:
  --profile {cis,pci-dss,custom}
                       Compliance profile
  --category CATEGORY  Specific category to audit
  --output, -o FILE    Output file path

report options:
  --audit-file FILE    Audit results file
  --format {text,json,html,pdf}
                       Report format

remediate options:
  --audit-file FILE    Audit results file
  --dry-run            Show what would be changed
  --force              Apply without confirmation

global options:
  -v, --verbose        Enable verbose output
  --log-file FILE      Log file path
```

**Return Codes**:

- `0` - Fully compliant
- `1` - Non-compliant items found
- `2` - Audit error

**Output Formats**:

- Text reports
- JSON structured data
- HTML reports
- PDF reports (requires wkhtmltopdf)

**Dependencies**:

- Python 3.6+
- System utilities (based on checks)

**Example Usage**:

```bash
# Run full audit
sudo python audit_compliance.py audit --profile cis --output audit_results.json

# Generate report
python audit_compliance.py report --audit-file audit_results.json --format html

# List available checks
python audit_compliance.py list-checks

# Apply remediation
sudo python audit_compliance.py remediate --audit-file audit_results.json --dry-run
```

---

## Incident Response

### incident_response.py

**Purpose**: Automated incident response and forensics data collection.

**Features**:

- System state capture
- Log collection
- Process snapshots
- Network connection capture
- File integrity verification
- Timeline generation

**Data Collection**:

- Running processes
- Network connections
- Open files
- System logs
- User activity
- File modifications

**Command-Line Options**:

```bash
usage: incident_response.py COMMAND [options]

commands:
  capture              Capture system state
  analyze              Analyze captured data
  timeline             Generate incident timeline
  export               Export collected data

capture options:
  --output, -o DIR     Output directory for captured data
  --quick              Quick capture (minimal data)
  --full               Full capture (all available data)
  --include CATEGORY   Specific categories to capture

analyze options:
  --capture-dir DIR    Captured data directory
  --report FILE        Analysis report output

timeline options:
  --capture-dir DIR    Captured data directory
  --start TIME         Timeline start time
  --end TIME           Timeline end time

export options:
  --capture-dir DIR    Captured data directory
  --format {tar,zip}   Export format
  --output FILE        Export file path

global options:
  -v, --verbose        Enable verbose output
  --preserve-evidence  Read-only mode (no system changes)
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Output**: Directory structure with categorized data

**Security Considerations**:

- Preserve evidence integrity
- Minimal system impact
- Secure storage of captured data
- Chain of custody logging

**Dependencies**:

- Python 3.6+
- psutil library
- Various system utilities

**Example Usage**:

```bash
# Quick capture
sudo python incident_response.py capture --quick --output /evidence/incident_001

# Full capture
sudo python incident_response.py capture --full --output /evidence/incident_001

# Analyze
python incident_response.py analyze --capture-dir /evidence/incident_001 \
    --report analysis_report.html

# Generate timeline
python incident_response.py timeline --capture-dir /evidence/incident_001

# Export
python incident_response.py export --capture-dir /evidence/incident_001 \
    --format tar --output incident_001.tar.gz
```

---

## Remote Access

### remote_access.py

**Purpose**: Secure remote access configuration and key management.

**Features**:

- SSH key generation and management
- Authorized keys configuration
- SSH config file management
- SSH connection testing
- Port forwarding setup
- SSH tunneling

**Command-Line Options**:

```bash
usage: remote_access.py COMMAND [options]

commands:
  generate-key         Generate SSH key pair
  add-key              Add public key to authorized_keys
  remove-key           Remove key from authorized_keys
  list-keys            List authorized keys
  test-connection      Test SSH connection
  configure            Configure SSH client
  tunnel               Set up SSH tunnel

generate-key options:
  --output FILE        Output file for private key
  --type {rsa,ed25519,ecdsa}
                       Key type (default: ed25519)
  --bits N             Key size in bits
  --comment TEXT       Key comment

add-key options:
  --key FILE           Public key file
  --user USER          Target user (default: current)
  --host HOST          Remote host
  --restrict           Add command restrictions

remove-key options:
  --fingerprint FP     Key fingerprint to remove
  --user USER          Target user

test-connection options:
  --host HOST          Remote host (required)
  --user USER          Remote user
  --port PORT          SSH port (default: 22)
  --key FILE           Private key file

tunnel options:
  --local-port PORT    Local port
  --remote-host HOST   Remote host
  --remote-port PORT   Remote port
  --ssh-host HOST      SSH server host

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Error Handling**:

- Invalid key formats
- Permission denied
- Connection failures
- Invalid host/port

**Security Features**:

- Secure key generation
- Proper file permissions (600/700)
- Key fingerprint verification
- No password storage

**Dependencies**:

- Python 3.6+
- ssh-keygen, ssh commands

**Example Usage**:

```bash
# Generate key
python remote_access.py generate-key --output ~/.ssh/id_ed25519 --type ed25519

# Add key
python remote_access.py add-key --key ~/.ssh/id_rsa.pub --host remotehost

# List keys
python remote_access.py list-keys

# Test connection
python remote_access.py test-connection --host remotehost --user admin

# Set up tunnel
python remote_access.py tunnel --local-port 8080 --remote-host localhost \
    --remote-port 80 --ssh-host jumphost
```

---

## Virtualization Management

### virtualization_management.py

**Purpose**: Virtual machine and container management across multiple platforms.

**Supported Platforms**:

- KVM/QEMU (libvirt)
- VirtualBox
- Docker
- LXC/LXD

**Features**:

- List VMs/containers
- Start, stop, restart VMs
- Create and delete VMs
- Snapshot management
- Resource allocation
- Network configuration

**Command-Line Options**:

```bash
usage: virtualization_management.py COMMAND [options]

commands:
  list                 List VMs/containers
  start                Start VM/container
  stop                 Stop VM/container
  restart              Restart VM/container
  create               Create new VM/container
  delete               Delete VM/container
  snapshot             Manage snapshots
  info                 Show VM/container information

list options:
  --platform {kvm,virtualbox,docker,lxc}
                       Platform to query
  --all                Include stopped VMs

start/stop/restart options:
  name                 VM/container name (required)
  --platform PLATFORM  Platform

create options:
  name                 VM/container name (required)
  --platform PLATFORM  Platform
  --image IMAGE        Base image
  --memory SIZE        Memory size (MB)
  --cpus N             Number of CPUs
  --disk SIZE          Disk size (GB)

snapshot options:
  name                 VM/container name (required)
  --action {create,list,restore,delete}
  --snapshot-name NAME Snapshot name

info options:
  name                 VM/container name (required)

global options:
  -v, --verbose        Enable verbose output
  --dry-run            Simulate operations
```

**Return Codes**:

- `0` - Operation successful
- `1` - Operation failed

**Error Handling**:

- Platform not available
- VM/container not found
- Insufficient resources
- Permission denied

**Dependencies**:

- Python 3.6+
- Platform-specific tools (virsh, vboxmanage, docker, lxc)

**Example Usage**:

```bash
# List VMs
python virtualization_management.py list --platform kvm

# Start VM
python virtualization_management.py start myvm --platform kvm

# Create VM
python virtualization_management.py create newvm --platform kvm \
    --memory 2048 --cpus 2 --disk 20

# Snapshot
python virtualization_management.py snapshot myvm --action create \
    --snapshot-name backup_20240101

# VM info
python virtualization_management.py info myvm
```

---

## Common Exit Codes

All scripts follow a common exit code convention:

- `0` - Successful operation
- `1` - Operation failed (general error)
- `2` - Critical error or invalid usage
- `3` - Error occurred during execution
- `130` - Operation cancelled by user (SIGINT)

## Common Options

Most scripts support these common options:

- `-v, --verbose` - Enable verbose/debug output
- `-q, --quiet` - Suppress non-essential output
- `--dry-run` - Simulate operations without making changes
- `-h, --help` - Show help message
- `--version` - Show version information

## Common Dependencies

Most scripts require:

- Python 3.6 or later
- Root/sudo privileges (for system modification scripts)
- Linux operating system (Ubuntu, Debian, RHEL, CentOS, etc.)

## Security Best Practices

When using these tools:

1. **Always backup** before making system changes
2. **Use dry-run mode** to preview changes
3. **Review logs** in `/var/log/` for audit trails
4. **Validate inputs** before running destructive operations
5. **Test in non-production** environments first
6. **Maintain version control** of configuration files
7. **Document changes** for compliance and auditing

## Getting Help

For detailed help on any script:

```bash
python <script_name>.py --help
python <script_name>.py <command> --help
```

## Error Reporting

All scripts log errors to:

- Console (stdout/stderr)
- Log files in `/var/log/` (when permitted)

Review logs for detailed error information and debugging.

---

**Last Updated**: 2026-01-03
**Version**: 1.0.0
**Maintainer**: System Administration Toolkit
