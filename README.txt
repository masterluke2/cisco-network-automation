Cisco Network Automation – README

Files
- web_ui.py: browser-based graphical interface
- main.py: CLI menu and concurrent device connections
- crud_operations.py: Cisco IOS CRUD and backup functions
- devices.yaml: device inventory and lab loopback addresses

Running the GUI in the current EVE lab
1. Start R1, R2, and SW1 in the Cisco_Test lab.
2. Connect to the EVE server and run:
   /root/cisco-automation-venv/bin/python /root/cisco-automation/web_ui.py
3. Leave the server running. In a separate Windows PowerShell window, run:
   ssh -N -L 8765:127.0.0.1:8765 root@192.168.56.101
4. Leave the SSH tunnel open and visit http://127.0.0.1:8765/
   in the Windows browser.
5. Select an action and devices, then enter the shared device SSH password.
   Changes are restricted to R1 and R2 and require confirmation.
6. Check the result for each device. To stop the web server, press Ctrl+C
   in its EVE terminal. Close the SSH tunnel with Ctrl+C in PowerShell.

Running the CLI
On the EVE server, run:
   /root/cisco-automation-venv/bin/python /root/cisco-automation/main.py

Actions
- Read interfaces, read routes, and back up configurations.
- Create, update, and delete Loopback100 and a test static route.
- The test route sends 10.99.99.0/24 traffic to Null0.
- Changes are verified and saved automatically after successful checks.
- Passwords are entered at runtime, not stored in the inventory.

Environment
- Python 3.10, Netmiko 4.8.0, Paramiko 3.5.1, and PyYAML.
- The Cisco virtual environment uses Netmiko and other dependencies
  from /root/network-automation-venv through a .pth file. It is not
  standalone; another host needs its own compatible dependencies.
- The older Cisco lab images require legacy SSH algorithms. Use them
  only in an isolated lab.

Notes
- The web server is for local lab use, not public deployment. Keep it
  bound to localhost and use the SSH tunnel; other local processes may
  still be able to access it.
- Configuration backups may contain sensitive information. Protect them.
- If a change or save fails, inspect the running and startup configurations
  before retrying. A partial change may remain in running configuration.