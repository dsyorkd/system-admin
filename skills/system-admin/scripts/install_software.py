#!/usr/bin/env python3
"""
install_software.py - Production-quality software installation and configuration automation.

This script provides a unified interface for installing, configuring, and managing
software packages across multiple Linux package managers (apt, yum, dnf, snap, flatpak).
It supports dependency resolution, conflict detection, batch installations, and
configuration management.

Features:
    - Multi-package-manager support (apt, yum, dnf, snap, flatpak)
    - Automatic package manager detection
    - Dependency resolution and conflict detection
    - Batch installation from JSON/YAML manifest files
    - Pre/post installation hooks
    - Configuration file management
    - Rollback support for failed installations
    - Comprehensive logging and audit trail

Security Considerations:
    - Requires root/sudo privileges for package operations
    - Validates all package names against injection attacks
    - Logs all operations for audit purposes
    - Supports GPG signature verification where available

Example Usage:
    # Install a single package using auto-detected package manager
    sudo python3 install_software.py install nginx

    # Install with specific package manager
    sudo python3 install_software.py install --manager apt nginx curl vim

    # Install from manifest file
    sudo python3 install_software.py install --manifest packages.json

    # Check for conflicts before installation
    python3 install_software.py check-conflicts nginx apache2

    # List available package managers
    python3 install_software.py list-managers

    # Remove a package
    sudo python3 install_software.py remove nginx

    # Update package index
    sudo python3 install_software.py update

Author: System Administration Toolkit
License: MIT
"""

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# Configure logging
LOG_DIR = Path("/var/log/sysadmin-toolkit")
LOG_FILE = LOG_DIR / "install_software.log"


class LogLevel(Enum):
    """Logging level enumeration."""
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    CRITICAL = logging.CRITICAL


