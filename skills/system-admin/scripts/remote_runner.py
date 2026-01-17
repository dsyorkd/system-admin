#!/usr/bin/env python3
"""
Remote Runner - Execute system-admin scripts on remote hosts via SSH.

This script wraps other system-admin scripts to support:
- Remote execution via SSH
- Local execution (default for localhost)
- Host lookup from inventory
- Structured JSON output

Example Usage:
    # Run monitor_system.py on remote host
    python3 remote_runner.py --host webserver01 --script monitor_system.py -- --all

    # Run manage_service.py on multiple hosts
    python3 remote_runner.py --hosts webserver01,webserver02 --script manage_service.py -- status nginx

    # Run locally
    python3 remote_runner.py --host localhost --script monitor_system.py -- --cpu

Architecture:
    - This tool ORCHESTRATES remote execution
    - It uses ssh-exec.sh for actual SSH operations
    - It reads host inventory for connection details
    - It returns structured JSON output

Author: System Administration Toolkit
Version: 1.0.0
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed


SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent.parent
HOSTS_DIR = PROJECT_ROOT / "context" / "hosts"
SSH_EXEC = PROJECT_ROOT / "skills" / "host-management" / "tools" / "ssh-exec.sh"


def get_host_info(hostname: str) -> Optional[dict]:
    """Load host information from inventory."""
    facts_file = HOSTS_DIR / hostname / "facts.json"
    if facts_file.exists():
        with open(facts_file) as f:
            return json.load(f)
    return None


def list_hosts() -> list[str]:
    """List all hosts in inventory."""
    if not HOSTS_DIR.exists():
        return []
    return [d.name for d in HOSTS_DIR.iterdir() if d.is_dir()]


def execute_local(script_path: str, script_args: list[str], sudo: bool = False) -> dict:
    """Execute script locally."""
    cmd = [sys.executable, script_path] + script_args
    if sudo:
        cmd = ["sudo"] + cmd

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300
        )
        return {
            "success": result.returncode == 0,
            "hostname": "localhost",
            "execution_mode": "local",
            "script": script_path,
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "hostname": "localhost",
            "error": "Command timed out",
        }
    except Exception as e:
        return {
            "success": False,
            "hostname": "localhost",
            "error": str(e),
        }


def execute_remote(hostname: str, script_path: str, script_args: list[str], sudo: bool = False) -> dict:
    """Execute script on remote host via SSH."""
    cmd = [str(SSH_EXEC), "--host", hostname, "--script", script_path]
    if sudo:
        cmd.append("--sudo")
    if script_args:
        cmd.append("--")
        cmd.extend(script_args)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300
        )
        # Parse JSON output from ssh-exec.sh
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {
                "success": False,
                "hostname": hostname,
                "error": "Failed to parse SSH execution output",
                "raw_output": result.stdout,
                "raw_stderr": result.stderr,
            }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "hostname": hostname,
            "error": "SSH execution timed out",
        }
    except Exception as e:
        return {
            "success": False,
            "hostname": hostname,
            "error": str(e),
        }


def execute_on_hosts(
    hosts: list[str],
    script_path: str,
    script_args: list[str],
    parallel: bool = True,
    max_workers: int = 5,
    sudo: bool = False,
) -> dict:
    """Execute script on multiple hosts, optionally in parallel."""
    results = {}

    def run_on_host(hostname: str) -> tuple[str, dict]:
        if hostname == "localhost":
            return hostname, execute_local(script_path, script_args, sudo)
        else:
            return hostname, execute_remote(hostname, script_path, script_args, sudo)

    if parallel and len(hosts) > 1:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(run_on_host, h): h for h in hosts}
            for future in as_completed(futures):
                hostname, result = future.result()
                results[hostname] = result
    else:
        for hostname in hosts:
            _, result = run_on_host(hostname)
            results[hostname] = result

    # Summary
    success_count = sum(1 for r in results.values() if r.get("success"))
    return {
        "total_hosts": len(hosts),
        "successful": success_count,
        "failed": len(hosts) - success_count,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Execute system-admin scripts on local or remote hosts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --host webserver01 --script monitor_system.py -- --all
  %(prog)s --hosts web01,web02,db01 --script manage_service.py -- status nginx
  %(prog)s --all-hosts --script software_inventory.py -- list
  %(prog)s --host localhost --script monitor_system.py -- --cpu
        """,
    )

    host_group = parser.add_mutually_exclusive_group(required=True)
    host_group.add_argument(
        "--host",
        help="Single host to execute on (use 'localhost' for local)",
    )
    host_group.add_argument(
        "--hosts",
        help="Comma-separated list of hosts",
    )
    host_group.add_argument(
        "--all-hosts",
        action="store_true",
        help="Execute on all hosts in inventory",
    )
    host_group.add_argument(
        "--list-hosts",
        action="store_true",
        help="List all hosts in inventory and exit",
    )

    parser.add_argument(
        "--script", "-s",
        help="Script name to execute (e.g., monitor_system.py)",
    )
    parser.add_argument(
        "--no-parallel",
        action="store_true",
        help="Run sequentially instead of in parallel",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=5,
        help="Maximum parallel executions (default: 5)",
    )
    parser.add_argument(
        "--sudo",
        action="store_true",
        help="Run script with sudo",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON",
    )

    # Everything after -- is passed to the script
    args, script_args = parser.parse_known_args()

    # Remove leading -- if present
    if script_args and script_args[0] == "--":
        script_args = script_args[1:]

    # Handle --list-hosts
    if args.list_hosts:
        hosts = list_hosts()
        if args.json:
            print(json.dumps({"hosts": hosts}))
        else:
            print("Hosts in inventory:")
            for h in hosts:
                info = get_host_info(h)
                ip = info.get("connection", {}).get("ip_address", "N/A") if info else "N/A"
                print(f"  {h}: {ip}")
        return 0

    # Validate script argument
    if not args.script:
        print("Error: --script is required", file=sys.stderr)
        return 1

    # Find script path
    script_path = SCRIPT_DIR / args.script
    if not script_path.exists():
        # Try without .py extension
        script_path = SCRIPT_DIR / f"{args.script}.py"
        if not script_path.exists():
            print(f"Error: Script not found: {args.script}", file=sys.stderr)
            return 1

    # Determine hosts
    if args.host:
        hosts = [args.host]
    elif args.hosts:
        hosts = [h.strip() for h in args.hosts.split(",")]
    elif args.all_hosts:
        hosts = list_hosts()
        if not hosts:
            print("No hosts found in inventory", file=sys.stderr)
            return 1

    # Execute
    results = execute_on_hosts(
        hosts=hosts,
        script_path=str(script_path),
        script_args=script_args,
        parallel=not args.no_parallel,
        max_workers=args.max_workers,
        sudo=args.sudo,
    )

    # Output
    if args.json or len(hosts) > 1:
        print(json.dumps(results, indent=2))
    else:
        # Single host - show direct output
        host_result = results["results"].get(hosts[0], {})
        if "stdout" in host_result:
            print(host_result["stdout"])
        elif "output" in host_result:
            print(host_result["output"])
        else:
            print(json.dumps(host_result, indent=2))

        if not host_result.get("success"):
            return 1

    return 0 if results["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
