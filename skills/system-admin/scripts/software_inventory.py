#!/usr/bin/env python3
"""
software_inventory.py - Comprehensive software inventory management system.

This script provides a complete solution for maintaining, tracking, and reporting
on installed software across Linux systems. It supports multiple package managers,
exports inventory in various formats, and enables software auditing and compliance.

Features:
    - Multi-package-manager inventory (apt/dpkg, rpm/yum/dnf, snap, flatpak, pip)
    - Export/import in JSON, CSV, and YAML formats
    - Version tracking and change detection
    - Software audit and compliance reporting
    - Diff comparison between inventories
    - Package categorization and tagging
    - Security advisory integration (optional)
    - Scheduled inventory snapshots

Security Considerations:
    - Read-only operations by default (no root required for inventory)
    - Secure file permissions on inventory exports
    - No sensitive data in default output
    - Audit trail for inventory changes

Example Usage:
    # Generate full software inventory
    python3 software_inventory.py collect --output inventory.json

    # Export inventory as CSV
    python3 software_inventory.py collect --format csv --output inventory.csv

    # Compare two inventories
    python3 software_inventory.py diff inventory_old.json inventory_new.json

    # Show only packages from specific manager
    python3 software_inventory.py collect --manager apt

    # Generate compliance report
    python3 software_inventory.py report --baseline approved_packages.json

    # List installed packages interactively
    python3 software_inventory.py list --filter "nginx*"

    # Import inventory for tracking
    python3 software_inventory.py import inventory.json --database /var/lib/inventory.db

Author: System Administration Toolkit
License: MIT
"""

import argparse
import csv
import hashlib
import io
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Set, Tuple

# Configure logging
LOG_DIR = Path("/var/log/sysadmin-toolkit")
LOG_FILE = LOG_DIR / "software_inventory.log"


class LogLevel(Enum):
    """Logging level enumeration."""
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR


