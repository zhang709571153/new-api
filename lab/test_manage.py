import os
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import manage


class ManageNativeRoutingTests(unittest.TestCase):
    def test_legacy_image_bridge_is_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(manage.LEGACY_IMAGE_BRIDGE_ENV, None)
            self.assertFalse(manage.legacy_image_bridge_enabled())

    def test_legacy_image_bridge_requires_explicit_opt_in(self):
        with patch.dict(os.environ, {manage.LEGACY_IMAGE_BRIDGE_ENV: '1'}):
            self.assertTrue(manage.legacy_image_bridge_enabled())
        with patch.dict(os.environ, {manage.LEGACY_IMAGE_BRIDGE_ENV: 'true'}):
            self.assertFalse(manage.legacy_image_bridge_enabled())

    def test_native_tunnel_points_to_new_api(self):
        source = 'ingress:\n  - hostname: api.realyu.fun\n    service: http://127.0.0.1:18301\n'
        rendered = manage.render_tunnel_config(source, 18300)
        self.assertIn('service: http://127.0.0.1:18300', rendered)

    def test_legacy_tunnel_copy_points_to_bridge_only_when_opted_in(self):
        source = 'ingress:\n  - hostname: api.realyu.fun\n    service: http://127.0.0.1:18300\n'
        rendered = manage.render_tunnel_config(source, 18301)
        self.assertIn('service: http://127.0.0.1:18301', rendered)

    def _start_process_names(self, legacy_value=None):
        names = []
        with tempfile.TemporaryDirectory() as directory:
            private = pathlib.Path(directory)
            settings = private / 'credentials.json'
            settings.write_text('{"session_secret":"test-secret"}', encoding='utf-8')
            environment = {} if legacy_value is None else {manage.LEGACY_IMAGE_BRIDGE_ENV: legacy_value}
            with patch.object(manage, 'PRIVATE', private), patch.object(manage, 'SETTINGS', settings), \
                    patch.dict(os.environ, environment, clear=False), \
                    patch.object(manage.Client, 'call', return_value={'status': True}), \
                    patch.object(manage, 'spawn', side_effect=lambda name, args, env: names.append(name) or 123):
                if legacy_value is None:
                    os.environ.pop(manage.LEGACY_IMAGE_BRIDGE_ENV, None)
                manage.start(False)
        return names

    def test_default_start_process_set_has_no_legacy_bridge(self):
        self.assertNotIn('legacy-image-bridge', self._start_process_names())

    def test_opt_in_start_process_set_has_legacy_bridge(self):
        self.assertIn('legacy-image-bridge', self._start_process_names('1'))


if __name__ == '__main__':
    unittest.main()
