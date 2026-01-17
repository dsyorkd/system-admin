#!/usr/bin/env python3
"""
Compliance Auditing Script for Linux Systems

This script performs comprehensive security compliance audits against industry
standards including CIS Benchmarks, PCI-DSS, and HIPAA Security Rule baselines.

Features:
- Multi-framework compliance checking (CIS, PCI-DSS, HIPAA)
- Detailed HTML and JSON reports with remediation guidance
- Risk scoring and prioritization
- Automated evidence collection for audit trails
- Support for custom compliance profiles

Example Usage:
    # Run CIS benchmark audit with HTML report
    python3 audit_compliance.py --framework cis --output-format html --report-dir /var/reports

    # Run PCI-DSS audit with verbose logging
    python3 audit_compliance.py --framework pci-dss --verbose --log-file /var/log/compliance.log

    # Run all frameworks and generate JSON report
    python3 audit_compliance.py --framework all --output-format json

    # Run HIPAA audit with custom severity threshold
    python3 audit_compliance.py --framework hipaa --severity-threshold medium

    # Dry run to preview checks without executing
    python3 audit_compliance.py --framework cis --dry-run

Author: System Administration Team
Version: 1.0.0
License: MIT
"""

import argparse
import datetime
import grp
import hashlib
import json
import logging
import os
import pwd
import re
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional


class Severity(Enum):
    """Severity levels for compliance findings."""
    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4
    INFO = 5

    def __lt__(self, other: "Severity") -> bool:
        return self.value < other.value

    def __le__(self, other: "Severity") -> bool:
        return self.value <= other.value


class ComplianceStatus(Enum):
    """Status of a compliance check."""
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    NOT_APPLICABLE = "N/A"
    ERROR = "ERROR"


@dataclass
class ComplianceCheck:
    """Represents a single compliance check definition."""
    check_id: str
    title: str
    description: str
    severity: Severity
    frameworks: list[str]
    check_function: Callable[[], tuple[ComplianceStatus, str, dict[str, Any]]]
    remediation: str
    references: list[str] = field(default_factory=list)
    category: str = "General"