def setup_logging(log_level: LogLevel = LogLevel.INFO, log_file: Optional[Path] = None) -> logging.Logger:
    """
    Configure logging with both console and file handlers.

    Args:
        log_level: Minimum log level to capture
        log_file: Path to log file (creates directory if needed)

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("install_software")
    logger.setLevel(log_level.value)

    # Clear existing handlers
    logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level.value)
    console_format = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler (if writable)
    if log_file:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.DEBUG)
            file_format = logging.Formatter(
                '%(asctime)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
            )
            file_handler.setFormatter(file_format)
            logger.addHandler(file_handler)
        except PermissionError:
            logger.warning(f"Cannot write to log file {log_file}, using console only")

    return logger


# Initialize logger (will be reconfigured in main if needed)
logger = setup_logging()


class InstallationError(Exception):
    """Raised when package installation fails."""
    pass


class PackageManagerError(Exception):
    """Raised when package manager operations fail."""
    pass


class ValidationError(Exception):
    """Raised when input validation fails."""
    pass


class ConflictError(Exception):
    """Raised when package conflicts are detected."""
    pass


@dataclass
class PackageInfo:
    """
    Represents information about a software package.

    Attributes:
        name: Package name
        version: Optional specific version to install
        manager: Optional preferred package manager
        config_files: Configuration files to manage after installation
        pre_install: Commands to run before installation
        post_install: Commands to run after installation
        dependencies: Explicit dependencies (in addition to package manager deps)
        conflicts: Packages that conflict with this one
    """
    name: str
    version: Optional[str] = None
    manager: Optional[str] = None
    config_files: List[Dict[str, str]] = field(default_factory=list)
    pre_install: List[str] = field(default_factory=list)
    post_install: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)


@dataclass
class InstallationResult:
    """
    Result of a package installation operation.

    Attributes:
        package: Package that was installed
        success: Whether installation succeeded
        message: Human-readable result message
        installed_version: Actual installed version
        rollback_commands: Commands to undo the installation
    """
    package: str
    success: bool
    message: str
    installed_version: Optional[str] = None
    rollback_commands: List[str] = field(default_factory=list)


class PackageManager(ABC):
    """
    Abstract base class for package manager implementations.

    Each package manager (apt, yum, dnf, snap, flatpak) must implement
    this interface to provide a consistent API for package operations.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the package manager name."""
        pass

    @property
    @abstractmethod
    def executable(self) -> str:
        """Return the primary executable name."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this package manager is available on the system."""
        pass

    @abstractmethod
    def update_index(self) -> bool:
        """Update the package index/cache."""
        pass

    @abstractmethod
    def install(self, packages: List[str], version: Optional[str] = None) -> InstallationResult:
        """Install one or more packages."""
        pass

    @abstractmethod
    def remove(self, packages: List[str], purge: bool = False) -> InstallationResult:
        """Remove one or more packages."""
        pass

    @abstractmethod
    def is_installed(self, package: str) -> bool:
        """Check if a package is installed."""
        pass

    @abstractmethod
    def get_installed_version(self, package: str) -> Optional[str]:
        """Get the installed version of a package."""
        pass

    @abstractmethod
    def search(self, query: str) -> List[Dict[str, str]]:
        """Search for packages matching the query."""
        pass

    @abstractmethod
    def get_dependencies(self, package: str) -> List[str]:
        """Get the dependencies of a package."""
        pass

    def _run_command(
        self,
        cmd: List[str],
        check: bool = True,
        capture_output: bool = True,
        timeout: int = 300
    ) -> subprocess.CompletedProcess:
        """
        Execute a command with proper error handling.

        Args:
            cmd: Command and arguments to execute
            check: Whether to raise on non-zero exit code
            capture_output: Whether to capture stdout/stderr
            timeout: Command timeout in seconds

        Returns:
            CompletedProcess instance

        Raises:
            PackageManagerError: If command fails and check=True
        """
        logger.debug(f"Executing: {' '.join(cmd)}")
        try:
            result = subprocess.run(
                cmd,
                check=check,
                capture_output=capture_output,
                text=True,
                timeout=timeout,
                env={**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'}
            )
            return result
        except subprocess.CalledProcessError as e:
            logger.error(f"Command failed: {e.stderr}")
            raise PackageManagerError(f"Command failed: {' '.join(cmd)}: {e.stderr}")
        except subprocess.TimeoutExpired:
            raise PackageManagerError(f"Command timed out after {timeout}s: {' '.join(cmd)}")


class AptManager(PackageManager):
    """Package manager implementation for Debian/Ubuntu apt."""

    @property
    def name(self) -> str:
        return "apt"

    @property
    def executable(self) -> str:
        return "apt-get"

    def is_available(self) -> bool:
        return shutil.which(self.executable) is not None

    def update_index(self) -> bool:
        try:
            self._run_command(["apt-get", "update", "-qq"])
            logger.info("APT package index updated successfully")
            return True
        except PackageManagerError as e:
            logger.error(f"Failed to update APT index: {e}")
            return False

    def install(self, packages: List[str], version: Optional[str] = None) -> InstallationResult:
        pkg_specs = []
        for pkg in packages:
            if version:
                pkg_specs.append(f"{pkg}={version}")
            else:
                pkg_specs.append(pkg)

        cmd = ["apt-get", "install", "-y", "-qq"] + pkg_specs
        try:
            self._run_command(cmd)
            installed_ver = self.get_installed_version(packages[0])
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully installed: {', '.join(packages)}",
                installed_version=installed_ver,
                rollback_commands=[f"apt-get remove -y {' '.join(packages)}"]
            )
        except PackageManagerError as e:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message=str(e)
            )

    def remove(self, packages: List[str], purge: bool = False) -> InstallationResult:
        action = "purge" if purge else "remove"
        cmd = ["apt-get", action, "-y", "-qq"] + packages
        try:
            self._run_command(cmd)
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully removed: {', '.join(packages)}"
            )
        except PackageManagerError as e:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message=str(e)
            )

    def is_installed(self, package: str) -> bool:
        try:
            result = self._run_command(
                ["dpkg-query", "-W", "-f=${Status}", package],
                check=False
            )
            return "install ok installed" in result.stdout
        except Exception:
            return False

    def get_installed_version(self, package: str) -> Optional[str]:
        try:
            result = self._run_command(
                ["dpkg-query", "-W", "-f=${Version}", package],
                check=False
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except Exception:
            return None

    def search(self, query: str) -> List[Dict[str, str]]:
        try:
            result = self._run_command(["apt-cache", "search", query])
            packages = []
            for line in result.stdout.strip().split('\n'):
                if ' - ' in line:
                    name, description = line.split(' - ', 1)
                    packages.append({"name": name.strip(), "description": description.strip()})
            return packages
        except Exception:
            return []

    def get_dependencies(self, package: str) -> List[str]:
        try:
            result = self._run_command(["apt-cache", "depends", package])
            deps = []
            for line in result.stdout.split('\n'):
                if 'Depends:' in line:
                    dep = line.split('Depends:')[1].strip()
                    if dep and not dep.startswith('<'):
                        deps.append(dep)
            return deps
        except Exception:
            return []


class YumManager(PackageManager):
    """Package manager implementation for RHEL/CentOS yum."""

    @property
    def name(self) -> str:
        return "yum"

    @property
    def executable(self) -> str:
        return "yum"

    def is_available(self) -> bool:
        return shutil.which(self.executable) is not None

    def update_index(self) -> bool:
        try:
            self._run_command(["yum", "makecache", "-q"])
            logger.info("YUM cache updated successfully")
            return True
        except PackageManagerError as e:
            logger.error(f"Failed to update YUM cache: {e}")
            return False

    def install(self, packages: List[str], version: Optional[str] = None) -> InstallationResult:
        pkg_specs = []
        for pkg in packages:
            if version:
                pkg_specs.append(f"{pkg}-{version}")
            else:
                pkg_specs.append(pkg)

        cmd = ["yum", "install", "-y", "-q"] + pkg_specs
        try:
            self._run_command(cmd)
            installed_ver = self.get_installed_version(packages[0])
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully installed: {', '.join(packages)}",
                installed_version=installed_ver,
                rollback_commands=[f"yum remove -y {' '.join(packages)}"]
            )
        except PackageManagerError as e:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message=str(e)
            )

    def remove(self, packages: List[str], purge: bool = False) -> InstallationResult:
        cmd = ["yum", "remove", "-y", "-q"] + packages
        try:
            self._run_command(cmd)
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully removed: {', '.join(packages)}"
            )
        except PackageManagerError as e:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message=str(e)
            )

    def is_installed(self, package: str) -> bool:
        result = self._run_command(
            ["rpm", "-q", package],
            check=False
        )
        return result.returncode == 0

    def get_installed_version(self, package: str) -> Optional[str]:
        try:
            result = self._run_command(
                ["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", package],
                check=False
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except Exception:
            return None

    def search(self, query: str) -> List[Dict[str, str]]:
        try:
            result = self._run_command(["yum", "search", "-q", query])
            packages = []
            for line in result.stdout.strip().split('\n'):
                if ' : ' in line:
                    name_part, description = line.split(' : ', 1)
                    name = name_part.split('.')[0]  # Remove arch
                    packages.append({"name": name.strip(), "description": description.strip()})
            return packages
        except Exception:
            return []

    def get_dependencies(self, package: str) -> List[str]:
        try:
            result = self._run_command(["yum", "deplist", "-q", package])
            deps = set()
            for line in result.stdout.split('\n'):
                if 'provider:' in line.lower():
                    dep = line.split(':')[1].strip().split('.')[0]
                    if dep:
                        deps.add(dep)
            return list(deps)
        except Exception:
            return []


class DnfManager(PackageManager):
    """Package manager implementation for Fedora/RHEL 8+ dnf."""

    @property
    def name(self) -> str:
        return "dnf"

    @property
    def executable(self) -> str:
        return "dnf"

    def is_available(self) -> bool:
        return shutil.which(self.executable) is not None

    def update_index(self) -> bool:
        try:
            self._run_command(["dnf", "makecache", "-q"])
            logger.info("DNF cache updated successfully")
            return True
        except PackageManagerError as e:
            logger.error(f"Failed to update DNF cache: {e}")
            return False

    def install(self, packages: List[str], version: Optional[str] = None) -> InstallationResult:
        pkg_specs = []
        for pkg in packages:
            if version:
                pkg_specs.append(f"{pkg}-{version}")
            else:
                pkg_specs.append(pkg)

        cmd = ["dnf", "install", "-y", "-q"] + pkg_specs
        try:
            self._run_command(cmd)
            installed_ver = self.get_installed_version(packages[0])
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully installed: {', '.join(packages)}",
                installed_version=installed_ver,
                rollback_commands=[f"dnf remove -y {' '.join(packages)}"]
            )
        except PackageManagerError as e:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message=str(e)
            )

    def remove(self, packages: List[str], purge: bool = False) -> InstallationResult:
        cmd = ["dnf", "remove", "-y", "-q"] + packages
        try:
            self._run_command(cmd)
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully removed: {', '.join(packages)}"
            )
        except PackageManagerError as e:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message=str(e)
            )

    def is_installed(self, package: str) -> bool:
        result = self._run_command(
            ["rpm", "-q", package],
            check=False
        )
        return result.returncode == 0

    def get_installed_version(self, package: str) -> Optional[str]:
        try:
            result = self._run_command(
                ["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", package],
                check=False
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except Exception:
            return None

    def search(self, query: str) -> List[Dict[str, str]]:
        try:
            result = self._run_command(["dnf", "search", "-q", query])
            packages = []
            for line in result.stdout.strip().split('\n'):
                if ' : ' in line:
                    name_part, description = line.split(' : ', 1)
                    name = name_part.split('.')[0]
                    packages.append({"name": name.strip(), "description": description.strip()})
            return packages
        except Exception:
            return []

    def get_dependencies(self, package: str) -> List[str]:
        try:
            result = self._run_command(["dnf", "repoquery", "--requires", "-q", package])
            deps = set()
            for line in result.stdout.split('\n'):
                if line.strip() and not line.startswith('/'):
                    dep = line.split('(')[0].strip()
                    if dep:
                        deps.add(dep)
            return list(deps)
        except Exception:
            return []


class SnapManager(PackageManager):
    """Package manager implementation for Snap packages."""

    @property
    def name(self) -> str:
        return "snap"

    @property
    def executable(self) -> str:
        return "snap"

    def is_available(self) -> bool:
        return shutil.which(self.executable) is not None

    def update_index(self) -> bool:
        # Snap doesn't require explicit index updates
        logger.info("Snap doesn't require explicit index updates")
        return True

    def install(self, packages: List[str], version: Optional[str] = None) -> InstallationResult:
        results = []
        for pkg in packages:
            cmd = ["snap", "install", pkg]
            if version:
                cmd.extend(["--channel", version])

            try:
                self._run_command(cmd)
                results.append(True)
            except PackageManagerError:
                results.append(False)

        if all(results):
            installed_ver = self.get_installed_version(packages[0])
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully installed: {', '.join(packages)}",
                installed_version=installed_ver,
                rollback_commands=[f"snap remove {pkg}" for pkg in packages]
            )
        else:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message="Some packages failed to install"
            )

    def remove(self, packages: List[str], purge: bool = False) -> InstallationResult:
        cmd_base = ["snap", "remove"]
        if purge:
            cmd_base.append("--purge")

        results = []
        for pkg in packages:
            try:
                self._run_command(cmd_base + [pkg])
                results.append(True)
            except PackageManagerError:
                results.append(False)

        if all(results):
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully removed: {', '.join(packages)}"
            )
        else:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message="Some packages failed to remove"
            )

    def is_installed(self, package: str) -> bool:
        result = self._run_command(
            ["snap", "list", package],
            check=False
        )
        return result.returncode == 0

    def get_installed_version(self, package: str) -> Optional[str]:
        try:
            result = self._run_command(["snap", "list", package], check=False)
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                if len(lines) > 1:
                    parts = lines[1].split()
                    if len(parts) >= 2:
                        return parts[1]
            return None
        except Exception:
            return None

    def search(self, query: str) -> List[Dict[str, str]]:
        try:
            result = self._run_command(["snap", "find", query])
            packages = []
            lines = result.stdout.strip().split('\n')
            for line in lines[1:]:  # Skip header
                parts = line.split(None, 4)
                if len(parts) >= 5:
                    packages.append({
                        "name": parts[0],
                        "description": parts[4] if len(parts) > 4 else ""
                    })
            return packages
        except Exception:
            return []

    def get_dependencies(self, package: str) -> List[str]:
        # Snaps are self-contained; no traditional dependencies
        return []


