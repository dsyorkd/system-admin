# System Administration Examples

This guide provides practical, step-by-step workflows for common system administration scenarios using the system-admin toolkit scripts.

## Table of Contents

1. [Deploying a New Service](#1-deploying-a-new-service)
2. [Troubleshooting a Performance Issue](#2-troubleshooting-a-performance-issue)
3. [Setting Up a New User](#3-setting-up-a-new-user)
4. [Hardening a System](#4-hardening-a-system)
5. [Backup and Recovery](#5-backup-and-recovery)
6. [Responding to an Incident](#6-responding-to-an-incident)
7. [Routine Maintenance](#7-routine-maintenance)

---

## 1. Deploying a New Service

**Goal:** Deploy a new web application service (e.g., nginx) with proper configuration, monitoring, and startup behavior.

### Step-by-Step Commands

#### Step 1: Install the service
```bash
# Check if package is available
apt search nginx

# Install the service
apt install -y nginx

# Verify installation
nginx -v
```

**Expected Output:**
```
nginx version: nginx/1.18.0 (Ubuntu)
```

**What to Check:**
- Binary is installed in `/usr/sbin/nginx`
- Configuration directory exists at `/etc/nginx/`
- Service unit file exists at `/lib/systemd/system/nginx.service`

#### Step 2: Configure the service
```bash
# Backup default configuration
cp /etc/nginx/nginx.conf /etc/nginx/nginx.conf.backup

# Edit configuration as needed
vim /etc/nginx/sites-available/myapp.conf

# Create symlink to enable site
ln -s /etc/nginx/sites-available/myapp.conf /etc/nginx/sites-enabled/

# Test configuration syntax
nginx -t
```

**Expected Output:**
```
nginx: the configuration file /etc/nginx/nginx.conf syntax is ok
nginx: configuration file /etc/nginx/nginx.conf test is successful
```

**What to Check:**
- No syntax errors in configuration
- All referenced files and directories exist
- Port bindings don't conflict with existing services

#### Step 3: Start and enable the service
```bash
# Start the service
systemctl start nginx

# Check immediate status
systemctl status nginx

# Enable service to start on boot
systemctl enable nginx

# Verify it's enabled
systemctl is-enabled nginx
```

**Expected Output (status):**
```
● nginx.service - A high performance web server
     Loaded: loaded (/lib/systemd/system/nginx.service; enabled)
     Active: active (running) since Fri 2026-01-03 10:30:00 UTC; 5s ago
   Main PID: 12345 (nginx)
      Tasks: 3
     Memory: 4.5M
     CGroup: /system.slice/nginx.service
             ├─12345 nginx: master process /usr/sbin/nginx
             └─12346 nginx: worker process
```

**What to Check:**
- Active state is "active (running)"
- No error messages in the status output
- Process has expected number of workers

#### Step 4: Monitor the service
```bash
# Check if service is listening on expected ports
ss -tlnp | grep nginx

# View recent logs
journalctl -u nginx -n 50 --no-pager

# Follow logs in real-time
journalctl -u nginx -f

# Test the service
curl -I http://localhost:80
```

**Expected Output (ss):**
```
LISTEN  0  128  0.0.0.0:80  0.0.0.0:*  users:(("nginx",pid=12346,fd=6))
LISTEN  0  128     [::]:80     [::]:*  users:(("nginx",pid=12346,fd=7))
```

**What to Check:**
- Service is listening on correct port(s)
- No error messages in logs
- HTTP response code is 200 or expected value
- Response time is reasonable

#### Step 5: Set up monitoring (optional)
```bash
# Create a simple health check script
cat > /usr/local/bin/check_nginx.sh << 'EOF'
#!/bin/bash
if ! systemctl is-active --quiet nginx; then
    echo "CRITICAL: nginx is not running"
    exit 2
fi
if ! curl -sf http://localhost:80 > /dev/null; then
    echo "WARNING: nginx not responding"
    exit 1
fi
echo "OK: nginx is healthy"
exit 0
EOF

chmod +x /usr/local/bin/check_nginx.sh

# Test the health check
/usr/local/bin/check_nginx.sh
```

**Common Pitfalls:**
- Forgetting to enable the service (won't start on reboot)
- Not testing configuration before restarting (can break running service)
- Firewall blocking the service port
- SELinux/AppArmor preventing service from accessing files
- Port already in use by another service

---

## 2. Troubleshooting a Performance Issue

**Goal:** Identify and resolve a system performance problem (high CPU, memory, or I/O).

### Step-by-Step Commands

#### Step 1: Gather initial system metrics
```bash
# Check overall system load
uptime

# Quick resource overview
top -bn1 | head -20

# Check memory usage
free -h

# Check disk I/O
iostat -x 1 5

# Check disk space
df -h
```

**Expected Output (uptime):**
```
10:45:23 up 15 days, 3:42, 2 users, load average: 0.52, 0.58, 0.61
```

**What to Check:**
- Load average relative to CPU count (high if > number of CPUs)
- Memory usage (swap usage indicates memory pressure)
- Disk I/O wait times (%iowait in iostat)
- Disk space (>90% is concerning)

#### Step 2: Identify resource-intensive processes
```bash
# Top CPU consumers
ps aux --sort=-%cpu | head -10

# Top memory consumers
ps aux --sort=-%mem | head -10

# Processes in uninterruptible sleep (usually I/O wait)
ps aux | awk '$8 ~ /D/ {print}'

# Check for zombie processes
ps aux | awk '$8 ~ /Z/ {print}'
```

**Expected Output (CPU consumers):**
```
USER       PID %CPU %MEM    VSZ   RSS TTY      STAT START   TIME COMMAND
www-data  1234 85.3  5.2 456789 98765 ?        R    10:30   2:15 /usr/bin/app
mysql     5678 12.1 15.3 987654 234567 ?       Ssl  09:00   5:43 /usr/sbin/mysqld
```

**What to Check:**
- Any single process using excessive CPU (>80% sustained)
- Multiple processes competing for resources
- Unusual or unexpected processes
- Zombie processes (indicate parent process issues)

#### Step 3: Analyze the problematic process
```bash
# Get detailed process information
PID=1234  # Replace with actual PID

# Process details
ps -fp $PID

# Process threads
ps -Lf -p $PID

# Open files and connections
lsof -p $PID | head -20

# System calls (sample for 10 seconds)
strace -c -p $PID -f sleep 10

# Check process limits
cat /proc/$PID/limits
```

**Expected Output (lsof):**
```
COMMAND  PID     USER   FD   TYPE DEVICE SIZE/OFF    NODE NAME
app     1234 www-data  cwd    DIR  253,1     4096 1234567 /var/www/app
app     1234 www-data  txt    REG  253,1   123456 7654321 /usr/bin/app
app     1234 www-data    3u  sock    0,9      0t0   98765 TCP *:8080 (LISTEN)
app     1234 www-data    4u  IPv4  98766      0t0     TCP server:8080->client:45678 (ESTABLISHED)
```

**What to Check:**
- Number of open file descriptors (close to limit?)
- Number of threads (thread leak?)
- Types of system calls (lots of futex = lock contention)
- Network connections (connection leak?)

#### Step 4: Examine logs for errors
```bash
# Application logs
journalctl -u myapp -n 100 --no-pager

# System errors
journalctl -p err -n 50 --no-pager

# Kernel messages
dmesg | tail -50

# Check for OOM (Out of Memory) kills
journalctl -k | grep -i "killed process"
```

**Expected Output (OOM kill):**
```
Jan 03 10:30:15 server kernel: Out of memory: Killed process 1234 (app) total-vm:456789kB, anon-rss:234567kB, file-rss:0kB
```

**What to Check:**
- Repeated error patterns
- OOM killer activity
- Disk errors or filesystem issues
- Application-specific error messages

#### Step 5: Identify bottleneck and remediate
```bash
# For CPU bottleneck: Check if process can be optimized or needs more resources
# Profile the application if possible
perf top -p $PID  # If perf is available

# For Memory bottleneck: Check for memory leaks
# Monitor memory over time
while true; do ps -p $PID -o pid,vsz,rss,cmd; sleep 5; done

# For I/O bottleneck: Check what files are being accessed
# Monitor I/O
iotop -p $PID

# For network bottleneck: Monitor network usage
iftop -f "port 8080"  # If iftop is available
```

**What to Check:**
- CPU: Hot code paths, inefficient algorithms
- Memory: Growing RSS over time indicates leak
- I/O: Excessive random I/O, missing indexes in databases
- Network: Connection pool exhaustion, chatty protocols

#### Step 6: Apply fixes
```bash
# Example fixes based on bottleneck:

# Restart service if it's leaking memory
systemctl restart myapp

# Adjust resource limits if hitting limits
# Edit /etc/systemd/system/myapp.service.d/override.conf
systemctl edit myapp
# Add:
# [Service]
# LimitNOFILE=65535

systemctl daemon-reload
systemctl restart myapp

# Nice process if it's CPU-hogging but not critical
renice -n 10 -p $PID

# Monitor after fix
watch -n 5 'ps -fp $PID'
```

**Common Pitfalls:**
- Restarting service without understanding root cause
- Not monitoring after applying fix
- Changing multiple things at once (can't identify what helped)
- Not documenting findings and fixes
- Ignoring trending issues (small problems become big)

---

## 3. Setting Up a New User

**Goal:** Create a new user account with appropriate permissions, SSH access, and sudo privileges.

### Step-by-Step Commands

#### Step 1: Create the user account
```bash
# Create user with home directory
useradd -m -s /bin/bash jdoe

# Set password (or use -p with encrypted password)
passwd jdoe

# Verify user creation
id jdoe
grep jdoe /etc/passwd
```

**Expected Output (id):**
```
uid=1001(jdoe) gid=1001(jdoe) groups=1001(jdoe)
```

**What to Check:**
- User has a valid UID and GID
- Home directory exists: `ls -ld /home/jdoe`
- Shell is set correctly
- User can be looked up in /etc/passwd

#### Step 2: Configure sudo access
```bash
# Add user to sudo group (Debian/Ubuntu)
usermod -aG sudo jdoe

# Or add user to wheel group (RHEL/CentOS)
usermod -aG wheel jdoe

# Verify group membership
groups jdoe

# For more granular control, create sudoers file
visudo -f /etc/sudoers.d/jdoe
```

**Sudoers file content (granular):**
```
# Allow jdoe to restart specific services without password
jdoe ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart nginx, /usr/bin/systemctl restart myapp

# Allow jdoe to read logs
jdoe ALL=(ALL) NOPASSWD: /usr/bin/journalctl

# Full sudo access with password
jdoe ALL=(ALL:ALL) ALL
```

**Expected Output (groups):**
```
jdoe : jdoe sudo
```

**What to Check:**
- User appears in sudo/wheel group
- Can execute sudo commands: `sudo -l -U jdoe`
- Sudoers syntax is valid (visudo checks this)
- Sudoers file has correct permissions (440)

#### Step 3: Set up SSH keys
```bash
# Switch to new user
sudo -i -u jdoe

# Create .ssh directory
mkdir -p ~/.ssh
chmod 700 ~/.ssh

# Create authorized_keys file (paste public key)
cat > ~/.ssh/authorized_keys << 'EOF'
ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQC... jdoe@workstation
EOF

chmod 600 ~/.ssh/authorized_keys

# Verify ownership
ls -la ~/.ssh/

# Exit back to admin user
exit
```

**Expected Output (ls -la):**
```
drwx------ 2 jdoe jdoe 4096 Jan  3 10:30 .
drwxr-xr-x 3 jdoe jdoe 4096 Jan  3 10:25 ..
-rw------- 1 jdoe jdoe  398 Jan  3 10:30 authorized_keys
```

**What to Check:**
- .ssh directory has 700 permissions
- authorized_keys has 600 permissions
- Both owned by jdoe:jdoe
- Public key format is valid

#### Step 4: Test SSH access
```bash
# From workstation, test SSH connection
ssh jdoe@server.example.com

# Once connected, test sudo
sudo whoami
```

**Expected Output:**
```
root
```

**What to Check:**
- Can connect without password (key-based auth works)
- Sudo prompts for password (unless NOPASSWD configured)
- Sudo works correctly
- User environment is set up properly

#### Step 5: Configure user environment (optional)
```bash
# As the new user
sudo -i -u jdoe

# Set up basic shell configuration
cat > ~/.bashrc << 'EOF'
# Basic aliases
alias ll='ls -lah'
alias la='ls -A'
alias l='ls -CF'

# Useful prompt
PS1='\u@\h:\w\$ '

# History settings
HISTSIZE=10000
HISTFILESIZE=20000
HISTCONTROL=ignoredups:ignorespace

# Add local bin to PATH
export PATH="$HOME/.local/bin:$PATH"
EOF

# Create common directories
mkdir -p ~/bin ~/tmp ~/projects

# Set umask for secure file creation
echo "umask 027" >> ~/.bashrc

# Apply changes
source ~/.bashrc
```

**What to Check:**
- Environment variables are set correctly
- Aliases work as expected
- umask produces expected permissions (new files are 640, dirs are 750)

#### Step 6: Set up logging and auditing (security best practice)
```bash
# As admin, configure auditd to track sudo usage
cat >> /etc/audit/rules.d/sudo.rules << 'EOF'
-w /usr/bin/sudo -p x -k sudo_exec
-w /etc/sudoers -p wa -k sudoers_changes
-w /etc/sudoers.d/ -p wa -k sudoers_changes
EOF

# Reload audit rules
augenrules --load

# Check audit logs for user activity
ausearch -ua jdoe
```

**Common Pitfalls:**
- Wrong permissions on .ssh directory or authorized_keys (SSH will refuse key)
- Adding user to wrong group for sudo (e.g., sudo group doesn't exist on RHEL)
- Not testing SSH access before removing password authentication
- Typos in sudoers file (use visudo to prevent syntax errors)
- Forgetting to set password (user can't use sudo even if in group)
- Not setting up password expiration/aging policies

---

## 4. Hardening a System

**Goal:** Secure a Linux system following security best practices.

### Step-by-Step Commands

#### Step 1: Update system and configure automatic updates
```bash
# Update package lists and upgrade
apt update && apt upgrade -y

# Install unattended-upgrades
apt install -y unattended-upgrades apt-listchanges

# Configure automatic security updates
dpkg-reconfigure -plow unattended-upgrades

# Verify configuration
cat /etc/apt/apt.conf.d/50unattended-upgrades | grep -v "^//" | grep -v "^$"
```

**Expected Output:**
```
Unattended-Upgrade::Allowed-Origins {
    "${distro_id}:${distro_codename}-security";
};
```

**What to Check:**
- Security updates are enabled
- Automatic reboot settings match your requirements
- Email notifications are configured
- Check update logs: `/var/log/unattended-upgrades/`

#### Step 2: Configure firewall
```bash
# Install UFW (Uncomplicated Firewall)
apt install -y ufw

# Set default policies
ufw default deny incoming
ufw default allow outgoing

# Allow SSH (IMPORTANT: Do this before enabling!)
ufw allow 22/tcp comment 'SSH'

# Allow specific services
ufw allow 80/tcp comment 'HTTP'
ufw allow 443/tcp comment 'HTTPS'

# For specific IP ranges
ufw allow from 10.0.0.0/24 to any port 3306 comment 'MySQL from internal network'

# Enable firewall
ufw enable

# Check status
ufw status verbose
```

**Expected Output:**
```
Status: active
Logging: on (low)
Default: deny (incoming), allow (outgoing), deny (routed)

To                         Action      From
--                         ------      ----
22/tcp                     ALLOW IN    Anywhere                   # SSH
80/tcp                     ALLOW IN    Anywhere                   # HTTP
443/tcp                    ALLOW IN    Anywhere                   # HTTPS
3306                       ALLOW IN    10.0.0.0/24               # MySQL from internal network
```

**What to Check:**
- SSH is allowed before enabling (won't lock yourself out)
- Only necessary ports are open
- Rules are in correct order (more specific before general)
- Firewall persists after reboot

#### Step 3: Harden SSH configuration
```bash
# Backup original config
cp /etc/ssh/sshd_config /etc/ssh/sshd_config.backup

# Apply hardening settings
cat >> /etc/ssh/sshd_config.d/hardening.conf << 'EOF'
# Disable root login
PermitRootLogin no

# Disable password authentication (use keys only)
PasswordAuthentication no
PubkeyAuthentication yes

# Disable empty passwords
PermitEmptyPasswords no

# Disable X11 forwarding if not needed
X11Forwarding no

# Limit authentication attempts
MaxAuthTries 3

# Set idle timeout
ClientAliveInterval 300
ClientAliveCountMax 2

# Limit users who can SSH
AllowUsers jdoe admin

# Use only strong ciphers and MACs
Ciphers chacha20-poly1305@openssh.com,aes256-gcm@openssh.com,aes128-gcm@openssh.com
MACs hmac-sha2-512-etm@openssh.com,hmac-sha2-256-etm@openssh.com
KexAlgorithms curve25519-sha256,curve25519-sha256@libssh.org,diffie-hellman-group16-sha512,diffie-hellman-group18-sha512
EOF

# Test configuration
sshd -t

# Restart SSH
systemctl restart sshd

# Verify service is running
systemctl status sshd
```

**Expected Output (sshd -t):**
```
(no output means success)
```

**What to Check:**
- Can still SSH in with your key (test before logging out!)
- Root cannot SSH in
- Password authentication is rejected
- Configuration syntax is valid

#### Step 4: Configure fail2ban
```bash
# Install fail2ban
apt install -y fail2ban

# Create local configuration
cat > /etc/fail2ban/jail.local << 'EOF'
[DEFAULT]
# Ban for 1 hour
bantime = 3600

# Check for failures in 10 minute window
findtime = 600

# Ban after 5 attempts
maxretry = 5

# Email notifications
destemail = admin@example.com
sendername = Fail2Ban
action = %(action_mwl)s

[sshd]
enabled = true
port = 22
logpath = /var/log/auth.log
maxretry = 3
EOF

# Start and enable fail2ban
systemctl enable fail2ban
systemctl start fail2ban

# Check status
fail2ban-client status
fail2ban-client status sshd
```

**Expected Output:**
```
Status for the jail: sshd
|- Filter
|  |- Currently failed: 0
|  |- Total failed:     0
|  `- File list:        /var/log/auth.log
`- Actions
   |- Currently banned: 0
   |- Total banned:     0
   `- Banned IP list:
```

**What to Check:**
- fail2ban is monitoring auth.log
- Bans are being applied (check with `iptables -L f2b-sshd -n`)
- Test by failing authentication multiple times
- Unban yourself if needed: `fail2ban-client set sshd unbanip <IP>`

#### Step 5: Perform security audit
```bash
# Install security auditing tool
apt install -y lynis

# Run audit
lynis audit system

# Review report
cat /var/log/lynis-report.dat

# Check for common vulnerabilities
# Check for world-writable files
find / -xdev -type f -perm -0002 -ls 2>/dev/null

# Check for files with no owner
find / -xdev -nouser -o -nogroup 2>/dev/null

# Check for SUID/SGID binaries
find / -xdev -type f \( -perm -4000 -o -perm -2000 \) -ls 2>/dev/null

# Check listening services
ss -tulpn

# Check running services
systemctl list-units --type=service --state=running
```

**What to Check:**
- Lynis hardening index (aim for >70)
- No unexpected world-writable files
- No orphaned files (should have owners)
- SUID binaries are expected/legitimate
- Only necessary services are running
- No services listening on 0.0.0.0 unnecessarily

#### Step 6: Configure file integrity monitoring
```bash
# Install AIDE (Advanced Intrusion Detection Environment)
apt install -y aide

# Initialize database (takes time)
aideinit

# Move database to production location
mv /var/lib/aide/aide.db.new /var/lib/aide/aide.db

# Run check
aide --check

# Set up daily cron job
cat > /etc/cron.daily/aide-check << 'EOF'
#!/bin/bash
/usr/bin/aide --check | mail -s "AIDE Report for $(hostname)" admin@example.com
EOF

chmod +x /etc/cron.daily/aide-check
```

**Expected Output (first check):**
```
AIDE found NO differences between database and filesystem. Looks okay!
```

**What to Check:**
- Database initialization completed successfully
- Check runs without errors
- Email reports are being sent
- Update database after legitimate changes: `aide --update`

#### Step 7: Compliance check
```bash
# For CIS benchmarks, use OpenSCAP
apt install -y libopenscap8 ssg-debian ssg-debderived

# Run CIS benchmark scan
oscap xccdf eval --profile xccdf_org.ssgproject.content_profile_cis_level1_server \
    --results /tmp/scan-results.xml \
    --report /tmp/scan-report.html \
    /usr/share/xml/scap/ssg/content/ssg-debian10-ds.xml

# View report
firefox /tmp/scan-report.html  # Or copy to workstation
```

**Common Pitfalls:**
- Enabling firewall before allowing SSH (lockout)
- Disabling password auth before testing key auth (lockout)
- Not testing changes before closing admin session
- Over-restricting services (breaks legitimate functionality)
- Not documenting changes (hard to troubleshoot later)
- Setting fail2ban too aggressive (ban legitimate users)
- Not excluding monitoring IPs from fail2ban
- Forgetting to update AIDE database after system changes

---

## 5. Backup and Recovery

**Goal:** Create, verify, and restore backups for critical system data.

### Step-by-Step Commands

#### Step 1: Identify what to backup
```bash
# Critical system directories typically include:
# - /etc (configuration files)
# - /home (user data)
# - /var/www (web content)
# - /var/lib (databases, application data)
# - /root (root user data)
# - /opt (optional software)

# Create list of backup targets
cat > /root/backup-targets.txt << 'EOF'
/etc
/home
/var/www
/root
/opt/myapp
/usr/local/bin
EOF

# List installed packages (for disaster recovery)
dpkg --get-selections > /root/package-selections.txt
# Or for RHEL/CentOS:
# rpm -qa > /root/package-list.txt
```

**What to Check:**
- All critical data locations are identified
- Database dump procedures are documented
- Service-specific data locations are included

#### Step 2: Create backup script
```bash
cat > /usr/local/bin/system-backup.sh << 'EOF'
#!/bin/bash
# System Backup Script

set -euo pipefail

# Configuration
BACKUP_DIR="/mnt/backup"
BACKUP_NAME="server-$(hostname)-$(date +%Y%m%d-%H%M%S)"
BACKUP_PATH="${BACKUP_DIR}/${BACKUP_NAME}"
LOG_FILE="/var/log/backup.log"
RETENTION_DAYS=30

# Logging function
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

log "Starting backup: $BACKUP_NAME"

# Create backup directory
mkdir -p "$BACKUP_DIR"

# Stop services if needed (for consistency)
# systemctl stop myapp

# Dump databases
log "Backing up MySQL databases..."
if command -v mysqldump &> /dev/null; then
    mysqldump --all-databases --single-transaction --quick \
        --lock-tables=false > /tmp/mysql-backup.sql
    gzip /tmp/mysql-backup.sql
fi

# Dump PostgreSQL if present
if command -v pg_dumpall &> /dev/null; then
    sudo -u postgres pg_dumpall > /tmp/postgres-backup.sql
    gzip /tmp/postgres-backup.sql
fi

# Create tar archive with compression
log "Creating archive..."
tar -czf "${BACKUP_PATH}.tar.gz" \
    --exclude=/proc \
    --exclude=/sys \
    --exclude=/dev \
    --exclude=/tmp \
    --exclude=/run \
    --exclude=/mnt \
    --exclude=/media \
    --exclude=/var/cache \
    --exclude=/var/tmp \
    /etc \
    /home \
    /root \
    /var/www \
    /opt \
    /usr/local/bin \
    /tmp/mysql-backup.sql.gz \
    /tmp/postgres-backup.sql.gz \
    2>> "$LOG_FILE"

# Restart services if stopped
# systemctl start myapp

# Create checksum
log "Creating checksum..."
sha256sum "${BACKUP_PATH}.tar.gz" > "${BACKUP_PATH}.sha256"

# Get backup size
BACKUP_SIZE=$(du -h "${BACKUP_PATH}.tar.gz" | cut -f1)
log "Backup complete. Size: $BACKUP_SIZE"

# Clean up temporary files
rm -f /tmp/mysql-backup.sql.gz /tmp/postgres-backup.sql.gz

# Remove old backups
log "Removing backups older than $RETENTION_DAYS days..."
find "$BACKUP_DIR" -name "server-$(hostname)-*.tar.gz" -mtime +$RETENTION_DAYS -delete
find "$BACKUP_DIR" -name "server-$(hostname)-*.sha256" -mtime +$RETENTION_DAYS -delete

# List current backups
log "Current backups:"
ls -lh "$BACKUP_DIR"/server-$(hostname)-* | tee -a "$LOG_FILE"

log "Backup completed successfully"

# Send notification (optional)
# echo "Backup completed: $BACKUP_NAME ($BACKUP_SIZE)" | \
#     mail -s "Backup Success - $(hostname)" admin@example.com

exit 0
EOF

chmod +x /usr/local/bin/system-backup.sh
```

**What to Check:**
- Backup destination has sufficient space: `df -h /mnt/backup`
- Script has execute permissions
- Database credentials are configured (if applicable)
- Exclusions are appropriate for your system

#### Step 3: Test backup creation
```bash
# Run backup script manually
/usr/local/bin/system-backup.sh

# Check backup was created
ls -lh /mnt/backup/

# Verify checksum
cd /mnt/backup
sha256sum -c server-$(hostname)-*.sha256
```

**Expected Output:**
```
server-webserver-20260103-103000.tar.gz: OK
```

**What to Check:**
- Backup file exists and has reasonable size
- Checksum verification passes
- Log file shows no errors: `tail /var/log/backup.log`
- No processes were interrupted

#### Step 4: Verify backup contents
```bash
# List archive contents without extracting
tar -tzf /mnt/backup/server-$(hostname)-*.tar.gz | less

# Extract a specific file to verify (don't overwrite original)
mkdir /tmp/backup-test
cd /tmp/backup-test

# Extract specific directory
tar -xzf /mnt/backup/server-$(hostname)-*.tar.gz etc/nginx/nginx.conf

# Verify file is readable and correct
cat etc/nginx/nginx.conf

# Clean up test
cd /
rm -rf /tmp/backup-test
```

**What to Check:**
- Expected files are in the archive
- File permissions are preserved
- Files are not corrupt or empty
- Database dumps are included and not empty

#### Step 5: Set up automated backups
```bash
# Create cron job for daily backups at 2 AM
cat > /etc/cron.d/system-backup << 'EOF'
# System backup - runs daily at 2 AM
0 2 * * * root /usr/local/bin/system-backup.sh >> /var/log/backup.log 2>&1
EOF

# Verify cron job
crontab -l
cat /etc/cron.d/system-backup

# Test cron syntax
systemctl status cron
```

**What to Check:**
- Cron service is running
- Cron job syntax is correct
- Timing doesn't conflict with other maintenance tasks
- Backup user has necessary permissions

#### Step 6: Restore from backup (disaster recovery)
```bash
# CAUTION: This will overwrite existing files!

# Create restoration directory
mkdir /tmp/restore

# Extract backup
cd /tmp/restore
tar -xzf /mnt/backup/server-$(hostname)-20260103-103000.tar.gz

# Verify contents before restoring
ls -la etc/ home/ var/

# Restore specific directory (example: /etc)
# Backup current state first!
tar -czf /root/etc-before-restore-$(date +%Y%m%d-%H%M%S).tar.gz /etc

# Restore files
cp -a etc/* /etc/

# Or restore specific files
cp -a etc/nginx/nginx.conf /etc/nginx/nginx.conf

# Restore database
gunzip < tmp/mysql-backup.sql.gz | mysql

# Set correct permissions (if needed)
chown -R www-data:www-data /var/www
chown -R mysql:mysql /var/lib/mysql

# Restart affected services
systemctl restart nginx
systemctl restart mysql

# Verify services are running
systemctl status nginx
systemctl status mysql
```

**Expected Output (systemctl status):**
```
● nginx.service - nginx web server
     Loaded: loaded (/lib/systemd/system/nginx.service; enabled)
     Active: active (running) since Fri 2026-01-03 11:00:00 UTC; 5s ago
```

**What to Check:**
- Files are restored to correct locations
- Permissions and ownership are correct
- Services start successfully
- Application functionality is restored
- Check logs for errors after restoration

#### Step 7: Test restore procedure
```bash
# Best practice: Test restore on a separate test system
# Or test in a container/VM

# Minimal verification on production:
# 1. Extract a few critical files to /tmp
# 2. Compare with production versions
# 3. Verify databases can be read

mkdir /tmp/restore-test

# Extract and verify critical config
tar -xzf /mnt/backup/server-$(hostname)-*.tar.gz \
    -C /tmp/restore-test \
    etc/nginx/nginx.conf

# Compare with current
diff /etc/nginx/nginx.conf /tmp/restore-test/etc/nginx/nginx.conf

# Clean up
rm -rf /tmp/restore-test
```

**Common Pitfalls:**
- Not testing backups (backup exists but can't be restored)
- Backing up while databases are active (inconsistent backups)
- Not checking backup size (failed/incomplete backups may be smaller)
- Running out of disk space during backup
- Not rotating/deleting old backups (disk fills up)
- Not backing up configuration files
- Not documenting restore procedure
- Forgetting to backup database credentials
- Not encrypting backups containing sensitive data
- Not testing backup restoration regularly

---

## 6. Responding to an Incident

**Goal:** Systematically respond to a security or operational incident.

### Step-by-Step Commands

#### Step 1: Initial assessment and containment
```bash
# Document start time
echo "Incident response started: $(date)" | tee -a /root/incident-$(date +%Y%m%d-%H%M%S).log

# Check currently logged in users
who
w

# Check recent login history
last -20

# Check for suspicious active connections
ss -tupn | grep ESTABLISHED

# Check for listening services
ss -tulpn

# Quick process check for unusual activity
ps auxf | less

# If compromised system suspected: ISOLATE IMMEDIATELY
# Block all network access except from admin IP
ufw default deny incoming
ufw default deny outgoing
ufw allow from <ADMIN_IP> to any port 22
ufw enable
```

**Expected Output (who):**
```
admin    pts/0        2026-01-03 10:00 (10.0.0.50)
jdoe     pts/1        2026-01-03 10:30 (10.0.0.75)
```

**What to Check:**
- Unknown users logged in
- Logins from unexpected IPs/locations
- Unusual network connections (unknown IPs, unexpected ports)
- Processes running as root that shouldn't be
- Recent logins at odd hours

#### Step 2: Gather forensic information
```bash
# Create forensics directory
mkdir -p /root/forensics-$(date +%Y%m%d-%H%M%S)
cd /root/forensics-*

# Capture current system state
# Running processes
ps auxf > processes.txt

# Network connections
ss -tupn > network-connections.txt
netstat -anp > netstat.txt 2>&1

# Open files
lsof > open-files.txt 2>&1

# Logged in users
who > logged-in-users.txt
w > users-w.txt

# Listening ports
ss -tulpn > listening-ports.txt

# Recent commands (check all user histories)
for home in /root /home/*; do
    if [ -f "$home/.bash_history" ]; then
        echo "=== $home/.bash_history ===" >> command-history.txt
        cat "$home/.bash_history" >> command-history.txt
    fi
done

# System logs
journalctl --since "2 hours ago" > journal-2h.log
cp /var/log/auth.log auth.log.copy
cp /var/log/syslog syslog.copy

# Check for recently modified files (last 24 hours)
find /etc /usr/bin /usr/sbin /usr/local/bin -type f -mtime -1 -ls > recently-modified.txt 2>/dev/null

# Check for SUID files (potential privilege escalation)
find / -perm -4000 -type f 2>/dev/null > suid-files.txt

# Capture iptables/firewall state
iptables -L -n -v > iptables-rules.txt
ufw status verbose > ufw-status.txt 2>&1

# Installed packages
dpkg -l > packages.txt

# Cron jobs
for user in $(cut -f1 -d: /etc/passwd); do
    echo "=== Crontab for $user ===" >> crontabs.txt
    crontab -u $user -l >> crontabs.txt 2>&1
done
cat /etc/crontab >> crontabs.txt
ls -la /etc/cron.* >> crontabs.txt

# Memory capture (if tools available)
# This requires LiME or similar
# avml memory.lime  # If avml is installed
```

**What to Check:**
- Recent file modifications in system directories
- Unknown SUID binaries
- Suspicious cron jobs
- Unexpected iptables rules
- Unknown packages installed

#### Step 3: Identify indicators of compromise
```bash
# Check for common rootkit indicators
if command -v rkhunter &> /dev/null; then
    rkhunter --check --skip-keypress --report-warnings-only > rkhunter-report.txt
fi

if command -v chkrootkit &> /dev/null; then
    chkrootkit > chkrootkit-report.txt
fi

# Check for suspicious network activity
# Connections to unusual ports
ss -tupn | awk '{print $5}' | grep -oE '[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+:[0-9]+' | \
    cut -d: -f2 | sort | uniq -c | sort -rn > port-frequency.txt

# Check for large outbound transfers (potential data exfiltration)
iftop -t -s 60 -o 40s > network-traffic.txt 2>&1 &
IFTOP_PID=$!
sleep 60
kill $IFTOP_PID 2>/dev/null

# Check authentication logs for brute force attempts
grep "Failed password" /var/log/auth.log | \
    awk '{print $11}' | sort | uniq -c | sort -rn > failed-auth-ips.txt

# Check for privilege escalation attempts
grep -i "sudo" /var/log/auth.log | grep -i "incorrect password" > sudo-failures.txt

# Check for added users or groups
grep "useradd\|groupadd" /var/log/auth.log > user-additions.txt

# Search for suspicious files
# Web shells in common locations
find /var/www /tmp /dev/shm -type f \( -name "*.php" -o -name "*.jsp" -o -name "*.asp" \) \
    -exec grep -l "eval\|base64_decode\|system\|exec\|shell_exec" {} \; > potential-webshells.txt 2>/dev/null

# Hidden files in unusual places
find /tmp /var/tmp /dev/shm -name ".*" > hidden-files-tmp.txt 2>/dev/null
```

**Expected Output (suspicious finding):**
```
/var/www/html/.hidden.php
/tmp/.backdoor
```

**What to Check:**
- Rootkit indicators
- Unknown files in web directories
- High-frequency network connections to single IP
- Multiple failed authentication attempts
- Unexpected user/group additions
- Files with suspicious names or locations

#### Step 4: Contain the threat
```bash
# Kill suspicious processes (after documenting)
# Example: if process with PID 12345 is suspicious
ps -fp 12345 >> processes-killed.txt
kill -9 12345

# Disable compromised user accounts
# Example: if user 'attacker' is compromised
usermod -L attacker
usermod -s /usr/sbin/nologin attacker

# Remove SSH keys for compromised accounts
rm -f /home/attacker/.ssh/authorized_keys

# Block malicious IPs at firewall
# Example: if 203.0.113.50 is attacking
ufw insert 1 deny from 203.0.113.50 comment 'Incident response - malicious IP'

# Stop compromised services
systemctl stop suspicious-service
systemctl disable suspicious-service

# Remove malicious files (after backing up for evidence)
mkdir /root/forensics-*/malware-samples
cp /var/www/html/.hidden.php /root/forensics-*/malware-samples/
rm /var/www/html/.hidden.php

# Disable network access for specific applications if needed
# Using cgroups or iptables owner match
iptables -A OUTPUT -m owner --uid-owner suspicious-user -j DROP
```

**What to Check:**
- Malicious processes are terminated
- Compromised accounts are locked
- Malicious files are removed
- Network access to/from threat is blocked
- Evidence is preserved before removal

#### Step 5: Eradicate and recover
```bash
# Update all packages (patch vulnerabilities)
apt update
apt upgrade -y

# Change all passwords (especially for compromised accounts)
passwd root
passwd admin
# ... other accounts

# Rotate SSH host keys
rm /etc/ssh/ssh_host_*
dpkg-reconfigure openssh-server
systemctl restart sshd

# Rotate application secrets/API keys
# (This is application-specific)

# Restore from clean backup if system integrity is questionable
# See "Backup and Recovery" section

# Remove any persistence mechanisms
# Check and clean crontabs
crontab -e  # For each user

# Check and clean startup scripts
ls -la /etc/rc*.d/
systemctl list-unit-files --state=enabled

# Check for modified system binaries
debsums -c > modified-packages.txt  # Debian/Ubuntu
# rpm -Va > modified-packages.txt   # RHEL/CentOS

# Reinstall any modified system packages
apt install --reinstall $(cat modified-packages.txt | awk '{print $NF}')

# Update file integrity database
aide --update
mv /var/lib/aide/aide.db.new /var/lib/aide/aide.db
```

**What to Check:**
- All vulnerabilities are patched
- Persistence mechanisms are removed
- Passwords and keys are rotated
- System binaries match package checksums
- File integrity monitoring is updated

#### Step 6: Document and report
```bash
# Create incident report
cat > /root/forensics-*/INCIDENT-REPORT.md << 'EOF'
# Security Incident Report

## Incident Details
- **Date/Time Detected:** 2026-01-03 10:30:00 UTC
- **Incident ID:** INC-20260103-001
- **Severity:** High
- **System Affected:** webserver.example.com (10.0.1.100)

## Timeline
- 10:30 - Unusual network traffic detected
- 10:35 - Investigation started
- 10:40 - Webshell discovered in /var/www/html
- 10:45 - System isolated from network
- 11:00 - Malicious files removed
- 11:30 - System patched and hardened
- 12:00 - System brought back online with monitoring

## Indicators of Compromise
- Files: /var/www/html/.hidden.php (SHA256: abc123...)
- IPs: 203.0.113.50 (attacker), 198.51.100.25 (C2 server)
- Processes: PID 12345 (reverse shell)
- User accounts: www-data (compromised), attacker (created by adversary)

## Root Cause
- Unpatched web application vulnerability (CVE-2024-XXXXX)
- Insufficient input validation in upload.php

## Actions Taken
1. System isolated from network
2. Forensic data collected
3. Malicious processes terminated
4. Webshell removed
5. Web application patched
6. Passwords rotated
7. Firewall rules updated
8. Monitoring enhanced

## Lessons Learned
- Need automated vulnerability scanning
- Web application firewall should be implemented
- File integrity monitoring needed for /var/www
- Incident response runbook needs update

## Follow-up Actions
- [ ] Implement WAF by 2026-01-10
- [ ] Set up automated vuln scanning by 2026-01-15
- [ ] Security awareness training for developers
- [ ] Review and update incident response procedures
- [ ] Submit IOCs to threat intelligence platform

## Evidence Location
All forensic data stored in: /root/forensics-20260103-103000/
EOF

# Create archive of all forensic data
tar -czf /root/incident-$(date +%Y%m%d-%H%M%S).tar.gz /root/forensics-*/

# Calculate checksum
sha256sum /root/incident-*.tar.gz > /root/incident-*.sha256
```

**What to Check:**
- Timeline is accurate and complete
- All IOCs are documented
- Evidence is securely stored
- Follow-up actions are assigned and tracked
- Lessons learned are documented
- Report is shared with relevant stakeholders

#### Step 7: Post-incident monitoring
```bash
# Enhanced monitoring for next 30 days
# Monitor for re-infection or persistence

# Set up alerts for specific IOCs
cat > /usr/local/bin/ioc-monitor.sh << 'EOF'
#!/bin/bash
# Monitor for known IOCs

ALERT_EMAIL="security@example.com"

# Check for known malicious IPs
if ss -tupn | grep -q "203.0.113.50\|198.51.100.25"; then
    echo "WARNING: Connection to known malicious IP detected" | \
        mail -s "IOC Alert - $(hostname)" "$ALERT_EMAIL"
fi

# Check for file hash of known malware
if find /var/www -type f -exec sha256sum {} \; | grep -q "abc123..."; then
    echo "WARNING: Known malicious file detected" | \
        mail -s "Malware Alert - $(hostname)" "$ALERT_EMAIL"
fi

# Check for suspicious processes
if ps aux | grep -v grep | grep -qE "nc|ncat|netcat.*-e|bash -i|sh -i|/dev/tcp"; then
    echo "WARNING: Suspicious process detected" | \
        mail -s "Process Alert - $(hostname)" "$ALERT_EMAIL"
fi
EOF

chmod +x /usr/local/bin/ioc-monitor.sh

# Run every 15 minutes
echo "*/15 * * * * root /usr/local/bin/ioc-monitor.sh" > /etc/cron.d/ioc-monitor

# Review logs daily
journalctl -u nginx -u myapp --since "24 hours ago" | grep -iE "error|warning|fail"

# Check file integrity daily
aide --check
```

**Common Pitfalls:**
- Not preserving evidence before remediation
- Incomplete containment (attacker regains access)
- Not documenting timeline accurately
- Removing malware without understanding how it got there
- Bringing system back online before fully patching
- Not rotating credentials after compromise
- Not monitoring for re-infection
- Not sharing IOCs with other teams/systems
- Failing to update incident response procedures based on lessons learned

---

## 7. Routine Maintenance

**Goal:** Perform regular system maintenance to keep the system healthy, secure, and performant.

### Step-by-Step Commands

#### Step 1: Update packages
```bash
# Create maintenance log
MAINTENANCE_LOG="/var/log/maintenance-$(date +%Y%m%d).log"
echo "=== Maintenance started: $(date) ===" | tee -a "$MAINTENANCE_LOG"

# Update package lists
apt update 2>&1 | tee -a "$MAINTENANCE_LOG"

# Check what will be upgraded
apt list --upgradable 2>&1 | tee -a "$MAINTENANCE_LOG"

# Perform upgrade (with automatic yes)
apt upgrade -y 2>&1 | tee -a "$MAINTENANCE_LOG"

# Remove packages that are no longer needed
apt autoremove -y 2>&1 | tee -a "$MAINTENANCE_LOG"

# Clean package cache
apt clean 2>&1 | tee -a "$MAINTENANCE_LOG"

# Check if reboot is required
if [ -f /var/run/reboot-required ]; then
    echo "NOTICE: System reboot required" | tee -a "$MAINTENANCE_LOG"
    cat /var/run/reboot-required.pkgs | tee -a "$MAINTENANCE_LOG"
fi
```

**Expected Output:**
```
Reading package lists... Done
Building dependency tree... Done
Reading state information... Done
All packages are up to date.
```

**What to Check:**
- No package conflicts or errors
- Kernel updates may require reboot
- Note any held packages: `apt-mark showhold`
- Verify critical services still running after updates

#### Step 2: Rotate and clean logs
```bash
# Check log sizes
du -sh /var/log/* | sort -h | tail -20 | tee -a "$MAINTENANCE_LOG"

# Check disk space
df -h | tee -a "$MAINTENANCE_LOG"

# Force logrotate (normally runs daily via cron)
logrotate -f /etc/logrotate.conf 2>&1 | tee -a "$MAINTENANCE_LOG"

# Clean old journal logs (keep last 30 days)
journalctl --vacuum-time=30d 2>&1 | tee -a "$MAINTENANCE_LOG"

# Or limit journal size
journalctl --vacuum-size=500M 2>&1 | tee -a "$MAINTENANCE_LOG"

# Remove old compressed logs manually if needed
find /var/log -name "*.gz" -mtime +90 -delete

# Clean old core dumps
find /var/crash -type f -mtime +30 -delete 2>/dev/null

# Clean temp directories
find /tmp -type f -atime +7 -delete 2>/dev/null
find /var/tmp -type f -atime +30 -delete 2>/dev/null
```

**Expected Output (du -sh):**
```
4.0K    /var/log/alternatives.log
120M    /var/log/journal
45M     /var/log/nginx
```

**What to Check:**
- No logs consuming excessive space
- Logrotate completed without errors
- Sufficient disk space remains (>20% free recommended)
- Journal size is reasonable

#### Step 3: Check system health
```bash
# Check failed systemd services
systemctl --failed | tee -a "$MAINTENANCE_LOG"

# If any failed, investigate
for service in $(systemctl --failed --no-legend | awk '{print $1}'); do
    echo "=== Failed service: $service ===" | tee -a "$MAINTENANCE_LOG"
    systemctl status "$service" | tee -a "$MAINTENANCE_LOG"
    journalctl -u "$service" -n 50 --no-pager | tee -a "$MAINTENANCE_LOG"
done

# Check system load
uptime | tee -a "$MAINTENANCE_LOG"

# Check memory usage
free -h | tee -a "$MAINTENANCE_LOG"

# Check disk space
df -h | tee -a "$MAINTENANCE_LOG"

# Check for disk errors
dmesg | grep -i "error\|fail" | tail -20 | tee -a "$MAINTENANCE_LOG"

# Check SMART status if available
if command -v smartctl &> /dev/null; then
    for disk in /dev/sda /dev/nvme0n1; do
        if [ -e "$disk" ]; then
            smartctl -H "$disk" | tee -a "$MAINTENANCE_LOG"
        fi
    done
fi

# Check for readonly filesystems
mount | grep "ro," | tee -a "$MAINTENANCE_LOG"
```

**Expected Output (systemctl --failed):**
```
0 loaded units listed.
```

**What to Check:**
- No failed services (or investigate and fix)
- Load average reasonable for system
- Memory not exhausted (low swap usage)
- Disk space sufficient on all partitions
- No disk errors in dmesg
- SMART status: PASSED
- No readonly filesystems (indicates issues)

#### Step 4: Security checks
```bash
# Check for available security updates
apt list --upgradable 2>/dev/null | grep -i security | tee -a "$MAINTENANCE_LOG"

# Review recent authentication failures
echo "=== Failed SSH attempts ===" | tee -a "$MAINTENANCE_LOG"
grep "Failed password" /var/log/auth.log | tail -20 | tee -a "$MAINTENANCE_LOG"

# Check fail2ban status
if command -v fail2ban-client &> /dev/null; then
    echo "=== Fail2ban status ===" | tee -a "$MAINTENANCE_LOG"
    fail2ban-client status | tee -a "$MAINTENANCE_LOG"
fi

# Check for world-writable files (shouldn't be many)
echo "=== World-writable files ===" | tee -a "$MAINTENANCE_LOG"
find /etc /usr/bin /usr/sbin -type f -perm -002 2>/dev/null | head -20 | tee -a "$MAINTENANCE_LOG"

# Check for users with UID 0 (should only be root)
echo "=== Users with UID 0 ===" | tee -a "$MAINTENANCE_LOG"
awk -F: '$3 == 0 {print $1}' /etc/passwd | tee -a "$MAINTENANCE_LOG"

# Check for accounts with empty passwords
echo "=== Accounts with empty passwords ===" | tee -a "$MAINTENANCE_LOG"
awk -F: '$2 == "" {print $1}' /etc/shadow | tee -a "$MAINTENANCE_LOG"

# Check listening services
echo "=== Listening services ===" | tee -a "$MAINTENANCE_LOG"
ss -tulpn | tee -a "$MAINTENANCE_LOG"

# Review sudo usage
echo "=== Recent sudo usage ===" | tee -a "$MAINTENANCE_LOG"
grep "sudo:" /var/log/auth.log | tail -20 | tee -a "$MAINTENANCE_LOG"
```

**What to Check:**
- Security updates are applied promptly
- Excessive failed authentication attempts (brute force?)
- fail2ban is active and protecting services
- No unexpected world-writable files
- Only root has UID 0
- No accounts with empty passwords
- No unexpected listening services

#### Step 5: Backup verification
```bash
# Check recent backups
echo "=== Recent backups ===" | tee -a "$MAINTENANCE_LOG"
ls -lht /mnt/backup/ | head -10 | tee -a "$MAINTENANCE_LOG"

# Verify most recent backup integrity
LATEST_BACKUP=$(ls -t /mnt/backup/server-$(hostname)-*.tar.gz 2>/dev/null | head -1)
if [ -n "$LATEST_BACKUP" ]; then
    echo "=== Verifying backup: $LATEST_BACKUP ===" | tee -a "$MAINTENANCE_LOG"

    # Check if checksum file exists
    if [ -f "${LATEST_BACKUP%.tar.gz}.sha256" ]; then
        sha256sum -c "${LATEST_BACKUP%.tar.gz}.sha256" 2>&1 | tee -a "$MAINTENANCE_LOG"
    fi

    # Test archive integrity
    tar -tzf "$LATEST_BACKUP" > /dev/null 2>&1
    if [ $? -eq 0 ]; then
        echo "Backup archive integrity: OK" | tee -a "$MAINTENANCE_LOG"
    else
        echo "ERROR: Backup archive is corrupt!" | tee -a "$MAINTENANCE_LOG"
    fi

    # Check backup age
    BACKUP_AGE=$(find "$LATEST_BACKUP" -mtime +1)
    if [ -n "$BACKUP_AGE" ]; then
        echo "WARNING: Latest backup is more than 1 day old" | tee -a "$MAINTENANCE_LOG"
    fi
else
    echo "ERROR: No backups found!" | tee -a "$MAINTENANCE_LOG"
fi

# Check backup disk space
echo "=== Backup storage ===" | tee -a "$MAINTENANCE_LOG"
df -h /mnt/backup | tee -a "$MAINTENANCE_LOG"
```

**What to Check:**
- Backups exist and are recent (< 24 hours)
- Backup integrity verification passes
- Sufficient space for future backups
- Backup rotation is working (old backups removed)

#### Step 6: Performance optimization
```bash
# Clean package cache
apt clean

# Remove old kernels (keep current and one previous)
# Be careful with this!
if command -v purge-old-kernels &> /dev/null; then
    purge-old-kernels --keep 2 -qy 2>&1 | tee -a "$MAINTENANCE_LOG"
fi

# Optimize databases if applicable
if command -v mysqlcheck &> /dev/null; then
    echo "=== Optimizing MySQL databases ===" | tee -a "$MAINTENANCE_LOG"
    mysqlcheck --optimize --all-databases 2>&1 | tee -a "$MAINTENANCE_LOG"
fi

if command -v vacuumdb &> /dev/null; then
    echo "=== Vacuuming PostgreSQL databases ===" | tee -a "$MAINTENANCE_LOG"
    sudo -u postgres vacuumdb --all --analyze 2>&1 | tee -a "$MAINTENANCE_LOG"
fi

# Clear PageCache, dentries and inodes (safe, non-destructive)
sync
echo 3 > /proc/sys/vm/drop_caches

# Check for and remove orphaned packages
deborphan 2>/dev/null | tee -a "$MAINTENANCE_LOG"
```

**What to Check:**
- Database optimization completed without errors
- Sufficient free memory after cache clearing
- Note orphaned packages but review before removing

#### Step 7: Documentation and reporting
```bash
# Generate system inventory
cat > /root/system-inventory-$(date +%Y%m%d).txt << EOF
=== System Inventory - $(date) ===

Hostname: $(hostname)
OS: $(lsb_release -d | cut -f2)
Kernel: $(uname -r)
Uptime: $(uptime -p)

=== CPU ===
$(lscpu | grep "Model name\|CPU(s)\|Thread(s)")

=== Memory ===
$(free -h)

=== Disk ===
$(df -h | grep -v tmpfs)

=== Network ===
$(ip -br addr)

=== Installed Services ===
$(systemctl list-unit-files --type=service --state=enabled --no-pager)

=== Listening Ports ===
$(ss -tulpn)

=== Package Count ===
Total packages: $(dpkg -l | grep ^ii | wc -l)

EOF

# Email maintenance summary
cat "$MAINTENANCE_LOG" | mail -s "Maintenance Report - $(hostname) - $(date +%Y-%m-%d)" admin@example.com

# Final log entry
echo "=== Maintenance completed: $(date) ===" | tee -a "$MAINTENANCE_LOG"
```

**What to Check:**
- Inventory is generated successfully
- Maintenance report is sent
- All critical issues are documented

#### Step 8: Schedule next maintenance
```bash
# Ensure maintenance cron job exists
cat > /etc/cron.weekly/system-maintenance << 'EOF'
#!/bin/bash
# Weekly system maintenance

# Update packages
apt update && apt upgrade -y && apt autoremove -y

# Rotate logs
logrotate -f /etc/logrotate.conf
journalctl --vacuum-time=30d

# Check system health
systemctl --failed
df -h
free -h

# Verify backups
ls -lht /mnt/backup/ | head -5

# Email report
mail -s "Weekly Maintenance - $(hostname)" admin@example.com < /var/log/maintenance-$(date +%Y%m%d).log
EOF

chmod +x /etc/cron.weekly/system-maintenance
```

**Common Pitfalls:**
- Running updates during business hours (may require service restart)
- Not checking if reboot is required after updates
- Deleting logs that are still needed for compliance
- Optimizing databases during peak usage (can cause locks)
- Removing packages without understanding dependencies
- Not verifying backups actually work
- Letting disk space run out
- Ignoring failed services
- Not documenting maintenance activities
- Forgetting to monitor after maintenance (catch any issues)

---

## Additional Tips

### General Best Practices

1. **Always backup before making changes**
   ```bash
   # Quick config backup
   tar -czf /root/config-backup-$(date +%Y%m%d-%H%M%S).tar.gz /etc
   ```

2. **Test changes in non-production first**
   - Use VMs, containers, or staging environments
   - Validate before applying to production

3. **Document everything**
   - What you changed
   - Why you changed it
   - When you changed it
   - How to revert it

4. **Use version control for configuration**
   ```bash
   cd /etc
   git init
   git add .
   git commit -m "Initial config"
   # After changes:
   git diff
   git commit -am "Changed nginx config for performance"
   ```

5. **Monitor after changes**
   - Watch logs for errors
   - Check performance metrics
   - Verify functionality

6. **Keep a runbook**
   - Document procedures
   - Include troubleshooting steps
   - Update based on experience

### Emergency Contacts and Resources

```bash
# Create emergency reference
cat > /root/EMERGENCY.txt << 'EOF'
=== EMERGENCY CONTACTS ===
Infrastructure Team: +1-555-0100
Security Team: +1-555-0200
On-call Engineer: +1-555-0300

=== CRITICAL SERVICES ===
Primary DNS: 8.8.8.8, 8.8.4.4
Backup Server: backup.example.com
Monitoring: https://monitor.example.com

=== QUICK COMMANDS ===
Stop all services: systemctl isolate rescue.target
Network info: ip addr show
Kill process: kill -9 <PID>
Check disk: df -h
Check memory: free -h
Check load: uptime

=== BACKUP LOCATIONS ===
Config: /mnt/backup/config/
Full: /mnt/backup/full/
Offsite: backup-server:/srv/backups/

EOF
```

This guide should help you handle most common system administration scenarios effectively and safely.
