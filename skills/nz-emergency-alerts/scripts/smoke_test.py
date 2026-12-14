#!/usr/bin/env python3
import importlib.util, json, subprocess, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
SKILL = Path(__file__).resolve().parents[1]; CLI = SKILL / "scripts" / "cli.py"
spec = importlib.util.spec_from_file_location("cap_cli", CLI); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
body = (SKILL / "tests" / "fixtures" / "cap-atom.xml").read_bytes(); status, alerts, linked = mod.parse_feed(body, "https://alerthub.civildefence.govt.nz/atom/pwp", "2026-07-19T00:00:00Z")
assert status["updated"] and alerts[0]["id"] == "NZ-TEST-1" and alerts[0]["instruction"] == "Move to high ground."
assert mod.point_in_polygon(-41.5, 174.5, alerts[0]["areas"][0]["polygons"][0]); assert not mod.point_in_polygon(-40, 174.5, alerts[0]["areas"][0]["polygons"][0])
assert mod.point_in_circle(-41.2865, 174.7762, "-41.2865,174.7762 10") and linked == ["https://alerthub.civildefence.govt.nz/alerts/NZ-LINKED.xml"]
active = mod.active_alerts(alerts, datetime(2026, 7, 19, 12, tzinfo=timezone.utc)); assert {row["id"] for row in active} == {"NZ-TEST-1", "NZ-CIRCLE"}
update = {**alerts[0], "id": "NZ-TEST-1-UPDATE", "sent": "2026-07-19T00:05:00Z", "message_type": "Update", "references": "official@example.govt.nz,NZ-TEST-1,2026-07-19T00:00:00Z"}
assert {row["id"] for row in mod.active_alerts([alerts[0], update], datetime(2026, 7, 19, 12, tzinfo=timezone.utc))} == {"NZ-TEST-1-UPDATE"}
assert mod.feed_health(status, datetime(2026, 7, 19, 0, 10, tzinfo=timezone.utc))["healthy"] is True
assert mod.feed_health(status, datetime(2026, 7, 19, 1, 0, tzinfo=timezone.utc))["stale"] is True
try: mod.parse_feed(b"<html></html>", "https://alerthub.civildefence.govt.nz/atom/pwp", "2026-07-19T00:00:00Z")
except ValueError: pass
else: raise AssertionError("HTML must not parse as a healthy CAP feed")
malicious = body.replace(b'/alerts/NZ-LINKED.xml', b'https://example.com/alert.xml')
try: mod.parse_feed(malicious, "https://alerthub.civildefence.govt.nz/atom/pwp", "2026-07-19T00:00:00Z")
except ValueError: pass
else: raise AssertionError("linked entries must stay on the declared alert host")
root = ET.fromstring(body)
template = ET.tostring(root.find(f"{{{mod.ATOM_NS}}}entry/{{{mod.CAP_NS}}}alert"))
detail_bodies = {
    "https://alerthub.civildefence.govt.nz/alerts/first.xml": template.replace(b"NZ-TEST-1", b"NZ-FIRST"),
    "https://alerthub.civildefence.govt.nz/alerts/target.xml": template.replace(b"NZ-TEST-1", b"NZ-TARGET"),
}
fetched = []
def fake_fetch(url, **_kwargs):
    fetched.append(url)
    return detail_bodies[url], "application/xml", url