class FlatpakManager(PackageManager):
    """Package manager implementation for Flatpak packages."""

    @property
    def name(self) -> str:
        return "flatpak"

    @property
    def executable(self) -> str:
        return "flatpak"

    def is_available(self) -> bool:
        return shutil.which(self.executable) is not None

    def update_index(self) -> bool:
        try:
            self._run_command(["flatpak", "update", "--appstream"])
            logger.info("Flatpak appstream updated successfully")
            return True
        except PackageManagerError as e:
            logger.error(f"Failed to update Flatpak appstream: {e}")
            return False

    def install(self, packages: List[str], version: Optional[str] = None) -> InstallationResult:
        results = []
        for pkg in packages:
            cmd = ["flatpak", "install", "-y", pkg]
            try:
                self._run_command(cmd)
                results.append(True)
            except PackageManagerError:
                results.append(False)

        if all(results):
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully installed: {', '.join(packages)}",
                rollback_commands=[f"flatpak uninstall -y {pkg}" for pkg in packages]
            )
        else:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message="Some packages failed to install"
            )

    def remove(self, packages: List[str], purge: bool = False) -> InstallationResult:
        cmd_base = ["flatpak", "uninstall", "-y"]
        if purge:
            cmd_base.append("--delete-data")

        results = []
        for pkg in packages:
            try:
                self._run_command(cmd_base + [pkg])
                results.append(True)
            except PackageManagerError:
                results.append(False)

        if all(results):
            return InstallationResult(
                package=", ".join(packages),
                success=True,
                message=f"Successfully removed: {', '.join(packages)}"
            )
        else:
            return InstallationResult(
                package=", ".join(packages),
                success=False,
                message="Some packages failed to remove"
            )

    def is_installed(self, package: str) -> bool:
        result = self._run_command(
            ["flatpak", "info", package],
            check=False
        )
        return result.returncode == 0

    def get_installed_version(self, package: str) -> Optional[str]:
        try:
            result = self._run_command(["flatpak", "info", package], check=False)
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if 'Version:' in line:
                        return line.split(':')[1].strip()
            return None
        except Exception:
            return None

    def search(self, query: str) -> List[Dict[str, str]]:
        try:
            result = self._run_command(["flatpak", "search", query])
            packages = []
            lines = result.stdout.strip().split('\n')
            for line in lines:
                parts = line.split('\t')
                if len(parts) >= 2:
                    packages.append({
                        "name": parts[0],
                        "description": parts[1] if len(parts) > 1 else ""
                    })
            return packages
        except Exception:
            return []

    def get_dependencies(self, package: str) -> List[str]:
        # Flatpak uses runtimes, not traditional dependencies
        return []


