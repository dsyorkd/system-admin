#!/usr/bin/env python3
"""
Linux User Account Management Script

A production-quality script for creating, deleting, and modifying user accounts
on Linux systems with proper permissions, security policies, and audit trails.

Features:
    - Create new user accounts with customizable options
    - Delete user accounts with optional home directory cleanup
    - Modify user properties (shell, groups, expiration, etc.)
    - Lock/unlock user accounts
    - Set and enforce password policies
    - Generate audit reports of user changes
    - Support for bulk user operations via CSV/JSON

Security Features:
    - Root/sudo privilege verification
    - Confirmation prompts for destructive operations
    - Audit logging of all operations
    - Password policy enforcement
    - Input validation and sanitization

Example Usage:
    # Create a new user with default settings
    sudo python3 manage_users.py create --username johndoe --full-name "John Doe"

    # Create user with specific shell and groups
    sudo python3 manage_users.py create --username johndoe --shell /bin/zsh \
        --groups sudo,docker --password-expire 90

    # Delete a user and their home directory
    sudo python3 manage_users.py delete --username johndoe --remove-home --force

    # Modify user's groups
    sudo python3 manage_users.py modify --username johndoe --add-groups docker,www-data

    # Lock a user account
    sudo python3 manage_users.py lock --username johndoe

    # Unlock a user account
    sudo python3 manage_users.py unlock --username johndoe

    # List all users
    sudo python3 manage_users.py list --system-users --format json

    # Bulk create users from CSV
    sudo python3 manage_users.py bulk-create --file users.csv

Author: System Administrator
Version: 1.0.0
License: MIT
"""

import argparse
import csv
import grp
import json
import logging
import os
import pwd
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


# Configure logging
LOG_DIR = Path("/var/log/user_management")
LOG_FILE = LOG_DIR / "user_management.log"


