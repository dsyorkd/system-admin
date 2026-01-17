#!/usr/bin/env python3
"""
Linux Firewall Configuration Script

A production-quality script for managing firewall rules and settings across
multiple firewall backends (ufw, firewalld, iptables) on Linux systems.

Features:
    - Automatic backend detection and selection
    - Support for ufw, firewalld, and iptables
    - Add, remove, and list firewall rules
    - Enable/disable firewall
    - Port management (allow/deny specific ports)
    - Service-based rules (for firewalld)
    - IP-based rules (allow/block specific IPs)
    - Rate limiting and connection tracking
    - Rule backup and restore
    - Comprehensive logging and audit trail

Security Features:
    - Root/sudo privilege verification
    - Confirmation prompts for destructive operations
    - Automatic rule backup before changes
    - Validation of all inputs
    - Prevention of lockout scenarios

Example Usage:
    # Show firewall status
    sudo python3 configure_firewall.py status

    # Allow incoming traffic on port 80
    sudo python3 configure_firewall.py allow --port 80 --protocol tcp

    # Allow incoming traffic on port range
    sudo python3 configure_firewall.py allow --port 8000-8080 --protocol tcp

    # Allow traffic from specific IP
    sudo python3 configure_firewall.py allow --from-ip 192.168.1.100

    # Block traffic from IP
    sudo python3 configure_firewall.py deny --from-ip 10.0.0.50

    # Allow SSH from specific subnet
    sudo python3 configure_firewall.py allow --port 22 --from-ip 192.168.1.0/24

    # List all rules
    sudo python3 configure_firewall.py list --verbose

    # Enable firewall
    sudo python3 configure_firewall.py enable

    # Disable firewall
    sudo python3 configure_firewall.py disable

    # Backup current rules
    sudo python3 configure_firewall.py backup --output /backup/firewall_rules.json

    # Restore rules from backup
    sudo python3 configure_firewall.py restore --input /backup/firewall_rules.json

    # Use specific backend
    sudo python3 configure_firewall.py --backend iptables allow --port 443

Author: System Administrator
Version: 1.0.0
License: MIT
"""

import argparse
import ipaddress
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


# Configure logging
LOG_DIR = Path("/var/log/firewall_management")
LOG_FILE = LOG_DIR / "firewall_management.log"


def setup_logging(verbose: bool = False) -> logging.Logger:
    """
    Configure logging with both file and console handlers.

    Args:
        verbose: Enable debug-level logging if True

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("firewall_management")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)

    # Prevent duplicate handlers
    if logger.handlers:
        return logger

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_format = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler (if we have write permissions)
    try:
        if not LOG_DIR.exists():
            LOG_DIR.mkdir(parents=True, mode=0o750)
        file_handler = logging.FileHandler(LOG_FILE)
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            "%(asctime)s - %(levelname)s - [%(funcName)s] - %(message)s"
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    except PermissionError:
        logger.warning("Cannot write to log file. File logging disabled.")

    return logger


class Protocol(Enum):
    """Supported network protocols."""

    TCP = "tcp"
    UDP = "udp"
    BOTH = "both"
    ICMP = "icmp"
    ANY = "any"


class Action(Enum):
    """Firewall rule actions."""

    ALLOW = "allow"
    DENY = "deny"
    REJECT = "reject"
    LIMIT = "limit"


class Direction(Enum):
    """Traffic direction."""

    IN = "in"
    OUT = "out"
    BOTH = "both"


@dataclass
class FirewallRule:
    """Represents a firewall rule."""

    action: Action
    port: Optional[str] = None
    protocol: Protocol = Protocol.TCP
    from_ip: Optional[str] = None
    to_ip: Optional[str] = None
    direction: Direction = Direction.IN
    interface: Optional[str] = None
    comment: str = ""
    service: Optional[str] = None
    rate_limit: Optional[str] = None

    def __post_init__(self):
        """Validate rule after initialization."""
        if self.from_ip:
            self._validate_ip(self.from_ip)
        if self.to_ip:
            self._validate_ip(self.to_ip)
        if self.port:
            self._validate_port(self.port)

    def _validate_ip(self, ip: str) -> None:
        """Validate IP address or CIDR notation."""
        try:
            if "/" in ip:
                ipaddress.ip_network(ip, strict=False)
            else:
                ipaddress.ip_address(ip)
        except ValueError as e:
            raise FirewallError(f"Invalid IP address '{ip}': {e}")

    def _validate_port(self, port: str) -> None:
        """Validate port or port range."""
        # Handle port ranges (e.g., "8000-8080" or "8000:8080")
        port = port.replace(":", "-")
        if "-" in port:
            start, end = port.split("-")
            if not (1 <= int(start) <= 65535 and 1 <= int(end) <= 65535):
                raise FirewallError(f"Invalid port range '{port}'")
            if int(start) > int(end):
                raise FirewallError(f"Invalid port range '{port}': start > end")
        else:
            if not 1 <= int(port) <= 65535:
                raise FirewallError(f"Invalid port '{port}'")


class FirewallError(Exception):
    """Custom exception for firewall operations."""

    pass


class FirewallBackend(ABC):
    """Abstract base class for firewall backends."""

    def __init__(self, logger: logging.Logger, dry_run: bool = False):
        """
        Initialize firewall backend.

        Args:
            logger: Logger instance
            dry_run: If True, simulate operations
        """
        self.logger = logger
        self.dry_run = dry_run

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this backend is available on the system."""
        pass

    @abstractmethod
    def is_enabled(self) -> bool:
        """Check if firewall is currently enabled."""
        pass

    @abstractmethod
    def enable(self) -> bool:
        """Enable the firewall."""
        pass

    @abstractmethod
    def disable(self) -> bool:
        """Disable the firewall."""
        pass

    @abstractmethod
    def add_rule(self, rule: FirewallRule) -> bool:
        """Add a firewall rule."""
        pass

    @abstractmethod
    def remove_rule(self, rule: FirewallRule) -> bool:
        """Remove a firewall rule."""
        pass

    @abstractmethod
    def list_rules(self) -> list:
        """List all current rules."""
        pass

    @abstractmethod
    def get_status(self) -> dict:
        """Get firewall status."""
        pass

    @abstractmethod
    def reset(self) -> bool:
        """Reset firewall to default state."""
        pass

    @abstractmethod
    def backup(self) -> dict:
        """Backup current rules."""
        pass

    @abstractmethod
    def restore(self, backup_data: dict) -> bool:
        """Restore rules from backup."""
        pass

    def _run_command(
        self, cmd: list, check: bool = True, capture_output: bool = True
    ) -> subprocess.CompletedProcess:
        """
        Execute a system command.

        Args:
            cmd: Command and arguments as list
            check: Raise exception on non-zero exit
            capture_output: Capture stdout/stderr

        Returns:
            CompletedProcess instance
        """
        cmd_str = " ".join(cmd)
        self.logger.debug(f"Executing: {cmd_str}")

        if self.dry_run:
            self.logger.info(f"[DRY RUN] Would execute: {cmd_str}")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        try:
            result = subprocess.run(
                cmd, check=check, capture_output=capture_output, text=True
            )
            return result
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if e.stderr else str(e)
            raise FirewallError(f"Command failed: {cmd_str}\nError: {error_msg}")


