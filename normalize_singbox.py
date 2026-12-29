#!/usr/bin/env python3

import json
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

LEGACY_WIREGUARD_FIELDS = {
    'allowed_ips',
    'gso',
    'interface_name',
    'local_address',
    'network',
    'peer_public_key',
    'pre_shared_key',
    'private_key',
    'reserved',
    'server',
    'server_port',
    'system_interface',
    'workers',
}
# Preserve the legacy outbound's full-tunnel routing in the endpoint peer.
DEFAULT_ALLOWED_IPS = ['0.0.0.0/0', '::/0']


def migrate_wireguard_outbound(outbound):
    endpoint = {
        key: value
        for key, value in outbound.items()
        if key not in LEGACY_WIREGUARD_FIELDS
    }

    peer = {
        'address': outbound['server'],
        'port': outbound['server_port'],
        'public_key': outbound['peer_public_key'],
        'allowed_ips': outbound.get('allowed_ips', DEFAULT_ALLOWED_IPS),
    }
    for field in ('pre_shared_key', 'reserved', 'persistent_keepalive_interval'):
        if field in outbound:
            peer[field] = outbound[field]

    endpoint.update({
        'type': 'wireguard',
        'tag': outbound['tag'],
        'address': outbound['local_address'],
        'private_key': outbound['private_key'],
        'peers': [peer],
    })
    if 'system_interface' in outbound:
        endpoint['system'] = outbound['system_interface']
    if 'interface_name' in outbound:
        endpoint['name'] = outbound['interface_name']
    if 'workers' in outbound:
        endpoint['workers'] = outbound['workers']

    return endpoint


def normalize_fingerprints(value, context_tag=None):
    changed = False
    if isinstance(value, dict):
        context_tag = value.get('tag', context_tag)
        utls = value.get('utls')
        if isinstance(utls, dict) and str(utls.get('fingerprint', '')).lower() == 'unsafe':
            value.pop('utls')
            logging.warning("Removed unsupported uTLS fingerprint 'unsafe' from %r", context_tag)
            changed = True
        download_detour = value.pop('download_detour', None)
        if download_detour is not None:
            http_client = value.get('http_client')
            if isinstance(http_client, dict):
                http_client.setdefault('detour', download_detour)
            elif http_client is None:
                value['http_client'] = {'detour': download_detour}
            logging.warning("Migrated legacy download_detour to http_client.detour from %r", context_tag)
            changed = True
        for child in value.values():
            changed = normalize_fingerprints(child, context_tag) or changed
    elif isinstance(value, list):
        for child in value:
            changed = normalize_fingerprints(child, context_tag) or changed
    return changed


def normalize_config(config):
    outbounds = config.get('outbounds', [])
    wireguard_outbounds = [item for item in outbounds if item.get('type') == 'wireguard']
    changed = False
    for outbound in outbounds:
        if outbound.get('type') == 'hysteria' and 'password' in outbound:
            if 'auth_str' not in outbound:
                outbound['auth_str'] = outbound['password']
            outbound.pop('password')
            logging.warning("Migrated legacy Hysteria password from %r to auth_str", outbound.get('tag'))
            changed = True

    if wireguard_outbounds:
        config['outbounds'] = [item for item in outbounds if item.get('type') != 'wireguard']
        config.setdefault('endpoints', []).extend(
            migrate_wireguard_outbound(item) for item in wireguard_outbounds
        )
        logging.info('Migrated %d WireGuard outbound(s) to endpoints', len(wireguard_outbounds))
        changed = True

    route = config.get('route')
    if isinstance(route, dict) and 'default_domain_resolver' not in route:
        route['default_domain_resolver'] = 'localDns'
        changed = True

    fingerprints_changed = normalize_fingerprints(config)
    return changed or fingerprints_changed


def normalize_file(path):
    with path.open(encoding='utf-8') as file:
        config = json.load(file)
    changed = normalize_config(config)
    if changed:
        path.write_text(json.dumps(config, ensure_ascii=False, indent=4) + '\n', encoding='utf-8')
        logging.info('Updated %s', path)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f'Usage: {Path(sys.argv[0]).name} <config-or-directory>')
    target = Path(sys.argv[1])
    paths = sorted(target.glob('*.json')) if target.is_dir() else [target]
    for path in paths:
        normalize_file(path)


if __name__ == '__main__':
    main()
