"""Local browser interface for the Cisco automation lab."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from secrets import token_urlsafe, compare_digest
from urllib.parse import parse_qs

import yaml
import main


HOST = "127.0.0.1"
PORT = 8765
ADDRESS = f"{HOST}:{PORT}"
TOKEN = token_urlsafe(32)
INVENTORY = Path(__file__).resolve().parent / "devices.yaml"


def load_devices():
    with INVENTORY.open(encoding="utf-8") as file:
        return yaml.safe_load(file)["devices"]


def render_page(message="", results=None):
    options = "".join(
        f'<option value="{escape(number)}">{escape(label)}</option>'
        for number, (label, _) in main.ACTIONS.items()
    )

    devices = "".join(
        f'<label class="device"><input type="checkbox" name="devices" '
        f'value="{escape(device["name"], quote=True)}"> '
        f'{escape(device["name"])} '
        f'({escape(device["host"])})</label>'
        for device in load_devices()
    )

    result_html = ""
    if results:
        result_html = "<h2>Results</h2>" + "".join(
            f"<h3>{escape(name)}</h3><pre>{escape(str(result))}</pre>"
            for name, result in results
        )

    notice = f'<p class="notice">{escape(message)}</p>' if message else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cisco Automation</title>
<style>
    body {{ font-family: Arial, sans-serif; background: #f2f5f9;
           color: #172338; margin: 0; }}
    main {{ max-width: 900px; margin: 30px auto; padding: 25px;
           background: white; border-radius: 10px; }}
    h1 {{ color: #124b80; }}
    label {{ display: block; margin: 12px 0; }}
    .device {{ margin: 8px 0; }}
    select, input[type=password] {{ padding: 9px; width: 100%;
           max-width: 420px; box-sizing: border-box; }}
    button {{ background: #125b98; color: white; border: 0;
              padding: 11px 20px; border-radius: 5px; cursor: pointer; }}
    .notice {{ background: #fff3cd; padding: 12px; }}
    pre {{ background: #172338; color: #f3f6fa; padding: 15px;
           white-space: pre-wrap; overflow-wrap: anywhere; }}
    .help {{ color: #46566b; }}
</style>
</head>
<body>
<main>
    <h1>Cisco Automation</h1>
    <p class="help">Select an action and one or more devices.
    Configuration changes are limited to R1 and R2.</p>
    {notice}
    <form method="post" action="/" onsubmit="return confirmChange()">
        <input type="hidden" name="token" value="{TOKEN}">
        <label for="action">Action</label>
        <select id="action" name="action">{options}</select>

        <p><strong>Devices</strong></p>
        {devices}

        <label for="password">Shared device SSH password</label>
        <input id="password" name="password" type="password"
               autocomplete="off" required>

        <label>
            <input type="checkbox" name="confirm" value="yes">
            I confirm the selected configuration change
            (required for Create, Update and Delete).
        </label>
        <button type="submit">Run action</button>
    </form>
    {result_html}
</main>
<script>
function confirmChange() {{
    const action = document.getElementById("action");
    if (Number(action.value) < 4) return true;
    const devices = Array.from(
        document.querySelectorAll('input[name="devices"]:checked')
    ).map(item => item.value);
    return confirm(
        "Apply " + action.options[action.selectedIndex].text +
        " to: " + (devices.join(", ") || "(no devices selected)") + "?"
    );
}}
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Do not log requests or credentials.
        pass

    def send_page(self, message="", results=None, status=200):
        body = render_page(message, results).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get("Host") == ADDRESS

    def do_GET(self):
        if not self.valid_host() or self.path != "/":
            self.send_error(403)
            return
        self.send_page()

    def do_POST(self):
        if not self.valid_host() or self.path != "/":
            self.send_error(403)
            return

        origin = self.headers.get("Origin")
        if origin != f"http://{ADDRESS}":
            self.send_error(403)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return

        if length <= 0 or length > 16384:
            self.send_error(400)
            return

        try:
            form = parse_qs(
                self.rfile.read(length).decode("utf-8"),
                keep_blank_values=True,
            )
        except UnicodeDecodeError:
            self.send_error(400)
            return

        token = form.get("token", [""])[0]
        if not compare_digest(token, TOKEN):
            self.send_error(403)
            return

        action = form.get("action", [""])[0]
        names = form.get("devices", [])
        password = form.get("password", [""])[0]

        if action not in main.ACTIONS:
            self.send_page("Invalid action.", status=400)
            return

        devices = load_devices()
        available = {device["name"]: device for device in devices}

        if not names or len(names) != len(set(names)):
            self.send_page("Select at least one device.", status=400)
            return

        if any(name not in available for name in names):
            self.send_page("Unknown device selected.", status=400)
            return

        if not password:
            self.send_page("Enter the shared device password.", status=400)
            return

        if action in main.CHANGE_ACTIONS:
            if any(name not in {"R1", "R2"} for name in names):
                self.send_page(
                    "Configuration changes are restricted to R1 and R2.",
                    status=400,
                )
                return
            if form.get("confirm") != ["yes"]:
                self.send_page(
                    "Confirm the configuration change before running it.",
                    status=400,
                )
                return

        selected = [available[name] for name in names]
        results = []

        with ThreadPoolExecutor(max_workers=len(selected)) as executor:
            futures = [
                executor.submit(main.run_on_device, device, password, action)
                for device in selected
            ]
            for future in as_completed(futures):
                try:
                    name, result = future.result()
                    # Avoid displaying the password if an error includes it.
                    results.append((name, str(result).replace(password, "[redacted]")))
                except Exception:
                    results.append(("Unexpected error", "Action failed."))

        self.send_page(
            f"Completed: {main.ACTIONS[action][0]}. Check each device result.",
            results,
        )


if __name__ == "__main__":
    print(f"Web interface listening on {ADDRESS}", flush=True)
    HTTPServer((HOST, PORT), Handler).serve_forever()