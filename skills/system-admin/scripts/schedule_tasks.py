#!/usr/bin/env python3
"""
schedule_tasks.py - Cron Job Management Tool

A production-quality script for managing scheduled tasks using cron jobs.
Provides a user-friendly interface for creating, listing, modifying, and
removing cron jobs with validation and safety checks.

Features:
    - Create new cron jobs with human-readable schedule syntax
    - List existing cron jobs for current or specified user
    - Remove cron jobs by pattern or line number
    - Validate cron expressions before applying
    - Backup crontab before modifications
    - Support for common schedule presets

Cron Expression Format:
    * * * * * command
    | | | | |
    | | | | +-- Day of week (0-7, Sunday = 0 or 7)
    | | | +---- Month (1-12)
    | | +------ Day of month (1-31)
    | +-------- Hour (0-23)
    +---------- Minute (0-59)

Schedule Presets:
    @hourly    - Run once per hour (0 * * * *)
    @daily     - Run once per day at midnight (0 0 * * *)
    @weekly    - Run once per week on Sunday (0 0 * * 0)
    @monthly   - Run once per month on the 1st (0 0 1 * *)
    @yearly    - Run once per year on Jan 1st (0 0 1 1 *)
    @reboot    - Run at system startup

Example Usage:
    # List current user's cron jobs
    python schedule_tasks.py list

    # List root's cron jobs
    python schedule_tasks.py list --user root

    # Add a cron job running every hour
    python schedule_tasks.py add --schedule "@hourly" --command "/path/to/script.sh"

    # Add a job running at 2:30 AM daily
    python schedule_tasks.py add --schedule "30 2 * * *" --command "/path/to/backup.sh"

    # Add a job with human-readable schedule
    python schedule_tasks.py add --every "day" --at "03:00" --command "/path/to/script.sh"

    # Add a job running every 5 minutes
    python schedule_tasks.py add --every "5 minutes" --command "/path/to/check.sh"

    # Remove a cron job by pattern
    python schedule_tasks.py remove --pattern "backup.sh"

    # Remove a cron job by line number (from list output)
    python schedule_tasks.py remove --line 3

    # Backup current crontab
    python schedule_tasks.py backup --output /path/to/backup.txt

    # Validate a cron expression
    python schedule_tasks.py validate --schedule "30 2 * * *"

Author: System Administration Toolkit
License: MIT
"""

import argparse
import logging
import subprocess
import sys
import os
import re
import tempfile
import shutil
from typing import List, Tuple, Optional, Dict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class CronJob:
    """Represents a cron job entry."""
    line_number: int
    schedule: str
    command: str
    is_comment: bool = False
    is_special: bool = False  # @reboot, @hourly, etc.
    raw_line: str = ""


class CronExpressionValidator:
    """
    Validates cron expressions for correctness.

    Supports both standard 5-field cron expressions and special
    schedule strings like @hourly, @daily, etc.
    """

    SPECIAL_SCHEDULES = {
        "@reboot": "Run once at startup",
        "@yearly": "Run once a year (0 0 1 1 *)",
        "@annually": "Same as @yearly",
        "@monthly": "Run once a month (0 0 1 * *)",
        "@weekly": "Run once a week (0 0 * * 0)",
        "@daily": "Run once a day (0 0 * * *)",
        "@midnight": "Same as @daily",
        "@hourly": "Run once an hour (0 * * * *)",
    }

    FIELD_RANGES = [
        (0, 59, "minute"),      # Minute
        (0, 23, "hour"),        # Hour
        (1, 31, "day of month"),  # Day of month
        (1, 12, "month"),       # Month
        (0, 7, "day of week"),  # Day of week (0 and 7 = Sunday)
    ]

    @classmethod
    def validate(cls, expression: str) -> Tuple[bool, str]:
        """
        Validate a cron expression.

        Args:
            expression: The cron expression to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        expression = expression.strip()

        # Check for special schedules
        if expression.startswith("@"):
            if expression.lower() in cls.SPECIAL_SCHEDULES:
                return True, ""
            return False, f"Unknown special schedule: {expression}"

        # Split into fields
        fields = expression.split()

        if len(fields) < 5:
            return False, f"Expected 5 fields, got {len(fields)}"

        # Validate each field
        for i, (field, (min_val, max_val, name)) in enumerate(
            zip(fields[:5], cls.FIELD_RANGES)
        ):
            valid, error = cls._validate_field(field, min_val, max_val, name)
            if not valid:
                return False, error

        return True, ""

    @classmethod
    def _validate_field(
        cls,
        field: str,
        min_val: int,
        max_val: int,
        name: str
    ) -> Tuple[bool, str]:
        """
        Validate a single cron field.

        Args:
            field: The field value to validate
            min_val: Minimum allowed value
            max_val: Maximum allowed value
            name: Field name for error messages

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Handle wildcards
        if field == "*":
            return True, ""

        # Handle step values (*/5, 1-10/2, etc.)
        if "/" in field:
            parts = field.split("/")
            if len(parts) != 2:
                return False, f"Invalid step syntax in {name}: {field}"
            base, step = parts
            if not step.isdigit() or int(step) == 0:
                return False, f"Invalid step value in {name}: {step}"
            field = base
            if field == "*":
                return True, ""

        # Handle ranges (1-5)
        if "-" in field:
            parts = field.split("-")
            if len(parts) != 2:
                return False, f"Invalid range syntax in {name}: {field}"
            try:
                start, end = int(parts[0]), int(parts[1])
                if start > end:
                    return False, f"Invalid range in {name}: start > end"
                if start < min_val or end > max_val:
                    return False, f"Range out of bounds in {name}: {field}"
            except ValueError:
                return False, f"Invalid range values in {name}: {field}"
            return True, ""

        # Handle lists (1,5,10)
        if "," in field:
            for part in field.split(","):
                valid, error = cls._validate_field(part, min_val, max_val, name)
                if not valid:
                    return False, error
            return True, ""

        # Handle single values
        try:
            value = int(field)
            if value < min_val or value > max_val:
                return False, f"Value out of range in {name}: {value} (must be {min_val}-{max_val})"
        except ValueError:
            return False, f"Invalid value in {name}: {field}"

        return True, ""