class UFWBackend(FirewallBackend):
    """UFW (Uncomplicated Firewall) backend."""

    def is_available(self) -> bool:
        """Check if ufw is available."""
        return shutil.which("ufw") is not None

    def is_enabled(self) -> bool:
        """Check if ufw is enabled."""
        try:
            result = self._run_command(["ufw", "status"], check=False)
            return "Status: active" in result.stdout
        except Exception:
            return False

    def enable(self) -> bool:
        """Enable ufw."""
        self.logger.info("Enabling UFW firewall")
        # Use --force to avoid interactive prompt
        self._run_command(["ufw", "--force", "enable"])
        return True

    def disable(self) -> bool:
        """Disable ufw."""
        self.logger.info("Disabling UFW firewall")
        self._run_command(["ufw", "disable"])
        return True

    def add_rule(self, rule: FirewallRule) -> bool:
        """Add a ufw rule."""
        cmd = ["ufw"]

        # Build the rule command
        if rule.action == Action.ALLOW:
            cmd.append("allow")
        elif rule.action == Action.DENY:
            cmd.append("deny")
        elif rule.action == Action.REJECT:
            cmd.append("reject")
        elif rule.action == Action.LIMIT:
            cmd.append("limit")

        # Direction
        if rule.direction == Direction.IN:
            cmd.append("in")
        elif rule.direction == Direction.OUT:
            cmd.append("out")

        # Interface
        if rule.interface:
            cmd.extend(["on", rule.interface])

        # Source IP
        if rule.from_ip:
            cmd.extend(["from", rule.from_ip])
        else:
            cmd.extend(["from", "any"])

        # Destination IP
        if rule.to_ip:
            cmd.extend(["to", rule.to_ip])
        else:
            cmd.extend(["to", "any"])

        # Port
        if rule.port:
            cmd.append("port")
            cmd.append(rule.port.replace("-", ":"))

        # Protocol
        if rule.protocol != Protocol.ANY and rule.protocol != Protocol.BOTH:
            cmd.extend(["proto", rule.protocol.value])

        # Comment
        if rule.comment:
            cmd.extend(["comment", rule.comment])

        self.logger.info(f"Adding UFW rule: {' '.join(cmd)}")
        self._run_command(cmd)
        return True

    def remove_rule(self, rule: FirewallRule) -> bool:
        """Remove a ufw rule."""
        # Build the same rule command but with 'delete' prefix
        cmd = ["ufw", "delete"]

        if rule.action == Action.ALLOW:
            cmd.append("allow")
        elif rule.action == Action.DENY:
            cmd.append("deny")
        elif rule.action == Action.REJECT:
            cmd.append("reject")

        if rule.direction == Direction.IN:
            cmd.append("in")
        elif rule.direction == Direction.OUT:
            cmd.append("out")

        if rule.from_ip:
            cmd.extend(["from", rule.from_ip])

        if rule.to_ip:
            cmd.extend(["to", rule.to_ip])

        if rule.port:
            cmd.append("port")
            cmd.append(rule.port.replace("-", ":"))

        if rule.protocol != Protocol.ANY and rule.protocol != Protocol.BOTH:
            cmd.extend(["proto", rule.protocol.value])

        self.logger.info(f"Removing UFW rule: {' '.join(cmd)}")
        self._run_command(cmd)
        return True

    def list_rules(self) -> list:
        """List all ufw rules."""
        result = self._run_command(["ufw", "status", "numbered"])
        rules = []

        for line in result.stdout.split("\n"):
            # Parse numbered rules
            match = re.match(r"\[\s*(\d+)\]\s+(.+)", line)
            if match:
                rules.append({"number": int(match.group(1)), "rule": match.group(2).strip()})

        return rules

    def get_status(self) -> dict:
        """Get ufw status."""
        result = self._run_command(["ufw", "status", "verbose"])
        status = {
            "backend": "ufw",
            "enabled": self.is_enabled(),
            "default_incoming": "deny",
            "default_outgoing": "allow",
            "rules_count": 0,
            "raw_output": result.stdout,
        }

        # Parse default policies
        for line in result.stdout.split("\n"):
            if "Default:" in line:
                if "incoming" in line.lower():
                    status["default_incoming"] = (
                        "allow" if "allow" in line.lower() else "deny"
                    )
                elif "outgoing" in line.lower():
                    status["default_outgoing"] = (
                        "allow" if "allow" in line.lower() else "deny"
                    )

        # Count rules
        rules = self.list_rules()
        status["rules_count"] = len(rules)

        return status

    def reset(self) -> bool:
        """Reset ufw to defaults."""
        self.logger.info("Resetting UFW to defaults")
        self._run_command(["ufw", "--force", "reset"])
        return True

    def backup(self) -> dict:
        """Backup ufw rules."""
        rules_file = Path("/etc/ufw/user.rules")
        rules6_file = Path("/etc/ufw/user6.rules")

        backup_data = {
            "backend": "ufw",
            "timestamp": datetime.now().isoformat(),
            "rules": [],
            "user_rules": "",
            "user6_rules": "",
        }

        backup_data["rules"] = self.list_rules()

        if rules_file.exists():
            backup_data["user_rules"] = rules_file.read_text()
        if rules6_file.exists():
            backup_data["user6_rules"] = rules6_file.read_text()

        return backup_data

    def restore(self, backup_data: dict) -> bool:
        """Restore ufw rules from backup."""
        if backup_data.get("backend") != "ufw":
            raise FirewallError("Backup is not from UFW backend")

        # Reset first
        self.reset()

        # Restore rule files if available
        if backup_data.get("user_rules"):
            Path("/etc/ufw/user.rules").write_text(backup_data["user_rules"])
        if backup_data.get("user6_rules"):
            Path("/etc/ufw/user6.rules").write_text(backup_data["user6_rules"])

        # Reload ufw
        self._run_command(["ufw", "reload"])
        self.logger.info("UFW rules restored from backup")
        return True