def setup_logging(verbose: bool = False) -> logging.Logger:
    """
    Configure logging with both file and console handlers.

    Args:
        verbose: Enable debug-level logging if True

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("user_management")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)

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


@dataclass
class UserConfig:
    """Configuration for user account operations."""

    username: str
    full_name: str = ""
    shell: str = "/bin/bash"
    home_dir: Optional[str] = None
    groups: list = field(default_factory=list)
    system_user: bool = False
    create_home: bool = True
    password_expire_days: int = 90
    uid: Optional[int] = None
    gid: Optional[int] = None


class UserManagementError(Exception):
    """Custom exception for user management operations."""

    pass


class UserManager:
    """
    Manages Linux user accounts with security best practices.

    This class provides methods for creating, deleting, and modifying
    user accounts while enforcing security policies and maintaining
    audit trails.
    """

    # Valid username pattern (POSIX compliant)
    USERNAME_PATTERN = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")

    # Shells commonly available on Linux systems
    COMMON_SHELLS = [
        "/bin/bash",
        "/bin/sh",
        "/bin/zsh",
        "/bin/fish",
        "/usr/bin/bash",
        "/usr/bin/zsh",
        "/usr/bin/fish",
        "/bin/false",
        "/usr/sbin/nologin",
    ]

    def __init__(self, logger: logging.Logger, dry_run: bool = False):
        """
        Initialize UserManager.

        Args:
            logger: Logger instance for audit trail
            dry_run: If True, simulate operations without making changes
        """
        self.logger = logger
        self.dry_run = dry_run
        self._verify_root_privileges()

    def _verify_root_privileges(self) -> None:
        """Verify the script is running with root privileges."""
        if os.geteuid() != 0:
            raise UserManagementError(
                "This script requires root privileges. Please run with sudo."
            )
        self.logger.debug("Root privileges verified")

    def _run_command(
        self, cmd: list, check: bool = True, capture_output: bool = True
    ) -> subprocess.CompletedProcess:
        """
        Execute a system command with proper error handling.

        Args:
            cmd: Command and arguments as a list
            check: Raise exception on non-zero exit code
            capture_output: Capture stdout and stderr

        Returns:
            CompletedProcess instance

        Raises:
            UserManagementError: If command fails
        """
        cmd_str = " ".join(cmd)
        self.logger.debug(f"Executing command: {cmd_str}")

        if self.dry_run:
            self.logger.info(f"[DRY RUN] Would execute: {cmd_str}")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        try:
            result = subprocess.run(
                cmd, check=check, capture_output=capture_output, text=True
            )
            return result
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if e.stderr else str(e)
            raise UserManagementError(f"Command failed: {cmd_str}\nError: {error_msg}")

    def validate_username(self, username: str) -> bool:
        """
        Validate username against POSIX standards.

        Args:
            username: Username to validate

        Returns:
            True if valid

        Raises:
            UserManagementError: If username is invalid
        """
        if not self.USERNAME_PATTERN.match(username):
            raise UserManagementError(
                f"Invalid username '{username}'. Username must:\n"
                "  - Start with a lowercase letter or underscore\n"
                "  - Contain only lowercase letters, digits, underscores, or hyphens\n"
                "  - Be 1-32 characters long"
            )
        return True

    def user_exists(self, username: str) -> bool:
        """
        Check if a user exists on the system.

        Args:
            username: Username to check

        Returns:
            True if user exists, False otherwise
        """
        try:
            pwd.getpwnam(username)
            return True
        except KeyError:
            return False

    def group_exists(self, groupname: str) -> bool:
        """
        Check if a group exists on the system.

        Args:
            groupname: Group name to check

        Returns:
            True if group exists, False otherwise
        """
        try:
            grp.getgrnam(groupname)
            return True
        except KeyError:
            return False

    def get_valid_shells(self) -> list:
        """
        Get list of valid shells from /etc/shells.

        Returns:
            List of valid shell paths
        """
        shells = []
        shells_file = Path("/etc/shells")
        if shells_file.exists():
            with open(shells_file, "r") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        shells.append(line)
        return shells if shells else self.COMMON_SHELLS

    def create_user(self, config: UserConfig) -> dict:
        """
        Create a new user account.

        Args:
            config: UserConfig instance with user details

        Returns:
            Dictionary with operation results

        Raises:
            UserManagementError: If user creation fails
        """
        self.validate_username(config.username)

        if self.user_exists(config.username):
            raise UserManagementError(f"User '{config.username}' already exists")

        # Validate shell
        valid_shells = self.get_valid_shells()
        if config.shell not in valid_shells:
            self.logger.warning(
                f"Shell '{config.shell}' not in /etc/shells. Proceeding anyway."
            )

        # Validate groups
        invalid_groups = [g for g in config.groups if not self.group_exists(g)]
        if invalid_groups:
            raise UserManagementError(
                f"Groups do not exist: {', '.join(invalid_groups)}"
            )

        # Build useradd command
        cmd = ["useradd"]

        if config.full_name:
            cmd.extend(["--comment", config.full_name])

        cmd.extend(["--shell", config.shell])

        if config.home_dir:
            cmd.extend(["--home-dir", config.home_dir])

        if config.create_home:
            cmd.append("--create-home")
        else:
            cmd.append("--no-create-home")

        if config.system_user:
            cmd.append("--system")

        if config.groups:
            cmd.extend(["--groups", ",".join(config.groups)])

        if config.uid:
            cmd.extend(["--uid", str(config.uid)])

        if config.gid:
            cmd.extend(["--gid", str(config.gid)])

        cmd.append(config.username)

        # Execute user creation
        self._run_command(cmd)

        # Set password expiration policy
        if config.password_expire_days > 0 and not config.system_user:
            self._run_command(
                ["chage", "--maxdays", str(config.password_expire_days), config.username]
            )

        # Force password change on first login for non-system users
        if not config.system_user:
            self._run_command(["chage", "--lastday", "0", config.username])

        self.logger.info(f"Successfully created user '{config.username}'")

        # Get user info
        if not self.dry_run:
            user_info = pwd.getpwnam(config.username)
            return {
                "username": config.username,
                "uid": user_info.pw_uid,
                "gid": user_info.pw_gid,
                "home": user_info.pw_dir,
                "shell": user_info.pw_shell,
                "groups": config.groups,
                "status": "created",
            }
        return {"username": config.username, "status": "created (dry run)"}

    def delete_user(
        self,
        username: str,
        remove_home: bool = False,
        force: bool = False,
        backup_home: bool = True,
    ) -> dict:
        """
        Delete a user account.

        Args:
            username: Username to delete
            remove_home: Remove user's home directory
            force: Force deletion without confirmation
            backup_home: Backup home directory before deletion

        Returns:
            Dictionary with operation results

        Raises:
            UserManagementError: If deletion fails
        """
        self.validate_username(username)

        if not self.user_exists(username):
            raise UserManagementError(f"User '{username}' does not exist")

        # Get user info before deletion
        user_info = pwd.getpwnam(username)

        # Safety check: prevent deletion of system users
        if user_info.pw_uid < 1000 and not force:
            raise UserManagementError(
                f"User '{username}' appears to be a system user (UID < 1000). "
                "Use --force to override this safety check."
            )

        # Backup home directory if requested
        backup_path = None
        if backup_home and remove_home and Path(user_info.pw_dir).exists():
            backup_dir = Path("/var/backups/deleted_users")
            if not self.dry_run:
                backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"{username}_{timestamp}.tar.gz"

            self._run_command(
                [
                    "tar",
                    "-czf",
                    str(backup_path),
                    "-C",
                    str(Path(user_info.pw_dir).parent),
                    Path(user_info.pw_dir).name,
                ]
            )
            self.logger.info(f"Home directory backed up to: {backup_path}")

        # Kill user's processes
        self._run_command(["pkill", "-u", username], check=False)

        # Build userdel command
        cmd = ["userdel"]
        if remove_home:
            cmd.append("--remove")
        cmd.append(username)

        self._run_command(cmd)

        self.logger.info(f"Successfully deleted user '{username}'")

        return {
            "username": username,
            "uid": user_info.pw_uid,
            "home_removed": remove_home,
            "backup_path": str(backup_path) if backup_path else None,
            "status": "deleted",
        }

    def modify_user(
        self,
        username: str,
        shell: Optional[str] = None,
        add_groups: Optional[list] = None,
        remove_groups: Optional[list] = None,
        new_home: Optional[str] = None,
        move_home: bool = False,
        lock: bool = False,
        unlock: bool = False,
        expire_date: Optional[str] = None,
        new_username: Optional[str] = None,
    ) -> dict:
        """
        Modify an existing user account.

        Args:
            username: Username to modify
            shell: New shell path
            add_groups: Groups to add user to
            remove_groups: Groups to remove user from
            new_home: New home directory path
            move_home: Move contents to new home directory
            lock: Lock the user account
            unlock: Unlock the user account
            expire_date: Account expiration date (YYYY-MM-DD)
            new_username: New username (rename)

        Returns:
            Dictionary with operation results

        Raises:
            UserManagementError: If modification fails
        """
        self.validate_username(username)

        if not self.user_exists(username):
            raise UserManagementError(f"User '{username}' does not exist")

        changes = []

        # Modify shell
        if shell:
            valid_shells = self.get_valid_shells()
            if shell not in valid_shells:
                self.logger.warning(f"Shell '{shell}' not in /etc/shells")
            self._run_command(["usermod", "--shell", shell, username])
            changes.append(f"shell changed to {shell}")

        # Add groups
        if add_groups:
            invalid_groups = [g for g in add_groups if not self.group_exists(g)]
            if invalid_groups:
                raise UserManagementError(
                    f"Groups do not exist: {', '.join(invalid_groups)}"
                )
            self._run_command(
                ["usermod", "--append", "--groups", ",".join(add_groups), username]
            )
            changes.append(f"added to groups: {', '.join(add_groups)}")

        # Remove from groups
        if remove_groups:
            user_info = pwd.getpwnam(username)
            current_groups = [
                g.gr_name for g in grp.getgrall() if username in g.gr_mem
            ]
            new_groups = [g for g in current_groups if g not in remove_groups]
            if new_groups:
                self._run_command(
                    ["usermod", "--groups", ",".join(new_groups), username]
                )
            changes.append(f"removed from groups: {', '.join(remove_groups)}")

        # Change home directory
        if new_home:
            cmd = ["usermod", "--home", new_home]
            if move_home:
                cmd.append("--move-home")
            cmd.append(username)
            self._run_command(cmd)
            changes.append(f"home directory changed to {new_home}")

        # Lock/unlock account
        if lock:
            self._run_command(["usermod", "--lock", username])
            changes.append("account locked")
        elif unlock:
            self._run_command(["usermod", "--unlock", username])
            changes.append("account unlocked")

        # Set expiration date
        if expire_date:
            self._run_command(["usermod", "--expiredate", expire_date, username])
            changes.append(f"expiration date set to {expire_date}")

        # Rename user
        if new_username:
            self.validate_username(new_username)
            if self.user_exists(new_username):
                raise UserManagementError(
                    f"Cannot rename: user '{new_username}' already exists"
                )
            self._run_command(["usermod", "--login", new_username, username])
            changes.append(f"renamed to {new_username}")
            username = new_username

        self.logger.info(f"Successfully modified user '{username}': {', '.join(changes)}")

        return {"username": username, "changes": changes, "status": "modified"}

    def lock_user(self, username: str) -> dict:
        """
        Lock a user account.

        Args:
            username: Username to lock

        Returns:
            Dictionary with operation results
        """
        return self.modify_user(username, lock=True)

    def unlock_user(self, username: str) -> dict:
        """
        Unlock a user account.

        Args:
            username: Username to unlock

        Returns:
            Dictionary with operation results
        """
        return self.modify_user(username, unlock=True)

    def list_users(
        self,
        include_system: bool = False,
        output_format: str = "table",
        show_groups: bool = True,
    ) -> list:
        """
        List all users on the system.

        Args:
            include_system: Include system users (UID < 1000)
            output_format: Output format ('table', 'json', 'csv')
            show_groups: Include group membership

        Returns:
            List of user dictionaries
        """
        users = []

        for user in pwd.getpwall():
            # Filter system users
            if not include_system and user.pw_uid < 1000:
                continue

            user_groups = []
            if show_groups:
                user_groups = [g.gr_name for g in grp.getgrall() if user.pw_name in g.gr_mem]
                # Add primary group
                try:
                    primary_group = grp.getgrgid(user.pw_gid).gr_name
                    if primary_group not in user_groups:
                        user_groups.insert(0, primary_group)
                except KeyError:
                    pass

            # Check if account is locked
            locked = False
            try:
                with open("/etc/shadow", "r") as f:
                    for line in f:
                        parts = line.strip().split(":")
                        if parts[0] == user.pw_name and parts[1].startswith("!"):
                            locked = True
                            break
            except PermissionError:
                pass

            users.append(
                {
                    "username": user.pw_name,
                    "uid": user.pw_uid,
                    "gid": user.pw_gid,
                    "full_name": user.pw_gecos.split(",")[0] if user.pw_gecos else "",
                    "home": user.pw_dir,
                    "shell": user.pw_shell,
                    "groups": user_groups,
                    "locked": locked,
                }
            )

        return users

    def bulk_create_users(self, file_path: str) -> list:
        """
        Create multiple users from a CSV or JSON file.

        CSV format: username,full_name,shell,groups,create_home
        JSON format: [{"username": "...", "full_name": "...", ...}, ...]

        Args:
            file_path: Path to CSV or JSON file

        Returns:
            List of operation results
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise UserManagementError(f"File not found: {file_path}")

        results = []
        users_data = []

        if file_path.suffix.lower() == ".json":
            with open(file_path, "r") as f:
                users_data = json.load(f)
        elif file_path.suffix.lower() == ".csv":
            with open(file_path, "r") as f:
                reader = csv.DictReader(f)
                users_data = list(reader)
        else:
            raise UserManagementError(
                f"Unsupported file format: {file_path.suffix}. Use .csv or .json"
            )

        for user_data in users_data:
            try:
                groups = user_data.get("groups", "")
                if isinstance(groups, str):
                    groups = [g.strip() for g in groups.split(",") if g.strip()]

                config = UserConfig(
                    username=user_data.get("username", ""),
                    full_name=user_data.get("full_name", ""),
                    shell=user_data.get("shell", "/bin/bash"),
                    groups=groups,
                    create_home=user_data.get("create_home", "true").lower() == "true"
                    if isinstance(user_data.get("create_home"), str)
                    else bool(user_data.get("create_home", True)),
                )
                result = self.create_user(config)
                results.append(result)
            except UserManagementError as e:
                self.logger.error(f"Failed to create user: {e}")
                results.append(
                    {
                        "username": user_data.get("username", "unknown"),
                        "status": "failed",
                        "error": str(e),
                    }
                )

        return results


