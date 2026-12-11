# Real deployment

The control plane runs the GUI and analysis services. A small supervisor on each
hardware server lets the GUI deploy agents there. Follow sections 1–5 for a new
installation; existing servers use [later connections](#55-later-connections).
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

**First connection only:** complete 5.1–5.3 once when enrolling a new hardware
server. This prepares it for GUI management; it is not required for every
measurement, GUI restart, or reconnection. The Infrastructure workspace requires `--dev`.

If the server is already registered, use [later connections](#55-later-connections).
Keep the control plane's persistent volume and `secrets/supervisor-pki` so it
remembers servers and trusts their installed identities.

| Action | When needed | Purpose |
| --- | --- | --- |
| Prepare the server (5.1) | Once; skip software already installed | Provide the runtime and installation access |
| Install supervisor (5.2) | Once per new server | Let the GUI control Docker on that server |
| Add remote node (5.3) | Once per server in this control plane | Save its address and connection details |
| Deploy agent (5.4) | For a new agent or an intentional redeployment | Run the resource agent beside the hardware |
| Reconnect (5.5) | Later use | Reuse the saved server and agents |

**Labels below:** Required = needed for the chosen workflow; Only if = conditional;
Optional = convenience; Recommended = a useful verification or security check.

### 5.1 Prepare the hardware server

This guide uses SSH for the initial remote installation. **SSH is required for
that method**, but not for later GUI control. If installing at the server's
console instead, skip SSH setup and use the [local bundle installation](RESOURCE_SUPERVISOR_ONBOARDING.md#option-b-bootstrap-without-control-plane-ssh).

#### Linux server

**Required — runtime, once if missing.** On Ubuntu 22.04+ / Debian 12+, Python runs
the supervisor and CA certificates support HTTPS downloads:

```bash
sudo apt-get update
sudo apt-get install -y python3 ca-certificates
```

**Required — Docker.** It runs the agent containers. Check whether it is installed:

```bash
docker --version
```

Keep a working installation. Only if missing, use the [Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
or [Debian](https://docs.docker.com/engine/install/debian/) instructions. Installing
Ubuntu's `docker.io` alongside Docker's `containerd.io` causes a package conflict.

Start Docker now and enable it at boot; `docker version` confirms the daemon answers:

```bash
sudo systemctl enable --now docker
sudo docker version
```

**Required for SSH installation — remote access.** These commands let the control
plane log in for installation. Skip them if SSH already works:

```bash
sudo apt-get install -y openssh-server
sudo systemctl enable --now ssh
```

**Required — note the server address** for its certificate and GUI entry. If
you do not know it, this lists the Linux network interfaces:

```bash
ip -br address
```
**Only if firewall rules are needed**, allow the admin/control-plane addresses:

```bash
sudo ufw allow from 192.168.50.30 to any port 22 proto tcp
sudo ufw allow from 192.168.50.10 to any port 22 proto tcp
sudo ufw allow from 192.168.50.10 to any port 9443 proto tcp
```

**Recommended — test installation access.** From the control-plane host, log in
with the server's sudo-capable account, then return to the control-plane terminal:

```bash
ssh ADMIN_USER@192.168.50.21
```

<details>
<summary>Recommended: check the host fingerprint on the first SSH connection</summary>

A fingerprint identifies the SSH server's key. Comparing it confirms that you
are trusting the intended server before sending login credentials. It is a
security check, not a measurement-plane requirement. SSH remembers the accepted
key; a changed-key warning needs investigation.

**On the server's trusted local console:**

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Compare this value with the first SSH prompt on the control plane.
[OpenSSH host-key verification](https://man.openbsd.org/ssh.1#VERIFYING_HOST_KEYS).

</details>

<details>
<summary>Optional: use an SSH key for Linux login</summary>

An SSH key avoids entering the server account password for each SSH command.
Password login also works. `ssh-keygen` creates a key pair; `ssh-copy-id` installs
only its public key on the server; `ssh -i` tests that login.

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

When using the helpers, add this host entry to the control-plane account's
`~/.ssh/config` so they also select the custom key:

```sshconfig
Host 192.168.50.21
    User ADMIN_USER
    IdentityFile ~/.ssh/measurement_plane_ed25519
```

[Ubuntu SSH reference](https://ubuntu.com/server/docs/service-openssh/).

</details>

<details>
<summary>Optional: diagnose network or USB access</summary>

These tools are for checks only. `nc` tests access to the NATS port;
`lsusb` lists attached USB devices. They are not runtime dependencies.

```bash
sudo apt-get install -y netcat-openbsd usbutils
nc -vz 192.168.50.10 4222
lsusb
```

</details>

#### Windows server

**Required for this management method — Ubuntu/WSL 2.** The supervisor is a Linux
service; it uses Docker Engine inside that distro. Docker Desktop integration
alone does not provide its required `docker.service`. A native Windows installer
is not supplied; a Linux guest with hardware passthrough is another option.

**Only if WSL/Ubuntu is missing**, install it in Administrator PowerShell:

```powershell
wsl --install -d Ubuntu
wsl --update
wsl --list --verbose
```

`wsl --install` creates Ubuntu, `--update` updates WSL, and `--list` should show
Ubuntu using version **2**. Complete its account setup and any requested restart.
**Inside Ubuntu/WSL**,
install missing runtime packages; Python runs the supervisor:

```bash
sudo apt-get update
sudo apt-get install -y python3 ca-certificates
python3 --version
```

**Required — Docker Engine in this distro.** Keep a working installation;
only if missing, follow the [Ubuntu installation](https://docs.docker.com/engine/install/ubuntu/).
Avoid mixing Docker package sources.

```bash
docker --version
ps -p 1 -o comm=
```

`ps` checks whether the distro uses systemd, which starts the supervisor service.
**Only if PID 1 is not `systemd`**, add this to `/etc/wsl.conf`, preserving existing settings:

```ini
[boot]
systemd=true
```

Only after changing that file, run `wsl --shutdown` in PowerShell and reopen
Ubuntu. This stops WSL, so do it between measurements. Start Docker now and at
future distro starts, then check that it answers:

```bash
sudo systemctl enable --now docker
sudo docker version
```

[WSL systemd reference](https://learn.microsoft.com/en-us/windows/wsl/systemd).

**Required — note the Windows LAN address** for its certificate and GUI entry.
If unknown, list the addresses in PowerShell:

```powershell
Get-NetIPAddress -AddressFamily IPv4
```

**Required for the SSH/SCP installation method — Windows SSH.** This lets the
control plane copy the node bundle. Skip if SSH already works. In Administrator PowerShell:

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
```

**Only if firewall access needs configuration**, allow the admin and control plane:

```powershell
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22
}
Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Enabled True -RemoteAddress @('192.168.50.30', '192.168.50.10')
```

**Recommended — test installation access**, from the control-plane host:

```bash
ssh WINDOWS_USER@192.168.50.22
```

Use the account password, not the Hello PIN; return to the control-plane terminal afterward.

<details>
<summary>Recommended: check the host fingerprint on the first SSH connection</summary>

This checks the SSH server's identity, not a measurement-plane configuration.
On the Windows server's trusted local console, run this in Administrator PowerShell
and compare it with the SSH prompt. SSH remembers the accepted key:

```powershell
ssh-keygen.exe -lf "$env:ProgramData\ssh\ssh_host_ed25519_key.pub"
```

[OpenSSH host-key verification](https://man.openbsd.org/ssh.1#VERIFYING_HOST_KEYS).

</details>

<details>
<summary>Optional: use an SSH key for Windows login</summary>

Use this to log in with a key instead of the server account password. Choose
the administrator or standard-user file below; Windows OpenSSH checks its
permissions. `icacls` sets those file permissions.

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

For the helpers to select the custom key, add this entry to the control-plane
account's `~/.ssh/config`:

```sshconfig
Host 192.168.50.22
    User WINDOWS_USER
    IdentityFile ~/.ssh/measurement_plane_ed25519
```

[Microsoft SSH key reference](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_keymanagement).

</details>

**Required only for physical USB instruments — USB forwarding.** A Swabian tagger
must be visible inside Ubuntu/WSL before its agent starts. In Administrator PowerShell:

```powershell
winget install --interactive --exact dorssel.usbipd-win
usbipd list
usbipd bind --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
usbipd attach --wsl --busid REPLACE_WITH_THE_TIMETAGGER_BUSID
```

Install usbipd once if absent; `list` finds the device, `bind` shares it once,
and `attach` connects it to WSL. Reattach after unplugging/restarting. Native
Windows software cannot use the device while attached. Waveplate controllers
also need their Linux `/dev/...` devices exposed.
[USB forwarding reference](https://learn.microsoft.com/en-us/windows/wsl/connect-usb).

<details>
<summary>Optional: verify USB visibility</summary>

Inside Ubuntu/WSL, `lsusb` confirms that the instrument is visible:

```bash
sudo apt-get install -y usbutils
lsusb
```

</details>

### 5.2 Install the remote supervisor

**Required once per new server.** The supervisor receives GUI management requests
and controls Docker. Its generated certificate identifies the server to the
control plane; this is separate from an optional SSH login key.

**On the control-plane host**, work in `measurement-plane-deployment` using the
same `secrets/supervisor-pki` that started the core. Keep CA/client private keys
there. The sibling repository supplies the installer; clone it once if absent:

```bash
git clone --branch v0.2.0 --depth 1 https://github.com/measurement-plane/resource-supervisor.git ../resource-supervisor
```

#### Install on Linux

**On the control-plane host:**

```bash
./scripts/setup/bootstrap-supervisor-node.sh alice 192.168.50.21 ADMIN_USER@192.168.50.21 9443 22
```

The helper creates a node identity, copies its bundle over SSH, and installs the
service with `sudo`. Here `alice` is the node name, `192.168.50.21` is the GUI-facing
address, `9443` is the supervisor port, and `22` is the SSH port.

#### Install on Windows / Ubuntu-WSL

**On the control-plane host**, generate a certificate for the Windows LAN IP and
copy the node bundle through Windows SSH:

```bash
./scripts/setup/create-supervisor-node-bundle.sh bob 192.168.50.22 9443
scp dist/resource-supervisor-bob.tar.gz WINDOWS_USER@192.168.50.22:resource-supervisor-bob.tar.gz
```

The bundle contains the service and this node's certificate/key. **Inside
Ubuntu/WSL on that Windows server**, extract it and install the service; adjust
the Windows profile path:

```bash
mkdir -p /tmp/measurement-plane-supervisor-install
cd /tmp/measurement-plane-supervisor-install
tar -xzf /mnt/c/Users/WINDOWS_USER/resource-supervisor-bob.tar.gz
sudo ./install.sh
```

**Recommended cleanup:** after verification, remove the transferred archive and
extracted files containing the node private key.

**Only for WSL NAT — port forwarding.** This makes the WSL supervisor reachable
at the Windows LAN IP and allows the control-plane IP through the firewall.
In Administrator PowerShell:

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

**Recommended after installation or troubleshooting.** `status` shows whether
the supervisor is running; `journalctl` shows its recent logs.

**On Linux or inside Ubuntu/WSL:**

```bash
sudo systemctl status measurement-plane-resource-supervisor --no-pager
sudo journalctl -u measurement-plane-resource-supervisor -n 30 --no-pager
```

For installation without SSH, see [resource-server onboarding](RESOURCE_SUPERVISOR_ONBOARDING.md#option-b-bootstrap-without-control-plane-ssh).

### 5.3 Connect the server in the GUI

**Required once:** save the server in this control plane. **Check now** tests
its existing supervisor/certificate/Docker connection; it does not install software.

1. Open the dev GUI and log in.
2. Open **Infrastructure → Remote nodes**.
3. Enter a name, the certified server IP (`192.168.50.21` for Linux or
   `192.168.50.22` for Windows), and port `9443`.
4. Click **Add remote node**, then **Check now**.
5. Wait for **connected**. If unreachable, check the displayed error, routing,
   firewall, certificate address, and supervisor service.

The server remains listed when offline. SSH is used for installation;
normal GUI control uses the supervisor connection authenticated by certificates.

### 5.4 Deploy resource agents from the GUI

**Required for each new agent.** This creates the container on the selected
hardware server. Existing agents do not need redeploying after a GUI restart.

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

### 5.5 Later connections

1. Keep the hardware server, Docker, and installed supervisor running.
2. Open **Infrastructure**, select the saved server, and use **Check now** if needed.
3. Use the existing agent's **Start** button if it is stopped; running agents need no action.

Do not repeat server preparation, bootstrap, or **Add remote node** for ordinary
reconnections. After a Windows reboot, start Ubuntu/WSL and restore USB attachment
or port forwarding if needed. This does not require a new enrollment.
If a server is rebuilt or its address/certificate changes, update the affected
installation or identity; see [onboarding maintenance](RESOURCE_SUPERVISOR_ONBOARDING.md).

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
| SSH fails | IP, port 22, ssh/sshd service, account, key permissions, firewall |
| Docker unavailable | Engine running, context, account permissions |
| Agent missing | Broker IP, port 4222, connection logs |
| Remote management unavailable | Supervisor service, certificate address, port 9443 |
| USB unavailable | Attachment, device visibility, competing application |
| PPS/peak failure | Clocks, PPS wiring/labels, data gaps, overflow logs |
