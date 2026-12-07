# Food Bank NYC — Government Opportunity Finder

A small static website for grant writers. No account, API subscription or database.

## Try it now
Open `index.html` in Chrome, Edge or Firefox. It includes the initial dated snapshot, so no installation is required. Filters, sorting, details and CSV export work locally. The reload button needs the hosted version.

## Host with automatic updates
Use a **new, dedicated GitHub repository** so this does not replace your existing Food Bank website.

1. Extract this ZIP and put its contents in the repository root, including `.github/workflows/refresh.yml`. Do not upload the ZIP itself. Some file pickers hide `.github`; use Git or create that path explicitly in GitHub.
2. In **Settings → Pages → Build and deployment**, choose **GitHub Actions**. In **Settings → Actions → General → Workflow permissions**, allow read/write if your organization permits it.
3. In **Actions → Refresh government opportunities**, select **Run workflow**. The workflow publishes the site and refreshes daily at 11:23 UTC (6:23am EST / 7:23am EDT). GitHub schedules can be delayed. Scheduled workflows in public repositories can be disabled after 60 days without repository activity; monitor the Actions tab.

The Pages URL appears in Settings → Pages. No secrets are required. A dedicated repository's Pages root will be this app. If you only want a static page in an existing website, copy `index.html` and `opportunities.json` into a subfolder; that alone does **not** install automatic refresh.

## What is included
- Broad collection of source-listed available opportunities, with unclear windows kept separately for review.
- Simple top dropdowns for source, fit, application window, award size and sorting.
- Deadline, award, fit and opening-date sorting.
- Eligibility, match/reporting/reimbursement details where verified, source links, check dates, and CSV export.
- Clear separation between grants and NYC service contracts; unknown amounts stay unknown.
- Browser-safe rendering of external text; links restricted to HTTPS; CSV formula-prefix protection.

## Broader collection and simple defaults
The top bar defaults to **Food Bank matches · Open now · Any amount · Best fit first**, across all sources. Five dropdowns replace the fine-grained sidebar. Choose **All collected** and **Open + unclear windows** to inspect every retained listing, including unlikely fits. Award presets are $25k+, $100k+, $250k+, and unknown. CSV exports all filtered records, not just the first 20 displayed.

The collector now:
- Paginates all **posted Grants.gov listings**, with no keyword or applicant-type restriction, and requests each retained opportunity’s synopsis/eligibility.
- Collects every **available or externally advertised SFS listing** and retrieves its public abstract.
- Traverses **released PASSPort notices**, attempts their public details, and supplements them with City Record future-due solicitations and currently published undated solicitations.
- Keeps unknown deadlines and unusual future dates under **Check window**. Source-listed closed and upcoming windows are excluded.
- Ranks description/eligibility matches across food access, workforce, volunteers, equipment, facilities, transportation, technology and community services. Applicant restrictions and specialist research lower the rank rather than delete a record.
- Attempts text extraction from linked PDFs for strong/possible fits; cards report how many could be read. This does not interpret all requirements or certify eligibility. Scanned PDFs needing OCR and unavailable documents remain unreviewed.

**Coverage is explicit:** listing-page completion, retained counts, details read and per-card document status are separate. Public synopsis retrieval is not a complete legal/RFA review. Editorial program summaries are dated and may need rechecking after an amendment. Initial NYC coverage is partial because the PASSPort browser scraper could not complete in this environment; the City Record supplement is not claimed as a full PASSPort scan.

## How refresh works
`collect.py` writes `opportunities.json` and embeds the same snapshot into `index.html`. Opening the HTML does not scrape. Reload reads the latest published snapshot. The daily GitHub workflow collects and deploys the two public files after setup; no database or paid API is required. Large scans may take several minutes.

Successful source refreshes replace that source’s prior results. Failures retain dated results; partial results and failures remain flagged. Expired records are hidden in the UI. Date-only federal deadlines are marked **Check window** on the due date rather than assuming a cutoff. Rolling grants may close early if funding is exhausted. Detailed federal responses and PDF text use a local 20-hour cache for repeated runs; the normal next-day collection refreshes them.

## Local refresh / maintenance
Python 3.12+:

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python collect.py
```

On Linux, Playwright may require `python -m playwright install --with-deps chromium`. The browser is only needed by the collector, not by app users. `python collect.py --build` rebuilds HTML from existing JSON without contacting sources. Edit `template.html` for UI changes and `reviewed.json` for reviewed program details; `index.html` is generated. Adjust `TOPICS` in `collect.py` to tune ranking; it does not restrict collection.

Tests: `python test_collect.py` and `node test_filters.cjs` (Node only needed for this test). The UI was checked in a browser for filtering, details and snapshot reload. GitHub deployment itself has not been run on your account.

## Included snapshot — November 23, 2026
790 federal posted listings scanned; 788 retained with synopses and eligibility retrieved. All 36 SFS listings retained and public abstracts retrieved. NYC City Record contributed 135 deduplicated solicitations; PASSPort coverage remains incomplete. Total: 959 retained records before your filters. Some have unclear windows or low relevance and are hidden by the defaults. Linked PDF extraction was attempted for potential matches; failed or unreviewed documents remain labelled.


## Production operations

See [OPERATIONS.md](OPERATIONS.md) for reliability controls, security review, cost estimates, heartbeat behavior and recovery procedures.
