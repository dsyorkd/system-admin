#!/usr/bin/env python3
"""
backup_system.py - Production-grade system backup and restore utility.

This script provides comprehensive backup and restore functionality for Linux systems
using rsync and tar with support for multiple compression formats and integrity verification.

Features:
    - Full and incremental backups using rsync
    - Archive-based backups using tar with compression (gzip, bzip2, xz)
    - Backup verification with checksums (SHA-256)
    - Automatic backup rotation and retention policies
    - Dry-run mode for testing
    - Comprehensive logging
    - Restore functionality with verification

Security Considerations:
    - All file operations use absolute paths
    - Backup destinations are validated before operations
    - Checksums verify backup integrity
    - Sensitive files are handled with appropriate permissions
    - No shell injection vulnerabilities (uses subprocess with lists)

Example Usage:
    # Create a full backup with gzip compression
    ./backup_system.py backup --source /home/user --dest /backup/home --compress gzip

    # Create an incremental backup
    ./backup_system.py backup --source /etc --dest /backup/etc --incremental

    # Restore from a backup
    ./backup_system.py restore --backup /backup/home/backup_20240101_120000.tar.gz --dest /restore/home

    # Verify backup integrity
    ./backup_system.py verify --backup /backup/home/backup_20240101_120000.tar.gz

    # List available backups
    ./backup_system.py list --backup-dir /backup/home

    # Dry-run to see what would be backed up
    ./backup_system.py backup --source /home/user --dest /backup/home --dry-run

Author: System Administration Toolkit
License: MIT
"""

import argparse
import datetime
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Any


class CompressionType(Enum):
    """Supported compression types for tar archives."""
    NONE = ("", "")
    GZIP = ("gz", "-z")
    BZIP2 = ("bz2", "-j")
    XZ = ("xz", "-J")


@dataclass
class BackupMetadata:
    """Metadata for a backup operation."""
    timestamp: str
    source_path: str
    backup_type: str  # 'full', 'incremental', 'archive'
    compression: str
    checksum: str
    size_bytes: int
    file_count: int
    hostname: str
    backup_file: str

    def to_json(self) -> str:
        """Serialize metadata to JSON."""
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> 'BackupMetadata':
        """Deserialize metadata from JSON."""
        data = json.loads(json_str)
        return cls(**data)