def setup_logging(log_level: LogLevel = LogLevel.INFO, log_file: Optional[Path] = None) -> logging.Logger:
    """
    Configure logging with console and optional file handlers.

    Args:
        log_level: Minimum log level to capture
        log_file: Path to log file (creates directory if needed)

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("software_inventory")
    logger.setLevel(log_level.value)
    logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level.value)
    console_format = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler (if writable)
    if log_file:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.DEBUG)
            file_format = logging.Formatter('%(asctime)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s')
            file_handler.setFormatter(file_format)
            logger.addHandler(file_handler)
        except PermissionError:
            pass

    return logger


logger = setup_logging()


class InventoryError(Exception):
    """Base exception for inventory operations."""
    pass


class ExportError(Exception):
    """Raised when export operations fail."""
    pass


class ImportError(Exception):
    """Raised when import operations fail."""
    pass


class OutputFormat(Enum):
    """Supported output formats."""
    JSON = "json"
    CSV = "csv"
    YAML = "yaml"
    TABLE = "table"


@dataclass
class Package:
    """
    Represents an installed software package.

    Attributes:
        name: Package name
        version: Installed version
        manager: Package manager that installed it
        architecture: Package architecture (amd64, i386, etc.)
        size: Installed size in bytes (if available)
        description: Package description
        install_date: When the package was installed (if available)
        source: Repository or source of the package
        dependencies: List of package dependencies
        category: Package category or section
        license: Package license (if available)
        homepage: Project homepage URL
        maintainer: Package maintainer
        checksum: Package file checksum (if available)
    """
    name: str
    version: str
    manager: str
    architecture: str = ""
    size: int = 0
    description: str = ""
    install_date: Optional[str] = None
    source: str = ""
    dependencies: List[str] = field(default_factory=list)
    category: str = ""
    license: str = ""
    homepage: str = ""
    maintainer: str = ""
    checksum: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert package to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Package':
        """Create Package from dictionary."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class Inventory:
    """
    Represents a software inventory snapshot.

    Attributes:
        hostname: System hostname
        timestamp: When the inventory was collected
        os_info: Operating system information
        packages: List of installed packages
        metadata: Additional metadata about the collection
    """
    hostname: str
    timestamp: str
    os_info: Dict[str, str]
    packages: List[Package]
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert inventory to dictionary."""
        return {
            "hostname": self.hostname,
            "timestamp": self.timestamp,
            "os_info": self.os_info,
            "packages": [p.to_dict() for p in self.packages],
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Inventory':
        """Create Inventory from dictionary."""
        packages = [Package.from_dict(p) for p in data.get("packages", [])]
        return cls(
            hostname=data.get("hostname", "unknown"),
            timestamp=data.get("timestamp", ""),
            os_info=data.get("os_info", {}),
            packages=packages,
            metadata=data.get("metadata", {})
        )

    def filter_by_manager(self, manager: str) -> 'Inventory':
        """Return new inventory filtered by package manager."""
        filtered = [p for p in self.packages if p.manager == manager]
        return Inventory(
            hostname=self.hostname,
            timestamp=self.timestamp,
            os_info=self.os_info,
            packages=filtered,
            metadata=self.metadata
        )

    def filter_by_pattern(self, pattern: str) -> 'Inventory':
        """Return new inventory filtered by name pattern (supports wildcards)."""
        regex = pattern.replace("*", ".*").replace("?", ".")
        compiled = re.compile(f"^{regex}$", re.IGNORECASE)
        filtered = [p for p in self.packages if compiled.match(p.name)]
        return Inventory(
            hostname=self.hostname,
            timestamp=self.timestamp,
            os_info=self.os_info,
            packages=filtered,
            metadata=self.metadata
        )


class PackageCollector(ABC):
    """Abstract base class for package collectors."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the collector name."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this collector is available on the system."""
        pass

    @abstractmethod
    def collect(self) -> Generator[Package, None, None]:
        """Yield installed packages."""
        pass

    def _run_command(
        self,
        cmd: List[str],
        check: bool = False,
        timeout: int = 120
    ) -> Optional[subprocess.CompletedProcess]:
        """Execute a command safely."""
        try:
            result = subprocess.run(
                cmd,
                check=check,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as e:
            logger.debug(f"Command failed: {cmd}: {e}")
            return None


class DpkgCollector(PackageCollector):
    """Collector for Debian/Ubuntu dpkg packages."""

    @property
    def name(self) -> str:
        return "dpkg"

    def is_available(self) -> bool:
        return shutil.which("dpkg-query") is not None

    def collect(self) -> Generator[Package, None, None]:
        # Get basic package info
        cmd = [
            "dpkg-query", "-W",
            "-f=${Package}\t${Version}\t${Architecture}\t${Installed-Size}\t${Section}\t${Status}\n"
        ]
        result = self._run_command(cmd)
        if not result or result.returncode != 0:
            return

        for line in result.stdout.strip().split('\n'):
            if not line:
                continue
            parts = line.split('\t')
            if len(parts) < 6:
                continue

            name, version, arch, size_str, section, status = parts[:6]

            # Only include installed packages
            if "installed" not in status.lower():
                continue

            try:
                size = int(size_str) * 1024  # Convert KB to bytes
            except ValueError:
                size = 0

            # Get additional info for this package
            desc_result = self._run_command(["dpkg-query", "-W", "-f=${Description}", name])
            description = desc_result.stdout.split('\n')[0] if desc_result else ""

            # Get install date from dpkg log
            install_date = self._get_install_date(name)

            yield Package(
                name=name,
                version=version,
                manager="apt",
                architecture=arch,
                size=size,
                description=description[:200],  # Truncate long descriptions
                install_date=install_date,
                category=section,
            )

    def _get_install_date(self, package: str) -> Optional[str]:
        """Try to get install date from dpkg log."""
        log_path = Path("/var/log/dpkg.log")
        if not log_path.exists():
            return None

        try:
            result = self._run_command(["grep", f" install {package}:", str(log_path)])
            if result and result.stdout:
                # Parse first matching line for date
                line = result.stdout.split('\n')[0]
                date_match = re.match(r'(\d{4}-\d{2}-\d{2})', line)
                if date_match:
                    return date_match.group(1)
        except Exception:
            pass
        return None


class RpmCollector(PackageCollector):
    """Collector for RPM-based packages (RHEL, CentOS, Fedora)."""

    @property
    def name(self) -> str:
        return "rpm"

    def is_available(self) -> bool:
        return shutil.which("rpm") is not None

    def collect(self) -> Generator[Package, None, None]:
        format_str = "%{NAME}\\t%{VERSION}-%{RELEASE}\\t%{ARCH}\\t%{SIZE}\\t%{GROUP}\\t%{INSTALLTIME}\\t%{SUMMARY}\\n"
        cmd = ["rpm", "-qa", "--qf", format_str]
        result = self._run_command(cmd)
        if not result or result.returncode != 0:
            return

        for line in result.stdout.strip().split('\n'):
            if not line:
                continue
            parts = line.split('\t')
            if len(parts) < 7:
                continue

            name, version, arch, size_str, group, install_time_str, summary = parts[:7]

            try:
                size = int(size_str)
            except ValueError:
                size = 0

            try:
                install_time = int(install_time_str)
                install_date = datetime.fromtimestamp(install_time).strftime('%Y-%m-%d')
            except (ValueError, OSError):
                install_date = None

            yield Package(
                name=name,
                version=version,
                manager="rpm",
                architecture=arch,
                size=size,
                description=summary,
                install_date=install_date,
                category=group,
            )


class SnapCollector(PackageCollector):
    """Collector for Snap packages."""

    @property
    def name(self) -> str:
        return "snap"

    def is_available(self) -> bool:
        return shutil.which("snap") is not None

    def collect(self) -> Generator[Package, None, None]:
        result = self._run_command(["snap", "list"])
        if not result or result.returncode != 0:
            return

        lines = result.stdout.strip().split('\n')
        if len(lines) < 2:
            return

        # Skip header
        for line in lines[1:]:
            parts = line.split()
            if len(parts) < 4:
                continue

            name = parts[0]
            version = parts[1]

            # Get more info about the snap
            info_result = self._run_command(["snap", "info", name])
            description = ""
            publisher = ""

            if info_result and info_result.returncode == 0:
                for info_line in info_result.stdout.split('\n'):
                    if info_line.startswith("summary:"):
                        description = info_line.split(":", 1)[1].strip()
                    elif info_line.startswith("publisher:"):
                        publisher = info_line.split(":", 1)[1].strip()

            yield Package(
                name=name,
                version=version,
                manager="snap",
                description=description,
                maintainer=publisher,
            )


class FlatpakCollector(PackageCollector):
    """Collector for Flatpak packages."""

    @property
    def name(self) -> str:
        return "flatpak"

    def is_available(self) -> bool:
        return shutil.which("flatpak") is not None

    def collect(self) -> Generator[Package, None, None]:
        result = self._run_command(["flatpak", "list", "--columns=application,version,origin,arch,size"])
        if not result or result.returncode != 0:
            return

        for line in result.stdout.strip().split('\n'):
            if not line:
                continue
            parts = line.split('\t')
            if len(parts) < 3:
                parts = line.split()

            if len(parts) < 2:
                continue

            name = parts[0]
            version = parts[1] if len(parts) > 1 else ""
            origin = parts[2] if len(parts) > 2 else ""
            arch = parts[3] if len(parts) > 3 else ""

            try:
                size = self._parse_size(parts[4]) if len(parts) > 4 else 0
            except (ValueError, IndexError):
                size = 0

            yield Package(
                name=name,
                version=version,
                manager="flatpak",
                architecture=arch,
                size=size,
                source=origin,
            )

    def _parse_size(self, size_str: str) -> int:
        """Parse human-readable size to bytes."""
        size_str = size_str.strip().upper()
        multipliers = {'K': 1024, 'M': 1024**2, 'G': 1024**3, 'KB': 1024, 'MB': 1024**2, 'GB': 1024**3}

        for suffix, mult in multipliers.items():
            if size_str.endswith(suffix):
                return int(float(size_str[:-len(suffix)]) * mult)

        return int(float(size_str))


class PipCollector(PackageCollector):
    """Collector for Python pip packages."""

    @property
    def name(self) -> str:
        return "pip"

    def is_available(self) -> bool:
        return shutil.which("pip3") is not None or shutil.which("pip") is not None

    def collect(self) -> Generator[Package, None, None]:
        pip_cmd = "pip3" if shutil.which("pip3") else "pip"
        result = self._run_command([pip_cmd, "list", "--format=json"])

        if not result or result.returncode != 0:
            return

        try:
            packages = json.loads(result.stdout)
        except json.JSONDecodeError:
            return

        for pkg in packages:
            yield Package(
                name=pkg.get("name", ""),
                version=pkg.get("version", ""),
                manager="pip",
            )


class CollectorFactory:
    """Factory for managing package collectors."""

    _collectors: List[PackageCollector] = []

    @classmethod
    def register(cls, collector: PackageCollector) -> None:
        """Register a collector."""
        cls._collectors.append(collector)

    @classmethod
    def get_available(cls) -> List[PackageCollector]:
        """Get all available collectors."""
        return [c for c in cls._collectors if c.is_available()]

    @classmethod
    def get_by_name(cls, name: str) -> Optional[PackageCollector]:
        """Get collector by name."""
        for c in cls._collectors:
            if c.name == name and c.is_available():
                return c
        return None

    @classmethod
    def initialize(cls) -> None:
        """Initialize all collectors."""
        cls._collectors.clear()
        cls.register(DpkgCollector())
        cls.register(RpmCollector())
        cls.register(SnapCollector())
        cls.register(FlatpakCollector())
        cls.register(PipCollector())


def get_os_info() -> Dict[str, str]:
    """Collect operating system information."""
    os_info = {
        "platform": "unknown",
        "distribution": "unknown",
        "version": "unknown",
        "kernel": "unknown",
        "architecture": "unknown"
    }

    # Get uname info
    try:
        uname = os.uname()
        os_info["kernel"] = uname.release
        os_info["platform"] = uname.sysname
        os_info["architecture"] = uname.machine
    except Exception:
        pass

    # Try os-release
    os_release_path = Path("/etc/os-release")
    if os_release_path.exists():
        try:
            with open(os_release_path) as f:
                for line in f:
                    if line.startswith("NAME="):
                        os_info["distribution"] = line.split("=")[1].strip().strip('"')
                    elif line.startswith("VERSION="):
                        os_info["version"] = line.split("=")[1].strip().strip('"')
        except Exception:
            pass

    return os_info


def collect_inventory(managers: Optional[List[str]] = None) -> Inventory:
    """
    Collect software inventory from specified or all available managers.

    Args:
        managers: List of specific managers to collect from, or None for all

    Returns:
        Inventory object with collected packages
    """
    CollectorFactory.initialize()

    hostname = os.uname().nodename
    timestamp = datetime.now().isoformat()
    os_info = get_os_info()

    packages: List[Package] = []
    collectors_used: List[str] = []

    if managers:
        collectors = [CollectorFactory.get_by_name(m) for m in managers]
        collectors = [c for c in collectors if c is not None]
    else:
        collectors = CollectorFactory.get_available()

    for collector in collectors:
        logger.info(f"Collecting packages from {collector.name}...")
        count = 0
        try:
            for package in collector.collect():
                packages.append(package)
                count += 1
            collectors_used.append(collector.name)
            logger.info(f"  Collected {count} packages from {collector.name}")
        except Exception as e:
            logger.warning(f"Error collecting from {collector.name}: {e}")

    inventory = Inventory(
        hostname=hostname,
        timestamp=timestamp,
        os_info=os_info,
        packages=packages,
        metadata={
            "collectors_used": collectors_used,
            "total_packages": len(packages),
            "collection_time": datetime.now().isoformat()
        }
    )

    logger.info(f"Total packages collected: {len(packages)}")
    return inventory


def export_json(inventory: Inventory, output: Path) -> None:
    """Export inventory to JSON format."""
    data = inventory.to_dict()
    with open(output, 'w') as f:
        json.dump(data, f, indent=2, default=str)
    logger.info(f"Exported {len(inventory.packages)} packages to {output}")


def export_csv(inventory: Inventory, output: Path) -> None:
    """Export inventory to CSV format."""
    if not inventory.packages:
        logger.warning("No packages to export")
        return

    fieldnames = ['name', 'version', 'manager', 'architecture', 'size',
                  'description', 'install_date', 'category']

    with open(output, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        for pkg in inventory.packages:
            writer.writerow(pkg.to_dict())

    logger.info(f"Exported {len(inventory.packages)} packages to {output}")


def export_yaml(inventory: Inventory, output: Path) -> None:
    """Export inventory to YAML format."""
    try:
        import yaml
    except ImportError:
        raise ExportError("PyYAML required for YAML export: pip install pyyaml")

    data = inventory.to_dict()
    with open(output, 'w') as f:
        yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)

    logger.info(f"Exported {len(inventory.packages)} packages to {output}")


def export_table(inventory: Inventory, limit: int = 50) -> str:
    """Format inventory as ASCII table."""
    output = io.StringIO()

    # Header
    output.write(f"\nSoftware Inventory - {inventory.hostname}\n")
    output.write(f"Collected: {inventory.timestamp}\n")
    output.write(f"OS: {inventory.os_info.get('distribution', 'Unknown')} {inventory.os_info.get('version', '')}\n")
    output.write("=" * 100 + "\n\n")

    # Package table
    header = f"{'Package':<40} {'Version':<25} {'Manager':<10} {'Size':>12}"
    output.write(header + "\n")
    output.write("-" * 100 + "\n")

    for i, pkg in enumerate(inventory.packages):
        if limit and i >= limit:
            output.write(f"\n... and {len(inventory.packages) - limit} more packages\n")
            break

        size_str = format_size(pkg.size) if pkg.size else ""
        name = pkg.name[:38] + ".." if len(pkg.name) > 40 else pkg.name
        version = pkg.version[:23] + ".." if len(pkg.version) > 25 else pkg.version

        output.write(f"{name:<40} {version:<25} {pkg.manager:<10} {size_str:>12}\n")

    output.write("\n" + "=" * 100 + "\n")
    output.write(f"Total packages: {len(inventory.packages)}\n")

    return output.getvalue()


def format_size(size_bytes: int) -> str:
    """Format byte size in human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def import_inventory(path: Path) -> Inventory:
    """
    Import inventory from a file.

    Args:
        path: Path to inventory file (JSON, YAML, or CSV)

    Returns:
        Inventory object
    """
    if not path.exists():
        raise ImportError(f"File not found: {path}")

    suffix = path.suffix.lower()

    try:
        with open(path, 'r') as f:
            content = f.read()

        if suffix == '.json':
            data = json.loads(content)
            return Inventory.from_dict(data)

        elif suffix in ['.yaml', '.yml']:
            try:
                import yaml
                data = yaml.safe_load(content)
                return Inventory.from_dict(data)
            except ImportError:
                raise ImportError("PyYAML required for YAML import")

        elif suffix == '.csv':
            packages = []
            reader = csv.DictReader(io.StringIO(content))
            for row in reader:
                # Convert size to int
                if 'size' in row and row['size']:
                    try:
                        row['size'] = int(row['size'])
                    except ValueError:
                        row['size'] = 0
                packages.append(Package.from_dict(row))

            return Inventory(
                hostname="imported",
                timestamp=datetime.now().isoformat(),
                os_info={},
                packages=packages,
                metadata={"source": str(path)}
            )

        else:
            # Try JSON first, then YAML
            try:
                data = json.loads(content)
                return Inventory.from_dict(data)
            except json.JSONDecodeError:
                try:
                    import yaml
                    data = yaml.safe_load(content)
                    return Inventory.from_dict(data)
                except ImportError:
                    raise ImportError("Could not determine file format")

    except Exception as e:
        raise ImportError(f"Failed to import inventory: {e}")


