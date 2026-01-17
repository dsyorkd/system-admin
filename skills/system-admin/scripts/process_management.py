#!/usr/bin/env python3
"""
Process Management Tool - Production-grade process monitoring and management.

This script provides comprehensive process management capabilities including
listing, monitoring, searching, and managing system processes with detailed
resource usage information.

Features:
- List all processes with filtering options
- Monitor specific processes in real-time
- Search processes by name, PID, or user
- View detailed process information
- Kill or send signals to processes
- Monitor process resource usage over time
- Tree view of process hierarchies
- Multiple output formats (text, JSON, CSV)

Example Usage:
    # List all processes
    $ python3 process_management.py list

    # List top 10 processes by CPU usage
    $ python3 process_management.py list --sort cpu --limit 10

    # Search for processes by name
    $ python3 process_management.py search python

    # Get detailed info about a specific process
    $ python3 process_management.py info 1234

    # Monitor a process in real-time
    $ python3 process_management.py monitor 1234 --interval 2

    # Kill a process gracefully
    $ python3 process_management.py kill 1234

    # Force kill a process
    $ python3 process_management.py kill 1234 --signal SIGKILL

    # Show process tree
    $ python3 process_management.py tree

Security Considerations:
- Process killing requires appropriate permissions
- Some process information requires elevated privileges
- Be cautious when killing system processes
- Always verify PID before killing processes

Author: System Administration Toolkit
Version: 1.0.0
License: MIT
"""

import argparse
import csv
import io
import json
import logging
import os
import signal
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

try:
    import psutil
except ImportError:
    print("Error: psutil library is required. Install with: pip install psutil", file=sys.stderr)
    sys.exit(1)


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class ProcessStatus(Enum):
    """Process status types."""
    RUNNING = "running"
    SLEEPING = "sleeping"
    DISK_SLEEP = "disk-sleep"
    STOPPED = "stopped"
    ZOMBIE = "zombie"
    DEAD = "dead"
    UNKNOWN = "unknown"


@dataclass
class ProcessInfo:
    """Detailed process information."""
    pid: int
    name: str
    status: str
    username: str
    cpu_percent: float
    memory_percent: float
    memory_rss_mb: float
    memory_vms_mb: float
    num_threads: int
    create_time: str
    cmdline: str
    cwd: str = ""
    ppid: int = 0
    nice: int = 0
    num_fds: int = 0
    connections: int = 0
    open_files: int = 0
    children: list = field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "pid": self.pid,
            "name": self.name,
            "status": self.status,
            "username": self.username,
            "cpu_percent": self.cpu_percent,
            "memory_percent": self.memory_percent,
            "memory_rss_mb": self.memory_rss_mb,
            "memory_vms_mb": self.memory_vms_mb,
            "num_threads": self.num_threads,
            "create_time": self.create_time,
            "cmdline": self.cmdline,
            "cwd": self.cwd,
            "ppid": self.ppid,
            "nice": self.nice,
            "num_fds": self.num_fds,
            "connections": self.connections,
            "open_files": self.open_files,
            "children": self.children
        }