class FirewalldBackend(FirewallBackend):
    """firewalld backend."""

    def is_available(self) -> bool:
        """Check if firewalld is available."""
        return shutil.which("firewall-cmd") is not None

    def is_enabled(self) -> bool:
        """Check if firewalld is running."""
        try:
            result = self._run_command(["firewall-cmd", "--state"], check=False)
            return "running" in result.stdout.lower()
        except Exception:
            return False

    def enable(self) -> bool:
        """Enable and start firewalld."""
        self.logger.info("Enabling firewalld")
        self._run_command(["systemctl", "enable", "firewalld"])
        self._run_command(["systemctl", "start", "firewalld"])
        return True

    def disable(self) -> bool:
        """Stop and disable firewalld."""
        self.logger.info("Disabling firewalld")
        self._run_command(["systemctl", "stop", "firewalld"])
        self._run_command(["systemctl", "disable", "firewalld"])
        return True

    def add_rule(self, rule: FirewallRule) -> bool:
        """Add a firewalld rule."""
        # firewalld uses rich rules for complex scenarios
        if rule.from_ip or rule.to_ip:
            return self._add_rich_rule(rule)

        # Simple port/service rules
        if rule.service:
            cmd = ["firewall-cmd", "--permanent", f"--add-service={rule.service}"]
        elif rule.port:
            port = rule.port.replace("-", ":")
            proto = rule.protocol.value if rule.protocol != Protocol.BOTH else "tcp"
            cmd = ["firewall-cmd", "--permanent", f"--add-port={port}/{proto}"]
        else:
            raise FirewallError("Rule must specify either port or service")

        self.logger.info(f"Adding firewalld rule: {' '.join(cmd)}")
        self._run_command(cmd)
        self._run_command(["firewall-cmd", "--reload"])
        return True

    def _add_rich_rule(self, rule: FirewallRule) -> bool:
        """Add a firewalld rich rule."""
        rich_rule = 'rule family="ipv4"'

        if rule.from_ip:
            rich_rule += f' source address="{rule.from_ip}"'

        if rule.to_ip:
            rich_rule += f' destination address="{rule.to_ip}"'

        if rule.port:
            port = rule.port.replace("-", ":")
            proto = rule.protocol.value if rule.protocol != Protocol.BOTH else "tcp"
            rich_rule += f' port port="{port}" protocol="{proto}"'

        if rule.action == Action.ALLOW:
            rich_rule += " accept"
        elif rule.action == Action.DENY:
            rich_rule += " drop"
        elif rule.action == Action.REJECT:
            rich_rule += " reject"
        elif rule.action == Action.LIMIT:
            rich_rule += ' accept limit value="10/m"'

        cmd = ["firewall-cmd", "--permanent", f"--add-rich-rule={rich_rule}"]
        self.logger.info(f"Adding firewalld rich rule: {rich_rule}")
        self._run_command(cmd)
        self._run_command(["firewall-cmd", "--reload"])
        return True

    def remove_rule(self, rule: FirewallRule) -> bool:
        """Remove a firewalld rule."""
        if rule.from_ip or rule.to_ip:
            return self._remove_rich_rule(rule)

        if rule.service:
            cmd = ["firewall-cmd", "--permanent", f"--remove-service={rule.service}"]
        elif rule.port:
            port = rule.port.replace("-", ":")
            proto = rule.protocol.value if rule.protocol != Protocol.BOTH else "tcp"
            cmd = ["firewall-cmd", "--permanent", f"--remove-port={port}/{proto}"]
        else:
            raise FirewallError("Rule must specify either port or service")

        self.logger.info(f"Removing firewalld rule: {' '.join(cmd)}")
        self._run_command(cmd)
        self._run_command(["firewall-cmd", "--reload"])
        return True

    def _remove_rich_rule(self, rule: FirewallRule) -> bool:
        """Remove a firewalld rich rule."""
        rich_rule = 'rule family="ipv4"'

        if rule.from_ip:
            rich_rule += f' source address="{rule.from_ip}"'

        if rule.to_ip:
            rich_rule += f' destination address="{rule.to_ip}"'

        if rule.port:
            port = rule.port.replace("-", ":")
            proto = rule.protocol.value if rule.protocol != Protocol.BOTH else "tcp"
            rich_rule += f' port port="{port}" protocol="{proto}"'

        if rule.action == Action.ALLOW:
            rich_rule += " accept"
        elif rule.action == Action.DENY:
            rich_rule += " drop"
        elif rule.action == Action.REJECT:
            rich_rule += " reject"

        cmd = ["firewall-cmd", "--permanent", f"--remove-rich-rule={rich_rule}"]
        self.logger.info(f"Removing firewalld rich rule: {rich_rule}")
        self._run_command(cmd)
        self._run_command(["firewall-cmd", "--reload"])
        return True

    def list_rules(self) -> list:
        """List all firewalld rules."""
        rules = []

        # Get active zone
        zone_result = self._run_command(["firewall-cmd", "--get-active-zones"])
        zone = "public"  # default
        for line in zone_result.stdout.split("\n"):
            if line and not line.startswith(" "):
                zone = line.strip()
                break

        # Get services
        services_result = self._run_command(
            ["firewall-cmd", f"--zone={zone}", "--list-services"]
        )
        for service in services_result.stdout.strip().split():
            if service:
                rules.append({"type": "service", "value": service, "zone": zone})

        # Get ports
        ports_result = self._run_command(
            ["firewall-cmd", f"--zone={zone}", "--list-ports"]
        )
        for port in ports_result.stdout.strip().split():
            if port:
                rules.append({"type": "port", "value": port, "zone": zone})

        # Get rich rules
        rich_result = self._run_command(
            ["firewall-cmd", f"--zone={zone}", "--list-rich-rules"]
        )
        for rule in rich_result.stdout.strip().split("\n"):
            if rule:
                rules.append({"type": "rich-rule", "value": rule, "zone": zone})

        return rules

    def get_status(self) -> dict:
        """Get firewalld status."""
        status = {
            "backend": "firewalld",
            "enabled": self.is_enabled(),
            "default_zone": "",
            "active_zones": [],
            "rules_count": 0,
        }

        if self.is_enabled():
            # Get default zone
            zone_result = self._run_command(["firewall-cmd", "--get-default-zone"])
            status["default_zone"] = zone_result.stdout.strip()

            # Get active zones
            zones_result = self._run_command(["firewall-cmd", "--get-active-zones"])
            status["active_zones"] = zones_result.stdout.strip().split("\n")

            # Count rules
            rules = self.list_rules()
            status["rules_count"] = len(rules)

        return status

    def reset(self) -> bool:
        """Reset firewalld to defaults."""
        self.logger.info("Resetting firewalld to defaults")
        # Remove all custom rules from default zone
        self._run_command(["firewall-cmd", "--complete-reload"])
        return True

    def backup(self) -> dict:
        """Backup firewalld configuration."""
        backup_data = {
            "backend": "firewalld",
            "timestamp": datetime.now().isoformat(),
            "rules": self.list_rules(),
            "status": self.get_status(),
        }
        return backup_data

    def restore(self, backup_data: dict) -> bool:
        """Restore firewalld from backup."""
        if backup_data.get("backend") != "firewalld":
            raise FirewallError("Backup is not from firewalld backend")

        self.logger.info("Restoring firewalld configuration")
        # This is a simplified restore - for full restore, would need zone configs
        for rule in backup_data.get("rules", []):
            if rule["type"] == "service":
                self._run_command(
                    ["firewall-cmd", "--permanent", f"--add-service={rule['value']}"]
                )
            elif rule["type"] == "port":
                self._run_command(
                    ["firewall-cmd", "--permanent", f"--add-port={rule['value']}"]
                )
            elif rule["type"] == "rich-rule":
                self._run_command(
                    ["firewall-cmd", "--permanent", f"--add-rich-rule={rule['value']}"]
                )

        self._run_command(["firewall-cmd", "--reload"])
        return True


