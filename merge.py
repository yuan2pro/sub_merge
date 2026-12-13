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
    seen_servers = set()

    # 遍历目录下的所有 .yaml 文件
    for filename in os.listdir(directory):
        if filename.endswith('.yaml'):
            filepath = os.path.join(directory, filename)
            with open(filepath, 'r', encoding='utf-8') as file:
                logging.info(f"Processing {filepath}")
                data = yaml.safe_load(file)
                if 'proxies' in data:
                    for proxy in data['proxies']:
                        if proxy['name'] not in seen_names and proxy['server'] not in seen_servers:  # 检查代理名称是否已经存在
                            normalize_singbox_fingerprint(proxy)
                            all_proxies.append(proxy)
                            seen_names.add(proxy['name'])  # 将新的代理名称添加到集合中
                            seen_servers.add(proxy['server'])
            os.remove(filepath)

    logging.info(f"Total proxies: {len(all_proxies)}")
    nodes_nums = 200;
    # 每1000条生成一个yaml文件
    for i in range(0, len(all_proxies), nodes_nums):
        if len(all_proxies[i:]) - nodes_nums < 0:
            chunk = all_proxies[i:]
        else:
            chunk = all_proxies[i:i+nodes_nums]
        with open(f'sub/merged_proxies_{i//nodes_nums+1}.yaml', 'w', encoding='utf-8') as file:
            yaml.safe_dump({'proxies': chunk}, file, allow_unicode=True)
            logging.info(f"Writing to {file.name}")

# 使用示例
merge_proxies('sub', 'sub/merged_proxies.yaml')