class ProcessManager:
    """
    Process management toolkit with comprehensive monitoring and control.

    Provides process listing, searching, monitoring, and management capabilities.
    """

    # Signal name to number mapping
    SIGNALS = {
        'SIGHUP': signal.SIGHUP,
        'SIGINT': signal.SIGINT,
        'SIGQUIT': signal.SIGQUIT,
        'SIGKILL': signal.SIGKILL,
        'SIGTERM': signal.SIGTERM,
        'SIGSTOP': signal.SIGSTOP,
        'SIGCONT': signal.SIGCONT,
        'SIGUSR1': signal.SIGUSR1,
        'SIGUSR2': signal.SIGUSR2,
    }

    def __init__(self):
        """Initialize the process manager."""
        self._running = True

    def get_process_info(self, pid: int, include_children: bool = False) -> Optional[ProcessInfo]:
        """
        Get detailed information about a specific process.

        Args:
            pid: Process ID
            include_children: If True, include child process information

        Returns:
            ProcessInfo object or None if process not found
        """
        try:
            proc = psutil.Process(pid)

            with proc.oneshot():
                try:
                    cpu_percent = proc.cpu_percent(interval=0.1)
                except psutil.AccessDenied:
                    cpu_percent = 0.0

                try:
                    memory_info = proc.memory_info()
                    memory_rss_mb = memory_info.rss / (1024 * 1024)
                    memory_vms_mb = memory_info.vms / (1024 * 1024)
                except psutil.AccessDenied:
                    memory_rss_mb = 0.0
                    memory_vms_mb = 0.0

                try:
                    memory_percent = proc.memory_percent()
                except psutil.AccessDenied:
                    memory_percent = 0.0

                try:
                    username = proc.username()
                except psutil.AccessDenied:
                    username = "N/A"

                try:
                    cmdline = ' '.join(proc.cmdline())
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    cmdline = ""

                try:
                    cwd = proc.cwd()
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    cwd = ""

                try:
                    num_fds = proc.num_fds() if hasattr(proc, 'num_fds') else 0
                except (psutil.AccessDenied, AttributeError):
                    num_fds = 0

                try:
                    connections = len(proc.connections())
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    connections = 0

                try:
                    open_files = len(proc.open_files())
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    open_files = 0

                try:
                    nice = proc.nice()
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    nice = 0

                children = []
                if include_children:
                    try:
                        for child in proc.children(recursive=True):
                            try:
                                children.append({
                                    "pid": child.pid,
                                    "name": child.name()
                                })
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                pass
                    except (psutil.AccessDenied, psutil.ZombieProcess):
                        pass

                return ProcessInfo(
                    pid=proc.pid,
                    name=proc.name(),
                    status=proc.status(),
                    username=username,
                    cpu_percent=cpu_percent,
                    memory_percent=memory_percent,
                    memory_rss_mb=round(memory_rss_mb, 2),
                    memory_vms_mb=round(memory_vms_mb, 2),
                    num_threads=proc.num_threads(),
                    create_time=datetime.fromtimestamp(proc.create_time()).isoformat(),
                    cmdline=cmdline[:500] if cmdline else proc.name(),
                    cwd=cwd,
                    ppid=proc.ppid(),
                    nice=nice,
                    num_fds=num_fds,
                    connections=connections,
                    open_files=open_files,
                    children=children
                )

        except psutil.NoSuchProcess:
            logger.warning(f"Process {pid} not found")
            return None
        except psutil.AccessDenied:
            logger.warning(f"Access denied to process {pid}")
            return None
        except Exception as e:
            logger.error(f"Error getting process info for {pid}: {e}")
            return None

    def list_processes(
        self,
        sort_by: str = "cpu",
        limit: Optional[int] = None,
        filter_user: Optional[str] = None,
        filter_status: Optional[str] = None,
        min_cpu: float = 0.0,
        min_memory: float = 0.0
    ) -> list:
        """
        List all processes with optional filtering and sorting.

        Args:
            sort_by: Sort field (cpu, memory, pid, name, threads)
            limit: Maximum number of processes to return
            filter_user: Filter by username
            filter_status: Filter by process status
            min_cpu: Minimum CPU percentage threshold
            min_memory: Minimum memory percentage threshold

        Returns:
            List of ProcessInfo objects
        """
        processes = []

        # First pass to initialize CPU percentage
        for proc in psutil.process_iter():
            try:
                proc.cpu_percent()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        # Brief sleep for accurate CPU measurement
        time.sleep(0.1)

        for proc in psutil.process_iter(['pid', 'name', 'username', 'status',
                                          'cpu_percent', 'memory_percent',
                                          'memory_info', 'num_threads',
                                          'create_time', 'cmdline']):
            try:
                pinfo = proc.info

                # Apply filters
                if filter_user and pinfo.get('username') != filter_user:
                    continue

                if filter_status and pinfo.get('status') != filter_status:
                    continue

                cpu_pct = pinfo.get('cpu_percent', 0) or 0
                mem_pct = pinfo.get('memory_percent', 0) or 0

                if cpu_pct < min_cpu:
                    continue

                if mem_pct < min_memory:
                    continue

                memory_info = pinfo.get('memory_info')
                memory_rss_mb = memory_info.rss / (1024 * 1024) if memory_info else 0
                memory_vms_mb = memory_info.vms / (1024 * 1024) if memory_info else 0

                cmdline = pinfo.get('cmdline', [])
                cmdline_str = ' '.join(cmdline) if cmdline else pinfo.get('name', '')

                create_time = pinfo.get('create_time', 0)
                create_time_str = datetime.fromtimestamp(create_time).isoformat() if create_time else ""

                processes.append(ProcessInfo(
                    pid=pinfo['pid'],
                    name=pinfo.get('name', 'unknown'),
                    status=pinfo.get('status', 'unknown'),
                    username=pinfo.get('username', 'N/A'),
                    cpu_percent=round(cpu_pct, 1),
                    memory_percent=round(mem_pct, 1),
                    memory_rss_mb=round(memory_rss_mb, 2),
                    memory_vms_mb=round(memory_vms_mb, 2),
                    num_threads=pinfo.get('num_threads', 0),
                    create_time=create_time_str,
                    cmdline=cmdline_str[:200]
                ))

            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        # Sort processes
        sort_keys = {
            'cpu': lambda p: p.cpu_percent,
            'memory': lambda p: p.memory_percent,
            'pid': lambda p: p.pid,
            'name': lambda p: p.name.lower(),
            'threads': lambda p: p.num_threads,
            'rss': lambda p: p.memory_rss_mb
        }

        if sort_by in sort_keys:
            reverse = sort_by in ('cpu', 'memory', 'threads', 'rss')
            processes.sort(key=sort_keys[sort_by], reverse=reverse)

        if limit:
            processes = processes[:limit]

        return processes

    def search_processes(
        self,
        pattern: str,
        search_cmdline: bool = True,
        case_sensitive: bool = False
    ) -> list:
        """
        Search for processes by name or command line.

        Args:
            pattern: Search pattern
            search_cmdline: If True, also search in command line
            case_sensitive: If True, perform case-sensitive search

        Returns:
            List of matching ProcessInfo objects
        """
        matches = []

        if not case_sensitive:
            pattern = pattern.lower()

        for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'username']):
            try:
                pinfo = proc.info
                name = pinfo.get('name', '')
                cmdline = ' '.join(pinfo.get('cmdline', []) or [])

                if not case_sensitive:
                    name = name.lower()
                    cmdline = cmdline.lower()

                # Check for match
                if pattern in name or (search_cmdline and pattern in cmdline):
                    proc_info = self.get_process_info(pinfo['pid'])
                    if proc_info:
                        matches.append(proc_info)

            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        return matches

    def kill_process(
        self,
        pid: int,
        signal_name: str = "SIGTERM",
        timeout: float = 5.0
    ) -> dict:
        """
        Send a signal to a process.

        Args:
            pid: Process ID to signal
            signal_name: Signal to send (SIGTERM, SIGKILL, etc.)
            timeout: Timeout to wait for process termination

        Returns:
            Dictionary with result information
        """
        result = {
            "pid": pid,
            "signal": signal_name,
            "success": False,
            "message": "",
            "terminated": False
        }

        try:
            proc = psutil.Process(pid)
            proc_name = proc.name()

            # Validate signal
            signal_name = signal_name.upper()
            if not signal_name.startswith('SIG'):
                signal_name = 'SIG' + signal_name

            if signal_name not in self.SIGNALS:
                result["message"] = f"Invalid signal: {signal_name}"
                return result

            sig = self.SIGNALS[signal_name]

            # Send signal
            logger.info(f"Sending {signal_name} to process {pid} ({proc_name})")
            proc.send_signal(sig)
            result["success"] = True
            result["message"] = f"Signal {signal_name} sent to process {pid} ({proc_name})"

            # Wait for termination if SIGTERM or SIGKILL
            if signal_name in ('SIGTERM', 'SIGKILL'):
                try:
                    proc.wait(timeout=timeout)
                    result["terminated"] = True
                    result["message"] += " - Process terminated"
                except psutil.TimeoutExpired:
                    result["message"] += f" - Process still running after {timeout}s"

        except psutil.NoSuchProcess:
            result["message"] = f"Process {pid} not found"
        except psutil.AccessDenied:
            result["message"] = f"Access denied to process {pid}. Try running with elevated privileges."
        except Exception as e:
            result["message"] = f"Error killing process {pid}: {str(e)}"
            logger.error(result["message"])

        return result

    def kill_by_name(
        self,
        name: str,
        signal_name: str = "SIGTERM",
        exact_match: bool = False
    ) -> list:
        """
        Kill all processes matching a name.

        Args:
            name: Process name to match
            signal_name: Signal to send
            exact_match: If True, require exact name match

        Returns:
            List of result dictionaries for each process
        """
        results = []

        for proc in psutil.process_iter(['pid', 'name']):
            try:
                proc_name = proc.info['name']

                if exact_match:
                    if proc_name == name:
                        results.append(self.kill_process(proc.info['pid'], signal_name))
                else:
                    if name.lower() in proc_name.lower():
                        results.append(self.kill_process(proc.info['pid'], signal_name))

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        return results

    def get_process_tree(self, root_pid: Optional[int] = None) -> list:
        """
        Get process tree hierarchy.

        Args:
            root_pid: Root process ID (None for all processes)

        Returns:
            List of process tree nodes
        """
        def build_tree(pid: int, level: int = 0) -> dict:
            try:
                proc = psutil.Process(pid)
                node = {
                    "pid": pid,
                    "name": proc.name(),
                    "level": level,
                    "children": []
                }

                try:
                    for child in proc.children(recursive=False):
                        child_node = build_tree(child.pid, level + 1)
                        if child_node:
                            node["children"].append(child_node)
                except psutil.AccessDenied:
                    pass

                return node

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                return None

        if root_pid:
            tree = build_tree(root_pid)
            return [tree] if tree else []
        else:
            # Find all root processes (those with no parent or parent is init/systemd)
            trees = []
            for proc in psutil.process_iter(['pid', 'ppid']):
                try:
                    if proc.info['ppid'] == 0 or proc.info['ppid'] == 1:
                        tree = build_tree(proc.info['pid'])
                        if tree:
                            trees.append(tree)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            return trees

    def monitor_process(
        self,
        pid: int,
        interval: float = 1.0,
        duration: Optional[float] = None,
        callback=None
    ) -> list:
        """
        Monitor a process over time.

        Args:
            pid: Process ID to monitor
            interval: Monitoring interval in seconds
            duration: Total monitoring duration (None for continuous)
            callback: Optional callback function for each sample

        Returns:
            List of ProcessInfo samples
        """
        samples = []
        start_time = time.time()

        try:
            proc = psutil.Process(pid)

            while self._running:
                proc_info = self.get_process_info(pid)

                if proc_info is None:
                    logger.warning(f"Process {pid} no longer exists")
                    break

                samples.append(proc_info)

                if callback:
                    callback(proc_info)

                if duration and (time.time() - start_time) >= duration:
                    break

                time.sleep(interval)

        except psutil.NoSuchProcess:
            logger.warning(f"Process {pid} not found")
        except KeyboardInterrupt:
            logger.info("Monitoring interrupted")

        return samples

    def get_resource_usage_summary(self) -> dict:
        """
        Get overall resource usage summary by user and process type.

        Returns:
            Dictionary with resource usage summary
        """
        by_user = {}
        by_name = {}
        total_cpu = 0.0
        total_memory = 0.0

        for proc in psutil.process_iter(['pid', 'name', 'username', 'cpu_percent', 'memory_percent']):
            try:
                pinfo = proc.info
                cpu = pinfo.get('cpu_percent', 0) or 0
                mem = pinfo.get('memory_percent', 0) or 0
                user = pinfo.get('username', 'unknown')
                name = pinfo.get('name', 'unknown')

                total_cpu += cpu
                total_memory += mem

                # Aggregate by user
                if user not in by_user:
                    by_user[user] = {"cpu": 0, "memory": 0, "count": 0}
                by_user[user]["cpu"] += cpu
                by_user[user]["memory"] += mem
                by_user[user]["count"] += 1

                # Aggregate by process name
                if name not in by_name:
                    by_name[name] = {"cpu": 0, "memory": 0, "count": 0}
                by_name[name]["cpu"] += cpu
                by_name[name]["memory"] += mem
                by_name[name]["count"] += 1

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # Round values
        for user in by_user:
            by_user[user]["cpu"] = round(by_user[user]["cpu"], 1)
            by_user[user]["memory"] = round(by_user[user]["memory"], 1)

        for name in by_name:
            by_name[name]["cpu"] = round(by_name[name]["cpu"], 1)
            by_name[name]["memory"] = round(by_name[name]["memory"], 1)

        # Sort by resource usage
        top_users = sorted(by_user.items(), key=lambda x: x[1]["cpu"] + x[1]["memory"], reverse=True)[:10]
        top_processes = sorted(by_name.items(), key=lambda x: x[1]["cpu"] + x[1]["memory"], reverse=True)[:10]

        return {
            "timestamp": datetime.now().isoformat(),
            "total_cpu_percent": round(total_cpu, 1),
            "total_memory_percent": round(total_memory, 1),
            "process_count": len(by_name),
            "top_users": dict(top_users),
            "top_processes": dict(top_processes)
        }

    def stop(self):
        """Stop continuous monitoring."""
        self._running = False


