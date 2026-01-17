#!/usr/bin/env python3
"""
manage_service.py - System Service Management Tool

A production-quality script for managing Linux system services using systemctl.
Provides start, stop, restart, status, enable, and disable operations with
comprehensive logging, error handling, and safety checks.

Supported Operations:
    - start: Start a stopped service
    - stop: Stop a running service
    - restart: Restart a service (stop then start)
    - status: Check current service status
    - enable: Enable service to start at boot
    - disable: Disable service from starting at boot
    - is-active: Check if service is currently running
    - is-enabled: Check if service is enabled at boot

Example Usage:
    # Check status of a service
    python manage_service.py status nginx

    # Start a service
    python manage_service.py start nginx

    # Stop a service with confirmation bypass
    python manage_service.py stop nginx --yes

    # Restart multiple services
    python manage_service.py restart nginx postgresql redis

    # Enable service at boot
    python manage_service.py enable nginx

    # Check if service is running (useful for scripts)
    python manage_service.py is-active nginx --quiet

    # View service logs
    python manage_service.py status nginx --logs --lines 50

Author: System Administration Toolkit
License: MIT
"""

import argparse
import logging
import subprocess
import sys
import os
from typing import List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum


class ServiceAction(Enum):
    """Enumeration of supported service actions."""
    START = "start"
    STOP = "stop"
    RESTART = "restart"
    STATUS = "status"
    ENABLE = "enable"
    DISABLE = "disable"
    IS_ACTIVE = "is-active"
    IS_ENABLED = "is-enabled"
    RELOAD = "reload"


@dataclass
class ServiceResult:
    """Result of a service operation."""
    service: str
    action: str
    success: bool
    return_code: int
    stdout: str
    stderr: str
    message: str