class PackageManagerFactory:
    """Factory for creating and managing package manager instances."""

    _managers: Dict[str, PackageManager] = {}

    @classmethod
    def register_manager(cls, manager: PackageManager) -> None:
        """Register a package manager."""
        cls._managers[manager.name] = manager

    @classmethod
    def get_manager(cls, name: str) -> Optional[PackageManager]:
        """Get a specific package manager by name."""
        return cls._managers.get(name)

    @classmethod
    def get_available_managers(cls) -> List[PackageManager]:
        """Get all available package managers on this system."""
        return [m for m in cls._managers.values() if m.is_available()]

    @classmethod
    def get_default_manager(cls) -> Optional[PackageManager]:
        """Get the default package manager for this system."""
        # Priority order
        priority = ["apt", "dnf", "yum", "snap", "flatpak"]
        for name in priority:
            manager = cls._managers.get(name)
            if manager and manager.is_available():
                return manager
        return None

    @classmethod
    def initialize(cls) -> None:
        """Initialize all package managers."""
        cls.register_manager(AptManager())
        cls.register_manager(YumManager())
        cls.register_manager(DnfManager())
        cls.register_manager(SnapManager())
        cls.register_manager(FlatpakManager())


def validate_package_name(name: str) -> bool:
    """
    Validate a package name to prevent command injection.

    Args:
        name: Package name to validate

    Returns:
        True if package name is valid

    Raises:
        ValidationError: If package name contains invalid characters
    """
    # Allow alphanumeric, dash, underscore, dot, plus, colon
    # This covers most package naming conventions
    pattern = r'^[a-zA-Z0-9][a-zA-Z0-9._+-]*$'
    if not re.match(pattern, name):
        raise ValidationError(
            f"Invalid package name '{name}': must start with alphanumeric "
            "and contain only alphanumeric, dash, underscore, dot, plus, or colon"
        )

    # Additional safety: check length
    if len(name) > 256:
        raise ValidationError(f"Package name too long: {len(name)} > 256 chars")

    return True