def diff_inventories(old: Inventory, new: Inventory) -> Dict[str, List[Dict[str, Any]]]:
    """
    Compare two inventories and return differences.

    Args:
        old: Previous inventory
        new: Current inventory

    Returns:
        Dictionary with 'added', 'removed', and 'changed' package lists
    """
    old_pkgs = {(p.name, p.manager): p for p in old.packages}
    new_pkgs = {(p.name, p.manager): p for p in new.packages}

    old_keys = set(old_pkgs.keys())
    new_keys = set(new_pkgs.keys())

    added = [new_pkgs[k].to_dict() for k in new_keys - old_keys]
    removed = [old_pkgs[k].to_dict() for k in old_keys - new_keys]

    changed = []
    for key in old_keys & new_keys:
        old_pkg = old_pkgs[key]
        new_pkg = new_pkgs[key]
        if old_pkg.version != new_pkg.version:
            changed.append({
                "name": new_pkg.name,
                "manager": new_pkg.manager,
                "old_version": old_pkg.version,
                "new_version": new_pkg.version
            })

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "summary": {
            "added_count": len(added),
            "removed_count": len(removed),
            "changed_count": len(changed),
            "old_total": len(old.packages),
            "new_total": len(new.packages)
        }
    }


def generate_report(
    inventory: Inventory,
    baseline: Optional[Inventory] = None
) -> str:
    """
    Generate a compliance/audit report.

    Args:
        inventory: Current inventory
        baseline: Optional baseline inventory for comparison

    Returns:
        Formatted report string
    """
    report = io.StringIO()

    report.write("\n" + "=" * 80 + "\n")
    report.write("SOFTWARE INVENTORY REPORT\n")
    report.write("=" * 80 + "\n\n")

    # System info
    report.write(f"Hostname: {inventory.hostname}\n")
    report.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    report.write(f"OS: {inventory.os_info.get('distribution', 'Unknown')}")
    report.write(f" {inventory.os_info.get('version', '')}\n")
    report.write(f"Kernel: {inventory.os_info.get('kernel', 'Unknown')}\n\n")

    # Package summary by manager
    report.write("PACKAGE SUMMARY BY MANAGER\n")
    report.write("-" * 40 + "\n")

    manager_counts: Dict[str, int] = {}
    for pkg in inventory.packages:
        manager_counts[pkg.manager] = manager_counts.get(pkg.manager, 0) + 1

    for manager, count in sorted(manager_counts.items()):
        report.write(f"  {manager:<15} {count:>6} packages\n")

    report.write(f"\n  {'TOTAL':<15} {len(inventory.packages):>6} packages\n\n")

    # Size summary
    total_size = sum(p.size for p in inventory.packages)
    report.write(f"Total installed size: {format_size(total_size)}\n\n")

    # Baseline comparison
    if baseline:
        report.write("BASELINE COMPARISON\n")
        report.write("-" * 40 + "\n")

        diff = diff_inventories(baseline, inventory)

        if diff["added"]:
            report.write(f"\nNEW PACKAGES ({len(diff['added'])}):\n")
            for pkg in diff["added"][:10]:
                report.write(f"  + {pkg['name']} ({pkg['version']})\n")
            if len(diff["added"]) > 10:
                report.write(f"  ... and {len(diff['added']) - 10} more\n")

        if diff["removed"]:
            report.write(f"\nREMOVED PACKAGES ({len(diff['removed'])}):\n")
            for pkg in diff["removed"][:10]:
                report.write(f"  - {pkg['name']} ({pkg['version']})\n")
            if len(diff["removed"]) > 10:
                report.write(f"  ... and {len(diff['removed']) - 10} more\n")

        if diff["changed"]:
            report.write(f"\nVERSION CHANGES ({len(diff['changed'])}):\n")
            for change in diff["changed"][:10]:
                report.write(f"  * {change['name']}: {change['old_version']} -> {change['new_version']}\n")
            if len(diff["changed"]) > 10:
                report.write(f"  ... and {len(diff['changed']) - 10} more\n")

        if not (diff["added"] or diff["removed"] or diff["changed"]):
            report.write("  No changes from baseline\n")

    report.write("\n" + "=" * 80 + "\n")

    return report.getvalue()


