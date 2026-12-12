# Security

## Reporting a vulnerability

Report security problems **privately**: use **Security → Report a vulnerability** on this repository, or email
yobie AT ieee DOT org with “Philippine Budget Explorer security” in the subject. Data errors (a wrong number)
are not security issues: open a normal issue with the DBM source that shows the correct figure.

## Verifying the published data

Every file in `results/` is produced by `.github/workflows/build.yml`, listed in `results/SHA256SUMS` and signed
with a build-provenance attestation (Sigstore):

```bash
gh attestation verify meta.json --repo YobieBenjamin/philippine-budget-explorer
curl -sO https://yobiebenjamin.github.io/philippine-budget-explorer/results/SHA256SUMS && sha256sum -c SHA256SUMS
```

## Design

- Static files only; no accounts, cookies, analytics or third-party scripts, styles or fonts.
- Content-Security-Policy: scripts and data only from the site itself; no plugins, `<base>` or form submission.
- Every string from the data is HTML-escaped; links from data are accepted only with `http:`/`https:`.
- The URL fragment holds only view state, each value validated; it cannot change where data is loaded from.
- CSV exports neutralise cells that spreadsheet programs would treat as formulas.
- The build job that downloads and parses outside files has a read-only token; only the publish job can write.
- Downloads are accepted only if they are real spreadsheets, zips, JSON or PDFs (not HTML error pages), and
  every year must pass its total checks before it is published.
