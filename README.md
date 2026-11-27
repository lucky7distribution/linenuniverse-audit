# Linen Universe public website audit

Existing dashboard: https://linenuniverse-audit.vercel.app/

## Refresh the report

With Python 3.12+ installed, run from this repository:

```powershell
python scripts/run_audit.py
```

This retrieves robots.txt and the sitemap again, crawls all current sitemap URLs,
discovers category links in their fresh HTML, and checks the category URLs absent
from the sitemap. It does not submit forms, log in, place orders or change Odoo.
Request starts share a minimum 0.5-second interval. HTTP 404, 429 and server errors
are checked again with a fresh request. Timeout/network failures remain unverified.

After validation, commit and push this repository to its existing Vercel-linked
branch. Odoo.sh and the separate Odoo modules repository do not publish this app.
Alternatively, after this workflow is pushed, an authorized repository maintainer
can use **GitHub → Actions → Refresh public website audit → Run workflow**.
The workflow uses the repository's built-in token, with no production Odoo credentials.
If branch protection or GitHub-triggered Vercel builds block its push/deployment,
download the action artifact and publish through the repository's permitted process.

## Freshness and cache handling

- Every crawl uses new HTTP requests, `Cache-Control: no-cache, no-store, max-age=0`,
  `Pragma: no-cache`, and a unique `_linen_audit` query nonce per request.
- The nonce is removed from reported URLs. Real product/filter parameters are preserved.
- Each record stores its UTC check time, response cache headers and response SHA-256.
  Origin-side caches, including Odoo's generated sitemap cache, cannot be forcibly
  purged by this public crawler. No claim of an origin cache purge is made.
- Raw JSONL evidence files are retained. There is no response cache or old-results fallback.
- Incomplete/mismatched runs are rejected before replacing the published dataset.
- Completed runs are saved under `audit-data/runs/<run-id>/`. `latest.json` selects
  both datasets together and contains their hashes; the browser verifies them.
- Vercel data routes use browser/CDN `no-store`. The loader also uses unique query
  nonces and `fetch(..., {cache: 'no-store'})`.
- **Reload published results** fetches the latest published dataset. It does not
  start a crawl or turn an old report into new measurements. The report displays
  the crawl timestamp and warns when it is more than 24 hours old.
- `audit-data/history.json` lists retained reports. Comparisons distinguish
  no-longer-detected URL findings from proven repairs to old destinations.

## Scope and interpretation

This refresh follows the existing application's scope: sitemap pages and linked
non-sitemap category paths, excluding category query/pagination combinations.
It is not a complete arbitrary-link crawl. Off-host canonical tags, metadata,
H1 headings, linked-category HTTP errors/redirects and image alternative markup
are measured from fresh public HTML. Duplicate metadata needs intent review.
Missing alt attributes are separate from explicit empty alternatives; decorative
markers are excluded, and empty alternatives require contextual review.
The older combined missing/empty-alt count is not directly comparable.

External-link status, full schema validation, rendered/mobile functionality,
Core Web Vitals and Google indexing/traffic remain unmeasured. This update does
not implement every feature in the master brief.

## Measured score and extended checks

The custom **Measured audit score** uses methodology `public-checks-v1`:
average applicable URL pass rates within each category, weight their unrounded
rates, divide by the available weight and round the result to a whole number.
The report exposes every rule's numerator and denominator. Empty populations
are unscored. It is not a Google, Lighthouse or complete website-health score.
No historical score comparison is available before this methodology.

| Measured category | Weight | Checks |
| --- | ---: | --- |
| Crawlability | 20 | Sitemap HTTP status, redirects, noindex |
| Canonical markup | 15 | One canonical matching final URL |
| On-page metadata and headings | 15 | Title, description, H1, exact metadata duplicates |
| Product description content | 15 | Text in dedicated ecommerce/website description containers |
| Linked category destinations | 10 | All currently linked category HTTP status and redirects, using sitemap and supplemental evidence |
| Product schema field checks | 5 | JSON-LD parsing, Product/ProductGroup, group identifiers, offer availability |

These measured categories cover up to 80 of the reference 100 weight points.
Performance (10), rendered functionality/UX (5), and accessibility/security (5)
remain unscored. Coverage is not a statistical confidence estimate.

Five additional checks read fresh public HTML: missing ProductGroup identifiers,
omitted offer availability, empty dedicated product descriptions, another
business named in Terms of Service, and editor instructions left in sales terms.
Availability is recommended markup, not a critical Google eligibility error.
The policy business identity requires owner review; its legal relationship is
unknown. Policy content and contextual empty-alt reviews do not reduce the score.
Descriptions require verified product facts, not generated specifications.
These checks do not replace full rich-results validation or legal review.
Redirect findings include actual source-page samples to avoid assuming every
link comes from navigation.

## URL checklist and resolution verification

Every issue exposes its full affected URL list as clickable links with one checkbox
per issue + URL. Source-page lists are also complete where the crawler collected them.
The URL explorer defaults to all URLs, with optional 50/100-row pagination.

Tick **Changes made — request recheck** after editing Odoo. This is a request, not a
claim that the issue has passed. Browser localStorage preserves requests across reloads
and deployments at the same origin. Export/import a JSON checklist backup to transfer
progress to another browser/device; there is no shared account database or automatic
cross-device sync. Storage failures are displayed; use export before leaving.

Run `python scripts/run_audit.py`, validate, commit and push the new audit as usual.
`scripts/issue_tracking.py` carries historical issue/URL pairs into each new report.
A later fresh passing check becomes **Verified solved** (green). A requested fix that
still fails is unchecked and becomes **Needs revision**. The same report, an older
report, or a crawl already underway when the checkbox was ticked cannot verify a request.
Missing coverage, HTTP errors and missing schema evidence stay **Not verified**.
Removed navigation links can pass the navigation check only after a complete successful
source-page crawl; the UI explicitly distinguishes that from proving the old URL works.

Counts are URL checks, not distinct pages or issue groups. Pending includes ready,
revision and unverified checks. Checking a box never changes the measured audit score.
Solved rows remain visible and can regress to Needs revision if a later audit fails.
Imports are validated and cannot override fresh audit outcomes with claimed solutions.

## Verify locally

```powershell
python -m unittest discover -s tests
node --test tests/audit-loader.test.cjs
node --test tests/dashboard.test.cjs
node --test tests/issue-tracker.test.cjs
python scripts/validate_audit.py
python -m http.server 8080
```

Open http://localhost:8080/. After deployment, check `/audit-data/latest.json` and
confirm its run ID matches the one displayed by the dashboard. Its UTC completion
date must be the new crawl date; simply seeing a new deployment date is insufficient.