# Command handlers
def cmd_collect(args: argparse.Namespace) -> int:
    """Handle the collect subcommand."""
    managers = args.manager.split(',') if args.manager else None

    inventory = collect_inventory(managers)

    # Apply filter if specified
    if args.filter:
        inventory = inventory.filter_by_pattern(args.filter)
        logger.info(f"Filtered to {len(inventory.packages)} packages matching '{args.filter}'")

    # Output
    output_format = OutputFormat(args.format)

    if args.output:
        output_path = Path(args.output)
        if output_format == OutputFormat.JSON:
            export_json(inventory, output_path)
        elif output_format == OutputFormat.CSV:
            export_csv(inventory, output_path)
        elif output_format == OutputFormat.YAML:
            export_yaml(inventory, output_path)
        elif output_format == OutputFormat.TABLE:
            with open(output_path, 'w') as f:
                f.write(export_table(inventory, limit=None))
            logger.info(f"Exported table to {output_path}")

        # Set secure permissions
        try:
            os.chmod(output_path, 0o640)
        except OSError:
            pass
    else:
        if output_format == OutputFormat.TABLE:
            print(export_table(inventory, limit=args.limit))
        elif output_format == OutputFormat.JSON:
            print(json.dumps(inventory.to_dict(), indent=2, default=str))
        elif output_format == OutputFormat.CSV:
            writer = csv.DictWriter(
                sys.stdout,
                fieldnames=['name', 'version', 'manager', 'architecture', 'size'],
                extrasaction='ignore'
            )
            writer.writeheader()
            for pkg in inventory.packages:
                writer.writerow(pkg.to_dict())
        else:
            print(json.dumps(inventory.to_dict(), indent=2, default=str))

    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """Handle the list subcommand (alias for collect with table format)."""
    args.format = "table"
    args.output = None
    return cmd_collect(args)


