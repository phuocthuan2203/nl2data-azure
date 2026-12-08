#!/usr/bin/env python3
"""Launch the final app with an allowlisted filesystem and a private PID namespace."""
import argparse
import os
import resource
from pathlib import Path

PREFIXES = ('NL2DATA_', 'AZURE_', 'COSMOS_', 'PG')
PRIVATE_ROOT = Path('/var/lib/nl2data-e0')


def allowed_environment(items):
    return {key: value for key, value in items.items() if key.startswith(PREFIXES)}


def safe_path(path, *, kind):
    path = Path(path).resolve(strict=True)
    if path == PRIVATE_ROOT or PRIVATE_ROOT in path.parents:
        raise ValueError(f'{kind} points into evaluator storage')
    return path


def parents_for(path):
    return list(reversed(list(path.parent.parents))) + [path.parent]


def probe_output_dir(path):
    output = safe_path(path, kind='probe output')
    if (not output.is_dir() or Path('/tmp') not in output.parents
            or output.stat().st_uid != os.getuid() or output.stat().st_mode & 0o077):
        raise ValueError('Probe output must be an owner-private directory under /tmp')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-pid', required=True, type=int,
                        help='Current app PID; read its environment before stopping it')
    parser.add_argument('--source', required=True, help='Prepared committed source archive')
    parser.add_argument('--venv', required=True, help='Existing application virtualenv')
    parser.add_argument('--azure-config', help='Host path to the existing app Azure CLI configuration')
    parser.add_argument('--pgpass', help='Host path to the existing PostgreSQL password file')
    parser.add_argument('--probe', choices=('http', 'validator'), help='Run an owner-authorized probe')
    parser.add_argument('--output-dir', help='Owner-created private directory under /tmp for probe evidence')
    parser.add_argument('--dry-run', action='store_true', help='List probe scope without calling services')
    args = parser.parse_args()
    if args.dry_run and not args.probe:
        raise SystemExit('Dry run is only available for probes')
    pid_dir = Path('/proc') / str(args.runtime_pid)
    command = pid_dir.joinpath('cmdline').read_bytes().split(b'\0')
    if not any(b'app.main:create_app' in item for item in command):
        raise SystemExit('PID is not the expected application process')
    raw = pid_dir.joinpath('environ').read_bytes().split(b'\0')
    runtime = dict(part.split(b'=', 1) for part in raw if b'=' in part)
    runtime = {os.fsdecode(k): os.fsdecode(v) for k, v in runtime.items()}
    env = allowed_environment(runtime)
    for key in ('NL2DATA_APP_DATABASE_URL', 'NL2DATA_FINANCIAL_CONNINFO',
                'NL2DATA_SEARCH_MODE', 'NL2DATA_GRAPH_MODE', 'COSMOS_GREMLIN_KEY'):
        if not env.get(key):
            raise SystemExit(f'Missing required runtime variable: {key}')
    source, venv = safe_path(args.source, kind='source'), safe_path(args.venv, kind='venv')
    if ((source / '.git').exists() or not (source / 'app/main.py').is_file()
            or not (venv / 'bin/python').exists()):
        raise SystemExit('Source archive or virtualenv is incomplete')
    python = safe_path(venv / 'bin/python', kind='Python executable')
    python_root = python.parent.parent
    python_reference = Path(os.readlink(venv / 'bin/python'))
    if not python_reference.is_absolute():
        python_reference = (venv / 'bin' / python_reference).absolute()
    python_reference_root = python_reference.parent.parent
    azure_path = safe_path(args.azure_config or runtime.get('AZURE_CONFIG_DIR')
                           or str(Path(runtime['HOME']) / '.azure'),
                           kind='Azure configuration')
    if not azure_path.is_dir() or azure_path in {Path('/'), Path(runtime['HOME']).resolve()}:
        raise SystemExit('Azure configuration directory is unavailable')
    argv = ['bwrap', '--unshare-user', '--unshare-pid', '--unshare-ipc', '--die-with-parent',
            '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
            '--dir', '/opt', '--ro-bind', '/opt/az', '/opt/az', '--dir', '/etc',
            '--ro-bind', '/etc/ssl', '/etc/ssl', '--ro-bind', '/etc/hosts', '/etc/hosts',
            '--ro-bind', '/etc/resolv.conf', '/etc/resolv.conf',
            '--ro-bind', '/etc/nsswitch.conf', '/etc/nsswitch.conf',
            '--ro-bind', '/etc/passwd', '/etc/passwd', '--ro-bind', '/etc/group', '/etc/group',
            '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--dir', '/runtime',
            '--dir', '/runtime/home', '--bind', str(azure_path), '/runtime/azure',
            '--ro-bind', str(source), '/app', '--ro-bind', str(venv), '/venv']
    created = {'/'}
    for destination in dict.fromkeys((python_root, python_reference_root)):
        for parent in parents_for(destination):
            if str(parent) not in created:
                argv.extend(('--dir', str(parent)))
                created.add(str(parent))
        argv.extend(('--ro-bind', str(python_root), str(destination)))
    if args.pgpass or env.get('PGPASSFILE'):
        pgpass = safe_path(args.pgpass or env['PGPASSFILE'], kind='PostgreSQL password file')
        if not pgpass.is_file():
            raise SystemExit('PostgreSQL password file is unavailable')
        argv.extend(('--ro-bind', str(pgpass), '/runtime/pgpass'))
        env['PGPASSFILE'] = '/runtime/pgpass'
    env.update(HOME='/runtime/home', AZURE_CONFIG_DIR='/runtime/azure', PATH='/usr/bin:/bin',
               LANG=runtime.get('LANG', 'C.UTF-8'), PYTHONDONTWRITEBYTECODE='1')
    if args.probe:
        if not args.output_dir:
            raise SystemExit('Probe output directory is required')
        output = probe_output_dir(args.output_dir)
        argv.extend(('--bind', str(output), '/runtime/output'))
    argv.extend(('--chdir', '/app', '--', '/venv/bin/python'))
    if args.probe == 'http':
        argv.extend(('tools/round2/probe.py', '--suite', 'final', '--profile', 'evaluation',
                     '--output', '/runtime/output/http.json'))
    elif args.probe == 'validator':
        argv.extend(('tools/round2/validator_probe.py', '--output',
                     '/runtime/output/validator.json'))
    else:
        argv.extend(('-m', 'uvicorn', 'app.main:create_app', '--factory',
                     '--host', '127.0.0.1', '--port', '18710'))
    if args.probe and not args.dry_run:
        argv.append('--execute')
    if not all(os.isatty(fd) for fd in (0, 1, 2)):
        raise SystemExit('An owner-operated terminal is required')
    if not args.probe:
        input('Runtime configuration captured in memory. Stop the existing application, then press Enter: ')
        if pid_dir.exists():
            raise SystemExit('Previous process still exists; refusing to start a second Run Manager')
    resource_limit = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
    if resource_limit == resource.RLIM_INFINITY:
        resource_limit = 1_048_576
    os.closerange(3, min(resource_limit, 1_048_576))
    os.execvpe('bwrap', argv, env)


if __name__ == '__main__':
    main()