def format_text_output(data: Any, output_type: str = "list") -> str:
    """Format output as human-readable text."""
    lines = []

    if output_type == "list":
        # Process list format
        lines.append(f"{'PID':>8} {'USER':<12} {'CPU%':>6} {'MEM%':>6} {'RSS MB':>10} {'THR':>5} {'STATUS':<12} NAME")
        lines.append("-" * 100)

        for proc in data:
            lines.append(
                f"{proc.pid:>8} {proc.username[:12]:<12} {proc.cpu_percent:>6.1f} "
                f"{proc.memory_percent:>6.1f} {proc.memory_rss_mb:>10.1f} {proc.num_threads:>5} "
                f"{proc.status:<12} {proc.name[:40]}"
            )

    elif output_type == "info":
        # Single process info format
        proc = data
        lines.extend([
            "=" * 60,
            f"PROCESS INFORMATION - PID {proc.pid}",
            "=" * 60,
            f"Name:           {proc.name}",
            f"Status:         {proc.status}",
            f"User:           {proc.username}",
            f"Parent PID:     {proc.ppid}",
            f"Nice:           {proc.nice}",
            "-" * 60,
            "RESOURCE USAGE:",
            f"  CPU:          {proc.cpu_percent}%",
            f"  Memory:       {proc.memory_percent}% ({proc.memory_rss_mb:.1f} MB RSS)",
            f"  Virtual Mem:  {proc.memory_vms_mb:.1f} MB",
            f"  Threads:      {proc.num_threads}",
            f"  File Descs:   {proc.num_fds}",
            f"  Connections:  {proc.connections}",
            f"  Open Files:   {proc.open_files}",
            "-" * 60,
            f"Created:        {proc.create_time}",
            f"Working Dir:    {proc.cwd or 'N/A'}",
            f"Command Line:   {proc.cmdline[:80] if proc.cmdline else 'N/A'}",
        ])

        if proc.children:
            lines.append("-" * 60)
            lines.append(f"Children:       {len(proc.children)} processes")
            for child in proc.children[:10]:
                lines.append(f"                {child['pid']:>8} {child['name']}")

        lines.append("=" * 60)

    elif output_type == "tree":
        # Process tree format
        def print_tree(node: dict, prefix: str = ""):
            lines.append(f"{prefix}{node['pid']:>8} {node['name']}")
            for i, child in enumerate(node.get('children', [])):
                is_last = i == len(node['children']) - 1
                child_prefix = prefix + ("    " if is_last else "|   ")
                print_tree(child, child_prefix)

        for tree in data:
            print_tree(tree)

    elif output_type == "summary":
        # Resource summary format
        lines.extend([
            "=" * 60,
            "RESOURCE USAGE SUMMARY",
            "=" * 60,
            f"Timestamp:        {data['timestamp']}",
            f"Total CPU Usage:  {data['total_cpu_percent']}%",
            f"Total Memory:     {data['total_memory_percent']}%",
            f"Process Count:    {data['process_count']}",
            "-" * 60,
            "TOP USERS BY RESOURCE USAGE:",
        ])

        for user, stats in list(data['top_users'].items())[:5]:
            lines.append(f"  {user:<15} CPU: {stats['cpu']:>6.1f}%  Memory: {stats['memory']:>6.1f}%  Count: {stats['count']}")

        lines.append("-" * 60)
        lines.append("TOP PROCESSES BY RESOURCE USAGE:")

        for name, stats in list(data['top_processes'].items())[:10]:
            lines.append(f"  {name[:20]:<20} CPU: {stats['cpu']:>6.1f}%  Memory: {stats['memory']:>6.1f}%  Count: {stats['count']}")

        lines.append("=" * 60)

    elif output_type == "kill":
        # Kill result format
        for result in data:
            status = "OK" if result['success'] else "FAILED"
            lines.append(f"[{status}] PID {result['pid']}: {result['message']}")

    return "\n".join(lines)


