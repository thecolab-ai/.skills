#!/usr/bin/env python3
"""Deterministic repository contract and real-fixture GTFS behaviour checks."""
import argparse
import contextlib
import http.client
import ssl
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest.mock as mock
import urllib.error
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / 'lib'))
from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / 'tests' / 'fixtures'
PROVENANCE = ('source_url', 'publisher', 'licence', 'retrieved_at', 'latest_data')


def args(command, *flags):
    return cli.parser([command, '--feed', 'at', *flags]).parse_args([command, '--feed', 'at', *flags])


def damaged_zip(body, member):
    """The same ZIP with an intact directory but one member's compressed data damaged, which raises zlib.error."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(body)) as source, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        offset = target.getinfo(member).header_offset + 30 + len(member)
    broken = bytearray(out.getvalue())
    broken[offset] = 0xFF
    return bytes(broken)


def modified_zip(path, changes):
    """Explicit synthetic edge cases derived from the real, licensed AT capture."""
    with zipfile.ZipFile(FIXTURES / 'at-sample.zip') as source, zipfile.ZipFile(path, 'w') as target:
        for name in source.namelist():
            if name in changes and changes[name] is None:
                continue
            if name in changes:
                rows = changes[name]
                fields = next(csv.reader(io.StringIO(source.read(name).decode('utf-8-sig'))))
                buf = io.StringIO(newline='')
                writer = csv.DictWriter(buf, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
                target.writestr(name, buf.getvalue())
            else:
                target.writestr(name, source.read(name))


def current_bytes(end='20991231'):
    """The AT capture with its end dates moved, so the suite does not start failing when the capture expires."""
    target = io.BytesIO()
    with zipfile.ZipFile(FIXTURES / 'at-sample.zip') as source, zipfile.ZipFile(target, 'w') as out:
        for name in source.namelist():
            data = source.read(name)
            columns = {'feed_info.txt': ('feed_start_date', 'feed_end_date'), 'calendar.txt': ('start_date', 'end_date')}.get(name)
            if columns:
                reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
                rows = [{**row, columns[0]: min(row[columns[0]], end), columns[1]: end} for row in reader]
                buf = io.StringIO(newline='')
                writer = csv.DictWriter(buf, fieldnames=reader.fieldnames)
                writer.writeheader()
                writer.writerows(rows)
                data = buf.getvalue().encode()
            out.writestr(name, data)
    return target.getvalue()


def run_main(*argv):
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = cli.main([*argv, '--json'])
    return code, json.loads(stdout.getvalue())


class Response(io.BytesIO):
    def __init__(self, body, modified=None):
        super().__init__(body)
        self.headers = {'Last-Modified': modified} if modified else {}


def regional_checks(source, check):
    """Regional feeds, expiry, calendar exceptions and after-midnight trips. Offline."""
    day = cli.date
    check(set(cli.FEEDS) >= {'metro', 'baybus', 'gobay', 'taranaki', 'ebus', 'citylink'} and
          all(cli.urlsplit(f['source_url']).hostname in cli.ALLOWED_DOMAINS for f in cli.FEEDS.values()),
          'six regional feeds are registered on allowed hosts')
    with tempfile.TemporaryDirectory(dir=SKILL) as tmp, mock.patch.object(cli, 'nz_today', return_value=day(2026, 10, 7)):
        tmp = Path(tmp)
        body = current_bytes('20270124')
        with mock.patch.object(cli.OPENER, 'open', return_value=Response(body, 'Tue, 22 Dec 2026 01:25:48 GMT')):
            code, out = run_main('stops', '--feed', 'metro', '--limit', '1', '--cache-dir', str(tmp))
        check(code == 0 and out['meta']['copy'] == {'host': 'Mobility Database',
              'copy_of': cli.FEEDS['metro']['copy_of'], 'copy_date': '2026-12-22T01:25:48Z'} and
              any("Mobility Database's copy" in w and '2026-12-22' in w for w in out['meta']['warnings']),
              'Christchurch is labelled as a dated third-party copy')
        with mock.patch.object(cli.OPENER, 'open', side_effect=AssertionError('fresh cache must not request')):
            code, out = run_main('stops', '--feed', 'metro', '--limit', '1', '--cache-dir', str(tmp))
        check(code == 0 and out['meta']['cached'] and out['meta']['copy']['copy_date'] == '2026-12-22T01:25:48Z',
              'the copy date survives caching')
        with mock.patch.object(cli.OPENER, 'open', return_value=Response(body)):
            code, out = run_main('stops', '--feed', 'metro', '--limit', '1', '--refresh', '--cache-dir', str(tmp))
        check(out['meta']['copy']['copy_date'] is None and any('copy date not stated' in w for w in out['meta']['warnings']),
              'an undated copy says so')

        # Expired timetables are refused by every command, not answered with a warning.
        old = current_bytes('20261006')
        for command in (['stops'], ['routes'], ['trips', '--route', '101'], ['shapes', '--route', '101'],
                        ['departures', '--stop', source['stop_id']],
                        ['departures', '--stop', source['stop_id'], '--date', '2026-10-05'], ['feeds']):
            with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **k: Response(old)) as transport:
                code, out = run_main(*command, '--feed', 'at', '--cache-dir', str(tmp))
            check(code == 5 and not out['results'] and 'expired timetable' in out['error']['message'] and
                  '2026-10-06' in out['error']['message'] and transport.called,
                  'expired feed is rejected and re-requested: ' + ' '.join(command[:1]))
        good = cli.Feed(io.BytesIO(body), 'at', source['retrieved_at'])
        bad = cli.Feed(io.BytesIO(old), 'at', source['retrieved_at'])
        good.z.fp.fileno = bad.z.fp.fileno = lambda: 0
        feeds = iter([good, bad])
        with mock.patch.object(cli, 'FEEDS', {k: cli.FEEDS[k] for k in ('at', 'metlink')}), \
                mock.patch.object(cli, 'get_feed', side_effect=lambda *a, **k: next(feeds)):
            out = cli.feed_status(cli.parser(['feeds']).parse_args(['feeds']))
        check([r['status'] for r in out['results']] == ['available', 'expired'] and len(out['meta']['warnings']) == 1,
              'registry marks one expired feed without hiding the others')

        # Without feed_info the calendars decide.
        changed = tmp / 'changed.zip'
        with zipfile.ZipFile(io.BytesIO(old)) as z:
            calendar = list(csv.DictReader(io.StringIO(z.read('calendar.txt').decode('utf-8-sig'))))
        modified_zip(changed, {'feed_info.txt': None, 'calendar.txt': calendar, 'calendar_dates.txt': []})
        feed = cli.Feed(changed, 'busit', source['retrieved_at'])
        check(feed.expired(), 'a feed with no feed_info expires with its calendars')
        feed.close()

        # Christmas-style exception, and a trip that runs past midnight into the next date.
        with zipfile.ZipFile(FIXTURES / 'at-sample.zip') as z:
            read = lambda n: list(csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig'))))
            trips, times = read('trips.txt'), read('stop_times.txt')
            base = next(r for r in read('calendar.txt') if r['service_id'] == trips[0]['service_id'])
        for trip in trips:
            trip['service_id'] = base['service_id']
        weekday = dict(base, start_date='20261005', end_date='20261231', **{d: '1' for d in
                       ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')})
        here = [r for r in times if r['stop_id'] == source['stop_id']]
        for row, when in zip(here, ('08:00:00', '24:10:00', '25:10:00')):
            row['departure_time'] = when
        modified_zip(changed, {'trips.txt': trips, 'calendar.txt': [weekday], 'stop_times.txt': times,
                               'calendar_dates.txt': [dict(service_id=base['service_id'], date='20261009', exception_type='2')]})
        feed = cli.Feed(changed, 'at', source['retrieved_at'])

        def ask(*flags):
            return cli.departures(feed, args('departures', '--stop', source['stop_id'], *flags))
        try:
            out = ask('--date', '2026-10-07')
            check([r['local_departure'] for r in out['results']] == ['2026-10-07T08:00:00+13:00',
                  '2026-10-08T00:10:00+13:00', '2026-10-08T01:10:00+13:00'],
                  'times past 24:00 carry the real NZ clock date')
            check(any('2 departure(s) in the early hours of 2026-10-07' in w for w in out['meta']['warnings']),
                  "service-date answers warn about the previous date's after-midnight trips")
            out = ask('--date', '2026-10-07', '--calendar-day', '--time', '01:00')
            check([(r['service_date'], r['departure_time']) for r in out['results']] ==
                  [('2026-10-06', '25:10:00'), ('2026-10-07', '08:00:00')],
                  'calendar-day includes the previous service date and applies --time to the clock')
            out = ask('--date', '2026-10-09')
            check(not out['results'] and out['meta']['calendar_exceptions'] == {'added': 0, 'removed': 1} and
                  any('no services at all' in w and 'public holiday' in w for w in out['meta']['warnings']),
                  'a day cancelled by exceptions is stated, not silently empty')
            # Regression: a removal that took nothing away (an unused service, or one not due that day) was given as the reason nothing runs.
            for service, flags in (('unused', '1'), (base['service_id'], '0')):
                quiet = Path(tmp) / f'quiet-{flags}.zip'
                off = {**weekday, 'friday': '0'}
                modified_zip(quiet, {'trips.txt': trips, 'stop_times.txt': times,
                                     'calendar.txt': [off] + ([{**weekday, 'service_id': 'unused'}] if service == 'unused' else []),
                                     'calendar_dates.txt': [dict(service_id=service, date='20261009', exception_type='2')]})
                other = cli.Feed(quiet, 'at', source['retrieved_at'])
                try:
                    out = cli.departures(other, args('departures', '--stop', source['stop_id'], '--date', '2026-10-09'))
                finally:
                    other.close()
                check(out['meta']['calendar_exceptions'] == {'added': 0, 'removed': 0} and
                      any('no services at all' in w for w in out['meta']['warnings']) and
                      not any('public holiday' in w for w in out['meta']['warnings']), f'a removal of {service} that changes nothing is not the reason')
            out = ask('--date', '2026-10-09', '--calendar-day')
            check([r['service_date'] for r in out['results']] == ['2026-10-08', '2026-10-08'],
                  "a cancelled day still shows the night before's late trips")
            out = ask('--date', '2026-10-09', '--calendar-day', '--time', '00:30')
            check(out['meta']['untimed_stop_times'] == 0, 'timed trips are not counted as untimed')
            out = ask('--date', '2026-10-05', '--calendar-day')
            check(any('are unknown' in w for w in out['meta']['warnings']),
                  'after-midnight trips before the feed starts are reported unknown')
            for outside in ('2026-10-04', '2027-01-01'):
                try:
                    ask('--date', outside)
                except cli.GTFSFailure as exc:
                    check(exc.code == 2 and 'outside this timetable' in str(exc), 'date outside the feed is an error: ' + outside)
                else:
                    raise AssertionError('out-of-range service date must fail')
        finally:
            feed.close()
        untimed_checks(source, check, tmp, weekday, trips)
        frequency_checks(source, check, tmp, weekday, trips)
        # Daylight saving starts 2026-09-27: 26:30 on the 26th is noon minus 12 h plus 26.5 h.
        check(cli.local_clock(day(2026, 9, 26), 95400).isoformat() == '2026-09-27T03:30:00+13:00' and
              cli.local_clock(day(2026, 9, 27), 28800).isoformat() == '2026-09-27T08:00:00+13:00',
              'daylight saving nights keep GTFS elapsed time')
        daylight_saving_checks(source, check, tmp)


def frequency_checks(source, check, tmp, weekday, trips):
    """Regression: a frequency trip of the day before, or one over before --time, stopped the timed departures being listed."""
    stop = source['stop_id']
    def ask(*flags, start='08:00:00', end='09:00:00', runs='20261006', time='00:20:00', pickup='0', exact='0', headway='600'):
        times = [dict(trip_id=trip['trip_id'], pickup_type=kind, drop_off_type='0', stop_sequence=n, stop_id=at, arrival_time=when, departure_time=when)
                 for trip, kind, rows in ((trips[0], pickup, ((1, 'before', '00:00:00'), (2, stop, time), (3, 'after', '00:40:00'))),
                                          (trips[1], '0', ((1, stop, '10:00:00'), (2, 'after', '10:30:00')))) for n, at, when in rows]
        changed = tmp / 'frequency.zip'
        never = {d: '0' for d in ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')}
        modified_zip(changed, {'feed_info.txt': None, 'trips.txt': [dict(trips[0], service_id='often'), dict(trips[1], service_id='timed')], 'stop_times.txt': times,
            'calendar.txt': [dict(weekday, service_id=name, **never) for name in ('often', 'timed')],
            'frequencies.txt': [dict(trip_id=trips[0]['trip_id'], start_time=start, end_time=end, headway_secs=headway, exact_times=exact)],
            'calendar_dates.txt': [dict(service_id=name, date=on, exception_type='1') for name, on in (
                ('often', runs), ('timed', '20261001'), ('timed', '20261007'), ('timed', '20261231'))]})
        feed = cli.Feed(changed, 'at', source['retrieved_at'])
        try:
            out = cli.departures(feed, args('departures', '--stop', stop, '--date', '2026-10-07', *flags))
            return out['meta']['total'], ' '.join(out['meta']['warnings'])
        except cli.GTFSFailure as exc:
            return exc.code, str(exc)
        finally:
            feed.close()

    late = {'start': '23:00:00', 'end': '24:30:00'}
    for flags in ((), ('--calendar-day',)):
        total, warnings = ask(*flags)
        check(total == 1 and 'frequency' in warnings and 'neighbouring' not in warnings, f"the day before's daytime frequency trip blocks nothing {flags}")
        check(ask(*flags, runs='20261007')[0] == 7 and ask(*flags, '--time', '09:10', runs='20261007')[0] == 7 and
              ask(*flags, '--time', '09:30', runs='20261007')[0] == 1, f'a frequency trip blocks only while it can still leave here {flags}')
        check(ask(*flags, runs='20261007', pickup='1')[0] == 1, f'a frequency trip that only sets down blocks nothing {flags}')
        # Regression: a stop with no time was given the last stop's, and end_time was read as a start, so timed departures were hidden.
        check([ask(*flags, '--time', at, runs='20261007', time='')[0] for at in ('09:39', '09:40')] == [7, 1],
              f'a frequency trip with no time here is judged by the timed stops around it {flags}')
        check([ask(*flags, '--time', at, runs='20261007')[0] for at in ('09:19', '09:20')] == [7, 1], f'no frequency trip starts at end_time {flags}')
        check([ask(*flags, '--time', at, runs='20261007', exact='1')[0] for at in ('09:10', '09:11')] == [7, 1], f'exact trips start only every headway {flags}')
        check([ask(*flags, '--time', at, runs='20261007', exact='1', headway='1500')[0] for at in ('09:10', '09:11')] == [7, 1], f'the last exact start is before end_time {flags}')
    total, warnings = ask(**late)
    check(total == 1 and 'neighbouring service date may leave this stop on 2026-10-07' in warnings, "last night's frequency trips after midnight are named")
    check(ask('--calendar-day', **late)[0] == 7, "last night's frequency trips after midnight count for the calendar day")


def untimed_checks(source, check, tmp, weekday, trips):
    """A blank departure time on the previous night's trip is disclosed on the calendar day it can fall on."""
    def ask(before, after, *flags, leaves=None, runs='20261006', starts=None, arrives=''):
        base = dict(trip_id=trips[0]['trip_id'], pickup_type='0', drop_off_type='0')
        times = [dict(base, stop_sequence=n, stop_id=stop, arrival_time=arrival, departure_time=departure) for n, stop, arrival, departure in (
            (1, 'before', before, before), (2, source['stop_id'], arrives, ''), (3, 'after', after, leaves or after)) if departure or n == 2]
        changed = tmp / 'untimed.zip'
        dates = {'start_date': starts} if starts else {}
        modified_zip(changed, {'feed_info.txt': None, 'trips.txt': trips[:1], 'stop_times.txt': times, 'calendar.txt': [dict(weekday, **dates, **{d: '0' for d in (
            'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')})],
            # The first and last dates only set how long the timetable lasts.
            'calendar_dates.txt': [dict(service_id=weekday['service_id'], date=date, exception_type='1') for date in sorted({starts or '20261001', runs, '20261231'})]})
        feed = cli.Feed(changed, 'at', source['retrieved_at'])
        try:
            out = cli.departures(feed, args('departures', '--stop', source['stop_id'], *flags))
            return out['meta']['untimed_stop_times'], ' '.join(out['meta']['warnings'])
        finally:
            feed.close()

    late, morning = ('24:50:00', '25:10:00'), ('08:00:00', '09:00:00')
    count, warnings = ask(*late, '--date', '2026-10-07', '--calendar-day')
    check(count == 1 and 'may pick up here but are not listed' in warnings, "calendar-day counts last night's untimed pick-up")
    count, warnings = ask(*late, '--date', '2026-10-07')
    check(count == 0 and 'may fall on 2026-10-07' in warnings, "a service-date answer names last night's untimed pick-up")
    check(ask('23:50:00', '24:10:00', '--date', '2026-10-07', '--calendar-day')[0] == 1 and
          ask('23:50:00', '24:10:00', '--date', '2026-10-06', '--calendar-day')[0] == 1, 'a time that may fall on either side of midnight counts on both days')
    check(ask(*late, '--date', '2026-10-06', '--calendar-day')[0] == 0 and
          ask(*late, '--date', '2026-10-07', '--calendar-day', '--time', '02:00')[0] == 0 and
          ask(*morning, '--date', '2026-10-07', '--calendar-day')[0] == 0 and
          'may fall on' not in ask(*morning, '--date', '2026-10-07')[1], 'untimed pick-ups that cannot be in the window are not counted')
    # Regression: a service-date answer counted a pick-up that was over before the time asked for.
    passed = lambda time: ask('07:30:00', '07:50:00', '--date', '2026-10-06', '--time', time, leaves='08:10:00')[0]
    check([passed(time) for time in ('07:00', '07:45', '08:00')] == [1, 1, 0], 'an untimed pick-up before --time is not counted on a service date')
    # Regression: when the clocks go back, a trip of the date asked for was said to belong to a neighbouring date.
    count, warnings = ask('01:00:00', '01:15:00', '--date', '2026-04-05', '--time', '01:30', runs='20260405', starts='20260401')
    check(count == 0 and 'neighbouring' not in warnings, 'a trip of the date asked for is never called a neighbouring one')
    # Regression: a bus that reaches the next timed stop at 23:55 and waits there until 00:05 was counted for the next day.
    check([ask('23:30:00', '23:55:00', '--date', f'2026-10-0{on}', '--calendar-day', leaves='24:05:00')[0] for on in (6, 7)] == [1, 0],
          'an untimed pick-up is over before the bus arrives at the next timed stop, not before it leaves')
    check([ask('23:30:00', '24:10:00', '--date', f'2026-10-0{on}', '--calendar-day', arrives='23:50:00')[0] for on in (6, 7)] == [1, 1] and
          [ask('07:30:00', '', '--date', f'2026-10-0{on}', '--calendar-day', arrives='08:00:00')[0] for on in (6, 7)] == [1, 0],
          'a published arrival at the stop itself is used')
    # Regression: 02:30 does not exist on 27 September 2026, and was read as 03:30, so a pick-up just after 03:00 was not mentioned.
    spring = ('03:05:00', '03:20:00', '--date', '2026-09-27', '--calendar-day', '--time')
    check([ask(*spring, when, runs='20260927', starts='20260920')[0] for when in ('02:30', '03:00', '03:30')] == [1, 1, 0],
          'a time the clock skips means the first time after it')


