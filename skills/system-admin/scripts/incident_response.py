#!/usr/bin/env python3
"""
Incident Response Automation Script for Linux Systems

This script automates incident response procedures including evidence collection,
system state capture, threat containment, and detailed reporting for security
incidents on Linux systems.

Features:
- Automated evidence collection and preservation
- Multiple incident type playbooks (malware, intrusion, data breach, DoS)
- Chain of custody documentation
- Volatile data capture (memory, network connections, processes)
- Timeline generation and analysis
- Integration with common security tools
- Detailed incident reports in multiple formats

Example Usage:
    # Run full incident response for suspected malware
    python3 incident_response.py --incident-type malware --evidence-dir /secure/evidence

    # Collect volatile data only (quick triage)
    python3 incident_response.py --incident-type triage --volatile-only

    # Run intrusion response with network isolation
    python3 incident_response.py --incident-type intrusion --isolate-network

    # Generate incident report from collected evidence
    python3 incident_response.py --report-only --evidence-dir /secure/evidence/incident_20240115

    # Run with custom playbook
    python3 incident_response.py --playbook /path/to/custom_playbook.yaml

Author: Security Operations Team
Version: 1.0.0
License: MIT
"""

import argparse
import datetime
import hashlib
import json
import logging
import os
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class IncidentType(Enum):
    """Types of security incidents."""
    MALWARE = "malware"
    INTRUSION = "intrusion"
    DATA_BREACH = "data_breach"
    DOS = "denial_of_service"
    INSIDER_THREAT = "insider_threat"
    TRIAGE = "triage"


class EvidenceType(Enum):
    """Types of evidence that can be collected."""
    VOLATILE = "volatile"
    FILESYSTEM = "filesystem"
    LOGS = "logs"
    NETWORK = "network"
    MEMORY = "memory"
    CONFIGURATION = "configuration"


class Severity(Enum):
    """Incident severity levels."""
    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4


@dataclass
class EvidenceItem:
    """Represents a collected piece of evidence."""
    evidence_id: str
    evidence_type: EvidenceType
    description: str
    source_path: str
    collected_path: str
    sha256_hash: str
    collection_time: str
    size_bytes: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IncidentRecord:
    """Complete incident record."""
    incident_id: str
    incident_type: IncidentType
    severity: Severity
    hostname: str
    start_time: str
    responder: str
    description: str
    evidence_items: list[EvidenceItem] = field(default_factory=list)
    actions_taken: list[dict[str, Any]] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    status: str = "in_progress"
    end_time: Optional[str] = None