def format_json_output(data: Any, output_type: str = "list") -> str:
    """Format output as JSON."""
    if output_type in ("list", "search", "monitor"):
        output = {
            "timestamp": datetime.now().isoformat(),
            "count": len(data),
            "processes": [p.to_dict() for p in data]
        }
    elif output_type == "info":
        output = data.to_dict()
    elif output_type in ("tree", "summary", "kill"):
        output = data
    else:
        output = data

    return json.dumps(output, indent=2)


def format_csv_output(data: Any, output_type: str = "list") -> str:
    """Format output as CSV."""
    output = io.StringIO()
    writer = csv.writer(output)

    if output_type in ("list", "search", "monitor"):
        writer.writerow([
            "pid", "name", "status", "username", "cpu_percent",
            "memory_percent", "memory_rss_mb", "num_threads", "create_time"
        ])

        for proc in data:
            writer.writerow([
                proc.pid, proc.name, proc.status, proc.username,
                proc.cpu_percent, proc.memory_percent, proc.memory_rss_mb,
                proc.num_threads, proc.create_time
            ])

    return output.getvalue()


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Process Management Tool - Monitor and manage system processes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s list                              # List all processes
  %(prog)s list --sort cpu --limit 10        # Top 10 by CPU
  %(prog)s list --user root                  # Processes by user
  %(prog)s search python                     # Search by name
  %(prog)s info 1234                         # Process details
  %(prog)s monitor 1234 --interval 2         # Monitor process
  %(prog)s kill 1234                         # Kill process (SIGTERM)
  %(prog)s kill 1234 --signal SIGKILL        # Force kill
  %(prog)s tree                              # Process tree
  %(prog)s summary                           # Resource summary

