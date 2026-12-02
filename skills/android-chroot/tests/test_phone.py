"""Synthetic behavior tests; never invoke Android or change real packages."""
import argparse
import contextlib
import copy
import io
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import phone
import ui_controls as ui
import app

IDENTITY = {'key': 'synthetic-device', 'build': 'test-build', 'model': 'test'}


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'record.json'
        self.state = {'test.default': 0, 'test.enabled': 1, 'test.disabled': 3}
        self.calls = []
        self.failure = None
        self.addCleanup(patch.stopall)
        patch.object(phone, 'device', return_value=IDENTITY).start()
        patch.object(phone, 'package_state', side_effect=lambda p, u: self.state[p]).start()
        patch.object(phone, 'android', side_effect=self.command).start()

    def command(self, *args, **kwargs):
        self.calls.append(args)
        name = args[-1]
        if name == self.failure:
            raise RuntimeError('synthetic failure')
        self.state[name] = {v: k for k, v in phone.STATES.items()}[args[1]]
        return ''

    def disable(self, *names):
        with contextlib.redirect_stdout(io.StringIO()):
            phone.disable(names, 0, self.path)

    def test_restore_preserves_default_explicit_and_preexisting_disabled(self):
        original = self.state.copy()
        self.disable(*self.state)
        self.assertEqual(set(self.state.values()), {3})
        phone.restore(self.path, 0)
        self.assertEqual(self.state, original)
        self.assertFalse(any(c[-1] == 'test.disabled' for c in self.calls))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        previous = len(self.calls)
        phone.restore(self.path, 0)
        self.assertEqual(len(self.calls), previous)

    def test_restore_all_enabled_modes(self):
        self.state = {f'test.state{i}': i for i in range(5)}
        original = self.state.copy()
        self.disable(*self.state)
        phone.restore(self.path, 0)
        self.assertEqual(self.state, original)

    def test_partial_failure_keeps_recoverable_journal(self):
        self.failure = 'test.enabled'
        with self.assertRaises(RuntimeError):
            self.disable('test.default', 'test.enabled', 'test.disabled')
        record = json.loads(self.path.read_text())
        self.assertTrue(record['entries']['test.enabled']['attempted'])
        self.assertFalse(record['entries']['test.disabled']['attempted'])
        self.failure = None
        phone.restore(self.path, 0)
        self.assertEqual(self.state['test.default'], 0)
        self.assertEqual(self.state['test.enabled'], 1)

    def test_completed_restore_does_not_undo_later_disable(self):
        self.disable('test.default')
        phone.restore(self.path, 0)
        for later in (3, 2):
            with self.subTest(later=later):
                self.state['test.default'] = later
                previous = len(self.calls)
                result = phone.restore(self.path, 0)
                self.assertEqual(self.state['test.default'], later)
                self.assertEqual(len(self.calls), previous)
                self.assertEqual(result['restored'], [])

    def test_partial_restore_retry_skips_completed_items(self):
        self.disable('test.default', 'test.enabled')
        self.failure = 'test.enabled'
        with self.assertRaises(RuntimeError):
            phone.restore(self.path, 0)
        record = json.loads(self.path.read_text())
        self.assertTrue(record['entries']['test.default']['restored'])
        self.assertNotIn('restored', record['entries']['test.enabled'])
        self.state['test.default'] = 3
        self.failure = None
        previous = len(self.calls)
        result = phone.restore(self.path, 0)
        self.assertEqual(self.state['test.default'], 3)
        self.assertEqual(self.state['test.enabled'], 1)
        self.assertEqual(result['restored'], ['test.enabled'])
        self.assertEqual([c[-1] for c in self.calls[previous:]], ['test.enabled'])

    def test_restore_via_symlink_updates_original_and_preserves_link(self):
        self.disable('test.default')
        link = self.path.with_name('link.json')
        link.symlink_to(self.path.name)
        result = phone.restore(link, 0)
        self.assertTrue(link.is_symlink())
        self.assertEqual(result['record'], str(self.path.resolve()))
        self.assertTrue(json.loads(self.path.read_text())['entries']['test.default']['restored'])
        self.state['test.default'] = 3
        previous = len(self.calls)
        phone.restore(self.path, 0)
        phone.restore(link, 0)
        self.assertEqual(self.state['test.default'], 3)
        self.assertEqual(len(self.calls), previous)

    def test_partial_restore_through_link_chain_can_resume_original(self):
        self.disable('test.default', 'test.enabled')
        link = self.path.with_name('link.json')
        link.symlink_to(self.path.name)
        chain = self.path.with_name('chain.json')
        chain.symlink_to(link.name)
        self.failure = 'test.enabled'
        with self.assertRaises(RuntimeError):
            phone.restore(chain, 0)
        self.assertTrue(link.is_symlink())
        self.assertTrue(chain.is_symlink())
        self.assertTrue(json.loads(self.path.read_text())['entries']['test.default']['restored'])
        self.state['test.default'] = 3
        self.failure = None
        phone.restore(self.path, 0)
        self.assertEqual(self.state['test.default'], 3)
        self.assertEqual(self.state['test.enabled'], 1)

    def test_broken_record_link_does_not_change_packages(self):
        link = self.path.with_name('broken.json')
        link.symlink_to('missing.json')
        with self.assertRaises(FileNotFoundError):
            phone.restore(link, 0)
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.calls, [])

    def test_other_device_cannot_restore(self):
        self.disable('test.default')
        with patch.object(phone, 'device', return_value={'key': 'other'}):
            with self.assertRaises(RuntimeError):
                phone.restore(self.path, 0)
        self.assertEqual(self.state['test.default'], 3)

    def test_other_user_cannot_restore(self):
        self.disable('test.default')
        with self.assertRaises(RuntimeError):
            phone.restore(self.path, 10)
        self.assertEqual(len(self.calls), 1)

    def test_later_state_change_is_not_overwritten(self):
        self.disable('test.default')
        self.state['test.default'] = 1
        with self.assertRaises(RuntimeError):
            phone.restore(self.path, 0)
        self.assertEqual(self.state['test.default'], 1)

    def test_existing_record_not_overwritten(self):
        self.path.write_text('keep')
        with self.assertRaises(FileExistsError):
            self.disable('test.default')
        self.assertEqual(self.path.read_text(), 'keep')
        self.assertEqual(self.calls, [])

    def test_component_and_shell_input_rejected(self):
        for value in ['test.app/Activity', 'test.app;id', '--user', '$(id)']:
            with self.assertRaises(RuntimeError):
                self.disable(value)
        self.assertEqual(self.calls, [])


