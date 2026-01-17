#!/usr/bin/env python3
"""
log_rotation.py - Production-grade log rotation management utility.

This script provides comprehensive log rotation functionality for Linux systems,
including custom rotation policies, compression, and integration with system logrotate.

Features:
    - Create and manage logrotate configuration files
    - Custom rotation policies (size-based, time-based)
    - Multiple compression formats (gzip, bzip2, xz)
    - Log rotation preview and testing
    - Direct log rotation without logrotate
    - Log cleanup and archival
    - Comprehensive logging and reporting

Security Considerations:
    - Configuration files are validated before application
    - Secure file permissions on rotated logs
    - No shell injection vulnerabilities
    - Proper handling of sensitive log files

Example Usage:
    # List current logrotate configurations
    ./log_rotation.py list

    # Show status of log files
    ./log_rotation.py status

    # Create a new rotation policy for a log file
    ./log_rotation.py create /var/log/myapp.log --rotate 7 --size 10M --compress gzip

    # Create rotation policy for a directory of logs
    ./log_rotation.py create "/var/log/myapp/*.log" --rotate 30 --daily

    # Test a rotation configuration (dry-run)
    ./log_rotation.py test /etc/logrotate.d/myapp

    # Force rotation of a specific log
    ./log_rotation.py rotate /var/log/myapp.log

    # Clean up old rotated logs
    ./log_rotation.py cleanup /var/log/myapp --older-than 90

    # Archive logs to a backup location
    ./log_rotation.py archive /var/log/myapp --dest /backup/logs

Author: System Administration Toolkit
License: MIT
"""

import argparse
import datetime
import gzip
import bz2
import lzma
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable


class CompressionType(Enum):
    """Supported compression types for rotated logs."""
    NONE = ("", None)
    GZIP = ("gz", "gzip")
    BZIP2 = ("bz2", "bzip2")
    XZ = ("xz", "xz")


class RotationInterval(Enum):
    """Log rotation intervals."""
    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


@dataclass
class RotationPolicy:
    """Configuration for log rotation policy."""
    path: str
    rotate_count: int = 7
    size: Optional[str] = None  # e.g., "10M", "100K", "1G"
    interval: Optional[RotationInterval] = None
    compress: CompressionType = CompressionType.GZIP
    delay_compress: bool = True
    missing_ok: bool = True
    not_if_empty: bool = True
    create_mode: str = "0644"
    create_owner: Optional[str] = None
    create_group: Optional[str] = None
    pre_rotate_script: Optional[str] = None
    post_rotate_script: Optional[str] = None
    copy_truncate: bool = False
    date_ext: bool = True
    date_format: str = "-%Y%m%d"
    mail_address: Optional[str] = None
    max_age: Optional[int] = None  # days

    def to_logrotate_config(self) -> str:
        """Generate logrotate configuration from this policy."""
        lines = [f"{self.path} {{"]

        if self.interval:
            lines.append(f"    {self.interval.value}")

        if self.size:
            lines.append(f"    size {self.size}")

        lines.append(f"    rotate {self.rotate_count}")

        if self.compress != CompressionType.NONE:
            lines.append("    compress")
            if self.compress == CompressionType.BZIP2:
                lines.append("    compresscmd /usr/bin/bzip2")
                lines.append("    uncompresscmd /usr/bin/bunzip2")
                lines.append("    compressext .bz2")
            elif self.compress == CompressionType.XZ:
                lines.append("    compresscmd /usr/bin/xz")
                lines.append("    uncompresscmd /usr/bin/unxz")
                lines.append("    compressext .xz")

            if self.delay_compress:
                lines.append("    delaycompress")

        if self.missing_ok:
            lines.append("    missingok")

        if self.not_if_empty:
            lines.append("    notifempty")

        if self.copy_truncate:
            lines.append("    copytruncate")

        if self.date_ext:
            lines.append("    dateext")
            lines.append(f"    dateformat {self.date_format}")

        if self.create_owner and self.create_group:
            lines.append(f"    create {self.create_mode} {self.create_owner} {self.create_group}")
        else:
            lines.append(f"    create {self.create_mode}")

        if self.max_age:
            lines.append(f"    maxage {self.max_age}")

        if self.mail_address:
            lines.append(f"    mail {self.mail_address}")

        if self.pre_rotate_script:
            lines.append("    prerotate")
            lines.append(f"        {self.pre_rotate_script}")
            lines.append("    endscript")

        if self.post_rotate_script:
            lines.append("    postrotate")
            lines.append(f"        {self.post_rotate_script}")
            lines.append("    endscript")

        lines.append("}")

        return "\n".join(lines)