def cmd_diff(args: argparse.Namespace) -> int:
    """Handle the diff subcommand."""
    try:
        old_inventory = import_inventory(Path(args.old))
        new_inventory = import_inventory(Path(args.new))
    except ImportError as e:
        logger.error(str(e))
        return 1

    diff = diff_inventories(old_inventory, new_inventory)

    if args.output:
        output_path = Path(args.output)
        if output_path.suffix == '.json':
            with open(output_path, 'w') as f:
                json.dump(diff, f, indent=2)
        else:
            with open(output_path, 'w') as f:
                json.dump(diff, f, indent=2)
        logger.info(f"Diff exported to {output_path}")
    else:
        # Print summary
        print("\nInventory Comparison")
        print("=" * 50)
        print(f"Old: {old_inventory.hostname} ({old_inventory.timestamp})")
        print(f"New: {new_inventory.hostname} ({new_inventory.timestamp})")
        print()
        print(f"Added:   {diff['summary']['added_count']:>5} packages")
        print(f"Removed: {diff['summary']['removed_count']:>5} packages")
        print(f"Changed: {diff['summary']['changed_count']:>5} packages")
        print()

        if diff["added"] and args.verbose:
            print("\nAdded packages:")
            for pkg in diff["added"][:20]:
                print(f"  + {pkg['name']} ({pkg['version']})")

        if diff["removed"] and args.verbose:
            print("\nRemoved packages:")
            for pkg in diff["removed"][:20]:
                print(f"  - {pkg['name']} ({pkg['version']})")

        if diff["changed"] and args.verbose:
            print("\nVersion changes:")
            for change in diff["changed"][:20]:
                print(f"  * {change['name']}: {change['old_version']} -> {change['new_version']}")

    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """Handle the report subcommand."""
    managers = args.manager.split(',') if args.manager else None
    inventory = collect_inventory(managers)

    baseline = None
    if args.baseline:
        try:
            baseline = import_inventory(Path(args.baseline))
        except ImportError as e:
            logger.error(f"Failed to load baseline: {e}")
            return 1

    report = generate_report(inventory, baseline)

    if args.output:
        output_path = Path(args.output)
        with open(output_path, 'w') as f:
            f.write(report)
        logger.info(f"Report saved to {output_path}")
    else:
        print(report)

    return 0


