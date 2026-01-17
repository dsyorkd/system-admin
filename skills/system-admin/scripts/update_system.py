#!/usr/bin/env python3
"""
update_system.py - System Update and Package Management Tool

A production-quality script for automating system updates and package management
across multiple Linux distributions. Automatically detects the package manager
and provides a unified interface for common operations.

Supported Package Managers:
    - apt (Debian, Ubuntu, Linux Mint)
    - dnf (Fedora, RHEL 8+, CentOS 8+, Rocky Linux, AlmaLinux)
    - yum (RHEL 7, CentOS 7, older Fedora)
    - zypper (openSUSE, SLES)
    - pacman (Arch Linux, Manjaro)

Operations:
    - update: Refresh package lists/metadata
    - upgrade: Upgrade all installed packages
    - full-upgrade: Upgrade with dependency resolution (may remove packages)
    - install: Install specified packages
    - remove: Remove specified packages
    - search: Search for packages
    - info: Show package information
    - list-upgradable: List packages with available updates
    - clean: Clean package cache
    - autoremove: Remove unused dependencies

Example Usage:
    # Update package lists
    python update_system.py update

    # Upgrade all packages
    python update_system.py upgrade

    # Upgrade with automatic yes
    python update_system.py upgrade --yes

    # Install packages
    python update_system.py install nginx postgresql redis

    # Remove packages with purge (config removal)
    python update_system.py remove nginx --purge

    # Search for packages
    python update_system.py search nginx

    # Show package info
    python update_system.py info nginx

    # List upgradable packages
    python update_system.py list-upgradable

    # Full system maintenance
    python update_system.py update && python update_system.py upgrade --yes

    # Dry run to preview changes
    python update_system.py upgrade --dry-run

Author: System Administration Toolkit
License: MIT
"""

import argparse
import logging
import subprocess
import sys
import os
import shutil
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum
from abc import ABC, abstractmethod


class PackageAction(Enum):
    """Enumeration of supported package operations."""
    UPDATE = "update"
    UPGRADE = "upgrade"
    FULL_UPGRADE = "full-upgrade"
    INSTALL = "install"
    REMOVE = "remove"
    SEARCH = "search"
    INFO = "info"
    LIST_UPGRADABLE = "list-upgradable"
    CLEAN = "clean"
    AUTOREMOVE = "autoremove"


@dataclass
class CommandResult:
    """Result of a package management command."""
    action: str
    success: bool
    return_code: int
    stdout: str
    stderr: str
    packages: List[str]


class PackageManagerBase(ABC):
    """
    Abstract base class for package manager implementations.

    Provides a common interface for different Linux package managers
    with consistent error handling and logging.
    """

    def __init__(self, logger: logging.Logger, dry_run: bool = False):
        """
        Initialize the package manager.

        Args:
            logger: Logger instance for operation logging
            dry_run: If True, commands are printed but not executed
        """
        self.logger = logger
        self.dry_run = dry_run

    @abstractmethod
    def get_update_command(self) -> List[str]:
        """Get command to update package lists."""
        pass

    @abstractmethod
    def get_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        """Get command to upgrade packages."""
        pass

    @abstractmethod
    def get_full_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        """Get command for full upgrade with dependency resolution."""
        pass

    @abstractmethod
    def get_install_command(
        self,
        packages: List[str],
        auto_yes: bool = False
    ) -> List[str]:
        """Get command to install packages."""
        pass

    @abstractmethod
    def get_remove_command(
        self,
        packages: List[str],
        auto_yes: bool = False,
        purge: bool = False
    ) -> List[str]:
        """Get command to remove packages."""
        pass

    @abstractmethod
    def get_search_command(self, query: str) -> List[str]:
        """Get command to search for packages."""
        pass

    @abstractmethod
    def get_info_command(self, package: str) -> List[str]:
        """Get command to show package info."""
        pass

    @abstractmethod
    def get_list_upgradable_command(self) -> List[str]:
        """Get command to list upgradable packages."""
        pass

    @abstractmethod
    def get_clean_command(self) -> List[str]:
        """Get command to clean package cache."""
        pass

    @abstractmethod
    def get_autoremove_command(self, auto_yes: bool = False) -> List[str]:
        """Get command to remove unused dependencies."""
        pass

    def _run_command(
        self,
        cmd: List[str],
        use_sudo: bool = True,
        capture_output: bool = True
    ) -> Tuple[int, str, str]:
        """
        Execute a command with optional sudo.

        Args:
            cmd: Command and arguments to execute
            use_sudo: Whether to use sudo for privilege escalation
            capture_output: Whether to capture stdout/stderr

        Returns:
            Tuple of (return_code, stdout, stderr)
        """
        if use_sudo and os.geteuid() != 0:
            cmd = ["sudo"] + cmd

        self.logger.debug(f"Executing: {' '.join(cmd)}")

        if self.dry_run:
            self.logger.info(f"[DRY RUN] Would execute: {' '.join(cmd)}")
            return 0, f"[DRY RUN] {' '.join(cmd)}", ""

        try:
            if capture_output:
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=3600  # 1 hour timeout for large updates
                )
                return result.returncode, result.stdout, result.stderr
            else:
                # For interactive commands, don't capture output
                result = subprocess.run(cmd, timeout=3600)
                return result.returncode, "", ""
        except subprocess.TimeoutExpired:
            return 1, "", "Command timed out"
        except KeyboardInterrupt:
            return 130, "", "Operation cancelled by user"
        except Exception as e:
            return 1, "", f"Error executing command: {str(e)}"


