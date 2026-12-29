import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

import mihomo_test
from merge import merge_proxies
from normalize_singbox import normalize_config


class NormalizeSingboxTests(unittest.TestCase):
    def test_migrates_legacy_hysteria_password_to_auth_str(self):
        config = {
            'outbounds': [{
                'type': 'hysteria',
                'tag': 'legacy-hysteria',
                'password': 'secret',
            }]
        }

        self.assertTrue(normalize_config(config))
        self.assertEqual(config['outbounds'][0]['auth_str'], 'secret')
        self.assertNotIn('password', config['outbounds'][0])

    def test_removes_duplicate_hysteria_password_without_changing_other_protocols(self):
        config = {
            'outbounds': [
                {
                    'type': 'hysteria',
                    'tag': 'hysteria',
                    'password': 'legacy',
                    'auth_str': 'current',
                },
                {'type': 'shadowsocks', 'password': 'ss-secret'},
                {'type': 'hysteria2', 'password': 'hy2-secret'},
            ]
        }

        self.assertTrue(normalize_config(config))
        self.assertEqual(config['outbounds'][0]['auth_str'], 'current')
        self.assertNotIn('password', config['outbounds'][0])
        self.assertEqual(config['outbounds'][1]['password'], 'ss-secret')
        self.assertEqual(config['outbounds'][2]['password'], 'hy2-secret')

    def test_merge_limits_each_yaml_to_500_nodes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir, 'source.yaml')
            output = Path(temp_dir, 'merged.yaml')
            proxies = [
                {
                    'name': f'node-{index}',
                    'server': f'192.0.2.{index % 255}',
                    'port': 1000 + index,
                    'type': 'vmess',
                }
                for index in range(501)
            ]
            source.write_text(yaml.safe_dump({'proxies': proxies}), encoding='utf-8')

            merge_proxies(temp_dir, str(output))

            chunks = [
                yaml.safe_load(path.read_text(encoding='utf-8'))['proxies']
                for path in sorted(Path(temp_dir).glob('merged_*.yaml'))
            ]
            self.assertEqual([len(chunk) for chunk in chunks], [500, 1])

    def test_parallel_filter_caps_mihomo_processes_at_ten(self):
        for file_count, expected_workers in ((3, 3), (12, 10)):
            with self.subTest(file_count=file_count), tempfile.TemporaryDirectory() as temp_dir:
                for index in range(file_count):
                    Path(temp_dir, f'input-{index}.yaml').touch()

                with patch('mihomo_test.ThreadPoolExecutor') as executor_class:
                    executor = executor_class.return_value.__enter__.return_value
                    executor.submit.return_value.result.return_value = True

                    result = mihomo_test.parallel_filter_proxies(temp_dir)

                executor_class.assert_called_once_with(max_workers=expected_workers)
                self.assertEqual(result, file_count)

    def test_http_client_migrates_back_to_download_detour(self):
        config = {'route': {'rule_set': [{
            'tag': 'geosite-cn',
            'http_client': {'detour': 'direct'},
        }]}}

        self.assertTrue(normalize_config(config))
        rule_set = config['route']['rule_set'][0]
        self.assertEqual(rule_set['download_detour'], 'direct')
        self.assertNotIn('http_client', rule_set)

    def test_template_uses_urltest_without_duplicate_load_balancing_group(self):
        template_path = Path(__file__).with_name('singbox.json')
        template = json.loads(template_path.read_text(encoding='utf-8'))
        outbounds = template['outbounds']
        auto_group = next(item for item in outbounds if item.get('tag') == '🗽 自动')
        selector = next(item for item in outbounds if item.get('tag') == '🚀 节点选择')

        self.assertEqual(auto_group['type'], 'urltest')
        self.assertIn('🗽 自动', selector['outbounds'])
        self.assertEqual(selector['default'], '🗽 自动')
        self.assertFalse(any(item.get('tag') == '⚖️ 负载均衡' for item in outbounds))


if __name__ == '__main__':
    unittest.main()