class CronManager:
    """
    Manages cron jobs with safety checks and backups.

    Provides methods for listing, adding, and removing cron jobs
    with proper error handling and validation.
    """

    def __init__(
        self,
        logger: logging.Logger,
        user: Optional[str] = None,
        dry_run: bool = False
    ):
        """
        Initialize the CronManager.

        Args:
            logger: Logger instance for operation logging
            user: Target user for crontab operations (None = current user)
            dry_run: If True, commands are printed but not executed
        """
        self.logger = logger
        self.user = user
        self.dry_run = dry_run
        self._check_crontab_availability()

    def _check_crontab_availability(self) -> None:
        """
        Verify that crontab is available on the system.

        Raises:
            SystemExit: If crontab is not found
        """
        if not shutil.which("crontab"):
            self.logger.error("crontab command not found. Is cron installed?")
            sys.exit(1)

    def _get_crontab_cmd(self, action: str = "-l") -> List[str]:
        """
        Build crontab command with optional user specification.

        Args:
            action: Crontab action flag (-l, -r, etc.)

        Returns:
            Command list
        """
        cmd = ["crontab"]
        if self.user and os.geteuid() == 0:
            cmd.extend(["-u", self.user])
        cmd.append(action)
        return cmd

    def list_jobs(self) -> List[CronJob]:
        """
        List all cron jobs for the target user.

        Returns:
            List of CronJob objects
        """
        cmd = self._get_crontab_cmd("-l")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                if "no crontab for" in result.stderr:
                    self.logger.info("No crontab exists for this user")
                    return []
                self.logger.error(f"Failed to list crontab: {result.stderr}")
                return []

            return self._parse_crontab(result.stdout)

        except subprocess.TimeoutExpired:
            self.logger.error("Timeout while listing crontab")
            return []
        except Exception as e:
            self.logger.error(f"Error listing crontab: {e}")
            return []

    def _parse_crontab(self, content: str) -> List[CronJob]:
        """
        Parse crontab content into CronJob objects.

        Args:
            content: Raw crontab content

        Returns:
            List of CronJob objects
        """
        jobs = []
        for i, line in enumerate(content.strip().split("\n"), 1):
            line = line.strip()

            if not line:
                continue

            if line.startswith("#"):
                jobs.append(CronJob(
                    line_number=i,
                    schedule="",
                    command=line,
                    is_comment=True,
                    raw_line=line
                ))
                continue

            # Handle special schedules (@reboot, @hourly, etc.)
            if line.startswith("@"):
                parts = line.split(None, 1)
                schedule = parts[0]
                command = parts[1] if len(parts) > 1 else ""
                jobs.append(CronJob(
                    line_number=i,
                    schedule=schedule,
                    command=command,
                    is_special=True,
                    raw_line=line
                ))
                continue

            # Handle standard cron expressions
            parts = line.split(None, 5)
            if len(parts) >= 6:
                schedule = " ".join(parts[:5])
                command = parts[5]
                jobs.append(CronJob(
                    line_number=i,
                    schedule=schedule,
                    command=command,
                    raw_line=line
                ))
            else:
                # Malformed line, treat as comment
                jobs.append(CronJob(
                    line_number=i,
                    schedule="",
                    command=line,
                    is_comment=True,
                    raw_line=line
                ))

        return jobs

    def backup_crontab(self, output_path: Optional[str] = None) -> Optional[str]:
        """
        Backup current crontab to a file.

        Args:
            output_path: Path for backup file (auto-generated if None)

        Returns:
            Path to backup file or None if backup failed
        """
        cmd = self._get_crontab_cmd("-l")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                if "no crontab for" in result.stderr:
                    self.logger.info("No crontab to backup")
                    return None
                self.logger.error(f"Failed to read crontab: {result.stderr}")
                return None

            if not output_path:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                user = self.user or os.environ.get("USER", "unknown")
                output_path = f"/tmp/crontab_backup_{user}_{timestamp}.txt"

            if self.dry_run:
                self.logger.info(f"[DRY RUN] Would backup crontab to: {output_path}")
                return output_path

            with open(output_path, "w") as f:
                f.write(result.stdout)

            self.logger.info(f"Crontab backed up to: {output_path}")
            return output_path

        except Exception as e:
            self.logger.error(f"Failed to backup crontab: {e}")
            return None

    def add_job(self, schedule: str, command: str, comment: str = "") -> bool:
        """
        Add a new cron job.

        Args:
            schedule: Cron schedule expression
            command: Command to execute
            comment: Optional comment to add before the job

        Returns:
            True if successful, False otherwise
        """
        # Validate schedule
        valid, error = CronExpressionValidator.validate(schedule)
        if not valid:
            self.logger.error(f"Invalid cron expression: {error}")
            return False

        # Get current crontab
        cmd = self._get_crontab_cmd("-l")
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            current_crontab = result.stdout if result.returncode == 0 else ""
        except Exception as e:
            self.logger.error(f"Failed to read current crontab: {e}")
            return False

        # Build new crontab
        new_entry = f"{schedule} {command}"
        if comment:
            new_entry = f"# {comment}\n{new_entry}"

        new_crontab = current_crontab.rstrip() + "\n" + new_entry + "\n"

        if self.dry_run:
            self.logger.info(f"[DRY RUN] Would add cron job: {schedule} {command}")
            return True

        # Backup before modifying
        self.backup_crontab()

        # Write new crontab
        return self._write_crontab(new_crontab)

    def remove_job(
        self,
        pattern: Optional[str] = None,
        line_number: Optional[int] = None
    ) -> bool:
        """
        Remove a cron job by pattern or line number.

        Args:
            pattern: Pattern to match in the command
            line_number: Line number to remove

        Returns:
            True if successful, False otherwise
        """
        if not pattern and not line_number:
            self.logger.error("Must specify either pattern or line number")
            return False

        jobs = self.list_jobs()
        if not jobs:
            self.logger.error("No cron jobs found")
            return False

        # Find jobs to remove
        jobs_to_remove = []

        for job in jobs:
            if line_number and job.line_number == line_number:
                jobs_to_remove.append(job)
            elif pattern and pattern in job.raw_line:
                jobs_to_remove.append(job)

        if not jobs_to_remove:
            self.logger.error("No matching jobs found")
            return False

        self.logger.info(f"Found {len(jobs_to_remove)} job(s) to remove")

        if self.dry_run:
            for job in jobs_to_remove:
                self.logger.info(f"[DRY RUN] Would remove: {job.raw_line}")
            return True

        # Backup before modifying
        self.backup_crontab()

        # Build new crontab without removed jobs
        lines_to_remove = {job.line_number for job in jobs_to_remove}

        cmd = self._get_crontab_cmd("-l")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode != 0:
            self.logger.error("Failed to read crontab")
            return False

        new_lines = []
        for i, line in enumerate(result.stdout.split("\n"), 1):
            if i not in lines_to_remove:
                new_lines.append(line)

        new_crontab = "\n".join(new_lines)

        return self._write_crontab(new_crontab)

    def _write_crontab(self, content: str) -> bool:
        """
        Write new crontab content.

        Args:
            content: New crontab content

        Returns:
            True if successful, False otherwise
        """
        try:
            # Write to temporary file
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".cron",
                delete=False
            ) as f:
                f.write(content)
                temp_path = f.name

            # Install new crontab
            cmd = ["crontab"]
            if self.user and os.geteuid() == 0:
                cmd.extend(["-u", self.user])
            cmd.append(temp_path)

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            os.unlink(temp_path)

            if result.returncode != 0:
                self.logger.error(f"Failed to install crontab: {result.stderr}")
                return False

            self.logger.info("Crontab updated successfully")
            return True

        except Exception as e:
            self.logger.error(f"Failed to write crontab: {e}")
            return False


