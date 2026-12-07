# Afromaps

A free guide for Black communities, live at https://afromaps.org/. It leads with the tools neighbors use to build community together (starting and running a group, owning land and buildings, funding the work, places to meet, mutual aid, leadership and civic power, organizations to join, culture and history), then the help people need along the way (legal aid and record sealing, health, housing, Black-owned business, school and HBCUs, jobs, cannabis law, veterans). Ohio, U.S. and international resources.

Co-founded by Gerald Moore Jr. and Travis Vought.

## How it works

- `data/` holds everything: `site.json` (name, founders, contact), `needs.json` (the sections and their first steps), `resources/oh.json` and `resources/us.json` (one listing each, with its official source and the date it was checked), `howto/nonprofit.json` (the Ohio nonprofit steps) and `map/ohio.json` (the Ohio outline, from the U.S. Census Bureau via us-atlas).
- `python3 scripts/build.py` writes every page. Edit `data/`, never the built `.html` files.
- Keep every field the source gives; pages choose what to show.
- `data/sources/records.json` holds, for each map listing (by `id`), everything its sources gave: the address on its own website, its IRS Business Master File row, and the Census geocoder's match. `scripts/addresses.py` writes it in GitHub Actions (`.github/workflows/addresses.yml`, monthly). The Near me map puts a listing at its street address when the record has a point, otherwise at its city's center. Don't hand-edit it; a PO box or a small group's possible home address is never used.
- `python3 tests/test_site.py` checks the pages: one h1 per page, skip link, icons hidden from screen readers, internal links and anchors, https sources, and that every listing shows up.
- GitHub Actions runs both on every push and fails if a built page is out of date.
- GitHub Pages serves the `main` branch; `CNAME` points it at afromaps.org.

## Adding a listing

Add an entry to `data/resources/oh.json` (Ohio) or `us.json` (national) with `id`, `name`, `place`, `need` (a key from `needs.json`), optional `also`, `what`, `who`, `start`, optional `phone`, `url`, `source` and `checked` (YYYY-MM-DD). Only list what the organization's own site or a government page says. Then build and test.

Other states each get one file, `data/resources/<st>.json` (for example `ga.json`), in the same format, plus an entry in `data/states.json`. Building makes `states/<state>.html` for every state that has a file, and `states.html` lists them. Every state and DC now has a file; grow them with community-building listings first.

Listings that apply to everyone (Medicaid, job and disability help, energy bills, veterans' claims, clearing a cannabis record, charity bingo licenses) are copied from the team's other guides into `data/shared/` by `python3 scripts/import_shared.py`, which reads local clones of those repositories. Each copied listing names its guide (`from`) and keeps that guide's source and check date. Rerun it after adding a state, then build.

International listings live in `data/resources/world.json`. Include the country and region served, name, category, description, language of the source page, official HTTPS URL and checked date. Building generates the searchable world directory and a static page for every represented country.

Corrections and new listings: travis@vethomeguard.org.