class ServiceManager:
    """
    Manages Linux system services using systemctl.

    This class provides a safe, well-documented interface for managing
    system services with proper error handling and logging.

    Attributes:
        logger: Logger instance for operation logging
        dry_run: If True, commands are printed but not executed
    """

    # Actions that modify service state and may need confirmation
    DESTRUCTIVE_ACTIONS = {
        ServiceAction.STOP,
        ServiceAction.RESTART,
        ServiceAction.DISABLE,
    }

    def __init__(self, logger: logging.Logger, dry_run: bool = False):
        """
        Initialize the ServiceManager.

        Args:
            logger: Logger instance for operation logging
            dry_run: If True, commands are printed but not executed
        """
        self.logger = logger
        self.dry_run = dry_run
        self._check_systemctl_availability()

    def _check_systemctl_availability(self) -> None:
        """
        Verify that systemctl is available on the system.

        Raises:
            SystemExit: If systemctl is not found
        """
        try:
            result = subprocess.run(
                ["which", "systemctl"],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode != 0:
                self.logger.error("systemctl not found. This script requires systemd.")
                sys.exit(1)
        except subprocess.TimeoutExpired:
            self.logger.error("Timeout while checking for systemctl")
            sys.exit(1)
        except FileNotFoundError:
            self.logger.error("Unable to locate 'which' command")
            sys.exit(1)

    def _run_systemctl(
        self,
        action: str,
        service: str,
        use_sudo: bool = True,
        extra_args: Optional[List[str]] = None
    ) -> Tuple[int, str, str]:
        """
        Execute a systemctl command.

        Args:
            action: The systemctl action (start, stop, etc.)
            service: The service name
            use_sudo: Whether to use sudo for privilege escalation
            extra_args: Additional arguments to pass to systemctl

        Returns:
            Tuple of (return_code, stdout, stderr)
        """
        cmd = []
        if use_sudo and os.geteuid() != 0:
            cmd.append("sudo")

        cmd.extend(["systemctl", action])

        if extra_args:
            cmd.extend(extra_args)

        cmd.append(service)

        self.logger.debug(f"Executing: {' '.join(cmd)}")

        if self.dry_run:
            self.logger.info(f"[DRY RUN] Would execute: {' '.join(cmd)}")
            return 0, f"[DRY RUN] {action} {service}", ""

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return 1, "", f"Command timed out: {' '.join(cmd)}"
        except Exception as e:
            return 1, "", f"Error executing command: {str(e)}"

    def _needs_sudo(self, action: ServiceAction) -> bool:
        """
        Determine if an action requires sudo privileges.

        Args:
            action: The service action to check

        Returns:
            True if sudo is needed, False otherwise
        """
        # Read-only actions don't need sudo
        read_only_actions = {
            ServiceAction.STATUS,
            ServiceAction.IS_ACTIVE,
            ServiceAction.IS_ENABLED,
        }
        return action not in read_only_actions

    def execute_action(
        self,
        action: ServiceAction,
        service: str,
        extra_args: Optional[List[str]] = None
    ) -> ServiceResult:
        """
        Execute a service action.

        Args:
            action: The action to perform
            service: The service name
            extra_args: Additional arguments for the command

        Returns:
            ServiceResult containing the operation outcome
        """
        self.logger.info(f"Executing '{action.value}' on service '{service}'")

        use_sudo = self._needs_sudo(action)
        return_code, stdout, stderr = self._run_systemctl(
            action.value,
            service,
            use_sudo=use_sudo,
            extra_args=extra_args
        )

        success = return_code == 0

        if success:
            message = f"Successfully executed '{action.value}' on '{service}'"
            self.logger.info(message)
        else:
            message = f"Failed to execute '{action.value}' on '{service}': {stderr}"
            self.logger.error(message)

        return ServiceResult(
            service=service,
            action=action.value,
            success=success,
            return_code=return_code,
            stdout=stdout.strip(),
            stderr=stderr.strip(),
            message=message
        )

    def get_service_logs(
        self,
        service: str,
        lines: int = 20,
        follow: bool = False
    ) -> Tuple[int, str, str]:
        """
        Retrieve service logs using journalctl.

        Args:
            service: The service name
            lines: Number of log lines to retrieve
            follow: If True, follow log output

        Returns:
            Tuple of (return_code, stdout, stderr)
        """
        cmd = ["journalctl", "-u", service, "-n", str(lines), "--no-pager"]

        if follow:
            cmd.append("-f")

        self.logger.debug(f"Executing: {' '.join(cmd)}")

        if self.dry_run:
            return 0, f"[DRY RUN] Would show logs for {service}", ""

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30 if not follow else None
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return 1, "", "Log retrieval timed out"
        except Exception as e:
            return 1, "", f"Error retrieving logs: {str(e)}"

    def service_exists(self, service: str) -> bool:
        """
        Check if a service exists on the system.

        Args:
            service: The service name to check

        Returns:
            True if service exists, False otherwise
        """
        cmd = ["systemctl", "cat", service]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.returncode == 0
        except Exception:
            return False


def setup_logging(verbose: bool = False, quiet: bool = False) -> logging.Logger:
    """
    Configure logging based on verbosity settings.

    Args:
        verbose: Enable debug logging
        quiet: Suppress all but error messages

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("manage_service")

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


def confirm_action(service: str, action: str) -> bool:
    """
    Prompt user for confirmation of destructive actions.

    Args:
        service: The service name
        action: The action to be performed

    Returns:
        True if user confirms, False otherwise
    """
    prompt = f"Are you sure you want to {action} '{service}'? [y/N]: "
    try:
        response = input(prompt).strip().lower()
        return response in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()  # Newline for cleaner output
        return False


def parse_arguments() -> argparse.Namespace:
    """
    Parse command-line arguments.

    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        prog="manage_service",
        description="Manage Linux system services using systemctl",
        epilog="""
Examples:
  %(prog)s status nginx                    Check nginx service status
  %(prog)s start nginx                     Start nginx service
  %(prog)s stop nginx --yes                Stop nginx without confirmation
  %(prog)s restart nginx postgresql        Restart multiple services
  %(prog)s enable nginx                    Enable nginx at boot
  %(prog)s status nginx --logs             Show status with recent logs
  %(prog)s is-active nginx --quiet         Check if running (for scripts)
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument(
        "action",
        choices=[a.value for a in ServiceAction],
        help="Action to perform on the service(s)"
    )

    parser.add_argument(
        "services",
        nargs="+",
        help="One or more service names to manage"
    )

    parser.add_argument(
        "-y", "--yes",
        action="store_true",
        help="Skip confirmation prompts for destructive actions"
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose/debug output"
    )

    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress non-error output (useful for scripts)"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them"
    )

    parser.add_argument(
        "--logs",
        action="store_true",
        help="Show service logs (only with 'status' action)"
    )

    parser.add_argument(
        "--lines",
        type=int,
        default=20,
        help="Number of log lines to show (default: 20)"
    )

    parser.add_argument(
        "--no-block",
        action="store_true",
        help="Do not wait for the operation to complete"
    )

    return parser.parse_args()


def main() -> int:
    """
    Main entry point for the service management script.

    Returns:
        Exit code (0 for success, non-zero for failure)
    """
    args = parse_arguments()

    # Validate conflicting options
    if args.verbose and args.quiet:
        print("Error: --verbose and --quiet are mutually exclusive", file=sys.stderr)
        return 1

    logger = setup_logging(verbose=args.verbose, quiet=args.quiet)

    try:
        manager = ServiceManager(logger=logger, dry_run=args.dry_run)
    except SystemExit:
        return 1

    action = ServiceAction(args.action)
    extra_args = []

    if args.no_block:
        extra_args.append("--no-block")

    # Track overall success
    all_success = True
    results: List[ServiceResult] = []

    for service in args.services:
        # Check if service exists
        if not manager.service_exists(service):
            logger.error(f"Service '{service}' does not exist")
            all_success = False
            continue

        # Confirm destructive actions
        if action in ServiceManager.DESTRUCTIVE_ACTIONS and not args.yes:
            if not confirm_action(service, action.value):
                logger.info(f"Skipping {action.value} on '{service}' (cancelled by user)")
                continue

        # Execute the action
        result = manager.execute_action(action, service, extra_args)
        results.append(result)

        if not result.success:
            all_success = False

        # Print output for status and check commands
        if action in (ServiceAction.STATUS, ServiceAction.IS_ACTIVE, ServiceAction.IS_ENABLED):
            if result.stdout and not args.quiet:
                print(result.stdout)

        # Show logs if requested
        if args.logs and action == ServiceAction.STATUS:
            log_code, log_out, log_err = manager.get_service_logs(
                service,
                lines=args.lines
            )
            if log_out and not args.quiet:
                print("\n--- Recent Logs ---")
                print(log_out)

    # Summary for multiple services
    if len(args.services) > 1 and not args.quiet:
        print("\n--- Summary ---")
        for result in results:
            status = "OK" if result.success else "FAILED"
            print(f"  {result.service}: {result.action} - {status}")

    return 0 if all_success else 1


if __name__ == "__main__":
    sys.exit(main())
