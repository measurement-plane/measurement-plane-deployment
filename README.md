# Measurement Plane deployment

**V2 / latest:** `./scripts/deploy-core.sh` · Dev: `./scripts/deploy-core.sh --dev`.

**Start-to-finish physical installation guide:** [Real deployment, including Linux/Windows server preparation and SSH setup](docs/REAL_DEPLOYMENT.md).

There are two normal deployment commands. Both run published images, work from
any directory, start in the background, and accept `up`, `down`, `logs`, or `status`.
Images are public; no registry login is needed. Install Docker with Compose v2
and OpenSSL; Internet access is needed to pull images.

## Real deployment

For a new installation, follow the [complete real-deployment guide](docs/REAL_DEPLOYMENT.md)
first. It covers the control plane, Linux/Windows server preparation, GUI
enrollment, and agent deployment. Terminal installation comes afterward.

Run these commands from this repository on the control-plane machine. On the
first installation, copy the configuration and edit it for your lab:

```bash
cp env/core.env.example .env
# Edit .env, then start:
./scripts/deploy-core.sh
```

Open **http://localhost:8050**, or `http://CONTROL_PLANE_IP:8050` from another machine.
To update an existing deployment, `git pull`
and run the same deployment command again: it pulls images before applying the stack.

```bash
./scripts/deploy-core.sh status
./scripts/deploy-core.sh logs
./scripts/deploy-core.sh down
```

`down` preserves the topology volume. Closing the terminal or leaving log viewing
with Ctrl+C keeps the deployed services running. The scripts never overwrite
`.env`, remove unrelated containers, or prune Docker networks.

