#!/usr/bin/env python3
import json, subprocess, sys
from pathlib import Path
S=Path(__file__).resolve().parents[1];sys.path.insert(0,str(S.parents[1]/"lib"))
from parliament_members import matches_member_name,parse_members,parse_profile
source="https://www3.parliament.nz/en/mps-and-electorates/members-of-parliament/"
rows=parse_members((S/"tests/fixtures/members.html").read_text(),source,"2026-07-19T00:00:00Z")
assert rows[0]["party"]=="NZ First Party" and rows[0]["member_type"]=="list" and rows[1]["electorate"]=="Waitaki"
profile=parse_profile((S/"tests/fixtures/profile.html").read_text(),rows[0]["source_url"],"2026-07-19T00:00:00Z")
assert profile["current_roles"][0]["subject"]=="Rural Communities" and profile["official_parliament_emails"]==["Mark.Patterson@parliament.govt.nz"]
assert {role["kind"] for role in profile["current_roles"]}=={"Portfolio","Select Committee"} and profile["record_status"]=="current"
print("[PASS] fixture MP directory, current roles and official contact")
# Regression: per-row link extraction (no off-by-one shift on unlinked/multi-linked rows),
# Firstname Surname lookup, tag-before-unescape, <dt>/<dd> published date, and footer email exclusion
tricky_members="""<table><thead><tr><th><a href="/en/mps-and-electorates/members-of-parliament/?sort=name">Surname, Firstname</a></th><th>Party</th><th>Electorate</th></tr></thead>
<tbody>
<tr><td>Vacant Seat &lt;pending&gt;</td><td>Independent</td><td>List</td></tr>
<tr><td><a href="/en/mps-and-electorates/members-of-parliament/patterson-mark/?a=1&amp;b=2"><img src="x"/></a><a href="/en/mps-and-electorates/members-of-parliament/patterson-mark/?a=1&amp;b=2">Patterson, Mark</a></td><td>NZ First Party</td><td>List</td></tr>
<tr><td><a href="/en/mps-and-electorates/members-of-parliament/anderson-miles/">Anderson, Miles</a></td><td>National Party</td><td>Waitaki</td></tr>
</tbody></table>"""
tricky_rows=parse_members(tricky_members,source,"2026-07-19T00:00:00Z")
assert tricky_rows[0]["source_url"]==source and "<pending>" in tricky_rows[0]["name"]
assert tricky_rows[1]["source_url"]=="https://www3.parliament.nz/en/mps-and-electorates/members-of-parliament/patterson-mark/?a=1&b=2"
assert tricky_rows[2]["source_url"]=="https://www3.parliament.nz/en/mps-and-electorates/members-of-parliament/anderson-miles/"
assert matches_member_name("Patterson, Mark","Mark Patterson") and matches_member_name("Patterson, Mark","Patterson, Mark")
tricky_profile="""<html><body><header><a href="mailto:parlinfo@parliament.govt.nz">Info</a></header>
<main><h1>Hon Mark Patterson</h1><dl><dt>Published date:</dt><dd>19 Apr 2026</dd></dl>
<h2><span>Current Roles</span></h2>
<table><tr><th>Portfolio</th><th>Role</th></tr><tr><td>Rural Communities</td><td>Minister</td></tr></table>
<p>Mark.Patterson@parliament.govt.nz</p></main>
<footer>Contact webmaster@parliament.govt.nz</footer></body></html>"""
parsed_tricky=parse_profile(tricky_profile,tricky_rows[1]["source_url"],"2026-07-19T00:00:00Z")
assert parsed_tricky["published_date"]=="19 Apr 2026"
assert parsed_tricky["current_roles"] and parsed_tricky["current_roles"][0]["subject"]=="Rural Communities"
assert parsed_tricky["official_parliament_emails"]==["Mark.Patterson@parliament.govt.nz"]
nested_chrome_profile="""<html><body>
<header><nav aria-label="Primary"><a href="/">Home</a></nav><a href="mailto:parlinfo@parliament.govt.nz">parlinfo@parliament.govt.nz</a></header>
<nav><nav>Inner</nav><a href="mailto:nav-nested@parliament.govt.nz">Nav</a></nav>
<main><h1>Hon Mark Patterson</h1><p><a href="mailto:Mark.Patterson@parliament.govt.nz">Email MP</a></p></main>
<footer><nav>Links</nav>Contact webmaster@parliament.govt.nz</footer>
</body></html>"""
parsed_nested=parse_profile(nested_chrome_profile,tricky_rows[1]["source_url"],"2026-07-19T00:00:00Z")
assert parsed_nested["official_parliament_emails"]==["Mark.Patterson@parliament.govt.nz"],parsed_nested["official_parliament_emails"]
print("[PASS] fixture per-row MP link alignment, Firstname Surname match, and scoped profile parsing")
r=subprocess.run([sys.executable,str(S/"scripts/cli.py"),"list","--limit","2","--json"],capture_output=True,text=True,timeout=45)
if r.returncode==0:
 payload=json.loads(r.stdout);assert payload["data"] and all(x["party"] for x in payload["data"]);print("[PASS] live Parliament MP directory")
elif r.returncode in {4,5}:print(f"[SKIP] Parliament source unavailable: {r.stderr.strip()}")
else:print(r.stderr,file=sys.stderr);raise SystemExit(1)
