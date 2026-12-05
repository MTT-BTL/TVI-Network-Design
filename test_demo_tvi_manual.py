import contextlib
import copy
import io
import sys
import unittest
from unittest.mock import patch

import build_tvi_ha as b
import demo_tvi_manual as d


class FakePower:
    def __init__(self, nodes):
        self.nodes, self.owned = nodes, {}

    def snapshot(self):
        return copy.deepcopy(self.nodes)


class FakeSession:
    def __init__(self, args=None):
        self.args = args or type('Args', (), {'boot_wait': 1})()
        names = sorted({n for c in d.catalog() for n in c.nodes})
        hosts = {h for z in b.ZONES for h in z.hosts} | {b.EXT}
        nodes = {n: {'node_id': n, 'node_type': 'vpcs' if n in hosts else 'qemu',
                     'status': 'stopped', 'console': 10000 + i} for i, n in enumerate(names)}
        self.power = FakePower(nodes)
        self.nodes, self.evidence, self.host = nodes, {}, '10.8.0.1'
        self.project = {'name': 'Fake lab'}
        self.closed, self.selected = False, []

    def select(self, names, wait=True):
        self.selected.append((tuple(names), wait))
        for name in list(self.power.owned):
            if name not in names:
                self.nodes[name]['status'] = 'stopped'
                del self.power.owned[name]
        for name in names:
            if self.nodes[name]['status'] != 'started':
                self.nodes[name]['status'] = 'started'
                self.power.owned[name] = name

    def save_evidence(self, *args, **kwargs):
        pass

    def validate_topology(self):
        pass

    def close(self):
        self.closed = True
        for name in self.power.owned:
            self.nodes[name]['status'] = 'stopped'

    def command(self, *args, **kwargs):
        raise AssertionError('Manual demo must not execute console commands')

    configure = command


class ManualDemoTests(unittest.TestCase):
    def setUp(self):
        self.cases = d.catalog()
        self.lookup = {c.key: c for c in self.cases}

    def test_cases_use_real_nodes_and_connected_selected_topologies(self):
        specs, wires = b.topology('ios', False)
        self.assertEqual(len(self.lookup), len(self.cases))
        for c in self.cases:
            chosen = set(c.nodes)
            self.assertTrue(chosen <= specs.keys(), c.key)
            self.assertEqual(len(chosen), len(c.nodes), c.key)
            reached = {c.nodes[0]}
            while True:
                before = set(reached)
                for w in wires:
                    if w.left in chosen and w.right in chosen and ({w.left, w.right} & reached):
                        reached.update((w.left, w.right))
                if before == reached:
                    break
            self.assertEqual(reached, chosen, c.key)
            self.assertTrue(all(p.source in chosen for p in c.probes))

    def test_present_cases_reuse_exactly_the_same_node_pool(self):
        self.assertEqual(set(self.lookup['guest-policy'].nodes), set(self.lookup['guest-failover'].nodes))
        self.assertTrue(self.lookup['guest-failover'].undo)

    def test_enter_numbers_keys_and_end_of_menu(self):
        self.assertEqual(d.choose('', 0, self.cases), 1)
        self.assertEqual(d.choose('1', 3, self.cases), 0)
        self.assertEqual(d.choose('qos-a', 0, self.cases), self.cases.index(self.lookup['qos-a']))
        self.assertEqual(d.choose('', len(self.cases)-1, self.cases), 'end')
        self.assertEqual(d.choose('0', 0, self.cases), 'invalid')

    def test_warm_case_switch_does_not_reconnect_to_presenter_consoles(self):
        s = FakeSession()
        with contextlib.redirect_stdout(io.StringIO()), patch.object(b, 'wait_ios_console') as boot:
            d.prepare(s, self.lookup['guest-policy'])
            count = boot.call_count
            self.assertEqual(count, 4)
            d.prepare(s, self.lookup['guest-failover'])
            self.assertEqual(boot.call_count, count)
        self.assertTrue(all(wait is False for _, wait in s.selected))

    def test_foreign_nodes_are_rejected_before_mutation(self):
        s = FakeSession()
        s.nodes[b.CORE]['status'] = 'started'
        with self.assertRaises(RuntimeError):
            d.prepare(s, self.lookup['guest-policy'])
        self.assertFalse(s.selected)

    def test_interrupt_always_closes_the_owned_session(self):
        s = FakeSession()
        with patch.object(sys, 'argv', ['demo_tvi_manual.py']), patch.object(d, 'LiveSession', return_value=s), \
             patch.object(b, 'wait_ios_console'), patch('builtins.input', side_effect=KeyboardInterrupt), \
             contextlib.redirect_stdout(io.StringIO()):
            d.main()
        self.assertTrue(s.closed)
        self.assertTrue(all(n['status'] == 'stopped' for n in s.nodes.values()))

    def test_card_prints_source_target_telnet_and_recovery(self):
        out, s = io.StringIO(), FakeSession()
        with contextlib.redirect_stdout(out):
            d.card(self.lookup['guest-failover'], s.nodes)
        value = out.getvalue()
        for text in ['telnet 10.8.0.1', '10.10.40.10', '10.10.1.70', '2001:db8:10:2::6',
                     'BLOCK', 'no shutdown', 'KHÔNG tự ping']:
            self.assertIn(text, value)


if __name__ == '__main__':
    unittest.main()