def confirm_action(message: str, force: bool = False) -> bool:
    """
    Prompt user for confirmation.

    Args:
        message: Confirmation message
        force: Skip confirmation if True

    Returns:
        True if confirmed, False otherwise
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
    """
    Format output data.

    Args:
        data: Data to format
        output_format: Format type ('table', 'json', 'csv')

    Returns:
        Formatted string
    """
    if output_format == "json":
        return json.dumps(data, indent=2)

    if output_format == "csv":
        if isinstance(data, list) and data:
            import io

            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
            return output.getvalue()
        return ""

    # Table format
    if isinstance(data, list) and data:
        # Calculate column widths
        headers = list(data[0].keys())
        widths = {h: len(h) for h in headers}
        for row in data:
            for h in headers:
                val = str(row.get(h, ""))
                if isinstance(row.get(h), list):
                    val = ",".join(row.get(h, []))
                widths[h] = max(widths[h], len(val))

        # Build table
        lines = []
        header_line = " | ".join(h.upper().ljust(widths[h]) for h in headers)
        lines.append(header_line)
        lines.append("-" * len(header_line))

        for row in data:
            row_vals = []
            for h in headers:
                val = row.get(h, "")
                if isinstance(val, list):
                    val = ",".join(val)
                row_vals.append(str(val).ljust(widths[h]))
            lines.append(" | ".join(row_vals))

        return "\n".join(lines)

    if isinstance(data, dict):
        return "\n".join(f"{k}: {v}" for k, v in data.items())

    return str(data)


def create_parser() -> argparse.ArgumentParser:
    """Create argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        description="Linux User Account Management Tool",
        epilog="""
Examples:
  Create user:    %(prog)s create --username johndoe --full-name "John Doe"
  Delete user:    %(prog)s delete --username johndoe --remove-home
  Modify user:    %(prog)s modify --username johndoe --add-groups docker
  Lock user:      %(prog)s lock --username johndoe
  Unlock user:    %(prog)s unlock --username johndoe
  List users:     %(prog)s list --format json
  Bulk create:    %(prog)s bulk-create --file users.csv

For more information on a specific command, use: %(prog)s <command> --help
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
        "--format",
        choices=["table", "json", "csv"],
        default="table",
        help="Output format (default: table)",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Create user command
    create_parser = subparsers.add_parser("create", help="Create a new user account")
    create_parser.add_argument(
        "-u", "--username", required=True, help="Username for the new account"
    )
    create_parser.add_argument(
        "-n", "--full-name", default="", help="Full name of the user"
    )
    create_parser.add_argument(
        "-s", "--shell", default="/bin/bash", help="Login shell (default: /bin/bash)"
    )
    create_parser.add_argument(
        "-d", "--home-dir", help="Home directory path (default: /home/<username>)"
    )
    create_parser.add_argument(
        "-g", "--groups", default="", help="Comma-separated list of groups"
    )
    create_parser.add_argument(
        "--system", action="store_true", help="Create a system user"
    )
    create_parser.add_argument(
        "--no-create-home", action="store_true", help="Do not create home directory"
    )
    create_parser.add_argument(
        "--password-expire",
        type=int,
        default=90,
        help="Password expiration in days (default: 90)",
    )
    create_parser.add_argument("--uid", type=int, help="Specific UID to assign")
    create_parser.add_argument("--gid", type=int, help="Specific primary GID to assign")

    # Delete user command
    delete_parser = subparsers.add_parser("delete", help="Delete a user account")
    delete_parser.add_argument(
        "-u", "--username", required=True, help="Username to delete"
    )
    delete_parser.add_argument(
        "-r", "--remove-home", action="store_true", help="Remove home directory"
    )
    delete_parser.add_argument(
        "-f", "--force", action="store_true", help="Force deletion without confirmation"
    )
    delete_parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Do not backup home directory before deletion",
    )

    # Modify user command
    modify_parser = subparsers.add_parser("modify", help="Modify an existing user")
    modify_parser.add_argument(
        "-u", "--username", required=True, help="Username to modify"
    )
    modify_parser.add_argument("-s", "--shell", help="New login shell")
    modify_parser.add_argument(
        "--add-groups", default="", help="Comma-separated list of groups to add"
    )
    modify_parser.add_argument(
        "--remove-groups", default="", help="Comma-separated list of groups to remove"
    )
    modify_parser.add_argument("-d", "--home-dir", help="New home directory")
    modify_parser.add_argument(
        "--move-home",
        action="store_true",
        help="Move home directory contents to new location",
    )
    modify_parser.add_argument(
        "--expire-date", help="Account expiration date (YYYY-MM-DD)"
    )
    modify_parser.add_argument("--rename", help="New username")

    # Lock user command
    lock_parser = subparsers.add_parser("lock", help="Lock a user account")
    lock_parser.add_argument("-u", "--username", required=True, help="Username to lock")

    # Unlock user command
    unlock_parser = subparsers.add_parser("unlock", help="Unlock a user account")
    unlock_parser.add_argument(
        "-u", "--username", required=True, help="Username to unlock"
    )

    # List users command
    list_parser = subparsers.add_parser("list", help="List user accounts")
    list_parser.add_argument(
        "--system-users", action="store_true", help="Include system users"
    )
    list_parser.add_argument(
        "--no-groups", action="store_true", help="Do not show group membership"
    )

    # Bulk create command
    bulk_parser = subparsers.add_parser(
        "bulk-create", help="Create multiple users from file"
    )
    bulk_parser.add_argument(
        "-f", "--file", required=True, help="Path to CSV or JSON file"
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
        manager = UserManager(logger, dry_run=args.dry_run)

        if args.command == "create":
            groups = [g.strip() for g in args.groups.split(",") if g.strip()]
            config = UserConfig(
                username=args.username,
                full_name=args.full_name,
                shell=args.shell,
                home_dir=args.home_dir,
                groups=groups,
                system_user=args.system,
                create_home=not args.no_create_home,
                password_expire_days=args.password_expire,
                uid=args.uid,
                gid=args.gid,
            )
            result = manager.create_user(config)
            print(format_output(result, args.format))

        elif args.command == "delete":
            if not args.force:
                if not confirm_action(
                    f"Are you sure you want to delete user '{args.username}'?"
                ):
                    print("Operation cancelled.")
                    sys.exit(0)
            result = manager.delete_user(
                args.username,
                remove_home=args.remove_home,
                force=args.force,
                backup_home=not args.no_backup,
            )
            print(format_output(result, args.format))

        elif args.command == "modify":
            add_groups = (
                [g.strip() for g in args.add_groups.split(",") if g.strip()]
                if args.add_groups
                else None
            )
            remove_groups = (
                [g.strip() for g in args.remove_groups.split(",") if g.strip()]
                if args.remove_groups
                else None
            )
            result = manager.modify_user(
                args.username,
                shell=args.shell,
                add_groups=add_groups,
                remove_groups=remove_groups,
                new_home=args.home_dir,
                move_home=args.move_home,
                expire_date=args.expire_date,
                new_username=args.rename,
            )
            print(format_output(result, args.format))

        elif args.command == "lock":
            result = manager.lock_user(args.username)
            print(format_output(result, args.format))

        elif args.command == "unlock":
            result = manager.unlock_user(args.username)
            print(format_output(result, args.format))

        elif args.command == "list":
            users = manager.list_users(
                include_system=args.system_users,
                output_format=args.format,
                show_groups=not args.no_groups,
            )
            print(format_output(users, args.format))

        elif args.command == "bulk-create":
            results = manager.bulk_create_users(args.file)
            print(format_output(results, args.format))

    except UserManagementError as e:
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
