# Real deployment

The control plane runs the GUI and analysis services. A small supervisor on each
hardware server lets the GUI deploy agents there. Follow sections 1–5 for a new
installation; existing servers use [later connections](#54-later-connections).
Section 6 is the terminal alternative.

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
- Hardware server: Ubuntu 22.04+/Debian 12+ with systemd, or Windows with WSL 2 support; SSH and an administrator account.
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
| Control plane → hardware server (GUI connection and management) | `22` |
| Browser → orchestrator, when used | `18080` |
| Browser → NATS WebSocket, when used | `8080` |

Use stable IPs and the lab network/VPN. Default GUI/NATS access is not protected
for public Internet use. [Docker-published ports can bypass UFW](https://docs.docker.com/engine/install/ubuntu/).

## 4. Measurement plane / control plane

**Required once — get the deployment files.** On the control-plane computer,
in Bash (Git Bash on Windows). For an existing checkout, use `git pull` instead:

```bash
git clone -c core.autocrlf=false https://github.com/measurement-plane/measurement-plane-deployment.git
cd measurement-plane-deployment
```

**Recommended checks:** confirm that Docker is running and the deployment tools
are installed. These commands only report versions:

```bash
docker version
docker compose version
openssl version
python3 --version
```

**Required on first installation — save your configuration.** Copy the template
to `.env`, where your ports, addresses, and GUI credentials are stored. Keep
your existing `.env` on updates.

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

**Required — start the core** with the command from section 1. Rerun it after
editing `.env`. **Optional diagnostics:** `status` lists the containers and
`logs` displays their output. Use `--dev` on these commands too if selected:

```bash
./scripts/deploy-core.sh status
./scripts/deploy-core.sh logs
```

## 5. Bring up the infrastructure from the GUI

Use the dev GUI (`./scripts/deploy-core.sh --dev`). **Server setup is needed only
for the first connection.** Later, reuse the saved server and its agents.

### 5.1 Enable SSH on the server — first connection only

SSH lets the GUI install and manage the server. Use an account with administrator
permissions and its account password. You do not need to generate SSH keys,
copy certificates, clone repositories, or install Docker yourself.

#### Linux server

On Ubuntu 22.04+ / Debian 12+, run once on the server:

```bash
sudo apt-get update
sudo apt-get install -y openssh-server
sudo systemctl enable --now ssh
```

**Only if a firewall blocks SSH:** allow TCP `22` from the control-plane computer.
The account must have `sudo` access. The GUI installs missing Python/Docker and
starts the management service; it keeps an existing Docker installation.

#### Windows server

**WSL 2** means Windows Subsystem for Linux, version 2. It runs Ubuntu in a
small virtual machine so the Docker agents can run on Windows.

Windows 10 Enterprise can use WSL 2. For this guide, use a fully updated 64-bit
Windows 10 **22H2 (build 19045)** or **Enterprise LTSC 2021 (build 19044)**;
Windows 11 and Windows Server with WSL 2 are also suitable. Run `winver` to check.
Enterprise **LTSC 2019 (build 17763)** cannot run WSL 2; it needs an OS upgrade.
[Microsoft Windows builds](https://learn.microsoft.com/en-us/windows/release-health/release-information).

**Required once:** open **Task Manager → Performance → CPU** and check that
**Virtualization** says **Enabled**. If disabled, enable Intel VT-x / AMD-V (SVM)
in the computer's BIOS/UEFI, or ask your IT administrator. If Windows itself is
a VM, its host must allow nested virtualization.

In **PowerShell as Administrator**, enable SSH once:

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
}
```

Use a Windows administrator account and its **password**, rather than a Windows
Hello PIN. The GUI prepares Ubuntu/WSL, Docker, and automatic startup. If Windows
requires a restart, it displays **Restart server and continue**; click when ready.
[Microsoft SSH setup](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse).

<details>
<summary>Check or enable WSL 2 yourself — first connection only</summary>

**Optional for GUI setup:** Connect normally prepares WSL for you. Use these steps
if you want to prepare it yourself or setup reports that WSL is unavailable.
Run them under the **same Windows account you will enter for SSH**; Ubuntu
installations belong to that account.

1. **Check what is installed**, in PowerShell:

   ```powershell
   wsl --status
   wsl --list --verbose
   ```

   If Ubuntu is listed with **VERSION 2**, it already uses WSL 2; skip installation
   and use step 3 to update WSL. If WSL or Ubuntu is missing, continue below;
   that message is expected before installation.

2. **Only if Ubuntu is missing — install WSL and Ubuntu**, in **PowerShell as
   Administrator**. If Ubuntu is already installed, skip to step 3:

   ```powershell
   wsl --install -d Ubuntu
   ```

   Restart Windows when requested. If Ubuntu asks for a Linux username/password
   on first launch, complete that setup; it is separate from the Windows SSH login.

3. **Update WSL and select version 2**, after restarting:

   ```powershell
   wsl --update --web-download
   wsl --set-default-version 2
   wsl --list --verbose
   ```

   Only if the Ubuntu row still shows **VERSION 1**, convert that installation:

   ```powershell
   wsl --set-version Ubuntu 2
   ```

   Use the exact distro name shown by `wsl --list --verbose` if it differs from
   `Ubuntu`. Setting the default to 2 alone does not convert an existing distro.

4. **If Windows features are disabled**, enable both in Administrator PowerShell:

   ```powershell
   dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
   dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
   ```

   Restart Windows, then retry installation/update. If `--install` or `--update`
   is unrecognized, update Windows/WSL using the
   [Microsoft installation guide](https://learn.microsoft.com/en-us/windows/wsl/install)
   or its [manual installation steps](https://learn.microsoft.com/en-us/windows/wsl/install-manual).
   If Enterprise policy blocks installation, your IT administrator must enable it.

Finally, verify `wsl --list --verbose` shows Ubuntu with **VERSION 2**, then return
to **Infrastructure → Connect**. The GUI configures Linux service startup and
installs Docker; you do not need to configure those manually.
[Microsoft WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands).

</details>

**Physical USB instruments on Windows:** the device must also be attached to WSL.
This hardware step is separate from connecting the server; Windows USB attachment
is not automated by Connect. Follow [Microsoft's USB guide](https://learn.microsoft.com/en-us/windows/wsl/connect-usb).
A virtual agent does not need USB attachment.

### 5.2 Connect from the GUI

1. Open **Infrastructure** in the dev GUI.
2. Enter the server IP, for example `192.168.50.21`, and click **Connect**.
3. When asked, enter the SSH username/password and click **Connect** again.
4. Wait for **connected**. Installation progress and any error appear in the form.

Pairing happens automatically. Passwords are not saved. Only SSH (`22`, or your
custom port under **Advanced**) must be reachable from the control plane; no
separate management port needs opening. Use the lab network/VPN or HTTPS when
entering credentials. Internet access is needed on the server to install missing
packages and pull agent images.

### 5.3 Deploy resource agents

1. Under **Deploy resource agent**, select the connected server and agent type.
2. Set a unique endpoint, such as `/timetagger/alice`.
3. Set **NATS broker** to `nats://192.168.50.10:4222` (your control-plane IP).
4. Choose physical or virtual mode and enter the instrument settings.
5. Click **Deploy agent**. Use its Start/Stop/Restart/Remove buttons and logs afterward.

For a **Detection agent**, set the driver mode, serial, acquired channels, PPS
channel, maximum events, and buffer duration. **Channel settings** provides one
row per acquired channel: trigger level (V), event divider, dead time (ps), and
input delay (ps). Blank cells leave the device setting unchanged; the PPS divider
is fixed to 1. These are the [Swabian API units](https://www.swabianinstruments.com/static/documentation/TimeTagger/api/TimeTagger.html).

Initial defaults match the launcher: channels 1–8, PPS 8, 10,000,000 events,
10 s buffer, 0.5 V trigger levels, and divider 10 on channels 1–4. **Virtual data**
controls the simulated duration, rate, seed, and optional file path inside the
agent. **PPS timing** exposes the server/PPS tolerance (default 0.49 s).

For a server connected with an older management service, click **Connect** and
enter its SSH login once to upgrade it before deploying with these settings.

Stop other software using the same instrument before deploying its agent.
Create detector nodes in **Topology** and bind them to the advertised
endpoint/channel when configuring measurements.

### 5.4 Later connections

Open **Infrastructure** and reuse the saved server. **Connect** checks or repairs
the connection; healthy servers reconnect without asking for a password. Offline
servers and their last known agents stay visible. Start an agent if it is stopped.

Keep the control plane's data volumes and `secrets/supervisor-pki`: these contain
the saved registration and automatic pairing. Do not repeat first-time setup
when restarting the GUI or taking another measurement.

The [manual supervisor guide](RESOURCE_SUPERVISOR_ONBOARDING.md) is an optional
terminal alternative for administrators; the GUI workflow does not require it.

## 6. Deploy agents from inside a server

Use this alternative when working locally or over SSH on the hardware server.
These agents advertise on NATS but are not automatically managed by the GUI.

### 6.1 Choose the terminal

- **Linux:** Bash with Docker Engine running.
- **Windows with Ubuntu/WSL:** Bash inside the prepared distro.
- **Windows with Docker Desktop:** install [Git for Windows](https://gitforwindows.org/)
  and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/).
  Use the WSL 2 backend, Linux containers, and Git Bash. Prepare USB forwarding
  as in [Windows server setup](#windows-server). Docker Desktop is not supported
  on Windows Server editions.

**Only for terminal deployment:** Linux/WSL needs Git to download the deployment
files; install it if missing with `sudo apt-get install -y git`.

**Optional convenience:** to run Docker without `sudo`, add the account with
`sudo usermod -aG docker "$USER"` and log out/back in. This grants administrative
access and is not needed for GUI management. The examples below assume Docker
works as your user; otherwise run the launchers with `sudo`.

**Optional — from PowerShell**, open Git Bash with:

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

**Required for valid timing measurements:** use the same NTP source and the
correct WR/PPS inputs on both servers. **Recommended checks before an experiment:**
inspect clock synchronization. On Linux, where the time service is installed:

```bash
timedatectl status
```

Check `chronyc tracking` / `chronyc sources -v`, or `timedatectl timesync-status`,
according to the time service used. On Windows, `w32tm` reports the time source,
sync state, and NTP offset; `Test-NetConnection` checks NATS reachability:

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
| SSH fails | Server IP, SSH port, ssh/sshd service, username/account password, firewall |
| Docker unavailable | Engine running, context, account permissions |
| Agent missing | Broker IP, port 4222, connection logs |
| Remote management unavailable | Click Connect; check SSH forwarding and the displayed setup error |
| USB unavailable | Attachment, device visibility, competing application |
| PPS/peak failure | Clocks, PPS wiring/labels, data gaps, overflow logs |
