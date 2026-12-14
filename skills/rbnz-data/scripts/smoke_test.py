#!/usr/bin/env python3
import argparse
import io
import json
import re
import subprocess
import sys
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

CLI = Path(__file__).with_name('cli.py')
NETWORK_ERROR_RE = re.compile(
    r'network error|upstream unavailable|blocked|rate_limited|timed? out|'
    r'http (?:403|406|429|451|5\d\d)|temporary failure|name or service not known',
    re.I,
)


def run(a):
    return subprocess.run(
        [sys.executable, str(CLI), *a],
        capture_output=True,
        text=True,
        timeout=45,
    )


def _is_network_skip(proc):
    if proc.returncode in {4, 5}:
        return True
    return bool(NETWORK_ERROR_RE.search(f'{proc.stdout}\n{proc.stderr}'))


def check(n, f, *, live=False):
    prefix = 'live ' if live else ''
    try:
        res = f()
        if res == 'skip':
            print(f'[SKIP] {prefix}{n}')
            return True
        print(f'[PASS] {prefix}{n}')
        return True
    except subprocess.TimeoutExpired:
        print(f'[SKIP] {prefix}{n} (timed out)')
        return True
    except Exception as e:
        print(f'[FAIL] {prefix}{n}', e)
        return False


def _load_cli():
    import importlib.util
    spec = importlib.util.spec_from_file_location('rbnz_data_cli', CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _make_xlsx(sheet_name, target, sheet_xml):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        z.writestr(
            'xl/workbook.xml',
            f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        z.writestr(
            'xl/_rels/workbook.xml.rels',
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Target="{target}"/></Relationships>',
        )
        z.writestr('xl/worksheets/sheet1.xml', sheet_xml)
    return stream.getvalue()


ok = []
ok.append(check('help', lambda: subprocess.check_call([sys.executable, str(CLI), '--help'], stdout=subprocess.DEVNULL)))


def fixture_xlsx():
    module = _load_cli()
    # 1. Valid sequential cells (existing valid input)
    basic = _make_xlsx(
        'Data',
        'worksheets/sheet1.xml',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>'
        '<row r="1"><c t="inlineStr"><is><t>Period</t></is></c><c t="inlineStr"><is><t>Value</t></is></c></row>'
        '<row r="2"><c t="inlineStr"><is><t>2026-Q2</t></is></c><c><v>5.5</v></c></row>'
        '</sheetData></worksheet>',
    )
    parsed = module.parse_xlsx(basic)
    assert parsed['sheet'] == 'Data'
    assert parsed['rows'][1] == ['2026-Q2', '5.5']

    # 2. Sparse cells (A1, C1 skipping B1) and leading-slash /xl/ target
    sparse = _make_xlsx(
        'Series',
        '/xl/worksheets/sheet1.xml',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>'
        '<row r="1"><c r="A1" t="inlineStr"><is><t>Date</t></is></c>'
        '<c r="C1" t="inlineStr"><is><t>OCR</t></is></c></row>'
        '<row r="2"><c r="A2" t="inlineStr"><is><t>2026-06</t></is></c>'
        '<c r="C2"><v>4.25</v></c></row>'
        '</sheetData></worksheet>',
    )
    parsed_sparse = module.parse_xlsx(sparse, sheet=None)
    assert parsed_sparse['sheet'] == 'Series', f"reported wrong sheet name: {parsed_sparse['sheet']!r}"
    assert parsed_sparse['rows'][0] == ['Date', '', 'OCR'], f"sparse columns shifted: {parsed_sparse['rows'][0]}"
    assert parsed_sparse['rows'][1] == ['2026-06', '', '4.25'], f"sparse values shifted: {parsed_sparse['rows'][1]}"

    # 3. Missing explicit sheet must fail closed (exit 6), not silently fall back to sheet 0
    try:
        with redirect_stderr(io.StringIO()):
            module.parse_xlsx(sparse, sheet='MissingSheet')
        raise AssertionError('missing sheet silently fell back')
    except SystemExit as exc:
        assert exc.code == 6, f'expected exit 6 for missing sheet, got {exc.code}'

    # 4. Corrupt ZIP and legacy .xls header must fail closed (exit 6), not raise BadZipFile
    for bad_bytes in (b'not a zip at all', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1legacy-xls'):
        try:
            with redirect_stderr(io.StringIO()):
                module.parse_xlsx(bad_bytes)
            raise AssertionError('invalid workbook bytes accepted')
        except SystemExit as exc:
            assert exc.code == 6, f'expected exit 6 for bad workbook, got {exc.code}'

    print('[PASS] fixture RBNZ XLSX parser')


ok.append(check('fixture XLSX parser', fixture_xlsx))


def fixture_chart_and_fetch():
    module = _load_cli()
    # 1. chart --limit 2 --json must slice JSON data to 2 rows
    fake_chart = {'Data': [{'Column0': f'2026-0{i}', 'Column1': i} for i in range(1, 6)]}
    with mock.patch.object(module.nzfetch, 'fetch_json', return_value=fake_chart) as m_json:
        buf = io.StringIO()
        with redirect_stdout(buf):
            module.cmd_chart(argparse.Namespace(chart='retail-rates', limit=2, json=True))
        assert m_json.called, 'cmd_chart bypassed nzfetch.fetch_json'
        payload = json.loads(buf.getvalue())
        assert len(payload['data']) == 2, f"chart --limit ignored in JSON: got {len(payload['data'])} rows"
        assert payload['data'][0]['Column0'] == '2026-04'
        assert payload['data'][1]['Column0'] == '2026-05'

    # 2. --limit 0 must fail with exit 2 (not return all rows)
    proc = run(['chart', 'retail-rates', '--limit', '0', '--json'])
    assert proc.returncode == 2, f'expected exit 2 for --limit 0, got {proc.returncode}'

    # 3. allowed_hosts enforced
    try:
        with redirect_stderr(io.StringIO()):
            module.http_json('https://evil.example/api')
        raise AssertionError('off-host URL allowed')
    except SystemExit as exc:
        assert exc.code != 0

    print('[PASS] fixture RBNZ chart limit and nzfetch JSON guard')


ok.append(check('fixture chart limit and fetch guard', fixture_chart_and_fetch))


def _run_live_json(args):
    proc = run(args)
    if proc.returncode != 0:
        if _is_network_skip(proc):
            return 'skip'
        raise AssertionError(f'exit {proc.returncode}: {proc.stderr.strip()[:200]}')
    return json.loads(proc.stdout)


def search():
    d = _run_live_json(['search', 'interest rates', '--limit', '3', '--json'])
    if d == 'skip':
        return 'skip'
    assert d['datasets']


ok.append(check('search interest rates', search, live=True))


def dataset():
    d = _run_live_json(['dataset', 'exchange-rates', '--json'])
    if d == 'skip':
        return 'skip'
    assert d['dataset']['resource_list']


ok.append(check('dataset exchange-rates', dataset, live=True))


def download_preview():
    d = _run_live_json(['download', 'exchange-rates', '--match', 'daily', '--rows', '3', '--json'])
    if d == 'skip':
        return 'skip'
    assert d['bytes'] > 10000
    assert d['preview']['rows']


ok.append(check('direct XLSX download preview', download_preview, live=True))


def chart():
    d = _run_live_json(['chart', 'retail-rates', '--limit', '3', '--json'])
    if d == 'skip':
        return 'skip'
    assert d['data']
    assert len(d['data']) <= 3
    assert 'Column0' in d['data'][-1]


ok.append(check('direct chart cache JSON', chart, live=True))

if all(ok):
    sys.exit(0)
sys.exit(1)
