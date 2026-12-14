"""Validate real Compose configs and exercise scripts without touching live containers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASH = '/bin/bash'


def clean_env():
    # Keep Docker's client configuration, without importing deployment settings.
    return {key: value for key, value in os.environ.items()
            if key in ('PATH', 'HOME', 'TMPDIR', 'DOCKER_CONFIG')}


def render(mode='core', dev=False, settings='', project=None):
    with tempfile.TemporaryDirectory() as directory:
        env_file = Path(directory) / 'test.env'
        template = 'virtual' if mode == 'virtual' else 'core'
        env_file.write_text((ROOT / f'env/{template}.env.example').read_text() + '\n' + settings)
        command = ['docker', 'compose', '--project-directory', str(ROOT), '--project-name',
                   project or f'test-{mode}', '--env-file', str(env_file), '-f', str(ROOT / 'docker-compose.yml')]
        if dev:
            command += ['-f', str(ROOT / 'docker-compose.dev.yml')]
        if mode == 'virtual':
            command += ['-f', str(ROOT / 'docker-compose.virtual.yml')]
        result = subprocess.run(command + ['config', '--format', 'json'], env=clean_env(),
                                capture_output=True, text=True, check=True)
        return json.loads(result.stdout)


class ComposeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = {(mode, dev): render(mode, dev) for mode in ('core', 'virtual') for dev in (False, True)}

    def test_default_gui_is_legacy_latest(self):
        for mode in ('core', 'virtual'):
            self.assertEqual(self.configs[mode, False]['services']['measurement-plane-gui']['image'],
                             'ghcr.io/measurement-plane/gui:latest')

    def test_dev_images_and_automatic_pairing_configuration(self):
        expected = {'measurement-plane-gui', 'measurement-api', 'topology-service',
                    'coincidences-analyzer', 'polarization-analyzer', 'entanglement-distribution'}
        for mode in ('core', 'virtual'):
            base = json.loads(json.dumps(self.configs[mode, False]))
            dev = json.loads(json.dumps(self.configs[mode, True]))
            changed = set()
            for name, service in base['services'].items():
                other = dev['services'][name]
                if service['image'] != other['image']:
                    changed.add(name)
                    self.assertTrue(service['image'].endswith(':latest'))
                    self.assertEqual(other['image'], service['image'].removesuffix(':latest') + ':dev')
                    other['image'] = service['image']
            self.assertEqual(changed, expected)
            dev_volumes = dev['services']['topology-service']['volumes']
            signer = next(mount for mount in dev_volumes if mount['target'] == '/run/secrets/supervisor-ca.key')
            self.assertTrue(signer['read_only'])
            dev_volumes.remove(signer)
            # Development result files and PDF reports survive API updates.
            api = dev['services']['measurement-api']
            self.assertEqual(api['environment'].pop('RESULT_STORAGE_DIR'), '/data')
            self.assertEqual(api['environment'].pop('REPORT_TIMEZONE'), 'America/New_York')
            result_mount = api.pop('volumes')
            self.assertEqual(result_mount[0]['target'], '/data')
            self.assertEqual(result_mount[0]['type'], 'volume')
            self.assertEqual(result_mount[0]['source'], 'measurement-results')
            self.assertIn('measurement-results', dev['volumes'])
            dev['volumes'].pop('measurement-results')
            for name, service in dev['services'].items():
                self.assertFalse(any(mount.get('target') == '/run/secrets/supervisor-ca.key'
                                     for mount in service.get('volumes', [])))
            self.assertEqual(base, dev)

    def test_analyzer_dev_tag_keeps_legacy_gui_and_other_services(self):
        for mode in ('core', 'virtual'):
            base = render(mode=mode)
            selected = render(mode=mode, settings='COINCIDENCES_ANALYZER_TAG=dev\n')
            self.assertEqual(selected['services']['measurement-plane-gui']['image'],
                             'ghcr.io/measurement-plane/gui:latest')
            self.assertEqual(selected['services']['coincidences-analyzer']['image'],
                             'ghcr.io/measurement-plane/coincidences-analyzer:dev')
            selected['services']['coincidences-analyzer']['image'] = base['services']['coincidences-analyzer']['image']
            self.assertEqual(selected, base)

    def test_analyzer_tag_override_supports_pinning_in_either_channel(self):
        for dev in (False, True):
            for tag in ('latest', 'perf-immutable-tag'):
                config = render(dev=dev, settings=f'COINCIDENCES_ANALYZER_TAG={tag}\n')
                self.assertEqual(config['services']['coincidences-analyzer']['image'],
                                 f'ghcr.io/measurement-plane/coincidences-analyzer:{tag}')

    def test_virtual_resources_have_no_hardware_access(self):
        services = self.configs['virtual', False]['services']
        self.assertEqual(len(services), len(self.configs['core', False]['services']) + 5)
        for side in ('alice', 'bob'):
            detector = services[f'detection-{side}']
            polarizer = services[f'polarization-{side}']
            self.assertEqual(detector['environment']['TT_TYPE'], 'virtual')
            self.assertEqual(detector['environment']['ENDPOINT'], f'/timetagger/{side}')
            self.assertEqual(polarizer['environment']['DRIVER_TYPE'], 'virtual')
            self.assertEqual(polarizer['environment']['ENDPOINT'], f'/polarizer/{side}')
            for service in (detector, polarizer):
                self.assertNotIn('devices', service)
                self.assertFalse(service.get('privileged', False))
                self.assertEqual(service['environment']['BROKER_URL'], 'nats://nats:4222')
        self.assertEqual(services['apc-service']['environment']['APC_DRIVER_TYPE'], 'virtual')
        self.assertEqual(services['detection-alice']['environment']['VIRTUAL_SEED'],
                         services['detection-bob']['environment']['VIRTUAL_SEED'])

    def test_virtual_management_is_scoped_and_has_no_public_listener(self):
        config = render(mode='virtual', project='isolated-test')
        services = config['services']
        supervisor = services['virtual-supervisor']
        self.assertFalse(supervisor.get('ports'))
        self.assertEqual(supervisor['environment']['SUPERVISOR_SCOPE'], 'isolated-test')
        self.assertEqual(supervisor['environment']['SUPERVISOR_NETWORK'], 'isolated-test_default')
        self.assertEqual(services['topology-service']['environment']['LOCAL_SUPERVISOR_ADDRESS'], 'virtual-supervisor')
        for name in ('detection-alice', 'detection-bob', 'polarization-alice', 'polarization-bob'):
            self.assertEqual(services[name]['labels']['measurement-plane.resource-supervisor'], 'true')
            self.assertEqual(services[name]['labels']['measurement-plane.scope'], 'isolated-test')
        for mount in supervisor['volumes']:
            self.assertNotIn('ca.key', mount['target'])
            self.assertNotIn('topology-client.key', mount['target'])

    def test_recorded_replay_uses_readonly_data_and_selected_channels(self):
        services = render(mode='virtual', settings='VIRTUAL_REPLAY_ENABLED=1\nVIRTUAL_DATA_DIR=/tmp/recordings\n'
                          'VIRTUAL_DATASET_FILE=/virtual-data/capture-10s.npz\nVIRTUAL_ALICE_CHANNELS=1|8\n'
                          'VIRTUAL_BOB_CHANNELS=3|8\nVIRTUAL_DETECTION_IMAGE=ghcr.io/measurement-plane/detection-agent:dev\n')['services']
        for side, source, channels in (('alice','a55','1|8'),('bob','jqi','3|8')):
            tagger=services['detection-'+side]
            self.assertTrue(tagger['image'].endswith(':dev'))
            self.assertEqual(tagger['environment']['VIRTUAL_REPLAY_ENABLED'],'1')
            self.assertEqual(tagger['environment']['VIRTUAL_REPLAY_SOURCE'],source)
            self.assertEqual(tagger['environment']['TT_CHANNELS'],channels)
            mount=next(value for value in tagger['volumes'] if value['target']=='/virtual-data')
            self.assertEqual(mount['source'],'/tmp/recordings')
            self.assertTrue(mount['read_only'])

    def test_no_source_builds_or_fixed_container_names(self):
        for config in self.configs.values():
            for service in config['services'].values():
                self.assertNotIn('build', service)
                self.assertNotIn('container_name', service)

    @unittest.skipUnless(os.getenv('VERIFY_IMAGE_PLATFORMS') == '1',
                         'Set VERIFY_IMAGE_PLATFORMS=1 to verify anonymous image access and platforms')
    def test_published_images_are_public_and_support_intel_and_apple_silicon(self):
        images = sorted({service['image'] for config in self.configs.values()
                         for service in config['services'].values()})
        # A fresh client configuration prevents saved registry credentials from hiding private images.
        with tempfile.TemporaryDirectory(prefix='anonymous-registry-') as docker_config:
            for image in images:
                with self.subTest(image=image):
                    result = subprocess.run(['docker', '--config', docker_config, 'manifest', 'inspect', image],
                                            env=clean_env(), text=True, capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    manifest = json.loads(result.stdout)
                    platforms = {(entry.get('platform', {}).get('os'), entry.get('platform', {}).get('architecture'))
                                 for entry in manifest.get('manifests', [])}
                    self.assertTrue({('linux', 'amd64'), ('linux', 'arm64')} <= platforms,
                                    f'{image} is missing a required platform: {sorted(platforms)}')

    def test_analyzer_endpoints_match_callers(self):
        for settings in ('', 'COINCIDENCES_ENDPOINT=/custom/coi\nPOLARIZATION_ANALYZER_ENDPOINT=/custom/pol\n'):
            services = render(settings=settings)['services']
            caller = services['entanglement-distribution']['environment']
            self.assertEqual(caller['COINCIDENCES_ENDPOINT'], services['coincidences-analyzer']['environment']['ENDPOINT'])
            self.assertEqual(caller['POLARIZATION_ANALYZER_ENDPOINT'], services['polarization-analyzer']['environment']['ENDPOINT'])

    def test_timing_settings_and_old_ms_fallback(self):
        env = render(settings='COINCIDENCES_INTEGRATION_TIME_S=900\nENTANGLEMENT_REPETITIONS=4\nENTANGLEMENT_PEAK_TRACKING_HISTORY_COUNT=25\n')['services']['entanglement-distribution']['environment']
        self.assertEqual(env['COINCIDENCES_INTEGRATION_TIME_S'], '900')
        self.assertEqual(env['COINCIDENCES_REPETITIONS'], '4')
        self.assertNotIn('COINCIDENCES_PEAK_TRACKING_HISTORY_COUNT', env)
        result = subprocess.run(['docker', 'compose', '--env-file', '/dev/null', '-f', str(ROOT / 'docker-compose.yml'),
                                 'config', '--format', 'json'], env=clean_env(), capture_output=True, text=True, check=True)
        old = json.loads(result.stdout)['services']['entanglement-distribution']['environment']
        self.assertIsNone(old['COINCIDENCES_INTEGRATION_TIME_S'])
        self.assertEqual(old['COINCIDENCES_INTEGRATION_MS'], '100')

    def test_projects_preserve_and_isolate_topology_volumes(self):
        for project in ('measurement-plane-deployment', 'measurement-plane-virtual'):
            config = render(project=project)
            self.assertEqual(config['volumes']['topology-data']['name'], f'{project}_topology-data')
        config = render(settings='TOPOLOGY_DATA_VOLUME=measurement-plane-deployment_local-topology-data\n')
        self.assertEqual(config['volumes']['topology-data']['name'], 'measurement-plane-deployment_local-topology-data')

    def test_coincidence_parameter_memory_is_persistent_and_project_isolated(self):
        for project in ('measurement-plane-deployment', 'measurement-plane-virtual'):
            config = render(project=project)
            self.assertEqual(config['volumes']['coincidence-parameters']['name'], f'{project}_coincidence-parameters')
            mounts = config['services']['coincidences-analyzer']['volumes']
            self.assertTrue(any(m['source']=='coincidence-parameters' and m['target']=='/data/coincidences' for m in mounts))

    def test_host_ports_are_configurable(self):
        settings = 'GUI_HOST_PORT=8051\nNATS_HOST_PORT=4223\nNATS_WS_HOST_PORT=8081\nORCHESTRATOR_HOST_PORT=18081\n'
        for mode in ('core', 'virtual'):
            with self.subTest(mode=mode):
                services = render(mode=mode, settings=settings)['services']
                self.assertEqual(services['measurement-plane-gui']['ports'][0]['published'], '8051')
                self.assertEqual({p['published'] for p in services['nats']['ports']}, {'4223', '8081'})
                self.assertEqual(services['experiment-orchestrator']['ports'][0]['published'], '18081')
                self.assertEqual(services['measurement-plane-gui']['environment']['ORCHESTRATOR_PUBLIC_URL'],
                                 'http://localhost:18081')
                services = render(mode=mode, settings=settings + 'ORCHESTRATOR_PUBLIC_URL=http://10.11.200.10:18081\n')['services']
                self.assertEqual(services['measurement-plane-gui']['environment']['ORCHESTRATOR_PUBLIC_URL'],
                                 'http://10.11.200.10:18081')


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='deployment test ')
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.repo = self.folder / 'repo with spaces'
        self.repo.mkdir()
        shutil.copytree(ROOT / 'scripts', self.repo / 'scripts')
        (self.repo / 'env').mkdir()
        for name in ('core.env.example', 'virtual.env.example'):
            shutil.copyfile(ROOT / 'env' / name, self.repo / 'env' / name)
        self.config = self.repo / '.env'
        self.config.write_text('BROKER_URL=nats://nats:4222\n')
        self.log = self.folder / 'commands.jsonl'
        self.bin = self.folder / 'bin'
        self.bin.mkdir()
        docker = self.bin / 'docker'
        docker.write_text('''#!/usr/bin/env python3
import json,os,sys
with open(os.environ['DEPLOY_TEST_LOG'], 'a') as log:
    log.write(json.dumps({'args':sys.argv[1:], 'broker':os.getenv('BROKER_URL'), 'apc':os.getenv('APC_DRIVER_TYPE')})+'\\n')
if os.getenv('DEPLOY_TEST_FAIL') and os.environ['DEPLOY_TEST_FAIL'] in sys.argv[1:]: sys.exit(1)
''')
        docker.chmod(0o755)
        # Up must initialize PKI, but tests must not create or rotate real identities.
        (self.repo / 'scripts/setup/init-supervisor-pki.sh').write_text('#!/bin/bash\nprintf \'{"args":["pki"]}\\n\' >> "$DEPLOY_TEST_LOG"\n')
        self.env = clean_env()
        self.env.update(PATH=str(self.bin) + os.pathsep + self.env['PATH'], DEPLOY_TEST_LOG=str(self.log))

    def run_script(self, name, *args, **settings):
        env = dict(self.env, **settings)
        result = subprocess.run([BASH, str(self.repo / 'scripts' / name), *args], env=env,
                                cwd=self.folder, text=True, capture_output=True)
        commands = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, commands

    def test_core_up_pulls_then_initializes_pki_and_starts_detached(self):
        before = self.config.read_bytes()
        result, calls = self.run_script('deploy-core.sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[0]['args'][-2:], ['config', '--quiet'])
        self.assertEqual(calls[1]['args'][-1], 'pull')
        self.assertEqual(calls[2]['args'], ['pki'])
        self.assertEqual(calls[3]['args'][-3:], ['up', '-d', '--remove-orphans'])
        self.assertEqual(calls[0]['args'].count('-f'), 1)
        self.assertIn('measurement-plane-deployment', calls[0]['args'])
        self.assertEqual(self.config.read_bytes(), before)

    def test_dev_flag_and_previous_environment_selection(self):
        for selection, settings in ((('--dev',), {}), ((), {'CORE_CHANNEL': 'dev'})):
            with self.subTest(selection=selection):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_script('deploy-core.sh', *selection, 'status', **settings)
                self.assertEqual(result.returncode, 0, result.stderr)
                files = [calls[0]['args'][i+1] for i, arg in enumerate(calls[0]['args']) if arg == '-f']
                self.assertEqual([Path(p).name for p in files], ['docker-compose.yml', 'docker-compose.dev.yml'])

    def test_virtual_overrides_physical_shell_settings_and_ignores_real_env(self):
        result, calls = self.run_script('deploy-virtual.sh', '--dev', 'status', BROKER_URL='nats://production:4222', APC_DRIVER_TYPE='qunnect')
        self.assertEqual(result.returncode, 0, result.stderr)
        args = calls[0]['args']
        self.assertIn('measurement-plane-virtual', args)
        self.assertEqual(args.count('-f'), 3)
        self.assertEqual(Path(args[args.index('--env-file')+1]).name, 'virtual.env.example')
        self.assertEqual(calls[0]['broker'], 'nats://nats:4222')
        self.assertEqual(calls[0]['apc'], 'virtual')

    def test_down_logs_status_never_pull_initialize_or_remove_volumes(self):
        for name in ('deploy-core.sh', 'deploy-virtual.sh'):
            for action, expected in (('down', ['down', '--remove-orphans']), ('logs', ['logs', '--tail', '100', '--follow']), ('status', ['ps', '--all'])):
                with self.subTest(name=name, action=action):
                    self.log.unlink(missing_ok=True)
                    result, calls = self.run_script(name, action)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(calls[-1]['args'][-len(expected):], expected)
                    self.assertNotIn('-v', calls[-1]['args'])

    def test_invalid_options_and_missing_config_fail_before_docker(self):
        for args, settings in ((('oops',), {}), (('up', 'down'), {}), ((), {'CORE_CHANNEL': 'oops'}), ((), {'ENV_FILE': str(self.folder / 'missing.env')})):
            with self.subTest(args=args, settings=settings):
                result, calls = self.run_script('deploy-core.sh', *args, **settings)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(calls, [])

    def test_pull_failure_leaves_running_stack_untouched(self):
        result, calls = self.run_script('deploy-core.sh', DEPLOY_TEST_FAIL='pull')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[-1]['args'][-1], 'pull')

    def test_explicit_env_and_project_are_respected(self):
        other = self.folder / 'custom.env'
        other.write_text('GUI_HOST_PORT=8052\n')
        result, calls = self.run_script('deploy-core.sh', 'status', ENV_FILE=str(other), COMPOSE_PROJECT_NAME='another-core')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(other), calls[0]['args'])
        self.assertIn('another-core', calls[0]['args'])

    def agent_config(self, name, text=''):
        config = self.repo / 'env' / f'{name}.env'
        config.write_text('CONTAINER_NAME=test-agent\nBROKER_URL=nats://host.docker.internal:4222\n' + text)
        return f'agents/deploy-{name}.sh'

    def test_agents_actions_target_only_the_configured_container(self):
        for name in ('detection-agent', 'polarization-controller', 'snspd-agent', 'wss-controller'):
            script = self.agent_config(name)
            for action, expected in (('down', [['stop', 'test-agent'], ['rm', 'test-agent']]),
                                     ('logs', [['logs', '--tail', '100', '--follow', 'test-agent']]),
                                     ('status', [['ps', '--all', '--filter', 'name=^/test-agent$']])):
                with self.subTest(name=name, action=action):
                    self.log.unlink(missing_ok=True)
                    result, calls = self.run_script(script, action)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual([c['args'] for c in calls], expected)

    def test_virtual_agents_run_without_devices_and_pull_before_stop(self):
        for name, driver in (('detection-agent', 'TT_TYPE=virtual'), ('polarization-controller', 'DRIVER_TYPE=virtual'),
                             ('snspd-agent', 'SNSPD_DRIVER_TYPE=virtual'), ('wss-controller', 'DRIVER_TYPE=virtual')):
            with self.subTest(name=name):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_script(self.agent_config(name, driver + '\n'))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([c['args'][0] for c in calls], ['pull', 'stop', 'rm', 'run'])
                args = calls[-1]['args']
                self.assertNotIn('--privileged', args)
                self.assertFalse(any(arg.startswith('--device') for arg in args))
                self.assertIn('unless-stopped', args)
                self.assertIn('--add-host=host.docker.internal:host-gateway', args)

    def test_config_values_and_quoted_extra_arguments_are_not_executed(self):
        marker = self.folder / 'must-not-exist'
        payload = f'$(touch "{marker}")'
        script = self.agent_config('detection-agent', f'TT_TYPE=virtual\r\nTT_CHANNELS=1|2|8\r\nTT_SERIAL={payload}\r\nDOCKER_EXTRA_ARGS=--volume "/path with spaces:/data"\r\n')
        result, calls = self.run_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)
        args = calls[-1]['args']
        self.assertIn('TT_CHANNELS=1|2|8', args)
        self.assertIn('TT_SERIAL=' + payload, args)
        self.assertIn('/path with spaces:/data', args)
        self.assertFalse(marker.exists())

    def test_physical_device_flags_are_preserved(self):
        for name, config, expected in (
            ('detection-agent', 'TT_TYPE=swabian\n', ['--privileged']),
            ('polarization-controller', 'DRIVER_TYPE=kenesis\nHWP_ADDR=/dev/hwp\nQWP_ADDR=/dev/qwp\n', ['--device=/dev/hwp', '--device=/dev/qwp']),
            ('wss-controller', 'DRIVER_TYPE=serial\nWSS_SERIAL_PORT=/dev/wss\n', ['--device=/dev/wss']),
        ):
            with self.subTest(name=name):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_script(self.agent_config(name, config))
                self.assertEqual(result.returncode, 0, result.stderr)
                for arg in expected:
                    self.assertIn(arg, calls[-1]['args'])

    def test_snspd_bias_guard_runs_before_any_docker_command(self):
        result, calls = self.run_script(self.agent_config('snspd-agent', 'SNSPD_DRIVER_TYPE=opus\n'))
        self.assertEqual(result.returncode, 1)
        self.assertIn('SNSPD_MAX_BIAS_UA', result.stderr)
        self.assertEqual(calls, [])

    def test_invalid_extra_args_and_image_pull_failure_do_not_stop_agent(self):
        script = self.agent_config('detection-agent', 'TT_TYPE=virtual\nDOCKER_EXTRA_ARGS=--volume "unterminated\n')
        result, calls = self.run_script(script)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(calls, [])
        script = self.agent_config('detection-agent', 'TT_TYPE=virtual\n')
        result, calls = self.run_script(script, DEPLOY_TEST_FAIL='pull')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual([c['args'][0] for c in calls], ['pull'])

    def test_all_script_help_works_without_config_or_docker(self):
        self.config.unlink()
        for name in ('deploy-core.sh', 'deploy-virtual.sh', 'agents/deploy-detection-agent.sh',
                     'agents/deploy-polarization-controller.sh', 'agents/deploy-snspd-agent.sh', 'agents/deploy-wss-controller.sh'):
            with self.subTest(name=name):
                result, calls = self.run_script(name, '--help')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('Usage:', result.stdout)
                self.assertEqual(calls, [])


class SupervisorSetupTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('openssl'), 'OpenSSL is needed for supervisor setup')
    def test_relocated_setup_creates_bundle_without_exporting_ca_private_key(self):
        with tempfile.TemporaryDirectory(prefix='supervisor setup ') as directory:
            workspace = Path(directory)
            deployment = workspace / 'deployment'
            setup = deployment / 'scripts/setup'
            setup.mkdir(parents=True)
            for name in ('init-supervisor-pki.sh', 'create-supervisor-node-bundle.sh'):
                shutil.copy2(ROOT / 'scripts/setup' / name, setup / name)
            supervisor = workspace / 'resource-supervisor'
            (supervisor / 'resource_supervisor').mkdir(parents=True)
            (supervisor / 'resource_supervisor/__init__.py').write_text('# bundle fixture\n')
            (supervisor / 'install.sh').write_text('#!/bin/bash\nexit 0\n')
            bundle = workspace / 'test-node.tar.gz'
            result = subprocess.run([BASH, str(setup / 'create-supervisor-node-bundle.sh'),
                                     'test-node', '127.0.0.1', '9443', str(bundle)],
                                    env=clean_env(), text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), str(bundle))
            pki = deployment / 'secrets/supervisor-pki'
            self.assertTrue((pki / 'ca.key').is_file())
            ca_before = (pki / 'ca.crt').read_bytes()
            subprocess.run([BASH, str(setup / 'init-supervisor-pki.sh')], env=clean_env(),
                           capture_output=True, check=True)
            self.assertEqual((pki / 'ca.crt').read_bytes(), ca_before)
            with tarfile.open(bundle) as archive:
                names = {member.name.removeprefix('./') for member in archive.getmembers()}
                for name in ('pki/ca.crt', 'pki/server.crt', 'pki/server.key', 'install.sh', 'config.json'):
                    self.assertIn(name, names)
                self.assertFalse(any(name.endswith('ca.key') or name.endswith('topology-client.key') for name in names))


if __name__ == '__main__':
    unittest.main()