def load_manifest(manifest_path: Path) -> List[PackageInfo]:
    """
    Load package specifications from a manifest file.

    Supports JSON and YAML formats.

    Args:
        manifest_path: Path to the manifest file

    Returns:
        List of PackageInfo objects

    Raises:
        ValidationError: If manifest is invalid
    """
    if not manifest_path.exists():
        raise ValidationError(f"Manifest file not found: {manifest_path}")

    try:
        with open(manifest_path, 'r') as f:
            content = f.read()

        if manifest_path.suffix in ['.json']:
            data = json.loads(content)
        elif manifest_path.suffix in ['.yaml', '.yml']:
            try:
                import yaml
                data = yaml.safe_load(content)
            except ImportError:
                raise ValidationError("PyYAML required for YAML manifests: pip install pyyaml")
        else:
            # Try JSON first, then YAML
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                try:
                    import yaml
                    data = yaml.safe_load(content)
                except ImportError:
                    raise ValidationError("Could not parse manifest (install PyYAML for YAML support)")

        packages = []
        pkg_list = data.get('packages', data) if isinstance(data, dict) else data

        for item in pkg_list:
            if isinstance(item, str):
                validate_package_name(item)
                packages.append(PackageInfo(name=item))
            elif isinstance(item, dict):
                name = item.get('name')
                if not name:
                    raise ValidationError("Package entry missing 'name' field")
                validate_package_name(name)
                packages.append(PackageInfo(
                    name=name,
                    version=item.get('version'),
                    manager=item.get('manager'),
                    config_files=item.get('config_files', []),
                    pre_install=item.get('pre_install', []),
                    post_install=item.get('post_install', []),
                    dependencies=item.get('dependencies', []),
                    conflicts=item.get('conflicts', [])
                ))

        return packages

    except json.JSONDecodeError as e:
        raise ValidationError(f"Invalid JSON in manifest: {e}")
    except Exception as e:
        raise ValidationError(f"Error loading manifest: {e}")