The core includes NATS, GUI, measurement API, topology service, experiment
orchestrator, coincidences analyzer, polarization analyzer, TWTT capability,
entanglement distribution, and APC service. **The polarization analyzer is
already included.** For physical time taggers and polarization controllers,
follow [Bring up the infrastructure from the GUI](docs/REAL_DEPLOYMENT.md#5-bring-up-the-infrastructure-from-the-gui):
enable SSH on each server, enter its IP in Infrastructure, click Connect, then
deploy its agents. Enter the administrator account password when asked; installation
and pairing happen automatically. Preparation and enrollment are
one-time steps per new server; later reuse its saved Infrastructure entry.

Keep `BROKER_URL=nats://nats:4222` for the included broker. Resource agents outside
this Compose network must connect to `nats://CONTROL_PLANE_IP:4222`. For remote
browser use, set `ORCHESTRATOR_PUBLIC_URL=http://CONTROL_PLANE_IP:18080` in `.env`.
API credentials in the template apply to the web GUI.

## Virtual deployment on a Mac or Linux machine

Start Docker Desktop on a Mac, then run:

```bash
./scripts/deploy-virtual.sh
```

Open **http://localhost:8050**. The stack includes two virtual time taggers and
two virtual polarization controllers. Their endpoints are
`/timetagger/alice`, `/timetagger/bob`, `/polarizer/alice`, and `/polarizer/bob`.
APC also uses its virtual driver. Measurements use the normal agents and NATS
messaging; only the hardware drivers are simulated. No Lima VMs or sibling
source repositories are needed.

In the GUI, **Infrastructure → Local virtual agents** manages these
four containers: status, start, stop, restart, remove, and live logs. A local
resource supervisor is included automatically. It uses mTLS, exposes no host
port, and controls only containers labeled for this Compose project. Its Docker
socket mount is confined to that supervisor; the GUI and topology service do
not receive the socket. Rerunning deployment recreates any of the four default
containers that you previously removed.

```bash
./scripts/deploy-virtual.sh status
./scripts/deploy-virtual.sh logs
./scripts/deploy-virtual.sh down
```

Defaults come from `env/virtual.env.example`. To customize them, copy that file
to `env/virtual.env` and edit it. The virtual launcher always uses its internal
NATS broker and virtual APC driver, even if the shell has real-hardware settings.
It does not read the real deployment's `.env` by default.

Real and virtual deployments have separate Compose projects and topology volumes.
They use the same host ports by default, so normally run one at a time. To run
both simultaneously, change **all four** ports in `env/virtual.env`, for example:

```ini
GUI_HOST_PORT=8051
NATS_HOST_PORT=4223
NATS_WS_HOST_PORT=8081
ORCHESTRATOR_HOST_PORT=18081
```

Then open the virtual GUI at `http://localhost:8051`. Port 8051 must also be free.

## Replay captured real time tags in the virtual deployment

The virtual taggers can replay an original local NPZ capture with `a_<WR>` and
`b_<WR>` arrays, using the normal detection-agent PPS processing, compression,
and streaming path. Add the following to `env/virtual.env`:

```ini
VIRTUAL_DETECTION_IMAGE=ghcr.io/measurement-plane/detection-agent:dev
VIRTUAL_REPLAY_ENABLED=1
VIRTUAL_DATA_DIR=/absolute/path/to/recordings
VIRTUAL_DATASET_FILE=/virtual-data/capture-10s.npz
VIRTUAL_ALICE_CHANNELS=1|8
VIRTUAL_BOB_CHANNELS=3|8
VIRTUAL_REPLAY_JQI_LABEL_OFFSET_S=-1
COINCIDENCES_ANALYZER_TAG=dev
```

Then run `./scripts/deploy-virtual.sh`. The capture directory is mounted read-only
and its data are not published in the image or Git. Original photon timestamps
repeat at their recorded event density with no additional jitter, drift, or
background. The ten-second source loops continuously with fresh PPS/Unix labels.
Small readout batches allow subsecond detector frames.

The December 4 capture has an old label mismatch: Alice replays `a55[N]` and Bob
replays `jqi[N-1]` into the same new WR interval. The arrays themselves are unchanged;
set the offset to `0` for recordings whose saved labels are aligned.

Select `/timetagger/alice`, channel **1**, and
`/timetagger/bob`, channel **3**, with `initial_delay_ps=-304870324`, `range_ns=5`,
`time_bin_ns=0.2`, `coincidence_window_ns=1`, and `integration_time_s=0.2`.
The real capture produces about 1.4 million and 17 thousand singles/s.

Set `VIRTUAL_REPLAY_ENABLED=0` to use generated virtual data again. The default
template retains generated data so a fresh clone needs no private recording.

## Select the analyzer tag

Select the analyzer image independently of the GUI. After pulling this deployment
repository, run:

```bash
COINCIDENCES_ANALYZER_TAG=dev ./scripts/deploy-core.sh
```

For a permanent selection, put `COINCIDENCES_ANALYZER_TAG=dev` in the deployment
`.env` file and run `./scripts/deploy-core.sh`. The GUI remains `gui:latest`.
For simulated hardware, use the same variable with
`./scripts/deploy-virtual.sh`, or put it in `env/virtual.env`.

Return to the stable analyzer with:

```bash
COINCIDENCES_ANALYZER_TAG=latest ./scripts/deploy-core.sh
```

An immutable version tag can replace `dev` for repeatable tests. The optimized
analyzer reports `histogram_processing_ms`, `fit_and_metrics_processing_ms`,
`analysis_processing_ms`, and `input_queue_depth_messages`. Check these together
with `input_dropped_messages`, `data_gap_count`, and acquisition timestamps in
the saved results to distinguish computation time, backlog, and missing data.

## Development GUI

Add `--dev` to either deployment command and its later actions:

```bash
./scripts/deploy-core.sh --dev
# Or, with simulated hardware:
./scripts/deploy-virtual.sh --dev
./scripts/deploy-virtual.sh --dev logs
./scripts/deploy-virtual.sh --dev down
```

This switches the images that have a development channel: GUI, measurement API,
topology service, coincidence analyzer, polarization analyzer, and entanglement distribution. Other
services share their `latest` release between both channels. The Compose dev
file only selects development image tags. Runtime settings, persistence,
and automatic server pairing come from the shared base.

The GUI has a login (`admin` / `admin` in the virtual template),
Topology, and Infrastructure. Set credentials in `.env` for a real deployment.
The resource count means **advertising on NATS**, which is separate from server
management. Infrastructure also lists discovered agents whose server is not
enrolled, and explains how to enroll it. Registered servers and their last known
agent inventory survive GUI/topology-service recreation in the topology volume.
An offline server remains visible as unreachable, with stale agent states
marked; controls return when its supervisor reconnects.
`CORE_CHANNEL=dev ./scripts/deploy-core.sh` remains supported for existing usage.
Selecting `--dev` uses development images in the selected stack.
`COINCIDENCES_ANALYZER_TAG` overrides the analyzer tag in either channel.

Measurement parameters use forms generated from each capability's schema:
numeric inputs with units and bounds, option menus, and nested groups/lists.
Invalid values are rejected before starting. Execution-mode choices come from
the capability's supported modes. Coincidence analysis uses detector
nodes selected from the saved topology and integrates peak search in Automatic
mode.

## Optional hardware-agent installers

For terminal installation, follow [Deploy agents from inside a server](docs/REAL_DEPLOYMENT.md#6-deploy-agents-from-inside-a-server).
Server preparation: [Linux](docs/REAL_DEPLOYMENT.md#linux-server) ·
[Windows](docs/REAL_DEPLOYMENT.md#windows-server).

Run these **on the machine connected to the hardware**. Copy templates only on
first installation; keep existing env files on updates. Set the endpoint, NATS
address, and device settings, then run its installer:

```bash
cp env/agents/detection-agent.env.example env/detection-agent.env
# Edit env/detection-agent.env, including BROKER_URL and TT_SERIAL.
./scripts/agents/deploy-detection-agent.sh
./scripts/agents/deploy-detection-agent.sh logs
```

| Installer in `scripts/agents/` | Configuration in `env/` | Purpose |
| --- | --- | --- |
| `deploy-detection-agent.sh` | `detection-agent.env` | Physical time tagger; retains Windows usbipd support |
| `deploy-polarization-controller.sh` | `polarization-controller.env` | Waveplate controller beside the hardware |
| `deploy-snspd-agent.sh` | `snspd-agent.env` | Optional SNSPD controller; real hardware requires unit-specific bias limits |
| `deploy-wss-controller.sh` | `wss-controller.env` | Optional wavelength-selective switch |

All four support `up` (default), `down`, `logs`, and `status`. They start detached,
pull the image before replacing their named container, and use `unless-stopped`
restart behavior. Use `ENV_FILE=/path/to/alice.env` for multiple devices or an
existing custom configuration. Existing `env/*.env` paths are unchanged.

Agent config files use literal `KEY=value` lines, optionally quoting the whole
value. Channels such as `1|2|8` need no shell escaping. `DOCKER_EXTRA_ARGS` accepts
space-separated Docker flags with quoted paths; it does not execute shell code.
On Docker Desktop, `host.docker.internal` reaches services on the host. On a
remote resource server, use the actual control-plane IP instead.

For GUI management, follow [infrastructure setup](docs/REAL_DEPLOYMENT.md#5-bring-up-the-infrastructure-from-the-gui)
first. The one-time tools are in `scripts/setup/`; [resource-server onboarding](docs/RESOURCE_SUPERVISOR_ONBOARDING.md)
provides additional installation details.
The separate [Lima lab](../vm-lab/README.md) remains available for testing remote hosts.

## Compose files and configuration

| File | Utility |
| --- | --- |
| `docker-compose.yml` | Shared core with `:latest` images |
| `docker-compose.dev.yml` | Only `:dev` image overrides; combined with the base |
| `docker-compose.virtual.yml` | Adds simulated resource agents and virtual APC; combined with the base, optionally with dev |

The scripts select these files explicitly. There is no need to choose a Compose
file yourself, and an old `docker-compose.override.yml` is not loaded implicitly.
Published images support both `linux/amd64` and `linux/arm64`, so the virtual lab
runs natively on Apple Silicon. The physical Swabian and Kinesis vendor drivers
are available only in the Intel/AMD resource-agent images; their ARM images use
the virtual drivers.
For direct inspection, without starting anything:

```bash
docker compose --env-file env/core.env.example -f docker-compose.yml config
```

`ENV_FILE` overrides a launcher's configuration path. `COMPOSE_PROJECT_NAME`
overrides its project name. `GUI_HOST_PORT`, `NATS_HOST_PORT`, `NATS_WS_HOST_PORT`,
and `ORCHESTRATOR_HOST_PORT` control published ports. Entanglement defaults use
`COINCIDENCES_INTEGRATION_TIME_S` (seconds per histogram),
and `ENTANGLEMENT_REPETITIONS`. Peak following automatically averages roughly
five minutes of valid positions, with at least three measurements; there is no
tracking-sensitivity environment setting. Older `ENTANGLEMENT_INTEGRATION_MS`
continues to work when `COINCIDENCES_INTEGRATION_TIME_S` is absent.

The normal core keeps the existing `measurement-plane-deployment_topology-data`
volume. If you previously used the removed source-build local Compose stack,
its topology is in `measurement-plane-deployment_local-topology-data`. To reuse
that volume, set this in your selected env file **before starting**:

```ini
TOPOLOGY_DATA_VOLUME=measurement-plane-deployment_local-topology-data
```

Do not share a topology volume between two running stacks. Certificates remain
under ignored `secrets/supervisor-pki/`; keep those files with your deployment.

The duplicate source-build local Compose pair and its custom Dockerfiles were
removed. Old start/stop aliases, laptop launchers, and whole-lab SSH launchers were
also removed. Use the two main commands and their actions instead; optional
single-agent installers and one-time supervisor setup are in their own folders.
Application source builds belong to their application repositories.

## Verification

```bash
python3 -m unittest discover -s tests -v
```

Tests render all four stack/channel combinations with Docker Compose and exercise
launcher actions using a fake Docker command. They do not stop or redeploy your
running containers, connect to hardware, or push images.

To verify anonymous image access and both architectures (requires Internet access):

```bash
VERIFY_IMAGE_PLATFORMS=1 python3 -m unittest discover -s tests -v
```

The [release manifest](releases/2026.12.16-polarization.json) records image digests and source revisions.

## Unified coincidence analysis

The stable V2 release includes Automatic / Manual coincidence acquisition:

```bash
git pull
./scripts/deploy-virtual.sh
# Or: ./scripts/deploy-core.sh
```

The analyzer advertises one coincidence capability. Automatic
searches within a maximum fiber-path difference, chooses histogram settings,
and reacquires lost peaks. Turn Automatic off for manual controls; the optional
Follow peak switch then recenters and reacquires within the same fiber bound
while preserving every manual histogram and timing setting. The first sigma
guess is 1 ns. Short field descriptions and remembered defaults come from the
capability. A `coincidence-parameters` volume preserves per-detector settings
across container recreation. Keep this volume to retain them.

Running measurements in the GUI have **Reconfigure → Apply settings**.
Updates keep the same tab, history, and temporary results file. The shared client
performs a confirmed acquisition handover, which can leave a brief acquisition
gap and resets an unfinished integration/repetition group. Stop remains available
during updates. Use **Download data so far** to download the complete saved JSONL
prefix repeatedly during collection; downloading does not erase it. After Stop,
the same button returns the complete saved experiment. The measurement-results
volume preserves stored runs and reports across API container updates. Explicitly
restarting or removing a measurement clears its previous saved run; download it first.

## Release versions

V2 is `latest` and `v2`. The previous stable Dash stack is preserved as `v1`;
its exact image digests are recorded alongside V2 in [the release manifest](releases/2026.12.16-polarization.json).
Development continues on the `dev` branch and `:dev` images. Both deployment modes
persist saved measurements and reports across container updates. `down` keeps these volumes.

Polarization analysis and calibration use Automatic coincidence acquisition by default,
with `sigma_guess_ns=1` and a configurable maximum fiber-length difference. Manual
settings remain available. Search progress does not count as a completed polarization measurement;
a missing peak is reported as invalid rather than as a zero rate.

## Polarization controller input

Polarization measurements use `theta_deg` and `phase_deg` (default 0), in degrees.
For example, R is `{"theta_deg":45,"phase_deg":-90}` and D is
`{"theta_deg":45,"phase_deg":0}`. The driver converts these into waveplate
settings using the OZ QWP → HWP convention. Analysis/calibration requests put
these values beside `polarizer_endpoint` in each `polarizer_1` / `polarizer_2` block.

Update polarization-controller, polarization-analyzer and entanglement-distribution
images together. Old `action`, motor-angle and projection-name inputs are no longer
accepted by the controller/analyzer measurement schemas. Saved configurations
must use theta/phase. OZ Optics serial support is reserved for a later implementation;
physical Thorlabs controllers use `kinesis`, and virtual deployments use `virtual`.
