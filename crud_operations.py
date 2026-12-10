"""Cisco IOS read and configuration backup functions."""

from datetime import datetime
from pathlib import Path
import os


def checked_show(connection, command):
    """Run a show command and reject IOS CLI errors."""
    output = connection.send_command(command, read_timeout=60)
    errors = (
        "% invalid input",
        "% incomplete command",
        "% ambiguous command",
        "% error",
    )
    if any(error in output.lower() for error in errors):
        raise RuntimeError(f"IOS rejected {command!r}:\n{output}")
    return output


def checked_save(connection):
    """Save IOS configuration and require a successful confirmation."""
    output = connection.save_config()
    if "[OK]" not in output:
        raise RuntimeError(
            "Save did not return the expected [OK] confirmation:\n" + output
        )
    return output


def read_interfaces(connection):
    return connection.send_command("show ip interface brief", read_timeout=60)


def read_routes(connection):
    return connection.send_command("show ip route", read_timeout=60)


def backup_config(connection, device_name):
    output = connection.send_command("show running-config", read_timeout=60)

    backup_dir = Path(__file__).resolve().parent / "backups"
    backup_dir.mkdir(mode=0o700, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = backup_dir / f"{device_name}_{timestamp}.txt"

    fd = os.open(filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(output + "\n")

    return str(filename)


def create_loopback(connection, loopback_ip):
    from ipaddress import IPv4Address

    try:
        address = str(IPv4Address(loopback_ip))
    except (ValueError, TypeError):
        raise ValueError("A valid loopback_ip is required in devices.yaml.")

    check = "show running-config | section ^interface Loopback100$"
    before = checked_show(connection, check)

    if before.strip():
        return "Not created: Loopback100 already exists or check returned output.\n" + before

    try:
        result = connection.send_config_set(
            [
                "interface Loopback100",
                "description CRUD-LAB",
                f"ip address {address} 255.255.255.255",
            ],
            error_pattern=r"% (Invalid|Incomplete|Ambiguous|Error)",
        )
        verification = checked_show(connection, check)
    except Exception as error:
        raise RuntimeError(
            "Loopback creation failed. The running configuration may have "
            "changed; inspect it before retrying or saving."
        ) from error

    lines = {line.strip() for line in verification.splitlines()}
    expected = {
        "interface Loopback100",
        "description CRUD-LAB",
        f"ip address {address} 255.255.255.255",
    }
    if not expected.issubset(lines):
        raise RuntimeError(
            "Loopback creation could not be verified. The running configuration "
            "may have changed and was not saved:\n" + verification
        )

    try:
        saved = checked_save(connection)
    except Exception as error:
        raise RuntimeError(
            "Loopback creation was verified, but saving failed. "
            "Running and startup configurations may differ."
        ) from error

    return result + "\n--- Verification ---\n" + verification + "\n--- Save ---\n" + saved


def update_loopback(connection):
    check = "show running-config | section ^interface Loopback100$"
    before = checked_show(connection, check)
    lines = {line.strip() for line in before.splitlines()}

    if not {"interface Loopback100", "description CRUD-LAB"}.issubset(lines):
        return "Not updated: expected lab loopback not found.\n" + before

    try:
        result = connection.send_config_set(
            ["interface Loopback100", "description CRUD-LAB-UPDATED"],
            error_pattern=r"% (Invalid|Incomplete|Ambiguous|Error)",
        )
        verification = checked_show(connection, check)
    except Exception as error:
        raise RuntimeError(
            "Loopback update failed. The running configuration may have "
            "changed; inspect it before retrying or saving."
        ) from error

    lines = {line.strip() for line in verification.splitlines()}
    if not {"interface Loopback100", "description CRUD-LAB-UPDATED"}.issubset(lines):
        raise RuntimeError(
            "Loopback update could not be verified. The running configuration "
            "may have changed and was not saved:\n" + verification
        )

    try:
        saved = checked_save(connection)
    except Exception as error:
        raise RuntimeError(
            "Loopback update was verified, but saving failed. "
            "Running and startup configurations may differ."
        ) from error

    return result + "\n--- Verification ---\n" + verification + "\n--- Save ---\n" + saved


def delete_loopback(connection):
    check = "show running-config | section ^interface Loopback100$"
    before = checked_show(connection, check)
    lines = {line.strip() for line in before.splitlines()}
    descriptions = {"description CRUD-LAB", "description CRUD-LAB-UPDATED"}

    if "interface Loopback100" not in lines or not lines.intersection(descriptions):
        return "Not deleted: expected lab loopback not found.\n" + before

    try:
        result = connection.send_config_set(
            ["no interface Loopback100"],
            error_pattern=r"% (Invalid|Incomplete|Ambiguous|Error)",
        )
        verification = checked_show(connection, check)
    except Exception as error:
        raise RuntimeError(
            "Loopback deletion failed. The running configuration may have "
            "changed; inspect it before retrying or saving."
        ) from error

    if verification.strip():
        raise RuntimeError(
            "Loopback deletion could not be verified. The running configuration "
            "may have changed and was not saved:\n" + verification
        )

    try:
        saved = checked_save(connection)
    except Exception as error:
        raise RuntimeError(
            "Loopback deletion was verified, but saving failed. "
            "Running and startup configurations may differ."
        ) from error

    return (
        result + "\n--- Verification ---\nLoopback100 not found."
        + "\n--- Save ---\n" + saved
    )


def update_route(connection):
    check = "show running-config | include ^ip route"
    old = "ip route 10.99.99.0 255.255.255.0 Null0 10"
    new = "ip route 10.99.99.0 255.255.255.0 Null0 20"

    def test_routes(output):
        return [
            line.strip() for line in output.splitlines()
            if line.strip().startswith("ip route 10.99.99.0 ")
        ]

    before = checked_show(connection, check)
    if test_routes(before) != [old]:
        return "Not updated: expected lab route not found exactly.\n" + before

    try:
        result = connection.send_config_set(
            [new],
            error_pattern=r"% (Invalid|Incomplete|Ambiguous|Error)",
        )
        verification = checked_show(connection, check)
    except Exception as error:
        raise RuntimeError(
            "Route update failed. The running configuration may have changed; "
            "inspect it before retrying or saving."
        ) from error

    if test_routes(verification) != [new]:
        raise RuntimeError(
            "Route update could not be verified. The running configuration "
            "may have changed and was not saved:\n" + verification
        )

    try:
        saved = checked_save(connection)
    except Exception as error:
        raise RuntimeError(
            "Route update was verified, but saving failed. "
            "Running and startup configurations may differ."
        ) from error

    return result + "\n--- Verification ---\n" + verification + "\n--- Save ---\n" + saved


def delete_route(connection):
    check = "show running-config | include ^ip route"
    allowed = {
        "ip route 10.99.99.0 255.255.255.0 Null0 10",
        "ip route 10.99.99.0 255.255.255.0 Null0 20",
    }

    def test_routes(output):
        return [
            line.strip() for line in output.splitlines()
            if line.strip().startswith("ip route 10.99.99.0 ")
        ]

    before = checked_show(connection, check)
    routes = test_routes(before)
    if len(routes) != 1 or routes[0] not in allowed:
        return "Not deleted: expected lab route not found exactly.\n" + before

    try:
        result = connection.send_config_set(
            ["no " + routes[0]],
            error_pattern=r"% (Invalid|Incomplete|Ambiguous|Error)",
        )
        verification = checked_show(connection, check)
    except Exception as error:
        raise RuntimeError(
            "Route deletion failed. The running configuration may have changed; "
            "inspect it before retrying or saving."
        ) from error

    if test_routes(verification):
        raise RuntimeError(
            "Route deletion could not be verified. The running configuration "
            "may have changed and was not saved:\n" + verification
        )

    try:
        saved = checked_save(connection)
    except Exception as error:
        raise RuntimeError(
            "Route deletion was verified, but saving failed. "
            "Running and startup configurations may differ."
        ) from error

    return (
        result + "\n--- Verification ---\nTest route not found."
        + "\n--- Save ---\n" + saved
    )


def create_route(connection):
    check = "show running-config | include ^ip route"
    route = "ip route 10.99.99.0 255.255.255.0 Null0 10"

    def test_routes(output):
        return [
            line.strip() for line in output.splitlines()
            if line.strip().startswith("ip route 10.99.99.0 ")
        ]

    before = checked_show(connection, check)
    if test_routes(before):
        return "Not created: a route for the test destination already exists.\n" + before

    try:
        result = connection.send_config_set(
            [route],
            error_pattern=r"% (Invalid|Incomplete|Ambiguous|Error)",
        )
        verification = checked_show(connection, check)
    except Exception as error:
        raise RuntimeError(
            "Route creation failed. The running configuration may have changed; "
            "inspect it before retrying or saving."
        ) from error

    if test_routes(verification) != [route]:
        raise RuntimeError(
            "Route creation could not be verified. The running configuration "
            "may have changed and was not saved:\n" + verification
        )

    try:
        saved = checked_save(connection)
    except Exception as error:
        raise RuntimeError(
            "Route creation was verified, but saving failed. "
            "Running and startup configurations may differ."
        ) from error

    return result + "\n--- Verification ---\n" + verification + "\n--- Save ---\n" + saved