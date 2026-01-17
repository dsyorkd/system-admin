#!/usr/bin/env python3
"""
Virtualization Management Script

A production-quality tool for managing virtual machines and containers across
multiple backends including libvirt (KVM/QEMU), Docker, and LXC.

This script provides a unified interface for common virtualization operations
including listing, starting, stopping, and monitoring virtualized workloads.

Features:
    - Multi-backend support (libvirt, Docker, LXC)
    - VM/container lifecycle management
    - Resource monitoring and reporting
    - Snapshot management
    - Health checks and status reporting

Requirements:
    - Python 3.8+
    - libvirt-python (for KVM/libvirt support)
    - docker (for Docker support)
    - lxc (for LXC support)
    - Root/sudo access for most operations

Example Usage:
    # List all VMs across all backends
    ./virtualization_management.py list --all-backends

    # Start a specific VM with libvirt
    ./virtualization_management.py start --backend libvirt --name my-vm

    # Stop a Docker container
    ./virtualization_management.py stop --backend docker --name my-container

    # Get resource usage for all running instances
    ./virtualization_management.py stats --backend all

    # Create a snapshot
    ./virtualization_management.py snapshot create --backend libvirt --name my-vm --snapshot-name backup1

    # Health check on all backends
    ./virtualization_management.py health --verbose

Author: System Administration Team
License: MIT
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional


# Configure logging
def setup_logging(verbose: bool = False, log_file: Optional[str] = None) -> logging.Logger:
    """
    Configure logging with appropriate handlers and formatters.

    Args:
        verbose: Enable debug-level logging if True
        log_file: Optional path to log file

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("virtualization_management")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)

    # Console handler
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_format = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler if specified
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s"
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    return logger


class BackendType(Enum):
    """Supported virtualization backend types."""
    LIBVIRT = "libvirt"
    DOCKER = "docker"
    LXC = "lxc"
    ALL = "all"


class InstanceState(Enum):
    """Possible states for virtual instances."""
    RUNNING = "running"
    STOPPED = "stopped"
    PAUSED = "paused"
    SUSPENDED = "suspended"
    UNKNOWN = "unknown"
    ERROR = "error"