class BackupSystem:
    """
    Production-grade backup and restore system.

    This class provides methods for creating, verifying, and restoring backups
    with comprehensive error handling and logging.
    """

    def __init__(self, dry_run: bool = False, verbose: bool = False):
        """
        Initialize the backup system.

        Args:
            dry_run: If True, simulate operations without making changes
            verbose: If True, enable verbose logging
        """
        self.dry_run = dry_run
        self.verbose = verbose
        self._setup_logging()
        self.hostname = self._get_hostname()

    def _setup_logging(self) -> None:
        """Configure logging with appropriate format and level."""
        log_level = logging.DEBUG if self.verbose else logging.INFO
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        self.logger = logging.getLogger(__name__)

    def _get_hostname(self) -> str:
        """Get the system hostname safely."""
        try:
            import socket
            return socket.gethostname()
        except Exception:
            return "unknown"

    def _validate_path(self, path: str, must_exist: bool = True) -> Path:
        """
        Validate and resolve a path.

        Args:
            path: Path string to validate
            must_exist: If True, verify the path exists

        Returns:
            Resolved Path object

        Raises:
            ValueError: If path is invalid or doesn't exist when required
        """
        try:
            resolved = Path(path).resolve()
            if must_exist and not resolved.exists():
                raise ValueError(f"Path does not exist: {resolved}")
            return resolved
        except Exception as e:
            raise ValueError(f"Invalid path '{path}': {e}")

    def _run_command(self, cmd: List[str], capture_output: bool = True) -> subprocess.CompletedProcess:
        """
        Execute a command safely with proper error handling.

        Args:
            cmd: Command and arguments as a list
            capture_output: If True, capture stdout and stderr

        Returns:
            CompletedProcess instance

        Raises:
            subprocess.CalledProcessError: If command fails
        """
        self.logger.debug(f"Executing: {' '.join(cmd)}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would execute: {' '.join(cmd)}")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        try:
            result = subprocess.run(
                cmd,
                capture_output=capture_output,
                check=True,
                text=False
            )
            return result
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Command failed: {' '.join(cmd)}")
            self.logger.error(f"Exit code: {e.returncode}")
            if e.stderr:
                self.logger.error(f"Error output: {e.stderr.decode('utf-8', errors='replace')}")
            raise

    def _calculate_checksum(self, file_path: Path) -> str:
        """
        Calculate SHA-256 checksum of a file.

        Args:
            file_path: Path to the file

        Returns:
            Hexadecimal checksum string
        """
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()

    def _count_files(self, path: Path) -> int:
        """Count the number of files in a directory tree."""
        count = 0
        try:
            for root, dirs, files in os.walk(path):
                count += len(files)
        except PermissionError:
            self.logger.warning(f"Permission denied accessing some files in {path}")
        return count

    def _get_compression_ext(self, compression: CompressionType) -> str:
        """Get the file extension for a compression type."""
        if compression == CompressionType.NONE:
            return ".tar"
        return f".tar.{compression.value[0]}"

    def _generate_backup_filename(self, prefix: str, compression: CompressionType) -> str:
        """Generate a timestamped backup filename."""
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = self._get_compression_ext(compression)
        return f"{prefix}_backup_{timestamp}{ext}"

    def backup_rsync(
        self,
        source: str,
        destination: str,
        incremental: bool = False,
        exclude_patterns: Optional[List[str]] = None
    ) -> Optional[BackupMetadata]:
        """
        Create a backup using rsync.

        Args:
            source: Source directory to backup
            destination: Destination directory for backup
            incremental: If True, only copy changed files
            exclude_patterns: List of patterns to exclude

        Returns:
            BackupMetadata object on success, None on failure
        """
        source_path = self._validate_path(source)
        dest_path = self._validate_path(destination, must_exist=False)

        if not source_path.is_dir():
            raise ValueError(f"Source must be a directory: {source_path}")

        # Create destination if it doesn't exist
        if not self.dry_run:
            dest_path.mkdir(parents=True, exist_ok=True)

        # Build rsync command
        cmd = ["rsync", "-av", "--delete"]

        if self.dry_run:
            cmd.append("--dry-run")

        if incremental:
            # Use link-dest for space-efficient incremental backups
            latest_backup = self._find_latest_backup(dest_path)
            if latest_backup:
                cmd.extend(["--link-dest", str(latest_backup)])
                self.logger.info(f"Using previous backup for incremental: {latest_backup}")

        if exclude_patterns:
            for pattern in exclude_patterns:
                cmd.extend(["--exclude", pattern])

        # Create timestamped subdirectory
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dest = dest_path / f"backup_{timestamp}"

        cmd.extend([f"{source_path}/", str(backup_dest)])

        self.logger.info(f"Starting rsync backup: {source_path} -> {backup_dest}")

        try:
            self._run_command(cmd)

            if not self.dry_run:
                # Create metadata
                metadata = BackupMetadata(
                    timestamp=timestamp,
                    source_path=str(source_path),
                    backup_type="incremental" if incremental else "full",
                    compression="none",
                    checksum="",  # rsync backups don't have a single checksum
                    size_bytes=self._get_dir_size(backup_dest),
                    file_count=self._count_files(backup_dest),
                    hostname=self.hostname,
                    backup_file=str(backup_dest)
                )

                # Save metadata
                metadata_file = backup_dest.parent / f"backup_{timestamp}.metadata.json"
                metadata_file.write_text(metadata.to_json())

                self.logger.info(f"Backup completed successfully: {backup_dest}")
                return metadata

            return None

        except subprocess.CalledProcessError as e:
            self.logger.error(f"Backup failed: {e}")
            raise

    def backup_tar(
        self,
        source: str,
        destination: str,
        compression: CompressionType = CompressionType.GZIP,
        exclude_patterns: Optional[List[str]] = None
    ) -> Optional[BackupMetadata]:
        """
        Create a compressed tar archive backup.

        Args:
            source: Source directory to backup
            destination: Destination directory for backup
            compression: Compression type to use
            exclude_patterns: List of patterns to exclude

        Returns:
            BackupMetadata object on success, None on failure
        """
        source_path = self._validate_path(source)
        dest_path = self._validate_path(destination, must_exist=False)

        if not source_path.is_dir():
            raise ValueError(f"Source must be a directory: {source_path}")

        # Create destination if it doesn't exist
        if not self.dry_run:
            dest_path.mkdir(parents=True, exist_ok=True)

        # Generate backup filename
        source_name = source_path.name or "root"
        backup_filename = self._generate_backup_filename(source_name, compression)
        backup_file = dest_path / backup_filename

        # Build tar command
        cmd = ["tar", "-cv"]

        if compression != CompressionType.NONE:
            cmd.append(compression.value[1])

        cmd.extend(["-f", str(backup_file)])

        if exclude_patterns:
            for pattern in exclude_patterns:
                cmd.extend(["--exclude", pattern])

        cmd.extend(["-C", str(source_path.parent), source_path.name])

        self.logger.info(f"Starting tar backup: {source_path} -> {backup_file}")

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would create: {backup_file}")
            return None

        try:
            self._run_command(cmd)

            # Calculate checksum
            self.logger.info("Calculating backup checksum...")
            checksum = self._calculate_checksum(backup_file)

            # Create metadata
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            metadata = BackupMetadata(
                timestamp=timestamp,
                source_path=str(source_path),
                backup_type="archive",
                compression=compression.name.lower(),
                checksum=checksum,
                size_bytes=backup_file.stat().st_size,
                file_count=self._count_files(source_path),
                hostname=self.hostname,
                backup_file=str(backup_file)
            )

            # Save metadata and checksum
            metadata_file = dest_path / f"{backup_filename}.metadata.json"
            metadata_file.write_text(metadata.to_json())

            checksum_file = dest_path / f"{backup_filename}.sha256"
            checksum_file.write_text(f"{checksum}  {backup_filename}\n")

            self.logger.info(f"Backup completed successfully: {backup_file}")
            self.logger.info(f"Checksum (SHA-256): {checksum}")

            return metadata

        except subprocess.CalledProcessError as e:
            self.logger.error(f"Backup failed: {e}")
            if backup_file.exists():
                backup_file.unlink()  # Clean up partial backup
            raise

    def restore(
        self,
        backup_path: str,
        destination: str,
        verify_first: bool = True
    ) -> bool:
        """
        Restore from a backup.

        Args:
            backup_path: Path to the backup file or directory
            destination: Where to restore the backup
            verify_first: If True, verify backup integrity before restoring

        Returns:
            True if restore succeeded
        """
        backup = self._validate_path(backup_path)
        dest_path = self._validate_path(destination, must_exist=False)

        if verify_first and backup.is_file():
            self.logger.info("Verifying backup integrity before restore...")
            if not self.verify_backup(str(backup)):
                raise ValueError("Backup verification failed. Aborting restore.")

        # Create destination if it doesn't exist
        if not self.dry_run:
            dest_path.mkdir(parents=True, exist_ok=True)

        if backup.is_dir():
            # rsync backup - use rsync to restore
            return self._restore_rsync(backup, dest_path)
        else:
            # tar archive - extract
            return self._restore_tar(backup, dest_path)

    def _restore_rsync(self, backup: Path, destination: Path) -> bool:
        """Restore from an rsync backup."""
        cmd = ["rsync", "-av"]

        if self.dry_run:
            cmd.append("--dry-run")

        cmd.extend([f"{backup}/", f"{destination}/"])

        self.logger.info(f"Restoring rsync backup: {backup} -> {destination}")

        try:
            self._run_command(cmd)
            self.logger.info("Restore completed successfully")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Restore failed: {e}")
            return False

    def _restore_tar(self, backup: Path, destination: Path) -> bool:
        """Restore from a tar archive backup."""
        # Determine compression type from extension
        compression_flag = ""
        if backup.suffix == ".gz" or str(backup).endswith(".tar.gz"):
            compression_flag = "-z"
        elif backup.suffix == ".bz2" or str(backup).endswith(".tar.bz2"):
            compression_flag = "-j"
        elif backup.suffix == ".xz" or str(backup).endswith(".tar.xz"):
            compression_flag = "-J"

        cmd = ["tar", "-xv"]
        if compression_flag:
            cmd.append(compression_flag)
        cmd.extend(["-f", str(backup), "-C", str(destination)])

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would extract: {backup} -> {destination}")
            return True

        self.logger.info(f"Restoring tar backup: {backup} -> {destination}")

        try:
            self._run_command(cmd)
            self.logger.info("Restore completed successfully")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Restore failed: {e}")
            return False

    def verify_backup(self, backup_path: str) -> bool:
        """
        Verify the integrity of a backup.

        Args:
            backup_path: Path to the backup file

        Returns:
            True if verification passed
        """
        backup = self._validate_path(backup_path)

        if backup.is_dir():
            self.logger.info("rsync backups are verified by file presence")
            return backup.exists() and any(backup.iterdir())

        # Look for checksum file
        checksum_file = backup.parent / f"{backup.name}.sha256"

        if not checksum_file.exists():
            self.logger.warning(f"No checksum file found: {checksum_file}")
            # Try to at least verify the archive is readable
            return self._verify_archive_readable(backup)

        # Read expected checksum
        checksum_content = checksum_file.read_text().strip()
        expected_checksum = checksum_content.split()[0]

        # Calculate actual checksum
        self.logger.info(f"Calculating checksum for: {backup}")
        actual_checksum = self._calculate_checksum(backup)

        if actual_checksum == expected_checksum:
            self.logger.info("Checksum verification PASSED")
            return True
        else:
            self.logger.error("Checksum verification FAILED")
            self.logger.error(f"Expected: {expected_checksum}")
            self.logger.error(f"Actual:   {actual_checksum}")
            return False

    def _verify_archive_readable(self, archive: Path) -> bool:
        """Verify a tar archive is readable by listing its contents."""
        compression_flag = ""
        if str(archive).endswith(".gz"):
            compression_flag = "-z"
        elif str(archive).endswith(".bz2"):
            compression_flag = "-j"
        elif str(archive).endswith(".xz"):
            compression_flag = "-J"

        cmd = ["tar", "-t"]
        if compression_flag:
            cmd.append(compression_flag)
        cmd.extend(["-f", str(archive)])

        try:
            self._run_command(cmd)
            self.logger.info("Archive is readable and valid")
            return True
        except subprocess.CalledProcessError:
            self.logger.error("Archive appears to be corrupted or unreadable")
            return False

    def list_backups(self, backup_dir: str) -> List[Dict[str, Any]]:
        """
        List all backups in a directory.

        Args:
            backup_dir: Directory containing backups

        Returns:
            List of backup information dictionaries
        """
        dir_path = self._validate_path(backup_dir)
        backups = []

        # Find metadata files
        for metadata_file in dir_path.glob("*.metadata.json"):
            try:
                metadata = BackupMetadata.from_json(metadata_file.read_text())
                backup_info = asdict(metadata)

                # Check if backup file still exists
                backup_path = Path(metadata.backup_file)
                backup_info["exists"] = backup_path.exists()
                backup_info["metadata_file"] = str(metadata_file)

                backups.append(backup_info)
            except Exception as e:
                self.logger.warning(f"Error reading metadata {metadata_file}: {e}")

        # Sort by timestamp (newest first)
        backups.sort(key=lambda x: x["timestamp"], reverse=True)

        return backups

    def cleanup_old_backups(
        self,
        backup_dir: str,
        keep_count: int = 5,
        keep_days: Optional[int] = None
    ) -> List[str]:
        """
        Remove old backups based on retention policy.

        Args:
            backup_dir: Directory containing backups
            keep_count: Number of most recent backups to keep
            keep_days: Delete backups older than this many days

        Returns:
            List of deleted backup paths
        """
        backups = self.list_backups(backup_dir)
        deleted = []

        # Filter backups to delete
        to_delete = []

        if keep_days is not None:
            cutoff = datetime.datetime.now() - datetime.timedelta(days=keep_days)
            for backup in backups:
                try:
                    backup_time = datetime.datetime.strptime(
                        backup["timestamp"], "%Y%m%d_%H%M%S"
                    )
                    if backup_time < cutoff:
                        to_delete.append(backup)
                except ValueError:
                    pass

        # Also apply keep_count
        if len(backups) > keep_count:
            # Mark older backups for deletion (beyond keep_count)
            for backup in backups[keep_count:]:
                if backup not in to_delete:
                    to_delete.append(backup)

        # Delete backups
        for backup in to_delete:
            backup_path = Path(backup["backup_file"])
            metadata_path = Path(backup["metadata_file"])

            if self.dry_run:
                self.logger.info(f"[DRY-RUN] Would delete: {backup_path}")
            else:
                try:
                    if backup_path.is_dir():
                        shutil.rmtree(backup_path)
                    elif backup_path.exists():
                        backup_path.unlink()

                    if metadata_path.exists():
                        metadata_path.unlink()

                    # Delete checksum file if exists
                    checksum_file = backup_path.parent / f"{backup_path.name}.sha256"
                    if checksum_file.exists():
                        checksum_file.unlink()

                    self.logger.info(f"Deleted: {backup_path}")
                    deleted.append(str(backup_path))
                except Exception as e:
                    self.logger.error(f"Failed to delete {backup_path}: {e}")

        return deleted

    def _find_latest_backup(self, backup_dir: Path) -> Optional[Path]:
        """Find the most recent backup in a directory."""
        backups = list(backup_dir.glob("backup_*"))
        if not backups:
            return None

        # Sort by modification time
        backups.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return backups[0]

    def _get_dir_size(self, path: Path) -> int:
        """Calculate total size of a directory."""
        total = 0
        try:
            for entry in path.rglob("*"):
                if entry.is_file():
                    total += entry.stat().st_size
        except PermissionError:
            pass
        return total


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


