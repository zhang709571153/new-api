"""Run a real API-key-only Codex smoke test in an isolated home (small paid usage)."""
import json
import os
import subprocess
import time

from manage import PRIVATE, ROOT
from team_pilot import STATE


def main():
    member = json.loads(STATE.read_text(encoding='utf-8'))['pilot_alice']
    client_home = PRIVATE / 'codex-pilot-alice'
    client_home.mkdir(exist_ok=True)
    workspace = client_home / 'workspace'
    workspace.mkdir(exist_ok=True)
    config = (ROOT / 'lab/codex-client.example.toml').read_text(encoding='utf-8')
    config = 'project_doc_max_bytes = 0\n' + config
    (client_home / 'config.toml').write_text(config, encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if 'proxy' not in k.lower()
        and k not in ('OPENAI_API_KEY', 'OPENAI_BASE_URL', 'REALYU_API_KEY')}
    env['CODEX_HOME'] = str(client_home)
    login = subprocess.run(['codex', 'login', '--with-api-key'], input=member['api_key'],
        text=True, encoding='utf-8', errors='replace', env=env, capture_output=True, timeout=30)
    if login.returncode:
        raise RuntimeError('Codex API-key login failed')
    started = time.monotonic()
    run = subprocess.run(['codex', 'exec', '--skip-git-repo-check', '--ephemeral', '--ignore-rules',
        '-s', 'read-only', '-C', str(workspace), '--json', '-o', str(client_home / 'reply.txt'),
        'Do not use tools. Reply exactly REALYU-CODEX-APIKEY-OK'], env=env, capture_output=True,
        text=True, encoding='utf-8', errors='replace', timeout=180)
    (client_home / 'exec.jsonl').write_text(run.stdout, encoding='utf-8')
    (client_home / 'exec.stderr.log').write_text(run.stderr, encoding='utf-8')
    reply = (client_home / 'reply.txt').read_text(encoding='utf-8') if (client_home / 'reply.txt').exists() else ''
    report = {'exit_code': run.returncode, 'seconds': round(time.monotonic() - started, 2),
        'api_key_login': True, 'proxy_environment': False, 'base_url': 'https://api.realyu.fun/v1',
        'model': 'gpt-6-luna', 'reasoning': 'high', 'service_tier': 'default', 'reply': reply}
    (ROOT / 'lab/results/codex-team-pilot.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    if run.returncode or reply.strip() != 'REALYU-CODEX-APIKEY-OK':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