class SnapshotTests(unittest.TestCase):
    def test_parse_per_user_states(self):
        raw = '''Packages:
  Package [test.app] (123):
    User 0: installed=true stopped=false hidden=false suspended=false enabled=0
    User 10: installed=true stopped=true hidden=false suspended=false enabled=3
  Package [test.other] (124):
    User 0: installed=false enabled=0
'''
        self.assertEqual(phone.parse_packages(raw, 0)['test.app']['enabled'], 0)
        self.assertEqual(phone.parse_packages(raw, 10)['test.app']['enabled'], 3)
        self.assertNotIn('test.other', phone.parse_packages(raw, 0))

    def test_hidden_system_package_never_overrides_current_state(self):
        raw = """Packages:
  Package [test.updated] (1):
    User 0: installed=true enabled=3 stopped=true hidden=false suspended=false
    User 10: installed=true enabled=1 stopped=false hidden=false suspended=false
Hidden system packages:
  Package [test.updated] (2):
    User 0: installed=true enabled=0 stopped=false hidden=false suspended=false
    User 10: installed=true enabled=0 stopped=false hidden=false suspended=false
  Package [test.hidden_only] (3):
    User 0: installed=true enabled=0
"""
        self.assertEqual(phone.parse_packages(raw, 0)['test.updated']['enabled'], 3)
        self.assertEqual(phone.parse_packages(raw, 10)['test.updated']['enabled'], 1)
        self.assertNotIn('test.hidden_only', phone.parse_packages(raw, 0))
        with patch.object(phone, 'android', return_value=raw):
            self.assertEqual(phone.package_state('test.updated', 0), 3)
        with patch.object(phone, 'android', return_value=raw), patch.object(phone, 'package_names', return_value={'test.updated'}):
            self.assertEqual(phone.packages(0)['test.updated']['enabled'], 3)

    def test_other_sections_and_missing_header_are_not_current_packages(self):
        raw = """Hidden system packages:
  Package [test.hidden] (1):
    User 0: installed=true enabled=0
Packages:
  Package [test.active] (2):
    User 0: installed=true enabled=3
Other section:
    User 0: installed=true enabled=0
  Package [test.other] (3):
    User 0: installed=true enabled=0
"""
        self.assertEqual(set(phone.parse_packages(raw, 0)), {'test.active'})
        self.assertEqual(phone.parse_packages(raw, 0)['test.active']['enabled'], 3)
        self.assertEqual(phone.parse_packages('  Package [test.unknown] (1):\n    User 0: installed=true enabled=0', 0), {})

    def test_reboot_and_stopped_do_not_imply_reenabled(self):
        before = {'kind': 'snapshot', 'device': IDENTITY, 'user': 0, 'boot_id': 'a',
                  'packages': {'test.app': {'enabled': 3, 'disabled': True, 'stopped': True}}}
        after = copy.deepcopy(before)
        after['boot_id'] = 'b'
        after['packages']['test.app']['stopped'] = False
        result = phone.compare(before, after)
        self.assertTrue(result['rebooted'])
        self.assertEqual(result['changed']['test.app']['after']['enabled'], 3)
        after['device'] = {'key': 'other', 'build': 'test'}
        with self.assertRaises(RuntimeError):
            phone.compare(before, after)

    def test_private_outputs_outside_repository(self):
        with self.assertRaises(RuntimeError):
            phone.private_path(Path(__file__).parent / 'private.json')

    def test_private_path_respects_xdg_state_home_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            xdg_root = Path(tmp) / 'xdg-state'
            fake_home = Path(tmp) / 'fake-home'
            with patch.dict(os.environ, {'XDG_STATE_HOME': str(xdg_root)}):
                path = phone.private_path()
                self.assertEqual(path.parent, xdg_root / 'android-chroot')
                self.assertTrue(path.parent.is_dir())

            for value in (None, ''):
                with self.subTest(xdg_state_home=value):
                    env = os.environ.copy()
                    if value is None:
                        env.pop('XDG_STATE_HOME', None)
                    else:
                        env['XDG_STATE_HOME'] = value
                    with patch.dict(os.environ, env, clear=True), patch.object(Path, 'home', return_value=fake_home):
                        self.assertEqual(phone.state_dir(), fake_home / '.local/state/android-chroot')
                        path = phone.private_path()
                        self.assertEqual(path.parent, fake_home / '.local/state/android-chroot')
                        self.assertTrue(path.parent.is_dir())


