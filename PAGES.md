# Free Afromaps pages

Black-owned businesses, churches and community groups can get a free page at
`afromaps.org/b/<slug>.html`. Owners ask by email or through the "Get a free web page"
option on `add.html`. Travis forwards the email; Claude builds the page.

## Turning an email into a page

1. Only build a page the owner asked for. Use only what they sent (plus their own
   website or social pages). Never invent hours, prices or contact details.
2. Add an entry to `data/pages.json` under `pages`:

```json
{
  "slug": "business-name-city",
  "name": "Business Name",
  "kind": "Soul food restaurant",
  "city": "columbus",
  "neighborhood": "King-Lincoln District",
  "tagline": "One line in their own words",
  "about": "A paragraph or two.\n\nBlank line between paragraphs.",
  "offers": ["Dine-in and carryout", "Catering"],
  "hours": ["Tue-Sat 11am-8pm", "Sun 12pm-6pm"],
  "phone": "(614) 555-0100",
  "email": "owner@example.com",
  "address": "123 Example Ave, Columbus, OH 43203",
  "links": {"website": "", "facebook": "", "instagram": "", "tiktok": "", "order": "", "book": ""},
  "photos": ["storefront.jpg"],
  "listing_id": "oh-columbus-business-name",
  "confirmed": "YYYY-MM-DD"
}
```

   - `city` is a key from `CITIES` in `scripts/build.py` (use `town` instead for a place
     without a city page). Leave out any field they did not send.
   - Photos go in `assets/pages/<slug>/`, only photos the owner sent.
   - `listing_id` links their card on the city page to this page. If they are not listed
     yet, also add a listing to `data/resources/oh.json` with `need: "shop"`, their own
     site or social page as `url` and `source`, and `what` ending in
     "Listed as Black-owned by the owner."
   - `confirmed` is the date of their email. Ask them to reconfirm once a year.
3. Run `python3 scripts/build.py && python3 tests/test_site.py`, open the PR, merge when
   CI passes, and reply to the owner with the link.

Pages are free. Money raised through Afromaps stays in the community where it was raised.