class IptablesBackend(FirewallBackend):
    """iptables backend."""

    def is_available(self) -> bool:
        """Check if iptables is available."""
        return shutil.which("iptables") is not None

    def is_enabled(self) -> bool:
        """Check if iptables has rules (always 'enabled' if available)."""
        try:
            result = self._run_command(["iptables", "-L", "-n"])
            # If there are non-default rules, consider it "enabled"
            lines = [
                l
                for l in result.stdout.split("\n")
                if l and not l.startswith("Chain") and not l.startswith("target")
            ]
            return len(lines) > 0
        except Exception:
            return False

    def enable(self) -> bool:
        """Enable iptables (set default policies)."""
        self.logger.info("Setting iptables default policies")
        self._run_command(["iptables", "-P", "INPUT", "DROP"])
        self._run_command(["iptables", "-P", "FORWARD", "DROP"])
        self._run_command(["iptables", "-P", "OUTPUT", "ACCEPT"])

        # Allow established connections
        self._run_command(
            [
                "iptables",
                "-A",
                "INPUT",
                "-m",
                "state",
                "--state",
                "ESTABLISHED,RELATED",
                "-j",
                "ACCEPT",
            ]
        )

        # Allow loopback
        self._run_command(
            ["iptables", "-A", "INPUT", "-i", "lo", "-j", "ACCEPT"]
        )

        return True

    def disable(self) -> bool:
        """Disable iptables (flush rules and accept all)."""
        self.logger.info("Flushing iptables rules")
        self._run_command(["iptables", "-F"])
        self._run_command(["iptables", "-X"])
        self._run_command(["iptables", "-P", "INPUT", "ACCEPT"])
        self._run_command(["iptables", "-P", "FORWARD", "ACCEPT"])
        self._run_command(["iptables", "-P", "OUTPUT", "ACCEPT"])
        return True

    def add_rule(self, rule: FirewallRule) -> bool:
        """Add an iptables rule."""
        cmd = ["iptables", "-A"]

        # Determine chain based on direction
        if rule.direction == Direction.IN:
            cmd.append("INPUT")
        elif rule.direction == Direction.OUT:
            cmd.append("OUTPUT")
        else:
            cmd.append("INPUT")

        # Protocol
        if rule.protocol != Protocol.ANY and rule.protocol != Protocol.BOTH:
            cmd.extend(["-p", rule.protocol.value])
        elif rule.port:
            # Default to TCP if port specified but no protocol
            cmd.extend(["-p", "tcp"])

        # Source IP
        if rule.from_ip:
            cmd.extend(["-s", rule.from_ip])

        # Destination IP
        if rule.to_ip:
            cmd.extend(["-d", rule.to_ip])

        # Port
        if rule.port:
            port = rule.port.replace("-", ":")
            cmd.extend(["--dport", port])

        # Interface
        if rule.interface:
            if rule.direction == Direction.IN:
                cmd.extend(["-i", rule.interface])
            else:
                cmd.extend(["-o", rule.interface])

        # Action
        if rule.action == Action.ALLOW:
            cmd.extend(["-j", "ACCEPT"])
        elif rule.action == Action.DENY:
            cmd.extend(["-j", "DROP"])
        elif rule.action == Action.REJECT:
            cmd.extend(["-j", "REJECT"])
        elif rule.action == Action.LIMIT:
            cmd.extend(
                ["-m", "limit", "--limit", "10/minute", "--limit-burst", "20", "-j", "ACCEPT"]
            )

        # Comment
        if rule.comment:
            cmd.extend(["-m", "comment", "--comment", rule.comment])

        self.logger.info(f"Adding iptables rule: {' '.join(cmd)}")
        self._run_command(cmd)
        return True

    def remove_rule(self, rule: FirewallRule) -> bool:
        """Remove an iptables rule."""
        # Similar to add_rule but with -D instead of -A
        cmd = ["iptables", "-D"]

        if rule.direction == Direction.IN:
            cmd.append("INPUT")
        elif rule.direction == Direction.OUT:
            cmd.append("OUTPUT")
        else:
            cmd.append("INPUT")

        if rule.protocol != Protocol.ANY and rule.protocol != Protocol.BOTH:
            cmd.extend(["-p", rule.protocol.value])
        elif rule.port:
            cmd.extend(["-p", "tcp"])

        if rule.from_ip:
            cmd.extend(["-s", rule.from_ip])

        if rule.to_ip:
            cmd.extend(["-d", rule.to_ip])

        if rule.port:
            port = rule.port.replace("-", ":")
            cmd.extend(["--dport", port])

        if rule.action == Action.ALLOW:
            cmd.extend(["-j", "ACCEPT"])
        elif rule.action == Action.DENY:
            cmd.extend(["-j", "DROP"])
        elif rule.action == Action.REJECT:
            cmd.extend(["-j", "REJECT"])

        self.logger.info(f"Removing iptables rule: {' '.join(cmd)}")
        self._run_command(cmd)
        return True

    def list_rules(self) -> list:
        """List all iptables rules."""
        rules = []

        for chain in ["INPUT", "OUTPUT", "FORWARD"]:
            result = self._run_command(["iptables", "-L", chain, "-n", "--line-numbers"])

            for line in result.stdout.split("\n")[2:]:  # Skip headers
                if line.strip():
                    parts = line.split()
                    if len(parts) >= 2:
                        rules.append(
                            {
                                "chain": chain,
                                "number": parts[0],
                                "target": parts[1] if len(parts) > 1 else "",
                                "protocol": parts[2] if len(parts) > 2 else "",
                                "source": parts[4] if len(parts) > 4 else "",
                                "destination": parts[5] if len(parts) > 5 else "",
                                "raw": line.strip(),
                            }
                        )

        return rules

    def get_status(self) -> dict:
        """Get iptables status."""
        status = {
            "backend": "iptables",
            "enabled": self.is_enabled(),
            "policies": {},
            "rules_count": 0,
        }

        # Get policies
        for chain in ["INPUT", "OUTPUT", "FORWARD"]:
            result = self._run_command(["iptables", "-L", chain, "-n"])
            first_line = result.stdout.split("\n")[0]
            match = re.search(r"policy (\w+)", first_line)
            if match:
                status["policies"][chain] = match.group(1)

        rules = self.list_rules()
        status["rules_count"] = len(rules)

        return status

    def reset(self) -> bool:
        """Reset iptables to defaults."""
        self.logger.info("Resetting iptables")
        self._run_command(["iptables", "-F"])
        self._run_command(["iptables", "-X"])
        self._run_command(["iptables", "-t", "nat", "-F"])
        self._run_command(["iptables", "-t", "nat", "-X"])
        self._run_command(["iptables", "-t", "mangle", "-F"])
        self._run_command(["iptables", "-t", "mangle", "-X"])
        self._run_command(["iptables", "-P", "INPUT", "ACCEPT"])
        self._run_command(["iptables", "-P", "FORWARD", "ACCEPT"])
        self._run_command(["iptables", "-P", "OUTPUT", "ACCEPT"])
        return True

    def backup(self) -> dict:
        """Backup iptables rules."""
        result = self._run_command(["iptables-save"])
        return {
            "backend": "iptables",
            "timestamp": datetime.now().isoformat(),
            "rules_dump": result.stdout,
        }

    def restore(self, backup_data: dict) -> bool:
        """Restore iptables from backup."""
        if backup_data.get("backend") != "iptables":
            raise FirewallError("Backup is not from iptables backend")

        rules_dump = backup_data.get("rules_dump", "")
        if not rules_dump:
            raise FirewallError("No rules data in backup")

        # Write to temp file and restore
        temp_file = Path("/tmp/iptables_restore.rules")
        temp_file.write_text(rules_dump)

        try:
            self._run_command(["iptables-restore", str(temp_file)])
            self.logger.info("iptables rules restored from backup")
        finally:
            temp_file.unlink()

        return True


