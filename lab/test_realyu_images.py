import json
import io
import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import realyu_images as images


class ImageToolTests(unittest.TestCase):
    def test_stream_preserves_image_when_completed_output_is_empty(self):
        png = b'\x89PNG\r\n\x1a\nfixture'
        events = [{'type': 'response.output_item.done', 'item': {'type': 'image_generation_call', 'result': base64.b64encode(png).decode()}},
            {'type': 'response.completed', 'response': {'status': 'completed', 'output': []}}]
        stream = io.BytesIO(b': ping\n\n' + b''.join(b'data: ' + json.dumps(e).encode() + b'\n\n' for e in events))
        self.assertEqual(images.read_image_response(stream), png)

    def test_truncated_and_failed_streams_never_save_success(self):
        for event in ({'type': 'response.failed'}, {'type': 'response.incomplete'},
                {'type': 'response.output_item.done', 'item': {'type': 'image_generation_call', 'result': 'eA=='}},
                {'type': 'response.completed', 'response': {'status': 'completed', 'output': []}}):
            with self.subTest(event=event['type']), self.assertRaises(ValueError):
                images.read_image_response(io.BytesIO(b'data: ' + json.dumps(event).encode() + b'\n'))

    def test_edit_uses_streaming_responses_and_keeps_original(self):
        png = b'\x89PNG\r\n\x1a\nfixture'
        event = {'type': 'response.completed', 'response': {'status': 'completed', 'output': [
            {'type': 'image_generation_call', 'result': base64.b64encode(png).decode()}]}}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'REALYU_IMAGE_OUTPUT_DIR': directory}), \
                patch.object(images, 'personal_key', return_value='sk-test-only'), \
                patch.object(images.urllib.request, 'build_opener') as opener:
            source = Path(directory) / 'original.png'
            source.write_bytes(png)
            opener.return_value.open.return_value = io.BytesIO(b'data: ' + json.dumps(event).encode() + b'\n')
            result = images.call_image('edit_image', {'prompt': 'green apron', 'image_path': str(source)})
            request = opener.return_value.open.call_args.args[0]
            body = json.loads(request.data)
            self.assertEqual(request.full_url, images.BASE + '/responses')
            self.assertTrue(body['stream'])
            self.assertEqual(body['tools'][0]['quality'], 'auto')
            self.assertEqual(body['input'][0]['content'][1]['image_url'], 'data:image/png;base64,' + base64.b64encode(png).decode())
            target = Path(json.loads(result['content'][0]['text'])['file'])
            self.assertNotEqual(source, target)
            self.assertEqual(source.read_bytes(), png)
            self.assertEqual(target.read_bytes(), png)

    def test_initialize_and_tool_discovery(self):
        init = images.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}})
        self.assertEqual(init['result']['protocolVersion'], '2025-06-18')
        tools = images.handle({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
        self.assertEqual({x['name'] for x in tools['result']['tools']}, {'generate_image', 'edit_image'})
        self.assertIsNone(images.handle({'jsonrpc': '2.0', 'method': 'notifications/initialized'}))

    def test_never_uses_chatgpt_oauth_or_unrelated_provider_key(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'REALYU_CODEX_HOME': directory, 'REALYU_API_KEY': ''}):
            home = Path(directory)
            config = 'model_provider="realyu"\n[model_providers.realyu]\nbase_url="' + images.BASE + '"\nrequires_openai_auth=true\n'
            (home / 'config.toml').write_text(config, encoding='utf-8')
            (home / 'auth.json').write_text(json.dumps({'tokens': {'access_token': 'not-for-this-service'}}))
            with self.assertRaises(ValueError):
                images.personal_key()
            (home / 'auth.json').write_text(json.dumps({'OPENAI_API_KEY': 'sk-personal-test'}))
            self.assertEqual(images.personal_key(), 'sk-personal-test')
            (home / 'config.toml').write_text(config.replace(images.BASE, 'https://api.openai.com/v1'), encoding='utf-8')
            with self.assertRaises(ValueError):
                images.personal_key()

    def test_reject_non_image_before_auth_or_network(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'secret.txt'
            path.write_text('not an image')
            with patch.object(images, 'personal_key') as key:
                with self.assertRaises(ValueError):
                    images.call_image('edit_image', {'prompt': 'edit', 'image_path': str(path)})
                key.assert_not_called()


if __name__ == '__main__':
    unittest.main()