linked_alerts = mod.fetch_linked_alerts(list(detail_bodies), "2026-07-19T00:00:00Z", fetcher=fake_fetch)
target = [alert for alert in linked_alerts if alert["id"] == "NZ-TARGET"][:1]
assert [alert["id"] for alert in target] == ["NZ-TARGET"]
assert fetched == list(detail_bodies), "linked fetches must not be truncated by output --limit"
try: mod.fetch_linked_alerts([f"https://alerthub.civildefence.govt.nz/alerts/{index}.xml" for index in range(mod.MAX_LINKED_ENTRIES + 1)], "2026-07-19T00:00:00Z", fetcher=fake_fetch)
except ValueError: pass
else: raise AssertionError("oversized linked-entry feeds must fail closed")
print("[PASS] fixture CAP 1.2 fields and polygon point matching")
print("[PASS] complete bounded linked-entry retrieval precedes result filtering")
cancel_xml = (
    '<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">'
    "<identifier>NZ-TEST-1-CANCEL</identifier>"
    "<sender>official@example.govt.nz</sender>"
    "<sent>2026-07-19T01:00:00Z</sent>"
    "<status>Actual</status>"
    "<msgType>Cancel</msgType>"
    "<scope>Public</scope>"
    "<references>official@example.govt.nz,NZ-TEST-1,2026-07-19T12:00:00+12:00</references>"
    "</alert>"
)
cancel_alert = mod.parse_cap(ET.fromstring(cancel_xml), "https://alerthub.civildefence.govt.nz/alerts/cancel.xml", "2026-07-19T01:05:00Z")
assert cancel_alert["message_type"] == "Cancel" and cancel_alert["areas"] == []
offset_alert = {**alerts[0], "sent": "2026-07-19T12:00:00+12:00"}
assert mod.active_alerts([offset_alert, cancel_alert], datetime(2026, 7, 19, 2, tzinfo=timezone.utc)) == [], "Cancel sent at 01:00Z must cancel Alert sent at 12:00+12:00 (00:00Z)"
ack_xml = (
    '<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">'
    "<identifier>NZ-TEST-1-ACK</identifier>"
    "<sender>official@example.govt.nz</sender>"
    "<sent>2026-07-19T01:00:00Z</sent>"
    "<status>Actual</status>"
    "<msgType>Ack</msgType>"
    "<scope>Public</scope>"
    "<references>official@example.govt.nz,NZ-TEST-1,2026-07-19T12:00:00+12:00</references>"
    "</alert>"
)
ack_alert = mod.parse_cap(ET.fromstring(ack_xml), "https://alerthub.civildefence.govt.nz/alerts/ack.xml", "2026-07-19T01:05:00Z")
assert ack_alert["message_type"] == "Ack" and ack_alert["areas"] == []
active_after_ack = mod.active_alerts([offset_alert, ack_alert], datetime(2026, 7, 19, 2, tzinfo=timezone.utc))
assert [row["id"] for row in active_after_ack] == ["NZ-TEST-1"], f"Ack must neither cancel referenced alerts nor be emitted as active, got {[row['id'] for row in active_after_ack]!r}"
error_xml = ack_xml.replace("NZ-TEST-1-ACK", "NZ-TEST-1-ERROR").replace("<msgType>Ack</msgType>", "<msgType>Error</msgType>")
error_alert = mod.parse_cap(ET.fromstring(error_xml), "https://alerthub.civildefence.govt.nz/alerts/error.xml", "2026-07-19T01:05:00Z")
assert error_alert["message_type"] == "Error" and error_alert["areas"] == []
active_after_error = mod.active_alerts([offset_alert, ack_alert, error_alert], datetime(2026, 7, 19, 2, tzinfo=timezone.utc))
assert [row["id"] for row in active_after_error] == ["NZ-TEST-1"], f"Error must neither cancel referenced alerts nor be emitted as active, got {[row['id'] for row in active_after_error]!r}"
assert mod.area_matches_region(alerts[0]["areas"], "test square") is True
assert mod.area_matches_region(alerts[0]["areas"], "polygons") is False
assert mod.point_in_circle(41.2865, -5.2238, "-41.2865,174.7762 10") is False
print("[PASS] fixture CAP 1.2 info-less Cancel/Ack/Error, timezone sort, region matching, and antipodal circle")
rss_body = (SKILL / "tests" / "fixtures" / "cap-rss.xml").read_bytes()
rss_status, rss_alerts, rss_linked = mod.parse_feed(rss_body, "https://alerts.metservice.com/cap/rss", "2026-07-19T00:00:00Z")
assert rss_status["title"] == "Metservice Public CAP Alerts" and rss_status["updated"] == "2026-07-19T00:00:00Z"
assert rss_alerts == [] and rss_linked == ["https://alerts.metservice.com/cap/synthetic-warning.xml"]
rss_malicious = rss_body.replace(b"https://alerts.metservice.com/cap/synthetic-warning.xml", b"https://example.com/alert.xml")
try: mod.parse_feed(rss_malicious, "https://alerts.metservice.com/cap/rss", "2026-07-19T00:00:00Z")
except ValueError: pass
else: raise AssertionError("RSS linked entries must stay on the declared alert host")
try: mod.parse_feed(rss_body.replace(b"<pubDate>Sun, 19 Jul 2026 12:00:00 +1200</pubDate>", b"", 1), "https://alerts.metservice.com/cap/rss", "2026-07-19T00:00:00Z")
except ValueError: pass
else: raise AssertionError("an RSS channel without pubDate must fail closed")
print("[PASS] fixture MetService CAP RSS channel parsing and link allowlist")
r = subprocess.run([sys.executable, str(CLI), "--help"], capture_output=True, text=True, timeout=10); assert r.returncode == 0
print("[PASS] contract CLI help is executable")
for coordinate_args in (("--lat", "91", "--lon", "174"), ("--lat", "-41", "--lon", "181"), ("--lat", "nan", "--lon", "174")):
    invalid = subprocess.run([sys.executable, str(CLI), "near", *coordinate_args, "--json"], capture_output=True, text=True, timeout=10)
    assert invalid.returncode == 2 and "invalid_input" in invalid.stderr and "blocked" not in invalid.stderr
print("[PASS] invalid near coordinates fail before network access")
r = subprocess.run([sys.executable, str(CLI), "feed-status", "--json"], capture_output=True, text=True, timeout=60)
if r.returncode == 0:
    payload = json.loads(r.stdout)
    feeds = {row.get("feed") for row in payload["data"]}
    warned = set()
    for w in payload["warnings"]:
        if "unavailable" in w:
            if "NEMA" in w: warned.add("nema")
            if "MetService" in w: warned.add("metservice")
    assert any(row.get("healthy") is True for row in payload["data"])
    assert feeds | warned >= {"nema", "metservice"}, f"every feed must be present or explicitly warned about; got feeds={feeds} warned={warned}"
    print("[PASS] live official CAP feed status (NEMA + MetService accounted for)")
elif r.returncode in {4, 5}:
    print(f"[SKIP] network official CAP feed unavailable: {r.stderr.strip()}")
else: print(r.stderr, file=sys.stderr); raise SystemExit(1)
