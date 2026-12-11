# Real deployment

Follow sections 1–5 to deploy the measurement plane, connect hardware servers,
and deploy their resource agents from the GUI. Section 6 is the terminal alternative.

- [1. Choose the deployment path](#1-choose-the-deployment-path)
- [2. Requirements](#2-requirements)
- [3. Network](#3-network)
- [4. Measurement plane / control plane](#4-measurement-plane--control-plane)
- [5. Bring up the infrastructure from the GUI](#5-bring-up-the-infrastructure-from-the-gui)
- [6. Deploy agents from inside a server](#6-deploy-agents-from-inside-a-server)
- [7. Verify the measurement](#7-verify-the-measurement)
- [8. Updates](#8-updates)

## 1. Choose the deployment path

Latest version:

```bash
./scripts/deploy-core.sh
```

Dev version:

```bash
./scripts/deploy-core.sh --dev
```

## 2. Requirements

- Control plane: Git, Docker with Compose v2, OpenSSL, Python 3, and an SSH client.
- Hardware server: Linux/systemd with Python 3.10+, or Ubuntu/WSL on Windows.
- Physical Swabian/Kinesis drivers: Intel/AMD (`linux/amd64`); ARM images use virtual drivers.

Install Docker for the [control-plane OS](https://docs.docker.com/engine/install/).
All deployment images are public; no registry login is needed.

## 3. Network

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

## 4. Measurement plane / control plane

**On the control-plane computer, in Bash** (Git Bash on Windows):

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

## 5. Bring up the infrastructure from the GUI

The Infrastructure workspace requires `--dev`. Complete these steps before
starting agents. A remote server must be powered on and reachable.

### 5.1 Prepare the hardware server

#### Linux server

**On Ubuntu 22.04+ / Debian 12+**, with a sudo-capable account:

```bash
sudo apt-get update
sudo apt-get install -y openssh-server git openssl python3 ca-certificates netcat-openbsd usbutils
docker --version
```

Keep an existing Docker installation. If the Docker command is missing, install
Engine using the [Ubuntu](https://docs.docker.com/engine/install/ubuntu/) or
[Debian](https://docs.docker.com/engine/install/debian/) instructions. Mixing
Ubuntu's `docker.io`/`containerd` with Docker's `containerd.io` causes a package conflict.

Once Docker is installed:

```bash
sudo systemctl enable --now ssh docker
sudo docker version
sudo usermod -aG docker "$USER"
ip -br address
```

Log out and back in after changing Docker-group membership; this grants administrative access.
If UFW is active, allow the admin workstation and control plane:

```bash
sudo ufw allow from 192.168.50.30 to any port 22 proto tcp
sudo ufw allow from 192.168.50.10 to any port 22 proto tcp
sudo ufw allow from 192.168.50.10 to any port 9443 proto tcp
```

**From the control-plane host:**

```bash
ssh ADMIN_USER@192.168.50.21
```

Verify the host fingerprint against the server console:

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Return to the control-plane terminal after checking SSH. Passwords work for
bootstrap; SSH-key setup is optional:

<details>
<summary>Configure an SSH key for Linux</summary>

**On the control-plane host**, create a key if needed; keep an existing key unchanged:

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

</details>

**On the Linux server**, verify Docker, broker access, and USB visibility:

```bash
docker version
nc -vz 192.168.50.10 4222
lsusb
```

#### Windows server

The supervisor runs in **Ubuntu/WSL with its own Docker Engine**. Docker Desktop
integration alone does not provide the required `docker.service`. A native Windows
supervisor installer is not supplied; a Linux guest with hardware passthrough
is another option for Windows Server editions.

**On Windows, in Administrator PowerShell:**

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
}
Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Enabled True -RemoteAddress @('192.168.50.30', '192.168.50.10')
Get-Service sshd
Get-NetIPAddress -AddressFamily IPv4
```

**From the control-plane host:**

```bash
ssh WINDOWS_USER@192.168.50.22
```

Use the account password, not the Hello PIN. Verify the host fingerprint from Windows:

```powershell
ssh-keygen.exe -lf "$env:ProgramData\ssh\ssh_host_ed25519_key.pub"
```

Return to the control-plane terminal after checking SSH.
[Microsoft SSH setup](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse).

<details>
<summary>Configure an SSH key for Windows (optional)</summary>

**On the control-plane host**, create a key if needed, then copy its public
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

</details>

**In Administrator PowerShell**, prepare Ubuntu/WSL:

```powershell
wsl --install -d Ubuntu
wsl --update
wsl --list --verbose
```

Complete Ubuntu's account setup and any requested restart. **Inside Ubuntu/WSL**:

```bash
sudo apt-get update
sudo apt-get install -y git openssl python3 ca-certificates netcat-openbsd usbutils
python3 --version
docker --version
ps -p 1 -o comm=
```

Keep an existing Docker Engine in this distro. If missing, install it using the
[Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/); avoid mixing
Docker package sources. The supervisor requires this distro's `docker.service`.

PID 1 must be `systemd`. If needed, add the following to `/etc/wsl.conf`, preserving
existing settings:

```ini
[boot]
systemd=true
```

Apply that change with `wsl --shutdown` in PowerShell, then reopen Ubuntu.
[WSL systemd reference](https://learn.microsoft.com/en-us/windows/wsl/systemd).
**Inside Ubuntu/WSL**, start and check Docker:

```bash
sudo systemctl enable --now docker
sudo docker version
```

For a Swabian Time Tagger, **in Administrator PowerShell**:

```powershell
winget install --interactive --exact dorssel.usbipd-win
usbipd list
usbipd bind --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
usbipd attach --wsl --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
```

Keep Ubuntu/WSL running. Reattach USB after unplugging/restarting; native Windows
software cannot use the device while attached. Verify `lsusb` inside Ubuntu/WSL.
Waveplate controllers also need their Linux `/dev/...` devices exposed.
[USB forwarding reference](https://learn.microsoft.com/en-us/windows/wsl/connect-usb).

### 5.2 Install the remote supervisor

**On the control-plane host**, work in `measurement-plane-deployment` using the
same `secrets/supervisor-pki` that started the core. Keep CA/client private keys
there. Clone the sibling repository once, if absent:

```bash
git clone --branch v0.2.0 --depth 1 https://github.com/measurement-plane/resource-supervisor.git ../resource-supervisor
```

#### Install on Linux

**On the control-plane host:**

```bash
./scripts/setup/bootstrap-supervisor-node.sh alice 192.168.50.21 ADMIN_USER@192.168.50.21 9443 22
```

This copies the node bundle over SSH and runs its installer with `sudo`.

#### Install on Windows / Ubuntu-WSL

**On the control-plane host**, generate a certificate for the Windows LAN IP and
copy the node bundle through Windows SSH:

```bash
./scripts/setup/create-supervisor-node-bundle.sh bob 192.168.50.22 9443
scp dist/resource-supervisor-bob.tar.gz WINDOWS_USER@192.168.50.22:resource-supervisor-bob.tar.gz
```

**Inside Ubuntu/WSL on that Windows server**, adjust the Windows profile path:

```bash
mkdir -p /tmp/measurement-plane-supervisor-install
cd /tmp/measurement-plane-supervisor-install
tar -xzf /mnt/c/Users/WINDOWS_USER/resource-supervisor-bob.tar.gz
sudo ./install.sh
```

After verification, remove the transferred archive and extracted files containing
the node private key. For WSL NAT, **in Administrator PowerShell**:

```powershell
$WindowsLanIp = '192.168.50.22'
$ControlPlaneIp = '192.168.50.10'
$WslDistro = 'Ubuntu'
$WslIp = (wsl.exe -d $WslDistro hostname -I).Trim().Split(' ')[0]
netsh interface portproxy add v4tov4 listenaddress=$WindowsLanIp listenport=9443 connectaddress=$WslIp connectport=9443
New-NetFirewallRule -Name 'MeasurementPlane-Supervisor' -DisplayName 'Measurement Plane supervisor' -Direction Inbound -Protocol TCP -LocalAddress $WindowsLanIp -LocalPort 9443 -RemoteAddress $ControlPlaneIp -Action Allow
```

Refresh forwarding if the WSL IP changes; account for port-proxy source translation
in any Linux firewall. Configure WSL startup and USB reattachment after reboot,
and validate recovery on your hardware.
[WSL networking reference](https://learn.microsoft.com/en-us/windows/wsl/networking).

#### Check the service

**On Linux or inside Ubuntu/WSL:**

```bash
sudo systemctl status measurement-plane-resource-supervisor --no-pager
sudo journalctl -u measurement-plane-resource-supervisor -n 30 --no-pager
```

For installation without SSH, see [resource-server onboarding](RESOURCE_SUPERVISOR_ONBOARDING.md#option-b-bootstrap-without-control-plane-ssh).

### 5.3 Connect the server in the GUI

1. Open the dev GUI and log in.
2. Open **Infrastructure → Remote nodes**.
3. Enter a name, the certified server IP (`192.168.50.21` for Linux or
   `192.168.50.22` for Windows), and port `9443`.
4. Click **Add remote node**, then **Check now**.
5. Wait for **connected**. If unreachable, check the displayed error, routing,
   firewall, certificate address, and supervisor service.

The server remains listed when offline. SSH is used for installation;
normal GUI control uses the supervisor's mTLS connection.

### 5.4 Deploy resource agents from the GUI

1. Under **Deploy resource agent**, select the connected server.
2. Select **Detection agent** or **Polarization controller agent**.
3. Set a unique endpoint, such as `/timetagger/alice` or `/timetagger/bob`.
4. Set **NATS broker** to `nats://192.168.50.10:4222`.
5. Choose **Physical hardware** and enter the real serial/PPS/photon channels
   for a time tagger, or the controller device addresses for waveplates.
6. Click **Deploy agent** and wait for **ready**. Use **Live logs** if it fails.

The supervisor starts the container on that server. Its card provides
Start/Stop/Restart/Remove and logs. Stop any manually launched agent using the same
instrument before deploying its managed replacement.

Once ready, create detector nodes in **Topology** and bind them to the advertised
time-tagger endpoint/channel. A registered server alone is not a detector node.

## 6. Deploy agents from inside a server

Use this alternative when working locally or over SSH on the hardware server.
These agents advertise on NATS but are not automatically managed by the GUI.

### 6.1 Choose the terminal

- **Linux:** Bash with Docker Engine running.
- **Windows with Ubuntu/WSL:** Bash inside the prepared distro. Add your user
  with `sudo usermod -aG docker "$USER"`, then reopen the session before running
  the scripts without `sudo`.
- **Windows with Docker Desktop:** install [Git for Windows](https://gitforwindows.org/)
  and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/).
  Use the WSL 2 backend, Linux containers, and Git Bash. Prepare USB forwarding
  as in [Windows server setup](#windows-server). Docker Desktop is not supported
  on Windows Server editions.

From PowerShell, enter Git Bash with:

```powershell
& 'C:\Program Files\Git\bin\bash.exe' --login -i
```

### 6.2 Detection agent

**Inside the hardware server**, in the terminal selected above:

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

### 6.3 Polarization controller

**Inside the hardware server**, copy once, edit, and deploy:

```bash
cp env/agents/polarization-controller.env.example env/polarization-controller.env
# Edit BROKER_URL, ENDPOINT, HWP_ADDR, QWP_ADDR, and DRIVER_TYPE.
./scripts/agents/deploy-polarization-controller.sh
```

Use the actual `/dev/...` paths for the two controllers.
See [other hardware installers](../README.md#optional-hardware-agent-installers).

For another host, choose its own endpoint, container name, and device serial.
On Windows, a custom env path can be `/c/Users/WINDOWS_USER/bob.env` in Git Bash
or `/mnt/c/Users/WINDOWS_USER/bob.env` inside Ubuntu/WSL.

## 7. Verify the measurement

Configure both server clocks to the same NTP source and connect the actual WR/PPS
inputs. **On Linux**, or where the time service is installed:

```bash
timedatectl status
```

Check `chronyc tracking` / `chronyc sources -v`, or `timedatectl timesync-status`,
according to the time service used. **On Windows, in PowerShell:**

```powershell
Test-NetConnection 192.168.50.10 -Port 4222
w32tm /query /source
w32tm /query /status
w32tm /stripchart /computer:192.168.50.200 /samples:5 /dataonly
```

1. Confirm NATS connection, capability advertising, and PPS initialization in agent logs.
2. Check both time-tagger endpoints/channels in the GUI; bind detector nodes in dev Topology.
3. Run a short coincidence measurement, inspect the histogram, then Stop.
4. Confirm both streams stop. NTP status alone does not prove WR/PPS labels agree.

## 8. Updates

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
