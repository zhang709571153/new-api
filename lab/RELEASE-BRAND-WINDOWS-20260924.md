# Realyu branding, homepage, and Windows setup release

Published: 2026-09-24. Public URL: <https://api.realyu.fun/>.

## Deployed artifacts

- Runtime directory: `C:\srv\realyu-newapi-releases\20260924-provider-2bc6a0e3`.
- Final binary: `.lab/new-api-provider-release-r4.exe`.
- Version: `realyu-provider-v3.1-20260924`.
- Binary SHA256: `ace8ecc213b13591630ef201f89c6d820dbe020c56545c11d1d8bd0313b0dc74`.
- Windows client 1.1.0, 9,464,579 bytes; SHA256 `cdb7a539b3199d5636dca0280ae45905d95053491942a229ffd01143259bc7c0`.
- Client and manifest are embedded in the Go release's frontend assets. The executable is ignored by Git and must be rebuilt before a future frontend production build.

## Result

The homepage follows the user's final reference: white background, centered headline and actions, three short benefit descriptions, no right-hand art or private account preview. The complete original Realyu artwork appears across the product; Yu is reserved for the browser favicon, which is now independent from the site Logo setting. Source copyright headers and LICENSE remain; visible default upstream attribution and the old configured footer were removed under the user's explicit instruction.

The connection guide puts the copy button in its own row and scrolls long commands. General workspace/team copy is shorter. Registration, personal access, existing team permissions, shared wallet accounting, and persistent key reveal are preserved.

Windows users no longer install Python separately. A pinned PyInstaller build packages the existing setup and image helper in one executable. Setup checks the download's SHA256 and size, backs up previous files, preserves unrelated configuration, and passes the key through stdin. macOS/Linux still require Python 3.11+. Conversational images still use the configured compatibility tools; this is not a claim that API-key login exposes exactly the same internal native tools as subscription login.

## Verification

| Check | Result |
| --- | --- |
| Affected frontend suites | 34/34 passed |
| TypeScript, changed-file lint, formatting, production build | Passed; five existing lint warnings remain |
| Python setup/helper/bridge tests | 17/17 passed |
| Candidate fault suite | 21/21 passed on r3; r4 changes only the embedded PowerShell checksum implementation |
| Final public smoke | 20/20 passed, no model charges |
| Final executable without Python on PATH | 8/8 passed |
| Final public PowerShell → download → setup → image tools | 9/9 passed, no model charges |
| Public browser | Desktop/mobile homepage, login, owner workspace, narrow connection dialog, full logo and independent favicon checked |

Reports:

- [Final public smoke](results/brand-public-smoke.json)
- [Public Windows bootstrap](results/windows-client-4121cf8c.json)
- [Frozen executable verification](results/windows-client-9bd074da.json)
- [Candidate fault suite](results/faults-a647e6c1.json)
- [Visual QA](../design-qa.md)

Actual Codex generation and editing with the frozen image tool both succeeded. Visual inspection confirmed the orange kitten and Bichon at a cyberpunk barbecue stall, with green/orange aprons after editing. The owner wallet, member key, and bill totals reconcile; the member's personal wallet was untouched. The two calls requested low quality / 1024-square, and the upstream returned 1254-square PNGs. The report checks valid PNG output, not exact requested dimensions.

That paid run cost **$0.564952**, exceeding the verifier's $0.50 post-run check. Therefore [its report](results/windows-client-e648e3a6.json) deliberately remains `all_passed: false`: 14 functional checks passed, one spending check failed. No paid retry was performed. The final client differs from this tested client only in its complete-logo executable icon; the final hash was rechecked by the free installation/tool runs.

- [Generation](results/windows-client-e648e3a6-generation.png)
- [Edit](results/windows-client-e648e3a6-edit.png)

Failures were retained and diagnosed:

1. Windows `getpass` ignored piped stdin, causing the first frozen test to hang. Setup now reads non-interactive stdin without echoing the key; a regression test and actual executable run passed. [Original report](results/windows-client-e6c363fc.json).
2. The first public bootstrap could not find `Get-FileHash` under the restricted PowerShell environment. It now uses the built-in .NET SHA256 API and passed the complete public flow. [Original report](results/windows-client-fe0a2236.json).
3. An old public smoke assertion assumed the administrator was a personal user. The administrator now owns the existing team; the assertion was corrected to the actual owner mode without changing the account. [Original report](results/brand-public-smoke-first.json).

All reused disposable owner/member accounts were disabled again. Actual employees, existing teams, keys, balances, and the selected upstream account were retained. No relay, billing, schema, or image bridge implementation was changed in this release.

## Rebuild and repeat the free acceptance

Use Windows x64 and a builder Python 3.11+ environment; end users do not need it:

```powershell
python -m venv .lab/client-build-env
.lab/client-build-env/Scripts/python.exe -m pip install -r lab/windows-client-build-requirements.txt
./lab/build-windows-client.ps1 -PythonExe .lab/client-build-env/Scripts/python.exe
# Then build the frontend and Go executable using the project's normal build.

python -B lab/verify_windows_client.py --client web/public/downloads/realyu/realyu-client.exe --accounts .lab/<existing-suite>/accounts.json --admin-config <release>/.lab/credentials.json --public-installer
```

Only add `--images` when another paid generation/edit pair is explicitly needed. The fixture must belong to this suite and be disabled at the start. Credentials/transcripts remain in ignored `.lab`, not in reports.

## Deployment and rollback

Verified live SQLite backups and private configuration copies exist under `.lab/backups/before-r3-*` and `before-r4-*`. Cutover retained the image bridge, selected-account auth sync, and Cloudflare tunnel processes. The watchdog was temporarily disabled during the short backend replacement and restored afterward. The first cutover guard rejected the preview server's idle backend connections; that owned preview process was stopped before retrying.

To roll back only the binary, use the retained earlier executable and current database after confirming requests are idle. Do not replace current data with an old backup and lose newer usage records. Public site Logo is `/brand/realyu-wordmark.png?v=20260924-2`; custom Footer is empty. A rollback before this asset release also requires restoring the earlier compatible Logo option from the private backup.

No new claim is made about full Go/global lint, three-database migration, macOS/Linux hardware E2E, or long-duration load tests; their earlier scope and limits remain in [SMOKE-TESTING.md](SMOKE-TESTING.md).