def cmd_import(args: argparse.Namespace) -> int:
    """Handle the import subcommand."""
    try:
        inventory = import_inventory(Path(args.file))
        logger.info(f"Imported {len(inventory.packages)} packages from {args.file}")

        if args.database:
            # Store in SQLite database
            db_path = Path(args.database)
            store_inventory_to_db(inventory, db_path)
            logger.info(f"Stored inventory in database: {db_path}")

        return 0
    except ImportError as e:
        logger.error(str(e))
        return 1


def store_inventory_to_db(inventory: Inventory, db_path: Path) -> None:
    """Store inventory in SQLite database for historical tracking."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create tables
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS inventories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hostname TEXT,
            timestamp TEXT,
            os_info TEXT,
            metadata TEXT
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inventory_id INTEGER,
            name TEXT,
            version TEXT,
            manager TEXT,
            architecture TEXT,
            size INTEGER,
            description TEXT,
            install_date TEXT,
            category TEXT,
            FOREIGN KEY (inventory_id) REFERENCES inventories(id)
        )
    ''')

    # Insert inventory
    cursor.execute(
        'INSERT INTO inventories (hostname, timestamp, os_info, metadata) VALUES (?, ?, ?, ?)',
        (inventory.hostname, inventory.timestamp, json.dumps(inventory.os_info), json.dumps(inventory.metadata))
    )
    inventory_id = cursor.lastrowid

    # Insert packages
    for pkg in inventory.packages:
        cursor.execute(
            '''INSERT INTO packages
               (inventory_id, name, version, manager, architecture, size, description, install_date, category)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (inventory_id, pkg.name, pkg.version, pkg.manager, pkg.architecture,
             pkg.size, pkg.description, pkg.install_date, pkg.category)
        )

    conn.commit()
    conn.close()


def main() -> int:
    """Main entry point for software_inventory script."""
    parser = argparse.ArgumentParser(
        prog='software_inventory',
        description='Comprehensive software inventory management for Linux systems',
        epilog='''
Examples:
  %(prog)s collect                           Collect and display inventory
  %(prog)s collect -o inventory.json         Export to JSON file
  %(prog)s collect --format csv -o pkg.csv   Export to CSV format
  %(prog)s collect --manager apt,snap        Only collect from specific managers
  %(prog)s collect --filter "nginx*"         Filter packages by name pattern
  %(prog)s list                              List packages in table format
  %(prog)s diff old.json new.json            Compare two inventories
  %(prog)s report --baseline approved.json   Generate compliance report
  %(prog)s import backup.json --database db  Import and store inventory
        ''',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument('-v', '--verbose', action='store_true', help='Enable verbose output')
    parser.add_argument('-q', '--quiet', action='store_true', help='Suppress non-error output')
    parser.add_argument('--log-file', type=Path, help='Path to log file')

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Collect subcommand
    collect_parser = subparsers.add_parser('collect', help='Collect software inventory')
    collect_parser.add_argument('-o', '--output', help='Output file path')
    collect_parser.add_argument(
        '-f', '--format',
        choices=['json', 'csv', 'yaml', 'table'],
        default='table',
        help='Output format (default: table)'
    )
    collect_parser.add_argument(
        '-m', '--manager',
        help='Comma-separated list of package managers (dpkg,rpm,snap,flatpak,pip)'
    )
    collect_parser.add_argument('--filter', help='Filter packages by name pattern (supports * and ?)')
    collect_parser.add_argument('--limit', type=int, default=50, help='Limit output rows (for table format)')

    # List subcommand (alias for collect with table)
    list_parser = subparsers.add_parser('list', help='List installed packages')
    list_parser.add_argument('-m', '--manager', help='Filter by package manager')
    list_parser.add_argument('--filter', help='Filter packages by name pattern')
    list_parser.add_argument('--limit', type=int, default=50, help='Limit output rows')

    # Diff subcommand
    diff_parser = subparsers.add_parser('diff', help='Compare two inventories')
    diff_parser.add_argument('old', help='Old inventory file')
    diff_parser.add_argument('new', help='New inventory file')
    diff_parser.add_argument('-o', '--output', help='Output file for diff (JSON)')
    diff_parser.add_argument('-v', '--verbose', action='store_true', help='Show detailed changes')

    # Report subcommand
    report_parser = subparsers.add_parser('report', help='Generate inventory report')
    report_parser.add_argument('-o', '--output', help='Output file for report')
    report_parser.add_argument('-b', '--baseline', help='Baseline inventory for comparison')
    report_parser.add_argument('-m', '--manager', help='Filter by package manager')

    # Import subcommand
    import_parser = subparsers.add_parser('import', help='Import inventory from file')
    import_parser.add_argument('file', help='Inventory file to import')
    import_parser.add_argument('-d', '--database', help='SQLite database path for storage')

    args = parser.parse_args()

    # Configure logging
    if args.quiet:
        log_level = LogLevel.ERROR
    elif args.verbose:
        log_level = LogLevel.DEBUG
    else:
        log_level = LogLevel.INFO

    global logger
    log_file = args.log_file if hasattr(args, 'log_file') and args.log_file else None
    logger = setup_logging(log_level, log_file)

    if not args.command:
        parser.print_help()
        return 0

    # Dispatch to command handler
    commands = {
        'collect': cmd_collect,
        'list': cmd_list,
        'diff': cmd_diff,
        'report': cmd_report,
        'import': cmd_import,
    }

    handler = commands.get(args.command)
    if handler:
        try:
            return handler(args)
        except KeyboardInterrupt:
            logger.info("Operation cancelled by user")
            return 130
        except Exception as e:
            logger.exception(f"Unexpected error: {e}")
            return 1
    else:
        parser.print_help()
        return 0


if __name__ == '__main__':
    sys.exit(main())