def main():
    """Main entry point for the backup system CLI."""
    parser = argparse.ArgumentParser(
        description="Production-grade system backup and restore utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Create a full backup with gzip compression
  %(prog)s backup --source /home/user --dest /backup/home --compress gzip

  # Create an incremental backup using rsync
  %(prog)s backup --source /etc --dest /backup/etc --method rsync --incremental

  # Restore from a backup
  %(prog)s restore --backup /backup/home/backup_20240101.tar.gz --dest /restore/home

  # Verify backup integrity
  %(prog)s verify --backup /backup/home/backup_20240101.tar.gz

  # List available backups
  %(prog)s list --backup-dir /backup/home

  # Clean up old backups (keep last 5)
  %(prog)s cleanup --backup-dir /backup/home --keep-count 5

  # Dry-run mode (no changes made)
  %(prog)s backup --source /home/user --dest /backup/home --dry-run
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

    # Backup command
    backup_parser = subparsers.add_parser("backup", help="Create a backup")
    backup_parser.add_argument(
        "--source", "-s",
        required=True,
        help="Source directory to backup"
    )
    backup_parser.add_argument(
        "--dest", "-d",
        required=True,
        help="Destination directory for backup"
    )
    backup_parser.add_argument(
        "--method", "-m",
        choices=["tar", "rsync"],
        default="tar",
        help="Backup method (default: tar)"
    )
    backup_parser.add_argument(
        "--compress", "-c",
        type=parse_compression,
        default=CompressionType.GZIP,
        help="Compression type: none, gzip, bzip2, xz (default: gzip)"
    )
    backup_parser.add_argument(
        "--incremental", "-i",
        action="store_true",
        help="Create incremental backup (rsync only)"
    )
    backup_parser.add_argument(
        "--exclude", "-e",
        action="append",
        default=[],
        help="Exclude pattern (can be specified multiple times)"
    )

    # Restore command
    restore_parser = subparsers.add_parser("restore", help="Restore from a backup")
    restore_parser.add_argument(
        "--backup", "-b",
        required=True,
        help="Path to backup file or directory"
    )
    restore_parser.add_argument(
        "--dest", "-d",
        required=True,
        help="Destination directory for restore"
    )
    restore_parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip verification before restore"
    )

    # Verify command
    verify_parser = subparsers.add_parser("verify", help="Verify backup integrity")
    verify_parser.add_argument(
        "--backup", "-b",
        required=True,
        help="Path to backup file to verify"
    )

    # List command
    list_parser = subparsers.add_parser("list", help="List available backups")
    list_parser.add_argument(
        "--backup-dir", "-d",
        required=True,
        help="Directory containing backups"
    )

    # Cleanup command
    cleanup_parser = subparsers.add_parser("cleanup", help="Remove old backups")
    cleanup_parser.add_argument(
        "--backup-dir", "-d",
        required=True,
        help="Directory containing backups"
    )
    cleanup_parser.add_argument(
        "--keep-count", "-k",
        type=int,
        default=5,
        help="Number of backups to keep (default: 5)"
    )
    cleanup_parser.add_argument(
        "--keep-days",
        type=int,
        help="Delete backups older than this many days"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Initialize backup system
    backup_system = BackupSystem(dry_run=args.dry_run, verbose=args.verbose)

    try:
        if args.command == "backup":
            if args.method == "rsync":
                result = backup_system.backup_rsync(
                    args.source,
                    args.dest,
                    incremental=args.incremental,
                    exclude_patterns=args.exclude or None
                )
            else:
                result = backup_system.backup_tar(
                    args.source,
                    args.dest,
                    compression=args.compress,
                    exclude_patterns=args.exclude or None
                )

            if result and not args.dry_run:
                print(f"\nBackup completed successfully!")
                print(f"  File: {result.backup_file}")
                print(f"  Size: {result.size_bytes:,} bytes")
                print(f"  Files: {result.file_count:,}")
                if result.checksum:
                    print(f"  Checksum: {result.checksum}")

        elif args.command == "restore":
            success = backup_system.restore(
                args.backup,
                args.dest,
                verify_first=not args.no_verify
            )
            if success:
                print("Restore completed successfully!")
            else:
                print("Restore failed!")
                sys.exit(1)

        elif args.command == "verify":
            if backup_system.verify_backup(args.backup):
                print("Verification PASSED")
            else:
                print("Verification FAILED")
                sys.exit(1)

        elif args.command == "list":
            backups = backup_system.list_backups(args.backup_dir)
            if not backups:
                print("No backups found.")
            else:
                print(f"Found {len(backups)} backup(s):\n")
                for backup in backups:
                    status = "OK" if backup["exists"] else "MISSING"
                    print(f"  [{status}] {backup['backup_file']}")
                    print(f"        Type: {backup['backup_type']}, "
                          f"Compression: {backup['compression']}, "
                          f"Size: {backup['size_bytes']:,} bytes")
                    print()

        elif args.command == "cleanup":
            deleted = backup_system.cleanup_old_backups(
                args.backup_dir,
                keep_count=args.keep_count,
                keep_days=args.keep_days
            )
            if deleted:
                print(f"Deleted {len(deleted)} backup(s)")
            else:
                print("No backups deleted")

    except Exception as e:
        logging.error(f"Operation failed: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
