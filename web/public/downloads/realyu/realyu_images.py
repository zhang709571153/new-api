"""Dependency-free local MCP image tools for API-key-only Codex clients.

Only the employee's Realyu key is read. No ChatGPT/OAuth token is ever used.
Transport: MCP stdio JSON-RPC; stdout is reserved exclusively for protocol data.
"""
import base64
import json
import os
from pathlib import Path
import sys
import tomllib
import urllib.error
import urllib.request
import uuid

BASE = 'https://api.realyu.fun/v1'
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_RESPONSE_BYTES = 48 * 1024 * 1024
PROPERTIES = {
    'prompt': {'type': 'string', 'minLength': 1, 'maxLength': 16000,
        'description': 'Describe the image to generate or the change to apply.'},
    'quality': {'type': 'string', 'enum': ['auto', 'low', 'medium', 'high'], 'default': 'auto'},
    'size': {'type': 'string', 'enum': ['auto', '1024x1024', '1024x1536', '1536x1024'], 'default': 'auto'},
}
TOOLS = [
    {'name': 'generate_image', 'title': 'Generate image', 'description': 'Generate an image and save a local PNG. Use for image creation; return the saved image to the user.',
        'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': True},
        'inputSchema': {'type': 'object', 'properties': PROPERTIES, 'required': ['prompt'], 'additionalProperties': False}},
    {'name': 'edit_image', 'title': 'Edit image', 'description': 'Edit a user-selected local PNG, JPEG or WebP. Saves a new PNG without modifying the original image.',
        'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': True},
        'inputSchema': {'type': 'object', 'properties': {**PROPERTIES, 'image_path': {'type': 'string',
            'description': 'Absolute path of the local image the user wants to edit.'}},
            'required': ['prompt', 'image_path'], 'additionalProperties': False}},
]


def codex_home():
    return Path(os.environ.get('REALYU_CODEX_HOME') or os.environ.get('CODEX_HOME') or Path.home() / '.codex')


def personal_key():
    explicit = os.environ.get('REALYU_API_KEY', '').strip()
    if explicit:
        return explicit
    home = codex_home()
    config = tomllib.loads((home / 'config.toml').read_text(encoding='utf-8-sig'))
    provider = config.get('model_providers', {}).get(config.get('model_provider'), {})
    if provider.get('base_url', '').rstrip('/') != BASE or provider.get('requires_openai_auth') is not True:
        raise ValueError('Configure the Realyu provider before using saved Codex API-key authentication.')
    key = json.loads((home / 'auth.json').read_text(encoding='utf-8-sig')).get('OPENAI_API_KEY')
    if not isinstance(key, str) or not key.startswith('sk-'):
        raise ValueError('Sign in with your personal Realyu API key using codex login --with-api-key first.')
    return key