@dataclass
class LogStatus:
    """Status information for a log file."""
    path: str
    exists: bool
    size_bytes: int = 0
    size_human: str = "0 B"
    last_modified: Optional[datetime.datetime] = None
    rotated_count: int = 0
    rotated_files: List[str] = field(default_factory=list)
    total_rotated_size: int = 0


class LogRotationManager:
    """
    Production-grade log rotation management system.

    This class provides methods for managing log rotation policies,
    rotating logs, and cleaning up old log files.
    """

    LOGROTATE_CONF_DIR = "/etc/logrotate.d"
    LOGROTATE_STATUS_FILE = "/var/lib/logrotate/status"

    def __init__(self, dry_run: bool = False, verbose: bool = False):
        """
        Initialize the log rotation manager.

        Args:
            dry_run: If True, simulate operations without making changes
            verbose: If True, enable verbose logging
        """
        self.dry_run = dry_run
        self.verbose = verbose
        self._setup_logging()

    def _setup_logging(self) -> None:
        """Configure logging with appropriate format and level."""
        log_level = logging.DEBUG if self.verbose else logging.INFO
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        self.logger = logging.getLogger(__name__)

    def _check_root(self) -> bool:
        """Check if running as root."""
        return os.geteuid() == 0

    def _require_root(self, operation: str) -> None:
        """Raise an error if not running as root."""
        if not self._check_root():
            raise PermissionError(
                f"Operation '{operation}' requires root privileges. "
                f"Please run with sudo."
            )

    def _human_readable_size(self, size_bytes: int) -> str:
        """Convert bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} PB"

    def _parse_size(self, size_str: str) -> int:
        """Parse size string (e.g., '10M') to bytes."""
        match = re.match(r'^(\d+(?:\.\d+)?)\s*([KMGT]?)B?$', size_str.upper())
        if not match:
            raise ValueError(f"Invalid size format: {size_str}")

        value = float(match.group(1))
        unit = match.group(2)

        multipliers = {'': 1, 'K': 1024, 'M': 1024**2, 'G': 1024**3, 'T': 1024**4}
        return int(value * multipliers.get(unit, 1))

    def _run_command(
        self,
        cmd: List[str],
        capture_output: bool = True,
        check: bool = True
    ) -> subprocess.CompletedProcess:
        """Execute a command safely with proper error handling."""
        self.logger.debug(f"Executing: {' '.join(cmd)}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would execute: {' '.join(cmd)}")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        try:
            result = subprocess.run(
                cmd,
                capture_output=capture_output,
                check=check,
                text=False
            )
            return result
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Command failed: {' '.join(cmd)}")
            if e.stderr:
                self.logger.error(f"Error: {e.stderr.decode('utf-8', errors='replace')}")
            raise

    def list_configurations(self) -> List[Dict[str, Any]]:
        """
        List all logrotate configurations.

        Returns:
            List of configuration dictionaries
        """
        configs = []
        conf_dir = Path(self.LOGROTATE_CONF_DIR)

        if not conf_dir.exists():
            self.logger.warning(f"Logrotate config directory not found: {conf_dir}")
            return configs

        for conf_file in conf_dir.iterdir():
            if conf_file.is_file():
                try:
                    content = conf_file.read_text()
                    # Extract log paths from the configuration
                    paths = re.findall(r'^([^\s{]+(?:\s+[^\s{]+)*)\s*\{', content, re.MULTILINE)

                    configs.append({
                        "file": str(conf_file),
                        "name": conf_file.name,
                        "paths": [p.strip() for p in paths],
                        "content": content
                    })
                except Exception as e:
                    self.logger.warning(f"Error reading {conf_file}: {e}")

        return configs

    def get_log_status(self, log_path: str) -> LogStatus:
        """
        Get status information for a log file.

        Args:
            log_path: Path to the log file

        Returns:
            LogStatus object with file information
        """
        path = Path(log_path)
        status = LogStatus(path=str(path), exists=path.exists())

        if path.exists():
            stat = path.stat()
            status.size_bytes = stat.st_size
            status.size_human = self._human_readable_size(stat.st_size)
            status.last_modified = datetime.datetime.fromtimestamp(stat.st_mtime)

        # Find rotated versions
        parent = path.parent
        base_name = path.name

        rotated_patterns = [
            f"{base_name}.*",
            f"{base_name}-*",
        ]

        rotated_files = []
        total_size = 0

        for pattern in rotated_patterns:
            for rotated in parent.glob(pattern):
                if rotated != path and rotated.is_file():
                    rotated_files.append(str(rotated))
                    total_size += rotated.stat().st_size

        status.rotated_files = sorted(rotated_files)
        status.rotated_count = len(rotated_files)
        status.total_rotated_size = total_size

        return status

    def create_policy(
        self,
        log_path: str,
        name: Optional[str] = None,
        **kwargs
    ) -> str:
        """
        Create a new logrotate configuration.

        Args:
            log_path: Path or glob pattern for log files
            name: Configuration file name (auto-generated if not specified)
            **kwargs: Policy options (see RotationPolicy)

        Returns:
            Path to the created configuration file
        """
        self._require_root("create logrotate configuration")

        # Create policy
        policy = RotationPolicy(path=log_path, **kwargs)

        # Generate configuration
        config_content = policy.to_logrotate_config()

        # Determine config file name
        if name is None:
            # Generate from path
            name = Path(log_path.replace("*", "").replace("/", "_")).stem
            name = re.sub(r'[^a-zA-Z0-9_-]', '', name)
            if not name:
                name = "custom_logs"

        config_path = Path(self.LOGROTATE_CONF_DIR) / name

        self.logger.info(f"Creating logrotate configuration: {config_path}")
        self.logger.debug(f"Configuration:\n{config_content}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would create configuration:\n{config_content}")
            return str(config_path)

        # Check if configuration already exists
        if config_path.exists():
            self.logger.warning(f"Configuration already exists: {config_path}")
            response = input("Overwrite? (yes/no): ")
            if response.lower() != 'yes':
                raise ValueError("Configuration not created - file exists")

        # Write configuration
        config_path.write_text(config_content)
        os.chmod(config_path, 0o644)

        self.logger.info(f"Created logrotate configuration: {config_path}")

        # Validate configuration
        self.test_configuration(str(config_path))

        return str(config_path)

    def delete_policy(self, name: str) -> bool:
        """
        Delete a logrotate configuration.

        Args:
            name: Configuration file name

        Returns:
            True if deleted successfully
        """
        self._require_root("delete logrotate configuration")

        config_path = Path(self.LOGROTATE_CONF_DIR) / name

        if not config_path.exists():
            raise ValueError(f"Configuration not found: {config_path}")

        self.logger.info(f"Deleting logrotate configuration: {config_path}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would delete: {config_path}")
            return True

        config_path.unlink()
        self.logger.info(f"Deleted: {config_path}")

        return True

    def test_configuration(self, config_path: str) -> bool:
        """
        Test a logrotate configuration for errors.

        Args:
            config_path: Path to the configuration file

        Returns:
            True if configuration is valid
        """
        path = Path(config_path)

        if not path.exists():
            raise ValueError(f"Configuration file not found: {config_path}")

        self.logger.info(f"Testing logrotate configuration: {config_path}")

        cmd = ["logrotate", "-d", str(path)]

        try:
            result = self._run_command(cmd, check=False)
            output = result.stderr.decode() if result.stderr else ""

            if result.returncode != 0:
                self.logger.error(f"Configuration test failed:\n{output}")
                return False

            # Check for error messages in debug output
            if "error:" in output.lower():
                self.logger.warning(f"Configuration has warnings:\n{output}")
                return False

            self.logger.info("Configuration test passed")
            return True

        except FileNotFoundError:
            self.logger.error("logrotate command not found. Is it installed?")
            return False

    def force_rotate(self, log_path: str, config_path: Optional[str] = None) -> bool:
        """
        Force rotation of a specific log file.

        Args:
            log_path: Path to the log file to rotate
            config_path: Path to configuration file (optional)

        Returns:
            True if rotation succeeded
        """
        self._require_root("force log rotation")

        log_file = Path(log_path)

        if not log_file.exists():
            raise ValueError(f"Log file not found: {log_path}")

        self.logger.info(f"Forcing rotation of: {log_path}")

        if config_path:
            # Use provided configuration
            cmd = ["logrotate", "-f", config_path]
        else:
            # Find configuration that includes this log
            configs = self.list_configurations()
            matching_config = None

            for config in configs:
                for path_pattern in config["paths"]:
                    if log_file.match(path_pattern.replace("/", "")):
                        matching_config = config["file"]
                        break

            if matching_config:
                cmd = ["logrotate", "-f", matching_config]
            else:
                # Perform manual rotation
                return self._manual_rotate(log_file)

        try:
            self._run_command(cmd)
            self.logger.info(f"Successfully rotated: {log_path}")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Rotation failed: {e}")
            return False

    def _manual_rotate(
        self,
        log_file: Path,
        compress: CompressionType = CompressionType.GZIP
    ) -> bool:
        """
        Manually rotate a log file without using logrotate.

        Args:
            log_file: Path to the log file
            compress: Compression to apply

        Returns:
            True if successful
        """
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        rotated_name = f"{log_file.name}.{timestamp}"
        rotated_path = log_file.parent / rotated_name

        self.logger.info(f"Performing manual rotation: {log_file} -> {rotated_path}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would rotate {log_file}")
            return True

        # Rotate the log file
        shutil.copy2(log_file, rotated_path)

        # Truncate original
        with open(log_file, 'w') as f:
            pass

        # Compress if requested
        if compress != CompressionType.NONE:
            self._compress_file(rotated_path, compress)

        self.logger.info(f"Manual rotation completed: {rotated_path}")
        return True

    def _compress_file(self, file_path: Path, compression: CompressionType) -> Path:
        """Compress a file using the specified compression."""
        ext = compression.value[0]
        compressed_path = file_path.with_suffix(file_path.suffix + f".{ext}")

        self.logger.debug(f"Compressing: {file_path} -> {compressed_path}")

        compressors: Dict[CompressionType, Callable] = {
            CompressionType.GZIP: gzip.open,
            CompressionType.BZIP2: bz2.open,
            CompressionType.XZ: lzma.open,
        }

        compressor = compressors.get(compression)
        if not compressor:
            return file_path

        with open(file_path, 'rb') as f_in:
            with compressor(compressed_path, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)

        # Remove original
        file_path.unlink()

        return compressed_path

    def cleanup_old_logs(
        self,
        log_dir: str,
        older_than_days: int = 90,
        pattern: str = "*.log*"
    ) -> List[str]:
        """
        Clean up old rotated log files.

        Args:
            log_dir: Directory containing log files
            older_than_days: Delete files older than this many days
            pattern: Glob pattern for log files

        Returns:
            List of deleted file paths
        """
        dir_path = Path(log_dir)

        if not dir_path.exists():
            raise ValueError(f"Directory not found: {log_dir}")

        cutoff = datetime.datetime.now() - datetime.timedelta(days=older_than_days)
        deleted = []

        self.logger.info(
            f"Cleaning up logs older than {older_than_days} days in {log_dir}"
        )

        for log_file in dir_path.glob(pattern):
            if not log_file.is_file():
                continue

            # Check if it's a rotated file (has date/number suffix)
            if not re.search(r'\.(\d+|gz|bz2|xz|\d{4,})$', log_file.name):
                # Skip non-rotated files
                continue

            mtime = datetime.datetime.fromtimestamp(log_file.stat().st_mtime)

            if mtime < cutoff:
                if self.dry_run:
                    self.logger.info(f"[DRY-RUN] Would delete: {log_file}")
                else:
                    try:
                        log_file.unlink()
                        self.logger.info(f"Deleted: {log_file}")
                        deleted.append(str(log_file))
                    except Exception as e:
                        self.logger.error(f"Failed to delete {log_file}: {e}")

        self.logger.info(f"Cleaned up {len(deleted)} old log files")
        return deleted

    def archive_logs(
        self,
        log_dir: str,
        dest_dir: str,
        older_than_days: int = 30,
        compress: CompressionType = CompressionType.GZIP
    ) -> str:
        """
        Archive old logs to a backup location.

        Args:
            log_dir: Source directory containing logs
            dest_dir: Destination directory for archive
            older_than_days: Archive files older than this many days
            compress: Compression for the archive

        Returns:
            Path to the created archive
        """
        source = Path(log_dir)
        dest = Path(dest_dir)

        if not source.exists():
            raise ValueError(f"Source directory not found: {log_dir}")

        # Create destination if needed
        if not self.dry_run:
            dest.mkdir(parents=True, exist_ok=True)

        cutoff = datetime.datetime.now() - datetime.timedelta(days=older_than_days)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

        # Determine archive name and compression
        compress_ext = {
            CompressionType.NONE: "",
            CompressionType.GZIP: ".gz",
            CompressionType.BZIP2: ".bz2",
            CompressionType.XZ: ".xz",
        }

        archive_name = f"logs_archive_{timestamp}.tar{compress_ext[compress]}"
        archive_path = dest / archive_name

        self.logger.info(f"Creating archive: {archive_path}")

        # Collect files to archive
        files_to_archive = []
        for log_file in source.rglob("*"):
            if not log_file.is_file():
                continue

            mtime = datetime.datetime.fromtimestamp(log_file.stat().st_mtime)
            if mtime < cutoff:
                files_to_archive.append(log_file)

        if not files_to_archive:
            self.logger.info("No files found matching criteria")
            return ""

        self.logger.info(f"Archiving {len(files_to_archive)} files")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would create archive: {archive_path}")
            for f in files_to_archive[:10]:
                self.logger.info(f"  - {f}")
            if len(files_to_archive) > 10:
                self.logger.info(f"  ... and {len(files_to_archive) - 10} more")
            return str(archive_path)

        # Build tar command
        compress_flags = {
            CompressionType.NONE: "",
            CompressionType.GZIP: "-z",
            CompressionType.BZIP2: "-j",
            CompressionType.XZ: "-J",
        }

        cmd = ["tar", "-cvf"]
        if compress != CompressionType.NONE:
            cmd[1] = f"-cv{compress_flags[compress][1:]}f"

        cmd.append(str(archive_path))

        # Add files relative to source directory
        for f in files_to_archive:
            cmd.extend(["-C", str(source), str(f.relative_to(source))])

        try:
            self._run_command(cmd)
            self.logger.info(f"Archive created: {archive_path}")

            # Optionally delete archived files
            response = input("Delete archived files? (yes/no): ")
            if response.lower() == 'yes':
                for f in files_to_archive:
                    try:
                        f.unlink()
                        self.logger.debug(f"Deleted: {f}")
                    except Exception as e:
                        self.logger.warning(f"Failed to delete {f}: {e}")

            return str(archive_path)

        except subprocess.CalledProcessError as e:
            self.logger.error(f"Archive creation failed: {e}")
            raise

    def show_status(self, log_paths: Optional[List[str]] = None) -> List[LogStatus]:
        """
        Show status of log files.

        Args:
            log_paths: List of log paths to check (or None for common logs)

        Returns:
            List of LogStatus objects
        """
        if log_paths is None:
            # Default system logs
            log_paths = [
                "/var/log/syslog",
                "/var/log/messages",
                "/var/log/auth.log",
                "/var/log/kern.log",
                "/var/log/dmesg",
                "/var/log/boot.log",
                "/var/log/cron",
                "/var/log/secure",
            ]

        statuses = []
        for log_path in log_paths:
            path = Path(log_path)
            if path.exists() or Path(log_path.replace("*", "")).parent.exists():
                status = self.get_log_status(log_path)
                statuses.append(status)

        return statuses


def parse_compression(value: str) -> CompressionType:
    """Parse compression type from string."""
    mapping = {
        "none": CompressionType.NONE,
        "gzip": CompressionType.GZIP,
        "gz": CompressionType.GZIP,
        "bzip2": CompressionType.BZIP2,
        "bz2": CompressionType.BZIP2,
        "xz": CompressionType.XZ,
    }
    if value.lower() not in mapping:
        raise argparse.ArgumentTypeError(
            f"Invalid compression type: {value}. "
            f"Valid options: {', '.join(mapping.keys())}"
        )
    return mapping[value.lower()]


def parse_interval(value: str) -> RotationInterval:
    """Parse rotation interval from string."""
    mapping = {
        "hourly": RotationInterval.HOURLY,
        "daily": RotationInterval.DAILY,
        "weekly": RotationInterval.WEEKLY,
        "monthly": RotationInterval.MONTHLY,
        "yearly": RotationInterval.YEARLY,
    }
    if value.lower() not in mapping:
        raise argparse.ArgumentTypeError(
            f"Invalid interval: {value}. "
            f"Valid options: {', '.join(mapping.keys())}"
        )
    return mapping[value.lower()]


def main():
    """Main entry point for the log rotation CLI."""
    parser = argparse.ArgumentParser(
        description="Production-grade log rotation management utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # List current logrotate configurations
  %(prog)s list

  # Show status of common log files
  %(prog)s status

  # Show status of specific logs
  %(prog)s status /var/log/myapp.log /var/log/myapp-error.log

  # Create a daily rotation policy with gzip compression
  %(prog)s create /var/log/myapp.log --rotate 7 --daily --compress gzip

  # Create a size-based rotation policy
  %(prog)s create /var/log/myapp.log --rotate 10 --size 100M

  # Create policy with post-rotate script (restart service)
  %(prog)s create /var/log/myapp.log --rotate 7 --daily \\
      --post-rotate "systemctl reload myapp"

  # Test a logrotate configuration
  %(prog)s test /etc/logrotate.d/myapp

  # Force rotation of a log file
  %(prog)s rotate /var/log/myapp.log

  # Clean up rotated logs older than 90 days
  %(prog)s cleanup /var/log/myapp --older-than 90

  # Archive old logs
  %(prog)s archive /var/log/myapp --dest /backup/logs --older-than 30

  # Dry-run mode (no changes made)
  %(prog)s create /var/log/myapp.log --rotate 7 --daily --dry-run
        """
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose output"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate operations without making changes"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # List command
    subparsers.add_parser("list", help="List logrotate configurations")

    # Status command
    status_parser = subparsers.add_parser("status", help="Show log file status")
    status_parser.add_argument(
        "logs",
        nargs="*",
        help="Log files to check (default: common system logs)"
    )

    # Create command
    create_parser = subparsers.add_parser(
        "create",
        help="Create a new logrotate configuration"
    )
    create_parser.add_argument(
        "path",
        help="Log file path or glob pattern"
    )
    create_parser.add_argument(
        "--name", "-n",
        help="Configuration file name"
    )
    create_parser.add_argument(
        "--rotate", "-r",
        type=int,
        default=7,
        help="Number of rotated files to keep (default: 7)"
    )
    create_parser.add_argument(
        "--size", "-s",
        help="Rotate when file reaches this size (e.g., 10M, 100K)"
    )
    create_parser.add_argument(
        "--daily",
        action="store_const",
        const=RotationInterval.DAILY,
        dest="interval",
        help="Rotate daily"
    )
    create_parser.add_argument(
        "--weekly",
        action="store_const",
        const=RotationInterval.WEEKLY,
        dest="interval",
        help="Rotate weekly"
    )
    create_parser.add_argument(
        "--monthly",
        action="store_const",
        const=RotationInterval.MONTHLY,
        dest="interval",
        help="Rotate monthly"
    )
    create_parser.add_argument(
        "--compress", "-c",
        type=parse_compression,
        default=CompressionType.GZIP,
        help="Compression: none, gzip, bzip2, xz (default: gzip)"
    )
    create_parser.add_argument(
        "--no-delay-compress",
        action="store_true",
        help="Compress immediately instead of on next rotation"
    )
    create_parser.add_argument(
        "--copy-truncate",
        action="store_true",
        help="Copy and truncate instead of moving (for apps that don't support HUP)"
    )
    create_parser.add_argument(
        "--post-rotate",
        help="Command to run after rotation (e.g., 'systemctl reload myapp')"
    )
    create_parser.add_argument(
        "--max-age",
        type=int,
        help="Delete rotated logs older than this many days"
    )

    # Delete command
    delete_parser = subparsers.add_parser("delete", help="Delete a logrotate configuration")
    delete_parser.add_argument("name", help="Configuration file name")

    # Test command
    test_parser = subparsers.add_parser("test", help="Test a logrotate configuration")
    test_parser.add_argument("config", help="Path to configuration file")

    # Rotate command
    rotate_parser = subparsers.add_parser("rotate", help="Force rotation of a log file")
    rotate_parser.add_argument("log", help="Log file to rotate")
    rotate_parser.add_argument(
        "--config",
        help="Path to configuration file to use"
    )

    # Cleanup command
    cleanup_parser = subparsers.add_parser("cleanup", help="Clean up old rotated logs")
    cleanup_parser.add_argument("directory", help="Directory containing logs")
    cleanup_parser.add_argument(
        "--older-than",
        type=int,
        default=90,
        help="Delete files older than this many days (default: 90)"
    )
    cleanup_parser.add_argument(
        "--pattern",
        default="*.log*",
        help="Glob pattern for log files (default: *.log*)"
    )

    # Archive command
    archive_parser = subparsers.add_parser("archive", help="Archive old logs")
    archive_parser.add_argument("directory", help="Directory containing logs")
    archive_parser.add_argument(
        "--dest", "-d",
        required=True,
        help="Destination directory for archive"
    )
    archive_parser.add_argument(
        "--older-than",
        type=int,
        default=30,
        help="Archive files older than this many days (default: 30)"
    )
    archive_parser.add_argument(
        "--compress", "-c",
        type=parse_compression,
        default=CompressionType.GZIP,
        help="Compression: none, gzip, bzip2, xz (default: gzip)"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Initialize manager
    manager = LogRotationManager(dry_run=args.dry_run, verbose=args.verbose)

    try:
        if args.command == "list":
            configs = manager.list_configurations()
            if not configs:
                print("No logrotate configurations found.")
            else:
                print(f"\nFound {len(configs)} logrotate configuration(s):\n")
                for config in configs:
                    print(f"  {config['name']}")
                    for path in config["paths"]:
                        print(f"    - {path}")
                    print()

        elif args.command == "status":
            statuses = manager.show_status(args.logs if args.logs else None)
            if not statuses:
                print("No log files found.")
            else:
                print("\nLog File Status:")
                print("=" * 80)
                for status in statuses:
                    exists = "EXISTS" if status.exists else "MISSING"
                    print(f"\n{status.path} [{exists}]")
                    if status.exists:
                        print(f"  Size: {status.size_human}")
                        print(f"  Last Modified: {status.last_modified}")
                    print(f"  Rotated Files: {status.rotated_count}")
                    if status.rotated_files:
                        print(f"  Total Rotated Size: {manager._human_readable_size(status.total_rotated_size)}")

        elif args.command == "create":
            config_path = manager.create_policy(
                args.path,
                name=args.name,
                rotate_count=args.rotate,
                size=args.size,
                interval=args.interval,
                compress=args.compress,
                delay_compress=not args.no_delay_compress,
                copy_truncate=args.copy_truncate,
                post_rotate_script=args.post_rotate,
                max_age=args.max_age
            )
            print(f"Created configuration: {config_path}")

        elif args.command == "delete":
            manager.delete_policy(args.name)
            print(f"Deleted configuration: {args.name}")

        elif args.command == "test":
            if manager.test_configuration(args.config):
                print("Configuration is valid.")
            else:
                print("Configuration has errors.")
                sys.exit(1)

        elif args.command == "rotate":
            if manager.force_rotate(args.log, config_path=args.config):
                print(f"Rotated: {args.log}")
            else:
                print("Rotation failed.")
                sys.exit(1)

        elif args.command == "cleanup":
            deleted = manager.cleanup_old_logs(
                args.directory,
                older_than_days=args.older_than,
                pattern=args.pattern
            )
            print(f"Deleted {len(deleted)} file(s).")

        elif args.command == "archive":
            archive_path = manager.archive_logs(
                args.directory,
                args.dest,
                older_than_days=args.older_than,
                compress=args.compress
            )
            if archive_path:
                print(f"Archive created: {archive_path}")
            else:
                print("No files to archive.")

    except PermissionError as e:
        logging.error(str(e))
        sys.exit(1)
    except ValueError as e:
        logging.error(str(e))
        sys.exit(1)
    except Exception as e:
        logging.error(f"Operation failed: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