@dataclass
class VirtualInstance:
    """Represents a virtual machine or container instance."""
    name: str
    backend: BackendType
    state: InstanceState
    instance_id: str = ""
    cpu_count: int = 0
    memory_mb: int = 0
    disk_gb: float = 0.0
    ip_addresses: list = field(default_factory=list)
    created_at: Optional[datetime] = None
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert instance to dictionary for JSON serialization."""
        return {
            "name": self.name,
            "backend": self.backend.value,
            "state": self.state.value,
            "instance_id": self.instance_id,
            "cpu_count": self.cpu_count,
            "memory_mb": self.memory_mb,
            "disk_gb": self.disk_gb,
            "ip_addresses": self.ip_addresses,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "metadata": self.metadata
        }


@dataclass
class ResourceStats:
    """Resource usage statistics for an instance."""
    instance_name: str
    cpu_percent: float = 0.0
    memory_used_mb: int = 0
    memory_total_mb: int = 0
    disk_read_bytes: int = 0
    disk_write_bytes: int = 0
    network_rx_bytes: int = 0
    network_tx_bytes: int = 0

    def to_dict(self) -> dict:
        """Convert stats to dictionary."""
        return {
            "instance_name": self.instance_name,
            "cpu_percent": round(self.cpu_percent, 2),
            "memory_used_mb": self.memory_used_mb,
            "memory_total_mb": self.memory_total_mb,
            "memory_percent": round(
                (self.memory_used_mb / self.memory_total_mb * 100)
                if self.memory_total_mb > 0 else 0, 2
            ),
            "disk_read_bytes": self.disk_read_bytes,
            "disk_write_bytes": self.disk_write_bytes,
            "network_rx_bytes": self.network_rx_bytes,
            "network_tx_bytes": self.network_tx_bytes
        }


class VirtualizationBackend(ABC):
    """Abstract base class for virtualization backends."""

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self._connected = False

    @abstractmethod
    def connect(self) -> bool:
        """Establish connection to the backend."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Close connection to the backend."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the backend is available on this system."""
        pass

    @abstractmethod
    def list_instances(self, include_stopped: bool = True) -> list[VirtualInstance]:
        """List all instances managed by this backend."""
        pass

    @abstractmethod
    def get_instance(self, name: str) -> Optional[VirtualInstance]:
        """Get details of a specific instance."""
        pass

    @abstractmethod
    def start_instance(self, name: str) -> bool:
        """Start an instance."""
        pass

    @abstractmethod
    def stop_instance(self, name: str, force: bool = False) -> bool:
        """Stop an instance."""
        pass

    @abstractmethod
    def restart_instance(self, name: str) -> bool:
        """Restart an instance."""
        pass

    @abstractmethod
    def get_stats(self, name: str) -> Optional[ResourceStats]:
        """Get resource usage statistics for an instance."""
        pass

    @abstractmethod
    def create_snapshot(self, name: str, snapshot_name: str, description: str = "") -> bool:
        """Create a snapshot of an instance."""
        pass

    @abstractmethod
    def list_snapshots(self, name: str) -> list[dict]:
        """List snapshots for an instance."""
        pass

    @abstractmethod
    def delete_snapshot(self, name: str, snapshot_name: str) -> bool:
        """Delete a snapshot."""
        pass


class LibvirtBackend(VirtualizationBackend):
    """Backend implementation for libvirt (KVM/QEMU)."""

    def __init__(self, logger: logging.Logger, uri: str = "qemu:///system"):
        super().__init__(logger)
        self.uri = uri
        self._conn = None
        self._libvirt = None

    def _import_libvirt(self) -> bool:
        """Attempt to import libvirt module."""
        if self._libvirt is not None:
            return True
        try:
            import libvirt
            self._libvirt = libvirt
            return True
        except ImportError:
            self.logger.warning("libvirt-python is not installed")
            return False

    def is_available(self) -> bool:
        """Check if libvirt is available."""
        if not self._import_libvirt():
            return False
        # Check if libvirtd service is running
        if shutil.which("virsh") is None:
            return False
        try:
            result = subprocess.run(
                ["virsh", "version"],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def connect(self) -> bool:
        """Connect to libvirt daemon."""
        if not self._import_libvirt():
            return False
        try:
            self._conn = self._libvirt.open(self.uri)
            if self._conn is None:
                self.logger.error(f"Failed to connect to libvirt at {self.uri}")
                return False
            self._connected = True
            self.logger.debug(f"Connected to libvirt at {self.uri}")
            return True
        except self._libvirt.libvirtError as e:
            self.logger.error(f"Libvirt connection error: {e}")
            return False

    def disconnect(self) -> None:
        """Close libvirt connection."""
        if self._conn:
            try:
                self._conn.close()
            except Exception as e:
                self.logger.warning(f"Error closing libvirt connection: {e}")
            finally:
                self._conn = None
                self._connected = False

    def _ensure_connected(self) -> bool:
        """Ensure we have an active connection."""
        if not self._connected or self._conn is None:
            return self.connect()
        return True

    def _get_state(self, domain) -> InstanceState:
        """Convert libvirt domain state to InstanceState."""
        try:
            state, _ = domain.state()
            state_map = {
                1: InstanceState.RUNNING,    # VIR_DOMAIN_RUNNING
                3: InstanceState.PAUSED,     # VIR_DOMAIN_PAUSED
                5: InstanceState.STOPPED,    # VIR_DOMAIN_SHUTOFF
                6: InstanceState.ERROR,      # VIR_DOMAIN_CRASHED
                7: InstanceState.SUSPENDED,  # VIR_DOMAIN_PMSUSPENDED
            }
            return state_map.get(state, InstanceState.UNKNOWN)
        except Exception:
            return InstanceState.UNKNOWN

    def list_instances(self, include_stopped: bool = True) -> list[VirtualInstance]:
        """List all VMs managed by libvirt."""
        if not self._ensure_connected():
            return []

        instances = []
        try:
            # Get all domains
            flags = 0
            if include_stopped:
                flags = self._libvirt.VIR_CONNECT_LIST_DOMAINS_ACTIVE | \
                        self._libvirt.VIR_CONNECT_LIST_DOMAINS_INACTIVE
            else:
                flags = self._libvirt.VIR_CONNECT_LIST_DOMAINS_ACTIVE

            domains = self._conn.listAllDomains(flags)

            for domain in domains:
                try:
                    info = domain.info()
                    instance = VirtualInstance(
                        name=domain.name(),
                        backend=BackendType.LIBVIRT,
                        state=self._get_state(domain),
                        instance_id=str(domain.UUIDString()),
                        cpu_count=info[3],
                        memory_mb=info[2] // 1024,  # Convert from KB
                        metadata={"persistent": domain.isPersistent()}
                    )
                    instances.append(instance)
                except Exception as e:
                    self.logger.warning(f"Error getting info for domain: {e}")
        except Exception as e:
            self.logger.error(f"Error listing libvirt domains: {e}")

        return instances

    def get_instance(self, name: str) -> Optional[VirtualInstance]:
        """Get details of a specific VM."""
        if not self._ensure_connected():
            return None

        try:
            domain = self._conn.lookupByName(name)
            info = domain.info()
            return VirtualInstance(
                name=domain.name(),
                backend=BackendType.LIBVIRT,
                state=self._get_state(domain),
                instance_id=str(domain.UUIDString()),
                cpu_count=info[3],
                memory_mb=info[2] // 1024,
                metadata={"persistent": domain.isPersistent()}
            )
        except Exception as e:
            self.logger.error(f"Error getting VM '{name}': {e}")
            return None

    def start_instance(self, name: str) -> bool:
        """Start a VM."""
        if not self._ensure_connected():
            return False

        try:
            domain = self._conn.lookupByName(name)
            if domain.isActive():
                self.logger.info(f"VM '{name}' is already running")
                return True
            domain.create()
            self.logger.info(f"Started VM '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error starting VM '{name}': {e}")
            return False

    def stop_instance(self, name: str, force: bool = False) -> bool:
        """Stop a VM."""
        if not self._ensure_connected():
            return False

        try:
            domain = self._conn.lookupByName(name)
            if not domain.isActive():
                self.logger.info(f"VM '{name}' is already stopped")
                return True

            if force:
                domain.destroy()
                self.logger.info(f"Force stopped VM '{name}'")
            else:
                domain.shutdown()
                self.logger.info(f"Initiated shutdown for VM '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error stopping VM '{name}': {e}")
            return False

    def restart_instance(self, name: str) -> bool:
        """Restart a VM."""
        if not self._ensure_connected():
            return False

        try:
            domain = self._conn.lookupByName(name)
            domain.reboot()
            self.logger.info(f"Restarted VM '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error restarting VM '{name}': {e}")
            return False

    def get_stats(self, name: str) -> Optional[ResourceStats]:
        """Get resource statistics for a VM."""
        if not self._ensure_connected():
            return None

        try:
            domain = self._conn.lookupByName(name)
            if not domain.isActive():
                return ResourceStats(instance_name=name)

            # Get CPU stats
            cpu_stats = domain.getCPUStats(True)
            info = domain.info()

            stats = ResourceStats(
                instance_name=name,
                cpu_percent=0.0,  # Would need sampling over time
                memory_used_mb=info[2] // 1024,
                memory_total_mb=info[1] // 1024,
            )

            # Get block device stats if available
            try:
                block_info = domain.blockStats("vda")
                if block_info:
                    stats.disk_read_bytes = block_info[0]
                    stats.disk_write_bytes = block_info[2]
            except Exception:
                pass

            # Get network stats if available
            try:
                net_info = domain.interfaceStats("vnet0")
                if net_info:
                    stats.network_rx_bytes = net_info[0]
                    stats.network_tx_bytes = net_info[4]
            except Exception:
                pass

            return stats
        except Exception as e:
            self.logger.error(f"Error getting stats for VM '{name}': {e}")
            return None

    def create_snapshot(self, name: str, snapshot_name: str, description: str = "") -> bool:
        """Create a snapshot of a VM."""
        if not self._ensure_connected():
            return False

        try:
            domain = self._conn.lookupByName(name)

            # Create snapshot XML
            snapshot_xml = f"""
            <domainsnapshot>
                <name>{snapshot_name}</name>
                <description>{description}</description>
            </domainsnapshot>
            """

            domain.snapshotCreateXML(snapshot_xml)
            self.logger.info(f"Created snapshot '{snapshot_name}' for VM '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error creating snapshot for VM '{name}': {e}")
            return False

    def list_snapshots(self, name: str) -> list[dict]:
        """List snapshots for a VM."""
        if not self._ensure_connected():
            return []

        snapshots = []
        try:
            domain = self._conn.lookupByName(name)
            snap_names = domain.snapshotListNames()

            for snap_name in snap_names:
                try:
                    snap = domain.snapshotLookupByName(snap_name)
                    snapshots.append({
                        "name": snap_name,
                        "created": datetime.now().isoformat(),  # Would parse from XML
                        "current": snap.isCurrent()
                    })
                except Exception as e:
                    self.logger.warning(f"Error getting snapshot '{snap_name}': {e}")
        except Exception as e:
            self.logger.error(f"Error listing snapshots for VM '{name}': {e}")

        return snapshots

    def delete_snapshot(self, name: str, snapshot_name: str) -> bool:
        """Delete a snapshot."""
        if not self._ensure_connected():
            return False

        try:
            domain = self._conn.lookupByName(name)
            snap = domain.snapshotLookupByName(snapshot_name)
            snap.delete()
            self.logger.info(f"Deleted snapshot '{snapshot_name}' from VM '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error deleting snapshot '{snapshot_name}': {e}")
            return False


class DockerBackend(VirtualizationBackend):
    """Backend implementation for Docker containers."""

    def __init__(self, logger: logging.Logger):
        super().__init__(logger)
        self._client = None
        self._docker = None

    def _import_docker(self) -> bool:
        """Attempt to import docker module."""
        if self._docker is not None:
            return True
        try:
            import docker
            self._docker = docker
            return True
        except ImportError:
            self.logger.warning("docker package is not installed")
            return False

    def is_available(self) -> bool:
        """Check if Docker is available."""
        if shutil.which("docker") is None:
            return False
        try:
            result = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                timeout=10
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def connect(self) -> bool:
        """Connect to Docker daemon."""
        if not self._import_docker():
            return False
        try:
            self._client = self._docker.from_env()
            self._client.ping()
            self._connected = True
            self.logger.debug("Connected to Docker daemon")
            return True
        except Exception as e:
            self.logger.error(f"Docker connection error: {e}")
            return False

    def disconnect(self) -> None:
        """Close Docker connection."""
        if self._client:
            try:
                self._client.close()
            except Exception:
                pass
            finally:
                self._client = None
                self._connected = False

    def _ensure_connected(self) -> bool:
        """Ensure we have an active connection."""
        if not self._connected or self._client is None:
            return self.connect()
        return True

    def _get_state(self, container) -> InstanceState:
        """Convert Docker container status to InstanceState."""
        status = container.status.lower()
        state_map = {
            "running": InstanceState.RUNNING,
            "paused": InstanceState.PAUSED,
            "exited": InstanceState.STOPPED,
            "dead": InstanceState.ERROR,
            "created": InstanceState.STOPPED,
            "restarting": InstanceState.RUNNING,
        }
        return state_map.get(status, InstanceState.UNKNOWN)

    def list_instances(self, include_stopped: bool = True) -> list[VirtualInstance]:
        """List all Docker containers."""
        if not self._ensure_connected():
            return []

        instances = []
        try:
            containers = self._client.containers.list(all=include_stopped)

            for container in containers:
                try:
                    container.reload()
                    attrs = container.attrs

                    # Extract IP addresses
                    ips = []
                    networks = attrs.get("NetworkSettings", {}).get("Networks", {})
                    for net_name, net_info in networks.items():
                        if net_info.get("IPAddress"):
                            ips.append(net_info["IPAddress"])

                    # Parse created timestamp
                    created = None
                    if attrs.get("Created"):
                        try:
                            created = datetime.fromisoformat(
                                attrs["Created"].replace("Z", "+00:00")
                            )
                        except Exception:
                            pass

                    instance = VirtualInstance(
                        name=container.name,
                        backend=BackendType.DOCKER,
                        state=self._get_state(container),
                        instance_id=container.short_id,
                        ip_addresses=ips,
                        created_at=created,
                        metadata={
                            "image": container.image.tags[0] if container.image.tags else "unknown",
                            "labels": container.labels
                        }
                    )
                    instances.append(instance)
                except Exception as e:
                    self.logger.warning(f"Error getting container info: {e}")
        except Exception as e:
            self.logger.error(f"Error listing Docker containers: {e}")

        return instances

    def get_instance(self, name: str) -> Optional[VirtualInstance]:
        """Get details of a specific container."""
        if not self._ensure_connected():
            return None

        try:
            container = self._client.containers.get(name)
            container.reload()
            attrs = container.attrs

            # Extract IP addresses
            ips = []
            networks = attrs.get("NetworkSettings", {}).get("Networks", {})
            for net_name, net_info in networks.items():
                if net_info.get("IPAddress"):
                    ips.append(net_info["IPAddress"])

            return VirtualInstance(
                name=container.name,
                backend=BackendType.DOCKER,
                state=self._get_state(container),
                instance_id=container.short_id,
                ip_addresses=ips,
                metadata={
                    "image": container.image.tags[0] if container.image.tags else "unknown",
                    "labels": container.labels
                }
            )
        except Exception as e:
            self.logger.error(f"Error getting container '{name}': {e}")
            return None

    def start_instance(self, name: str) -> bool:
        """Start a container."""
        if not self._ensure_connected():
            return False

        try:
            container = self._client.containers.get(name)
            if container.status == "running":
                self.logger.info(f"Container '{name}' is already running")
                return True
            container.start()
            self.logger.info(f"Started container '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error starting container '{name}': {e}")
            return False

    def stop_instance(self, name: str, force: bool = False) -> bool:
        """Stop a container."""
        if not self._ensure_connected():
            return False

        try:
            container = self._client.containers.get(name)
            if container.status != "running":
                self.logger.info(f"Container '{name}' is not running")
                return True

            if force:
                container.kill()
                self.logger.info(f"Force killed container '{name}'")
            else:
                container.stop(timeout=30)
                self.logger.info(f"Stopped container '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error stopping container '{name}': {e}")
            return False

    def restart_instance(self, name: str) -> bool:
        """Restart a container."""
        if not self._ensure_connected():
            return False

        try:
            container = self._client.containers.get(name)
            container.restart(timeout=30)
            self.logger.info(f"Restarted container '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error restarting container '{name}': {e}")
            return False

    def get_stats(self, name: str) -> Optional[ResourceStats]:
        """Get resource statistics for a container."""
        if not self._ensure_connected():
            return None

        try:
            container = self._client.containers.get(name)
            if container.status != "running":
                return ResourceStats(instance_name=name)

            # Get stats (non-streaming)
            stats = container.stats(stream=False)

            # Calculate CPU percentage
            cpu_percent = 0.0
            cpu_stats = stats.get("cpu_stats", {})
            precpu_stats = stats.get("precpu_stats", {})

            if cpu_stats and precpu_stats:
                cpu_delta = cpu_stats.get("cpu_usage", {}).get("total_usage", 0) - \
                           precpu_stats.get("cpu_usage", {}).get("total_usage", 0)
                system_delta = cpu_stats.get("system_cpu_usage", 0) - \
                              precpu_stats.get("system_cpu_usage", 0)

                if system_delta > 0 and cpu_delta > 0:
                    num_cpus = len(cpu_stats.get("cpu_usage", {}).get("percpu_usage", [1]))
                    cpu_percent = (cpu_delta / system_delta) * num_cpus * 100.0

            # Memory stats
            mem_stats = stats.get("memory_stats", {})
            mem_used = mem_stats.get("usage", 0) // (1024 * 1024)
            mem_limit = mem_stats.get("limit", 0) // (1024 * 1024)

            # Network stats
            net_rx = 0
            net_tx = 0
            networks = stats.get("networks", {})
            for iface, data in networks.items():
                net_rx += data.get("rx_bytes", 0)
                net_tx += data.get("tx_bytes", 0)

            return ResourceStats(
                instance_name=name,
                cpu_percent=cpu_percent,
                memory_used_mb=mem_used,
                memory_total_mb=mem_limit,
                network_rx_bytes=net_rx,
                network_tx_bytes=net_tx
            )
        except Exception as e:
            self.logger.error(f"Error getting stats for container '{name}': {e}")
            return None

    def create_snapshot(self, name: str, snapshot_name: str, description: str = "") -> bool:
        """Create a snapshot (commit) of a container."""
        if not self._ensure_connected():
            return False

        try:
            container = self._client.containers.get(name)
            container.commit(
                repository=snapshot_name,
                message=description
            )
            self.logger.info(f"Created image '{snapshot_name}' from container '{name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error creating snapshot for container '{name}': {e}")
            return False

    def list_snapshots(self, name: str) -> list[dict]:
        """List images that could be snapshots of this container.

        Note: Docker doesn't have native snapshot support like VMs.
        This returns images with matching repository name.
        """
        if not self._ensure_connected():
            return []

        snapshots = []
        try:
            images = self._client.images.list()
            for image in images:
                for tag in image.tags:
                    if name in tag:
                        snapshots.append({
                            "name": tag,
                            "id": image.short_id,
                            "created": image.attrs.get("Created", "")
                        })
        except Exception as e:
            self.logger.error(f"Error listing snapshots for container '{name}': {e}")

        return snapshots

    def delete_snapshot(self, name: str, snapshot_name: str) -> bool:
        """Delete an image (snapshot)."""
        if not self._ensure_connected():
            return False

        try:
            self._client.images.remove(snapshot_name)
            self.logger.info(f"Deleted image '{snapshot_name}'")
            return True
        except Exception as e:
            self.logger.error(f"Error deleting image '{snapshot_name}': {e}")
            return False


class LXCBackend(VirtualizationBackend):
    """Backend implementation for LXC containers."""

    def __init__(self, logger: logging.Logger):
        super().__init__(logger)

    def is_available(self) -> bool:
        """Check if LXC is available."""
        if shutil.which("lxc-ls") is None:
            return False
        try:
            result = subprocess.run(
                ["lxc-ls", "--version"],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def connect(self) -> bool:
        """LXC doesn't require explicit connection."""
        if self.is_available():
            self._connected = True
            self.logger.debug("LXC backend available")
            return True
        return False

    def disconnect(self) -> None:
        """LXC doesn't require explicit disconnection."""
        self._connected = False

    def _run_lxc_command(self, args: list, timeout: int = 30) -> tuple[bool, str, str]:
        """Run an LXC command and return success status and output."""
        try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result.returncode == 0, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            self.logger.error(f"LXC command timed out: {' '.join(args)}")
            return False, "", "Command timed out"
        except Exception as e:
            self.logger.error(f"Error running LXC command: {e}")
            return False, "", str(e)

    def _get_container_state(self, name: str) -> InstanceState:
        """Get the state of an LXC container."""
        success, stdout, _ = self._run_lxc_command(["lxc-info", "-n", name, "-s"])
        if not success:
            return InstanceState.UNKNOWN

        for line in stdout.split("\n"):
            if "State:" in line:
                state_str = line.split(":")[1].strip().lower()
                state_map = {
                    "running": InstanceState.RUNNING,
                    "stopped": InstanceState.STOPPED,
                    "frozen": InstanceState.PAUSED,
                }
                return state_map.get(state_str, InstanceState.UNKNOWN)

        return InstanceState.UNKNOWN

    def list_instances(self, include_stopped: bool = True) -> list[VirtualInstance]:
        """List all LXC containers."""
        if not self._connected:
            self.connect()

        instances = []

        # Get running containers
        success, stdout, _ = self._run_lxc_command(["lxc-ls", "-1", "--running"])
        running = set(stdout.strip().split("\n")) if success and stdout.strip() else set()

        # Get all containers if needed
        if include_stopped:
            success, stdout, _ = self._run_lxc_command(["lxc-ls", "-1"])
            all_containers = stdout.strip().split("\n") if success and stdout.strip() else []
        else:
            all_containers = list(running)

        for name in all_containers:
            if not name:
                continue

            state = InstanceState.RUNNING if name in running else InstanceState.STOPPED

            # Get detailed info
            ip_addresses = []
            success, stdout, _ = self._run_lxc_command(["lxc-info", "-n", name, "-i"])
            if success:
                for line in stdout.split("\n"):
                    if "IP:" in line:
                        ip = line.split(":")[1].strip()
                        if ip:
                            ip_addresses.append(ip)

            instance = VirtualInstance(
                name=name,
                backend=BackendType.LXC,
                state=state,
                ip_addresses=ip_addresses
            )
            instances.append(instance)

        return instances

    def get_instance(self, name: str) -> Optional[VirtualInstance]:
        """Get details of a specific LXC container."""
        success, stdout, _ = self._run_lxc_command(["lxc-info", "-n", name])
        if not success:
            return None

        state = self._get_container_state(name)
        ip_addresses = []

        for line in stdout.split("\n"):
            if "IP:" in line:
                ip = line.split(":")[1].strip()
                if ip:
                    ip_addresses.append(ip)

        return VirtualInstance(
            name=name,
            backend=BackendType.LXC,
            state=state,
            ip_addresses=ip_addresses
        )

    def start_instance(self, name: str) -> bool:
        """Start an LXC container."""
        success, _, stderr = self._run_lxc_command(["lxc-start", "-n", name])
        if success:
            self.logger.info(f"Started LXC container '{name}'")
        else:
            self.logger.error(f"Failed to start LXC container '{name}': {stderr}")
        return success

    def stop_instance(self, name: str, force: bool = False) -> bool:
        """Stop an LXC container."""
        cmd = ["lxc-stop", "-n", name]
        if force:
            cmd.append("-k")

        success, _, stderr = self._run_lxc_command(cmd)
        if success:
            self.logger.info(f"Stopped LXC container '{name}'")
        else:
            self.logger.error(f"Failed to stop LXC container '{name}': {stderr}")
        return success

    def restart_instance(self, name: str) -> bool:
        """Restart an LXC container."""
        if self.stop_instance(name):
            return self.start_instance(name)
        return False

    def get_stats(self, name: str) -> Optional[ResourceStats]:
        """Get resource statistics for an LXC container."""
        # LXC stats require parsing cgroup data
        # This is a simplified implementation
        success, stdout, _ = self._run_lxc_command(["lxc-info", "-n", name])
        if not success:
            return None

        stats = ResourceStats(instance_name=name)

        for line in stdout.split("\n"):
            if "Memory use:" in line:
                try:
                    mem_str = line.split(":")[1].strip()
                    # Parse memory string (e.g., "123.45 MiB")
                    value = float(mem_str.split()[0])
                    unit = mem_str.split()[1].lower()
                    if "gib" in unit:
                        value *= 1024
                    stats.memory_used_mb = int(value)
                except Exception:
                    pass

        return stats

    def create_snapshot(self, name: str, snapshot_name: str, description: str = "") -> bool:
        """Create a snapshot of an LXC container."""
        success, _, stderr = self._run_lxc_command([
            "lxc-snapshot", "-n", name, "-N", snapshot_name
        ])
        if success:
            self.logger.info(f"Created snapshot '{snapshot_name}' for LXC container '{name}'")
        else:
            self.logger.error(f"Failed to create snapshot: {stderr}")
        return success

    def list_snapshots(self, name: str) -> list[dict]:
        """List snapshots for an LXC container."""
        success, stdout, _ = self._run_lxc_command(["lxc-snapshot", "-n", name, "-L"])
        if not success:
            return []

        snapshots = []
        for line in stdout.strip().split("\n"):
            if line.strip():
                parts = line.split()
                if parts:
                    snapshots.append({"name": parts[0]})

        return snapshots

    def delete_snapshot(self, name: str, snapshot_name: str) -> bool:
        """Delete an LXC snapshot."""
        success, _, stderr = self._run_lxc_command([
            "lxc-snapshot", "-n", name, "-d", snapshot_name
        ])
        if success:
            self.logger.info(f"Deleted snapshot '{snapshot_name}' from LXC container '{name}'")
        else:
            self.logger.error(f"Failed to delete snapshot: {stderr}")
        return success


