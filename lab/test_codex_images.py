"""Real Codex -> personal-key MCP -> image generation/edit acceptance test."""
import hashlib
import json
import os
import subprocess
import sys
import time

from manage import Client, PRIVATE, ROOT
from team_pilot import STATE, admin_client


def execution_checks(transcript, reply):
    calls = [event['item'] for line in transcript.splitlines()
        if (event := json.loads(line)).get('type') == 'item.completed'
        and event.get('item', {}).get('type') == 'mcp_tool_call']
    completed = len(calls) == 2 and [call['tool'] for call in calls] == ['generate_image', 'edit_image'] and all(
        call.get('status') == 'completed' and not call.get('error')
        and not call.get('result', {}).get('isError') for call in calls)
    if not completed:
        return {'two_mcp_tools_succeeded': False, 'edit_used_generated_image': False, 'reply_contains_image_paths': False}
    outputs = [json.loads(call['result']['content'][0]['text']) for call in calls]
    return {'two_mcp_tools_succeeded': all(item['model'] == 'gpt-image-2' for item in outputs),
        'edit_used_generated_image': calls[1]['arguments']['image_path'] == outputs[0]['file'],
        'reply_contains_image_paths': all(item['file'] in reply for item in outputs)}


def main():
    member = json.loads(STATE.read_text(encoding='utf-8'))['pilot_alice']
    user = Client(member['user']['id'])
    user.login(member['user']['username'], member['password'])
    before = user.call('/api/user/self')
    # Test budget only; preserve the cumulative usage ledger.
    if before['quota'] < 900000:
        admin_client().call('/api/user/manage', {'id': member['user']['id'],
            'action': 'add_quota', 'mode': 'add', 'value': 1000000})
        before = user.call('/api/user/self')
    home = PRIVATE / 'codex-pilot-alice'
    workspace = home / 'workspace'
    workspace.mkdir(parents=True, exist_ok=True)
    output = home / 'generated_images' / 'realyu'
    base = os.environ.get('REALYU_PUBLIC_BASE', 'https://api.realyu.fun').rstrip('/')
    config = 'project_doc_max_bytes = 0\n' + (ROOT / 'lab/codex-client.example.toml').read_text(encoding='utf-8')
    config = config.replace('https://api.realyu.fun/v1', base + '/v1')
    helper = ROOT / 'lab/realyu_images.py'
    if base != 'https://api.realyu.fun':
        # The shipped client stays pinned to the public gateway. Only this
        # isolated acceptance copy targets the candidate's loopback endpoint.
        if base != 'http://127.0.0.1:19301':
            raise ValueError('Acceptance override must be the isolated candidate')
        helper_source = helper.read_text(encoding='utf-8')
        assert helper_source.count("BASE = 'https://api.realyu.fun/v1'") == 1
        helper = home / 'realyu_images_staging.py'
        helper.write_text(helper_source.replace("BASE = 'https://api.realyu.fun/v1'", "BASE = '" + base + "/v1'"), encoding='utf-8')
    config += '\n[mcp_servers.realyu_images]\ncommand = ' + json.dumps(sys.executable.replace('\\', '/'))
    config += '\nargs = [' + json.dumps(str(helper).replace('\\', '/')) + ']'
    config += '\ntool_timeout_sec = 360\n[mcp_servers.realyu_images.env]\nREALYU_CODEX_HOME = '
    config += json.dumps(str(home).replace('\\', '/')) + '\n'
    # This isolated, noninteractive acceptance run authorizes only the two
    # explicitly requested test tools. Employee configuration keeps prompts.
    for tool in ('generate_image', 'edit_image'):
        config += '\n[mcp_servers.realyu_images.tools.' + tool + ']\napproval_mode = "approve"\n'
    (home / 'config.toml').write_text(config, encoding='utf-8')
    env = {key: value for key, value in os.environ.items() if 'proxy' not in key.lower()
        and key not in ('OPENAI_API_KEY', 'OPENAI_BASE_URL', 'REALYU_API_KEY')}
    env['CODEX_HOME'] = str(home)
    login = subprocess.run(['codex', 'login', '--with-api-key'], input=member['api_key'],
        text=True, encoding='utf-8', errors='replace', env=env, capture_output=True, timeout=30)
    if login.returncode:
        raise RuntimeError('Codex API-key login failed')
    existing = set(output.glob('*.png'))
    started = time.monotonic()
    prompt = ('Use the realyu_images MCP tools for this image acceptance test. '
        'Call generate_image exactly once, quality high, size 1536x1024: '
        'A cinematic cyberpunk night market in the rain. A small orange tabby kitten and a fluffy white Bichon Frise dog '
        'are cheerful co-owners of a cozy barbecue street-food shop. Both wear aprons; the kitten turns sizzling skewers '
        'over a charcoal grill, the Bichon serves a plate to a customer. Neon magenta and teal lights, steam, glowing coals, '
        'wet reflective pavement, detailed futuristic storefronts, charming expressive faces, beautiful coherent composition. '
        'The cat and the Bichon must both be clearly visible and equally prominent, no watermarks. '
        'Then call edit_image exactly once with the returned absolute file path: '
        'change the kitten apron to emerald green and the Bichon apron to warm orange, preserve the two animals, '
        'barbecue shop, neon lighting and composition, quality high, size 1536x1024. '
        'Do not use shell or any other tools. Do not retry a failed call. '
        'Finally reply with REALYU-CODEX-IMAGES-OK and the two file paths only if both tools succeed, otherwise report the error.')
    run = subprocess.run(['codex', '-a', 'never', 'exec', '--skip-git-repo-check', '--ephemeral', '--ignore-rules',
        '-s', 'workspace-write', '-C', str(workspace), '--json', '-o', str(home / 'mcp-image-reply.txt'), prompt],
        env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=720)
    (home / 'mcp-image-exec.jsonl').write_text(run.stdout, encoding='utf-8')
    (home / 'mcp-image-exec.stderr.log').write_text(run.stderr, encoding='utf-8')
    reply = (home / 'mcp-image-reply.txt').read_text(encoding='utf-8') if (home / 'mcp-image-reply.txt').exists() else ''
    files = sorted(set(output.glob('*.png')) - existing, key=lambda path: path.stat().st_mtime_ns)
    artifacts = []
    for index, path in enumerate(files):
        data = path.read_bytes()
        target = ROOT / 'lab/results' / ('cyberpunk-bbq-' + ('generation' if index == 0 else 'edit') + '.png')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        artifacts.append({'file': str(target), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
            'png': data.startswith(b'\x89PNG\r\n\x1a\n')})
    after = user.call('/api/user/self')
    rows = user.call('/api/log/self?p=0&page_size=100')['items']
    image_rows = [row for row in rows if row['type'] == 2 and row['created_at'] >= int(time.time() - (time.monotonic() - started))
        and row['model_name'] == 'gpt-5.6-luna' and row['token_id'] == member['token_id'] and 'image' in row['other']]
    checks = {'codex_exit_zero': run.returncode == 0, **execution_checks(run.stdout, reply),
        'two_png_files': len(artifacts) == 2 and all(item['png'] for item in artifacts),
        'two_personal_image_logs': len(image_rows) == 2,
        'wallet_matches_usage': before['quota'] - after['quota'] == after['used_quota'] - before['used_quota'] > 0,
        'one_tool_charge_per_image': len(image_rows) == 2 and all(
            sum(item['count'] for item in json.loads(row['other']).get('tool_surcharges', [])
                if item['name'] == 'image_generation') == 1 for row in image_rows)}
    report = {'checks': checks, 'all_passed': all(checks.values()), 'same_key_as_codex': True,
        'assistant_success_marker_exact': 'REALYU-CODEX-IMAGES-OK' in reply,
        'base_url': base, 'proxy_environment': False, 'seconds': round(time.monotonic() - started, 2), 'artifacts': artifacts,
        'charged_quota_including_codex': before['quota'] - after['quota'], 'image_charge': sum(row['quota'] for row in image_rows)}
    (ROOT / 'lab/results/codex-image-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    if not report['all_passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
