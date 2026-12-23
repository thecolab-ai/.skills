#!/usr/bin/env python3
"""Deterministic CLI, parser, caching and provenance contracts."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / 'scripts'))
sys.path.insert(0, str(SKILL_DIR.parents[1] / 'lib'))
import cli
from contract_test import run_contract_test

FIXTURES = SKILL_DIR / 'tests' / 'fixtures'


def fixture(name):
    return (FIXTURES / name).read_text(encoding='utf-8')


class FixtureTests(unittest.TestCase):
    def test_csv_shape_and_repeated_vessel(self):
        rows, latest = cli.parse_arrivals(fixture('arrivals.csv'))
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({r['vessel'] for r in rows}), 2)
        self.assertEqual(rows[0]['arrival'], '2026-10-08T09:00+13:00')
        self.assertEqual(rows[0]['receivals_start'], 'Refer to Line')
        self.assertIsNone(latest)

    def test_auckland_turns_midnight_and_latest_data(self):
        rows, latest = cli.parse_trucks(fixture('trucks.html'))
        self.assertEqual([r['turn_seconds'] for r in rows], [667, 189])
        self.assertEqual(rows[0]['observed_at'], '2026-10-07T23:58+13:00')
        self.assertEqual(latest, '2026-10-08T00:01+13:00')

    def test_auckland_whole_minutes_have_no_seconds(self):
        # Live page on 23 Dec 2026 said "is 19 min" with no seconds part.
        text = fixture('trucks.html').replace('is 11 min 7 sec', 'is 19 min')
        self.assertEqual(cli.parse_trucks(text)[0][0]['turn_seconds'], 1140)
        with self.assertRaises(cli.SkillError):
            cli.parse_trucks(fixture('trucks.html').replace('is 11 min 7 sec', 'is '))

    def test_tauranga_expected_table_only(self):
        rows, latest = cli.parse_tauranga_arrivals(fixture('tauranga.html'))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['agent'], 'Example & Co')
        self.assertEqual(rows[0]['arrival'], '2026-10-09T08:30+13:00')
        self.assertEqual(latest, '2026-10-08T12:34+13:00')

    def test_tauranga_queue_is_not_turn_seconds(self):
        rows, latest = cli.parse_tauranga_queue(fixture('tauranga-queue.html'))
        self.assertEqual(rows[0]['queue_trucks'], 7)
        self.assertNotIn('turn_seconds', rows[0])
        self.assertEqual(latest, rows[0]['observed_at'])

    def test_tauranga_queue_singular_truck(self):
        # Live page on 8 Nov 2026 said "Current road queue is: 0 truck" (singular, empty next train).
        for count in ('0', '1'):
            source = fixture('tauranga-queue.html').replace('7 trucks', count + ' truck').replace('EX99', '')
            rows, _ = cli.parse_tauranga_queue(source)
            self.assertEqual(rows[0]['queue_trucks'], int(count))
        with self.assertRaises(cli.SkillError):
            cli.parse_tauranga_queue(fixture('tauranga-queue.html').replace('7 trucks', '7 trucksX'))

    def test_marlborough_nested_rows(self):
        source = fixture('marlborough.html')
        rows, latest = cli.parse_marlborough_arrivals(source)
        self.assertEqual([r['vessel'] for r in rows], ['EXAMPLE LINER', 'SAMPLE YACHT'])  # Not the departed ship.
        self.assertEqual((rows[0]['arrival'], rows[0]['departs']), ('2026-12-29T06:00+13:00', '2026-12-29T17:00+13:00'))
        self.assertEqual((rows[0]['imo'], rows[0]['agent'], rows[0]['passengers'], rows[0]['next_port']),
                         ('0000001', 'Example & Co', 1250, 'Wellington'))
        self.assertEqual(latest, '2026-12-22T15:48+13:00')
        # A date without a clock time stays a date; an impossible order is flagged.
        self.assertEqual(rows[1]['arrival'], '2027-01-12')
        self.assertIsNone(rows[1]['passengers'])
        self.assertIn('before the arrival', rows[1]['caveat'])
        self.assertNotIn('caveat', rows[0])
        args = cli.build_parser().parse_args(['arrivals', '--port', 'marlborough', '--from', '2027-01-12', '--to', '2027-01-12'])
        self.assertEqual([r['vessel'] for r in cli.filter_records(rows, args, 'arrival')], ['SAMPLE YACHT'])
        for broken in (source.replace('Arrival ETA</th>', 'ETA</th>'), source.replace('Last updated', 'Updated'),
                       source.replace('id="show-in-port"', 'id="in-port"'), source.replace('Tue, 29 Dec 2026, 06:00', 'soon'),
                       source.replace('class="preview-row', 'class="vessel-row')):
            with self.assertRaises(cli.SkillError):
                cli.parse_marlborough_arrivals(broken)

    def test_bluff_expected_tables_only(self):
        source = fixture('bluff.html')
        clock = type('Clock', (cli.datetime,), {'now': classmethod(lambda cls, tz=None: cls(2026, 12, 22, 16, 0, tzinfo=tz))})
        with patch.object(cli, 'datetime', clock):
            rows, latest = cli.parse_bluff_arrivals(source)
        # In-port and departed ships are left out, and a cruise ship in both tables counts once.
        self.assertEqual([r['vessel'] for r in rows], ['Example Boxship', 'Example Cruiser', 'Example Explorer'])
        self.assertEqual(rows[0]['arrival'], '2026-12-23T01:30+13:00')
        self.assertEqual((rows[2]['arrival'], rows[2]['departs']), ('2026-12-26', None))
        self.assertEqual(latest, '2026-12-22T15:16+13:00')
        # The page gives no year: read in January, a December update belongs to last year.
        january = type('Clock', (cli.datetime,), {'now': classmethod(lambda cls, tz=None: cls(2027, 1, 3, 9, 0, tzinfo=tz))})
        with patch.object(cli, 'datetime', january):
            self.assertEqual(cli.parse_bluff_arrivals(source)[1], '2026-12-22T15:16+13:00')
        # Regression: a page left alone for a year looked freshly updated again.
        later = type('Clock', (cli.datetime,), {'now': classmethod(lambda cls, tz=None: cls(2027, 12, 22, 17, 0, tzinfo=tz))})
        with patch.object(cli, 'datetime', later):
            self.assertEqual(cli.parse_bluff_arrivals(source)[1], '2026-12-22T15:16+13:00')
            self.assertTrue(cli.dated({'meta': {'latest_data': '2026-12-22T15:16+13:00'}}, 'bluff')['warnings'][0].startswith('stale:'))
            stamp = cli.re.match('(.*)/(.*)', '03:16pm/22 Dec')
            for days, known in ((['2026-12-26', '2027-03-01'], '2026-12-22T15:16+13:00'), (['2027-12-23'], '2027-12-22T15:16+13:00'),
                                (['2027-07-01'], None), ([], None),
                                # Regression: an old page with a cruise booked a year ahead took the later year.
                                (['2026-12-23', '2027-12-22'], None)):
                self.assertEqual(cli.bluff_update(stamp, days), known, days)
            self.assertEqual(cli.bluff_update(cli.re.match('(.*)/(.*)', '03:16pm/29 Feb'), ['2024-03-02']), '2024-02-29T15:16+13:00')
        self.assertIn('may be out of date', cli.dated({'meta': {}}, 'bluff')['warnings'][0])
        for broken in (source.replace('<h2 class="h2 pb-5">Ships for arrival', '<h2>Arriving'), source.replace('Last modified at', ''),
                       source.replace('Time Etd', 'ETD'), source.replace('23 Dec 26', 'tomorrow'),
                       source.replace('<td class="p-5">EX001</td>', '')):
            with self.assertRaises(cli.SkillError):
                cli.parse_bluff_arrivals(broken)

    def test_new_ports_stale_schedule_and_no_truck_data(self):
        def run(*argv):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = cli.main([*argv, '--json'])
            return status, json.loads(out.getvalue())
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, patch.object(cli, 'CACHE_DIR', Path(temporary)), \
                patch.object(cli, 'check_robots'), \
                patch.object(cli, 'fetch_text', return_value=fixture('marlborough.html').replace('2026 at', '2020 at')) as fetch:
            status, payload = run('arrivals', '--port', 'marlborough')
            self.assertEqual(status, 0)
            self.assertTrue(payload['meta']['warnings'][0].startswith('stale:'))
            status, payload = run('summary', '--port', 'marlborough')
            self.assertEqual([r['kind'] for r in payload['results']], ['expected_arrivals'])
            self.assertTrue(payload['meta']['warnings'][0].startswith('stale:'))
            fetch.reset_mock()
            for port in ('marlborough', 'bluff'):
                status, payload = run('truck-turns', '--port', port)
                self.assertEqual((status, payload['results']), (7, []))
                self.assertIn('No truck data', payload['error']['message'])
            fetch.assert_not_called()

    def test_schema_failures_are_not_empty_successes(self):
        for parser, source in [(cli.parse_arrivals, 'Vessel,Arrival\n'),
                               (cli.parse_trucks, '<html>No metrics</html>'),
                               (cli.parse_tauranga_arrivals, '<table></table>'),
                               (cli.parse_tauranga_queue, '<html>No queue</html>')]:
            with self.assertRaises(cli.SkillError) as exc:
                parser(source)
            self.assertEqual(exc.exception.code, 6)
        with self.assertRaises(cli.SkillError):
            cli.parse_arrivals(fixture('arrivals.csv').replace('8 Oct 2026 09:00', 'bad date'))

    def test_inclusive_date_and_vessel_filters(self):
        args = cli.build_parser().parse_args(['arrivals', '--from', '2026-10-08', '--to', '2026-10-09', '--vessel', 'explorer'])
        rows, _ = cli.parse_arrivals(fixture('arrivals.csv'))
        self.assertEqual(len(cli.filter_records(rows, args, 'arrival')), 2)
        args = cli.build_parser().parse_args(['truck-turns', '--from', '2026-10-08', '--to', '2026-10-08'])
        rows, _ = cli.parse_trucks(fixture('trucks.html'))
        self.assertEqual(len(cli.filter_records(rows, args, 'observed_at')), 1)
        args.start = cli.date_arg('2030-01-01')
        self.assertEqual(cli.filter_records(rows, args, 'observed_at'), [])

    def test_json_input_errors(self):
        for argv in [['arrivals', '--from', '2026-99-08'], ['truck-turns', '--from', '2026-10-09', '--to', '2026-10-08'],
                     ['arrivals', '--max-age', '-1'], ['arrivals', '--max-age', '3601'], ['unknown']]:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = cli.main(argv + ['--json'])
            payload = json.loads(out.getvalue())
            self.assertEqual(status, 2)
            self.assertEqual(payload['error']['type'], 'invalid_input')
            self.assertEqual(payload['results'], [])
            self.assertTrue(payload['meta']['retrieved_at'].endswith('Z'))

    def test_corrupt_cached_arrival_returns_json_schema_error(self):
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, patch.object(cli, 'CACHE_DIR', Path(temporary)):
            rows, _ = cli.parse_arrivals(fixture('arrivals.csv'))
            rows[0]['arrival'] = 'corrupt cached date'
            payload = cli.result_envelope(rows, cli.provenance(*cli.FEEDS['auckland', 'arrivals']))
            cli.write_cache(Path(temporary) / 'auckland-arrivals.json', payload)
            out = io.StringIO()
            with patch.object(cli, 'fetch_text') as fetch, contextlib.redirect_stdout(out):
                status = cli.main(['arrivals', '--from', '2026-10-08', '--json'])
            fetch.assert_not_called()
        error = json.loads(out.getvalue())
        self.assertEqual(status, 6)
        self.assertEqual(error['error']['type'], 'schema_failure')
        self.assertIn('arrival', error['error']['message'])
        self.assertEqual(error['results'], [])

    def test_cache_preserves_timestamp_and_expires(self):
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary:
            path = Path(temporary) / 'cache.json'
            payload = cli.result_envelope([{'synthetic': True}], cli.provenance(*cli.FEEDS['auckland', 'arrivals']))
            cli.write_cache(path, payload)
            self.assertEqual(cli.read_cache(path, 300), payload)
            self.assertIsNone(cli.read_cache(path, 0))
            payload['meta']['retrieved_at'] = '2000-01-01T00:00:00Z'
            cli.write_cache(path, payload)
            self.assertIsNone(cli.read_cache(path, 300))
            path.write_text('{bad json')
            self.assertIsNone(cli.read_cache(path, 300))

    def test_refresh_and_block_do_not_return_stale_data(self):
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, patch.object(cli, 'CACHE_DIR', Path(temporary)):
            with patch.object(cli, 'check_robots'), patch.object(cli, 'fetch_text', return_value=fixture('arrivals.csv')) as fetch:
                first = cli.load_feed('auckland', 'arrivals', 300)
                second = cli.load_feed('auckland', 'arrivals', 300)
                self.assertEqual(first, second)
                self.assertEqual(fetch.call_count, 1)
            with patch.object(cli, 'check_robots'), patch.object(cli, 'fetch_text', side_effect=cli.SkillError('network error', 5)):
                with self.assertRaises(cli.SkillError):
                    cli.load_feed('auckland', 'arrivals', 0)

    def test_robots_disallow(self):
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, patch.object(cli, 'CACHE_DIR', Path(temporary)), \
                patch.object(cli, 'fetch_text', return_value='User-agent: *\nDisallow: /operations/\n'):
            with self.assertRaises(cli.SkillError) as exc:
                cli.check_robots(cli.FEEDS['auckland', 'arrivals'][0])
            self.assertEqual(exc.exception.code, 4)

    def test_missing_robots_allows_and_caches_policy(self):
        url = cli.FEEDS['auckland', 'arrivals'][0]
        robots_url = 'https://poal.co.nz/robots.txt'
        failure = cli.nzfetch.FetchError('HTTP 404')
        failure.__cause__ = HTTPError(robots_url, 404, 'Not Found', {}, None)
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, patch.object(cli, 'CACHE_DIR', Path(temporary)), \
                patch.object(cli.nzfetch, 'fetch_text', side_effect=failure) as fetch:
            cli.check_robots(url)
            cli.check_robots(url)
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.args[0], robots_url)
            cached = cli.read_cache(Path(temporary) / 'poal.co.nz-robots.json', 86400)
            self.assertEqual(cached['results'], [''])

    def test_other_robots_failures_and_missing_feeds_remain_errors(self):
        url = cli.FEEDS['auckland', 'arrivals'][0]
        failures = [cli.nzfetch.FetchError('network error'), cli.nzfetch.Blocked('blocked'),
                    cli.nzfetch.RateLimited('limited', retry_after='60')]
        for code in (401, 500):
            failure = cli.nzfetch.FetchError(f'HTTP {code}')
            failure.__cause__ = HTTPError('https://poal.co.nz/robots.txt', code, 'Error', {}, None)
            failures.append(failure)
        for failure in failures:
            with self.subTest(failure=str(failure)), tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, \
                    patch.object(cli, 'CACHE_DIR', Path(temporary)), \
                    patch.object(cli.nzfetch, 'fetch_text', side_effect=failure):
                with self.assertRaises(cli.SkillError):
                    cli.check_robots(url)
                self.assertEqual(list(Path(temporary).iterdir()), [])
        failure = cli.nzfetch.FetchError('HTTP 404')
        failure.__cause__ = HTTPError(url, 404, 'Not Found', {}, None)
        with patch.object(cli.nzfetch, 'fetch_text', side_effect=failure):
            with self.assertRaises(cli.SkillError) as exc:
                cli.fetch_text(url)
        self.assertEqual(exc.exception.code, 5)

    def test_mixed_summary_provenance(self):
        def feed(port, command, age):
            parser, name = (cli.parse_arrivals, 'arrivals.csv') if command == 'arrivals' else (cli.parse_trucks, 'trucks.html')
            rows, latest = parser(fixture(name))
            return cli.result_envelope(rows, cli.provenance(*cli.FEEDS[port, command], latest_data=latest))
        with patch.object(cli, 'load_feed', side_effect=feed):
            payload = cli.execute(cli.build_parser().parse_args(['summary']))
        self.assertEqual(payload['results'][0]['vessel_calls'], 3)
        self.assertEqual(payload['results'][0]['distinct_vessels'], 2)
        self.assertNotEqual(payload['results'][0]['source_url'], payload['results'][1]['source_url'])
        self.assertEqual(payload['results'][1]['latest_data'], '2026-10-08T00:01+13:00')

    def test_rate_limit_retry_after(self):
        with patch.object(cli.nzfetch, 'fetch_text', side_effect=cli.nzfetch.RateLimited('limited', retry_after='60')):
            with self.assertRaises(cli.SkillError) as exc:
                cli.fetch_text(cli.FEEDS['auckland', 'arrivals'][0])
        self.assertEqual(exc.exception.code, 4)
        self.assertEqual(exc.exception.retry_after, '60')

    def test_summary_upstream_error_provenance(self):
        with tempfile.TemporaryDirectory(dir=FIXTURES) as temporary, patch.object(cli, 'CACHE_DIR', Path(temporary)), \
                patch.object(cli, 'check_robots'), patch.object(cli, 'fetch_text',
                    side_effect=[fixture('arrivals.csv'), cli.SkillError('network error: limited', 4, '60')]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = cli.main(['summary', '--max-age', '0', '--json'])
        payload = json.loads(out.getvalue())
        self.assertEqual(status, 4)
        self.assertEqual(payload['meta']['source_url'], cli.FEEDS['auckland', 'truck-turns'][0])
        self.assertEqual(payload['error']['retry_after'], '60')


def run_fixture_tests():
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(FixtureTests))
    if result.wasSuccessful():
        print(f'[PASS] fixture parsers, filters, provenance, robots and cache: {result.testsRun} tests')
    return result.wasSuccessful()


if __name__ == '__main__':
    contract_status = run_contract_test(SKILL_DIR)
    raise SystemExit(0 if run_fixture_tests() and contract_status == 0 else 1)