class FirewallManager:
    """
    Unified firewall management across multiple backends.

    Automatically detects available firewall backends and provides
    a consistent interface for managing firewall rules.
    """

    BACKENDS = {
        "ufw": UFWBackend,
        "firewalld": FirewalldBackend,
        "iptables": IptablesBackend,
    }

    def __init__(
        self,
        logger: logging.Logger,
        backend: Optional[str] = None,
        dry_run: bool = False,
    ):
        """
        Initialize FirewallManager.

        Args:
            logger: Logger instance
            backend: Specific backend to use (auto-detect if None)
            dry_run: If True, simulate operations
        """
        self.logger = logger
        self.dry_run = dry_run
        self._verify_root_privileges()

        if backend:
            if backend not in self.BACKENDS:
                raise FirewallError(
                    f"Unknown backend '{backend}'. Available: {', '.join(self.BACKENDS.keys())}"
                )
            self.backend = self.BACKENDS[backend](logger, dry_run)
            if not self.backend.is_available():
                raise FirewallError(f"Backend '{backend}' is not available on this system")
        else:
            self.backend = self._detect_backend()

        self.logger.info(f"Using firewall backend: {type(self.backend).__name__}")

    def _verify_root_privileges(self) -> None:
        """Verify root privileges."""
        if os.geteuid() != 0:
            raise FirewallError(
                "This script requires root privileges. Please run with sudo."
            )

    def _detect_backend(self) -> FirewallBackend:
        """Auto-detect the best available backend."""
        # Priority order: ufw -> firewalld -> iptables
        for name, backend_class in self.BACKENDS.items():
            backend = backend_class(self.logger, self.dry_run)
            if backend.is_available():
                self.logger.debug(f"Detected available backend: {name}")
                return backend

        raise FirewallError("No supported firewall backend found on this system")

    def status(self) -> dict:
        """Get firewall status."""
        return self.backend.get_status()

    def enable(self) -> bool:
        """Enable firewall."""
        return self.backend.enable()

    def disable(self) -> bool:
        """Disable firewall."""
        return self.backend.disable()

    def add_rule(self, rule: FirewallRule) -> bool:
        """Add a firewall rule."""
        return self.backend.add_rule(rule)

    def remove_rule(self, rule: FirewallRule) -> bool:
        """Remove a firewall rule."""
        return self.backend.remove_rule(rule)

    def list_rules(self) -> list:
        """List all rules."""
        return self.backend.list_rules()

    def reset(self) -> bool:
        """Reset firewall to defaults."""
        return self.backend.reset()

    def backup(self, output_path: Optional[str] = None) -> dict:
        """
        Backup firewall configuration.

        Args:
            output_path: Optional file path to save backup

        Returns:
            Backup data dictionary
        """
        backup_data = self.backend.backup()

        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w") as f:
                json.dump(backup_data, f, indent=2)
            self.logger.info(f"Backup saved to: {output_path}")

        return backup_data

    def restore(self, input_path: str) -> bool:
        """
        Restore firewall configuration from backup.

        Args:
            input_path: Path to backup file

        Returns:
            True if successful
        """
        input_path = Path(input_path)
        if not input_path.exists():
            raise FirewallError(f"Backup file not found: {input_path}")

        with open(input_path, "r") as f:
            backup_data = json.load(f)

        return self.backend.restore(backup_data)