Signals:
  SIGTERM (default), SIGKILL, SIGHUP, SIGINT, SIGSTOP, SIGCONT

Exit Codes:
  0 - Success
  1 - Operation failed
  2 - Error occurred
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="Command")

    # List command
    list_parser = subparsers.add_parser("list", help="List processes")
    list_parser.add_argument("-s", "--sort", default="cpu",
                             choices=["cpu", "memory", "pid", "name", "threads", "rss"],
                             help="Sort field (default: cpu)")
    list_parser.add_argument("-l", "--limit", type=int,
                             help="Maximum number of processes")
    list_parser.add_argument("-u", "--user", help="Filter by username")
    list_parser.add_argument("--status", help="Filter by status")
    list_parser.add_argument("--min-cpu", type=float, default=0,
                             help="Minimum CPU percent")
    list_parser.add_argument("--min-memory", type=float, default=0,
                             help="Minimum memory percent")

    # Search command
    search_parser = subparsers.add_parser("search", help="Search processes")
    search_parser.add_argument("pattern", help="Search pattern")
    search_parser.add_argument("-c", "--cmdline", action="store_true",
                               default=True, help="Search in command line")
    search_parser.add_argument("-i", "--case-sensitive", action="store_true",
                               help="Case-sensitive search")

    # Info command
    info_parser = subparsers.add_parser("info", help="Get process information")
    info_parser.add_argument("pid", type=int, help="Process ID")
    info_parser.add_argument("--children", action="store_true",
                             help="Include child processes")

    # Monitor command
    monitor_parser = subparsers.add_parser("monitor", help="Monitor a process")
    monitor_parser.add_argument("pid", type=int, help="Process ID to monitor")
    monitor_parser.add_argument("-i", "--interval", type=float, default=1.0,
                                help="Monitoring interval (seconds)")
    monitor_parser.add_argument("-d", "--duration", type=float,
                                help="Total duration (seconds)")

    # Kill command
    kill_parser = subparsers.add_parser("kill", help="Kill a process")
    kill_parser.add_argument("pid", type=int, nargs="?", help="Process ID to kill")
    kill_parser.add_argument("-n", "--name", help="Process name to kill")
    kill_parser.add_argument("-s", "--signal", default="SIGTERM",
                             help="Signal to send (default: SIGTERM)")
    kill_parser.add_argument("--exact", action="store_true",
                             help="Exact name match only")

    # Tree command
    tree_parser = subparsers.add_parser("tree", help="Show process tree")
    tree_parser.add_argument("pid", type=int, nargs="?",
                             help="Root process ID (optional)")

    # Summary command
    subparsers.add_parser("summary", help="Resource usage summary")

    # Global options
    parser.add_argument("-f", "--format", choices=["text", "json", "csv"],
                        default="text", help="Output format (default: text)")
    parser.add_argument("-o", "--output", help="Output file")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Verbose output")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Quiet mode")

    return parser.parse_args()


