"""Images compatibility at the edge; New API remains the only auth/billing layer.

The bridge never receives upstream OAuth credentials. It forwards the caller's
New API key to /v1/responses, so an image is charged by New API exactly once.
All other paths, including streaming Responses and the UI, are proxied unchanged.
"""
import base64
import email.parser
import email.policy
import http.client
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BACKEND_PORT = int(os.environ.get('NEWAPI_PORT', '18300'))
PORT = int(os.environ.get('BRIDGE_PORT', '18301'))
MODEL = os.environ.get('IMAGE_RESPONSES_MODEL', 'gpt-5.6-luna')
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
       'te', 'trailer', 'transfer-encoding', 'upgrade'}

def decode_images_request(body, content_type):
    if 'multipart/form-data' not in content_type:
        return json.loads(body), []
    message = email.parser.BytesParser(policy=email.policy.default).parsebytes(
        ('Content-Type: ' + content_type + '\r\nMIME-Version: 1.0\r\n\r\n').encode() + body)
    fields, images = {}, []
    for part in message.iter_parts():
        name = part.get_param('name', header='content-disposition')
        value = part.get_payload(decode=True)
        if name in ('image', 'image[]'):
            images.append('data:' + part.get_content_type() + ';base64,' + base64.b64encode(value).decode())
        elif name == 'mask':
            raise ValueError('Masked edits are not implemented by this experimental bridge')
        else:
            fields[name] = value.decode()
    return fields, images

def responses_payload(request, images):
    prompt = request.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError('prompt is required')
    model = request.get('model', 'gpt-image-2')
    if not str(model).startswith('gpt-image-'):
        raise ValueError('This experimental image route supports gpt-image models')
    if request.get('response_format', 'b64_json') != 'b64_json':
        raise ValueError('Use response_format=b64_json; the bridge does not host generated images')
    if request.get('stream'):
        raise ValueError('Images streaming is not implemented; /v1/responses supports streaming')
    tool = {'type': 'image_generation', 'model': model}
    for name in ('quality', 'size', 'output_format', 'output_compression', 'background', 'moderation'):
        if request.get(name) is not None:
            tool[name] = int(request[name]) if name == 'output_compression' else request[name]
    content = [{'type': 'input_text', 'text': prompt}]
    content += [{'type': 'input_image', 'image_url': image} for image in images]
    return {'model': MODEL, 'instructions': 'Generate or edit the requested image.',
            'input': [{'role': 'user', 'content': content}], 'tools': [tool],
            'tool_choice': {'type': 'image_generation'}, 'stream': True, 'store': False}

def parse_image_events(body):
    images, usage, completed = [], {}, False
    seen = set()
    for line in body.splitlines():
        if not line.startswith(b'data:'):
            continue
        try:
            event = json.loads(line[5:].strip())
        except ValueError:
            continue
        if event.get('type') in ('error', 'response.failed') or event.get('error'):
            raise ValueError('Upstream image generation failed')
        if event.get('type') == 'response.completed':
            response = event.get('response', {})
            completed = response.get('status') == 'completed'
            usage = {k: v for k, v in response.get('usage', {}).items() if k != 'attribution'}
        if event.get('type') == 'response.output_item.done':
            item = event.get('item', {})
            result = item.get('result')
            if item.get('type') == 'image_generation_call' and result and result not in seen:
                base64.b64decode(result, validate=True)
                seen.add(result)
                images.append({'b64_json': result, 'revised_prompt': item.get('revised_prompt', '')})
    if not completed or not images:
        raise ValueError('Image response ended without completed image data')
    return images, usage

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        # Standard path/status only; never log request bodies or credentials.
        print('%s %s' % (self.log_date_time_string(), fmt % args), flush=True)

    def send_json(self, status, payload):
        body = json.dumps(payload).encode()
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass

    def forward(self):
        conn = http.client.HTTPConnection('127.0.0.1', BACKEND_PORT, timeout=300)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0:
                raise ValueError('Invalid Content-Length')
            body = self.rfile.read(length) if length else None
            if length and len(body) != length:
                raise ValueError('Incomplete request body; retry the upload')
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            path = self.path.split('?', 1)[0].rstrip('/')
            if self.command == 'POST' and path in ('/v1/images/generations', '/v1/images/edits'):
                request, input_images = decode_images_request(body or b'{}', self.headers.get('Content-Type', ''))
                payload = responses_payload(request, input_images)
                requested_count = request.get('n', 1)
                if isinstance(requested_count, bool) or not isinstance(requested_count, (int, str)):
                    raise ValueError('n must be an integer between 1 and 128')
                count = int(requested_count)
                # Match the gateway's dto.MaxImageN contract before expanding
                # one client request into individually billed Responses calls.
                if not 1 <= count <= 128:
                    raise ValueError('n must be an integer between 1 and 128')
                data, usage = [], {}
                headers = {k: v for k, v in headers.items() if k.lower() not in ('content-type', 'content-length', 'accept-encoding')}
                headers['Content-Type'] = 'application/json'
                headers['Accept'] = 'text/event-stream'
                for _ in range(count):
                    conn.request('POST', '/v1/responses', json.dumps(payload).encode(), headers)
                    resp = conn.getresponse()
                    result = resp.read()
                    if resp.status != 200:
                        self.send_response(resp.status)
                        self.send_header('Content-Type', resp.getheader('Content-Type', 'application/json'))
                        self.send_header('Content-Length', str(len(result)))
                        self.end_headers()
                        self.wfile.write(result)
                        return
                    generated, current_usage = parse_image_events(result)
                    data.extend(generated)
                    for key in ('input_tokens', 'output_tokens', 'total_tokens'):
                        usage[key] = usage.get(key, 0) + current_usage.get(key, 0)
                self.send_json(200, {'created': int(time.time()), 'data': data,
                    'realyu_responses_usage': usage})
                return
            conn.request(self.command, self.path, body, headers)
            resp = conn.getresponse()
            self.send_response(resp.status)
            for key, value in resp.getheaders():
                if key.lower() not in HOP:
                    self.send_header(key, value)
            self.send_header('Connection', 'close')
            self.end_headers()
            self.close_connection = True
            if self.command != 'HEAD':
                while chunk := resp.read1(65536):
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (ValueError, TypeError) as error:
            self.send_json(400, {'error': {'type': 'image_bridge_error', 'message': str(error)}})
        except ConnectionError:
            pass
        except Exception:
            self.send_json(502, {'error': {'type': 'image_bridge_error', 'message': 'Local upstream request failed'}})
        finally:
            conn.close()

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_HEAD = forward

if __name__ == '__main__':
    print(f'Image bridge 127.0.0.1:{PORT} -> New API 127.0.0.1:{BACKEND_PORT}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
