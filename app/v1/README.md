# Afromaps app feed (guide-feed, version 1)

Built by `scripts/app_feed.py` at the end of every `scripts/build.py` run. Do not edit these files by hand.

The free Afromaps phone app downloads them so every listing works without a signal. Every guide in the family
(veterans, Mobility Talk, Yoga Mom Talk, Find Bingo, The Reefer, Abuse of Office, Nina's Map) publishes the same format
at its own `/app/v1/`.

- `manifest.json`: the guide, its categories, and one entry per region with its file, listing count, size, SHA-1,
  a box around its points and the newest check date. `edition` changes whenever any region file changes.
- `regions/<code>.json`: every listing in one region (`oh`, the other states and `dc`, `us` for U.S.-wide, `world`).

Each listing has `id`, `name`, `category`, `categories`, `group`, `region`, `place`, `summary`, `who`, `how_to_start`,
`phone`, `email`, `web`, `address` (street address or null), `points` (each with `precision`: `address` or `city`),
`source` (`url` and `checked` date), `page` (the listing on afromaps.org), and `more` (every other field the data
has). `source_records` and `irs` carry everything `data/sources/records.json` holds for the listing.
