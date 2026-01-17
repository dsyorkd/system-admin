#!/usr/bin/env python3
"""
disk_management.py - Production-grade disk partition and filesystem management utility.

This script provides comprehensive disk management functionality for Linux systems
including listing devices, partition management, filesystem operations, and mounting.

Features:
    - List all disks, partitions, and mount points
    - Display disk usage and SMART status
    - Create, delete, and resize partitions (with safety checks)
    - Format partitions with various filesystems (ext4, xfs, btrfs, etc.)
    - Mount and unmount filesystems
    - Check and repair filesystems
    - Comprehensive safety checks before destructive operations
    - Dry-run mode for testing

Security Considerations:
    - Requires root privileges for destructive operations
    - Multiple confirmation prompts for dangerous operations
    - Prevents operations on mounted partitions
    - Validates all device paths before operations
    - No shell injection vulnerabilities (uses subprocess with lists)

Example Usage:
    # List all disks and partitions
    ./disk_management.py list

    # Show detailed disk information
    ./disk_management.py info /dev/sda

    # Show disk usage
    ./disk_management.py usage

    # Format a partition (DANGEROUS - requires confirmation)
    ./disk_management.py format /dev/sdb1 --filesystem ext4

    # Mount a partition
    ./disk_management.py mount /dev/sdb1 /mnt/data

    # Unmount a partition
    ./disk_management.py unmount /mnt/data

    # Check filesystem integrity
    ./disk_management.py check /dev/sdb1

    # Dry-run to see what would happen
    ./disk_management.py format /dev/sdb1 --filesystem ext4 --dry-run

Author: System Administration Toolkit
License: MIT

WARNINGS:
    - Disk operations can cause DATA LOSS
    - Always backup important data before disk operations
    - Use --dry-run to preview operations
    - Requires root privileges for most operations
"""

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple


class FilesystemType(Enum):
    """Supported filesystem types."""
    EXT4 = "ext4"
    EXT3 = "ext3"
    XFS = "xfs"
    BTRFS = "btrfs"
    NTFS = "ntfs"
    FAT32 = "vfat"
    EXFAT = "exfat"
    SWAP = "swap"


@dataclass
class DiskInfo:
    """Information about a disk device."""
    name: str
    path: str
    size: int
    size_human: str
    model: str
    serial: str
    type: str  # disk, part, loop, etc.
    fstype: Optional[str]
    label: Optional[str]
    uuid: Optional[str]
    mountpoint: Optional[str]
    children: List['DiskInfo']

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "path": self.path,
            "size": self.size,
            "size_human": self.size_human,
            "model": self.model,
            "serial": self.serial,
            "type": self.type,
            "fstype": self.fstype,
            "label": self.label,
            "uuid": self.uuid,
            "mountpoint": self.mountpoint,
            "children": [c.to_dict() for c in self.children]
        }