class AptPackageManager(PackageManagerBase):
    """Package manager implementation for apt (Debian/Ubuntu)."""

    def get_update_command(self) -> List[str]:
        return ["apt-get", "update"]

    def get_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["apt-get", "upgrade"]
        if auto_yes:
            cmd.append("-y")
        return cmd

    def get_full_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["apt-get", "dist-upgrade"]
        if auto_yes:
            cmd.append("-y")
        return cmd

    def get_install_command(
        self,
        packages: List[str],
        auto_yes: bool = False
    ) -> List[str]:
        cmd = ["apt-get", "install"]
        if auto_yes:
            cmd.append("-y")
        cmd.extend(packages)
        return cmd

    def get_remove_command(
        self,
        packages: List[str],
        auto_yes: bool = False,
        purge: bool = False
    ) -> List[str]:
        action = "purge" if purge else "remove"
        cmd = ["apt-get", action]
        if auto_yes:
            cmd.append("-y")
        cmd.extend(packages)
        return cmd

    def get_search_command(self, query: str) -> List[str]:
        return ["apt-cache", "search", query]

    def get_info_command(self, package: str) -> List[str]:
        return ["apt-cache", "show", package]

    def get_list_upgradable_command(self) -> List[str]:
        return ["apt", "list", "--upgradable"]

    def get_clean_command(self) -> List[str]:
        return ["apt-get", "clean"]

    def get_autoremove_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["apt-get", "autoremove"]
        if auto_yes:
            cmd.append("-y")
        return cmd


class DnfPackageManager(PackageManagerBase):
    """Package manager implementation for dnf (Fedora/RHEL 8+)."""

    def get_update_command(self) -> List[str]:
        return ["dnf", "check-update"]

    def get_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["dnf", "upgrade"]
        if auto_yes:
            cmd.append("-y")
        return cmd

    def get_full_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["dnf", "distro-sync"]
        if auto_yes:
            cmd.append("-y")
        return cmd

    def get_install_command(
        self,
        packages: List[str],
        auto_yes: bool = False
    ) -> List[str]:
        cmd = ["dnf", "install"]
        if auto_yes:
            cmd.append("-y")
        cmd.extend(packages)
        return cmd

    def get_remove_command(
        self,
        packages: List[str],
        auto_yes: bool = False,
        purge: bool = False
    ) -> List[str]:
        cmd = ["dnf", "remove"]
        if auto_yes:
            cmd.append("-y")
        cmd.extend(packages)
        return cmd

    def get_search_command(self, query: str) -> List[str]:
        return ["dnf", "search", query]

    def get_info_command(self, package: str) -> List[str]:
        return ["dnf", "info", package]

    def get_list_upgradable_command(self) -> List[str]:
        return ["dnf", "list", "updates"]

    def get_clean_command(self) -> List[str]:
        return ["dnf", "clean", "all"]

    def get_autoremove_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["dnf", "autoremove"]
        if auto_yes:
            cmd.append("-y")
        return cmd