class VirtualizationManager:
    """Main manager class for handling multiple virtualization backends."""

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.backends: dict[BackendType, VirtualizationBackend] = {}
        self._initialize_backends()

    def _initialize_backends(self) -> None:
        """Initialize all available backends."""
        backend_classes = [
            (BackendType.LIBVIRT, LibvirtBackend),
            (BackendType.DOCKER, DockerBackend),
            (BackendType.LXC, LXCBackend),
        ]

        for backend_type, backend_class in backend_classes:
            try:
                backend = backend_class(self.logger)
                if backend.is_available():
                    self.backends[backend_type] = backend
                    self.logger.debug(f"{backend_type.value} backend is available")
                else:
                    self.logger.debug(f"{backend_type.value} backend is not available")
            except Exception as e:
                self.logger.warning(f"Error initializing {backend_type.value} backend: {e}")

    def get_backend(self, backend_type: BackendType) -> Optional[VirtualizationBackend]:
        """Get a specific backend."""
        return self.backends.get(backend_type)

    def get_available_backends(self) -> list[BackendType]:
        """Get list of available backends."""
        return list(self.backends.keys())

    def list_all_instances(self, include_stopped: bool = True) -> list[VirtualInstance]:
        """List instances from all backends."""
        all_instances = []
        for backend_type, backend in self.backends.items():
            try:
                if backend.connect():
                    instances = backend.list_instances(include_stopped)
                    all_instances.extend(instances)
            except Exception as e:
                self.logger.error(f"Error listing instances from {backend_type.value}: {e}")
        return all_instances

    def health_check(self) -> dict[str, Any]:
        """Perform health check on all backends."""
        health = {
            "timestamp": datetime.now().isoformat(),
            "backends": {},
            "total_running": 0,
            "total_stopped": 0,
            "issues": []
        }

        for backend_type, backend in self.backends.items():
            backend_health = {
                "available": True,
                "connected": False,
                "running_instances": 0,
                "stopped_instances": 0
            }

            try:
                if backend.connect():
                    backend_health["connected"] = True
                    instances = backend.list_instances(include_stopped=True)

                    for instance in instances:
                        if instance.state == InstanceState.RUNNING:
                            backend_health["running_instances"] += 1
                            health["total_running"] += 1
                        elif instance.state == InstanceState.STOPPED:
                            backend_health["stopped_instances"] += 1
                            health["total_stopped"] += 1
                        elif instance.state == InstanceState.ERROR:
                            health["issues"].append(
                                f"{backend_type.value}: {instance.name} is in error state"
                            )
            except Exception as e:
                backend_health["available"] = False
                health["issues"].append(f"{backend_type.value}: {str(e)}")

            health["backends"][backend_type.value] = backend_health

        health["healthy"] = len(health["issues"]) == 0
        return health

    def cleanup(self) -> None:
        """Clean up all backend connections."""
        for backend in self.backends.values():
            try:
                backend.disconnect()
            except Exception:
                pass


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="virtualization_management",
        description="""
Virtualization Management Tool

Manage virtual machines and containers across multiple backends including
libvirt (KVM/QEMU), Docker, and LXC from a single unified interface.

This tool provides common operations for VM/container lifecycle management,
resource monitoring, and snapshot management.
        """,
        epilog="""
Examples:
    # List all instances from all backends
    %(prog)s list --all-backends

    # Start a VM using libvirt
    %(prog)s start --backend libvirt --name my-vm

    # Get Docker container stats
    %(prog)s stats --backend docker --name my-container

    # Create a snapshot
    %(prog)s snapshot create --backend libvirt --name my-vm --snapshot-name backup1

    # Health check with verbose output
    %(prog)s health --verbose

For more information on a specific command, use: %(prog)s <command> --help
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    # Global arguments
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose output with debug messages"
    )
    parser.add_argument(
        "--log-file",
        type=str,
        help="Path to log file for persistent logging"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results in JSON format"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # List command
    list_parser = subparsers.add_parser(
        "list",
        help="List virtual machines and containers",
        description="List all virtual machines and containers from specified backends."
    )
    list_parser.add_argument(
        "--backend", "-b",
        type=str,
        choices=["libvirt", "docker", "lxc", "all"],
        default="all",
        help="Backend to query (default: all)"
    )
    list_parser.add_argument(
        "--all-backends",
        action="store_true",
        help="Query all available backends"
    )
    list_parser.add_argument(
        "--running-only",
        action="store_true",
        help="Only show running instances"
    )

    # Start command
    start_parser = subparsers.add_parser(
        "start",
        help="Start a virtual machine or container",
        description="Start a stopped virtual machine or container."
    )
    start_parser.add_argument(
        "--backend", "-b",
        type=str,
        choices=["libvirt", "docker", "lxc"],
        required=True,
        help="Backend managing the instance"
    )
    start_parser.add_argument(
        "--name", "-n",
        type=str,
        required=True,
        help="Name of the instance to start"
    )

    # Stop command
    stop_parser = subparsers.add_parser(
        "stop",
        help="Stop a virtual machine or container",
        description="Stop a running virtual machine or container."
    )
    stop_parser.add_argument(
        "--backend", "-b",
        type=str,
        choices=["libvirt", "docker", "lxc"],
        required=True,
        help="Backend managing the instance"
    )
    stop_parser.add_argument(
        "--name", "-n",
        type=str,
        required=True,
        help="Name of the instance to stop"
    )
    stop_parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force stop (kill) the instance"
    )

    # Restart command
    restart_parser = subparsers.add_parser(
        "restart",
        help="Restart a virtual machine or container",
        description="Restart a virtual machine or container."
    )
    restart_parser.add_argument(
        "--backend", "-b",
        type=str,
        choices=["libvirt", "docker", "lxc"],
        required=True,
        help="Backend managing the instance"
    )
    restart_parser.add_argument(
        "--name", "-n",
        type=str,
        required=True,
        help="Name of the instance to restart"
    )

    # Stats command
    stats_parser = subparsers.add_parser(
        "stats",
        help="Get resource usage statistics",
        description="Get CPU, memory, disk, and network statistics for instances."
    )
    stats_parser.add_argument(
        "--backend", "-b",
        type=str,
        choices=["libvirt", "docker", "lxc", "all"],
        default="all",
        help="Backend to query (default: all)"
    )
    stats_parser.add_argument(
        "--name", "-n",
        type=str,
        help="Name of specific instance (optional, all if not specified)"
    )

    # Snapshot command group
    snapshot_parser = subparsers.add_parser(
        "snapshot",
        help="Manage snapshots",
        description="Create, list, and delete snapshots of virtual machines and containers."
    )
    snapshot_subparsers = snapshot_parser.add_subparsers(dest="snapshot_action")

    # Snapshot create
    snap_create = snapshot_subparsers.add_parser("create", help="Create a snapshot")
    snap_create.add_argument("--backend", "-b", type=str, required=True,
                            choices=["libvirt", "docker", "lxc"])
    snap_create.add_argument("--name", "-n", type=str, required=True,
                            help="Instance name")
    snap_create.add_argument("--snapshot-name", "-s", type=str, required=True,
                            help="Name for the snapshot")
    snap_create.add_argument("--description", "-d", type=str, default="",
                            help="Snapshot description")

    # Snapshot list
    snap_list = snapshot_subparsers.add_parser("list", help="List snapshots")
    snap_list.add_argument("--backend", "-b", type=str, required=True,
                          choices=["libvirt", "docker", "lxc"])
    snap_list.add_argument("--name", "-n", type=str, required=True,
                          help="Instance name")

    # Snapshot delete
    snap_delete = snapshot_subparsers.add_parser("delete", help="Delete a snapshot")
    snap_delete.add_argument("--backend", "-b", type=str, required=True,
                            choices=["libvirt", "docker", "lxc"])
    snap_delete.add_argument("--name", "-n", type=str, required=True,
                            help="Instance name")
    snap_delete.add_argument("--snapshot-name", "-s", type=str, required=True,
                            help="Snapshot name to delete")

    # Health command
    health_parser = subparsers.add_parser(
        "health",
        help="Check health of virtualization backends",
        description="Perform health checks on all available virtualization backends."
    )

    # Info command
    info_parser = subparsers.add_parser(
        "info",
        help="Get detailed information about an instance",
        description="Get detailed information about a specific instance."
    )
    info_parser.add_argument(
        "--backend", "-b",
        type=str,
        choices=["libvirt", "docker", "lxc"],
        required=True,
        help="Backend managing the instance"
    )
    info_parser.add_argument(
        "--name", "-n",
        type=str,
        required=True,
        help="Name of the instance"
    )

    return parser


def format_output(data: Any, as_json: bool = False) -> str:
    """Format output data for display."""
    if as_json:
        return json.dumps(data, indent=2, default=str)

    if isinstance(data, list):
        if not data:
            return "No items found."

        if isinstance(data[0], VirtualInstance):
            lines = [f"{'Name':<25} {'Backend':<10} {'State':<12} {'ID':<15}"]
            lines.append("-" * 65)
            for item in data:
                lines.append(
                    f"{item.name:<25} {item.backend.value:<10} "
                    f"{item.state.value:<12} {item.instance_id[:12]:<15}"
                )
            return "\n".join(lines)

        if isinstance(data[0], ResourceStats):
            lines = [f"{'Name':<25} {'CPU %':<8} {'Mem Used':<12} {'Mem Total':<12}"]
            lines.append("-" * 60)
            for item in data:
                lines.append(
                    f"{item.instance_name:<25} {item.cpu_percent:<8.1f} "
                    f"{item.memory_used_mb:<12} {item.memory_total_mb:<12}"
                )
            return "\n".join(lines)

        if isinstance(data[0], dict):
            # Generic dict list formatting
            if not data:
                return "No items found."
            lines = []
            for item in data:
                lines.append(str(item))
            return "\n".join(lines)

    if isinstance(data, dict):
        # Health check output
        if "healthy" in data:
            lines = [f"Health Check - {data['timestamp']}"]
            lines.append("=" * 50)
            lines.append(f"Overall Health: {'HEALTHY' if data['healthy'] else 'UNHEALTHY'}")
            lines.append(f"Total Running: {data['total_running']}")
            lines.append(f"Total Stopped: {data['total_stopped']}")
            lines.append("")
            lines.append("Backends:")
            for backend, info in data['backends'].items():
                status = "OK" if info['connected'] else "DISCONNECTED"
                lines.append(f"  {backend}: {status}")
                lines.append(f"    Running: {info['running_instances']}, Stopped: {info['stopped_instances']}")

            if data['issues']:
                lines.append("")
                lines.append("Issues:")
                for issue in data['issues']:
                    lines.append(f"  - {issue}")

            return "\n".join(lines)

        return json.dumps(data, indent=2, default=str)

    if isinstance(data, VirtualInstance):
        lines = [f"Instance: {data.name}"]
        lines.append("=" * 40)
        lines.append(f"Backend:    {data.backend.value}")
        lines.append(f"State:      {data.state.value}")
        lines.append(f"ID:         {data.instance_id}")
        lines.append(f"CPUs:       {data.cpu_count}")
        lines.append(f"Memory:     {data.memory_mb} MB")
        if data.ip_addresses:
            lines.append(f"IPs:        {', '.join(data.ip_addresses)}")
        if data.created_at:
            lines.append(f"Created:    {data.created_at}")
        return "\n".join(lines)

    return str(data)


def main() -> int:
    """Main entry point for the script."""
    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    # Setup logging
    logger = setup_logging(args.verbose, args.log_file)

    # Initialize manager
    manager = VirtualizationManager(logger)

    try:
        # Check for available backends
        available = manager.get_available_backends()
        if not available:
            logger.error("No virtualization backends are available on this system")
            return 1

        logger.debug(f"Available backends: {[b.value for b in available]}")

        result = None

        if args.command == "list":
            backend_type = BackendType(args.backend)
            if backend_type == BackendType.ALL or args.all_backends:
                instances = manager.list_all_instances(not args.running_only)
            else:
                backend = manager.get_backend(backend_type)
                if not backend:
                    logger.error(f"Backend {args.backend} is not available")
                    return 1
                backend.connect()
                instances = backend.list_instances(not args.running_only)

            result = [i.to_dict() for i in instances] if args.json else instances

        elif args.command == "start":
            backend_type = BackendType(args.backend)
            backend = manager.get_backend(backend_type)
            if not backend:
                logger.error(f"Backend {args.backend} is not available")
                return 1

            success = backend.start_instance(args.name)
            result = {"success": success, "instance": args.name, "action": "start"}

        elif args.command == "stop":
            backend_type = BackendType(args.backend)
            backend = manager.get_backend(backend_type)
            if not backend:
                logger.error(f"Backend {args.backend} is not available")
                return 1

            success = backend.stop_instance(args.name, args.force)
            result = {"success": success, "instance": args.name, "action": "stop"}

        elif args.command == "restart":
            backend_type = BackendType(args.backend)
            backend = manager.get_backend(backend_type)
            if not backend:
                logger.error(f"Backend {args.backend} is not available")
                return 1

            success = backend.restart_instance(args.name)
            result = {"success": success, "instance": args.name, "action": "restart"}

        elif args.command == "stats":
            backend_type = BackendType(args.backend)
            stats_list = []

            if backend_type == BackendType.ALL:
                for bt, backend in manager.backends.items():
                    if backend.connect():
                        instances = backend.list_instances(include_stopped=False)
                        for instance in instances:
                            if args.name and instance.name != args.name:
                                continue
                            stats = backend.get_stats(instance.name)
                            if stats:
                                stats_list.append(stats)
            else:
                backend = manager.get_backend(backend_type)
                if backend and backend.connect():
                    if args.name:
                        stats = backend.get_stats(args.name)
                        if stats:
                            stats_list.append(stats)
                    else:
                        instances = backend.list_instances(include_stopped=False)
                        for instance in instances:
                            stats = backend.get_stats(instance.name)
                            if stats:
                                stats_list.append(stats)

            result = [s.to_dict() for s in stats_list] if args.json else stats_list

        elif args.command == "snapshot":
            backend_type = BackendType(args.backend)
            backend = manager.get_backend(backend_type)
            if not backend:
                logger.error(f"Backend {args.backend} is not available")
                return 1

            backend.connect()

            if args.snapshot_action == "create":
                success = backend.create_snapshot(
                    args.name,
                    args.snapshot_name,
                    args.description
                )
                result = {"success": success, "action": "create_snapshot"}

            elif args.snapshot_action == "list":
                snapshots = backend.list_snapshots(args.name)
                result = snapshots

            elif args.snapshot_action == "delete":
                success = backend.delete_snapshot(args.name, args.snapshot_name)
                result = {"success": success, "action": "delete_snapshot"}

            else:
                parser.parse_args(["snapshot", "--help"])
                return 0

        elif args.command == "health":
            result = manager.health_check()

        elif args.command == "info":
            backend_type = BackendType(args.backend)
            backend = manager.get_backend(backend_type)
            if not backend:
                logger.error(f"Backend {args.backend} is not available")
                return 1

            backend.connect()
            instance = backend.get_instance(args.name)
            if instance:
                result = instance.to_dict() if args.json else instance
            else:
                logger.error(f"Instance '{args.name}' not found")
                return 1

        # Output result
        if result is not None:
            print(format_output(result, args.json))

        return 0

    except KeyboardInterrupt:
        logger.info("Operation cancelled by user")
        return 130
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return 1
    finally:
        manager.cleanup()


if __name__ == "__main__":
    sys.exit(main())