class IncidentResponder:
    """
    Main incident response automation engine.

    This class orchestrates evidence collection, containment actions,
    and generates comprehensive incident reports.
    """

    def __init__(
        self,
        incident_type: IncidentType,
        evidence_dir: str,
        responder_name: str = "automated",
        log_level: int = logging.INFO,
        log_file: Optional[str] = None,
    ):
        """
        Initialize the incident responder.

        Args:
            incident_type: Type of incident being investigated
            evidence_dir: Directory to store collected evidence
            responder_name: Name/ID of the person or system running the response
            log_level: Logging verbosity level
            log_file: Optional file path for logging output
        """
        self.incident_type = incident_type
        self.responder_name = responder_name
        self.hostname = socket.gethostname()

        # Generate unique incident ID
        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.incident_id = f"INC_{self.hostname}_{timestamp}"

        # Setup evidence directory
        self.evidence_dir = Path(evidence_dir) / self.incident_id
        self.evidence_dir.mkdir(parents=True, exist_ok=True)

        # Initialize incident record
        self.incident = IncidentRecord(
            incident_id=self.incident_id,
            incident_type=incident_type,
            severity=Severity.HIGH,  # Default, can be adjusted
            hostname=self.hostname,
            start_time=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            responder=responder_name,
            description=f"Automated incident response for {incident_type.value}",
        )

        # Configure logging
        self.logger = logging.getLogger("incident_responder")
        self.logger.setLevel(log_level)
        formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - [%(name)s] %(message)s"
        )

        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        # File handler for incident log
        incident_log = self.evidence_dir / "incident_response.log"
        file_handler = logging.FileHandler(incident_log)
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

        if log_file:
            extra_handler = logging.FileHandler(log_file)
            extra_handler.setFormatter(formatter)
            self.logger.addHandler(extra_handler)

        self.logger.info(f"Incident response initialized: {self.incident_id}")
        self.logger.info(f"Evidence directory: {self.evidence_dir}")

    def _run_command(
        self,
        command: list[str],
        timeout: int = 60,
        capture_output: bool = True,
    ) -> tuple[int, str, str]:
        """
        Safely execute a shell command.

        Args:
            command: Command and arguments as a list
            timeout: Maximum execution time in seconds
            capture_output: Whether to capture stdout/stderr

        Returns:
            Tuple of (return_code, stdout, stderr)
        """
        try:
            result = subprocess.run(
                command,
                capture_output=capture_output,
                text=True,
                timeout=timeout,
                check=False,
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            self.logger.warning(f"Command timed out: {' '.join(command)}")
            return -1, "", "Command timed out"
        except FileNotFoundError:
            self.logger.debug(f"Command not found: {command[0]}")
            return -1, "", f"Command not found: {command[0]}"
        except Exception as e:
            self.logger.error(f"Error executing command: {e}")
            return -1, "", str(e)

    def _calculate_hash(self, file_path: Path) -> str:
        """Calculate SHA256 hash of a file."""
        sha256_hash = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            self.logger.error(f"Error hashing {file_path}: {e}")
            return "ERROR_HASHING"

    def _collect_evidence(
        self,
        source: str,
        description: str,
        evidence_type: EvidenceType,
        is_command: bool = False,
    ) -> Optional[EvidenceItem]:
        """
        Collect and preserve evidence.

        Args:
            source: File path or command to collect
            description: Description of the evidence
            evidence_type: Category of evidence
            is_command: If True, source is a command to execute

        Returns:
            EvidenceItem if successful, None otherwise
        """
        timestamp = datetime.datetime.now(datetime.timezone.utc)
        evidence_id = f"EV_{timestamp.strftime('%Y%m%d%H%M%S')}_{len(self.incident.evidence_items):04d}"

        type_dir = self.evidence_dir / evidence_type.value
        type_dir.mkdir(exist_ok=True)

        if is_command:
            # Execute command and save output
            output_file = type_dir / f"{evidence_id}.txt"
            code, stdout, stderr = self._run_command(source.split())

            content = f"Command: {source}\n"
            content += f"Return Code: {code}\n"
            content += f"Timestamp: {timestamp.isoformat()}\n"
            content += "=" * 60 + "\nSTDOUT:\n" + stdout
            if stderr:
                content += "\n" + "=" * 60 + "\nSTDERR:\n" + stderr

            try:
                output_file.write_text(content)
                file_hash = self._calculate_hash(output_file)
                file_size = output_file.stat().st_size

                evidence = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type=evidence_type,
                    description=description,
                    source_path=source,
                    collected_path=str(output_file),
                    sha256_hash=file_hash,
                    collection_time=timestamp.isoformat(),
                    size_bytes=file_size,
                    metadata={"is_command_output": True, "return_code": code},
                )
                self.incident.evidence_items.append(evidence)
                self.logger.info(f"Collected evidence: {evidence_id} - {description}")
                return evidence
            except Exception as e:
                self.logger.error(f"Failed to save command output: {e}")
                return None

        else:
            # Copy file/directory
            source_path = Path(source)
            if not source_path.exists():
                self.logger.warning(f"Source not found: {source}")
                return None

            try:
                if source_path.is_file():
                    dest_file = type_dir / f"{evidence_id}_{source_path.name}"
                    shutil.copy2(source_path, dest_file)
                    file_hash = self._calculate_hash(dest_file)
                    file_size = dest_file.stat().st_size
                else:
                    # Directory - create tarball
                    dest_file = type_dir / f"{evidence_id}_{source_path.name}.tar.gz"
                    with tarfile.open(dest_file, "w:gz") as tar:
                        tar.add(source_path, arcname=source_path.name)
                    file_hash = self._calculate_hash(dest_file)
                    file_size = dest_file.stat().st_size

                evidence = EvidenceItem(
                    evidence_id=evidence_id,
                    evidence_type=evidence_type,
                    description=description,
                    source_path=str(source_path),
                    collected_path=str(dest_file),
                    sha256_hash=file_hash,
                    collection_time=timestamp.isoformat(),
                    size_bytes=file_size,
                    metadata={
                        "original_permissions": oct(source_path.stat().st_mode),
                        "original_owner": source_path.stat().st_uid,
                    },
                )
                self.incident.evidence_items.append(evidence)
                self.logger.info(f"Collected evidence: {evidence_id} - {description}")
                return evidence

            except PermissionError:
                self.logger.warning(f"Permission denied collecting: {source}")
                return None
            except Exception as e:
                self.logger.error(f"Failed to collect {source}: {e}")
                return None

    def _log_action(self, action: str, details: dict[str, Any]) -> None:
        """Log an action taken during incident response."""
        action_record = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "action": action,
            "details": details,
        }
        self.incident.actions_taken.append(action_record)
        self.logger.info(f"Action: {action}")

    def collect_volatile_data(self) -> None:
        """
        Collect volatile system data that may be lost on reboot.

        This includes running processes, network connections, logged-in users,
        and other transient system state information.
        """
        self.logger.info("=" * 60)
        self.logger.info("PHASE 1: Collecting volatile data")
        self.logger.info("=" * 60)

        self._log_action("collect_volatile_data", {"phase": "start"})

        # System information
        self._collect_evidence(
            "uname -a",
            "System information",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "date -u",
            "Current UTC time",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "uptime",
            "System uptime",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Running processes
        self._collect_evidence(
            "ps auxwww",
            "All running processes with full command lines",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "ps -eo pid,ppid,user,stat,start,time,comm,args",
            "Process tree with parent relationships",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Open files and network connections
        self._collect_evidence(
            "lsof -nP",
            "All open files and network connections",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Network connections
        self._collect_evidence(
            "netstat -antup",
            "Active network connections with process info",
            EvidenceType.NETWORK,
            is_command=True,
        )

        self._collect_evidence(
            "ss -antup",
            "Socket statistics with process info",
            EvidenceType.NETWORK,
            is_command=True,
        )

        # Network configuration
        self._collect_evidence(
            "ip addr show",
            "Network interface configuration",
            EvidenceType.NETWORK,
            is_command=True,
        )

        self._collect_evidence(
            "ip route show",
            "Routing table",
            EvidenceType.NETWORK,
            is_command=True,
        )

        self._collect_evidence(
            "iptables -L -n -v",
            "Firewall rules (iptables)",
            EvidenceType.NETWORK,
            is_command=True,
        )

        # Logged-in users
        self._collect_evidence(
            "who -a",
            "Logged-in users",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "w",
            "User activity",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "last -100",
            "Recent login history",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "lastlog",
            "Last login for all users",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Environment
        self._collect_evidence(
            "env",
            "Environment variables",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Loaded kernel modules
        self._collect_evidence(
            "lsmod",
            "Loaded kernel modules",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Mounted filesystems
        self._collect_evidence(
            "mount",
            "Mounted filesystems",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._collect_evidence(
            "df -h",
            "Disk usage",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Scheduled tasks
        self._collect_evidence(
            "crontab -l",
            "Current user crontab",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # System-wide crontabs
        for cron_path in ["/etc/crontab", "/etc/cron.d", "/var/spool/cron"]:
            if Path(cron_path).exists():
                self._collect_evidence(
                    cron_path,
                    f"Cron configuration: {cron_path}",
                    EvidenceType.CONFIGURATION,
                )

        self._log_action("collect_volatile_data", {"phase": "complete"})

    def collect_log_files(self) -> None:
        """Collect relevant system and application log files."""
        self.logger.info("=" * 60)
        self.logger.info("PHASE 2: Collecting log files")
        self.logger.info("=" * 60)

        self._log_action("collect_log_files", {"phase": "start"})

        # System logs
        log_files = [
            ("/var/log/syslog", "System log"),
            ("/var/log/messages", "System messages"),
            ("/var/log/auth.log", "Authentication log"),
            ("/var/log/secure", "Security log (RHEL/CentOS)"),
            ("/var/log/audit/audit.log", "Audit log"),
            ("/var/log/kern.log", "Kernel log"),
            ("/var/log/dmesg", "Boot messages"),
            ("/var/log/boot.log", "Boot log"),
            ("/var/log/faillog", "Failed login attempts"),
            ("/var/log/lastlog", "Last login info"),
            ("/var/log/wtmp", "Login records"),
            ("/var/log/btmp", "Bad login attempts"),
            ("/var/log/cron", "Cron log"),
            ("/var/log/maillog", "Mail log"),
            ("/var/log/httpd/access_log", "Apache access log"),
            ("/var/log/httpd/error_log", "Apache error log"),
            ("/var/log/nginx/access.log", "Nginx access log"),
            ("/var/log/nginx/error.log", "Nginx error log"),
            ("/var/log/apache2/access.log", "Apache2 access log"),
            ("/var/log/apache2/error.log", "Apache2 error log"),
        ]

        for log_path, description in log_files:
            if Path(log_path).exists():
                self._collect_evidence(log_path, description, EvidenceType.LOGS)

        # Collect recent journald logs
        self._collect_evidence(
            "journalctl --since '24 hours ago' --no-pager",
            "Journald logs (last 24 hours)",
            EvidenceType.LOGS,
            is_command=True,
        )

        self._collect_evidence(
            "journalctl -u sshd --since '7 days ago' --no-pager",
            "SSH daemon logs (last 7 days)",
            EvidenceType.LOGS,
            is_command=True,
        )

        self._log_action("collect_log_files", {"phase": "complete"})

    def collect_configuration(self) -> None:
        """Collect system and application configuration files."""
        self.logger.info("=" * 60)
        self.logger.info("PHASE 3: Collecting configuration files")
        self.logger.info("=" * 60)

        self._log_action("collect_configuration", {"phase": "start"})

        config_files = [
            ("/etc/passwd", "User accounts"),
            ("/etc/shadow", "Password hashes (requires root)"),
            ("/etc/group", "Group definitions"),
            ("/etc/sudoers", "Sudo configuration"),
            ("/etc/ssh/sshd_config", "SSH daemon configuration"),
            ("/etc/ssh/ssh_config", "SSH client configuration"),
            ("/etc/hosts", "Hosts file"),
            ("/etc/hosts.allow", "TCP wrappers allow"),
            ("/etc/hosts.deny", "TCP wrappers deny"),
            ("/etc/resolv.conf", "DNS resolver configuration"),
            ("/etc/nsswitch.conf", "Name service switch configuration"),
            ("/etc/pam.d", "PAM configuration directory"),
            ("/etc/security", "Security configuration directory"),
            ("/etc/selinux/config", "SELinux configuration"),
            ("/etc/apparmor.d", "AppArmor profiles"),
            ("/etc/fstab", "Filesystem table"),
            ("/etc/exports", "NFS exports"),
            ("/etc/samba/smb.conf", "Samba configuration"),
            ("/root/.bash_history", "Root shell history"),
            ("/root/.ssh", "Root SSH directory"),
        ]

        for config_path, description in config_files:
            if Path(config_path).exists():
                self._collect_evidence(
                    config_path,
                    description,
                    EvidenceType.CONFIGURATION,
                )

        # Collect user home directories metadata
        self._collect_evidence(
            "find /home -maxdepth 2 -name '.*' -type f -ls 2>/dev/null",
            "User home hidden files",
            EvidenceType.CONFIGURATION,
            is_command=True,
        )

        # SSH authorized keys
        self._collect_evidence(
            "find /home -name authorized_keys -type f -exec cat {} \\; 2>/dev/null",
            "SSH authorized keys for all users",
            EvidenceType.CONFIGURATION,
            is_command=True,
        )

        self._log_action("collect_configuration", {"phase": "complete"})

    def collect_filesystem_artifacts(self) -> None:
        """Collect filesystem artifacts and suspicious files."""
        self.logger.info("=" * 60)
        self.logger.info("PHASE 4: Collecting filesystem artifacts")
        self.logger.info("=" * 60)

        self._log_action("collect_filesystem_artifacts", {"phase": "start"})

        # Recently modified files
        self._collect_evidence(
            "find / -type f -mtime -1 -ls 2>/dev/null | head -1000",
            "Files modified in last 24 hours",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        # SUID/SGID files
        self._collect_evidence(
            "find / -type f \\( -perm -4000 -o -perm -2000 \\) -ls 2>/dev/null",
            "SUID and SGID files",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        # World-writable files
        self._collect_evidence(
            "find / -type f -perm -0002 -ls 2>/dev/null | head -500",
            "World-writable files",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        # Files in /tmp and /var/tmp
        self._collect_evidence(
            "find /tmp /var/tmp -type f -ls 2>/dev/null",
            "Files in temporary directories",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        # Hidden files in unexpected locations
        self._collect_evidence(
            "find / -name '.*' -type f -not -path '/home/*' -not -path '/root/*' -ls 2>/dev/null | head -500",
            "Hidden files outside home directories",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        # Executable files in /tmp
        self._collect_evidence(
            "find /tmp -type f -executable -ls 2>/dev/null",
            "Executable files in /tmp",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        # Recently accessed files
        self._collect_evidence(
            "find / -type f -atime -1 -ls 2>/dev/null | head -500",
            "Files accessed in last 24 hours",
            EvidenceType.FILESYSTEM,
            is_command=True,
        )

        self._log_action("collect_filesystem_artifacts", {"phase": "complete"})

    def run_malware_checks(self) -> None:
        """Run malware-specific checks and collect related evidence."""
        self.logger.info("=" * 60)
        self.logger.info("PHASE 5: Running malware checks")
        self.logger.info("=" * 60)

        self._log_action("run_malware_checks", {"phase": "start"})

        # Check for known rootkit indicators
        rootkit_indicators = [
            "/dev/shm/.x",
            "/dev/.udev",
            "/usr/lib/libkeyutils.so.1.9",
            "/tmp/.font-unix",
            "/tmp/.ICE-unix",
            "/tmp/.X11-unix",
        ]

        found_indicators = []
        for indicator in rootkit_indicators:
            if Path(indicator).exists():
                found_indicators.append(indicator)
                self.incident.findings.append(f"Suspicious path found: {indicator}")

        if found_indicators:
            self._collect_evidence(
                f"ls -la {' '.join(found_indicators)}",
                "Suspicious paths examination",
                EvidenceType.FILESYSTEM,
                is_command=True,
            )

        # Check for suspicious processes
        self._collect_evidence(
            "ps aux | grep -E '(\\./|/tmp/|/dev/shm/)'",
            "Processes running from suspicious locations",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Check for processes without associated binary
        self._collect_evidence(
            "ls -l /proc/*/exe 2>/dev/null | grep deleted",
            "Processes with deleted binaries",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        # Check network connections to unusual ports
        self._collect_evidence(
            "netstat -antup | grep -E ':4444|:5555|:6666|:1337|:31337'",
            "Connections to known malware ports",
            EvidenceType.NETWORK,
            is_command=True,
        )

        # Run chkrootkit if available
        code, _, _ = self._run_command(["which", "chkrootkit"])
        if code == 0:
            self._collect_evidence(
                "chkrootkit",
                "Chkrootkit scan results",
                EvidenceType.FILESYSTEM,
                is_command=True,
            )

        # Run rkhunter if available
        code, _, _ = self._run_command(["which", "rkhunter"])
        if code == 0:
            self._collect_evidence(
                "rkhunter --check --skip-keypress",
                "Rkhunter scan results",
                EvidenceType.FILESYSTEM,
                is_command=True,
            )

        # Check for suspicious cron entries
        self._collect_evidence(
            "cat /etc/crontab /etc/cron.d/* /var/spool/cron/crontabs/* 2>/dev/null | grep -v '^#' | grep -v '^$'",
            "All cron entries",
            EvidenceType.CONFIGURATION,
            is_command=True,
        )

        # Check for unusual systemd services
        self._collect_evidence(
            "systemctl list-units --type=service --state=running",
            "Running systemd services",
            EvidenceType.VOLATILE,
            is_command=True,
        )

        self._log_action("run_malware_checks", {"phase": "complete"})

    def run_intrusion_checks(self) -> None:
        """Run intrusion-specific checks and collect related evidence."""
        self.logger.info("=" * 60)
        self.logger.info("PHASE 5: Running intrusion checks")
        self.logger.info("=" * 60)

        self._log_action("run_intrusion_checks", {"phase": "start"})

        # Failed login attempts
        self._collect_evidence(
            "grep -i 'failed\\|failure\\|invalid' /var/log/auth.log /var/log/secure 2>/dev/null | tail -500",
            "Failed authentication attempts",
            EvidenceType.LOGS,
            is_command=True,
        )

        # Successful SSH logins
        self._collect_evidence(
            "grep 'Accepted' /var/log/auth.log /var/log/secure 2>/dev/null | tail -200",
            "Successful SSH logins",
            EvidenceType.LOGS,
            is_command=True,
        )

        # Sudo usage
        self._collect_evidence(
            "grep sudo /var/log/auth.log /var/log/secure 2>/dev/null | tail -200",
            "Sudo command usage",
            EvidenceType.LOGS,
            is_command=True,
        )

        # Check for new user accounts
        self._collect_evidence(
            "grep 'useradd\\|adduser\\|usermod' /var/log/auth.log /var/log/secure /var/log/syslog 2>/dev/null",
            "User account modifications",
            EvidenceType.LOGS,
            is_command=True,
        )

        # Check for privilege escalation attempts
        self._collect_evidence(
            "grep -i 'privilege\\|su:' /var/log/auth.log /var/log/secure 2>/dev/null | tail -200",
            "Privilege escalation events",
            EvidenceType.LOGS,
            is_command=True,
        )

        # SSH keys analysis
        self._collect_evidence(
            "find / -name authorized_keys -exec ls -la {} \\; -exec cat {} \\; 2>/dev/null",
            "All authorized_keys files",
            EvidenceType.CONFIGURATION,
            is_command=True,
        )

        # Check for SSH bruteforce indicators
        self._collect_evidence(
            "grep 'sshd' /var/log/auth.log /var/log/secure 2>/dev/null | grep -E 'Failed|Invalid' | awk '{print $11}' | sort | uniq -c | sort -rn | head -20",
            "Top SSH bruteforce source IPs",
            EvidenceType.LOGS,
            is_command=True,
        )

        # Audit log analysis
        self._collect_evidence(
            "ausearch -m USER_AUTH,USER_LOGIN,USER_START -ts today 2>/dev/null",
            "Today's authentication audit events",
            EvidenceType.LOGS,
            is_command=True,
        )

        self._log_action("run_intrusion_checks", {"phase": "complete"})

    def isolate_network(self) -> bool:
        """
        Isolate the system from the network.

        WARNING: This will disconnect the system from the network!

        Returns:
            True if isolation was successful
        """
        self.logger.warning("=" * 60)
        self.logger.warning("NETWORK ISOLATION REQUESTED")
        self.logger.warning("=" * 60)

        self._log_action("isolate_network", {"phase": "start"})

        # First, collect current network state
        self._collect_evidence(
            "ip addr show",
            "Network state before isolation",
            EvidenceType.NETWORK,
            is_command=True,
        )

        self._collect_evidence(
            "netstat -antup",
            "Active connections before isolation",
            EvidenceType.NETWORK,
            is_command=True,
        )

        # Create isolation script for manual execution
        isolation_script = """#!/bin/bash
# Network Isolation Script
# Generated by incident response automation
# WARNING: This will disconnect the system from the network!

# Bring down all network interfaces except lo
for iface in $(ip link show | grep -E '^[0-9]+:' | cut -d: -f2 | tr -d ' ' | grep -v lo); do
    echo "Bringing down interface: $iface"
    ip link set $iface down
done

# Block all traffic with iptables
iptables -P INPUT DROP
iptables -P OUTPUT DROP
iptables -P FORWARD DROP

# Allow only loopback
iptables -A INPUT -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT

echo "Network isolation complete"
"""

        script_path = self.evidence_dir / "network_isolation.sh"
        script_path.write_text(isolation_script)
        script_path.chmod(0o700)

        self.logger.info(f"Network isolation script created: {script_path}")
        self.logger.info("Run the script manually to isolate the network")

        self._log_action("isolate_network", {
            "phase": "complete",
            "script_path": str(script_path),
            "note": "Script created but not executed automatically for safety",
        })

        return True

    def capture_memory(self) -> bool:
        """
        Attempt to capture system memory.

        Returns:
            True if memory capture was successful
        """
        self.logger.info("=" * 60)
        self.logger.info("Attempting memory capture")
        self.logger.info("=" * 60)

        self._log_action("capture_memory", {"phase": "start"})

        memory_dir = self.evidence_dir / EvidenceType.MEMORY.value
        memory_dir.mkdir(exist_ok=True)

        # Try LiME if available
        code, stdout, _ = self._run_command(["which", "insmod"])
        if code == 0:
            lime_paths = [
                "/lib/modules/$(uname -r)/lime.ko",
                "/opt/lime/lime.ko",
            ]
            for lime_path in lime_paths:
                if Path(lime_path).exists():
                    self.logger.info(f"LiME kernel module found at {lime_path}")
                    self.incident.recommendations.append(
                        f"Memory capture can be performed using LiME: insmod {lime_path} 'path={memory_dir}/memory.lime format=lime'"
                    )
                    break

        # Collect /proc/meminfo
        self._collect_evidence(
            "/proc/meminfo",
            "Memory information",
            EvidenceType.MEMORY,
        )

        # Collect process memory maps
        self._collect_evidence(
            "cat /proc/*/maps 2>/dev/null | head -5000",
            "Process memory maps",
            EvidenceType.MEMORY,
            is_command=True,
        )

        # Collect process status
        self._collect_evidence(
            "cat /proc/*/status 2>/dev/null",
            "Process status information",
            EvidenceType.MEMORY,
            is_command=True,
        )

        self._log_action("capture_memory", {"phase": "complete"})
        return True

    def generate_timeline(self) -> str:
        """
        Generate a timeline of events from collected evidence.

        Returns:
            Path to the generated timeline file
        """
        self.logger.info("Generating incident timeline")

        timeline_events: list[dict[str, Any]] = []

        # Add incident response actions to timeline
        for action in self.incident.actions_taken:
            timeline_events.append({
                "timestamp": action["timestamp"],
                "source": "incident_response",
                "event": action["action"],
                "details": json.dumps(action["details"]),
            })

        # Parse collected log files for events
        logs_dir = self.evidence_dir / EvidenceType.LOGS.value
        if logs_dir.exists():
            for log_file in logs_dir.glob("*.txt"):
                try:
                    content = log_file.read_text()
                    # Extract timestamps from log entries (simplified parsing)
                    for line in content.split("\n"):
                        # Try common timestamp formats
                        if line.strip():
                            timeline_events.append({
                                "timestamp": "parsed_from_log",
                                "source": log_file.name,
                                "event": "log_entry",
                                "details": line[:200],  # Truncate long lines
                            })
                except Exception as e:
                    self.logger.debug(f"Error parsing {log_file}: {e}")

        # Sort by timestamp
        timeline_events.sort(key=lambda x: x["timestamp"])

        # Write timeline
        timeline_path = self.evidence_dir / "timeline.json"
        with open(timeline_path, "w") as f:
            json.dump(timeline_events[:10000], f, indent=2)  # Limit size

        self.logger.info(f"Timeline generated: {timeline_path}")
        return str(timeline_path)

    def generate_report(self, output_format: str = "json") -> str:
        """
        Generate comprehensive incident report.

        Args:
            output_format: Report format (json, html, text)

        Returns:
            Path to the generated report
        """
        self.logger.info("Generating incident report")

        # Finalize incident record
        self.incident.end_time = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Calculate statistics
        evidence_stats = {}
        for item in self.incident.evidence_items:
            ev_type = item.evidence_type.value
            if ev_type not in evidence_stats:
                evidence_stats[ev_type] = {"count": 0, "total_size": 0}
            evidence_stats[ev_type]["count"] += 1
            evidence_stats[ev_type]["total_size"] += item.size_bytes

        report_data = {
            "incident": {
                "id": self.incident.incident_id,
                "type": self.incident.incident_type.value,
                "severity": self.incident.severity.name,
                "hostname": self.incident.hostname,
                "start_time": self.incident.start_time,
                "end_time": self.incident.end_time,
                "responder": self.incident.responder,
                "description": self.incident.description,
                "status": self.incident.status,
            },
            "statistics": {
                "evidence_items": len(self.incident.evidence_items),
                "actions_taken": len(self.incident.actions_taken),
                "findings": len(self.incident.findings),
                "evidence_by_type": evidence_stats,
            },
            "evidence": [
                {
                    "id": e.evidence_id,
                    "type": e.evidence_type.value,
                    "description": e.description,
                    "source": e.source_path,
                    "path": e.collected_path,
                    "sha256": e.sha256_hash,
                    "collected_at": e.collection_time,
                    "size_bytes": e.size_bytes,
                }
                for e in self.incident.evidence_items
            ],
            "actions": self.incident.actions_taken,
            "findings": self.incident.findings,
            "recommendations": self.incident.recommendations,
        }

        if output_format == "json":
            report_path = self.evidence_dir / "incident_report.json"
            with open(report_path, "w") as f:
                json.dump(report_data, f, indent=2)

        elif output_format == "html":
            report_path = self.evidence_dir / "incident_report.html"
            html_content = self._generate_html_report(report_data)
            with open(report_path, "w") as f:
                f.write(html_content)

        else:  # text
            report_path = self.evidence_dir / "incident_report.txt"
            text_content = self._generate_text_report(report_data)
            with open(report_path, "w") as f:
                f.write(text_content)

        # Create evidence manifest
        manifest_path = self.evidence_dir / "evidence_manifest.json"
        manifest = {
            "incident_id": self.incident.incident_id,
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "evidence_directory": str(self.evidence_dir),
            "evidence_items": [
                {
                    "id": e.evidence_id,
                    "type": e.evidence_type.value,
                    "path": e.collected_path,
                    "sha256": e.sha256_hash,
                    "description": e.description,
                }
                for e in self.incident.evidence_items
            ],
        }
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        self.logger.info(f"Report generated: {report_path}")
        self.logger.info(f"Evidence manifest: {manifest_path}")

        return str(report_path)

    def _generate_html_report(self, data: dict) -> str:
        """Generate an HTML incident report."""
        incident = data["incident"]
        stats = data["statistics"]

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Incident Report - {incident['id']}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{ background: #c62828; color: white; padding: 30px; border-radius: 8px; margin-bottom: 20px; }}
        .header h1 {{ margin: 0 0 10px 0; }}
        .header .meta {{ opacity: 0.9; font-size: 14px; }}
        .section {{ background: white; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .section-header {{ padding: 15px 20px; border-bottom: 1px solid #eee; font-weight: bold; font-size: 18px; background: #fafafa; border-radius: 8px 8px 0 0; }}
        .section-content {{ padding: 20px; }}
        .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin-bottom: 20px; }}
        .stat-card {{ background: white; padding: 20px; border-radius: 8px; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .stat-card .value {{ font-size: 32px; font-weight: bold; color: #c62828; }}
        .stat-card .label {{ color: #666; font-size: 14px; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #eee; }}
        th {{ background: #f5f5f5; font-weight: 600; }}
        .severity {{ padding: 4px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; }}
        .severity.CRITICAL {{ background: #c62828; color: white; }}
        .severity.HIGH {{ background: #e53935; color: white; }}
        .severity.MEDIUM {{ background: #ff9800; color: white; }}
        .severity.LOW {{ background: #4caf50; color: white; }}
        .finding {{ padding: 10px; background: #fff3e0; border-left: 4px solid #ff9800; margin-bottom: 10px; }}
        .recommendation {{ padding: 10px; background: #e3f2fd; border-left: 4px solid #2196f3; margin-bottom: 10px; }}
        .action {{ padding: 10px; background: #f5f5f5; margin-bottom: 5px; border-radius: 4px; }}
        .action .timestamp {{ color: #666; font-size: 12px; }}
        code {{ background: #f5f5f5; padding: 2px 6px; border-radius: 3px; font-family: monospace; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Incident Report</h1>
            <div class="meta">
                <strong>ID:</strong> {incident['id']} |
                <strong>Type:</strong> {incident['type'].upper()} |
                <strong>Severity:</strong> <span class="severity {incident['severity']}">{incident['severity']}</span>
            </div>
            <div class="meta" style="margin-top: 10px;">
                <strong>Host:</strong> {incident['hostname']} |
                <strong>Start:</strong> {incident['start_time']} |
                <strong>End:</strong> {incident['end_time']}
            </div>
        </div>

        <div class="stats">
            <div class="stat-card">
                <div class="value">{stats['evidence_items']}</div>
                <div class="label">Evidence Items</div>
            </div>
            <div class="stat-card">
                <div class="value">{stats['actions_taken']}</div>
                <div class="label">Actions Taken</div>
            </div>
            <div class="stat-card">
                <div class="value">{stats['findings']}</div>
                <div class="label">Findings</div>
            </div>
        </div>
"""

        # Findings section
        if data["findings"]:
            html += """
        <div class="section">
            <div class="section-header">Findings</div>
            <div class="section-content">
"""
            for finding in data["findings"]:
                html += f'                <div class="finding">{finding}</div>\n'
            html += """
            </div>
        </div>
"""

        # Recommendations section
        if data["recommendations"]:
            html += """
        <div class="section">
            <div class="section-header">Recommendations</div>
            <div class="section-content">
"""
            for rec in data["recommendations"]:
                html += f'                <div class="recommendation">{rec}</div>\n'
            html += """
            </div>
        </div>
"""

        # Evidence section
        html += """
        <div class="section">
            <div class="section-header">Collected Evidence</div>
            <div class="section-content">
                <table>
                    <thead>
                        <tr>
                            <th>ID</th>
                            <th>Type</th>
                            <th>Description</th>
                            <th>Size</th>
                            <th>SHA256 (truncated)</th>
                        </tr>
                    </thead>
                    <tbody>
"""
        for ev in data["evidence"]:
            size_kb = ev["size_bytes"] / 1024
            html += f"""
                        <tr>
                            <td><code>{ev['id']}</code></td>
                            <td>{ev['type']}</td>
                            <td>{ev['description']}</td>
                            <td>{size_kb:.1f} KB</td>
                            <td><code>{ev['sha256'][:16]}...</code></td>
                        </tr>
"""
        html += """
                    </tbody>
                </table>
            </div>
        </div>
"""

        # Actions section
        html += """
        <div class="section">
            <div class="section-header">Actions Taken</div>
            <div class="section-content">
"""
        for action in data["actions"]:
            html += f"""
                <div class="action">
                    <span class="timestamp">{action['timestamp']}</span>
                    <strong>{action['event']}</strong>
                </div>
"""
        html += """
            </div>
        </div>
    </div>
</body>
</html>
"""
        return html

    def _generate_text_report(self, data: dict) -> str:
        """Generate a plain text incident report."""
        incident = data["incident"]
        stats = data["statistics"]

        lines = [
            "=" * 80,
            "INCIDENT RESPONSE REPORT",
            "=" * 80,
            f"Incident ID: {incident['id']}",
            f"Type: {incident['type'].upper()}",
            f"Severity: {incident['severity']}",
            f"Hostname: {incident['hostname']}",
            f"Responder: {incident['responder']}",
            f"Start Time: {incident['start_time']}",
            f"End Time: {incident['end_time']}",
            f"Status: {incident['status']}",
            "",
            "-" * 80,
            "STATISTICS",
            "-" * 80,
            f"Evidence Items Collected: {stats['evidence_items']}",
            f"Actions Taken: {stats['actions_taken']}",
            f"Findings: {stats['findings']}",
            "",
        ]

        if data["findings"]:
            lines.extend([
                "-" * 80,
                "FINDINGS",
                "-" * 80,
            ])
            for i, finding in enumerate(data["findings"], 1):
                lines.append(f"  {i}. {finding}")
            lines.append("")

        if data["recommendations"]:
            lines.extend([
                "-" * 80,
                "RECOMMENDATIONS",
                "-" * 80,
            ])
            for i, rec in enumerate(data["recommendations"], 1):
                lines.append(f"  {i}. {rec}")
            lines.append("")

        lines.extend([
            "-" * 80,
            "EVIDENCE COLLECTED",
            "-" * 80,
        ])
        for ev in data["evidence"]:
            lines.append(f"  [{ev['id']}] {ev['description']}")
            lines.append(f"    Type: {ev['type']}, Size: {ev['size_bytes']} bytes")
            lines.append(f"    SHA256: {ev['sha256']}")
            lines.append("")

        return "\n".join(lines)

    def run_playbook(self, volatile_only: bool = False) -> None:
        """
        Execute the incident response playbook.

        Args:
            volatile_only: If True, only collect volatile data
        """
        self.logger.info("=" * 60)
        self.logger.info(f"Starting incident response playbook: {self.incident_type.value}")
        self.logger.info(f"Incident ID: {self.incident_id}")
        self.logger.info("=" * 60)

        # Always collect volatile data first
        self.collect_volatile_data()

        if volatile_only:
            self.logger.info("Volatile-only mode: Skipping additional collection phases")
            return

        # Collect logs and configuration
        self.collect_log_files()
        self.collect_configuration()
        self.collect_filesystem_artifacts()

        # Run incident-type specific checks
        if self.incident_type == IncidentType.MALWARE:
            self.run_malware_checks()
            self.capture_memory()

        elif self.incident_type == IncidentType.INTRUSION:
            self.run_intrusion_checks()

        elif self.incident_type == IncidentType.DATA_BREACH:
            self.run_intrusion_checks()
            # Additional data breach specific checks could be added here

        elif self.incident_type == IncidentType.DOS:
            # DoS specific evidence
            self._collect_evidence(
                "dmesg | tail -200",
                "Recent kernel messages",
                EvidenceType.VOLATILE,
                is_command=True,
            )
            self._collect_evidence(
                "vmstat 1 10",
                "System resource usage (10 samples)",
                EvidenceType.VOLATILE,
                is_command=True,
            )

        elif self.incident_type == IncidentType.TRIAGE:
            # Quick triage - minimal additional checks
            self.run_malware_checks()

        # Generate timeline
        self.generate_timeline()

        self.logger.info("Playbook execution complete")


def main() -> int:
    """Main entry point for incident response automation."""
    parser = argparse.ArgumentParser(
        description="Automated Incident Response for Linux Systems",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --incident-type malware --evidence-dir /secure/evidence
      Run malware incident response playbook

  %(prog)s --incident-type intrusion --volatile-only
      Quick triage - collect only volatile data

  %(prog)s --incident-type triage --output-format html
      Quick triage with HTML report

  %(prog)s --incident-type data_breach --isolate-network
      Data breach response with network isolation preparation

Incident Types:
  malware         - Malware infection response
  intrusion       - Unauthorized access investigation
  data_breach     - Data exfiltration or breach
  denial_of_service - DoS/DDoS attack response
  insider_threat  - Internal threat investigation
  triage          - Quick initial assessment

Evidence is collected with SHA256 hashes for chain of custody.
All actions are logged for audit trails.
""",
    )

    parser.add_argument(
        "-t", "--incident-type",
        choices=["malware", "intrusion", "data_breach", "denial_of_service", "insider_threat", "triage"],
        default="triage",
        help="Type of incident to respond to (default: triage)",
    )
    parser.add_argument(
        "-e", "--evidence-dir",
        default="/tmp/incident_evidence",
        help="Base directory for evidence collection (default: /tmp/incident_evidence)",
    )
    parser.add_argument(
        "-r", "--responder",
        default=os.environ.get("USER", "automated"),
        help="Name/ID of the responder (default: current user)",
    )
    parser.add_argument(
        "-o", "--output-format",
        choices=["json", "html", "text"],
        default="html",
        help="Report output format (default: html)",
    )
    parser.add_argument(
        "--volatile-only",
        action="store_true",
        help="Collect only volatile data (quick triage)",
    )
    parser.add_argument(
        "--isolate-network",
        action="store_true",
        help="Prepare network isolation (creates script, does not execute)",
    )
    parser.add_argument(
        "--capture-memory",
        action="store_true",
        help="Attempt memory capture",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "-l", "--log-file",
        help="Additional log file path",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 1.0.0",
    )

    args = parser.parse_args()

    # Map string to enum
    incident_type_map = {
        "malware": IncidentType.MALWARE,
        "intrusion": IncidentType.INTRUSION,
        "data_breach": IncidentType.DATA_BREACH,
        "denial_of_service": IncidentType.DOS,
        "insider_threat": IncidentType.INSIDER_THREAT,
        "triage": IncidentType.TRIAGE,
    }

    log_level = logging.DEBUG if args.verbose else logging.INFO

    try:
        responder = IncidentResponder(
            incident_type=incident_type_map[args.incident_type],
            evidence_dir=args.evidence_dir,
            responder_name=args.responder,
            log_level=log_level,
            log_file=args.log_file,
        )

        # Run the playbook
        responder.run_playbook(volatile_only=args.volatile_only)

        # Additional requested actions
        if args.isolate_network:
            responder.isolate_network()

        if args.capture_memory:
            responder.capture_memory()

        # Generate report
        report_path = responder.generate_report(output_format=args.output_format)

        # Print summary
        print("\n" + "=" * 60)
        print("INCIDENT RESPONSE COMPLETE")
        print("=" * 60)
        print(f"Incident ID: {responder.incident_id}")
        print(f"Evidence Directory: {responder.evidence_dir}")
        print(f"Evidence Items: {len(responder.incident.evidence_items)}")
        print(f"Report: {report_path}")

        if responder.incident.findings:
            print(f"\nFindings ({len(responder.incident.findings)}):")
            for finding in responder.incident.findings[:5]:
                print(f"  - {finding}")

        print("\nIMPORTANT: Preserve the evidence directory for forensic analysis")

        return 0

    except KeyboardInterrupt:
        print("\nIncident response interrupted by user")
        return 130
    except PermissionError as e:
        print(f"Permission denied: {e}", file=sys.stderr)
        print("Some evidence collection requires root privileges", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