@dataclass
class ComplianceResult:
    """Result of a compliance check execution."""
    check_id: str
    title: str
    status: ComplianceStatus
    severity: Severity
    message: str
    evidence: dict[str, Any]
    remediation: str
    frameworks: list[str]
    category: str
    timestamp: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class ComplianceAuditor:
    """
    Main compliance auditing engine.

    This class orchestrates compliance checks against multiple frameworks
    and generates detailed reports with remediation guidance.
    """

    def __init__(
        self,
        frameworks: list[str],
        severity_threshold: Severity = Severity.INFO,
        log_level: int = logging.INFO,
        log_file: Optional[str] = None,
    ):
        """
        Initialize the compliance auditor.

        Args:
            frameworks: List of compliance frameworks to check (cis, pci-dss, hipaa)
            severity_threshold: Minimum severity level to report
            log_level: Logging verbosity level
            log_file: Optional file path for logging output
        """
        self.frameworks = [f.lower() for f in frameworks]
        self.severity_threshold = severity_threshold
        self.results: list[ComplianceResult] = []
        self.checks: list[ComplianceCheck] = []

        # Configure logging
        self.logger = logging.getLogger("compliance_auditor")
        self.logger.setLevel(log_level)
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        # File handler if specified
        if log_file:
            file_handler = logging.FileHandler(log_file)
            file_handler.setFormatter(formatter)
            self.logger.addHandler(file_handler)

        self._register_checks()

    def _run_command(
        self, command: list[str], timeout: int = 30
    ) -> tuple[int, str, str]:
        """
        Safely execute a shell command.

        Args:
            command: Command and arguments as a list
            timeout: Maximum execution time in seconds

        Returns:
            Tuple of (return_code, stdout, stderr)
        """
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            self.logger.warning(f"Command timed out: {' '.join(command)}")
            return -1, "", "Command timed out"
        except FileNotFoundError:
            self.logger.warning(f"Command not found: {command[0]}")
            return -1, "", f"Command not found: {command[0]}"
        except Exception as e:
            self.logger.error(f"Error executing command: {e}")
            return -1, "", str(e)

    def _file_exists(self, path: str) -> bool:
        """Check if a file exists."""
        return Path(path).exists()

    def _read_file(self, path: str) -> Optional[str]:
        """Safely read a file's contents."""
        try:
            return Path(path).read_text()
        except (PermissionError, FileNotFoundError) as e:
            self.logger.debug(f"Cannot read {path}: {e}")
            return None

    def _get_file_permissions(self, path: str) -> Optional[int]:
        """Get file permissions as octal."""
        try:
            return os.stat(path).st_mode & 0o777
        except (PermissionError, FileNotFoundError):
            return None

    def _register_checks(self) -> None:
        """Register all compliance checks."""
        # CIS Benchmark Checks
        self.checks.extend([
            ComplianceCheck(
                check_id="CIS-1.1.1",
                title="Ensure mounting of cramfs filesystems is disabled",
                description="The cramfs filesystem type is a compressed read-only Linux filesystem.",
                severity=Severity.MEDIUM,
                frameworks=["cis"],
                check_function=self._check_cramfs_disabled,
                remediation="Add 'install cramfs /bin/true' to /etc/modprobe.d/cramfs.conf",
                references=["CIS Benchmark 1.1.1"],
                category="Filesystem",
            ),
            ComplianceCheck(
                check_id="CIS-1.4.1",
                title="Ensure bootloader password is set",
                description="Setting the boot loader password prevents unauthorized users from entering single user mode.",
                severity=Severity.HIGH,
                frameworks=["cis"],
                check_function=self._check_bootloader_password,
                remediation="Set GRUB password using grub2-setpassword command",
                references=["CIS Benchmark 1.4.1"],
                category="Boot Settings",
            ),
            ComplianceCheck(
                check_id="CIS-3.1.1",
                title="Ensure IP forwarding is disabled",
                description="IP forwarding allows the system to act as a router.",
                severity=Severity.MEDIUM,
                frameworks=["cis", "pci-dss"],
                check_function=self._check_ip_forwarding_disabled,
                remediation="Set net.ipv4.ip_forward = 0 in /etc/sysctl.conf",
                references=["CIS Benchmark 3.1.1", "PCI-DSS 1.3"],
                category="Network",
            ),
            ComplianceCheck(
                check_id="CIS-4.2.1",
                title="Ensure rsyslog is installed and enabled",
                description="System logging is essential for security monitoring.",
                severity=Severity.HIGH,
                frameworks=["cis", "pci-dss", "hipaa"],
                check_function=self._check_rsyslog_enabled,
                remediation="Install and enable rsyslog: yum install rsyslog && systemctl enable rsyslog",
                references=["CIS Benchmark 4.2.1", "PCI-DSS 10.2", "HIPAA 164.312(b)"],
                category="Logging",
            ),
            ComplianceCheck(
                check_id="CIS-5.2.1",
                title="Ensure permissions on /etc/ssh/sshd_config are configured",
                description="SSH configuration file must have proper permissions.",
                severity=Severity.HIGH,
                frameworks=["cis", "pci-dss"],
                check_function=self._check_sshd_config_permissions,
                remediation="chmod 600 /etc/ssh/sshd_config && chown root:root /etc/ssh/sshd_config",
                references=["CIS Benchmark 5.2.1"],
                category="SSH",
            ),
            ComplianceCheck(
                check_id="CIS-5.2.2",
                title="Ensure SSH Protocol is set to 2",
                description="SSH Protocol 2 is more secure than Protocol 1.",
                severity=Severity.CRITICAL,
                frameworks=["cis", "pci-dss"],
                check_function=self._check_ssh_protocol_2,
                remediation="Set 'Protocol 2' in /etc/ssh/sshd_config",
                references=["CIS Benchmark 5.2.2", "PCI-DSS 2.2.4"],
                category="SSH",
            ),
            ComplianceCheck(
                check_id="CIS-5.2.5",
                title="Ensure SSH MaxAuthTries is set to 4 or less",
                description="Setting MaxAuthTries protects against brute force attacks.",
                severity=Severity.MEDIUM,
                frameworks=["cis", "pci-dss"],
                check_function=self._check_ssh_max_auth_tries,
                remediation="Set 'MaxAuthTries 4' in /etc/ssh/sshd_config",
                references=["CIS Benchmark 5.2.5"],
                category="SSH",
            ),
            ComplianceCheck(
                check_id="CIS-5.2.8",
                title="Ensure SSH root login is disabled",
                description="Direct root login via SSH should be disabled.",
                severity=Severity.CRITICAL,
                frameworks=["cis", "pci-dss", "hipaa"],
                check_function=self._check_ssh_root_login_disabled,
                remediation="Set 'PermitRootLogin no' in /etc/ssh/sshd_config",
                references=["CIS Benchmark 5.2.8", "PCI-DSS 2.2.4", "HIPAA 164.312(d)"],
                category="SSH",
            ),
            ComplianceCheck(
                check_id="CIS-5.3.1",
                title="Ensure password creation requirements are configured",
                description="Strong password policies help prevent unauthorized access.",
                severity=Severity.HIGH,
                frameworks=["cis", "pci-dss", "hipaa"],
                check_function=self._check_password_requirements,
                remediation="Configure pam_pwquality with minlen=14, minclass=4",
                references=["CIS Benchmark 5.3.1", "PCI-DSS 8.2.3", "HIPAA 164.308(a)(5)"],
                category="Authentication",
            ),
            ComplianceCheck(
                check_id="CIS-5.4.1.1",
                title="Ensure password expiration is 365 days or less",
                description="Password aging limits the time an attacker has to crack passwords.",
                severity=Severity.MEDIUM,
                frameworks=["cis", "pci-dss"],
                check_function=self._check_password_expiration,
                remediation="Set PASS_MAX_DAYS to 365 or less in /etc/login.defs",
                references=["CIS Benchmark 5.4.1.1", "PCI-DSS 8.2.4"],
                category="Authentication",
            ),
            ComplianceCheck(
                check_id="CIS-6.1.2",
                title="Ensure permissions on /etc/passwd are configured",
                description="The /etc/passwd file must have secure permissions.",
                severity=Severity.HIGH,
                frameworks=["cis"],
                check_function=self._check_passwd_permissions,
                remediation="chmod 644 /etc/passwd && chown root:root /etc/passwd",
                references=["CIS Benchmark 6.1.2"],
                category="File Permissions",
            ),
            ComplianceCheck(
                check_id="CIS-6.1.3",
                title="Ensure permissions on /etc/shadow are configured",
                description="The /etc/shadow file must have secure permissions.",
                severity=Severity.CRITICAL,
                frameworks=["cis", "pci-dss", "hipaa"],
                check_function=self._check_shadow_permissions,
                remediation="chmod 000 /etc/shadow && chown root:root /etc/shadow",
                references=["CIS Benchmark 6.1.3", "PCI-DSS 8.2.1"],
                category="File Permissions",
            ),
        ])

        # PCI-DSS Specific Checks
        self.checks.extend([
            ComplianceCheck(
                check_id="PCI-1.1",
                title="Ensure firewall is active",
                description="A firewall must be configured and active to protect cardholder data.",
                severity=Severity.CRITICAL,
                frameworks=["pci-dss"],
                check_function=self._check_firewall_active,
                remediation="Enable firewall: systemctl enable firewalld && systemctl start firewalld",
                references=["PCI-DSS 1.1"],
                category="Network Security",
            ),
            ComplianceCheck(
                check_id="PCI-2.2.1",
                title="Ensure only necessary services are running",
                description="Unnecessary services increase the attack surface.",
                severity=Severity.HIGH,
                frameworks=["pci-dss"],
                check_function=self._check_unnecessary_services,
                remediation="Disable unnecessary services using systemctl disable <service>",
                references=["PCI-DSS 2.2.1"],
                category="Services",
            ),
            ComplianceCheck(
                check_id="PCI-8.1.4",
                title="Ensure inactive accounts are disabled",
                description="Inactive accounts must be removed or disabled within 90 days.",
                severity=Severity.HIGH,
                frameworks=["pci-dss", "hipaa"],
                check_function=self._check_inactive_accounts,
                remediation="Lock inactive accounts: usermod -L <username>",
                references=["PCI-DSS 8.1.4", "HIPAA 164.312(d)"],
                category="Account Management",
            ),
            ComplianceCheck(
                check_id="PCI-10.1",
                title="Ensure audit logging captures user actions",
                description="Audit trails must link all access to system components to individual users.",
                severity=Severity.CRITICAL,
                frameworks=["pci-dss", "hipaa"],
                check_function=self._check_audit_logging,
                remediation="Install and configure auditd with appropriate rules",
                references=["PCI-DSS 10.1", "HIPAA 164.312(b)"],
                category="Audit Logging",
            ),
        ])

        # HIPAA Specific Checks
        self.checks.extend([
            ComplianceCheck(
                check_id="HIPAA-164.312(a)(1)",
                title="Ensure unique user identification",
                description="Each user must have a unique identifier for access control.",
                severity=Severity.CRITICAL,
                frameworks=["hipaa"],
                check_function=self._check_unique_user_ids,
                remediation="Ensure each user has a unique UID in /etc/passwd",
                references=["HIPAA 164.312(a)(1)"],
                category="Access Control",
            ),
            ComplianceCheck(
                check_id="HIPAA-164.312(a)(2)(iv)",
                title="Ensure encryption and decryption mechanisms",
                description="ePHI must be encrypted at rest and in transit.",
                severity=Severity.CRITICAL,
                frameworks=["hipaa"],
                check_function=self._check_encryption_available,
                remediation="Ensure cryptographic modules are available and configured",
                references=["HIPAA 164.312(a)(2)(iv)"],
                category="Encryption",
            ),
            ComplianceCheck(
                check_id="HIPAA-164.312(c)(1)",
                title="Ensure integrity controls are implemented",
                description="Mechanisms must protect ePHI from improper alteration or destruction.",
                severity=Severity.HIGH,
                frameworks=["hipaa"],
                check_function=self._check_integrity_tools,
                remediation="Install and configure AIDE or similar integrity monitoring tool",
                references=["HIPAA 164.312(c)(1)"],
                category="Integrity",
            ),
        ])

    # Check implementations
    def _check_cramfs_disabled(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if cramfs filesystem is disabled."""
        evidence: dict[str, Any] = {}
        code, stdout, _ = self._run_command(["modprobe", "-n", "-v", "cramfs"])
        evidence["modprobe_output"] = stdout

        if "install /bin/true" in stdout or "install /bin/false" in stdout:
            return ComplianceStatus.PASS, "cramfs module is disabled", evidence

        code, stdout, _ = self._run_command(["lsmod"])
        evidence["lsmod_output"] = stdout
        if "cramfs" in stdout:
            return ComplianceStatus.FAIL, "cramfs module is loaded", evidence

        return ComplianceStatus.WARNING, "cramfs module not explicitly disabled", evidence

    def _check_bootloader_password(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if bootloader password is configured."""
        evidence: dict[str, Any] = {}
        grub_cfg_paths = [
            "/boot/grub2/grub.cfg",
            "/boot/grub/grub.cfg",
            "/boot/efi/EFI/*/grub.cfg",
        ]

        for path in grub_cfg_paths:
            import glob
            for found_path in glob.glob(path):
                content = self._read_file(found_path)
                if content:
                    evidence["grub_cfg_path"] = found_path
                    if "password" in content.lower() or "set superusers" in content:
                        evidence["password_configured"] = True
                        return ComplianceStatus.PASS, "Bootloader password is configured", evidence

        user_cfg = self._read_file("/boot/grub2/user.cfg")
        if user_cfg and "GRUB2_PASSWORD" in user_cfg:
            evidence["user_cfg_exists"] = True
            return ComplianceStatus.PASS, "Bootloader password is configured", evidence

        return ComplianceStatus.FAIL, "Bootloader password is not configured", evidence

    def _check_ip_forwarding_disabled(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if IP forwarding is disabled."""
        evidence: dict[str, Any] = {}
        ipv4_forward = self._read_file("/proc/sys/net/ipv4/ip_forward")
        if ipv4_forward:
            evidence["ipv4_forward"] = ipv4_forward.strip()

        ipv6_forward = self._read_file("/proc/sys/net/ipv6/conf/all/forwarding")
        if ipv6_forward:
            evidence["ipv6_forward"] = ipv6_forward.strip()

        if evidence.get("ipv4_forward") == "0" and evidence.get("ipv6_forward", "0") == "0":
            return ComplianceStatus.PASS, "IP forwarding is disabled", evidence

        return ComplianceStatus.FAIL, "IP forwarding is enabled", evidence

    def _check_rsyslog_enabled(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if rsyslog is installed and enabled."""
        evidence: dict[str, Any] = {}

        # Check if rsyslog is installed
        code, stdout, _ = self._run_command(["which", "rsyslogd"])
        evidence["rsyslogd_path"] = stdout.strip() if code == 0 else None

        # Check if rsyslog service is enabled
        code, stdout, _ = self._run_command(["systemctl", "is-enabled", "rsyslog"])
        evidence["service_enabled"] = stdout.strip()

        # Check if rsyslog service is active
        code, stdout, _ = self._run_command(["systemctl", "is-active", "rsyslog"])
        evidence["service_active"] = stdout.strip()

        if evidence.get("service_enabled") == "enabled" and evidence.get("service_active") == "active":
            return ComplianceStatus.PASS, "rsyslog is installed and running", evidence

        if evidence.get("rsyslogd_path"):
            return ComplianceStatus.WARNING, "rsyslog is installed but not properly configured", evidence

        return ComplianceStatus.FAIL, "rsyslog is not installed or not enabled", evidence

    def _check_sshd_config_permissions(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check permissions on sshd_config."""
        evidence: dict[str, Any] = {}
        sshd_config = "/etc/ssh/sshd_config"

        if not self._file_exists(sshd_config):
            return ComplianceStatus.NOT_APPLICABLE, "SSH is not installed", evidence

        try:
            stat_info = os.stat(sshd_config)
            permissions = stat_info.st_mode & 0o777
            evidence["permissions"] = oct(permissions)
            evidence["owner_uid"] = stat_info.st_uid
            evidence["owner_gid"] = stat_info.st_gid

            try:
                evidence["owner"] = pwd.getpwuid(stat_info.st_uid).pw_name
                evidence["group"] = grp.getgrgid(stat_info.st_gid).gr_name
            except KeyError:
                pass

            if permissions <= 0o600 and stat_info.st_uid == 0:
                return ComplianceStatus.PASS, "sshd_config has secure permissions", evidence

            return ComplianceStatus.FAIL, f"sshd_config has insecure permissions: {oct(permissions)}", evidence
        except PermissionError:
            return ComplianceStatus.ERROR, "Cannot check sshd_config permissions", evidence

    def _check_ssh_protocol_2(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if SSH Protocol 2 is enforced."""
        evidence: dict[str, Any] = {}
        sshd_config = self._read_file("/etc/ssh/sshd_config")

        if not sshd_config:
            return ComplianceStatus.NOT_APPLICABLE, "SSH is not installed", evidence

        evidence["config_exists"] = True

        # In modern OpenSSH (7.4+), Protocol 1 is removed
        code, stdout, _ = self._run_command(["ssh", "-V"])
        evidence["ssh_version"] = stdout.strip() if stdout else "unknown"

        # Check for explicit Protocol setting
        protocol_match = re.search(r"^\s*Protocol\s+(\d+)", sshd_config, re.MULTILINE | re.IGNORECASE)
        if protocol_match:
            protocol = protocol_match.group(1)
            evidence["protocol_setting"] = protocol
            if protocol == "2":
                return ComplianceStatus.PASS, "SSH Protocol 2 is configured", evidence
            return ComplianceStatus.FAIL, f"SSH Protocol {protocol} is configured", evidence

        # Modern SSH defaults to Protocol 2 only
        return ComplianceStatus.PASS, "SSH defaults to Protocol 2 (modern OpenSSH)", evidence

    def _check_ssh_max_auth_tries(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check SSH MaxAuthTries setting."""
        evidence: dict[str, Any] = {}
        sshd_config = self._read_file("/etc/ssh/sshd_config")

        if not sshd_config:
            return ComplianceStatus.NOT_APPLICABLE, "SSH is not installed", evidence

        match = re.search(r"^\s*MaxAuthTries\s+(\d+)", sshd_config, re.MULTILINE | re.IGNORECASE)
        if match:
            max_tries = int(match.group(1))
            evidence["max_auth_tries"] = max_tries
            if max_tries <= 4:
                return ComplianceStatus.PASS, f"MaxAuthTries is set to {max_tries}", evidence
            return ComplianceStatus.FAIL, f"MaxAuthTries is set to {max_tries} (should be 4 or less)", evidence

        evidence["max_auth_tries"] = "default (6)"
        return ComplianceStatus.FAIL, "MaxAuthTries is not configured (default is 6)", evidence

    def _check_ssh_root_login_disabled(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if SSH root login is disabled."""
        evidence: dict[str, Any] = {}
        sshd_config = self._read_file("/etc/ssh/sshd_config")

        if not sshd_config:
            return ComplianceStatus.NOT_APPLICABLE, "SSH is not installed", evidence

        match = re.search(r"^\s*PermitRootLogin\s+(\S+)", sshd_config, re.MULTILINE | re.IGNORECASE)
        if match:
            setting = match.group(1).lower()
            evidence["permit_root_login"] = setting
            if setting == "no":
                return ComplianceStatus.PASS, "SSH root login is disabled", evidence
            if setting == "prohibit-password" or setting == "without-password":
                return ComplianceStatus.WARNING, "SSH root login only allows key-based auth", evidence
            return ComplianceStatus.FAIL, f"SSH root login is set to: {setting}", evidence

        return ComplianceStatus.FAIL, "PermitRootLogin is not configured (default allows root)", evidence

    def _check_password_requirements(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check password creation requirements."""
        evidence: dict[str, Any] = {}

        # Check pwquality.conf
        pwquality_conf = self._read_file("/etc/security/pwquality.conf")
        if pwquality_conf:
            evidence["pwquality_exists"] = True
            minlen_match = re.search(r"^\s*minlen\s*=\s*(\d+)", pwquality_conf, re.MULTILINE)
            if minlen_match:
                evidence["minlen"] = int(minlen_match.group(1))

            minclass_match = re.search(r"^\s*minclass\s*=\s*(\d+)", pwquality_conf, re.MULTILINE)
            if minclass_match:
                evidence["minclass"] = int(minclass_match.group(1))

        # Check login.defs
        login_defs = self._read_file("/etc/login.defs")
        if login_defs:
            pass_min_len = re.search(r"^\s*PASS_MIN_LEN\s+(\d+)", login_defs, re.MULTILINE)
            if pass_min_len:
                evidence["pass_min_len"] = int(pass_min_len.group(1))

        # Evaluate findings
        minlen = evidence.get("minlen", evidence.get("pass_min_len", 0))
        minclass = evidence.get("minclass", 0)

        if minlen >= 14 and minclass >= 4:
            return ComplianceStatus.PASS, "Strong password requirements are configured", evidence

        if minlen >= 8:
            return ComplianceStatus.WARNING, "Password requirements exist but could be stronger", evidence

        return ComplianceStatus.FAIL, "Password requirements are not adequately configured", evidence

    def _check_password_expiration(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check password expiration settings."""
        evidence: dict[str, Any] = {}
        login_defs = self._read_file("/etc/login.defs")

        if not login_defs:
            return ComplianceStatus.ERROR, "Cannot read /etc/login.defs", evidence

        match = re.search(r"^\s*PASS_MAX_DAYS\s+(\d+)", login_defs, re.MULTILINE)
        if match:
            max_days = int(match.group(1))
            evidence["pass_max_days"] = max_days
            if max_days <= 365:
                return ComplianceStatus.PASS, f"Password expiration is set to {max_days} days", evidence
            return ComplianceStatus.FAIL, f"Password expiration is {max_days} days (should be 365 or less)", evidence

        return ComplianceStatus.FAIL, "PASS_MAX_DAYS is not configured", evidence

    def _check_passwd_permissions(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check permissions on /etc/passwd."""
        evidence: dict[str, Any] = {}
        passwd_file = "/etc/passwd"

        try:
            stat_info = os.stat(passwd_file)
            permissions = stat_info.st_mode & 0o777
            evidence["permissions"] = oct(permissions)
            evidence["owner_uid"] = stat_info.st_uid

            if permissions == 0o644 and stat_info.st_uid == 0:
                return ComplianceStatus.PASS, "/etc/passwd has correct permissions", evidence

            return ComplianceStatus.FAIL, f"/etc/passwd has permissions {oct(permissions)}", evidence
        except (PermissionError, FileNotFoundError) as e:
            return ComplianceStatus.ERROR, f"Cannot check /etc/passwd: {e}", evidence

    def _check_shadow_permissions(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check permissions on /etc/shadow."""
        evidence: dict[str, Any] = {}
        shadow_file = "/etc/shadow"

        try:
            stat_info = os.stat(shadow_file)
            permissions = stat_info.st_mode & 0o777
            evidence["permissions"] = oct(permissions)
            evidence["owner_uid"] = stat_info.st_uid

            # Shadow should be 000 or 640 (some distros use 640 with shadow group)
            if permissions in (0o000, 0o400, 0o640) and stat_info.st_uid == 0:
                return ComplianceStatus.PASS, "/etc/shadow has secure permissions", evidence

            return ComplianceStatus.FAIL, f"/etc/shadow has permissions {oct(permissions)}", evidence
        except (PermissionError, FileNotFoundError) as e:
            return ComplianceStatus.ERROR, f"Cannot check /etc/shadow: {e}", evidence

    def _check_firewall_active(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if firewall is active."""
        evidence: dict[str, Any] = {}

        # Check firewalld
        code, stdout, _ = self._run_command(["systemctl", "is-active", "firewalld"])
        evidence["firewalld_status"] = stdout.strip()
        if stdout.strip() == "active":
            return ComplianceStatus.PASS, "firewalld is active", evidence

        # Check iptables
        code, stdout, _ = self._run_command(["iptables", "-L", "-n"])
        if code == 0:
            # Check if there are any rules beyond default
            lines = [l for l in stdout.split("\n") if l and not l.startswith("Chain") and not l.startswith("target")]
            evidence["iptables_rules_count"] = len(lines)
            if lines:
                return ComplianceStatus.PASS, "iptables has active rules", evidence

        # Check nftables
        code, stdout, _ = self._run_command(["nft", "list", "ruleset"])
        if code == 0 and stdout.strip():
            evidence["nftables_active"] = True
            return ComplianceStatus.PASS, "nftables is active", evidence

        # Check ufw
        code, stdout, _ = self._run_command(["ufw", "status"])
        if code == 0 and "active" in stdout.lower():
            evidence["ufw_status"] = "active"
            return ComplianceStatus.PASS, "ufw firewall is active", evidence

        return ComplianceStatus.FAIL, "No active firewall detected", evidence

    def _check_unnecessary_services(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check for potentially unnecessary services."""
        evidence: dict[str, Any] = {}
        risky_services = [
            "telnet", "rsh", "rlogin", "rexec", "tftp",
            "talk", "ntalk", "xinetd", "chargen", "daytime",
            "discard", "echo", "time",
        ]

        running_risky = []
        for service in risky_services:
            code, stdout, _ = self._run_command(["systemctl", "is-active", service])
            if stdout.strip() == "active":
                running_risky.append(service)

        evidence["risky_services_checked"] = risky_services
        evidence["risky_services_running"] = running_risky

        if not running_risky:
            return ComplianceStatus.PASS, "No unnecessary risky services detected", evidence

        return ComplianceStatus.FAIL, f"Risky services running: {', '.join(running_risky)}", evidence

    def _check_inactive_accounts(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check for inactive user accounts."""
        evidence: dict[str, Any] = {}
        inactive_accounts = []

        try:
            with open("/etc/shadow", "r") as f:
                for line in f:
                    parts = line.strip().split(":")
                    if len(parts) >= 8:
                        username = parts[0]
                        last_change = parts[2]
                        inactive = parts[6] if parts[6] else ""

                        # Skip system accounts
                        try:
                            user_info = pwd.getpwnam(username)
                            if user_info.pw_uid < 1000:
                                continue
                        except KeyError:
                            continue

                        # Check if account has no inactive setting
                        if not inactive or inactive == "":
                            inactive_accounts.append(username)

            evidence["accounts_without_inactive_setting"] = inactive_accounts

            if not inactive_accounts:
                return ComplianceStatus.PASS, "All accounts have inactive settings", evidence

            return ComplianceStatus.WARNING, f"Accounts without inactive setting: {len(inactive_accounts)}", evidence

        except PermissionError:
            return ComplianceStatus.ERROR, "Cannot read /etc/shadow (need root)", evidence

    def _check_audit_logging(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if audit logging is properly configured."""
        evidence: dict[str, Any] = {}

        # Check if auditd is installed and running
        code, stdout, _ = self._run_command(["systemctl", "is-active", "auditd"])
        evidence["auditd_status"] = stdout.strip()

        if stdout.strip() != "active":
            return ComplianceStatus.FAIL, "auditd is not running", evidence

        # Check for audit rules
        code, stdout, _ = self._run_command(["auditctl", "-l"])
        if code == 0:
            rules = [r for r in stdout.split("\n") if r.strip()]
            evidence["audit_rules_count"] = len(rules)
            evidence["sample_rules"] = rules[:5]  # First 5 rules

            if len(rules) > 0:
                return ComplianceStatus.PASS, f"auditd is active with {len(rules)} rules", evidence

        return ComplianceStatus.WARNING, "auditd is running but no rules configured", evidence

    def _check_unique_user_ids(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check for unique user IDs."""
        evidence: dict[str, Any] = {}
        uid_map: dict[int, list[str]] = {}

        try:
            with open("/etc/passwd", "r") as f:
                for line in f:
                    parts = line.strip().split(":")
                    if len(parts) >= 3:
                        username = parts[0]
                        uid = int(parts[2])
                        if uid not in uid_map:
                            uid_map[uid] = []
                        uid_map[uid].append(username)

            duplicates = {uid: users for uid, users in uid_map.items() if len(users) > 1}
            evidence["duplicate_uids"] = duplicates

            if not duplicates:
                return ComplianceStatus.PASS, "All user IDs are unique", evidence

            return ComplianceStatus.FAIL, f"Found {len(duplicates)} duplicate UIDs", evidence

        except (PermissionError, FileNotFoundError) as e:
            return ComplianceStatus.ERROR, f"Cannot check /etc/passwd: {e}", evidence

    def _check_encryption_available(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if encryption capabilities are available."""
        evidence: dict[str, Any] = {}

        # Check for OpenSSL
        code, stdout, _ = self._run_command(["openssl", "version"])
        if code == 0:
            evidence["openssl_version"] = stdout.strip()

        # Check for dm-crypt/LUKS
        code, stdout, _ = self._run_command(["which", "cryptsetup"])
        evidence["cryptsetup_available"] = code == 0

        # Check for encrypted filesystems
        code, stdout, _ = self._run_command(["lsblk", "-o", "NAME,TYPE,FSTYPE"])
        if code == 0:
            evidence["block_devices"] = stdout
            if "crypt" in stdout.lower():
                evidence["encrypted_volumes_found"] = True

        if evidence.get("openssl_version") and evidence.get("cryptsetup_available"):
            return ComplianceStatus.PASS, "Encryption tools are available", evidence

        return ComplianceStatus.WARNING, "Some encryption tools may be missing", evidence

    def _check_integrity_tools(self) -> tuple[ComplianceStatus, str, dict[str, Any]]:
        """Check if file integrity monitoring tools are installed."""
        evidence: dict[str, Any] = {}
        integrity_tools = ["aide", "tripwire", "ossec", "samhain"]

        found_tools = []
        for tool in integrity_tools:
            code, _, _ = self._run_command(["which", tool])
            if code == 0:
                found_tools.append(tool)

        evidence["integrity_tools_checked"] = integrity_tools
        evidence["integrity_tools_found"] = found_tools

        # Check for AIDE database
        aide_db_paths = ["/var/lib/aide/aide.db", "/var/lib/aide/aide.db.gz"]
        for path in aide_db_paths:
            if self._file_exists(path):
                evidence["aide_database"] = path
                break

        if found_tools:
            return ComplianceStatus.PASS, f"Integrity tool(s) found: {', '.join(found_tools)}", evidence

        return ComplianceStatus.FAIL, "No file integrity monitoring tools installed", evidence

    def run_audit(self, dry_run: bool = False) -> list[ComplianceResult]:
        """
        Execute all applicable compliance checks.

        Args:
            dry_run: If True, list checks without executing them

        Returns:
            List of ComplianceResult objects
        """
        self.results = []

        for check in self.checks:
            # Filter by framework
            if "all" not in self.frameworks:
                if not any(f in self.frameworks for f in check.frameworks):
                    continue

            # Filter by severity
            if check.severity > self.severity_threshold:
                continue

            if dry_run:
                self.logger.info(f"[DRY RUN] Would execute: {check.check_id} - {check.title}")
                continue

            self.logger.info(f"Running check: {check.check_id} - {check.title}")

            try:
                status, message, evidence = check.check_function()
            except Exception as e:
                self.logger.error(f"Error running check {check.check_id}: {e}")
                status = ComplianceStatus.ERROR
                message = str(e)
                evidence = {"error": str(e)}

            result = ComplianceResult(
                check_id=check.check_id,
                title=check.title,
                status=status,
                severity=check.severity,
                message=message,
                evidence=evidence,
                remediation=check.remediation,
                frameworks=check.frameworks,
                category=check.category,
            )
            self.results.append(result)

            status_symbol = {
                ComplianceStatus.PASS: "[PASS]",
                ComplianceStatus.FAIL: "[FAIL]",
                ComplianceStatus.WARNING: "[WARN]",
                ComplianceStatus.NOT_APPLICABLE: "[N/A]",
                ComplianceStatus.ERROR: "[ERR]",
            }.get(status, "[???]")

            self.logger.info(f"  {status_symbol} {message}")

        return self.results

    def generate_report(
        self,
        output_format: str = "json",
        report_dir: str = ".",
    ) -> str:
        """
        Generate a compliance report.

        Args:
            output_format: Report format (json, html, text)
            report_dir: Directory to save the report

        Returns:
            Path to the generated report
        """
        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        hostname = socket.gethostname()

        # Calculate statistics
        stats = {
            "total": len(self.results),
            "pass": sum(1 for r in self.results if r.status == ComplianceStatus.PASS),
            "fail": sum(1 for r in self.results if r.status == ComplianceStatus.FAIL),
            "warning": sum(1 for r in self.results if r.status == ComplianceStatus.WARNING),
            "error": sum(1 for r in self.results if r.status == ComplianceStatus.ERROR),
            "not_applicable": sum(1 for r in self.results if r.status == ComplianceStatus.NOT_APPLICABLE),
        }

        if stats["total"] > 0:
            stats["compliance_score"] = round(
                (stats["pass"] / (stats["total"] - stats["not_applicable"])) * 100
                if (stats["total"] - stats["not_applicable"]) > 0
                else 0,
                2,
            )
        else:
            stats["compliance_score"] = 0

        report_data = {
            "report_metadata": {
                "timestamp": timestamp,
                "hostname": hostname,
                "frameworks": self.frameworks,
                "generated_by": "compliance_auditor",
                "version": "1.0.0",
            },
            "statistics": stats,
            "results": [
                {
                    "check_id": r.check_id,
                    "title": r.title,
                    "status": r.status.value,
                    "severity": r.severity.name,
                    "message": r.message,
                    "evidence": r.evidence,
                    "remediation": r.remediation,
                    "frameworks": r.frameworks,
                    "category": r.category,
                    "timestamp": r.timestamp,
                }
                for r in self.results
            ],
        }

        # Create report directory
        Path(report_dir).mkdir(parents=True, exist_ok=True)

        if output_format == "json":
            report_path = Path(report_dir) / f"compliance_report_{hostname}_{timestamp}.json"
            with open(report_path, "w") as f:
                json.dump(report_data, f, indent=2)

        elif output_format == "html":
            report_path = Path(report_dir) / f"compliance_report_{hostname}_{timestamp}.html"
            html_content = self._generate_html_report(report_data)
            with open(report_path, "w") as f:
                f.write(html_content)

        else:  # text
            report_path = Path(report_dir) / f"compliance_report_{hostname}_{timestamp}.txt"
            text_content = self._generate_text_report(report_data)
            with open(report_path, "w") as f:
                f.write(text_content)

        self.logger.info(f"Report generated: {report_path}")
        return str(report_path)

    def _generate_html_report(self, data: dict) -> str:
        """Generate an HTML compliance report."""
        stats = data["statistics"]
        results = data["results"]

        # Group results by category
        categories: dict[str, list] = {}
        for r in results:
            cat = r["category"]
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(r)

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Compliance Report - {data['report_metadata']['hostname']}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{ background: #1a1a2e; color: white; padding: 30px; border-radius: 8px; margin-bottom: 20px; }}
        .header h1 {{ margin: 0 0 10px 0; }}
        .header .meta {{ opacity: 0.8; font-size: 14px; }}
        .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin-bottom: 20px; }}
        .stat-card {{ background: white; padding: 20px; border-radius: 8px; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .stat-card .value {{ font-size: 32px; font-weight: bold; }}
        .stat-card .label {{ color: #666; font-size: 14px; }}
        .stat-card.pass .value {{ color: #28a745; }}
        .stat-card.fail .value {{ color: #dc3545; }}
        .stat-card.warning .value {{ color: #ffc107; }}
        .stat-card.score .value {{ color: #007bff; }}
        .category {{ background: white; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .category-header {{ padding: 15px 20px; border-bottom: 1px solid #eee; font-weight: bold; font-size: 18px; }}
        .check {{ padding: 15px 20px; border-bottom: 1px solid #f0f0f0; }}
        .check:last-child {{ border-bottom: none; }}
        .check-header {{ display: flex; align-items: center; gap: 10px; }}
        .status {{ padding: 4px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; }}
        .status.PASS {{ background: #d4edda; color: #155724; }}
        .status.FAIL {{ background: #f8d7da; color: #721c24; }}
        .status.WARNING {{ background: #fff3cd; color: #856404; }}
        .status.ERROR {{ background: #f8d7da; color: #721c24; }}
        .status.N\\/A {{ background: #e2e3e5; color: #383d41; }}
        .severity {{ padding: 4px 8px; border-radius: 4px; font-size: 11px; }}
        .severity.CRITICAL {{ background: #721c24; color: white; }}
        .severity.HIGH {{ background: #dc3545; color: white; }}
        .severity.MEDIUM {{ background: #ffc107; color: #333; }}
        .severity.LOW {{ background: #17a2b8; color: white; }}
        .severity.INFO {{ background: #6c757d; color: white; }}
        .check-title {{ font-weight: 500; flex-grow: 1; }}
        .check-id {{ color: #666; font-size: 12px; }}
        .check-message {{ margin-top: 8px; color: #555; }}
        .check-remediation {{ margin-top: 10px; padding: 10px; background: #f8f9fa; border-radius: 4px; font-size: 13px; }}
        .check-remediation strong {{ color: #333; }}
        .evidence {{ margin-top: 10px; padding: 10px; background: #f1f1f1; border-radius: 4px; font-family: monospace; font-size: 12px; white-space: pre-wrap; max-height: 200px; overflow-y: auto; }}
        .toggle-evidence {{ cursor: pointer; color: #007bff; font-size: 12px; margin-top: 8px; }}
        .frameworks {{ margin-top: 5px; }}
        .framework-tag {{ display: inline-block; padding: 2px 6px; background: #e9ecef; border-radius: 3px; font-size: 11px; margin-right: 5px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Compliance Audit Report</h1>
            <div class="meta">
                Host: {data['report_metadata']['hostname']} |
                Date: {data['report_metadata']['timestamp']} |
                Frameworks: {', '.join(data['report_metadata']['frameworks']).upper()}
            </div>
        </div>

        <div class="stats">
            <div class="stat-card score">
                <div class="value">{stats['compliance_score']}%</div>
                <div class="label">Compliance Score</div>
            </div>
            <div class="stat-card pass">
                <div class="value">{stats['pass']}</div>
                <div class="label">Passed</div>
            </div>
            <div class="stat-card fail">
                <div class="value">{stats['fail']}</div>
                <div class="label">Failed</div>
            </div>
            <div class="stat-card warning">
                <div class="value">{stats['warning']}</div>
                <div class="label">Warnings</div>
            </div>
            <div class="stat-card">
                <div class="value">{stats['total']}</div>
                <div class="label">Total Checks</div>
            </div>
        </div>
"""

        for category, checks in sorted(categories.items()):
            html += f"""
        <div class="category">
            <div class="category-header">{category}</div>
"""
            for check in checks:
                evidence_json = json.dumps(check["evidence"], indent=2)
                evidence_id = hashlib.md5(check["check_id"].encode()).hexdigest()[:8]
                html += f"""
            <div class="check">
                <div class="check-header">
                    <span class="status {check['status']}">{check['status']}</span>
                    <span class="severity {check['severity']}">{check['severity']}</span>
                    <span class="check-title">{check['title']}</span>
                    <span class="check-id">{check['check_id']}</span>
                </div>
                <div class="check-message">{check['message']}</div>
                <div class="frameworks">
                    {''.join(f'<span class="framework-tag">{f.upper()}</span>' for f in check['frameworks'])}
                </div>
                {f'<div class="check-remediation"><strong>Remediation:</strong> {check["remediation"]}</div>' if check['status'] == 'FAIL' else ''}
                <div class="toggle-evidence" onclick="document.getElementById('ev-{evidence_id}').style.display = document.getElementById('ev-{evidence_id}').style.display === 'none' ? 'block' : 'none'">
                    Toggle Evidence
                </div>
                <div class="evidence" id="ev-{evidence_id}" style="display: none;">{evidence_json}</div>
            </div>
"""
            html += "        </div>\n"

        html += """
    </div>
</body>
</html>
"""
        return html

    def _generate_text_report(self, data: dict) -> str:
        """Generate a plain text compliance report."""
        lines = [
            "=" * 80,
            "COMPLIANCE AUDIT REPORT",
            "=" * 80,
            f"Hostname: {data['report_metadata']['hostname']}",
            f"Timestamp: {data['report_metadata']['timestamp']}",
            f"Frameworks: {', '.join(data['report_metadata']['frameworks']).upper()}",
            "",
            "-" * 80,
            "SUMMARY",
            "-" * 80,
            f"Compliance Score: {data['statistics']['compliance_score']}%",
            f"Total Checks: {data['statistics']['total']}",
            f"Passed: {data['statistics']['pass']}",
            f"Failed: {data['statistics']['fail']}",
            f"Warnings: {data['statistics']['warning']}",
            f"Errors: {data['statistics']['error']}",
            f"Not Applicable: {data['statistics']['not_applicable']}",
            "",
        ]

        # Group by status for easier reading
        for status in ["FAIL", "WARNING", "PASS", "ERROR", "N/A"]:
            status_results = [r for r in data["results"] if r["status"] == status]
            if status_results:
                lines.extend([
                    "-" * 80,
                    f"{status} ({len(status_results)})",
                    "-" * 80,
                ])
                for r in status_results:
                    lines.extend([
                        f"\n[{r['check_id']}] {r['title']}",
                        f"  Severity: {r['severity']}",
                        f"  Status: {r['status']}",
                        f"  Message: {r['message']}",
                        f"  Frameworks: {', '.join(r['frameworks']).upper()}",
                    ])
                    if r["status"] == "FAIL":
                        lines.append(f"  Remediation: {r['remediation']}")

        return "\n".join(lines)


def parse_severity(value: str) -> Severity:
    """Parse severity string to Severity enum."""
    severity_map = {
        "critical": Severity.CRITICAL,
        "high": Severity.HIGH,
        "medium": Severity.MEDIUM,
        "low": Severity.LOW,
        "info": Severity.INFO,
    }
    return severity_map.get(value.lower(), Severity.INFO)


def main() -> int:
    """Main entry point for the compliance auditor."""
    parser = argparse.ArgumentParser(
        description="Linux System Compliance Auditor - Check systems against CIS, PCI-DSS, and HIPAA standards",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --framework cis --output-format html
      Run CIS benchmark checks and generate HTML report

  %(prog)s --framework pci-dss --severity-threshold high --verbose
      Run PCI-DSS checks for high and critical findings only

  %(prog)s --framework all --output-format json --report-dir /var/reports
      Run all frameworks and save JSON report to specified directory

  %(prog)s --framework hipaa --dry-run
      Preview HIPAA checks without executing them

Supported Frameworks:
  cis       - CIS Benchmarks for Linux
  pci-dss   - Payment Card Industry Data Security Standard
  hipaa     - HIPAA Security Rule baselines
  all       - Run all available frameworks

Severity Levels (from highest to lowest):
  critical, high, medium, low, info
""",
    )

    parser.add_argument(
        "-f", "--framework",
        choices=["cis", "pci-dss", "hipaa", "all"],
        default="all",
        help="Compliance framework to audit against (default: all)",
    )
    parser.add_argument(
        "-o", "--output-format",
        choices=["json", "html", "text"],
        default="json",
        help="Report output format (default: json)",
    )
    parser.add_argument(
        "-d", "--report-dir",
        default=".",
        help="Directory to save reports (default: current directory)",
    )
    parser.add_argument(
        "-s", "--severity-threshold",
        choices=["critical", "high", "medium", "low", "info"],
        default="info",
        help="Minimum severity level to report (default: info)",
    )
    parser.add_argument(
        "-l", "--log-file",
        help="Path to log file for detailed logging",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview checks without executing them",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 1.0.0",
    )

    args = parser.parse_args()

    # Configure logging level
    log_level = logging.DEBUG if args.verbose else logging.INFO

    # Initialize auditor
    frameworks = ["cis", "pci-dss", "hipaa"] if args.framework == "all" else [args.framework]

    try:
        auditor = ComplianceAuditor(
            frameworks=frameworks,
            severity_threshold=parse_severity(args.severity_threshold),
            log_level=log_level,
            log_file=args.log_file,
        )

        # Run audit
        results = auditor.run_audit(dry_run=args.dry_run)

        if args.dry_run:
            print(f"\nDry run complete. Would execute {len(auditor.checks)} checks.")
            return 0

        # Generate report
        report_path = auditor.generate_report(
            output_format=args.output_format,
            report_dir=args.report_dir,
        )

        # Print summary
        stats = {
            "total": len(results),
            "pass": sum(1 for r in results if r.status == ComplianceStatus.PASS),
            "fail": sum(1 for r in results if r.status == ComplianceStatus.FAIL),
            "warning": sum(1 for r in results if r.status == ComplianceStatus.WARNING),
        }

        print(f"\n{'=' * 60}")
        print("COMPLIANCE AUDIT SUMMARY")
        print(f"{'=' * 60}")
        print(f"Total Checks: {stats['total']}")
        print(f"Passed: {stats['pass']}")
        print(f"Failed: {stats['fail']}")
        print(f"Warnings: {stats['warning']}")

        if stats["total"] > 0:
            score = (stats["pass"] / stats["total"]) * 100
            print(f"Compliance Score: {score:.1f}%")

        print(f"\nReport saved to: {report_path}")

        # Return non-zero if there are failures
        return 1 if stats["fail"] > 0 else 0

    except KeyboardInterrupt:
        print("\nAudit interrupted by user")
        return 130
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