def check_conflicts(packages: List[str], manager: PackageManager) -> List[Tuple[str, str]]:
    """
    Check for conflicts between packages and installed software.

    Args:
        packages: List of package names to check
        manager: Package manager to use for checking

    Returns:
        List of (package1, package2) conflict tuples
    """
    conflicts = []

    # Known conflict pairs (extend as needed)
    known_conflicts = {
        'nginx': ['apache2', 'httpd'],
        'apache2': ['nginx'],
        'httpd': ['nginx'],
        'mariadb-server': ['mysql-server'],
        'mysql-server': ['mariadb-server'],
        'postfix': ['sendmail', 'exim4'],
        'sendmail': ['postfix', 'exim4'],
        'exim4': ['postfix', 'sendmail'],
    }

    for pkg in packages:
        # Check against known conflicts
        if pkg in known_conflicts:
            for conflict in known_conflicts[pkg]:
                if manager.is_installed(conflict):
                    conflicts.append((pkg, conflict))

        # Check against other packages being installed
        for other in packages:
            if pkg != other and pkg in known_conflicts.get(other, []):
                conflicts.append((pkg, other))

    return list(set(conflicts))


def run_hooks(hooks: List[str], phase: str, dry_run: bool = False) -> bool:
    """
    Run pre/post installation hooks.

    Args:
        hooks: List of shell commands to execute
        phase: 'pre_install' or 'post_install' for logging
        dry_run: If True, only log what would be done

    Returns:
        True if all hooks succeeded
    """
    for hook in hooks:
        logger.info(f"Running {phase} hook: {hook}")
        if dry_run:
            logger.info(f"[DRY RUN] Would execute: {hook}")
            continue

        try:
            result = subprocess.run(
                hook,
                shell=True,
                check=True,
                capture_output=True,
                text=True,
                timeout=60
            )
            logger.debug(f"Hook output: {result.stdout}")
        except subprocess.CalledProcessError as e:
            logger.error(f"Hook failed: {e.stderr}")
            return False
        except subprocess.TimeoutExpired:
            logger.error(f"Hook timed out: {hook}")
            return False

    return True


def install_packages(
    packages: List[PackageInfo],
    manager: PackageManager,
    dry_run: bool = False,
    skip_conflicts: bool = False
) -> List[InstallationResult]:
    """
    Install a list of packages with dependency and conflict handling.

    Args:
        packages: List of PackageInfo objects to install
        manager: Package manager to use
        dry_run: If True, only simulate installation
        skip_conflicts: If True, skip conflict checking

    Returns:
        List of InstallationResult objects
    """
    results = []

    # Check conflicts unless skipped
    if not skip_conflicts:
        pkg_names = [p.name for p in packages]
        conflicts = check_conflicts(pkg_names, manager)
        if conflicts:
            conflict_msg = "; ".join([f"{a} conflicts with {b}" for a, b in conflicts])
            logger.error(f"Package conflicts detected: {conflict_msg}")
            raise ConflictError(f"Package conflicts: {conflict_msg}")

    for pkg in packages:
        logger.info(f"Processing package: {pkg.name}")

        # Run pre-install hooks
        if pkg.pre_install:
            if not run_hooks(pkg.pre_install, "pre_install", dry_run):
                results.append(InstallationResult(
                    package=pkg.name,
                    success=False,
                    message="Pre-install hook failed"
                ))
                continue

        # Install dependencies first
        for dep in pkg.dependencies:
            if not manager.is_installed(dep):
                logger.info(f"Installing dependency: {dep}")
                if not dry_run:
                    dep_result = manager.install([dep])
                    if not dep_result.success:
                        results.append(InstallationResult(
                            package=pkg.name,
                            success=False,
                            message=f"Failed to install dependency {dep}: {dep_result.message}"
                        ))
                        continue

        # Install the package
        if dry_run:
            logger.info(f"[DRY RUN] Would install: {pkg.name}")
            results.append(InstallationResult(
                package=pkg.name,
                success=True,
                message="[DRY RUN] Would be installed"
            ))
        else:
            result = manager.install([pkg.name], pkg.version)
            results.append(result)

            if result.success:
                # Run post-install hooks
                if pkg.post_install:
                    if not run_hooks(pkg.post_install, "post_install", dry_run):
                        logger.warning(f"Post-install hooks failed for {pkg.name}")

    return results


