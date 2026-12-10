"""Concurrent Cisco IOS CRUD lab menu."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from getpass import getpass
from pathlib import Path

import yaml
from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
)

import crud_operations as crud


ACTIONS = {
    "1": ("Read interfaces", crud.read_interfaces),
    "2": ("Read routes", crud.read_routes),
    "3": ("Back up configuration", None),
    "4": ("Create Loopback100", crud.create_loopback),
    "5": ("Create test route", crud.create_route),
    "6": ("Update Loopback100", crud.update_loopback),
    "7": ("Update test route", crud.update_route),
    "8": ("Delete Loopback100", crud.delete_loopback),
    "9": ("Delete test route", crud.delete_route),
}
CHANGE_ACTIONS = {"4", "5", "6", "7", "8", "9"}


def run_on_device(entry, password, action):
    device = entry.copy()
    name = device.pop("name")
    loopback_ip = device.pop("loopback_ip", None)
    device["password"] = password

    try:
        with ConnectHandler(**device) as connection:
            if action == "3":
                result = "Backup saved: " + crud.backup_config(connection, name)
            elif action == "4":
                result = crud.create_loopback(connection, loopback_ip)
            else:
                result = ACTIONS[action][1](connection)
        return name, result
    except NetmikoAuthenticationException:
        return name, "Authentication failed."
    except NetmikoTimeoutException as error:
        return name, f"Connection failed or timed out: {error}"
    except Exception as error:
        return name, f"Error: {error}"


def main():
    inventory = Path(__file__).resolve().parent / "devices.yaml"
    with inventory.open(encoding="utf-8") as file:
        devices = yaml.safe_load(file)["devices"]

    for number, (label, _) in ACTIONS.items():
        print(f"{number}. {label}")

    action = input("Choose an action: ").strip()
    if action not in ACTIONS:
        print("Invalid action.")
        return

    print("\nAvailable devices:", ", ".join(d["name"] for d in devices))
    selection = input("Enter device names separated by commas, or all: ").strip()

    if selection.lower() == "all":
        selected = devices
    else:
        names = {name.strip().upper() for name in selection.split(",")}
        selected = [d for d in devices if d["name"].upper() in names]
        if names != {d["name"].upper() for d in selected}:
            print("Unknown or empty device name.")
            return

    if not selected:
        print("No devices selected.")
        return

    if action in CHANGE_ACTIONS:
        if any(d["name"].upper() not in {"R1", "R2"} for d in selected):
            print("Changes are restricted to R1 and R2. Select them explicitly.")
            return
        print(f"\nAction: {ACTIONS[action][0]}")
        print("Devices:", ", ".join(d["name"] for d in selected))
        if input("Type yes to make this change: ").strip().lower() != "yes":
            print("Cancelled.")
            return

    password = getpass("Shared device password: ")
    with ThreadPoolExecutor(max_workers=len(selected)) as executor:
        futures = [
            executor.submit(run_on_device, device, password, action)
            for device in selected
        ]
        for future in as_completed(futures):
            name, result = future.result()
            print(f"\n--- {name} ---\n{result}")


if __name__ == "__main__":
    main()