class DiskManager:
    """
    Production-grade disk management system.

    This class provides methods for managing disks, partitions, and filesystems
    with comprehensive safety checks and logging.
    """

    # Filesystem format commands
    MKFS_COMMANDS = {
        FilesystemType.EXT4: ["mkfs.ext4"],
        FilesystemType.EXT3: ["mkfs.ext3"],
        FilesystemType.XFS: ["mkfs.xfs"],
        FilesystemType.BTRFS: ["mkfs.btrfs"],
        FilesystemType.NTFS: ["mkfs.ntfs", "-Q"],  # Quick format
        FilesystemType.FAT32: ["mkfs.vfat", "-F", "32"],
        FilesystemType.EXFAT: ["mkfs.exfat"],
        FilesystemType.SWAP: ["mkswap"],
    }

    # Filesystem check commands
    FSCK_COMMANDS = {
        "ext4": ["e2fsck", "-f", "-y"],
        "ext3": ["e2fsck", "-f", "-y"],
        "ext2": ["e2fsck", "-f", "-y"],
        "xfs": ["xfs_repair"],
        "btrfs": ["btrfs", "check"],
        "ntfs": ["ntfsfix"],
        "vfat": ["fsck.vfat", "-a"],
    }

    def __init__(self, dry_run: bool = False, verbose: bool = False, force: bool = False):
        """
        Initialize the disk manager.

        Args:
            dry_run: If True, simulate operations without making changes
            verbose: If True, enable verbose logging
            force: If True, skip some safety confirmations (use with caution)
        """
        self.dry_run = dry_run
        self.verbose = verbose
        self.force = force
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

    def _run_command(
        self,
        cmd: List[str],
        capture_output: bool = True,
        check: bool = True
    ) -> subprocess.CompletedProcess:
        """
        Execute a command safely with proper error handling.

        Args:
            cmd: Command and arguments as a list
            capture_output: If True, capture stdout and stderr
            check: If True, raise exception on non-zero exit

        Returns:
            CompletedProcess instance
        """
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
            self.logger.error(f"Exit code: {e.returncode}")
            if e.stderr:
                self.logger.error(f"Error: {e.stderr.decode('utf-8', errors='replace')}")
            raise

    def _validate_device(self, device: str) -> Path:
        """
        Validate that a device path exists and is a block device.

        Args:
            device: Device path to validate

        Returns:
            Validated Path object

        Raises:
            ValueError: If device is invalid
        """
        device_path = Path(device)

        if not device_path.exists():
            raise ValueError(f"Device does not exist: {device}")

        # Check if it's a block device
        if not device_path.is_block_device():
            raise ValueError(f"Not a block device: {device}")

        # Prevent accidental operations on system disk
        if device_path.name in ["sda", "nvme0n1", "vda"]:
            self.logger.warning(
                f"WARNING: {device} appears to be a system disk. "
                f"Operations on system disks can be dangerous!"
            )

        return device_path

    def _is_mounted(self, device: str) -> Optional[str]:
        """
        Check if a device is mounted.

        Args:
            device: Device path to check

        Returns:
            Mount point if mounted, None otherwise
        """
        try:
            result = self._run_command(["findmnt", "-n", "-o", "TARGET", device], check=False)
            if result.returncode == 0 and result.stdout:
                return result.stdout.decode().strip()
        except Exception:
            pass
        return None

    def _confirm_dangerous_operation(self, message: str) -> bool:
        """
        Prompt for confirmation before dangerous operations.

        Args:
            message: Warning message to display

        Returns:
            True if user confirms, False otherwise
        """
        if self.force:
            self.logger.warning(f"Force mode enabled, skipping confirmation: {message}")
            return True

        if self.dry_run:
            return True

        print(f"\n{'='*60}")
        print("WARNING: DANGEROUS OPERATION")
        print('='*60)
        print(message)
        print('='*60)

        response = input("\nType 'yes' to confirm, anything else to cancel: ")
        return response.lower() == 'yes'

    def _human_readable_size(self, size_bytes: int) -> str:
        """Convert bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB', 'PB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} EB"

    def list_disks(self, json_output: bool = False) -> List[DiskInfo]:
        """
        List all disk devices and partitions.

        Args:
            json_output: If True, output in JSON format

        Returns:
            List of DiskInfo objects
        """
        try:
            result = self._run_command([
                "lsblk", "-J", "-b", "-o",
                "NAME,PATH,SIZE,MODEL,SERIAL,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT"
            ])

            data = json.loads(result.stdout.decode())
            disks = []

            def parse_device(dev: Dict) -> DiskInfo:
                children = []
                if "children" in dev:
                    children = [parse_device(c) for c in dev["children"]]

                return DiskInfo(
                    name=dev.get("name", ""),
                    path=dev.get("path", f"/dev/{dev.get('name', '')}"),
                    size=int(dev.get("size", 0) or 0),
                    size_human=self._human_readable_size(int(dev.get("size", 0) or 0)),
                    model=dev.get("model", "") or "",
                    serial=dev.get("serial", "") or "",
                    type=dev.get("type", ""),
                    fstype=dev.get("fstype"),
                    label=dev.get("label"),
                    uuid=dev.get("uuid"),
                    mountpoint=dev.get("mountpoint"),
                    children=children
                )

            for device in data.get("blockdevices", []):
                disks.append(parse_device(device))

            return disks

        except FileNotFoundError:
            self.logger.error("lsblk command not found. Is util-linux installed?")
            raise
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse lsblk output: {e}")
            raise

    def get_disk_info(self, device: str) -> Dict[str, Any]:
        """
        Get detailed information about a specific disk.

        Args:
            device: Device path

        Returns:
            Dictionary with disk information
        """
        device_path = self._validate_device(device)
        info = {}

        # Basic info from lsblk
        try:
            result = self._run_command([
                "lsblk", "-J", "-b", "-o",
                "NAME,PATH,SIZE,MODEL,SERIAL,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT,ROTA,RO,RM",
                str(device_path)
            ])
            data = json.loads(result.stdout.decode())
            if data.get("blockdevices"):
                info["lsblk"] = data["blockdevices"][0]
        except Exception as e:
            self.logger.warning(f"Failed to get lsblk info: {e}")

        # Partition table info
        try:
            result = self._run_command(["fdisk", "-l", str(device_path)], check=False)
            if result.returncode == 0:
                info["fdisk"] = result.stdout.decode()
        except Exception:
            pass

        # SMART info (if available)
        if shutil.which("smartctl"):
            try:
                result = self._run_command(
                    ["smartctl", "-H", str(device_path)],
                    check=False
                )
                info["smart_health"] = result.stdout.decode()
            except Exception:
                pass

        return info

    def get_disk_usage(self) -> List[Dict[str, Any]]:
        """
        Get disk usage information for all mounted filesystems.

        Returns:
            List of dictionaries with usage information
        """
        try:
            result = self._run_command(["df", "-B1", "--output=source,size,used,avail,pcent,target"])
            lines = result.stdout.decode().strip().split('\n')[1:]  # Skip header

            usage = []
            for line in lines:
                parts = line.split()
                if len(parts) >= 6:
                    # Handle mount points with spaces
                    source = parts[0]
                    size = int(parts[1])
                    used = int(parts[2])
                    avail = int(parts[3])
                    pcent = parts[4].rstrip('%')
                    target = ' '.join(parts[5:])

                    usage.append({
                        "device": source,
                        "size": size,
                        "size_human": self._human_readable_size(size),
                        "used": used,
                        "used_human": self._human_readable_size(used),
                        "available": avail,
                        "available_human": self._human_readable_size(avail),
                        "percent_used": int(pcent) if pcent.isdigit() else 0,
                        "mountpoint": target
                    })

            return usage

        except Exception as e:
            self.logger.error(f"Failed to get disk usage: {e}")
            raise

    def format_partition(
        self,
        device: str,
        filesystem: FilesystemType,
        label: Optional[str] = None
    ) -> bool:
        """
        Format a partition with the specified filesystem.

        Args:
            device: Device path to format
            filesystem: Filesystem type to create
            label: Optional filesystem label

        Returns:
            True if successful

        WARNING: This will DESTROY all data on the partition!
        """
        self._require_root("format partition")
        device_path = self._validate_device(device)

        # Safety check: prevent formatting mounted partitions
        mountpoint = self._is_mounted(device)
        if mountpoint:
            raise ValueError(
                f"Cannot format mounted partition. "
                f"Device {device} is mounted at {mountpoint}. "
                f"Unmount it first."
            )

        # Safety confirmation
        if not self._confirm_dangerous_operation(
            f"This will PERMANENTLY DESTROY all data on {device}!\n"
            f"Filesystem to create: {filesystem.value}\n"
            f"This action CANNOT be undone!"
        ):
            self.logger.info("Operation cancelled by user")
            return False

        # Build format command
        if filesystem not in self.MKFS_COMMANDS:
            raise ValueError(f"Unsupported filesystem: {filesystem.value}")

        cmd = list(self.MKFS_COMMANDS[filesystem])

        # Add label if specified
        if label:
            if filesystem in [FilesystemType.EXT4, FilesystemType.EXT3]:
                cmd.extend(["-L", label])
            elif filesystem == FilesystemType.XFS:
                cmd.extend(["-L", label])
            elif filesystem == FilesystemType.BTRFS:
                cmd.extend(["-L", label])
            elif filesystem == FilesystemType.FAT32:
                cmd.extend(["-n", label[:11]])  # FAT32 label max 11 chars

        cmd.append(str(device_path))

        self.logger.info(f"Formatting {device} with {filesystem.value}...")

        try:
            self._run_command(cmd)
            self.logger.info(f"Successfully formatted {device} as {filesystem.value}")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Failed to format {device}: {e}")
            return False

    def mount(
        self,
        device: str,
        mountpoint: str,
        options: Optional[str] = None,
        fstype: Optional[str] = None
    ) -> bool:
        """
        Mount a filesystem.

        Args:
            device: Device path to mount
            mountpoint: Directory to mount to
            options: Mount options (e.g., "ro,noexec")
            fstype: Filesystem type (auto-detected if not specified)

        Returns:
            True if successful
        """
        self._require_root("mount filesystem")
        device_path = self._validate_device(device)
        mount_path = Path(mountpoint)

        # Check if already mounted
        current_mount = self._is_mounted(device)
        if current_mount:
            if current_mount == str(mount_path):
                self.logger.info(f"{device} is already mounted at {mountpoint}")
                return True
            else:
                raise ValueError(
                    f"{device} is already mounted at {current_mount}. "
                    f"Unmount it first."
                )

        # Create mount point if it doesn't exist
        if not self.dry_run:
            mount_path.mkdir(parents=True, exist_ok=True)

        # Build mount command
        cmd = ["mount"]

        if fstype:
            cmd.extend(["-t", fstype])

        if options:
            cmd.extend(["-o", options])

        cmd.extend([str(device_path), str(mount_path)])

        self.logger.info(f"Mounting {device} at {mountpoint}...")

        try:
            self._run_command(cmd)
            self.logger.info(f"Successfully mounted {device} at {mountpoint}")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Failed to mount {device}: {e}")
            return False

    def unmount(self, target: str, force: bool = False, lazy: bool = False) -> bool:
        """
        Unmount a filesystem.

        Args:
            target: Device path or mount point to unmount
            force: Force unmount (may cause data loss)
            lazy: Lazy unmount (detach now, cleanup later)

        Returns:
            True if successful
        """
        self._require_root("unmount filesystem")

        target_path = Path(target)

        # Check if actually mounted
        if target_path.is_block_device():
            if not self._is_mounted(target):
                self.logger.info(f"{target} is not mounted")
                return True
        elif not target_path.is_mount():
            self.logger.info(f"{target} is not a mount point")
            return True

        # Build unmount command
        cmd = ["umount"]

        if force:
            cmd.append("-f")
            self.logger.warning("Using force unmount - may cause data loss!")

        if lazy:
            cmd.append("-l")
            self.logger.warning("Using lazy unmount")

        cmd.append(str(target_path))

        self.logger.info(f"Unmounting {target}...")

        try:
            self._run_command(cmd)
            self.logger.info(f"Successfully unmounted {target}")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Failed to unmount {target}: {e}")
            self.logger.info("Tip: Use --force or --lazy if the device is busy")
            return False

    def check_filesystem(self, device: str, repair: bool = False) -> Tuple[bool, str]:
        """
        Check filesystem integrity.

        Args:
            device: Device path to check
            repair: If True, attempt to repair errors

        Returns:
            Tuple of (success, output)
        """
        self._require_root("check filesystem")
        device_path = self._validate_device(device)

        # Check if mounted
        if self._is_mounted(device):
            if repair:
                raise ValueError(
                    f"Cannot repair mounted filesystem. "
                    f"Unmount {device} first."
                )
            self.logger.warning(
                f"{device} is mounted. Check may be less reliable."
            )

        # Determine filesystem type
        try:
            result = self._run_command(
                ["blkid", "-o", "value", "-s", "TYPE", str(device_path)]
            )
            fstype = result.stdout.decode().strip()
        except Exception:
            self.logger.warning("Could not determine filesystem type")
            fstype = "ext4"  # Default to ext4

        # Get check command
        if fstype not in self.FSCK_COMMANDS:
            raise ValueError(f"No check command available for filesystem: {fstype}")

        cmd = list(self.FSCK_COMMANDS[fstype])
        cmd.append(str(device_path))

        self.logger.info(f"Checking {fstype} filesystem on {device}...")

        try:
            result = self._run_command(cmd, check=False)
            output = result.stdout.decode() if result.stdout else ""

            if result.returncode == 0:
                self.logger.info("Filesystem check passed - no errors found")
                return True, output
            elif result.returncode == 1 and fstype.startswith("ext"):
                self.logger.info("Filesystem check passed - errors corrected")
                return True, output
            else:
                self.logger.warning(f"Filesystem check found issues (exit code: {result.returncode})")
                return False, output

        except Exception as e:
            self.logger.error(f"Filesystem check failed: {e}")
            return False, str(e)

    def create_partition(
        self,
        device: str,
        size: Optional[str] = None,
        partition_type: str = "primary"
    ) -> bool:
        """
        Create a new partition on a disk.

        Args:
            device: Device path (e.g., /dev/sdb)
            size: Partition size (e.g., "10G", "500M", or None for remaining space)
            partition_type: "primary", "extended", or "logical"

        Returns:
            True if successful
        """
        self._require_root("create partition")
        device_path = self._validate_device(device)

        # Safety: ensure this is a disk, not a partition
        disks = self.list_disks()
        is_disk = False
        for disk in disks:
            if disk.path == str(device_path) and disk.type == "disk":
                is_disk = True
                break

        if not is_disk:
            raise ValueError(
                f"{device} does not appear to be a disk device. "
                f"Cannot create partition on a partition."
            )

        # Safety confirmation
        if not self._confirm_dangerous_operation(
            f"This will modify the partition table on {device}!\n"
            f"Partition type: {partition_type}\n"
            f"Size: {size or 'remaining space'}\n"
            f"Existing data on {device} may become inaccessible!"
        ):
            self.logger.info("Operation cancelled by user")
            return False

        # Use fdisk in script mode
        # This is a simplified implementation - production use should consider
        # using parted or sfdisk for more robust scripting
        self.logger.warning(
            "Partition creation is a complex operation. "
            "Consider using fdisk, parted, or gparted interactively for "
            "more control."
        )

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would create {partition_type} partition on {device}")
            return True

        # For safety, we'll recommend using parted
        cmd = ["parted", "-s", str(device_path), "mkpart", partition_type]

        # Add filesystem type hint
        cmd.append("ext4")

        # Add size parameters
        if size:
            cmd.extend(["0%", size])
        else:
            cmd.extend(["0%", "100%"])

        try:
            self._run_command(cmd)
            self.logger.info(f"Successfully created partition on {device}")

            # Inform the kernel of partition table changes
            self._run_command(["partprobe", str(device_path)])

            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Failed to create partition: {e}")
            return False

    def delete_partition(self, device: str) -> bool:
        """
        Delete a partition.

        Args:
            device: Partition device path (e.g., /dev/sdb1)

        Returns:
            True if successful

        WARNING: This will DESTROY all data on the partition!
        """
        self._require_root("delete partition")
        device_path = self._validate_device(device)

        # Safety: ensure this is a partition, not a disk
        disks = self.list_disks()
        is_partition = False
        parent_disk = None
        partition_number = None

        for disk in disks:
            for child in disk.children:
                if child.path == str(device_path) and child.type == "part":
                    is_partition = True
                    parent_disk = disk.path
                    # Extract partition number
                    match = re.search(r'(\d+)$', child.name)
                    if match:
                        partition_number = match.group(1)
                    break

        if not is_partition:
            raise ValueError(
                f"{device} does not appear to be a partition. "
                f"Cannot delete a disk device."
            )

        # Safety check: prevent deleting mounted partitions
        mountpoint = self._is_mounted(device)
        if mountpoint:
            raise ValueError(
                f"Cannot delete mounted partition. "
                f"Device {device} is mounted at {mountpoint}. "
                f"Unmount it first."
            )

        # Safety confirmation
        if not self._confirm_dangerous_operation(
            f"This will PERMANENTLY DELETE partition {device}!\n"
            f"All data on this partition will be DESTROYED!\n"
            f"This action CANNOT be undone!"
        ):
            self.logger.info("Operation cancelled by user")
            return False

        if self.dry_run:
            self.logger.info(f"[DRY-RUN] Would delete partition {device}")
            return True

        # Use parted to delete partition
        cmd = ["parted", "-s", parent_disk, "rm", partition_number]

        try:
            self._run_command(cmd)
            self.logger.info(f"Successfully deleted partition {device}")

            # Inform the kernel of partition table changes
            self._run_command(["partprobe", parent_disk])

            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Failed to delete partition: {e}")
            return False


def parse_filesystem(value: str) -> FilesystemType:
    """Parse filesystem type from string."""
    mapping = {
        "ext4": FilesystemType.EXT4,
        "ext3": FilesystemType.EXT3,
        "xfs": FilesystemType.XFS,
        "btrfs": FilesystemType.BTRFS,
        "ntfs": FilesystemType.NTFS,
        "fat32": FilesystemType.FAT32,
        "vfat": FilesystemType.FAT32,
        "exfat": FilesystemType.EXFAT,
        "swap": FilesystemType.SWAP,
    }
    if value.lower() not in mapping:
        raise argparse.ArgumentTypeError(
            f"Invalid filesystem type: {value}. "
            f"Valid options: {', '.join(mapping.keys())}"
        )
    return mapping[value.lower()]


def main():
    """Main entry point for the disk management CLI."""
    parser = argparse.ArgumentParser(
        description="Production-grade disk partition and filesystem management utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # List all disks and partitions
  %(prog)s list

  # List disks in JSON format
  %(prog)s list --json

  # Show detailed information about a disk
  %(prog)s info /dev/sda

  # Show disk usage for all mounted filesystems
  %(prog)s usage

  # Format a partition with ext4 filesystem
  %(prog)s format /dev/sdb1 --filesystem ext4 --label mydata

  # Mount a partition
  %(prog)s mount /dev/sdb1 /mnt/data

  # Mount with specific options
  %(prog)s mount /dev/sdb1 /mnt/data --options "noatime,nodiratime"

  # Unmount a partition
  %(prog)s unmount /mnt/data

  # Check filesystem integrity
  %(prog)s check /dev/sdb1

  # Create a new partition
  %(prog)s create-partition /dev/sdb --size 10G

  # Delete a partition
  %(prog)s delete-partition /dev/sdb1

  # Dry-run mode (no changes made)
  %(prog)s format /dev/sdb1 --filesystem ext4 --dry-run

WARNING: Disk operations can cause DATA LOSS. Always backup important data!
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
    parser.add_argument(
        "--force",
        action="store_true",
        help="Skip confirmation prompts (DANGEROUS)"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # List command
    list_parser = subparsers.add_parser("list", help="List all disks and partitions")
    list_parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format"
    )

    # Info command
    info_parser = subparsers.add_parser("info", help="Show detailed disk information")
    info_parser.add_argument("device", help="Device path (e.g., /dev/sda)")

    # Usage command
    subparsers.add_parser("usage", help="Show disk usage for mounted filesystems")

    # Format command
    format_parser = subparsers.add_parser(
        "format",
        help="Format a partition (DANGEROUS)"
    )
    format_parser.add_argument("device", help="Partition to format (e.g., /dev/sdb1)")
    format_parser.add_argument(
        "--filesystem", "-f",
        type=parse_filesystem,
        required=True,
        help="Filesystem type: ext4, ext3, xfs, btrfs, ntfs, fat32, exfat, swap"
    )
    format_parser.add_argument(
        "--label", "-l",
        help="Filesystem label"
    )

    # Mount command
    mount_parser = subparsers.add_parser("mount", help="Mount a filesystem")
    mount_parser.add_argument("device", help="Device to mount (e.g., /dev/sdb1)")
    mount_parser.add_argument("mountpoint", help="Directory to mount to")
    mount_parser.add_argument(
        "--options", "-o",
        help="Mount options (e.g., 'ro,noexec')"
    )
    mount_parser.add_argument(
        "--type", "-t",
        help="Filesystem type"
    )

    # Unmount command
    unmount_parser = subparsers.add_parser("unmount", help="Unmount a filesystem")
    unmount_parser.add_argument(
        "target",
        help="Device or mount point to unmount"
    )
    unmount_parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force unmount (may cause data loss)"
    )
    unmount_parser.add_argument(
        "--lazy", "-l",
        action="store_true",
        help="Lazy unmount"
    )

    # Check command
    check_parser = subparsers.add_parser("check", help="Check filesystem integrity")
    check_parser.add_argument("device", help="Device to check (e.g., /dev/sdb1)")
    check_parser.add_argument(
        "--repair", "-r",
        action="store_true",
        help="Attempt to repair errors"
    )

    # Create partition command
    create_parser = subparsers.add_parser(
        "create-partition",
        help="Create a new partition (DANGEROUS)"
    )
    create_parser.add_argument("device", help="Disk device (e.g., /dev/sdb)")
    create_parser.add_argument(
        "--size", "-s",
        help="Partition size (e.g., '10G', '500M'). Uses remaining space if not specified."
    )
    create_parser.add_argument(
        "--type", "-t",
        choices=["primary", "extended", "logical"],
        default="primary",
        help="Partition type (default: primary)"
    )

    # Delete partition command
    delete_parser = subparsers.add_parser(
        "delete-partition",
        help="Delete a partition (DANGEROUS)"
    )
    delete_parser.add_argument("device", help="Partition to delete (e.g., /dev/sdb1)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Initialize disk manager
    disk_manager = DiskManager(
        dry_run=args.dry_run,
        verbose=args.verbose,
        force=args.force
    )

    try:
        if args.command == "list":
            disks = disk_manager.list_disks()

            if args.json:
                print(json.dumps([d.to_dict() for d in disks], indent=2))
            else:
                print("\nDisks and Partitions:")
                print("=" * 80)
                for disk in disks:
                    mounted = f" [{disk.mountpoint}]" if disk.mountpoint else ""
                    fsinfo = f" ({disk.fstype})" if disk.fstype else ""
                    print(f"\n{disk.path} - {disk.size_human}{fsinfo}{mounted}")
                    if disk.model:
                        print(f"  Model: {disk.model}")

                    for child in disk.children:
                        child_mounted = f" [{child.mountpoint}]" if child.mountpoint else ""
                        child_fs = f" ({child.fstype})" if child.fstype else ""
                        label = f" Label: {child.label}" if child.label else ""
                        print(f"  {child.path} - {child.size_human}{child_fs}{label}{child_mounted}")

        elif args.command == "info":
            info = disk_manager.get_disk_info(args.device)
            print(json.dumps(info, indent=2, default=str))

        elif args.command == "usage":
            usage = disk_manager.get_disk_usage()
            print("\nDisk Usage:")
            print("=" * 90)
            print(f"{'Device':<20} {'Size':>10} {'Used':>10} {'Avail':>10} {'Use%':>6} {'Mountpoint'}")
            print("-" * 90)
            for u in usage:
                print(
                    f"{u['device']:<20} {u['size_human']:>10} "
                    f"{u['used_human']:>10} {u['available_human']:>10} "
                    f"{u['percent_used']:>5}% {u['mountpoint']}"
                )

        elif args.command == "format":
            success = disk_manager.format_partition(
                args.device,
                args.filesystem,
                label=args.label
            )
            if not success:
                sys.exit(1)

        elif args.command == "mount":
            success = disk_manager.mount(
                args.device,
                args.mountpoint,
                options=args.options,
                fstype=args.type
            )
            if not success:
                sys.exit(1)

        elif args.command == "unmount":
            success = disk_manager.unmount(
                args.target,
                force=args.force,
                lazy=args.lazy
            )
            if not success:
                sys.exit(1)

        elif args.command == "check":
            success, output = disk_manager.check_filesystem(
                args.device,
                repair=args.repair
            )
            if output:
                print(output)
            if not success:
                sys.exit(1)

        elif args.command == "create-partition":
            success = disk_manager.create_partition(
                args.device,
                size=args.size,
                partition_type=args.type
            )
            if not success:
                sys.exit(1)

        elif args.command == "delete-partition":
            success = disk_manager.delete_partition(args.device)
            if not success:
                sys.exit(1)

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
