# Amendments: who proposed a change

Only rows that point to an official record are shown on the site.

- `curated.csv`: rows a person has checked against the source page (`reviewed` = `yes`).
- `extracted/`: rows read by machine from the Senate documents in `sources.json` by
  `pipeline/extract_amendments.py` (`reviewed` = `no`; labelled “read by machine” on the site).

Columns: `fiscal_year, chamber, proponent, agency, item, amount_thousand_php, action, source_title, source_url,
source_page, excerpt, reviewed`. `agency` is matched to DBM's agency list by name or department acronym.
`source_url` must be an `http(s)` link to the official document; rows without one are dropped.

To add a document, add its URL to `sources.json`. To confirm a machine-read row, copy it to `curated.csv`
and set `reviewed` to `yes`. The House of Representatives does not publish its members' individual
amendments; House changes appear on the site only as changes, without names.