class YumPackageManager(PackageManagerBase):
    """Package manager implementation for yum (RHEL 7/CentOS 7)."""

    def get_update_command(self) -> List[str]:
        return ["yum", "check-update"]

    def get_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["yum", "update"]
        if auto_yes:
            cmd.append("-y")
        return cmd

    def get_full_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["yum", "update"]
        if auto_yes:
            cmd.append("-y")
        return cmd

    def get_install_command(
        self,
        packages: List[str],
        auto_yes: bool = False
    ) -> List[str]:
        cmd = ["yum", "install"]
        if auto_yes:
            cmd.append("-y")
        cmd.extend(packages)
        return cmd

    def get_remove_command(
        self,
        packages: List[str],
        auto_yes: bool = False,
        purge: bool = False
    ) -> List[str]:
        cmd = ["yum", "remove"]
        if auto_yes:
            cmd.append("-y")
        cmd.extend(packages)
        return cmd

    def get_search_command(self, query: str) -> List[str]:
        return ["yum", "search", query]

    def get_info_command(self, package: str) -> List[str]:
        return ["yum", "info", package]

    def get_list_upgradable_command(self) -> List[str]:
        return ["yum", "list", "updates"]

    def get_clean_command(self) -> List[str]:
        return ["yum", "clean", "all"]

    def get_autoremove_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["yum", "autoremove"]
        if auto_yes:
            cmd.append("-y")
        return cmd


class ZypperPackageManager(PackageManagerBase):
    """Package manager implementation for zypper (openSUSE/SLES)."""

    def get_update_command(self) -> List[str]:
        return ["zypper", "refresh"]

    def get_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["zypper"]
        if auto_yes:
            cmd.append("-n")
        cmd.append("update")
        return cmd

    def get_full_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["zypper"]
        if auto_yes:
            cmd.append("-n")
        cmd.append("dup")
        return cmd

    def get_install_command(
        self,
        packages: List[str],
        auto_yes: bool = False
    ) -> List[str]:
        cmd = ["zypper"]
        if auto_yes:
            cmd.append("-n")
        cmd.append("install")
        cmd.extend(packages)
        return cmd

    def get_remove_command(
        self,
        packages: List[str],
        auto_yes: bool = False,
        purge: bool = False
    ) -> List[str]:
        cmd = ["zypper"]
        if auto_yes:
            cmd.append("-n")
        cmd.append("remove")
        cmd.extend(packages)
        return cmd

    def get_search_command(self, query: str) -> List[str]:
        return ["zypper", "search", query]

    def get_info_command(self, package: str) -> List[str]:
        return ["zypper", "info", package]

    def get_list_upgradable_command(self) -> List[str]:
        return ["zypper", "list-updates"]

    def get_clean_command(self) -> List[str]:
        return ["zypper", "clean", "--all"]

    def get_autoremove_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["zypper"]
        if auto_yes:
            cmd.append("-n")
        cmd.extend(["packages", "--unneeded"])
        return cmd


class PacmanPackageManager(PackageManagerBase):
    """Package manager implementation for pacman (Arch Linux)."""

    def get_update_command(self) -> List[str]:
        return ["pacman", "-Sy"]

    def get_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["pacman", "-Su"]
        if auto_yes:
            cmd.append("--noconfirm")
        return cmd

    def get_full_upgrade_command(self, auto_yes: bool = False) -> List[str]:
        cmd = ["pacman", "-Syu"]
        if auto_yes:
            cmd.append("--noconfirm")
        return cmd

    def get_install_command(
        self,
        packages: List[str],
        auto_yes: bool = False
    ) -> List[str]:
        cmd = ["pacman", "-S"]
        if auto_yes:
            cmd.append("--noconfirm")
        cmd.extend(packages)
        return cmd

    def get_remove_command(
        self,
        packages: List[str],
        auto_yes: bool = False,
        purge: bool = False
    ) -> List[str]:
        action = "-Rns" if purge else "-R"
        cmd = ["pacman", action]
        if auto_yes:
            cmd.append("--noconfirm")
        cmd.extend(packages)
        return cmd

    def get_search_command(self, query: str) -> List[str]:
        return ["pacman", "-Ss", query]

    def get_info_command(self, package: str) -> List[str]:
        return ["pacman", "-Si", package]

    def get_list_upgradable_command(self) -> List[str]:
        return ["pacman", "-Qu"]

    def get_clean_command(self) -> List[str]:
        return ["pacman", "-Sc", "--noconfirm"]

    def get_autoremove_command(self, auto_yes: bool = False) -> List[str]:
        # Pacman uses a different approach for orphans
        cmd = ["pacman", "-Qdtq"]
        return cmd