def main():
    """Main entry point for process management."""
    args = parse_arguments()

    # Configure logging
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif args.quiet:
        logging.getLogger().setLevel(logging.ERROR)

    if not args.command:
        print("Error: No command specified. Use --help for usage.", file=sys.stderr)
        sys.exit(2)

    manager = ProcessManager()
    output_type = args.command
    data = None
    exit_code = 0

    try:
        if args.command == "list":
            data = manager.list_processes(
                sort_by=args.sort,
                limit=args.limit,
                filter_user=args.user,
                filter_status=args.status,
                min_cpu=args.min_cpu,
                min_memory=args.min_memory
            )

        elif args.command == "search":
            data = manager.search_processes(
                args.pattern,
                search_cmdline=args.cmdline,
                case_sensitive=args.case_sensitive
            )

        elif args.command == "info":
            data = manager.get_process_info(args.pid, include_children=args.children)
            if data is None:
                print(f"Error: Process {args.pid} not found", file=sys.stderr)
                sys.exit(1)

        elif args.command == "monitor":
            def print_sample(proc_info):
                print(f"[{datetime.now().strftime('%H:%M:%S')}] "
                      f"CPU: {proc_info.cpu_percent}% | "
                      f"MEM: {proc_info.memory_percent}% ({proc_info.memory_rss_mb}MB) | "
                      f"Threads: {proc_info.num_threads}")

            callback = print_sample if args.format == "text" else None
            data = manager.monitor_process(
                args.pid,
                interval=args.interval,
                duration=args.duration,
                callback=callback
            )

        elif args.command == "kill":
            if args.name:
                data = manager.kill_by_name(args.name, args.signal, args.exact)
            elif args.pid:
                data = [manager.kill_process(args.pid, args.signal)]
            else:
                print("Error: Must specify either PID or --name", file=sys.stderr)
                sys.exit(2)

            # Check if any kills failed
            if not any(r['success'] for r in data):
                exit_code = 1

        elif args.command == "tree":
            data = manager.get_process_tree(args.pid if hasattr(args, 'pid') else None)

        elif args.command == "summary":
            data = manager.get_resource_usage_summary()

    except KeyboardInterrupt:
        logger.info("Operation interrupted")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Error: {e}")
        sys.exit(2)

    # Format and output
    formatters = {
        "text": format_text_output,
        "json": format_json_output,
        "csv": format_csv_output
    }

    try:
        output = formatters[args.format](data, output_type)

        if args.output:
            with open(args.output, 'w') as f:
                f.write(output)
            if not args.quiet:
                logger.info(f"Output written to {args.output}")
        else:
            if output:
                print(output)

    except Exception as e:
        logger.error(f"Error formatting output: {e}")
        sys.exit(2)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