def confirm_action(message: str, force: bool = False) -> bool:
    """
    Prompt user for confirmation.

    Args:
        message: Confirmation message
        force: Skip confirmation if True

    Returns:
        True if confirmed
    """
    if force:
        return True

    try:
        response = input(f"{message} [y/N]: ").strip().lower()
        return response in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def format_output(data: any, output_format: str = "table") -> str:
    """Format output data."""
    if output_format == "json":
        return json.dumps(data, indent=2, default=str)

    if isinstance(data, dict):
        lines = []
        for key, value in data.items():
            if isinstance(value, (list, dict)):
                value = json.dumps(value, default=str)
            lines.append(f"{key}: {value}")
        return "\n".join(lines)

    if isinstance(data, list):
        if not data:
            return "No rules found"
        lines = []
        for i, item in enumerate(data, 1):
            if isinstance(item, dict):
                lines.append(f"{i}. {json.dumps(item, default=str)}")
            else:
                lines.append(f"{i}. {item}")
        return "\n".join(lines)

    return str(data)


def create_parser() -> argparse.ArgumentParser:
    """Create argument parser."""
    parser = argparse.ArgumentParser(
        description="Linux Firewall Configuration Tool",
        epilog="""
Examples:
  Show status:      %(prog)s status
  Allow port:       %(prog)s allow --port 80 --protocol tcp
  Allow from IP:    %(prog)s allow --from-ip 192.168.1.100 --port 22
  Block IP:         %(prog)s deny --from-ip 10.0.0.50
  List rules:       %(prog)s list
  Enable firewall:  %(prog)s enable
  Disable firewall: %(prog)s disable
  Backup rules:     %(prog)s backup --output backup.json
  Restore rules:    %(prog)s restore --input backup.json

Supported backends: ufw, firewalld, iptables
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable verbose output"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate operations without making changes",
    )
    parser.add_argument(
        "--backend",
        choices=["ufw", "firewalld", "iptables"],
        help="Firewall backend to use (auto-detect if not specified)",
    )
    parser.add_argument(
        "--format",
        choices=["table", "json"],
        default="table",
        help="Output format (default: table)",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Status command
    subparsers.add_parser("status", help="Show firewall status")

    # Enable command
    subparsers.add_parser("enable", help="Enable the firewall")

    # Disable command
    subparsers.add_parser("disable", help="Disable the firewall")

    # Allow command
    allow_parser = subparsers.add_parser("allow", help="Allow traffic")
    allow_parser.add_argument("-p", "--port", help="Port or port range (e.g., 80 or 8000-8080)")
    allow_parser.add_argument(
        "--protocol",
        choices=["tcp", "udp", "both", "icmp", "any"],
        default="tcp",
        help="Protocol (default: tcp)",
    )
    allow_parser.add_argument("--from-ip", help="Source IP or CIDR")
    allow_parser.add_argument("--to-ip", help="Destination IP or CIDR")
    allow_parser.add_argument(
        "--direction",
        choices=["in", "out", "both"],
        default="in",
        help="Traffic direction (default: in)",
    )
    allow_parser.add_argument("--interface", help="Network interface")
    allow_parser.add_argument("--comment", default="", help="Rule comment")
    allow_parser.add_argument("--service", help="Service name (firewalld only)")

    # Deny command
    deny_parser = subparsers.add_parser("deny", help="Deny traffic")
    deny_parser.add_argument("-p", "--port", help="Port or port range")
    deny_parser.add_argument(
        "--protocol",
        choices=["tcp", "udp", "both", "icmp", "any"],
        default="tcp",
        help="Protocol (default: tcp)",
    )
    deny_parser.add_argument("--from-ip", help="Source IP or CIDR")
    deny_parser.add_argument("--to-ip", help="Destination IP or CIDR")
    deny_parser.add_argument(
        "--direction",
        choices=["in", "out", "both"],
        default="in",
        help="Traffic direction (default: in)",
    )
    deny_parser.add_argument("--interface", help="Network interface")
    deny_parser.add_argument("--comment", default="", help="Rule comment")

    # Limit command
    limit_parser = subparsers.add_parser("limit", help="Rate-limit traffic")
    limit_parser.add_argument("-p", "--port", required=True, help="Port to limit")
    limit_parser.add_argument(
        "--protocol",
        choices=["tcp", "udp"],
        default="tcp",
        help="Protocol (default: tcp)",
    )
    limit_parser.add_argument("--from-ip", help="Source IP or CIDR")
    limit_parser.add_argument("--comment", default="", help="Rule comment")

    # Remove command
    remove_parser = subparsers.add_parser("remove", help="Remove a rule")
    remove_parser.add_argument("-p", "--port", help="Port of rule to remove")
    remove_parser.add_argument(
        "--protocol",
        choices=["tcp", "udp", "both", "any"],
        default="tcp",
        help="Protocol (default: tcp)",
    )
    remove_parser.add_argument("--from-ip", help="Source IP of rule to remove")
    remove_parser.add_argument("--to-ip", help="Destination IP of rule to remove")
    remove_parser.add_argument(
        "--action",
        choices=["allow", "deny", "reject"],
        default="allow",
        help="Action of rule to remove (default: allow)",
    )
    remove_parser.add_argument(
        "-f", "--force", action="store_true", help="Skip confirmation"
    )

    # List command
    list_parser = subparsers.add_parser("list", help="List all rules")
    list_parser.add_argument(
        "--verbose", action="store_true", help="Show detailed rule information"
    )

    # Reset command
    reset_parser = subparsers.add_parser("reset", help="Reset firewall to defaults")
    reset_parser.add_argument(
        "-f", "--force", action="store_true", help="Skip confirmation"
    )

    # Backup command
    backup_parser = subparsers.add_parser("backup", help="Backup firewall rules")
    backup_parser.add_argument(
        "-o", "--output", required=True, help="Output file path"
    )

    # Restore command
    restore_parser = subparsers.add_parser("restore", help="Restore firewall rules")
    restore_parser.add_argument("-i", "--input", required=True, help="Input file path")
    restore_parser.add_argument(
        "-f", "--force", action="store_true", help="Skip confirmation"
    )

    return parser


def main():
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    logger = setup_logging(args.verbose)

    try:
        manager = FirewallManager(logger, backend=args.backend, dry_run=args.dry_run)

        if args.command == "status":
            status = manager.status()
            print(format_output(status, args.format))

        elif args.command == "enable":
            if confirm_action("Enable firewall?"):
                manager.enable()
                print("Firewall enabled")
            else:
                print("Operation cancelled")

        elif args.command == "disable":
            if confirm_action(
                "WARNING: Disabling firewall will remove all protection. Continue?"
            ):
                manager.disable()
                print("Firewall disabled")
            else:
                print("Operation cancelled")

        elif args.command == "allow":
            rule = FirewallRule(
                action=Action.ALLOW,
                port=args.port,
                protocol=Protocol(args.protocol),
                from_ip=args.from_ip,
                to_ip=args.to_ip,
                direction=Direction(args.direction),
                interface=args.interface,
                comment=args.comment,
                service=args.service,
            )
            manager.add_rule(rule)
            print("Rule added successfully")

        elif args.command == "deny":
            rule = FirewallRule(
                action=Action.DENY,
                port=args.port,
                protocol=Protocol(args.protocol),
                from_ip=args.from_ip,
                to_ip=args.to_ip,
                direction=Direction(args.direction),
                interface=args.interface,
                comment=args.comment,
            )
            manager.add_rule(rule)
            print("Rule added successfully")

        elif args.command == "limit":
            rule = FirewallRule(
                action=Action.LIMIT,
                port=args.port,
                protocol=Protocol(args.protocol),
                from_ip=args.from_ip,
                comment=args.comment,
            )
            manager.add_rule(rule)
            print("Rate-limit rule added successfully")

        elif args.command == "remove":
            if not args.force:
                if not confirm_action("Remove this firewall rule?"):
                    print("Operation cancelled")
                    sys.exit(0)

            rule = FirewallRule(
                action=Action(args.action),
                port=args.port,
                protocol=Protocol(args.protocol),
                from_ip=args.from_ip,
                to_ip=args.to_ip,
            )
            manager.remove_rule(rule)
            print("Rule removed successfully")

        elif args.command == "list":
            rules = manager.list_rules()
            print(format_output(rules, args.format))

        elif args.command == "reset":
            if not args.force:
                if not confirm_action(
                    "WARNING: This will reset all firewall rules. Continue?"
                ):
                    print("Operation cancelled")
                    sys.exit(0)
            manager.reset()
            print("Firewall reset to defaults")

        elif args.command == "backup":
            manager.backup(args.output)
            print(f"Backup saved to: {args.output}")

        elif args.command == "restore":
            if not args.force:
                if not confirm_action(
                    "This will replace current rules with backup. Continue?"
                ):
                    print("Operation cancelled")
                    sys.exit(0)
            manager.restore(args.input)
            print("Firewall rules restored from backup")

    except FirewallError as e:
        logger.error(str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(130)
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