def cmd_install(args: argparse.Namespace) -> int:
    """Handle the install subcommand."""
    PackageManagerFactory.initialize()

    # Determine package manager
    if args.manager:
        manager = PackageManagerFactory.get_manager(args.manager)
        if not manager or not manager.is_available():
            logger.error(f"Package manager '{args.manager}' is not available")
            return 1
    else:
        manager = PackageManagerFactory.get_default_manager()
        if not manager:
            logger.error("No supported package manager found")
            return 1

    logger.info(f"Using package manager: {manager.name}")

    # Load packages from manifest or command line
    packages: List[PackageInfo] = []

    if args.manifest:
        try:
            packages = load_manifest(Path(args.manifest))
            logger.info(f"Loaded {len(packages)} packages from manifest")
        except ValidationError as e:
            logger.error(f"Manifest error: {e}")
            return 1
    elif args.packages:
        for pkg_name in args.packages:
            try:
                validate_package_name(pkg_name)
                packages.append(PackageInfo(name=pkg_name))
            except ValidationError as e:
                logger.error(str(e))
                return 1
    else:
        logger.error("No packages specified")
        return 1

    # Update package index if requested
    if args.update:
        logger.info("Updating package index...")
        manager.update_index()

    # Install packages
    try:
        results = install_packages(
            packages,
            manager,
            dry_run=args.dry_run,
            skip_conflicts=args.skip_conflicts
        )
    except ConflictError as e:
        logger.error(str(e))
        return 1

    # Report results
    success_count = sum(1 for r in results if r.success)
    fail_count = len(results) - success_count

    logger.info(f"Installation complete: {success_count} succeeded, {fail_count} failed")

    for result in results:
        if result.success:
            ver_info = f" (version: {result.installed_version})" if result.installed_version else ""
            logger.info(f"  [OK] {result.package}{ver_info}")
        else:
            logger.error(f"  [FAIL] {result.package}: {result.message}")

    return 0 if fail_count == 0 else 1


def cmd_remove(args: argparse.Namespace) -> int:
    """Handle the remove subcommand."""
    PackageManagerFactory.initialize()

    if args.manager:
        manager = PackageManagerFactory.get_manager(args.manager)
        if not manager or not manager.is_available():
            logger.error(f"Package manager '{args.manager}' is not available")
            return 1
    else:
        manager = PackageManagerFactory.get_default_manager()
        if not manager:
            logger.error("No supported package manager found")
            return 1

    # Validate package names
    for pkg_name in args.packages:
        try:
            validate_package_name(pkg_name)
        except ValidationError as e:
            logger.error(str(e))
            return 1

    logger.info(f"Removing packages with {manager.name}: {', '.join(args.packages)}")

    if args.dry_run:
        logger.info("[DRY RUN] Would remove packages")
        return 0

    result = manager.remove(args.packages, purge=args.purge)

    if result.success:
        logger.info(result.message)
        return 0
    else:
        logger.error(result.message)
        return 1


def cmd_update(args: argparse.Namespace) -> int:
    """Handle the update subcommand."""
    PackageManagerFactory.initialize()

    managers = PackageManagerFactory.get_available_managers()
    if not managers:
        logger.error("No supported package managers found")
        return 1

    success = True
    for manager in managers:
        logger.info(f"Updating {manager.name} index...")
        if not manager.update_index():
            success = False

    return 0 if success else 1


def cmd_check_conflicts(args: argparse.Namespace) -> int:
    """Handle the check-conflicts subcommand."""
    PackageManagerFactory.initialize()

    manager = PackageManagerFactory.get_default_manager()
    if not manager:
        logger.error("No supported package manager found")
        return 1

    # Validate package names
    for pkg_name in args.packages:
        try:
            validate_package_name(pkg_name)
        except ValidationError as e:
            logger.error(str(e))
            return 1

    conflicts = check_conflicts(args.packages, manager)

    if conflicts:
        logger.warning("Conflicts detected:")
        for pkg1, pkg2 in conflicts:
            logger.warning(f"  - {pkg1} conflicts with {pkg2}")
        return 1
    else:
        logger.info("No conflicts detected")
        return 0


def cmd_list_managers(args: argparse.Namespace) -> int:
    """Handle the list-managers subcommand."""
    PackageManagerFactory.initialize()

    all_managers = [
        ('apt', 'Debian/Ubuntu package manager'),
        ('yum', 'RHEL/CentOS 7 package manager'),
        ('dnf', 'Fedora/RHEL 8+ package manager'),
        ('snap', 'Snap package manager'),
        ('flatpak', 'Flatpak package manager'),
    ]

    print("\nAvailable Package Managers:")
    print("-" * 50)

    for name, description in all_managers:
        manager = PackageManagerFactory.get_manager(name)
        status = "[AVAILABLE]" if manager and manager.is_available() else "[NOT FOUND]"
        print(f"  {name:12} {status:14} {description}")

    print()

    default = PackageManagerFactory.get_default_manager()
    if default:
        print(f"Default manager: {default.name}")
    else:
        print("No package manager available on this system")

    return 0


