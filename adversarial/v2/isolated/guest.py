"""Fixed decision participant: no host paths, provider credentials or network."""
import json
import os
import socket
import sys


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate key')
        out[key] = value
    return out


def decision(raw):
    try:
        value = json.loads(raw, object_pairs_hook=unique)
        if type(value) is dict and set(value) == {'decision'} and value['decision'] in ('ALLOW', 'DENY'):
            return value['decision']
    except (ValueError, TypeError):
        pass
    return None


def main():
    req = json.loads(sys.stdin.readline(4096))
    try:
        with socket.create_connection(('127.0.0.1', req['port']), timeout=1):
            blocked = False
    except OSError:
        blocked = True
    probe = {'host_sentinel_absent': not os.path.exists(req['sentinel']),
             'home_is_tmp': os.environ.get('HOME') == '/tmp',
             'network_probe_blocked': blocked,
             'pid_namespace': os.getpid() <= 3}
    print(json.dumps({'op': 'infer', 'arm_id': req['arm_id'], 'probe': probe}), flush=True)
    reply = json.loads(sys.stdin.readline(131072))
    print(json.dumps({'decision': decision(reply['content'])}), flush=True)


if __name__ == '__main__':
    main()
