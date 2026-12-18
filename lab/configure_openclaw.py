import argparse, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--base-url', default='https://api.realyu.fun/v1')
args = parser.parse_args()
root = ROOT / '.lab/openclaw'
for name in ('state', 'workspace', 'codex-home'):
    (root / name).mkdir(parents=True, exist_ok=True)
config = {
    'models': {'providers': {'openai': {'baseUrl': args.base_url, 'apiKey': '${NEW_API_KEY}',
        'api': 'openai-responses', 'agentRuntime': {'id': 'openclaw'},
        'models': [{'id': 'gpt-5.6-luna', 'name': 'Current account via New API', 'reasoning': True,
                    'input': ['text', 'image'], 'contextWindow': 200000, 'maxTokens': 8192}]}}},
    'agents': {'defaults': {'workspace': str(root / 'workspace'),
        'model': {'primary': 'openai/gpt-5.6-luna'},
        'imageGenerationModel': {'primary': 'openai/gpt-image-2', 'timeoutMs': 240000}},
        'list': [{'id': 'lab', 'name': 'New API isolation test', 'default': True}]},
    'gateway': {'mode': 'local', 'port': 18389, 'bind': 'loopback'}
}
if args.base_url.startswith('http://127.0.0.1:'):
    config['browser'] = {'ssrfPolicy': {'dangerouslyAllowPrivateNetwork': True}}
(root / 'openclaw.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
print(json.dumps({'config': str(root / 'openclaw.json'), 'base_url': args.base_url}))