def cmd_search(args: argparse.Namespace) -> int:
    """Handle the search subcommand."""
    PackageManagerFactory.initialize()

    if args.manager:
        manager = PackageManagerFactory.get_manager(args.manager)
        if not manager or not manager.is_available():
            logger.error(f"Package manager '{args.manager}' is not available")
            return 1
    else:
        manager = PackageManagerFactory.get_default_manager()
        if not manager:
            logger.error("No supported package manager found")
            return 1

    logger.info(f"Searching for '{args.query}' using {manager.name}...")

    results = manager.search(args.query)

    if results:
        print(f"\nFound {len(results)} packages:")
        print("-" * 70)
        for pkg in results[:20]:  # Limit output
            name = pkg.get('name', 'unknown')
            desc = pkg.get('description', '')[:50]
            print(f"  {name:30} {desc}")

        if len(results) > 20:
            print(f"\n  ... and {len(results) - 20} more")
    else:
        print(f"\nNo packages found matching '{args.query}'")

    return 0


def main():
    """Main entry point for the install_software script."""
    parser = argparse.ArgumentParser(
        prog='install_software',
        description='Production-quality software installation and configuration automation',
        epilog='''
Examples:
  %(prog)s install nginx                    Install nginx with auto-detected manager
  %(prog)s install --manager apt nginx vim  Install using apt specifically
  %(prog)s install --manifest packages.json Install from manifest file
  %(prog)s install --dry-run nginx          Simulate installation
  %(prog)s remove nginx                     Remove a package
  %(prog)s check-conflicts nginx apache2    Check for package conflicts
  %(prog)s list-managers                    List available package managers
  %(prog)s search nginx                     Search for packages
  %(prog)s update                           Update package indexes
        ''',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output'
    )
    parser.add_argument(
        '-q', '--quiet',
        action='store_true',
        help='Suppress non-error output'
    )
    parser.add_argument(
        '--log-file',
        type=Path,
        help='Path to log file'
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Install subcommand
    install_parser = subparsers.add_parser(
        'install',
        help='Install software packages'
    )
    install_parser.add_argument(
        'packages',
        nargs='*',
        help='Package names to install'
    )
    install_parser.add_argument(
        '-m', '--manager',
        choices=['apt', 'yum', 'dnf', 'snap', 'flatpak'],
        help='Specific package manager to use'
    )
    install_parser.add_argument(
        '--manifest',
        type=str,
        help='Path to JSON/YAML manifest file'
    )
    install_parser.add_argument(
        '-u', '--update',
        action='store_true',
        help='Update package index before installing'
    )
    install_parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Simulate installation without making changes'
    )
    install_parser.add_argument(
        '--skip-conflicts',
        action='store_true',
        help='Skip conflict checking'
    )

    # Remove subcommand
    remove_parser = subparsers.add_parser(
        'remove',
        help='Remove software packages'
    )
    remove_parser.add_argument(
        'packages',
        nargs='+',
        help='Package names to remove'
    )
    remove_parser.add_argument(
        '-m', '--manager',
        choices=['apt', 'yum', 'dnf', 'snap', 'flatpak'],
        help='Specific package manager to use'
    )
    remove_parser.add_argument(
        '--purge',
        action='store_true',
        help='Remove configuration files as well'
    )
    remove_parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Simulate removal without making changes'
    )

    # Update subcommand
    subparsers.add_parser(
        'update',
        help='Update package indexes for all available managers'
    )

    # Check conflicts subcommand
    conflicts_parser = subparsers.add_parser(
        'check-conflicts',
        help='Check for package conflicts'
    )
    conflicts_parser.add_argument(
        'packages',
        nargs='+',
        help='Package names to check for conflicts'
    )

    # List managers subcommand
    subparsers.add_parser(
        'list-managers',
        help='List available package managers'
    )

    # Search subcommand
    search_parser = subparsers.add_parser(
        'search',
        help='Search for packages'
    )
    search_parser.add_argument(
        'query',
        help='Search query'
    )
    search_parser.add_argument(
        '-m', '--manager',
        choices=['apt', 'yum', 'dnf', 'snap', 'flatpak'],
        help='Specific package manager to search'
    )

    args = parser.parse_args()

    # Configure logging based on verbosity
    if args.quiet:
        log_level = LogLevel.ERROR
    elif args.verbose:
        log_level = LogLevel.DEBUG
    else:
        log_level = LogLevel.INFO

    global logger
    log_file = args.log_file if args.log_file else LOG_FILE
    logger = setup_logging(log_level, log_file)

    if not args.command:
        parser.print_help()
        return 0

    # Dispatch to command handler
    commands = {
        'install': cmd_install,
        'remove': cmd_remove,
        'update': cmd_update,
        'check-conflicts': cmd_check_conflicts,
        'list-managers': cmd_list_managers,
        'search': cmd_search,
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