class CLITests(unittest.TestCase):
    def run_cli(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['phone.py', *argv]), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = phone.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_restore_missing_record_returns_2_without_creating_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing_parent = Path(tmp) / 'nonexistent' / 'nested'
            missing_record = missing_parent / 'record.json'
            code, stdout, stderr = self.run_cli('restore', '--user', '0', str(missing_record))
            self.assertEqual(code, 2)
            self.assertEqual(stdout, '')
            self.assertTrue(stderr.strip())
            self.assertFalse(missing_parent.exists())
            self.assertFalse(missing_parent.parent.exists())

    def test_negative_user_returns_2(self):
        code, stdout, stderr = self.run_cli('packages', '--user', '-1')
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertIn('non-negative', stderr)

    def test_doctor_cli_smoke(self):
        ok_result = {'identity': {'ok': True, 'value': 'uid=0'}}
        with patch.object(phone, 'doctor', return_value=ok_result):
            code, stdout, stderr = self.run_cli('doctor')
        self.assertEqual(code, 0)
        self.assertEqual(stderr, '')
        self.assertEqual(json.loads(stdout), ok_result)

        failing_result = {'identity': {'ok': True, 'value': 'uid=0'}, 'ui': {'ok': False, 'error': 'failed'}}
        with patch.object(phone, 'doctor', return_value=failing_result):
            code, stdout, stderr = self.run_cli('doctor')
        self.assertEqual(code, 1)
        self.assertEqual(stderr, '')
        self.assertEqual(json.loads(stdout), failing_result)

    def test_packages_cli_smoke(self):
        rows = {
            'test.a': {'enabled': 0, 'stopped': False, 'hidden': False, 'suspended': False, 'disabled': False},
            'test.b': {'enabled': 3, 'stopped': True, 'hidden': False, 'suspended': False, 'disabled': True},
        }
        with patch.object(phone, 'packages', return_value=rows):
            code, stdout, stderr = self.run_cli('packages', '--user', '0')
            self.assertEqual(code, 0)
            self.assertEqual(stderr, '')
            self.assertEqual(json.loads(stdout), rows)

            code, stdout, stderr = self.run_cli('packages', '--user', '0', 'test.a')
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(stdout), {'test.a': rows['test.a']})

            code, stdout, stderr = self.run_cli('packages', '--user', '0', 'test.missing')
            self.assertEqual(code, 2)
            self.assertEqual(stdout, '')
            self.assertTrue(stderr.strip())

    def test_compare_cli_smoke(self):
        before = {
            'schema': 1, 'kind': 'snapshot', 'device': IDENTITY, 'user': 0, 'boot_id': 'boot-a',
            'packages': {'test.app': {'enabled': 3, 'disabled': True, 'stopped': True}},
        }
        after = copy.deepcopy(before)
        after['boot_id'] = 'boot-b'
        after['packages']['test.app']['stopped'] = False
        with tempfile.TemporaryDirectory() as tmp:
            record_path = Path(tmp) / 'before.json'
            record_path.write_text(json.dumps(before))
            with patch.object(phone, 'device', return_value=IDENTITY), \
                    patch.object(phone, 'snapshot', return_value=after):
                code, stdout, stderr = self.run_cli('compare', '--user', '0', str(record_path))
        self.assertEqual(code, 0)
        self.assertEqual(stderr, '')
        payload = json.loads(stdout)
        self.assertTrue(payload['rebooted'])
        self.assertFalse(payload['build_changed'])
        self.assertEqual(payload['changed']['test.app']['after']['stopped'], False)


