# Real deployment

Run the core on the control-plane computer and agents on their hardware computers.

- [1. Choose the deployment path](#1-choose-the-deployment-path)
- [2. Network](#2-network)
- [3. Control plane](#3-control-plane)
- [4. Linux server](#4-linux-server)
- [5. Windows server](#5-windows-server)
- [6. Verify the measurement](#6-verify-the-measurement)
- [7. Updates](#7-updates)

## 1. Choose the deployment path

Latest version:

```bash
./scripts/deploy-core.sh
```

Dev version:

```bash
./scripts/deploy-core.sh --dev
```

## 2. Network

Replace these example addresses with your own:

| Computer | Example IP |
| --- | --- |
| Control plane | `192.168.50.10` |
| Linux hardware server | `192.168.50.21` |
| Windows hardware server | `192.168.50.22` |
| Admin workstation | `192.168.50.30` |
| NTP server | `192.168.50.200` |

| Connection | TCP port |
| --- | --- |
| Browser → control plane | `8050` |
| Agents → control plane (NATS) | `4222` |
| Admin/bootstrap computer → hardware server (optional SSH) | `22` |
| Control plane → managed server (optional supervisor) | `9443` |
| Browser → orchestrator, when used | `18080` |
| Browser → NATS WebSocket, when used | `8080` |

Use stable IPs and the lab network/VPN. Default GUI/NATS access is not protected
for public Internet use. [Docker-published ports can bypass UFW](https://docs.docker.com/engine/install/ubuntu/).

## 3. Control plane

**On the control-plane computer, in Bash:** install Git, Docker with Compose v2,
OpenSSL, and Python 3. On Windows use Git Bash and Linux containers.

```bash
git clone -c core.autocrlf=false https://github.com/measurement-plane/measurement-plane-deployment.git
cd measurement-plane-deployment
docker version
docker compose version
openssl version
python3 --version
```

**First installation only** — copy the template. Keep your existing `.env` on updates.

```bash
cp env/core.env.example .env
```

For access from another laptop, use the IP of the computer running Docker.
Example `.env` for a deployment at `192.168.50.10`:

```ini
GUI_HOST_PORT=8050
ORCHESTRATOR_HOST_PORT=18080
ORCHESTRATOR_PUBLIC_URL=http://192.168.50.10:18080
BROKER_URL=nats://nats:4222
```

Open **http://192.168.50.10:8050** from the other laptop. The public URL is for
the orchestrator; leave it blank when browsing locally. Allow incoming TCP
`8050` and, when used, `18080` on the deployment computer's firewall.

All deployment images are public; no registry login is needed.
For dev, set `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and `AUTH_SECRET` for GUI login.

Start with the command from section 1; rerun it after editing `.env`.
Use `--dev` on later commands too if selected:

```bash
./scripts/deploy-core.sh status
./scripts/deploy-core.sh logs
```

## 4. Linux server

For dev-GUI management, skip the manual agent launch and use the supervisor
option below after SSH/Docker setup.

### SSH

**On the hardware server, in Bash** (Ubuntu/Debian):

```bash
sudo apt-get update
sudo apt-get install -y openssh-server git openssl python3 netcat-openbsd usbutils
sudo systemctl enable --now ssh
sudo systemctl status ssh --no-pager
ip -br address
```

If UFW is active, allow your admin workstation:

```bash
sudo ufw allow from 192.168.50.30 to any port 22 proto tcp
```

**From your Mac/Linux workstation:**

```bash
ssh ADMIN_USER@192.168.50.21
```

Verify the host fingerprint against the server console:

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

### Optional SSH key

**On your workstation**, create a key if needed; keep an existing key unchanged:

```bash
ssh-keygen -t ed25519 -f "$HOME/.ssh/measurement_plane_ed25519" -C measurement-plane-admin
ssh-copy-id -i "$HOME/.ssh/measurement_plane_ed25519.pub" ADMIN_USER@192.168.50.21
ssh -i "$HOME/.ssh/measurement_plane_ed25519" ADMIN_USER@192.168.50.21
```

Without `ssh-copy-id`, copy the public key with:

```bash
cat "$HOME/.ssh/measurement_plane_ed25519.pub" | ssh ADMIN_USER@192.168.50.21 'umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys; chmod 700 ~/.ssh; chmod 600 ~/.ssh/authorized_keys'
```

[Ubuntu SSH reference](https://ubuntu.com/server/docs/service-openssh/).

### Docker

**On a fresh Ubuntu server:**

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
sudo usermod -aG docker "$USER"
```

Log out and back in. Docker-group membership grants administrative access.
For [Debian](https://docs.docker.com/engine/install/debian/) or an existing
[Ubuntu installation](https://docs.docker.com/engine/install/ubuntu/), use Docker's matching instructions.

```bash
docker version
docker compose version
nc -vz 192.168.50.10 4222
```

Physical Swabian/Kinesis images require `linux/amd64`. ARM images use virtual drivers.

### Start the detection agent

**On the Linux hardware server, in Bash:**

```bash
git clone -c core.autocrlf=false https://github.com/measurement-plane/measurement-plane-deployment.git
cd measurement-plane-deployment
```

For an existing checkout, use `git pull`. **First installation only:**

```bash
cp env/agents/detection-agent.env.example env/detection-agent.env
```

Edit `env/detection-agent.env` for that device:

```ini
CONTAINER_NAME=detection_agent_alice
IMAGE_NAME=ghcr.io/measurement-plane/detection-agent:latest
BROKER_URL=nats://192.168.50.10:4222
ENDPOINT=/timetagger/alice
TT_TYPE=swabian
TT_SERIAL=REPLACE_WITH_THE_PHYSICAL_SERIAL
PPS_CHANNEL=8
TT_CHANNELS=1|2|3|4|8
TT_EVENT_DIVIDERS=1=1,2=1,3=1,4=1
```

Use unique container names/endpoints and the actual serial, channels, trigger
levels, and dividers. This example uses divider 1; the template uses 10 on
channels 1–4. Keep channel separators `|` literally; do not `source` the file.
The broker must be the control-plane IP. Close other software using the device.

```bash
./scripts/agents/deploy-detection-agent.sh
./scripts/agents/deploy-detection-agent.sh status
./scripts/agents/deploy-detection-agent.sh logs
```

Ctrl+C exits log viewing; the container keeps running. For another tagger, use a
separate env file with its own name, endpoint, and serial:

```bash
ENV_FILE=/absolute/path/to/bob.env ./scripts/agents/deploy-detection-agent.sh
```

### Optional: polarization controller

**On the Linux hardware server**, copy once, edit, and deploy:

```bash
cp env/agents/polarization-controller.env.example env/polarization-controller.env
# Edit BROKER_URL, ENDPOINT, HWP_ADDR, QWP_ADDR, and DRIVER_TYPE.
./scripts/agents/deploy-polarization-controller.sh
```

Use the actual `/dev/...` paths for the two controllers.
See [other hardware installers](../README.md#optional-hardware-agent-installers).

### Optional: manage this Linux server from the dev GUI

Use this instead of starting agents with the scripts above. The supervisor needs
systemd and Python 3.10+ (e.g. Ubuntu 22.04+ or Debian 12+).

**On the control-plane host**, use the deployment checkout and existing
`secrets/supervisor-pki` that started the core. Clone the sibling repo if absent:

```bash
git clone --branch v0.2.0 --depth 1 https://github.com/measurement-plane/resource-supervisor.git ../resource-supervisor
```

Allow the control-plane IP **on the Linux hardware server**, if UFW is active:

```bash
sudo ufw allow from 192.168.50.10 to any port 22 proto tcp
sudo ufw allow from 192.168.50.10 to any port 9443 proto tcp
```

**From the control plane**, verify SSH access, then install:

```bash
ssh ADMIN_USER@192.168.50.21
```

Exit that SSH session, then run on the control plane:

```bash
./scripts/setup/bootstrap-supervisor-node.sh alice 192.168.50.21 ADMIN_USER@192.168.50.21 9443 22
```

**On the hardware server:**

```bash
sudo systemctl status measurement-plane-resource-supervisor --no-pager
```

In **Infrastructure → Remote nodes**, add the certified IP and port `9443`, then
**Check now**. Only supervisor-managed containers have lifecycle controls;
stop a manually installed agent before deploying its managed replacement.
Keep CA/client private keys on the control plane. For installation without SSH,
see [resource-server onboarding](RESOURCE_SUPERVISOR_ONBOARDING.md).

### Verify the Linux server

```bash
nc -vz 192.168.50.10 4222
docker ps -a
lsusb
timedatectl status
```

Check `chronyc tracking` / `chronyc sources -v`, or `timedatectl timesync-status`,
according to the NTP service installed.

## 5. Windows server

Terminal labels below distinguish PowerShell, Git Bash, and Ubuntu/WSL.
For dev-GUI management, use the WSL supervisor option instead of the manual launch.

### SSH

**On Windows, in Administrator PowerShell:**

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
}
Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Enabled True -RemoteAddress '192.168.50.30'
Get-Service sshd
Get-NetIPAddress -AddressFamily IPv4
```

**From your workstation:**

```bash
ssh WINDOWS_USER@192.168.50.22
```

Use the account password, not the Hello PIN. Verify the host fingerprint from Windows:

```powershell
ssh-keygen.exe -lf "$env:ProgramData\ssh\ssh_host_ed25519_key.pub"
```

[Microsoft SSH setup](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse).

### Optional SSH key

**On your Mac/Linux workstation**, create a key if needed, then copy its public
key. Keep an existing private key unchanged:

```bash
ssh-keygen -t ed25519 -f "$HOME/.ssh/measurement_plane_ed25519" -C measurement-plane-admin
scp "$HOME/.ssh/measurement_plane_ed25519.pub" WINDOWS_USER@192.168.50.22:measurement-plane-admin.pub
```

**On Windows**, for an administrator account, run elevated PowerShell:

```powershell
$AuthorizedKeys = "$env:ProgramData\ssh\administrators_authorized_keys"
Get-Content "$env:USERPROFILE\measurement-plane-admin.pub" | Add-Content -Encoding ascii -Path $AuthorizedKeys
icacls.exe $AuthorizedKeys /inheritance:r /grant:r '*S-1-5-32-544:F' '*S-1-5-18:F'
```

For a standard account, run PowerShell as that user instead:

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\.ssh" | Out-Null
$AuthorizedKeys = "$env:USERPROFILE\.ssh\authorized_keys"
Get-Content "$env:USERPROFILE\measurement-plane-admin.pub" | Add-Content -Encoding ascii -Path $AuthorizedKeys
$UserSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
icacls.exe $AuthorizedKeys /inheritance:r /grant:r "*${UserSid}:F" '*S-1-5-18:F'
```

[Microsoft SSH key reference](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement).

### WSL and USB

**Windows Server editions:** use a Linux host/guest with hardware passthrough.
Docker Desktop and a native Windows supervisor installer are not supported.

**In Administrator PowerShell:**

```powershell
wsl --install
wsl --update
wsl --list --verbose
winget install --interactive --exact dorssel.usbipd-win
usbipd list
usbipd bind --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
```

Complete WSL setup/restart if requested. Keep a WSL terminal open, then attach
from PowerShell:

```powershell
usbipd attach --wsl --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
```

Reattach after unplugging/restarting. The device is unavailable to native Windows
software while attached. [USB forwarding reference](https://learn.microsoft.com/en-us/windows/wsl/connect-usb).

### Start the detection agent

On supported Windows desktop editions, install [Git for Windows](https://gitforwindows.org/)
and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
with the WSL 2 backend and Linux containers. Docker Desktop must be running.

To enter Git Bash from a PowerShell session:

```powershell
& 'C:\Program Files\Git\bin\bash.exe' --login -i
```

**In Git Bash**, verify Docker:

```bash
docker version
docker info --format '{{.OSType}}/{{.Architecture}}'
usbipd.exe list
```

Physical drivers require a `linux/amd64` engine. Set `TIMETAGGER_USB_HARDWARE_ID`
to the device VID:PID if it differs from the template's `151f:0023`.

**On the Windows hardware server, in Git Bash:**

```bash
git clone -c core.autocrlf=false https://github.com/measurement-plane/measurement-plane-deployment.git
cd measurement-plane-deployment
```

For an existing checkout, use `git pull`. **First installation only:**

```bash
cp env/agents/detection-agent.env.example env/detection-agent.env
```

Edit `env/detection-agent.env` for that device:

```ini
CONTAINER_NAME=detection_agent_bob
IMAGE_NAME=ghcr.io/measurement-plane/detection-agent:latest
BROKER_URL=nats://192.168.50.10:4222
ENDPOINT=/timetagger/bob
TT_TYPE=swabian
TT_SERIAL=REPLACE_WITH_THE_PHYSICAL_SERIAL
PPS_CHANNEL=8
TT_CHANNELS=1|2|3|4|8
TT_EVENT_DIVIDERS=1=1,2=1,3=1,4=1
```

Use unique container names/endpoints and the actual serial, channels, trigger
levels, and dividers. This example uses divider 1; the template uses 10 on
channels 1–4. Keep channel separators `|` literally; do not `source` the file.
The broker must be the control-plane IP. Close other software using the device.

```bash
./scripts/agents/deploy-detection-agent.sh
./scripts/agents/deploy-detection-agent.sh status
./scripts/agents/deploy-detection-agent.sh logs
```

Ctrl+C exits log viewing; the container keeps running. For another tagger, use a
separate env file with its own name, endpoint, and serial:

```bash
ENV_FILE=/c/Users/WINDOWS_USER/another-tagger.env ./scripts/agents/deploy-detection-agent.sh
```

### Optional: polarization controller

First expose both controllers as Linux `/dev/...` devices in the Docker engine;
Windows COM names cannot be used directly. Then, **in Git Bash**, copy once, edit,
and deploy:

```bash
cp env/agents/polarization-controller.env.example env/polarization-controller.env
# Edit BROKER_URL, ENDPOINT, HWP_ADDR, QWP_ADDR, and DRIVER_TYPE.
./scripts/agents/deploy-polarization-controller.sh
```

The time-tagger USB helper does not configure waveplate USB/serial passthrough.
See [other hardware installers](../README.md#optional-hardware-agent-installers).

### Windows host with a WSL Linux supervisor

For dev-GUI management, use this alternative to the script/Docker Desktop path.
Install [Docker Engine inside Ubuntu/WSL](https://docs.docker.com/engine/install/ubuntu/)
and [enable systemd](https://learn.microsoft.com/en-us/windows/wsl/systemd).
Use Python 3.10+ and one Docker daemon; Desktop integration alone does not supply
`docker.service`. Stop any script-installed agent using the same instrument.

**Inside Ubuntu/WSL**, verify:

```bash
ps -p 1 -o comm=
sudo systemctl status docker --no-pager
```

PID 1 must be `systemd`. **On the control-plane host**, use its existing deployment
checkout and `secrets/supervisor-pki`. Clone the sibling repo if absent:

```bash
git clone --branch v0.2.0 --depth 1 https://github.com/measurement-plane/resource-supervisor.git ../resource-supervisor
```

Create the Windows node bundle:

```bash
./scripts/setup/create-supervisor-node-bundle.sh bob 192.168.50.22 9443
```

Securely transfer that node bundle to Windows. **Inside Ubuntu/WSL:**

```bash
mkdir -p /tmp/measurement-plane-supervisor-install
cd /tmp/measurement-plane-supervisor-install
tar -xzf /mnt/c/Users/WINDOWS_USER/resource-supervisor-bob.tar.gz
sudo ./install.sh
```

Remove the transferred archive/extracted files after verification; they contain
the node private key. For WSL NAT, **in Administrator PowerShell**:

```powershell
$WindowsLanIp = '192.168.50.22'
$ControlPlaneIp = '192.168.50.10'
$WslDistro = 'Ubuntu'
$WslIp = (wsl.exe -d $WslDistro hostname -I).Trim().Split(' ')[0]
netsh interface portproxy add v4tov4 listenaddress=$WindowsLanIp listenport=9443 connectaddress=$WslIp connectport=9443
New-NetFirewallRule -Name 'MeasurementPlane-Supervisor' -DisplayName 'Measurement Plane supervisor' -Direction Inbound -Protocol TCP -LocalAddress $WindowsLanIp -LocalPort 9443 -RemoteAddress $ControlPlaneIp -Action Allow
```

Use the actual distro name. Refresh forwarding when its IP changes; account for
port-proxy source translation in Linux firewall rules. Configure WSL startup,
USB reattachment, and verify reboot recovery locally. This route requires target-hardware
validation. In **Infrastructure → Remote nodes**, add the Windows LAN IP and
port `9443`, then **Check now**. Keep CA/client private keys on the control plane.
[WSL networking reference](https://learn.microsoft.com/en-us/windows/wsl/networking).

### Verify the Windows server

**In PowerShell:**

```powershell
Test-NetConnection 192.168.50.10 -Port 4222
w32tm /query /source
w32tm /query /status
w32tm /stripchart /computer:192.168.50.200 /samples:5 /dataonly
```

Run `docker ps -a` in Git Bash for Docker Desktop, or inside Ubuntu/WSL for
the supervisor-managed Docker engine.

## 6. Verify the measurement

1. Confirm NATS connection, capability advertising, and PPS initialization in agent logs.
2. Check both time-tagger endpoints/channels in the GUI; bind detector nodes in dev Topology.
3. Run a short coincidence measurement, inspect the histogram, then Stop.
4. Confirm both streams stop. NTP status alone does not prove WR/PPS labels agree.

## 7. Updates

Stop/save measurements first. **On the control plane:**

```bash
git pull
./scripts/deploy-core.sh
```

Use `--dev` if selected. Keep `.env`, certificates, and persistent volumes.
Rerun hardware-agent launchers to update script-installed containers.
Supervisor-managed agents cache images: pre-pull an updated image on their
Docker daemon before redeploying.

| Problem | Check |
| --- | --- |
| SSH fails | IP, port 22, ssh/sshd service, account, key permissions, firewall |
| Docker unavailable | Engine running, context, account permissions |
| Agent missing | Broker IP, port 4222, connection logs |
| Remote management unavailable | Supervisor service, certificate address, port 9443 |
| USB unavailable | Attachment, device visibility, competing application |
| PPS/peak failure | Clocks, PPS wiring/labels, data gaps, overflow logs |
