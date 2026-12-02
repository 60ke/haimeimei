"""Exercise the replica in an isolated two-output KDE session with public plugin samples."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    'test_backup_tools.py',
    'test_webdav.py',
    'test_settings_ui.py',
    'test_capture_tools.py',
    'test_capture_results.py',
    'test_paddle_recognize.py',
    'test_voice_options.py',
    'test_voice_insert.py',
    'tests/field_wayland.py',
    'tests/hotkeys_gui.py',
    'tests/translation_flow.py',
    'tests/records_gui.py',
    'tests/plugins_gui.py',
    'tests/plugin_choice_gui.py',
    'tests/plugin_translate_gui.py',
    'tests/services_gui.py',
    'tests/translation_picker_gui.py',
    'tests/speech_gui.py',
    'tests/recorder_wayland.py',
    'test_toolbar_preferences.py',
    'tests/ocr_wordbook_gui.py',
    'tests/proxy_policy.py',
    'tests/direction_gui.py',
    'tests/appearance_gui.py',
    'tests/history_image_gui.py',
    'tests/history_cards_gui.py',
    'tests/builtin_services_gui.py',
    'tests/provider_order_gui.py',
    'tests/vendor_credentials_backup.py',
    'tests/plugin_network_gui.py',
    'tests/plugin_glossary.py',
    'tests/plugin_result_gui.py',
    'tests/plugin_storage_socket.py',
    'tests/plugin_updates_gui.py',
    'tests/voice_hotkey_gui.py',
    'tests/multiple_results.py',
    'tests/feature_edges.py',
    'tests/cloud_ocr_regions.py',
    'tests/cloud_stream_gui.py',
    'tests/provider_prompts_gui.py',
    'tests/service_cards_gui.py',
    'tests/speech_service_page_gui.py',
    'tests/wordbook_service_page_gui.py',
    'tests/original_history_backup.py',
    'tests/original_plugin_backup.py',
    'tests/shortcut_recording_gui.py',
    'tests/selection_screens.py',
    'tests/provider_archive_interop.py',
    'tests/plugin_desktop_actions.py',
    'tests/plugin_legacy_packages.py',
    'tests/plugin_legacy_services.py',
    'tests/selection_wayland.py',
]
FIXTURES = {
    'tests/plugins_gui.py': ['MANGGO_OFFICIAL_TEST_PACKAGE'],
    'tests/plugin_network_gui.py': ['MANGGO_OFFICIAL_TEST_PACKAGE'],
    'tests/plugin_legacy_packages.py': ['MANGGO_POT_FIXTURE', 'MANGGO_BOB_FIXTURE'],
    'tests/plugin_legacy_services.py': ['MANGGO_POT_PREFIX'],
    'tests/selection_wayland.py': ['MANGGO_SELECTION_PRODUCER'],
}


def main():
    missing = sorted({key for keys in FIXTURES.values() for key in keys if not os.getenv(key)})
    if missing:
        sys.exit('Set fixture paths in ' + ', '.join(missing))
    if not os.getenv('MANGGO_TEST_X11_DISPLAY'):
        sys.exit('Run inside the isolated X11-backed KDE compositor')
    table = ['| 操作或用例 | 本机复跑 |', '|---|---|']
    passed = 0
    for case in CASES:
        with tempfile.TemporaryDirectory() as profile:
            env = dict(os.environ, QT_QPA_PLATFORM='wayland',
                       XDG_DATA_HOME=profile + '/data', XDG_CONFIG_HOME=profile + '/cfg')
            fonts = Path(profile, 'data/fonts')
            fonts.parent.mkdir()
            fonts.symlink_to(Path.home() / '.local/share/fonts', target_is_directory=True)
            args = [sys.executable, case] + [env[key] for key in FIXTURES.get(case, [])]
            log = Path(tempfile.gettempdir(), 'manggo-regression-' + Path(case).stem + '.log')
            with log.open('wb') as output:
                try:
                    proc = subprocess.run(args, env=env, cwd=ROOT, stdout=output,
                                          stderr=subprocess.STDOUT, timeout=180)
                    result = '通过' if proc.returncode == 0 else f'失败（退出码 {proc.returncode}）'
                except subprocess.TimeoutExpired:
                    result = '超时'
            passed += result == '通过'
            table.append(f'| {case} | {result} |')
            print(case, result, flush=True)
    summary = f'{passed}/{len(CASES)} 组通过'
    print(summary, flush=True)
    report = '# Kubuntu Wayland 集成复测\n\n' + summary + '\n\n' + '\n'.join(table) + '\n'
    (ROOT / 'evidence/regression.md').write_text(report)
    return int(passed != len(CASES))


if __name__ == '__main__':
    sys.exit(main())
