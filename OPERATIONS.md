# Grant Finder operations and launch review

Security reviewed December 7, 2026; scheduling resilience updated December 9, 2026. This is a public, read-only discovery app, not an eligibility decision system. Broad stretch/partnership matches remain intentionally included. Writers must verify the official notice before applying.

## Reliability

- GitHub Actions attempts a refresh every six hours at 05:23, 11:23, 17:23 and 23:23 UTC (00:23, 06:23, 12:23 and 18:23 EST). Each attempt runs the full collection and deployment, so one missed trigger does not require manual recovery. Runs are serialized. GitHub may delay or drop scheduled runs; these attempts share its scheduler and are not a guaranteed-time service.
- An independent ChatGPT health check was enabled for the owner on December 9, 2026, every six hours. It alerts in ChatGPT if the workflow is disabled, no successful refresh/deployment or published snapshot is newer than 30 hours, a source check is older than 48 hours, or monitoring access fails. Healthy checks are silent. The monitor is account-managed outside this repository and depends on the owner's ChatGPT/GitHub connection; it does not automatically repair code or guarantee immediate alerts.
- Network/API retries are bounded. City Record failure no longer prevents an independent PASSPort scan. Failed sources retain their original check dates and previous results.
- Listings more than 48 hours past their individual check move from Open now to Check window. They remain accessible through Open + unclear windows.
- Tests run before collection and before publication. Jobs stop after 30 minutes. All-source failures and persistent deployment failures still produce failure notifications.
- Artifact availability polling and a deployment retry handle the previously observed upload/deploy race.
- A maintenance heartbeat commits .github/heartbeat.json every 25 days before collection. Normal daily snapshot commits already provide repository activity. The heartbeat also runs when sources later fail. It cannot restart a manually disabled workflow or survive 60 days in which GitHub never starts the job or repository writes remain broken.
- Last-known-good site remains online if collection or deployment cannot complete. Check Actions and source dates; a green deployment does not guarantee every upstream source succeeded.

## Security review and implemented controls

- No API secrets, login, user submissions, backend database or personal grant-writer information are required by the app. Search/filtering is local to the browser. Repository and site are public.
- Source text is HTML-escaped; embedded JSON escapes '<'; HTTPS-only outbound links use noopener/noreferrer. CSV export guards formula prefixes.
- Generated HTML has a hash-based script Content Security Policy, same-origin data connections, disabled forms/base URLs, and no-referrer policy. Inline event-handler attributes were removed. GitHub Pages cannot supply every custom HTTP security header; this is a static, non-sensitive application.
- Document fetching accepts approved government/NYC HTTPS domains, checks public DNS addresses and redirects, and rejects local/private destinations. This reduces SSRF exposure; it is not a network-isolated sandbox.
- PDF processing uses a subprocess with CPU/memory/time limits: 5 MB download, up to 40 pages and 100,000 characters, up to 3 PDFs per opportunity. Skipped/external/scanned PDFs still need writer review. The document review label describes these limits.
- Checkout does not leave GitHub credentials in Git configuration. GH_TOKEN is supplied only to maintenance/save/artifact-check steps. Action code is pinned to reviewed release commit SHAs; Python runtime dependencies are pinned. GitHub-hosted ephemeral runners are used.
- Public dependencies were checked using pip-audit: no known vulnerabilities found on the review date. This is a code/dependency review, not an independent penetration test or assurance about undisclosed vulnerabilities, organization membership, account MFA, branch protection or GitHub billing settings.

## Cost estimate

The repository is public and uses a standard GitHub-hosted Ubuntu runner: expected Actions compute charge $0 under current GitHub policy. Recent complete runs take roughly 4–8 minutes; budget 600–1,200 minutes/month for four daily attempts and occasional retries. A 30-minute timeout caps a single normal job. One-day retention keeps only about a day's Pages artifacts (recent archives around 9–14 MB).

If moved to a private repository, 600–1,200 standard Linux minutes at $0.006/minute would be $3.60–$7.20/month before included allowances, plus any storage overages. Organization-wide usage and plans affect the actual bill. No Candid/API/AI subscription is used. Recheck prices when changing repository visibility or runner size.

Official references:
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
- https://docs.github.com/en/billing/reference/actions-runner-pricing
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule

## Support and recovery

1. Check Actions → Refresh government opportunities. Persistent red runs need investigation; don't suppress all errors.
2. If one source is stale, inspect Scan coverage and the warning in the run logs. Use official notices while it recovers.
3. To refresh manually: Run workflow on main, rather than re-running an obsolete commit.
4. For rollback, revert the faulty source commit and Run workflow. Do not force-push or replace current data with an old downloaded ZIP.
5. If a workflow is disabled, re-enable it in Actions and run it manually. If freshness must be guaranteed independently of GitHub scheduling, use a separately hosted uptime/snapshot-age monitor; the owner's independent ChatGPT check is configured outside this repository. It detects stale updates but does not provide an independent refresh trigger.
6. Review dependency updates and the run history monthly. Never add credentials, internal application notes or sensitive records to this public repository.