def image_mime(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith(b'RIFF') and data[8:12] == b'WEBP':
        return 'image/webp'
    raise ValueError('Only PNG, JPEG or WebP image files may be uploaded.')


def read_image_response(response):
    """Consume Responses as it arrives, including gateway heartbeat comments.

    Keep the completed image item: the terminal response may omit its output.
    Never accept a truncated/failed response as a successful image.
    """
    encoded = None
    completed = False
    received = 0
    while line := response.readline(MAX_RESPONSE_BYTES + 1):
        received += len(line)
        if received > MAX_RESPONSE_BYTES:
            raise ValueError('The image response exceeded the supported size.')
        if not line.startswith(b'data:'):
            continue
        data = line[5:].strip()
        if data == b'[DONE]':
            break
        event = json.loads(data)
        if event.get('type') in ('error', 'response.failed', 'response.incomplete', 'response.cancelled') or event.get('error'):
            raise ValueError('Image generation did not complete. No automatic retry was made.')
        if event.get('type') == 'response.output_item.done':
            item = event.get('item') or {}
            if item.get('type') == 'image_generation_call' and item.get('result'):
                encoded = item['result']
        if event.get('type') == 'response.completed':
            result = event.get('response') or {}
            completed = result.get('status') == 'completed'
            for item in result.get('output') or []:
                if item.get('type') == 'image_generation_call' and item.get('result'):
                    encoded = item['result']
            break
    if not completed or not encoded:
        raise ValueError('Image response ended without completed image data. No automatic retry was made.')
    return base64.b64decode(encoded, validate=True)


def call_image(name, args):
    if name not in ('generate_image', 'edit_image') or not isinstance(args, dict):
        raise ValueError('Unknown image tool or invalid arguments.')
    prompt = args.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 16000:
        raise ValueError('Provide an image prompt of 1 to 16000 characters.')
    quality, size = args.get('quality', 'auto'), args.get('size', 'auto')
    if quality not in PROPERTIES['quality']['enum'] or size not in PROPERTIES['size']['enum']:
        raise ValueError('Unsupported image quality or size.')
    content = [{'type': 'input_text', 'text': prompt}]
    if name == 'edit_image':
        raw_path = args.get('image_path')
        if not isinstance(raw_path, str) or not Path(raw_path).is_absolute():
            raise ValueError('Provide an absolute image file path.')
        image_path = Path(raw_path).resolve(strict=True)
        if not image_path.is_file() or image_path.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError('The selected image must be a file no larger than 20 MB.')
        with image_path.open('rb') as source:
            image = source.read(MAX_IMAGE_BYTES + 1)
        if len(image) > MAX_IMAGE_BYTES:
            raise ValueError('The selected image exceeds 20 MB.')
        mime = image_mime(image)
        content.append({'type': 'input_image', 'image_url': f'data:{mime};base64,' + base64.b64encode(image).decode()})
    # The former non-streaming Images bridge could hit the edge's response
    # timeout while editing. Use the same billed Responses route directly.
    body = json.dumps({'model': 'gpt-5.6-luna', 'instructions': 'Generate or edit the requested image.',
        'input': [{'role': 'user', 'content': content}],
        'tools': [{'type': 'image_generation', 'model': 'gpt-image-2', 'quality': quality,
            'size': size, 'output_format': 'png'}],
        'tool_choice': {'type': 'image_generation'}, 'stream': True, 'store': False}).encode()
    req = urllib.request.Request(BASE + '/responses', data=body, headers={
        'Authorization': 'Bearer ' + personal_key(), 'Content-Type': 'application/json', 'Accept': 'text/event-stream',
        'User-Agent': 'Realyu-Codex-Images/1.0'})
    # Realyu is the reachable gateway; employees do not need an upstream proxy.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=300) as response:
        image = read_image_response(response)
    if image_mime(image) != 'image/png':
        raise ValueError('The image service did not return the requested PNG.')
    output = Path(os.environ.get('REALYU_IMAGE_OUTPUT_DIR') or codex_home() / 'generated_images' / 'realyu')
    output.mkdir(parents=True, exist_ok=True)
    target = output.resolve() / (uuid.uuid4().hex + '.png')
    with target.open('xb') as file:
        file.write(image)
    return {'content': [{'type': 'text', 'text': json.dumps({'file': str(target), 'bytes': len(image),
        'model': 'gpt-image-2'}, ensure_ascii=False)}]}


def handle(message):
    if not isinstance(message, dict) or message.get('jsonrpc') != '2.0':
        return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Invalid request'}}
    if 'id' not in message:
        return None
    response = {'jsonrpc': '2.0', 'id': message['id']}
    method, params = message.get('method'), message.get('params') or {}
    if method == 'initialize':
        requested = params.get('protocolVersion')
        response['result'] = {'protocolVersion': requested if requested in ('2024-11-05', '2025-03-26', '2025-06-18') else '2025-03-26',
            'capabilities': {'tools': {'listChanged': False}}, 'serverInfo': {'name': 'image-generation', 'version': '1.3.0'}}
    elif method == 'ping':
        response['result'] = {}
    elif method == 'tools/list':
        response['result'] = {'tools': TOOLS}
    elif method == 'tools/call':
        try:
            response['result'] = call_image(params.get('name'), params.get('arguments', {}))
        except urllib.error.HTTPError as error:
            response['result'] = {'isError': True, 'content': [{'type': 'text', 'text':
                f'Image request returned HTTP {error.code}. Check personal allowance, image model access and gateway health. No automatic retry was made.'}]}
        except (ValueError, FileNotFoundError) as error:
            response['result'] = {'isError': True, 'content': [{'type': 'text', 'text': str(error)}]}
        except Exception:
            response['result'] = {'isError': True, 'content': [{'type': 'text', 'text': 'Image request failed. Check your API key and connection. No automatic retry was made.'}]}
    else:
        response['error'] = {'code': -32601, 'message': 'Method not found'}
    return response


def main():
    for line in sys.stdin.buffer:
        try:
            message = json.loads(line)
            if isinstance(message, list):
                response = [result for item in message if (result := handle(item)) is not None]
                if not response:
                    continue
            else:
                response = handle(message)
            if response is not None:
                sys.stdout.buffer.write((json.dumps(response, ensure_ascii=True) + '\n').encode())
                sys.stdout.buffer.flush()
        except (ValueError, TypeError):
            sys.stdout.buffer.write(b'{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}\n')
            sys.stdout.buffer.flush()


if __name__ == '__main__':
    main()