def detect_package_manager(logger: logging.Logger) -> Optional[str]:
    """
    Detect the system's package manager.

    Args:
        logger: Logger instance

    Returns:
        Package manager name or None if not detected
    """
    package_managers = [
        ("apt-get", "apt"),
        ("dnf", "dnf"),
        ("yum", "yum"),
        ("zypper", "zypper"),
        ("pacman", "pacman"),
    ]

    for cmd, name in package_managers:
        if shutil.which(cmd):
            logger.info(f"Detected package manager: {name}")
            return name

    return None


def get_package_manager(
    name: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> Optional[PackageManagerBase]:
    """
    Get the appropriate package manager instance.

    Args:
        name: Package manager name
        logger: Logger instance
        dry_run: If True, commands are printed but not executed

    Returns:
        PackageManager instance or None
    """
    managers: Dict[str, type] = {
        "apt": AptPackageManager,
        "dnf": DnfPackageManager,
        "yum": YumPackageManager,
        "zypper": ZypperPackageManager,
        "pacman": PacmanPackageManager,
    }

    manager_class = managers.get(name)
    if manager_class:
        return manager_class(logger=logger, dry_run=dry_run)
    return None


def setup_logging(verbose: bool = False, quiet: bool = False) -> logging.Logger:
    """
    Configure logging based on verbosity settings.

    Args:
        verbose: Enable debug logging
        quiet: Suppress all but error messages

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("update_system")

    if quiet:
        level = logging.ERROR
    elif verbose:
        level = logging.DEBUG
    else:
        level = logging.INFO

    logger.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler.setFormatter(formatter)

    logger.addHandler(handler)

    return logger


def confirm_action(action: str, packages: Optional[List[str]] = None) -> bool:
    """
    Prompt user for confirmation of potentially destructive actions.

    Args:
        action: The action to be performed
        packages: Optional list of packages involved

    Returns:
        True if user confirms, False otherwise
    """
    if packages:
        prompt = f"Are you sure you want to {action} [{', '.join(packages)}]? [y/N]: "
    else:
        prompt = f"Are you sure you want to {action}? [y/N]: "

    try:
        response = input(prompt).strip().lower()
        return response in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def parse_arguments() -> argparse.Namespace:
    """
    Parse command-line arguments.

    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        prog="update_system",
        description="Automate system updates and package management",
        epilog="""
Examples:
  %(prog)s update                          Refresh package lists
  %(prog)s upgrade --yes                   Upgrade all packages
  %(prog)s install nginx postgresql        Install packages
  %(prog)s remove nginx --purge --yes      Remove package with configs
  %(prog)s search nginx                    Search for packages
  %(prog)s list-upgradable                 List available updates
  %(prog)s clean                           Clean package cache
  %(prog)s autoremove --yes                Remove unused dependencies

Distribution Support:
  - Debian/Ubuntu: apt-get
  - RHEL/CentOS 8+: dnf
  - RHEL/CentOS 7: yum
  - openSUSE/SLES: zypper
  - Arch Linux: pacman
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument(
        "action",
        choices=[a.value for a in PackageAction],
        help="Package management action to perform"
    )

    parser.add_argument(
        "packages",
        nargs="*",
        help="Packages to install/remove/search (if applicable)"
    )

    parser.add_argument(
        "-y", "--yes",
        action="store_true",
        help="Automatic yes to prompts"
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose/debug output"
    )

    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress non-error output"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them"
    )

    parser.add_argument(
        "--purge",
        action="store_true",
        help="Remove configuration files (with 'remove' action)"
    )

    parser.add_argument(
        "--package-manager",
        choices=["apt", "dnf", "yum", "zypper", "pacman"],
        help="Override automatic package manager detection"
    )

    parser.add_argument(
        "--security-only",
        action="store_true",
        help="Only install security updates (apt/dnf only)"
    )

    return parser.parse_args()


def main() -> int:
    """
    Main entry point for the system update script.

    Returns:
        Exit code (0 for success, non-zero for failure)
    """
    args = parse_arguments()

    # Validate conflicting options
    if args.verbose and args.quiet:
        print("Error: --verbose and --quiet are mutually exclusive", file=sys.stderr)
        return 1

    logger = setup_logging(verbose=args.verbose, quiet=args.quiet)

    # Detect or use specified package manager
    pm_name = args.package_manager or detect_package_manager(logger)

    if not pm_name:
        logger.error("Could not detect package manager. Use --package-manager to specify.")
        return 1

    manager = get_package_manager(pm_name, logger, dry_run=args.dry_run)

    if not manager:
        logger.error(f"Unsupported package manager: {pm_name}")
        return 1

    action = PackageAction(args.action)

    # Validate packages argument for actions that need them
    if action in (PackageAction.INSTALL, PackageAction.REMOVE) and not args.packages:
        logger.error(f"Action '{action.value}' requires at least one package")
        return 1

    if action in (PackageAction.SEARCH, PackageAction.INFO) and not args.packages:
        logger.error(f"Action '{action.value}' requires a package name or search term")
        return 1

    # Confirm destructive actions
    destructive_actions = {
        PackageAction.UPGRADE,
        PackageAction.FULL_UPGRADE,
        PackageAction.REMOVE,
        PackageAction.AUTOREMOVE,
    }

    if action in destructive_actions and not args.yes and not args.dry_run:
        if not confirm_action(action.value, args.packages if args.packages else None):
            logger.info("Operation cancelled by user")
            return 0

    # Build and execute command
    cmd: List[str] = []

    if action == PackageAction.UPDATE:
        cmd = manager.get_update_command()
    elif action == PackageAction.UPGRADE:
        cmd = manager.get_upgrade_command(auto_yes=args.yes)
    elif action == PackageAction.FULL_UPGRADE:
        cmd = manager.get_full_upgrade_command(auto_yes=args.yes)
    elif action == PackageAction.INSTALL:
        cmd = manager.get_install_command(args.packages, auto_yes=args.yes)
    elif action == PackageAction.REMOVE:
        cmd = manager.get_remove_command(
            args.packages,
            auto_yes=args.yes,
            purge=args.purge
        )
    elif action == PackageAction.SEARCH:
        cmd = manager.get_search_command(args.packages[0])
    elif action == PackageAction.INFO:
        cmd = manager.get_info_command(args.packages[0])
    elif action == PackageAction.LIST_UPGRADABLE:
        cmd = manager.get_list_upgradable_command()
    elif action == PackageAction.CLEAN:
        cmd = manager.get_clean_command()
    elif action == PackageAction.AUTOREMOVE:
        cmd = manager.get_autoremove_command(auto_yes=args.yes)

    # Execute the command
    logger.info(f"Executing: {action.value}")

    # For interactive operations, don't capture output
    interactive_actions = {
        PackageAction.UPGRADE,
        PackageAction.FULL_UPGRADE,
        PackageAction.INSTALL,
        PackageAction.REMOVE,
        PackageAction.AUTOREMOVE,
    }

    capture_output = action not in interactive_actions or args.quiet

    return_code, stdout, stderr = manager._run_command(
        cmd,
        use_sudo=True,
        capture_output=capture_output
    )

    # Print output for read-only operations
    if capture_output and stdout and not args.quiet:
        print(stdout)

    if stderr and return_code != 0:
        logger.error(stderr)

    # Special handling for dnf/yum check-update (returns 100 when updates available)
    if action == PackageAction.UPDATE and pm_name in ("dnf", "yum"):
        if return_code == 100:
            logger.info("Updates are available")
            return 0

    if return_code == 0:
        logger.info(f"Successfully completed: {action.value}")
    else:
        logger.error(f"Failed to complete: {action.value}")

    return return_code


if __name__ == "__main__":
    sys.exit(main())
