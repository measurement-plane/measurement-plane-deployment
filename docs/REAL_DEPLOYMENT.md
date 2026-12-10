# Real deployment: control plane and Linux/Windows resource servers

Start here for a new physical deployment. Run the core on one control-plane
machine and the resource agents on the computers connected to the instruments.
Each command block states which machine and terminal to use.

- [1. Choose the deployment path](#1-choose-the-deployment-path)
- [2. Prepare addresses and network access](#2-prepare-addresses-and-network-access)
- [3. Install the control plane](#3-install-the-control-plane)
- [4. Prepare an Ubuntu/Debian resource server](#4-prepare-an-ubuntudebian-resource-server)
- [5. Prepare a Windows resource server](#5-prepare-a-windows-resource-server)
- [6. Start hardware agents](#6-start-hardware-agents)
- [7. Optional: enroll a server in the dev GUI](#7-optional-enroll-a-server-in-the-dev-gui)
- [8. Verify the installation](#8-verify-the-installation)
- [9. Updates, reboot, and troubleshooting](#9-updates-reboot-and-troubleshooting)

## 1. Choose the deployment path

| What you want | Core command | Resource-host setup |
| --- | --- | --- |
| Stable, legacy Python/Dash GUI without login | `./scripts/deploy-core.sh` | Install agents on each hardware computer using section 6 |
| Development web GUI with Infrastructure management | `./scripts/deploy-core.sh --dev` | Prepare hosts, then optionally enroll the Linux supervisor using section 7 |

**SSH is optional administration access.** It lets you install software and run
commands on a server. Agent data travel over **NATS**, and dev-GUI server
management uses a separate **mTLS supervisor**. Installing an SSH key does not
register a server in Infrastructure. Agents can advertise on NATS without being
manageable from that window.

The published agent images are **Linux containers**. Physical Swabian/Kinesis
support is in their **Intel/AMD (`linux/amd64`) images**; ARM images support the
virtual drivers.

| Resource host | Available route |
| --- | --- |
| Ubuntu/Debian with systemd | Local/SSH agent scripts; optional dev-GUI supervisor |
| Supported Windows desktop, e.g. Windows 11 x64 | Docker Desktop with WSL 2 + Git Bash; Swabian USB forwarding described below |
| Windows Server edition | SSH setup below applies, but Docker Desktop is not supported on Windows Server. Use a Linux resource host or a Linux guest with suitable hardware passthrough. Native Windows-container images and a native Windows supervisor installer are not provided |

A WSL Linux supervisor is an advanced alternative, with prerequisites in
[section 7](#windows-host-with-a-wsl-linux-supervisor). It is not a native Windows
service. Docker's current Windows support requirements are documented in the
[Docker Desktop installation guide](https://docs.docker.com/desktop/setup/install/windows-install/).

## 2. Prepare addresses and network access

These are **examples**. Replace them with the actual routed addresses in your lab:

| Name in this guide | Example | Meaning |
| --- | --- | --- |
| Control plane | `10.11.200.10` | Runs the core and NATS |
| Linux resource host | `10.11.200.21` | Computer connected to one instrument |
| Windows resource host | `10.11.200.22` | Computer connected to another instrument |
| Admin workstation | `10.11.200.30` | Your Mac/PC used for SSH and installation |
| NTP server | `10.11.200.200` | Replace if your lab uses another time source |

Use stable addresses or DHCP reservations. The supervisor's certificate must
match the IP/DNS name used by topology-service, including any NAT forwarding.

| Connection | Destination TCP port | Needed for |
| --- | --- | --- |
| Browser → control plane | `8050` | GUI |
| Resource hosts → control plane | `4222` | NATS capability advertisements, requests, and results |
| Admin workstation / bootstrap host → resource host | `22` | Optional SSH bootstrap/administration |
| Topology-service → enrolled resource host | `9443` | Optional dev-GUI management using mTLS |
| Browser → control plane | `18080` | Orchestrator features when used |
| Browser → control plane | `8080` | NATS WebSocket clients when used |

Port `9443` is unnecessary for agents installed only through the local scripts.
Resource agents need outbound NATS access; they do not need an inbound data port.
Keep this deployment on the lab network/VPN. The default GUI/NATS listeners are
not configured as public Internet services. Restrict SSH to your administrators
and the supervisor port to the control plane. Docker-published ports also need
appropriate host/network firewall rules; a UFW rule alone may not restrict a
Docker-published listener ([Docker networking guidance](https://docs.docker.com/engine/install/ubuntu/)).

## 3. Install the control plane

**On the control-plane machine, in Bash** (Ubuntu/Linux, or a Mac with Docker
Desktop running): install Git, Docker with Compose v2, OpenSSL, and Python 3.
For Ubuntu, install the command-line prerequisites with
`sudo apt-get update` followed by `sudo apt-get install -y git openssl python3`.
For a fresh Ubuntu Docker installation use the commands in section 4. Windows
administrators should run the core launcher in Git Bash with a working Linux
Docker engine, or place the core on a Linux machine.

```bash
git clone -c core.autocrlf=false https://github.com/measurement-plane/measurement-plane-deployment.git
cd measurement-plane-deployment
docker version
docker compose version
openssl version
python3 --version
cp -n env/core.env.example .env
```

Edit `.env` before starting. Keep the core's internal broker address and set its
public orchestrator address to your actual control-plane IP:

```ini
BROKER_URL=nats://nats:4222
ORCHESTRATOR_PUBLIC_URL=http://10.11.200.10:18080
```

Set `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and `AUTH_SECRET` if using the dev GUI.
The legacy GUI has no login. If image pulls require access to private GHCR
packages, sign in with the Docker account used for deployment:

```bash
docker login ghcr.io --username YOUR_GITHUB_USERNAME
```

Enter a GitHub personal access token with package-read permission at the password
prompt, not your GitHub password. See [GHCR authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
Do not put the token in `.env` or commit it.

Start the real core with the stable legacy GUI:

```bash
./scripts/deploy-core.sh
./scripts/deploy-core.sh status
```

Open **http://10.11.200.10:8050** from your workstation, or
**http://localhost:8050** on the control-plane machine. For the dev GUI, use
`./scripts/deploy-core.sh --dev` instead and use `--dev` on later status/log/update
commands too. Do not run `deploy-virtual.sh` for a physical installation: it adds
simulated instruments.

## 4. Prepare an Ubuntu/Debian resource server

Use a supported release, such as Ubuntu 22.04+ or Debian 12+. The optional
resource supervisor needs systemd and Python 3.10 or newer.

### Enable SSH

**At the resource server's local console, in Bash:**

```bash
sudo apt-get update
sudo apt-get install -y openssh-server git openssl python3 netcat-openbsd usbutils
sudo systemctl enable --now ssh
sudo systemctl status ssh --no-pager
ip -br address
```

Use an existing administrator account with `sudo` access. If UFW is active, allow
the actual admin workstation's address before connecting remotely:

```bash
sudo ufw allow from 10.11.200.30 to any port 22 proto tcp
sudo ufw status
```

**On your Mac/Linux admin workstation:**

```bash
ssh ADMIN_USER@10.11.200.21
```

Verify the displayed host-key fingerprint through the server console/admin
before accepting the first connection. On the Linux server its fingerprint is:

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

### Optional: use an SSH key

**On your Mac/Linux admin workstation:** create a dedicated key if you do not
already have one. Do not overwrite an existing private key.

```bash
ssh-keygen -t ed25519 -f "$HOME/.ssh/measurement_plane_ed25519" -C measurement-plane-admin
ssh-copy-id -i "$HOME/.ssh/measurement_plane_ed25519.pub" ADMIN_USER@10.11.200.21
ssh -i "$HOME/.ssh/measurement_plane_ed25519" ADMIN_USER@10.11.200.21
```

If `ssh-copy-id` is unavailable on your Mac, append only the public key:

```bash
cat "$HOME/.ssh/measurement_plane_ed25519.pub" | ssh ADMIN_USER@10.11.200.21 'umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys; chmod 700 ~/.ssh; chmod 600 ~/.ssh/authorized_keys'
```

The private key stays on the admin workstation. Password-based SSH also works
for bootstrap. See [Ubuntu OpenSSH setup](https://ubuntu.com/server/docs/service-openssh/).

### Install Docker

**On a fresh Ubuntu resource server, in Bash:** use Docker's official repository.
If Docker already works, skip installation and verify its version. For Debian or
a host with an existing/conflicting installation, follow the matching
[official Docker installation instructions](https://docs.docker.com/engine/install/ubuntu/)
rather than replacing packages blindly.

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker version
```

For the non-`sudo` launcher commands below, add the trusted operator account to
the Docker group and **log out and back in**:

```bash
sudo usermod -aG docker "$USER"
```

Docker-group access is administrative access. In the new session, verify:

```bash
docker version
docker compose version
nc -vz 10.11.200.10 4222
```

Both Docker client and server must respond. The resource-agent launcher only
needs Docker; Compose is needed on the core host. Continue with section 6, or
section 7 if the dev GUI will manage the Linux host.

## 5. Prepare a Windows resource server

### Enable SSH on Windows

**On the Windows machine, in PowerShell → Run as Administrator:**

```powershell
Get-WindowsCapability -Online | Where-Object Name -Like 'OpenSSH*'
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
}
Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Enabled True -RemoteAddress '10.11.200.30'
Get-Service sshd
Get-NetIPAddress -AddressFamily IPv4
```

Replace the allowed remote address with your admin workstation's actual address.
OpenSSH may already be installed; the first command shows its state. These SSH
steps apply to Windows desktop and Windows Server. See
[Microsoft's OpenSSH setup](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse).

To make remote sessions use PowerShell, set its default shell on Windows:

```powershell
New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -Value "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -PropertyType String -Force
```

This follows [Microsoft's shell configuration](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh-server-configuration).
It does not make Bash scripts into PowerShell scripts.

**On your Mac/Linux admin workstation:**

```bash
ssh WINDOWS_USER@10.11.200.22
```

Use the Windows account password, not the Windows Hello PIN. Verify the host-key
fingerprint before accepting the connection. On Windows, an administrator can
inspect it with:

```powershell
ssh-keygen.exe -lf "$env:ProgramData\ssh\ssh_host_ed25519_key.pub"
```

### Optional: install your workstation's public SSH key

Create the dedicated key on the workstation as in section 4, then transfer only
its `.pub` file:

```bash
scp "$HOME/.ssh/measurement_plane_ed25519.pub" WINDOWS_USER@10.11.200.22:measurement-plane-admin.pub
```

**On Windows, in PowerShell:** choose the matching account type.

For an account in **Administrators**, use an elevated session:

```powershell
$AuthorizedKeys = "$env:ProgramData\ssh\administrators_authorized_keys"
Get-Content "$env:USERPROFILE\measurement-plane-admin.pub" | Add-Content -Encoding ascii -Path $AuthorizedKeys
icacls.exe $AuthorizedKeys /inheritance:r /grant:r '*S-1-5-32-544:F' '*S-1-5-18:F'
```

For a **standard user**, run as that user:

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.ssh" | Out-Null
$AuthorizedKeys = "$env:USERPROFILE\.ssh\authorized_keys"
Get-Content "$env:USERPROFILE\measurement-plane-admin.pub" | Add-Content -Encoding ascii -Path $AuthorizedKeys
$UserSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
icacls.exe $AuthorizedKeys /inheritance:r /grant:r "*${UserSid}:F" '*S-1-5-18:F'
```

Do not put an administrator's key only in the user-profile file: the default
Windows OpenSSH administrator rule uses the ProgramData file. The numeric SIDs
avoid translated group-name differences. See [Microsoft's SSH key guide](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement).
Then verify from the workstation:

```bash
ssh -i "$HOME/.ssh/measurement_plane_ed25519" WINDOWS_USER@10.11.200.22
```

### Set up Linux containers and USB on Windows desktop

**At the Windows desktop:** install [Git for Windows](https://gitforwindows.org/)
and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/).
Use Docker Desktop's **WSL 2 backend and Linux containers**. Run Docker Desktop
under the same Windows account you will use for the agent commands. Its engine
must be running; opening an SSH connection does not start Docker Desktop.

**In Administrator PowerShell, for a new WSL installation:**

```powershell
wsl --install
wsl --update
wsl --list --verbose
```

Complete the Ubuntu first-run account setup and any requested restart. Do not
shut down WSL while a measurement is using its USB devices.

For a physical Swabian Time Tagger, install USB/IP support and share its device:

```powershell
winget install --interactive --exact dorssel.usbipd-win
usbipd list
usbipd bind --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
```

`bind` needs Administrator privileges. Select the Time Tagger entry from the
list, not another USB device. Open a WSL terminal to keep WSL running, then attach
from PowerShell:

```powershell
usbipd attach --wsl --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
usbipd list
```

The device is unavailable to native Windows acquisition software while attached
to WSL. Reattachment may be needed after unplugging or restarting. Microsoft's
[USB forwarding instructions](https://learn.microsoft.com/en-us/windows/wsl/connect-usb)
describe these steps. The detection launcher also attempts attachment from Git
Bash after the one-time share/bind operation. Set
`TIMETAGGER_USB_HARDWARE_ID` in the agent env file to the device VID:PID shown by
`usbipd list` if it differs from the template's `151f:0023`.

**In Git Bash on Windows**, verify the environment:

```bash
docker version
docker info --format '{{.OSType}}/{{.Architecture}}'
usbipd.exe list
```

The server OS must be `linux`, with `amd64`/`x86_64` for the physical driver.
Then continue with section 6 **in Git Bash**, not directly in PowerShell.
For Windows Server editions, use the Linux-host/guest route from section 1;
installing OpenSSH alone does not provide a compatible container runtime.

## 6. Start hardware agents

### Detection agent

**On each hardware computer, in Linux Bash or Windows Git Bash:**

```bash
git clone -c core.autocrlf=false https://github.com/measurement-plane/measurement-plane-deployment.git
cd measurement-plane-deployment
cp -n env/agents/detection-agent.env.example env/detection-agent.env
```

For an existing checkout, enter it and use `git pull` instead of cloning again.
Edit `env/detection-agent.env`. Example for one real tagger:

```ini
CONTAINER_NAME=detection_agent_alice
IMAGE_NAME=ghcr.io/measurement-plane/detection-agent:latest
BROKER_URL=nats://10.11.200.10:4222
ENDPOINT=/timetagger/alice
TT_TYPE=swabian
TT_SERIAL=REPLACE_WITH_THE_PHYSICAL_SERIAL
PPS_CHANNEL=8
TT_CHANNELS=1|2|3|4|8
TT_EVENT_DIVIDERS=1=1,2=1,3=1,4=1
```

Use the actual device serial, photon channels, PPS input, trigger levels, and
lab-approved event dividers. The example explicitly uses divider 1 on the photon
channels; the shipped template otherwise defaults to divider 10 on channels
1–4. An empty divider setting leaves the device's existing settings unchanged.
Keep `1|2|...` literally in the env file; do not `source` that file as a shell script.

For a second host, choose a distinct container name and endpoint, e.g.
`detection_agent_bob` and `/timetagger/bob`, and its own hardware serial. Existing
names such as `/timetagger/a55` and `/timetagger/jqi` should remain consistent
with the saved measurement configuration. On every resource host, `BROKER_URL`
uses the real control-plane IP, **not** `localhost`, `nats`, or the example
`host.docker.internal` value.

Start and inspect:

```bash
./scripts/agents/deploy-detection-agent.sh
./scripts/agents/deploy-detection-agent.sh status
./scripts/agents/deploy-detection-agent.sh logs
```

Ctrl+C leaves log viewing; the detached container continues running. Close other
applications holding the same device before starting the agent. On Linux,
`lsusb` should list the device. On Windows, complete USB sharing/attachment first.
The image already supplies the agent's vendor library; USB/device access still
has to work on the host.

From a Windows PowerShell SSH session, the same Bash launcher can be invoked
explicitly after Docker Desktop and USB are ready. Adjust the checkout path:

```powershell
& 'C:\Program Files\Git\bin\bash.exe' -lc 'cd /c/MeasurementPlane/measurement-plane-deployment && ./scripts/agents/deploy-detection-agent.sh'
```

For several taggers on one host, keep a separate env file and unique
`CONTAINER_NAME`/`ENDPOINT` for each:

```bash
ENV_FILE=/absolute/path/to/bob.env ./scripts/agents/deploy-detection-agent.sh
```

### Polarization controller and other instruments

**On its hardware host, in Bash:**

```bash
cp -n env/agents/polarization-controller.env.example env/polarization-controller.env
# Edit BROKER_URL, ENDPOINT, HWP_ADDR, QWP_ADDR, and DRIVER_TYPE.
./scripts/agents/deploy-polarization-controller.sh
./scripts/agents/deploy-polarization-controller.sh logs
```

The physical polarization-controller launcher maps Linux `/dev/...` device
paths. A Windows `COM` port is not a Linux device path. For that hardware on
Windows, validate USB/serial passthrough into Linux before using the launcher;
the Swabian-specific Windows auto-attach helper does not configure waveplates.
The other optional SNSPD/WSS launchers and env templates are listed in the
[README](../README.md#optional-hardware-agent-installers).

## 7. Optional: enroll a server in the dev GUI

The legacy GUI operates the agents from section 6 through NATS but has no
Infrastructure workspace. For GUI lifecycle management, run the core with
`--dev` and install the supervisor on each Linux resource host.

**On the control-plane host**, use the same deployment checkout and
`secrets/supervisor-pki` directory that started the core. A separate laptop
checkout would generate another CA and the core would reject its nodes. You
can administer the control host over SSH, but run bundle creation there. Keep a
supervisor checkout beside that deployment repository. If it is not already
present, from its deployment directory:

```bash
git clone --branch v0.2.0 --depth 1 https://github.com/measurement-plane/resource-supervisor.git ../resource-supervisor
```

The bundle tools need Python 3 and OpenSSL on this control-plane host. They create a
per-node identity using this deployment's private CA.

**For an Ubuntu/Debian resource host with working SSH**, first check access
from the control-plane host. Its account must have its own authorized key or
password; a working SSH connection from your laptop alone does not establish
that access. For key authentication, select the key with `ssh-agent`/`ssh-add`
or an SSH client host entry. Before bootstrap, allow the control-plane source
address if the Linux resource host's firewall is active:

```bash
# On the Linux resource host, via its console or existing admin SSH session:
sudo ufw allow from 10.11.200.10 to any port 22 proto tcp
sudo ufw allow from 10.11.200.10 to any port 9443 proto tcp
```

Then run **on the control-plane host**:

```bash
./scripts/setup/bootstrap-supervisor-node.sh alice 10.11.200.21 ADMIN_USER@10.11.200.21 9443 22
```

The second argument is the address topology-service will contact. The helper
requires a Linux SSH target with Bash, `tar`, `sudo`, and systemd; do not point it
at native Windows PowerShell. After bootstrap, verify on the Linux resource host:

```bash
sudo systemctl status measurement-plane-resource-supervisor --no-pager
```

Without SSH, generate a bundle and install it locally instead:

```bash
# On the control-plane host, using its existing CA:
./scripts/setup/create-supervisor-node-bundle.sh alice 10.11.200.21 9443
# Securely transfer dist/resource-supervisor-alice.tar.gz to the Linux host.
```

```bash
# On the Linux resource host:
mkdir -p /tmp/measurement-plane-supervisor-install
cd /tmp/measurement-plane-supervisor-install
tar -xzf /path/to/resource-supervisor-alice.tar.gz
sudo ./install.sh
```

After verifying the installed service, remove the transferred archive and
temporary extracted directory: they contain the node's private key. Keep its
installed identity under `/etc/measurement-plane/resource-supervisor`.

In **dev GUI → Infrastructure → Remote nodes**, add the certified address and
port `9443`, then use **Check now**. Once connected, deploy the agent through that
server's controls. A manually installed, unlabeled container is not automatically
adopted by the supervisor. Stop it first if it owns the same instrument, preserve
its settings, and deploy the managed replacement through the GUI with the same
endpoint. The supervisor refuses to overwrite an unmanaged container name.

Only the node's server private key and public CA go into its bundle. Keep the
CA private key and topology-client private key on the control plane. SSH is no
longer needed for ordinary GUI management after enrollment. Full details are in
[resource-server onboarding](RESOURCE_SUPERVISOR_ONBOARDING.md).

### Windows host with a WSL Linux supervisor

This is an **advanced route that requires validation on your site**, not a
supplied native Windows installer. The systemd installer needs a Linux Docker
daemon exposed through `docker.service`; Docker Desktop's CLI integration alone does not satisfy that
service dependency. Prefer the direct Linux route for unattended instrument
servers.

To use WSL, first prepare Ubuntu under WSL 2, enable systemd if needed, and install
Docker Engine **inside that distribution** using section 4. Use one chosen
Docker daemon; do not mix Desktop's integration and a separate distro daemon.
Verify inside WSL:

```bash
ps -p 1 -o comm=
sudo systemctl status docker --no-pager
docker version
```

PID 1 should be `systemd`. Microsoft's [systemd instructions](https://learn.microsoft.com/en-us/windows/wsl/systemd)
explain how to enable it in `/etc/wsl.conf` when required. Apply that initial
restart only when no acquisition is running.

Generate a bundle on the control plane for the **Windows LAN address** it will
use, then securely transfer only that node bundle to the Windows machine:

```bash
# On the control-plane host, with its existing deployment CA:
./scripts/setup/create-supervisor-node-bundle.sh bob 10.11.200.22 9443
```

Install it from the Windows host's Ubuntu/WSL terminal:

```bash
# Example path in Ubuntu/WSL after transferring the bundle:
mkdir -p /tmp/measurement-plane-supervisor-install
cd /tmp/measurement-plane-supervisor-install
tar -xzf /mnt/c/Users/WINDOWS_USER/resource-supervisor-bob.tar.gz
sudo ./install.sh
```

With WSL's default NAT networking, forward the supervisor port from Windows.
**In Administrator PowerShell**, using your installed distro's actual name:

```powershell
$WindowsLanIp = '10.11.200.22'
$ControlPlaneIp = '10.11.200.10'
$WslDistro = 'Ubuntu'  # Use the exact name from wsl --list --verbose.
$WslIp = (wsl.exe -d $WslDistro hostname -I).Trim().Split(' ')[0]
netsh interface portproxy add v4tov4 listenaddress=$WindowsLanIp listenport=9443 connectaddress=$WslIp connectport=9443
New-NetFirewallRule -Name 'MeasurementPlane-Supervisor' -DisplayName 'Measurement Plane supervisor' -Direction Inbound -Protocol TCP -LocalAddress $WindowsLanIp -LocalPort 9443 -RemoteAddress $ControlPlaneIp -Action Allow
```

The WSL address can change after restart; refresh the forwarding rule when it
does. If Linux firewall rules are active, account for Windows port-proxy source
translation rather than assuming it preserves the original control-plane IP.
Microsoft documents [WSL LAN access and port forwarding](https://learn.microsoft.com/en-us/windows/wsl/networking).
Arrange distro startup after Windows reboot with the site's administrator;
enabling a Linux service does not itself provision Windows boot automation.
Reattach physical USB devices from Windows and verify that the selected Linux
Docker daemon can access them before deploying a physical agent. These WSL
networking, USB, and reboot steps have not been acceptance-tested on your Windows
hardware by this documentation change.

## 8. Verify the installation

### Network and process checks

**From a Linux resource host:**

```bash
nc -vz 10.11.200.10 4222
docker ps -a
```

**From Windows PowerShell:**

```powershell
Test-NetConnection 10.11.200.10 -Port 4222
docker ps -a
```

For a managed node, **from the admin workstation/control-plane host**:

```bash
nc -vz 10.11.200.21 9443
```

The topology-service container must also be able to reach that address. A TCP
connection only proves reachability; the GUI's **Check now** verifies mTLS and
Docker access. A successful SSH login proves neither NATS nor supervisor access.

### Time and hardware checks

Connect both time taggers' physical WR/PPS inputs correctly and configure the
actual PPS channel. Configure both server clocks to the same approved NTP
source. Check the configured source and offset before acquisition:

```bash
# Linux: identify the time service in use.
timedatectl status
# If using chrony:
chronyc sources -v
chronyc tracking
# If using systemd-timesyncd instead:
timedatectl timesync-status
```

```powershell
# Windows:
w32tm /query /source
w32tm /query /status
w32tm /stripchart /computer:10.11.200.200 /samples:5 /dataonly
[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
```

On Linux, `date -u +%s` prints the comparable Unix second. Comparing commands
run at different moments is not a precise synchronization test. NTP status also
does not prove that the physical PPS inputs or WR interval labels agree; check
the detection logs for successful PPS initialization and investigate repeated
timing/overflow warnings.

### GUI acceptance

1. Confirm each agent log reports a NATS connection and capability advertising.
2. In the legacy GUI, confirm both real time-tagger endpoints are selectable.
   In the dev GUI, confirm resource advertisements; enroll servers separately if
   lifecycle management is needed.
3. In the dev Topology workspace create detector nodes and bind each to its
   real time tagger and photon channel. A server entry is not a detector node.
4. Find/calibrate the coincidence delay: use legacy peak search, or Automatic
   coincidence analysis in the dev GUI with a suitable maximum path difference.
5. Run a short acquisition, verify histogram/singles rates, then Stop. Confirm
   both requested data streams stop before starting a longer experiment.

## 9. Updates, reboot, and troubleshooting

**Core updates, on the control-plane host:** stop/save experiments before
recreating services. Then `git pull` and run the same core command/channel used
for installation. Keep `.env`, supervisor certificates, and persistent volumes.

**Script-installed agents, on their resource host:** rerun their deployment
launcher to pull and replace that named container. Do this between acquisitions.
Containers use `unless-stopped`; Linux Docker must start at boot. Windows desktop
also needs its Docker engine/session, WSL, and any USB attachment restored.

**Supervisor-managed agents:** the generated supervisor configuration defaults
to `pullPolicy: if_not_present`. To refresh an already cached `latest` image,
pre-pull it on that same resource-host Docker daemon before redeploying through
the GUI. For a private image, log in for that CLI account first. A supervisor
service does not inherit your interactive user's registry credentials; the
pre-pulled image is available through the daemon's local cache.

| Symptom | Check |
| --- | --- |
| SSH refused/timeout | Host IP, port 22, `ssh`/`sshd` service, firewall source address |
| SSH password fails on Windows | Use the account password rather than Hello PIN; verify account/domain name |
| SSH key rejected on Windows | Administrator vs standard-user key file and its ACL |
| `docker version` has no server | Docker Engine/Desktop is not running, wrong Docker context, or missing permissions |
| Image pull denied | GHCR package access and login for the account running the pull |
| Container runs but no resource appears | Actual `BROKER_URL`, outbound 4222, NATS connection logs |
| Server advertises but GUI cannot manage it | Install/enroll the supervisor; SSH access alone is insufficient |
| Supervisor certificate mismatch | Its certificate address must match the GUI address, including forwarded Windows LAN IP |
| Supervisor refuses a container | Only supervisor-labeled agents are managed; do not overwrite an unmanaged container |
| Windows Time Tagger unavailable | usbipd bind/attach state, Docker's USB visibility, competing native application |
| Bash script reports `^M`/bad interpreter | Use LF line endings; the Windows clone command sets `core.autocrlf=false` |
| Linux bootstrap sent to PowerShell | Use Git Bash for manual agent scripts, or install the bundle inside the Linux guest/WSL target |
| Peak disappears or PPS warnings persist | Inspect clocks, PPS wiring/labeling, data gaps, and overflow logs; capture evidence before restarting |

Validate USB access, PPS timing, remote management, and restart behavior on
each hardware host before starting an unattended experiment.