class AndroidShellTests(unittest.TestCase):
    SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/android-shell.sh'

    def test_help_flags_exit_zero_with_usage(self):
        for flag in ('--help', '-h'):
            with self.subTest(flag=flag):
                result = subprocess.run(['sh', str(self.SCRIPT), flag], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0)
                self.assertIn('Usage:', result.stdout)
                self.assertEqual(result.stderr, '')

    def test_missing_arguments_exit_2_with_stderr(self):
        result = subprocess.run(['sh', str(self.SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertTrue(result.stderr.strip())


XML = '''<hierarchy><node package="test.app" text="" enabled="true" clickable="true" bounds="[0,0][100,100]">
<node package="test.app" text="Settings" resource-id="test.app:id/settings" enabled="true" clickable="false" bounds="[10,10][60,40]"/>
<node password="true" text="secret" bounds="[0,0][30,20]"><node text="nested secret" bounds="[0,0][20,10]"/></node>
</node></hierarchy>'''


class UITests(unittest.TestCase):
    def setUp(self):
        self.rows = ui.controls(XML)
        self.args = argparse.Namespace(text='Settings', id='', exact=True,
                                       expect_text='Details', expect_id='', wait=0)

    def test_parent_click_target_and_password_exclusion(self):
        self.assertEqual(len(self.rows), 1)
        self.assertFalse(self.rows[0]['clickable'])
        self.assertEqual(self.rows[0]['tap_center'], [50, 50])

    def test_selection_inherits_container_state_only_for_its_own_labels(self):
        for state in ('selected', 'checked'):
            with self.subTest(state=state):
                xml = f'''<hierarchy><node package="test.app" {state}="true" bounds="[0,0][90,90]">
                <node package="test.app" text="Tab" bounds="[0,0][20,10]"/>
                <node package="test.app" clickable="true" text="More" bounds="[20,0][40,10]"/>
                <node package="test.app" checkable="true" text="Option" bounds="[40,0][60,10]"/>
                <node package="other.app" text="Embedded" bounds="[60,0][80,10]"/></node></hierarchy>'''
                states = {r['text']: r['selection_active'] for r in ui.controls(xml)}
                self.assertEqual(states, {'Tab': True, 'More': False, 'Option': False, 'Embedded': False})

    def test_select_active_tab_without_clickable_target_skips_tap(self):
        active = dict(self.rows[0], selection_active=True, tap_center=None)
        with patch.object(ui, 'android') as command, patch.object(ui, 'dump_controls', return_value=[active]):
            for original in ([active], self.rows):
                result = ui.tap(self.args, original, 'test.app', select=True)
                self.assertTrue(result['verified'])
                self.assertFalse(result['tap_sent'])
            command.assert_not_called()

    def test_select_verifies_one_matching_active_tab_in_requested_package(self):
        self.args.expect_text = ''
        active = dict(self.rows[0], selection_active=True, tap_center=None)
        other = dict(active, package='other.app')
        for after, verified in (([active], True), (self.rows, False), ([other], False), ([active, active], False)):
            with self.subTest(after=len(after), verified=verified), \
                    patch.object(ui, 'dump_controls', side_effect=[self.rows, after]), patch.object(ui, 'android') as command:
                result = ui.tap(self.args, self.rows, 'test.app', select=True)
                self.assertEqual(result['verified'], verified)
                command.assert_called_once_with('input', 'tap', 50, 50)

    def test_package_scoped_tap_rejects_foreign_touch_parent(self):
        rows = ui.controls(XML.replace('package="test.app"', 'package="other.app"', 1))
        with patch.object(ui, 'dump_controls', return_value=rows), patch.object(ui, 'android') as command:
            with self.assertRaisesRegex(RuntimeError, 'different package'):
                ui.tap(self.args, rows, 'test.app', select=True)
            command.assert_not_called()

    def test_disabled_clickable_parent_is_not_a_valid_fallback(self):
        rows = ui.controls(XML.replace('enabled="true" clickable="true"', 'enabled="false" clickable="true"'))
        self.assertTrue(rows[0]['enabled'])
        with self.assertRaises(RuntimeError):
            ui.unique_target(rows)

    def test_enabled_button_inside_disabled_container_can_be_clicked(self):
        xml = """<hierarchy><node enabled="false" clickable="false" bounds="[0,0][300,100]">
<node text="Settings" enabled="true" clickable="true" bounds="[0,0][100,100]"/>
</node></hierarchy>"""
        rows = ui.controls(xml)
        self.assertTrue(rows[0]['enabled'])
        self.assertTrue(rows[0]['clickable'])
        self.args.expect_text = ''
        with patch.object(ui, 'dump_controls', return_value=rows), patch.object(ui, 'android') as command:
            ui.tap(self.args, rows)
            command.assert_called_once_with('input', 'tap', 50, 50)

    def test_parent_center_over_other_button_never_sends_tap(self):
        for attrs in ('text="Delete"', '', 'password="true" text="private"', 'enabled="false" text="Delete"'):
            with self.subTest(blocker=attrs):
                xml = f"""<hierarchy><node enabled="true" clickable="true" bounds="[0,0][300,100]">
<node text="Open" enabled="true" clickable="false" bounds="[0,0][100,100]"/>
<node {attrs} clickable="true" bounds="[100,0][200,100]"/>
</node></hierarchy>"""
                rows = ui.controls(xml)
                selected = ui.matching(rows, 'Open', exact=True)
                self.args.text = 'Open'
                with patch.object(ui, 'dump_controls', return_value=rows), patch.object(ui, 'android') as command:
                    with self.assertRaises(RuntimeError):
                        ui.tap(self.args, selected)
                    command.assert_not_called()
                self.assertNotIn('private', str(rows))

    def test_nonoverlapping_sibling_does_not_block_parent_target(self):
        xml = """<hierarchy><node enabled="true" clickable="true" bounds="[0,0][300,100]">
<node text="Open" enabled="true" clickable="false" bounds="[0,0][100,100]"/>
<node text="Delete" enabled="true" clickable="true" bounds="[200,0][300,100]"/>
</node></hierarchy>"""
        target = ui.unique_target(ui.matching(ui.controls(xml), 'Open', exact=True))
        self.assertEqual(target['tap_center'], [150, 50])

    def test_disabled_clickable_ancestor_does_not_block_enabled_child_button(self):
        xml = """<hierarchy><node enabled="false" clickable="true" bounds="[0,0][300,100]">
<node text="Open" enabled="true" clickable="true" bounds="[0,0][100,100]"/>
</node></hierarchy>"""
        self.assertEqual(ui.unique_target(ui.controls(xml))['tap_center'], [50, 50])

    def test_long_clickable_sibling_blocks_parent_center(self):
        for attrs in ('enabled="true"', 'enabled="false"', 'enabled="true" password="true"'):
            with self.subTest(attrs=attrs):
                xml = f"""<hierarchy><node enabled="true" clickable="true" bounds="[0,0][300,100]">
<node text="Open" enabled="true" clickable="false" bounds="[0,0][100,100]"/>
<node {attrs} clickable="false" long-clickable="true" bounds="[100,0][200,100]"/>
</node></hierarchy>"""
                rows = ui.controls(xml)
                self.args.text = 'Open'
                with patch.object(ui, 'dump_controls', return_value=rows), patch.object(ui, 'android') as command:
                    with self.assertRaises(RuntimeError):
                        ui.tap(self.args, ui.matching(rows, 'Open', exact=True))
                    command.assert_not_called()

    def test_long_clickable_ancestor_is_not_skipped_for_outer_button(self):
        xml = """<hierarchy><node enabled="true" clickable="true" bounds="[0,0][300,100]">
<node enabled="true" clickable="false" long-clickable="true" bounds="[0,0][100,100]">
<node text="Open" enabled="true" clickable="false" bounds="[0,0][40,40]"/>
</node></node></hierarchy>"""
        with self.assertRaises(RuntimeError):
            ui.unique_target(ui.controls(xml))

    def test_long_clickable_label_does_not_fall_back_to_parent(self):
        xml = """<hierarchy><node enabled="true" clickable="true" bounds="[0,0][300,100]">
<node text="Open" enabled="true" clickable="false" long-clickable="true" bounds="[0,0][100,100]"/>
</node></hierarchy>"""
        rows = ui.controls(xml)
        with self.assertRaises(RuntimeError):
            ui.unique_target(rows)
        self.assertTrue(rows[0]['long_clickable'])

    def test_unknown_long_clickable_bounds_reject_tap(self):
        rows = ui.controls(XML.replace('</hierarchy>', '<node long-clickable="true"/></hierarchy>'))
        with self.assertRaises(RuntimeError):
            ui.unique_target(rows)

    def test_clickable_button_inside_long_clickable_container_is_valid(self):
        xml = """<hierarchy><node enabled="true" clickable="false" long-clickable="true" bounds="[0,0][300,100]">
<node text="Open" enabled="true" clickable="true" bounds="[0,0][100,100]"/>
</node></hierarchy>"""
        self.assertEqual(ui.unique_target(ui.controls(xml))['tap_center'], [50, 50])

    def test_own_center_over_overlapping_sibling_is_rejected(self):
        xml = """<hierarchy>
<node text="Open" enabled="true" clickable="true" bounds="[0,0][100,100]"/>
<node enabled="true" clickable="true" bounds="[20,20][80,80]"/>
</hierarchy>"""
        with self.assertRaises(RuntimeError):
            ui.unique_target(ui.matching(ui.controls(xml), 'Open', exact=True))

    def test_new_blocker_before_tap_is_rejected(self):
        fresh = ui.controls(XML.replace('</hierarchy>', '<node clickable="true" bounds="[40,40][60,60]"/></hierarchy>'))
        with patch.object(ui, 'dump_controls', return_value=fresh), patch.object(ui, 'android') as command:
            with self.assertRaises(RuntimeError):
                ui.tap(self.args, self.rows)
            command.assert_not_called()

    def test_disabled_button_keeps_own_clickable_flag_but_cannot_be_target(self):
        rows = ui.controls('<hierarchy><node text="Open" enabled="false" clickable="true" bounds="[0,0][100,100]"/></hierarchy>')
        self.assertFalse(rows[0]['enabled'])
        self.assertTrue(rows[0]['clickable'])
        with self.assertRaises(RuntimeError):
            ui.unique_target(rows)

    def test_clickable_with_unknown_bounds_prevents_guessing(self):
        rows = ui.controls(XML.replace('</hierarchy>', '<node clickable="true"/></hierarchy>'))
        with self.assertRaises(RuntimeError):
            ui.unique_target(rows)

    def test_ambiguous_match_sends_no_tap(self):
        with patch.object(ui, 'android') as command:
            with self.assertRaises(RuntimeError):
                ui.tap(self.args, self.rows * 2)
            command.assert_not_called()

    def test_moved_target_sends_no_tap(self):
        moved = copy.deepcopy(self.rows)
        moved[0]['tap_center'] = [100, 100]
        with patch.object(ui, 'dump_controls', return_value=moved), patch.object(ui, 'android') as command:
            with self.assertRaises(RuntimeError):
                ui.tap(self.args, self.rows)
            command.assert_not_called()

    def test_expected_existing_before_click_is_rejected(self):
        self.args.expect_text = 'Settings'
        with patch.object(ui, 'dump_controls', return_value=self.rows), patch.object(ui, 'android') as command:
            with self.assertRaises(RuntimeError):
                ui.tap(self.args, self.rows)
            command.assert_not_called()

    def test_click_once_and_verify_new_result(self):
        after = copy.deepcopy(self.rows)
        after[0]['text'] = 'Details'
        with patch.object(ui, 'dump_controls', side_effect=[self.rows, after]), patch.object(ui, 'android') as command:
            result = ui.tap(self.args, self.rows)
            self.assertTrue(result['verified'])
            command.assert_called_once_with('input', 'tap', 50, 50)

    def test_same_named_controls_in_other_packages_cannot_receive_or_verify_tap(self):
        other = dict(self.rows[0], package='other.app')
        expected_elsewhere = dict(other, text='Details')
        before = [self.rows[0], other, expected_elsewhere]
        selected = ui.matching(before, 'Settings', exact=True, package='test.app')
        with patch.object(ui, 'dump_controls', side_effect=[before, [expected_elsewhere]]), \
                patch.object(ui, 'android') as command:
            self.assertFalse(ui.tap(self.args, selected, 'test.app')['verified'])
            command.assert_called_once_with('input', 'tap', 50, 50)
        with patch.object(ui, 'dump_controls', return_value=[other]), patch.object(ui, 'android') as command:
            with self.assertRaises(RuntimeError):
                ui.tap(self.args, selected, 'test.app')
            command.assert_not_called()

    def test_incompatible_fast_reader_falls_back_to_fresh_system_xml(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root) / 'capture'
            directory.mkdir()
            def capture(program, *args, timeout):
                path = Path(args[-1])
                if program == 'env':
                    path.write_text('<partial')
                    raise RuntimeError('unsupported framework')
                self.assertEqual(program, 'uiautomator')
                self.assertFalse(path.exists())
                path.write_text(XML)
                return ''
            with patch.object(ui, 'fast_window_dex', return_value='/helper.dex'), \
                    patch.object(ui.tempfile, 'TemporaryDirectory') as temp, patch.object(ui, 'android', side_effect=capture):
                temp.return_value.__enter__.return_value = str(directory)
                self.assertEqual(ui.dump_controls(), self.rows)

    def test_failed_verification_never_retries_tap(self):
        with patch.object(ui, 'dump_controls', return_value=self.rows), patch.object(ui, 'android') as command:
            result = ui.tap(self.args, self.rows)
            self.assertFalse(result['verified'])
            command.assert_called_once()

    def test_no_expectation_does_not_claim_success(self):
        self.args.expect_text = ''
        with patch.object(ui, 'dump_controls', return_value=self.rows), patch.object(ui, 'android'):
            self.assertFalse(ui.tap(self.args, self.rows)['verified'])

    def test_dump_failure_after_tap_reports_sent_without_retry(self):
        with patch.object(ui, 'dump_controls', side_effect=[self.rows, RuntimeError('offline')]), patch.object(ui, 'android') as command:
            result = ui.tap(self.args, self.rows)
            self.assertTrue(result['tap_sent'])
            self.assertFalse(result['verified'])
            command.assert_called_once()


class AppFlowTests(unittest.TestCase):
    def test_open_resolves_launcher_for_current_user_even_without_profile(self):
        package = 'example.unlisted'
        args = argparse.Namespace(package=package, action='open', expect_text='', expect_id='')
        for component in (package + '/.First', package + '/some.other.Main'):
            def bridge(*argv):
                if argv[:2] == ('am', 'get-current-user'):
                    return '10'
                if argv[0] == 'cmd':
                    self.assertIn('10', [str(value) for value in argv])
                    self.assertEqual(argv[-2:], ('-p', package))
                    return 'priority=1\n' + component
                self.assertEqual(argv[0:2], ('am', 'start'))
                self.assertEqual(argv[argv.index('-n') + 1], component)
                return 'Status: ok'
            with self.subTest(component=component), patch.object(app, 'android', side_effect=bridge), \
                    patch.object(app, 'foreground', return_value=[{'user': 10, 'component': component}]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(app.run(args, {}), 0)

    def test_resolver_outside_package_is_never_launched(self):
        with patch.object(app, 'android', return_value='other.app/.Resolver') as command:
            with self.assertRaises(RuntimeError):
                app.launch('test.app', 0, {})
            self.assertEqual(command.call_count, 1)


class VibrationTests(unittest.TestCase):
    def test_android_command_environment_isolated_and_errors_propagate(self):
        script = Path(__file__).resolve().parents[3] / 'scripts/vibrate.sh'
        # Source in a shell with stubbed cmd/exec; never reach Android's vibrator.
        harness = """
cmd() {
    printf '%s|%s|%s|%s\\n' "${LD_LIBRARY_PATH-unset}" "${LD_PRELOAD-unset}" "${LD_AUDIT-unset}" "$*" >&3
    return 7
}
exec() { "$@"; }
export LD_LIBRARY_PATH=synthetic LD_PRELOAD=synthetic LD_AUDIT=synthetic
vibration_script="$1"\nset -- 125\n. "$vibration_script"
"""
        # Redirect FD 3 before the script can suppress stdout/stderr.
        result = subprocess.run(['bash', '-c', 'exec 3>&1\n' + harness, 'test', str(script)],
                                capture_output=True, text=True)
        self.assertEqual(result.stdout.strip(), 'unset|unset|unset|vibrator_manager synced -f oneshot 125')
        self.assertEqual(result.returncode, 7)


if __name__ == '__main__':
    unittest.main()