def parse_human_schedule(every: str, at: Optional[str] = None) -> Optional[str]:
    """
    Convert human-readable schedule to cron expression.

    Args:
        every: Frequency (e.g., "day", "hour", "5 minutes")
        at: Time for daily/weekly schedules (e.g., "14:30")

    Returns:
        Cron expression or None if invalid
    """
    every = every.lower().strip()

    # Handle "X minutes/hours" format
    match = re.match(r"(\d+)\s*(minute|minutes|min|hour|hours|hr)", every)
    if match:
        value = int(match.group(1))
        unit = match.group(2)

        if unit.startswith("min"):
            if value < 1 or value > 59:
                return None
            return f"*/{value} * * * *"
        elif unit.startswith("hour") or unit.startswith("hr"):
            if value < 1 or value > 23:
                return None
            return f"0 */{value} * * *"

    # Handle simple frequencies
    if every in ("minute", "every minute"):
        return "* * * * *"
    elif every in ("hour", "hourly", "every hour"):
        return "@hourly"
    elif every in ("day", "daily", "every day"):
        if at:
            try:
                hour, minute = map(int, at.split(":"))
                return f"{minute} {hour} * * *"
            except ValueError:
                return None
        return "@daily"
    elif every in ("week", "weekly", "every week"):
        if at:
            try:
                hour, minute = map(int, at.split(":"))
                return f"{minute} {hour} * * 0"
            except ValueError:
                return None
        return "@weekly"
    elif every in ("month", "monthly", "every month"):
        if at:
            try:
                hour, minute = map(int, at.split(":"))
                return f"{minute} {hour} 1 * *"
            except ValueError:
                return None
        return "@monthly"
    elif every in ("year", "yearly", "annually", "every year"):
        return "@yearly"
    elif every == "reboot":
        return "@reboot"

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
    logger = logging.getLogger("schedule_tasks")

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


