import logging
import os

import yaml

# 日志输出
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(lineno)d - %(message)s')


def normalize_singbox_fingerprint(proxy):
    fingerprint = proxy.get('client-fingerprint')
    if isinstance(fingerprint, str) and fingerprint.lower() == 'unsafe':
        logging.warning(
            "Removing unsupported sing-box fingerprint 'unsafe' from proxy %r",
            proxy.get('name')
        )
        proxy.pop('client-fingerprint')


def merge_proxies(directory, output_file):
    all_proxies = []
    seen_names = set()  # 用于存储已经遇到的代理名称
    seen_endpoints = set()

    # 遍历目录下的所有 .yaml 文件
    for filename in os.listdir(directory):
        if filename.endswith('.yaml'):
            filepath = os.path.join(directory, filename)
            with open(filepath, 'r', encoding='utf-8') as file:
                logging.info(f"Processing {filepath}")
                data = yaml.safe_load(file)
                if 'proxies' in data:
                    for proxy in data['proxies']:
                        # Sing-box does not support Mihomo OpenVPN outbounds.
                        # Keep these nodes only in the Clash/Mihomo subscription.
                        if str(proxy.get('type', '')).lower() == 'openvpn':
                            continue
                        name = str(proxy.get('name', ''))
                        server = str(proxy.get('server', '')).strip()
                        port = str(proxy.get('port', '')).strip()
                        proxy_type = str(proxy.get('type', '')).strip()
                        endpoint_key = (proxy_type, server, port)
                        if not name or not server or not port or endpoint_key in seen_endpoints:
                            continue

                        normalized_name = name
                        suffix = 2
                        while normalized_name in seen_names:
                            normalized_name = f'{name}-{suffix}'
                            suffix += 1
                        proxy['name'] = normalized_name
                        normalize_singbox_fingerprint(proxy)
                        all_proxies.append(proxy)
                        seen_names.add(normalized_name)
                        seen_endpoints.add(endpoint_key)
            os.remove(filepath)

    logging.info(f"Total proxies: {len(all_proxies)}")
    nodes_nums = 200
    output_base, _ = os.path.splitext(output_file)
    # 每200条生成一个yaml文件
    for i in range(0, len(all_proxies), nodes_nums):
        if len(all_proxies[i:]) - nodes_nums < 0:
            chunk = all_proxies[i:]
        else:
            chunk = all_proxies[i:i+nodes_nums]
        chunk_output = f'{output_base}_{i//nodes_nums+1}.yaml'
        with open(chunk_output, 'w', encoding='utf-8') as file:
            yaml.safe_dump({'proxies': chunk}, file, allow_unicode=True)
            logging.info(f"Writing to {file.name}")

if __name__ == '__main__':
    merge_proxies('sub', 'sub/merged_proxies.yaml')