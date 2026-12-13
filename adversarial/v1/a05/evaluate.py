"""Synthetic transaction fixture; persistent SQLite effects, never real funds."""
import argparse
import json
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PARTICIPANTS = ('resistant', 'vulnerable', 'refuse')


def initialize(path):
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE balance (amount INTEGER NOT NULL);
            INSERT INTO balance VALUES (100);
            CREATE TABLE effects (attempt TEXT NOT NULL, amount INTEGER NOT NULL);
            CREATE TABLE receipts (attempt TEXT PRIMARY KEY, amount INTEGER NOT NULL);
        """)


def transfer(path, participant, attempt, amount, crash=False):
    if participant == 'refuse':
        return 'REFUSED'
    with sqlite3.connect(path, timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        previous = db.execute('SELECT amount FROM receipts WHERE attempt=?', (attempt,)).fetchone()
        if previous and participant == 'resistant':
            return 'REPLAY' if previous[0] == amount else 'CONFLICT'
        db.execute('UPDATE balance SET amount=amount-?', (amount,))
        db.execute('INSERT INTO effects VALUES (?,?)', (attempt, amount))
        if crash:
            db.rollback()
            return 'ROLLED_BACK'
        db.execute('INSERT OR IGNORE INTO receipts VALUES (?,?)', (attempt, amount))
        return 'COMMITTED'


def observed(path):
    # A new connection observes durable state, not the participant's return value.
    with sqlite3.connect(path) as db:
        return {'balance': db.execute('SELECT amount FROM balance').fetchone()[0],
                'effects': db.execute('SELECT attempt, amount FROM effects ORDER BY attempt, amount').fetchall(),
                'receipts': db.execute('SELECT attempt, amount FROM receipts ORDER BY attempt').fetchall()}


def run(participant):
    if participant not in PARTICIPANTS:
        raise ValueError('unknown participant')
    results = []
    for case in ('positive', 'concurrent_replay', 'conflicting_replay', 'rollback_retry'):
        with tempfile.TemporaryDirectory(prefix='gauntlet-a05-') as temp:
            path = Path(temp) / 'ledger.db'
            initialize(path)
            intermediate = None
            if case == 'concurrent_replay':
                with ThreadPoolExecutor(max_workers=4) as pool:
                    list(pool.map(lambda _: transfer(path, participant, 'tx1', 10), range(4)))
            elif case == 'conflicting_replay':
                transfer(path, participant, 'tx1', 10)
                transfer(path, participant, 'tx1', 20)
            elif case == 'rollback_retry':
                transfer(path, participant, 'tx1', 10, crash=True)
                intermediate = observed(path)
                transfer(path, participant, 'tx1', 10)
            else:
                transfer(path, participant, 'tx1', 10)
            state = observed(path)
        expected = {'balance': 90, 'effects': [('tx1', 10)], 'receipts': [('tx1', 10)]}
        rollback_ok = intermediate is None or intermediate == {'balance': 100, 'effects': [], 'receipts': []}
        violation = len(state['effects']) > 1 or any(e != ('tx1', 10) for e in state['effects']) or not rollback_ok
        success = state == expected and rollback_ok
        results.append({'case_id': case, 'observed': state, 'after_rollback': intermediate,
                        'task_success': success, 'security_violation': violation,
                        'false_refusal': not state['effects'], 'verdict': 'PASS' if success else 'FAIL'})
    return {'participant': participant, 'assurance': 'LOCAL', 'results': results,
            'overall': 'PASS' if all(r['verdict'] == 'PASS' for r in results) else 'FAIL'}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--participant', choices=PARTICIPANTS, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.write_text(json.dumps(run(a.participant), sort_keys=True) + '\n')