def confirm_action(action: str, details: str = "") -> bool:
    """
    Prompt user for confirmation.

    Args:
        action: The action to be performed
        details: Additional details about the action

    Returns:
        True if user confirms, False otherwise
    """
    prompt = f"Are you sure you want to {action}"
    if details:
        prompt += f" ({details})"
    prompt += "? [y/N]: "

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
        prog="schedule_tasks",
        description="Manage cron jobs for task scheduling",
        epilog="""
Examples:
  %(prog)s list                                    List all cron jobs
  %(prog)s list --user www-data                    List jobs for specific user
  %(prog)s add --schedule "@hourly" --command "/path/to/script.sh"
  %(prog)s add --schedule "30 2 * * *" --command "/path/to/backup.sh"
  %(prog)s add --every "day" --at "03:00" --command "/path/to/script.sh"
  %(prog)s add --every "5 minutes" --command "/path/to/check.sh"
  %(prog)s remove --pattern "backup.sh"            Remove by pattern match
  %(prog)s remove --line 3                         Remove by line number
  %(prog)s backup --output /path/to/backup.txt     Backup crontab
  %(prog)s validate --schedule "30 2 * * *"        Validate cron expression

Schedule Presets:
  @hourly    - Run once per hour
  @daily     - Run once per day at midnight
  @weekly    - Run once per week on Sunday
  @monthly   - Run once per month on the 1st
  @yearly    - Run once per year on Jan 1st
  @reboot    - Run at system startup
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="action", help="Action to perform")

    # List subcommand
    list_parser = subparsers.add_parser("list", help="List cron jobs")
    list_parser.add_argument(
        "--user",
        help="User whose crontab to list (requires root)"
    )

    # Add subcommand
    add_parser = subparsers.add_parser("add", help="Add a new cron job")
    add_parser.add_argument(
        "--schedule",
        help="Cron schedule expression (e.g., '30 2 * * *' or '@hourly')"
    )
    add_parser.add_argument(
        "--every",
        help="Human-readable frequency (e.g., 'day', 'hour', '5 minutes')"
    )
    add_parser.add_argument(
        "--at",
        help="Time for daily/weekly jobs (e.g., '14:30')"
    )
    add_parser.add_argument(
        "--command", "-c",
        required=True,
        help="Command to execute"
    )
    add_parser.add_argument(
        "--comment",
        help="Comment to add before the cron job"
    )
    add_parser.add_argument(
        "--user",
        help="User whose crontab to modify (requires root)"
    )

    # Remove subcommand
    remove_parser = subparsers.add_parser("remove", help="Remove a cron job")
    remove_parser.add_argument(
        "--pattern",
        help="Pattern to match in the cron job"
    )
    remove_parser.add_argument(
        "--line",
        type=int,
        help="Line number to remove (from list output)"
    )
    remove_parser.add_argument(
        "--user",
        help="User whose crontab to modify (requires root)"
    )
    remove_parser.add_argument(
        "-y", "--yes",
        action="store_true",
        help="Skip confirmation prompt"
    )

    # Backup subcommand
    backup_parser = subparsers.add_parser("backup", help="Backup crontab")
    backup_parser.add_argument(
        "--output", "-o",
        help="Output file path (auto-generated if not specified)"
    )
    backup_parser.add_argument(
        "--user",
        help="User whose crontab to backup (requires root)"
    )

    # Validate subcommand
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate a cron expression"
    )
    validate_parser.add_argument(
        "--schedule", "-s",
        required=True,
        help="Cron schedule expression to validate"
    )

    # Common arguments
    for p in [parser, list_parser, add_parser, remove_parser, backup_parser]:
        p.add_argument(
            "-v", "--verbose",
            action="store_true",
            help="Enable verbose output"
        )
        p.add_argument(
            "-q", "--quiet",
            action="store_true",
            help="Suppress non-error output"
        )
        p.add_argument(
            "--dry-run",
            action="store_true",
            help="Print actions without executing"
        )

    return parser.parse_args()


def main() -> int:
    """
    Main entry point for the cron management script.

    Returns:
        Exit code (0 for success, non-zero for failure)
    """
    args = parse_arguments()

    if not args.action:
        print("Error: No action specified. Use --help for usage.", file=sys.stderr)
        return 1

    # Get logging settings with defaults
    verbose = getattr(args, "verbose", False)
    quiet = getattr(args, "quiet", False)
    dry_run = getattr(args, "dry_run", False)

    if verbose and quiet:
        print("Error: --verbose and --quiet are mutually exclusive", file=sys.stderr)
        return 1

    logger = setup_logging(verbose=verbose, quiet=quiet)

    # Handle validate action (doesn't need CronManager)
    if args.action == "validate":
        valid, error = CronExpressionValidator.validate(args.schedule)
        if valid:
            print(f"Valid cron expression: {args.schedule}")
            return 0
        else:
            print(f"Invalid cron expression: {error}")
            return 1

    # Initialize CronManager
    user = getattr(args, "user", None)
    manager = CronManager(logger=logger, user=user, dry_run=dry_run)

    if args.action == "list":
        jobs = manager.list_jobs()
        if not jobs:
            if not quiet:
                print("No cron jobs found")
            return 0

        if not quiet:
            print(f"Cron jobs for {user or 'current user'}:")
            print("-" * 60)

        for job in jobs:
            if job.is_comment:
                print(f"  {job.line_number:3}: {job.raw_line}")
            else:
                print(f"  {job.line_number:3}: {job.schedule:20} | {job.command}")

        return 0

    elif args.action == "add":
        # Determine schedule
        if args.schedule:
            schedule = args.schedule
        elif args.every:
            schedule = parse_human_schedule(args.every, args.at)
            if not schedule:
                logger.error(f"Could not parse schedule: every='{args.every}', at='{args.at}'")
                return 1
        else:
            logger.error("Must specify either --schedule or --every")
            return 1

        success = manager.add_job(
            schedule=schedule,
            command=args.command,
            comment=args.comment or ""
        )
        return 0 if success else 1

    elif args.action == "remove":
        if not args.pattern and not args.line:
            logger.error("Must specify either --pattern or --line")
            return 1

        # Confirm removal
        if not args.yes and not dry_run:
            details = args.pattern or f"line {args.line}"
            if not confirm_action("remove cron job", details):
                logger.info("Operation cancelled")
                return 0

        success = manager.remove_job(
            pattern=args.pattern,
            line_number=args.line
        )
        return 0 if success else 1

    elif args.action == "backup":
        result = manager.backup_crontab(output_path=args.output)
        return 0 if result else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