def daylight_saving_checks(source, check, tmp):
    """Calendar-day departures on both changeover weekends, through the candidate scan itself."""
    with zipfile.ZipFile(FIXTURES / 'at-sample.zip') as z:
        read = lambda n: list(csv.DictReader(io.StringIO(z.read(n).decode('utf-8-sig'))))
        trips, times = read('trips.txt'), read('stop_times.txt')
        base = next(r for r in read('calendar.txt') if r['service_id'] == trips[0]['service_id'])
    names = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
    here = [r for r in times if r['stop_id'] == source['stop_id']]

    def ask(clocks, start, end, *flags, only=None):
        """Departures with these GTFS times running daily, or only on one service date."""
        for row, when in zip(here, clocks):
            row['departure_time'] = when
        changed = tmp / 'dst.zip'
        for trip in trips:
            trip['service_id'] = base['service_id']
        weekly = dict(base, start_date=start, end_date=end, **{d: '0' if only else '1' for d in names})
        added = [dict(service_id=base['service_id'], date=date, exception_type='1') for date in sorted({start, only, end})] if only else []
        modified_zip(changed, {'feed_info.txt': None, 'trips.txt': trips, 'stop_times.txt': times,
                               'calendar.txt': [weekly], 'calendar_dates.txt': added})
        feed = cli.Feed(changed, 'at', source['retrieved_at'])
        try:
            out = cli.departures(feed, args('departures', '--stop', source['stop_id'], *flags))
            return [r['local_departure'] for r in out['results']], ' '.join(out['meta']['warnings'])
        finally:
            feed.close()

    # Spring 2026-09-27: that service date's clock starts at 23:00 on the 26th.
    spring = ('00:30:00', '01:30:00', '24:10:00')
    found, _ = ask(spring, '20260925', '20260927', '--date', '2026-09-26', '--time', '23:00', '--calendar-day', only='20260927')
    check(found == ['2026-09-26T23:30:00+12:00'], 'spring: a trip of the next service date leaves the night before')
    found, warnings = ask(spring, '20260920', '20261004', '--date', '2026-09-26', '--calendar-day')
    check(found == ['2026-09-26T00:10:00+12:00', '2026-09-26T00:30:00+12:00', '2026-09-26T01:30:00+12:00',
                    '2026-09-26T23:30:00+12:00'], 'spring: the day before the change is complete, each trip once')
    found, _ = ask(spring, '20260920', '20261004', '--date', '2026-09-27', '--calendar-day')
    check(found == ['2026-09-27T00:10:00+12:00', '2026-09-27T00:30:00+12:00'],
          'spring: the change day does not repeat the trip that left the night before')
    found, warnings = ask(spring, '20260920', '20261004', '--date', '2026-09-26')
    check('2026-09-26T23:30:00+12:00' not in found and '1 departure(s) late on 2026-09-26' in warnings,
          'spring: a service-date answer warns about the trip it leaves out')
    found, warnings = ask(spring, '20260920', '20260926', '--date', '2026-09-26', '--calendar-day')
    check('after 23:00 on 2026-09-26' in warnings and 'are unknown' in warnings,
          'spring: a timetable that ends on the eve says the last hour is unknown')
    found, _ = ask(('03:10:00', '03:40:00', '04:00:00'), '20260920', '20261004', '--date', '2026-09-27', '--calendar-day', '--time', '02:30')
    check(found == ['2026-09-27T03:10:00+13:00', '2026-09-27T03:40:00+13:00', '2026-09-27T04:00:00+13:00'],
          'spring: a --time inside the missing hour starts at the next real clock time')

    # Autumn 2027-04-04: 02:00 to 03:00 happens twice, and the service date's clock starts at 01:00.
    found, _ = ask(('00:30:00', '24:30:00', '26:15:00'), '20270401', '20270410', '--date', '2027-04-04', '--calendar-day')
    check(found == ['2027-04-04T00:30:00+13:00', '2027-04-04T01:30:00+13:00', '2027-04-04T02:15:00+13:00'],
          'autumn: both service dates fill the start of the 25-hour day')
    found, _ = ask(('02:15:00', '01:40:00', '02:45:00'), '20270401', '20270410', '--date', '2027-04-04', '--calendar-day', '--time', '02:30')
    check(found == ['2027-04-04T02:40:00+13:00', '2027-04-04T02:15:00+12:00', '2027-04-04T02:45:00+12:00'],
          'autumn: --time keeps the second pass of the repeated hour')
    found, _ = ask(('23:30:00', '24:10:00', '00:10:00'), '20270401', '20270410', '--date', '2027-04-03', '--calendar-day')
    check(found == ['2027-04-03T00:10:00+13:00', '2027-04-03T00:10:00+13:00', '2027-04-03T23:30:00+13:00'],
          'autumn: the day before the change is complete')
    # Every service date in the feed, by brute force, on and around both changes.
    clocks = ('00:20:00', '02:30:00', '25:40:00')
    for start, end in (('20260920', '20261004'), ('20270329', '20270411')):
        first, last = cli.gtfs_date(start), cli.gtfs_date(end)
        days = [first + cli.timedelta(days=n) for n in range((last - first).days + 1)]
        every = sorted((cli.local_clock(d, cli.seconds(c)) for d in days for c in clocks), key=lambda t: t.timestamp())
        for civil in days[2:-2]:
            found, _ = ask(clocks, start, end, '--date', civil.isoformat(), '--calendar-day')
            assert found == [t.isoformat(timespec='seconds') for t in every if t.date() == civil], (civil, found)
    check(True, 'calendar days around both changes match a scan of every service date')


