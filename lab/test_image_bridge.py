import base64
import json
import http.client
import socket
import threading
import unittest
from http.server import ThreadingHTTPServer
from image_bridge import Handler, parse_image_events, responses_payload

def sse(*events):
    return b'\n\n'.join(b'data: ' + json.dumps(event).encode() for event in events)

class BridgeTests(unittest.TestCase):
    def test_image_survives_empty_completed_output(self):
        image = base64.b64encode(b'fixture-image').decode()
        done = {'type': 'response.output_item.done', 'item': {'type': 'image_generation_call', 'result': image}}
        images, usage = parse_image_events(sse(done, done,
            {'type': 'response.completed', 'response': {'status': 'completed', 'output': [], 'usage': {'total_tokens': 23}}}))
        self.assertEqual(images, [{'b64_json': image, 'revised_prompt': ''}])
        self.assertEqual(usage['total_tokens'], 23)

    def test_truncation_and_upstream_failure_are_not_success(self):
        for event in ({'type': 'response.failed'}, {'type': 'response.completed', 'response': {'status': 'completed'}}):
            with self.assertRaises(ValueError):
                parse_image_events(sse(event))

    def test_edit_preserves_image_and_explicit_zero(self):
        payload = responses_payload({'prompt': 'Edit this', 'model': 'gpt-image-2', 'output_compression': 0}, ['data:image/png;base64,eA=='])
        self.assertEqual(payload['tools'][0]['output_compression'], 0)
        self.assertEqual(payload['input'][0]['content'][1]['type'], 'input_image')
        self.assertFalse(payload['store'])

    def test_truncated_upload_is_rejected_before_upstream(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with socket.create_connection(server.server_address, timeout=3) as client:
                client.sendall(b'POST /v1/images/edits HTTP/1.1\r\nHost: localhost\r\nContent-Length: 10\r\nConnection: close\r\n\r\n{}')
                client.shutdown(socket.SHUT_WR)
                response = b''
                while chunk := client.recv(4096):
                    response += chunk
            self.assertIn(b'400 Bad Request', response)
            self.assertIn(b'Incomplete request body', response)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)

    def test_invalid_image_counts_rejected_before_upstream(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            for count in (0, -1, 129, 2**64, 1.5, True):
                with self.subTest(count=count):
                    client = http.client.HTTPConnection(*server.server_address, timeout=3)
                    client.request('POST', '/v1/images/generations', json.dumps({'prompt': 'test', 'n': count}),
                        {'Content-Type': 'application/json'})
                    response = client.getresponse()
                    self.assertEqual(response.status, 400)
                    self.assertIn(b'n must be an integer', response.read())
                    client.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)

if __name__ == '__main__':
    unittest.main()