@mock.patch.object(cli, 'nz_today', new=lambda: cli.date(2026, 10, 8))
def fixture_checks():
    source = json.loads((FIXTURES / 'source-sample.json').read_text())
    f = cli.Feed(FIXTURES / 'at-sample.zip', 'at', source['retrieved_at'], cached=True)
    assertions = 0

    def check(condition, message):
        nonlocal assertions
        assert condition, message
        assertions += 1
        print('[PASS] fixture ' + message)

    try:
        check(all(sum(1 for _ in f.rows(n)) == count for n, count in source['table_rows'].items()),
              'real ZIP table selection counts')
        check(f.provenance()['latest_data'] == source['latest_data'] and all(f.info[0][k] == v for k, v in source['feed_info'][0].items()), 'feed_info dates/version are source values')
        stop_args = args('stops', '--limit', '2')
        out = cli.stops(f, stop_args)
        check(out['meta']['total'] == 27 and out['meta']['returned'] == 2 and out['meta']['truncated'], 'limits count all matches')
        check(all(k in out['meta'] for k in PROVENANCE) and
              out['meta']['retrieved_at'] == source['retrieved_at'], 'record provenance and cached retrieval time')
        stop = next(f.rows('stops.txt'))
        near_args = args('stops', '--near', f"{stop['stop_lon']},{stop['stop_lat']}", '--radius', '1', '--format', 'geojson')
        nearby = cli.stops(f, near_args)
        check(nearby['features'] and nearby['features'][0]['properties']['distance_m'] == 0 and
              nearby['features'][0]['geometry']['coordinates'] == [float(stop['stop_lon']), float(stop['stop_lat'])],
              'nearby GeoJSON uses longitude,latitude and provenance')
        check(set(nearby) == {'type', 'features', 'meta'} and all(k in nearby['meta'] for k in PROVENANCE) and
              not any(k in nearby['features'][0]['properties'] for k in PROVENANCE),
              'GeoJSON provenance is only in the meta foreign member')
        empty = cli.stops(f, args('stops', '--bbox', '0,0,1,1'))
        check(empty['meta']['total'] == 0 and empty['results'] == [], 'bbox filters outside NZ')
        check(cli.routes(f, args('routes', '--type', 'bus'))['meta']['total'] == 1 and
              cli.routes(f, args('routes', '--type', 'rail'))['meta']['total'] == 0 and
              cli.mode('712') == 'bus' and cli.mode('100') == 'rail' and cli.mode('1200') == 'ferry',
              'standard and extended route type filters')
        check(cli.trips(f, args('trips', '--route', '101'))['meta']['total'] == 3, 'route short name resolves real trips')
        dep = cli.departures(f, args('departures', '--stop', source['stop_id'], '--date', source['service_date']))
        raw = [r for r in f.rows('stop_times.txt') if r['stop_id'] == source['stop_id'] and r.get('pickup_type') != '1']
        check(dep['meta']['total'] == len(raw) == 3 and all(r['scheduled'] for r in dep['results']) and
              [r['scheduled_seconds'] for r in dep['results']] == sorted(cli.seconds(r['departure_time']) for r in raw),
              'real departures join calendars/trips and sort by scheduled time')
        shape = cli.shapes(f, args('shapes', '--route', source['route_id']))
        check(len(shape['features']) == 1 and all(len(r['geometry']['coordinates']) >= 2 and
              all(k in shape['meta'] for k in PROVENANCE) for r in shape['features']),
              'real route shapes form provenance-bearing LineStrings')
        check(cli.intersects([[-2, 0], [2, 0]], [-1, -1, 1, 1]) and
              not cli.intersects([[-2, 2], [2, 2]], [-1, -1, 1, 1]),
              'bbox tests crossing segments without interior vertices')
        with tempfile.TemporaryDirectory(dir=SKILL) as tmp:
            tmp = Path(tmp)
            all_trips = list(f.rows('trips.txt'))
            first = all_trips[0]
            calendar = [r for r in f.rows('calendar.txt') if r['service_id'] == first['service_id']][:1]
            check(bool(calendar), 'captured trip has a base calendar')
            exceptions = [dict(service_id=first['service_id'], date='20261008', exception_type='2'),
                          dict(service_id='synthetic-added', date='20261008', exception_type='1')]
            changed = tmp / 'calendar.zip'
            modified_zip(changed, {'calendar.txt': calendar, 'calendar_dates.txt': exceptions})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                active = cli.active_services(test, cli.date(2026, 10, 8))
                check(first['service_id'] not in active and 'synthetic-added' in active,
                      'calendar exception additions/removals override weekday service')
            finally:
                test.close()
            modified_zip(changed, {'calendar.txt': None, 'calendar_dates.txt': [exceptions[1]]})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                check(cli.active_services(test, cli.date(2026, 10, 8)) == {'synthetic-added'} and
                      cli.active_services(test, cli.date(2026, 10, 9)) == set(), 'calendar_dates-only feed')
            finally:
                test.close()
            selected = [r for r in f.rows('stop_times.txt') if r['stop_id'] == source['stop_id']]
            # All three captured trips are active on this date. Make overnight/no-pickup/untimed cases.
            selected[0]['departure_time'] = '25:10:00'
            selected[1]['pickup_type'] = '1'
            selected[2]['departure_time'] = selected[2]['arrival_time'] = ''
            modified_zip(changed, {'stop_times.txt': selected})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                result = cli.departures(test, args('departures', '--stop', source['stop_id'], '--date', '2026-10-08', '--time', '24:00'))
                check(result['meta']['total'] == 1 and result['results'][0]['departure_time'] == '25:10:00' and
                      result['results'][0]['service_date'] == '2026-10-08' and result['meta']['untimed_stop_times'] == 1,
                      'overnight service-date time, no-pickup exclusion and untimed warning')
            finally:
                test.close()
            # Header is copied from the upstream empty frequencies table.
            frequency = dict(trip_id=first['trip_id'], start_time='08:00:00', end_time='09:00:00', headway_secs='600', exact_times='0')
            modified_zip(changed, {'frequencies.txt': [frequency]})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                try:
                    cli.departures(test, args('departures', '--stop', source['stop_id'], '--date', '2026-10-08'))
                except cli.GTFSFailure as exc:
                    check(exc.code == 7, 'frequency service fails explicitly rather than inventing departures')
                else:
                    raise AssertionError('frequencies must fail')
            finally:
                test.close()
            shape_rows = list(f.rows('shapes.txt'))[:2]
            shape_rows[0]['shape_pt_sequence'] = '10'
            shape_rows[1]['shape_pt_sequence'] = '2'
            modified_zip(changed, {'shapes.txt': shape_rows})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                geometry = cli.shapes(test, args('shapes', '--route', '101'))['features'][0]['geometry']
                check(geometry['coordinates'][0] == [float(shape_rows[1]['shape_pt_lon']), float(shape_rows[1]['shape_pt_lat'])],
                      'shape point sequence sorts numerically, including unsorted input')
            finally:
                test.close()
            stop_rows = list(f.rows('stops.txt'))
            parent = dict(stop_rows[0])
            parent.update(stop_id='synthetic-station', stop_code='synthetic-station', location_type='1')
            next(r for r in stop_rows if r['stop_id'] == source['stop_id'])['parent_station'] = parent['stop_id']
            stop_rows.append(parent)
            modified_zip(changed, {'stops.txt': stop_rows})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                result = cli.departures(test, args('departures', '--stop', parent['stop_id'], '--date', '2026-10-08'))
                check(result['meta']['total'] == 3 and source['stop_id'] in result['meta']['included_stop_ids'],
                      'parent station includes child platform departures')
            finally:
                test.close()
            stop_rows[0]['stop_name'] = 'Synthetic Māori stop, "platform"'
            modified_zip(changed, {'stops.txt': stop_rows})
            # Add a BOM to the real-format CSV header while retaining CSV-escaped values.
            with zipfile.ZipFile(changed) as z:
                tables = {n: z.read(n) for n in z.namelist()}
            with zipfile.ZipFile(changed, 'w') as z:
                for n, content in tables.items():
                    z.writestr(n, b'\xef\xbb\xbf' + content if n == 'stops.txt' else content)
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                check(next(test.rows('stops.txt'))['stop_name'] == stop_rows[0]['stop_name'],
                      'UTF-8 BOM, Māori text and quoted CSV fields')
            finally:
                test.close()
            # Malformed headers and row widths must fail, not become an empty success.
            for content in (b'stop_id,invented_column\n1,wrong\n', tables['stops.txt'].splitlines()[0] + b'\n1,short\n'):
                with zipfile.ZipFile(changed, 'w') as z:
                    for n, data in tables.items():
                        z.writestr(n, content if n == 'stops.txt' else data)
                test = cli.Feed(changed, 'at', source['retrieved_at'])
                try:
                    test.unreadable = test.problem()
                    cli.require_sound(test, 'stops')
                except cli.GTFSFailure as exc:
                    check(exc.code == 6, 'malformed CSV headers or row widths fail explicitly')
                else:
                    raise AssertionError('malformed CSV must fail')
                finally:
                    test.close()
            # Seed fresh cache with a real fixture and exercise expiry using a mocked network transport.
            cached = tmp / 'cache'; cached.mkdir()
            (cached / 'at.zip').write_bytes(current_bytes())
            retrieved = cli.utc_now()
            (cached / 'at.json').write_text(json.dumps({'source_url': cli.FEEDS['at']['source_url'], 'retrieved_at': retrieved, 'checks': cli.CHECKS, **cli.fingerprint(io.BytesIO((cached / 'at.zip').read_bytes()))}))
            with mock.patch.object(cli.OPENER, 'open', side_effect=AssertionError('fresh cache must not request')):
                test = cli.get_feed('at', cached)
                try:
                    check(test.cached and test.retrieved_at == retrieved, 'fresh cache is reused without network')
                finally:
                    test.close()
            # A damaged table inside an intact ZIP: a saved copy is downloaded again, and a new one is refused.
            for member, command in (('stops.txt', ['stops']), ('calendar.txt', ['departures', '--stop', source['stop_id']])):
                broken = damaged_zip(current_bytes(), member)
                with tempfile.TemporaryDirectory() as fresh:
                    folder = Path(fresh)
                    with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *_a, **_k: io.BytesIO(broken)), \
                            contextlib.redirect_stdout(io.StringIO()) as shown, contextlib.redirect_stderr(io.StringIO()) as failed:
                        code = cli.main([*command, '--feed', 'at', '--cache-dir', fresh, '--json'])
                    check(code == 6 and 'Traceback' not in failed.getvalue() and 'error' in json.loads(shown.getvalue() or failed.getvalue()),
                          f'damaged {member} in a download is exit 6')
                    (folder / 'at.zip').write_bytes(broken)
                    (folder / 'at.json').write_text(json.dumps({'source_url': cli.FEEDS['at']['source_url'], 'retrieved_at': retrieved, 'checks': cli.CHECKS, **cli.fingerprint(io.BytesIO(broken))}))
                    if member == 'calendar.txt':
                        with mock.patch.object(cli.OPENER, 'open', return_value=io.BytesIO(current_bytes())):
                            test = cli.get_feed('at', folder)
                        check(not test.cached, 'a damaged saved copy is downloaded again')
                        test.close()
            # Regression: a feed with one damaged table was listed as available, and the text gave no hint.
            broken = damaged_zip(current_bytes(), 'shapes.txt')
            with tempfile.TemporaryDirectory() as fresh, mock.patch.object(cli.OPENER, 'open', side_effect=lambda *_a, **_k: io.BytesIO(broken)):
                for argv, wanted in ((['feeds', '--feed', 'at'], 6), (['feeds', '--feed', 'at', '--json'], 6), (['stops', '--feed', 'at', '--json'], 0)):
                    with contextlib.redirect_stdout(io.StringIO()) as shown, contextlib.redirect_stderr(io.StringIO()) as failed:
                        code = cli.main([*argv, '--cache-dir', fresh])
                    check(code == wanted and 'cannot be read' in shown.getvalue() + failed.getvalue(), f'damaged shapes.txt: {" ".join(argv)} is exit {wanted} and says so')
            # The subprocesses below reuse this refreshed cache without the nz_today patch.
            with mock.patch.object(cli.OPENER, 'open', return_value=io.BytesIO(current_bytes('99991231'))) as transport:
                test = cli.get_feed('at', cached, max_age=0)
                try:
                    check(not test.cached and transport.call_args.kwargs['timeout'] == 10, 'expired cache downloads with 10 s timeout')
                finally:
                    test.close()
            with mock.patch.object(cli.OPENER, 'open', side_effect=urllib.error.URLError('synthetic outage')):
                try:
                    cli.get_feed('at', cached, max_age=0)
                except cli.GTFSFailure as exc:
                    check(exc.code == 5, 'failed refresh does not silently use stale data')
                else:
                    raise AssertionError('outage must fail')
            error = urllib.error.HTTPError(cli.FEEDS['at']['source_url'], 429, 'rate limit', {'Retry-After': '60'}, None)
            with mock.patch.object(cli.OPENER, 'open', side_effect=error):
                try:
                    cli.get_feed('at', cached, refresh=True)
                except cli.GTFSFailure as exc:
                    check(exc.code == 4 and exc.retry_after == '60', 'rate limit retains Retry-After')
                else:
                    raise AssertionError('429 must fail')
            with zipfile.ZipFile(tmp / 'invalid.zip', 'w') as z:
                z.writestr('stops.txt', 'invented_column\nwrong\n')
            try:
                cli.Feed(tmp / 'invalid.zip', 'at', retrieved)
            except cli.GTFSFailure as exc:
                check(exc.code == 6, 'invalid archive tables fail as schema errors')
            else:
                raise AssertionError('invalid source must fail')
            # Check the documented CLI surface through real fixture-backed subprocesses.
            for command, flags in [('stops', []), ('routes', []), ('trips', ['--route', '101']),
                                   ('departures', ['--stop', source['stop_id'], '--date', source['service_date']]),
                                   ('shapes', ['--route', '101', '--format', 'geojson'])]:
                run = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'cli.py'), command,
                                      '--feed', 'at', '--cache-dir', str(cached), '--json', *flags],
                                     capture_output=True, text=True, timeout=5)
                payload = json.loads(run.stdout)
                check(run.returncode == 0 and run.stderr == '' and isinstance(payload.get('results', payload.get('features')), list) and all(isinstance(payload['meta'].get(k), str) for k in ('source_url', 'publisher', 'retrieved_at')) and payload['meta']['retrieved_at'].endswith('Z') and 'schema_version' not in payload, f'{command} CLI returns JSON from cached real ZIP')
            for flags in [['departures', '--stop', source['stop_id'], '--date', '2026-13-01'],
                          ['departures', '--stop', source['stop_id'], '--time', '12:99'],
                          ['routes', '--limit', '0'], ['stops', '--bbox', 'nan,0,1,1'],
                          ['stops', '--radius', '-1'], ['routes', '--unknown-option'], ['feeds', '--limit', '0'],
                          *[['stops', '--bbox=' + box] for box in ('0,0,0,1', '1,0,0,1', '0,0,1,0',
                            '-181,0,1,1', '0,-91,1,1', '0,0,1,91', '0,0,inf,1', '0,0,1', '0,0,1,1,2')]]:
                run = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'cli.py'), *flags,
                                      '--cache-dir', str(cached), '--json', *([] if flags[0] == 'feeds' else ['--feed', 'at'])],
                                     capture_output=True, text=True, timeout=5)
                payload = json.loads(run.stdout)
                check(run.returncode == 2 and run.stderr == '' and payload['results'] == [] and
                      payload['error']['code'] == 2 and payload['error']['type'] == 'invalid_input' and
                      all(isinstance(payload['meta'].get(k), str) for k in ('source_url', 'publisher', 'retrieved_at')),
                      'invalid input exits 2: ' + ' '.join(flags))

            run = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'cli.py'), 'stops',
                                  '--feed', 'at', '--cache-dir', str(cached), '--format', 'geojson'],
                                 capture_output=True, text=True, timeout=5)
            check(run.returncode == 0 and run.stderr == '' and json.loads(run.stdout)['type'] == 'FeatureCollection',
                  'stops GeoJSON success is machine-readable without --json')
            for flags in [['shapes', '--route', 'nope'], ['shapes', '--limit', '0'],
                          ['stops', '--format', 'geojson', '--bbox', 'nan,0,1,1'],
                          ['stops', '--format=geojson', '--unknown-option']]:
                run = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'cli.py'), *flags,
                                      '--feed', 'at', '--cache-dir', str(cached)],
                                     capture_output=True, text=True, timeout=5)
                payload = json.loads(run.stdout)
                check(run.returncode == 2 and run.stderr == '' and payload['error']['type'] == 'invalid_input',
                      'GeoJSON implies JSON errors: ' + ' '.join(flags))
            for flags, code in [(['routes'], 0), (['trips', '--route', 'nope'], 2)]:
                run = subprocess.run([sys.executable, str(REPO_ROOT / 'scripts' / 'run_skill.py'),
                                      'gtfs-nz', *flags, '--feed', 'at', '--cache-dir', str(cached)],
                                     capture_output=True, text=True, timeout=10)
                payload = json.loads(run.stdout)
                check(run.returncode == code and run.stderr == '' and
                      (payload['data']['meta']['source_url'] == cli.FEEDS['at']['source_url'] if code == 0 else
                       payload['error']['code'] == 2 and payload['error']['type'] == 'invalid_input'),
                      'canonical runner preserves success and invalid-input codes: ' + flags[0])
            # Read failures are upstream failures; malformed downloaded tables are schema failures.
            class BrokenResponse(io.BytesIO):
                def __init__(self, error):
                    super().__init__()
                    self.error = error
                def read(self, size=-1):
                    raise self.error
                read1 = read
            for error in [http.client.IncompleteRead(b'partial'), ssl.SSLError('synthetic SSL read failure'),
                          OSError('synthetic connection failure')]:
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, read_error=error, **kw: BrokenResponse(read_error)):
                    for command in [['routes', '--feed', 'at'], ['feeds', '--feed', 'at']]:
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                            code = cli.main([*command, '--refresh', '--cache-dir', str(cached), '--json'])
                        payload = json.loads(stdout.getvalue())
                        check(code == 5 and not stderr.getvalue() and payload['error']['type'] == 'upstream_unavailable',
                              type(error).__name__ + ' gives clear JSON upstream error: ' + command[0])
            for feed_key in [None, 'at']:
                with mock.patch.object(cli.OPENER, 'open', side_effect=urllib.error.URLError('synthetic outage')):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        code = cli.main(['feeds', '--refresh', '--cache-dir', str(cached), '--json',
                                         *(['--feed', feed_key] if feed_key else [])])
                    payload = json.loads(stdout.getvalue())
                    check(code == 5 and payload['error']['code'] == 5 and 'at' in payload['error']['message'] and
                          payload['meta']['retrieved_at'].endswith('Z') and payload['results'] == [],
                          'total registry outage exits 5 with provenance and per-feed messages')
            # A sidecar replaced while the old ZIP is hashed is no longer proof that the pair is ours.
            pair = Path(tmp) / 'swapped'
            pair.mkdir()
            zipped, noted = pair / 'at.zip', pair / 'at.json'
            zipped.write_bytes(b'zip')
            with zipped.open('rb') as stream:
                noted.write_text(json.dumps({'source_url': cli.FEEDS['at']['source_url'], **cli.fingerprint(stream)}))
            check(cli.cache_is_ours('at', zipped, noted), 'own cache pair is recognised')
            hashed = cli.fingerprint
            with mock.patch.object(cli, 'fingerprint', side_effect=lambda f: (noted.write_text('{"mine": 1}'), hashed(f))[1]):
                check(not cli.cache_is_ours('at', zipped, noted), 'a sidecar swapped during hashing is left alone')
            # A download some command could not read answers this one, but never replaces a good copy.
            clean = Path(tmp) / 'unreadable'
            with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(current_bytes())):
                cli.get_feed('at', clean).close()
            kept = {p.name: p.read_bytes() for p in clean.iterdir()}
            with zipfile.ZipFile(io.BytesIO(current_bytes())) as z:
                good_tables = {n: z.read(n) for n in z.namelist()}
            last = lambda table: good_tables[table].decode('utf-8-sig').rstrip().splitlines()[-1]
            spoiled = [(n, good_tables[n].rstrip() + b'\n' + last(n).encode() + b',extra\n') for n in cli.FIELDS if n in good_tables]
            spoiled += [(n, good_tables[n].replace(cli.FIELDS[n][0].encode(), b'renamed', 1)) for n in cli.FIELDS
                        if n in good_tables and n not in ('agency.txt', 'stops.txt', 'routes.txt', 'trips.txt', 'stop_times.txt', 'feed_info.txt')]
            # Regression: a stop with an unreadable latitude was cached and listed as available, and then stops failed.
            for table, field, value in [('stop_times.txt', 'departure_time', 'soon'), ('stop_times.txt', 'arrival_time', 'soon'), ('stop_times.txt', 'stop_sequence', 'x'),
                                        ('stops.txt', 'stop_lat', 'north'), ('stops.txt', 'stop_lon', '999'), ('routes.txt', 'route_type', 'bus'),
                                        ('trips.txt', 'route_id', 'no-such-route'), ('shapes.txt', 'shape_pt_lat', 'nan'), ('shapes.txt', 'shape_pt_sequence', ''),
                                        # Regression: each of these dropped stops, departures or shapes without a word.
                                        ('stop_times.txt', 'trip_id', 'other-export'), ('stop_times.txt', 'stop_id', 'other-export'), ('stop_times.txt', 'pickup_type', 'x'),
                                        ('stops.txt', 'stop_lat', ''), ('stops.txt', 'parent_station', 'other-export'), ('trips.txt', 'service_id', 'other-export'),
                                        ('trips.txt', 'shape_id', 'other-export'), ('trips.txt', 'trip_id', 'no-times'), ('calendar.txt', 'monday', ''),
                                        ('calendar.txt', 'end_date', '20200101')]:
                lines = list(csv.reader(io.StringIO(good_tables[table].decode('utf-8-sig'))))
                if field not in ('service_id', 'shape_id'):  # those change a trip that has stop times
                    lines.append(list(lines[-1]))
                key = table[:-5] + '_id'
                if key in lines[0] and field not in ('service_id', 'shape_id'):
                    lines[-1][lines[0].index(key)] = 'added'  # a row of its own, not a repeated id
                lines[-1][lines[0].index(field)] = value
                text = io.StringIO()
                csv.writer(text).writerows(lines)
                spoiled.append((table, text.getvalue().encode()))
            for table, content in spoiled:
                body = io.BytesIO()
                with zipfile.ZipFile(body, 'w') as z:
                    for n, good_content in good_tables.items():
                        z.writestr(n, content if n == table else good_content)
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(body.getvalue())):
                    try:
                        feed = cli.get_feed('at', clean, refresh=True)
                    except cli.GTFSFailure:
                        pass  # already refused before the cache is touched
                    else:
                        check('cannot be read' in (feed.not_cached or '') and table in feed.not_cached, f'unreadable {table} is reported')
                        feed.close()
                check({p.name: p.read_bytes() for p in clean.iterdir()} == kept, f'unreadable {table} never replaces a good copy')
            # Regression: a copy saved before these checks existed was trusted, so feeds called it available and stops failed.
            def with_table(table, content):
                body = io.BytesIO()
                with zipfile.ZipFile(body, 'w') as z:
                    for n, good_content in good_tables.items():
                        z.writestr(n, content if n == table else good_content)
                return body.getvalue()
            lines = list(csv.reader(io.StringIO(good_tables['stops.txt'].decode('utf-8-sig'))))
            lines[-1][lines[0].index('stop_lat')] = 'north'
            text = io.StringIO()
            csv.writer(text).writerows(lines)
            damaged = with_table('stops.txt', text.getvalue().encode())
            # Regression: repeated or contradictory rows were read as extra departures, or by whichever came last in the file.
            def edited(table, change):
                rows = list(csv.DictReader(io.StringIO(good_tables[table].decode('utf-8-sig'))))
                fields = list(rows[0])
                rows = change(rows) or rows
                text = io.StringIO()
                writer = csv.DictWriter(text, fields)
                writer.writeheader()
                writer.writerows(rows)
                return with_table(table, text.getvalue().encode())
            def without_shapes(body):
                out = io.BytesIO()
                with zipfile.ZipFile(io.BytesIO(body)) as source, zipfile.ZipFile(out, 'w') as z:
                    for n in source.namelist():
                        if n != 'shapes.txt':
                            z.writestr(n, source.read(n))
                return out.getvalue()
            def again(**values):
                return lambda rows: rows.append({**rows[-1], **values})
            def one_point(rows):
                first = [r for r in rows if r['shape_id'] == rows[0]['shape_id']][0]
                return [r for r in rows if r['shape_id'] != first['shape_id']] + [first, {**first, 'shape_pt_sequence': '9999'}]
            route_with_shape = next(r['route_id'] for r in csv.DictReader(io.StringIO(good_tables['trips.txt'].decode('utf-8-sig'))) if r['shape_id'])
            # Regression: dates on either side of the stated range passed, though no service runs inside it.
            def around(rows):
                service = rows[0]['service_id']
                return [{'service_id': service, 'date': day, 'exception_type': '1'} for day in ('20990101', '20990301')]
            def only_dates(body):
                trips_ = list(csv.DictReader(io.StringIO(good_tables['trips.txt'].decode('utf-8-sig'))))
                service = next(csv.DictReader(io.StringIO(good_tables['calendar_dates.txt'].decode('utf-8-sig'))))['service_id']
                out, text = io.BytesIO(), io.StringIO()
                writer = csv.DictWriter(text, list(trips_[0]))
                writer.writeheader()
                writer.writerows({**r, 'service_id': service} for r in trips_)
                info = list(csv.DictReader(io.StringIO(good_tables['feed_info.txt'].decode('utf-8-sig'))))
                stated = io.StringIO()
                writer = csv.DictWriter(stated, list(info[0]))
                writer.writeheader()
                writer.writerows({**r, 'feed_start_date': '20990110', 'feed_end_date': '20990120'} for r in info)
                with zipfile.ZipFile(io.BytesIO(body)) as source, zipfile.ZipFile(out, 'w') as z:
                    for n in source.namelist():
                        if n != 'calendar.txt':
                            z.writestr(n, {'trips.txt': text.getvalue(), 'feed_info.txt': stated.getvalue()}.get(n) or source.read(n))
                return out.getvalue()
            # The same for calendar.txt: a gap between services, a weekday that never falls, and a day taken away.
            def runs(calendar, dates, window):
                feed = cli.Feed.__new__(cli.Feed)
                feed._validity = tuple(map(cli.gtfs_date, window))
                week = lambda days: {name: '1' if name in days else '0' for name in cli.WEEKDAYS}
                tables = {'calendar.txt': [dict(service_id=s, start_date=a, end_date=b, **week(days)) for s, a, b, days in calendar],
                          'calendar_dates.txt': [dict(service_id=s, date=d, exception_type=e) for s, d, e in dates]}
                feed.rows = lambda name, optional=False: iter(tables[name])
                return feed.serves_a_day({'a', 'b'})
            daily, window = cli.WEEKDAYS, ('20261221', '20261225')  # Monday to Friday
            for calendar, dates, wanted in (
                    ([('a', '20261201', '20261220', daily), ('b', '20261226', '20270131', daily)], [], False),
                    ([('a', '20261201', '20270131', ('sunday',))], [], False), ([('a', '20261201', '20270131', ('friday',))], [], True),
                    ([('a', '20261201', '20270131', ('friday',))], [('a', '20261225', '2')], False),
                    ([('a', '20261201', '20270131', ('friday',))], [('a', '20261225', '2'), ('b', '20261222', '1')], True),
                    ([('a', '20261201', '20270131', ('friday',)), ('b', '20261225', '20261225', daily)], [('a', '20261225', '2')], True)):
                check(runs(calendar, dates, window) is wanted, f'a service day inside the stated range: {wanted}')
            flip = lambda rows: rows.append({**rows[-1], 'exception_type': '2' if rows[-1]['exception_type'] == '1' else '1'})
            for body, words in [
                    (edited('stop_times.txt', again()), 'repeated stop_sequence in trip'),
                    (edited('stop_times.txt', again(stop_sequence='9999', arrival_time='00:00:01', departure_time='00:00:01')), 'times run backwards in trip'),
                    (edited('stop_times.txt', again(stop_sequence='9999', arrival_time='', departure_time='')), 'no start or end time for trip'),
                    (edited('calendar.txt', again()), 'is repeated'),
                    (edited('calendar_dates.txt', flip), 'has two entries for'),
                    (edited('shapes.txt', again()), 'repeated shape_pt_sequence in shape'),
                    (edited('shapes.txt', one_point), 'fewer than two points in shapes.txt'),
                    (without_shapes(current_bytes()), 'fewer than two points in shapes.txt'),
                    (only_dates(edited('calendar_dates.txt', around)), 'no service with trips runs on any day from 2099-01-10 to 2099-01-20'),
                    (edited('feed_info.txt', lambda rows: rows[0].update(feed_start_date='21000101', feed_end_date='21010101')), 'share no service dates')]:
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(body)):
                    code, out = run_main('feeds', '--feed', 'at', '--refresh', '--cache-dir', str(clean))
                check(code == 6 and words in out['error']['message'], f'feeds refuses a timetable with: {words}')
                # Regression: departures still answered from the damaged download, by whichever row came last.
                stop = next(csv.DictReader(io.StringIO(good_tables['stop_times.txt'].decode('utf-8-sig'))))['stop_id']
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(body)):
                    code, out = run_main('departures', '--feed', 'at', '--stop', stop, '--refresh', '--cache-dir', str(clean))
                    if 'shape' in words:  # departures do not use shapes
                        check('cannot be trusted' not in json.dumps(out), f'departures do not need: {words}')
                    else:
                        check(code == 6 and words in out['error']['message'], f'departures refuses a timetable with: {words}')
                    if words:
                        code, out = run_main('stops', '--feed', 'at', '--limit', '1', '--refresh', '--cache-dir', str(clean))
                        check(code == 0 and any('cannot be read' in w for w in out['meta']['warnings']), f'stops answers, with a warning: {words}')
                    if 'shape' in words:
                        code, out = run_main('shapes', '--feed', 'at', '--route', route_with_shape, '--refresh', '--cache-dir', str(clean))
                        check(code == 6 and words in out['error']['message'], f'shapes refuses: {words}')
                check({p.name: p.read_bytes() for p in clean.iterdir()} == kept, f'{words}: the good copy is kept')
            # Regression: a bad header or a missing table stopped every command, not only the ones that need it.
            def headless(table):
                first, _, rest = good_tables[table].partition(b'\n')
                return with_table(table, b'broken' + first.replace(b',', b',broken') + b'\n' + rest)
            def without(*tables):
                out = io.BytesIO()
                with zipfile.ZipFile(out, 'w') as z:
                    for n, content in good_tables.items():
                        if n not in tables:
                            z.writestr(n, content)
                return out.getvalue()
            def answers(body, *argv):
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(body)):
                    return run_main(*argv, '--feed', 'at', '--refresh', '--cache-dir', str(clean))
            calendars = ('calendar.txt', 'calendar_dates.txt')
            for body, table, well in ((headless('routes.txt'), 'routes.txt', ('stops',)), (without('routes.txt'), 'routes.txt', ('stops',)),
                                      (headless('stops.txt'), 'stops.txt', ('routes', 'trips')), (without('stop_times.txt'), 'stop_times.txt', ('stops', 'routes', 'trips')),
                                      (headless('calendar.txt'), 'calendar.txt', ('stops', 'routes', 'trips')), (without(*calendars), 'calendar.txt', ('stops', 'routes', 'trips')),
                                      (headless('feed_info.txt'), 'feed_info.txt', ('stops', 'routes', 'trips'))):
                for command in ('stops', 'routes', 'trips', 'departures', 'feeds'):
                    more = {'trips': ('--route', route_with_shape), 'departures': ('--stop', stop)}.get(command, ())
                    code, out = answers(body, command, *more)
                    if command in well:
                        check(code == 0 and out['results'] and any('cannot be read' in w and table in w for w in out['meta']['warnings']), f'{command} answers without {table}')
                    else:
                        check(code == 6 and table in out['error']['message'], f'{command} refuses without {table}: {out}')
                check({p.name: p.read_bytes() for p in clean.iterdir()} == kept, f'without {table} the good copy is kept')
            # With the calendars unreadable, feed_info still says when the timetable ended.
            with mock.patch.object(cli, 'nz_today', return_value=cli.date(9999, 12, 31)):
                check(answers(headless('calendar.txt'), 'stops')[0] == 5, 'an expired timetable with unreadable calendars is still expired')
            nothing = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(headless('calendar.txt'))) as broken_zip, zipfile.ZipFile(nothing, 'w') as z:
                for n in broken_zip.namelist():
                    if n != 'feed_info.txt':
                        z.writestr(n, broken_zip.read(n))
            code, out = answers(nothing.getvalue(), 'stops')
            check(code == 0 and any('may be out of date' in w for w in out['meta']['warnings']), 'unknown dates are said')
            # Regression: a calendar row that ends before it starts still set the dates, so a current timetable was called expired.
            def rollover(rows):
                for row in rows:
                    row.update(start_date='20261101', end_date='20261220')
                rows.append({**rows[-1], 'service_id': 'reversed', 'start_date': '20270124', 'end_date': '20261221'})
            old = edited('calendar.txt', rollover)
            newer = {'calendar.txt': zipfile.ZipFile(io.BytesIO(old)).read('calendar.txt')}
            for name, change in (('calendar_dates.txt', lambda rows: rows[:1] and [{**rows[0], 'date': '20261220'}]),
                                 ('feed_info.txt', lambda rows: rows[0].update(feed_start_date='20261101', feed_end_date='20270124'))):
                newer[name] = zipfile.ZipFile(io.BytesIO(edited(name, change))).read(name)
            rolled = io.BytesIO()
            with zipfile.ZipFile(rolled, 'w') as z:
                for n, content in good_tables.items():
                    z.writestr(n, newer.get(n, content))
            with mock.patch.object(cli, 'nz_today', return_value=cli.date(2026, 12, 22)):
                for command in ('stops', 'routes'):
                    code, out = answers(rolled.getvalue(), command)
                    check(code == 0 and any('ends before it starts' in w for w in out['meta']['warnings']), f'{command} goes by feed_info when a calendar row is damaged: {out}')
                check(answers(rolled.getvalue(), 'departures', '--stop', stop)[0] == 6, 'departures refuses the damaged calendar')
            # Regression: a row with no service ID, or for a service no trip uses, kept an ended timetable looking current.
            def without_info(name, change):
                out = io.BytesIO()
                with zipfile.ZipFile(io.BytesIO(edited(name, change))) as source_zip, zipfile.ZipFile(out, 'w') as z:
                    for n in source_zip.namelist():
                        if n != 'feed_info.txt':
                            z.writestr(n, source_zip.read(n))
                return out.getvalue()
            def calendar_with(service):
                def change(rows):
                    for row in rows:
                        row['end_date'] = '20270131'
                    rows.append({**rows[-1], 'service_id': service, 'end_date': '20281231'})
                return change
            with mock.patch.object(cli, 'nz_today', return_value=cli.date(2028, 1, 1)):
                code, out = answers(without_info('calendar.txt', calendar_with('')), 'feeds')
                check(code == 6 and 'service_id is blank' in out['error']['message'], 'a calendar row without a service ID is damage')
                code, out = answers(without_info('calendar.txt', calendar_with('unused')), 'feeds')
                check(code == 5 and 'ended on 2027-01-31' in out['error']['message'], 'an unused service does not extend the timetable')
                # Regression: a service that runs only on added dates kept its placeholder calendar dates as coverage.
                def off(rows):
                    for row in rows:
                        row.update({name: '0' for name in cli.WEEKDAYS}, end_date='20281231')
                def taken_away(rows):
                    for row in rows:
                        row.update({name: '0' for name in cli.WEEKDAYS}, friday='1', start_date='20271231', end_date='20280106')
                with zipfile.ZipFile(io.BytesIO(current_bytes())) as z:
                    services = sorted({r['service_id'] for r in csv.DictReader(io.StringIO(z.read('trips.txt').decode('utf-8-sig')))})
                def event(rows):
                    first = dict(rows[0])
                    rows[:] = [{**first, 'service_id': services[0], 'date': '20270115', 'exception_type': '1'},
                               *({**first, 'service_id': s, 'date': '20271231', 'exception_type': '2'} for s in services)]
                for change in (off, taken_away):
                    body = io.BytesIO()
                    dates = zipfile.ZipFile(io.BytesIO(edited('calendar_dates.txt', event))).read('calendar_dates.txt')
                    with zipfile.ZipFile(io.BytesIO(without_info('calendar.txt', change))) as z, zipfile.ZipFile(body, 'w') as target:
                        for n in z.namelist():
                            target.writestr(n, dates if n == 'calendar_dates.txt' else z.read(n))
                    code, out = answers(body.getvalue(), 'feeds')
                    check(code == 5 and 'ended on 2027-01-15' in out['error']['message'], f'placeholder dates do not extend the timetable ({change.__name__}): {out}')
            code, out = answers(edited('calendar_dates.txt', lambda rows: rows.append({**rows[-1], 'service_id': '', 'exception_type': '1'})), 'feeds')
            check(code == 6 and 'service_id is blank' in out['error']['message'], 'an added date without a service ID is damage')
            # Regression: a service no trip uses made a timetable where nothing runs look available.
            def idle(rows):
                for row in rows:
                    row.update({name: '0' for name in cli.WEEKDAYS})
                rows.append({**rows[-1], 'service_id': 'unused', **{name: '1' for name in cli.WEEKDAYS}})
            spare = {'calendar.txt': edited('calendar.txt', idle), 'calendar_dates.txt': edited('calendar_dates.txt', lambda rows: [{**rows[0], 'service_id': 'unused', 'exception_type': '1'}])}
            stalled = io.BytesIO()
            with zipfile.ZipFile(stalled, 'w') as z:
                for n, content in good_tables.items():
                    z.writestr(n, zipfile.ZipFile(io.BytesIO(spare[n])).read(n) if n in spare else content)
            for argv in (('feeds',), ('departures', '--stop', stop)):
                code, out = answers(stalled.getvalue(), *argv)
                check(code == 6 and 'no service with trips runs' in out['error']['message'], f'{argv[0]} refuses a timetable where no trip runs')
            # A publisher that supplies no shapes at all is fine.
            plain = without_shapes(edited('trips.txt', lambda rows: [r.update(shape_id='') for r in rows] and None))
            with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(plain)):
                check(run_main('feeds', '--feed', 'at', '--refresh', '--cache-dir', str(Path(tmp) / 'plain'))[0] == 0, 'a feed without shapes is available')
            before = Path(tmp) / 'before'
            before.mkdir()
            for body in (damaged, current_bytes()):
                (before / 'at.zip').write_bytes(body)
                (before / 'at.json').write_text(json.dumps({'source_url': cli.FEEDS['at']['source_url'], 'retrieved_at': cli.utc_now(), **cli.fingerprint(io.BytesIO(body))}))
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(current_bytes())) as asked:
                    for expected in (1, 1):  # downloaded once, then the checked copy is used
                        feed = cli.get_feed('at', before)
                        check(asked.call_count == expected and feed.unreadable is None, 'a copy saved without the checks is downloaded again')
                        feed.close()
            # Regression: a feed that was both expired and damaged reported only that it had expired.
            with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(damaged)), \
                    mock.patch.object(cli, 'nz_today', return_value=cli.date(9999, 12, 31)):
                code, out = run_main('feeds', '--feed', 'at', '--refresh', '--cache-dir', str(Path(tmp) / 'both'))
            check(code == 5 and 'expired timetable' in out['error']['message'] and 'cannot be read: stops.txt' in out['error']['message'], 'expiry and damage are both reported')
            # The same through a real refresh, whichever file is replaced and however it is written.
            def put(path, body):
                (pair / 'arriving').write_bytes(body)
                os.replace(pair / 'arriving', path)
            fresh = current_bytes()
            for swapped, replace in [(zipped, put), (noted, put), (zipped, Path.write_bytes), (noted, Path.write_bytes), (None, None)]:
                zipped.write_bytes(fresh)
                with zipped.open('rb') as stream:
                    noted.write_text(json.dumps({'source_url': cli.FEEDS['at']['source_url'], 'retrieved_at': retrieved, **hashed(stream)}))
                old = zipped.stat().st_ino
                def swap(stream):
                    # Only while the cached file itself is hashed, not the download.
                    ours = os.path.samestat(os.fstat(stream.fileno()), os.stat(zipped))
                    found = hashed(stream)
                    if ours and swapped:
                        replace(swapped, b'mine')
                    return found
                with (mock.patch.object(cli, 'fingerprint', side_effect=swap),
                      mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **kw: Response(fresh))):
                    feed = cli.get_feed('at', pair, refresh=True)
                feed.close()
                if swapped:
                    check(swapped.read_bytes() == b'mine' and feed.not_cached, f'{swapped.name} replaced during hashing survives a refresh')
                else:
                    check(not feed.not_cached and zipped.stat().st_ino != old, 'an untouched cache pair is still refreshed')
                check(sorted(p.name for p in pair.iterdir()) == ['at.json', 'at.zip'], 'a refresh leaves no temporary files')
            rest = [5] * (len(cli.FEEDS) - 4)
            for codes, expected in [([4, 5, 5, 5, *rest], 4), ([6, 5, 7, 5, *rest], 6)]:
                with mock.patch.object(cli, 'get_feed', side_effect=[cli.GTFSFailure('synthetic failure', c) for c in codes]):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        code = cli.main(['feeds', '--json'])
                    check(code == expected and json.loads(stdout.getvalue())['error']['code'] == expected,
                          'registry total-failure severity precedence')
            with mock.patch.object(cli.OPENER, 'open', side_effect=urllib.error.URLError('synthetic outage')):
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    code = cli.main(['shapes', '--feed', 'at', '--route', '101', '--refresh', '--cache-dir', str(cached)])
                check(code == 5 and not stderr.getvalue() and json.loads(stdout.getvalue())['error']['code'] == 5,
                      'GeoJSON download failure uses the JSON error envelope without --json')
            # A partial registry failure remains successful with record errors and warnings.
            (changed).write_bytes(current_bytes())
            good = cli.Feed(changed, 'at', retrieved)
            with mock.patch.object(cli, 'get_feed', side_effect=[good, *[cli.GTFSFailure('outage', 5) for _ in range(len(cli.FEEDS) - 1)]]):
                out = cli.feed_status(cli.parser(['feeds']).parse_args(['feeds']))
                check(len(out['results']) == len(cli.FEEDS) and len(out['meta']['warnings']) == len(cli.FEEDS) - 1 and
                      isinstance(out['meta']['source_url'], str) and out['results'][1]['error']['code'] == 5 and
                      'licence' not in out['results'][2], 'partial registry failure retains warnings and mixed-source provenance')
            with zipfile.ZipFile(FIXTURES / 'at-sample.zip') as z:
                tables = {n: z.read(n) for n in z.namelist()}
            invalid_bytes = io.BytesIO()
            with zipfile.ZipFile(invalid_bytes, 'w') as z:
                for n, content in tables.items():
                    z.writestr(n, content.replace(b'101-202', b'\xff', 1) if n == 'routes.txt' else content)
            with (mock.patch.object(cli, 'nz_today', return_value=cli.date(2026, 12, 22)),
                  mock.patch.object(cli.OPENER, 'open', return_value=io.BytesIO(invalid_bytes.getvalue()))):
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    code = cli.main(['routes', '--feed', 'at', '--refresh', '--cache-dir', str(cached), '--json'])
                check(code == 6 and json.loads(stdout.getvalue())['error']['type'] == 'schema_failure',
                      'non-UTF-8 downloaded table is a schema error, not invalid input')
            with mock.patch.object(cli.tempfile, 'NamedTemporaryFile', side_effect=OSError('synthetic cache permissions')):
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    code = cli.main(['routes', '--feed', 'at', '--refresh', '--cache-dir', str(cached), '--json'])
                check(code == 6 and json.loads(stdout.getvalue())['error']['type'] == 'schema_failure',
                      'cache filesystem failure remains code 6, separate from network errors')
            # Safe redirects permit same-host HTTPS and reject protocol/host escapes.
            handler = cli.SafeRedirectHandler()
            request = cli.urllib.request.Request(cli.FEEDS['orbus']['source_url'])
            redirect = handler.redirect_request(request, None, 307, 'redirect', {},
                                                 'https://www.orc.govt.nz/media/synthetic.zip')
            check(redirect.full_url.endswith('/media/synthetic.zip'), 'same-host HTTPS redirect permitted')
            # Build the excluded hostname so the outbound URL scanner does not
            # mistake a deliberately rejected test target for an actual endpoint.
            for url in ['http://www.orc.govt.nz/feed.zip', 'ftp://www.orc.govt.nz/feed.zip',
                        'https://example.invalid/feed.zip', 'https://' + '.'.join(('orc', 'govt', 'nz')) + '/feed.zip']:
                try:
                    handler.redirect_request(request, None, 307, 'redirect', {}, url)
                except cli.GTFSFailure as exc:
                    check(exc.code == 7, 'unsafe redirect rejected: ' + url)
                else:
                    raise AssertionError('unsafe redirect must fail')
            with mock.patch.object(cli.OPENER, 'open', return_value=io.BytesIO(current_bytes())), \
                 mock.patch.object(cli.time, 'monotonic', side_effect=[0, 0, 51]):
                try:
                    cli.get_feed('at', cached, refresh=True)
                except cli.GTFSFailure as exc:
                    check(exc.code == 5 and '50 s' in str(exc), 'slow download deadline maps to upstream failure')
                else:
                    raise AssertionError('deadline must fail')
            meta = json.loads((cached / 'at.json').read_text())
            meta['sha256'] = 'mismatched-cache'
            (cached / 'at.json').write_text(json.dumps(meta))
            with mock.patch.object(cli.OPENER, 'open', return_value=io.BytesIO(current_bytes())) as transport:
                test = cli.get_feed('at', cached)
                try:
                    check(not test.cached and transport.called, 'cache identity mismatch forces a new validated download')
                finally:
                    test.close()
            # --cache-dir can be any folder, so only files a sidecar proves this skill wrote are replaced.
            sidecar = json.dumps({'source_url': cli.FEEDS['at']['source_url'], 'retrieved_at': retrieved, 'checks': cli.CHECKS,
                                  **cli.fingerprint(io.BytesIO(current_bytes()))})
            for number, files in enumerate(({'at.zip': b'my own zip'}, {'at.json': b'{"mine": 1}'},
                                            {'at.zip': b'my own zip', 'at.json': b'[]'},
                                            {'at.zip': b'my own zip', 'at.json': sidecar.encode()})):
                own = tmp / f'own{number}'; own.mkdir()
                for name, content in files.items():
                    (own / name).write_bytes(content)
                with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **k: io.BytesIO(current_bytes())):
                    code, out = run_main('stops', '--feed', 'at', '--limit', '1', '--refresh', '--cache-dir', str(own))
                check(code == 0 and len(out['results']) == 1 and any('was not cached' in w for w in out['meta']['warnings']) and
                      {p.name: p.read_bytes() for p in own.iterdir()} == files,
                      'a download never replaces files the skill did not write: ' + ', '.join(files))
            for name in ('at.zip', 'at.json'):
                (cached / name).unlink()
            with mock.patch.object(cli.OPENER, 'open', side_effect=lambda *a, **k: io.BytesIO(current_bytes())):
                for _ in range(2):
                    code, out = run_main('stops', '--feed', 'at', '--limit', '1', '--refresh', '--cache-dir', str(cached))
                    check(code == 0 and not any('was not cached' in w for w in out['meta']['warnings']),
                          'an empty cache, and the skill\'s own files, are written normally')
            with mock.patch.object(cli.OPENER, 'open', side_effect=AssertionError('fresh registry cache must not request')):
                out = cli.feed_status(cli.parser(['feeds', '--feed', 'at', '--cache-dir', str(cached)]).parse_args(
                    ['feeds', '--feed', 'at', '--cache-dir', str(cached)]))
                check(out['results'][0]['cached'], 'feeds honours fresh cache and max-age')
            terminal_rows = list(f.rows('stop_times.txt'))
            terminal = max((r for r in terminal_rows if r['trip_id'] == first['trip_id']),
                           key=lambda r: int(r['stop_sequence']))
            terminal['pickup_type'] = '0'  # Synthetic terminal that still permits pickup.
            modified_zip(changed, {'stop_times.txt': terminal_rows})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                result = cli.departures(test, args('departures', '--stop', terminal['stop_id'], '--date', source['service_date']))
                check(any(r['trip_id'] == first['trip_id'] and r['terminates'] for r in result['results']),
                      'terminal arrivals are explicitly flagged')
                # Regression: pick-ups that must be arranged first looked like any other in the text answer.
                for kind, said in (('2', 'phone the operator'), ('3', 'arrange it with the driver'), ('0', '')):
                    text = io.StringIO()
                    with contextlib.redirect_stdout(text):
                        cli.human({**result, 'results': [{**result['results'][0], 'pickup_type': kind}]})
                    check(said in text.getvalue() and (said or 'only if' not in text.getvalue()), text.getvalue())
            finally:
                test.close()
            modified_zip(changed, {'frequencies.txt': [dict(frequency, trip_id='synthetic-unrelated-trip')]})
            test = cli.Feed(changed, 'at', source['retrieved_at'])
            try:
                result = cli.departures(test, args('departures', '--stop', source['stop_id'], '--date', source['service_date']))
                check(result['meta']['total'] == 3 and any('frequency' in w for w in result['meta']['warnings']),
                      'unrelated frequency trips warn without blocking fixed departures')
            finally:
                test.close()
            check(cli.mode('0') == cli.mode('900') == 'tram' and
                  all(cli.mode(str(n)) == 'cable' for n in (5, 6, 7, 1300, 1400, 1499)) and
                  cli.mode('9999') == 'other', 'tram, cable and other route modes are selectable')
    finally:
        f.close()
    regional_checks(source, check)
    return assertions


if __name__ == '__main__':
    result = run_contract_test(SKILL)
    if result == 0:
        try:
            count = fixture_checks()
            print(f'[PASS] contract {count} GTFS fixture checks')
        except Exception as exc:
            print('[FAIL] fixture ' + str(exc))
            raise SystemExit(1)
    raise SystemExit(result)
