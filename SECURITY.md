# Security Policy

`bloodstack-storage` (`bloodstack_storage`) — S3-compatible object storage in pure Blood: SigV4 signing, presigned URLs, signed request builders, and a local filesystem driver.

This package follows the
[Bloodstack umbrella security policy](https://github.com/0xLulzSec/bloodstack/blob/main/SECURITY.md).
Where this file is stricter, this file wins for this package.

Blood is early pre-alpha, and this package inherits that reality.
Nothing here is audited or certified. Its SigV4 signing relies on Blood's unaudited upstream cryptography, and it builds ready-to-send requests without owning transport: the caller sends them, so TLS with certificate verification, endpoint choice, and credential storage are the caller's. A presigned URL is a bearer credential until it expires — keep lifetimes short and never put real access keys, secret keys, or presigned URLs in a report, a log, or a test fixture.
Do not treat a green test or lint result from this package as a
security audit of your own code.

## Reporting a vulnerability

**Do not open a public issue for a security vulnerability.**

Report it privately. If this repository's GitHub private
vulnerability reporting form is enabled (Security tab → Report a
vulnerability), use it. Otherwise use the private contact below.

> Private security contact: **TODO(owner)** — placeholder. The
> owner must replace this line with a monitored private contact
> route before the first public release; until then no private
> contact route is claimed to exist, and that gap is a release
> blocker, not a reason to disclose publicly.

A useful report includes:

- the package name and exact version, and the Blood toolchain version
  (`blood --version`);
- the affected component and the security property that fails;
- a minimal reproduction: code, configuration, and steps;
- the impact you observed, and the conditions needed to trigger it.

Please do not include real credentials, tokens, or private data from
third parties. Redact secrets and use synthetic values.

## Responsible disclosure

- Coordinated-disclosure window: **90 days** from the private report,
  or until a fix is released, whichever comes first. If a fix needs
  longer, maintainers will say so in the private thread and agree a
  new date with the reporter.
- Do not access, modify, or exfiltrate data that is not yours while
  testing. Test against your own installation and your own data.
- Do not run denial-of-service tests against infrastructure you do
  not own.
- Good-faith reporters are credited in the advisory and changelog,
  unless they ask not to be named.
- There is currently **no paid bug-bounty program**.

## What to expect from maintainers

Targets for an independently maintained project, not an SLA:

| Step | Target |
|---|---|
| Acknowledge a private report | within 7 days |
| Confirm or dispute the issue, with reasoning | within 14 days |
| Fix released, or a dated plan shared with the reporter | within 90 days |
| Public advisory with the fix | together with the fixed release |

## Supported versions

| Scope | Supported |
|---|---|
| This package | The **latest released version**, on the Blood toolchain version stated in its release notes. |
| Older releases | **Not supported.** Security fixes land in a new release; upgrade to the latest. |
| Unreleased branches and forks | Not supported. |
| Before the first tag | Only the current `main`; no version is labeled shipped. |
| Blood itself | Upstream — report toolchain vulnerabilities to the Blood project. |

## Declared surface

- Capabilities (`caps`): none (`caps: []`; tests use `test_caps: [.Fs, .Env]`)
- FFI / native bridges: none
- Dependencies: none (`deps: []`)
- External services / data leaving the machine: none of its own — the caller sends the signed requests to the S3-compatible endpoint the caller configures, and the local filesystem driver works under roots the caller chooses

Anything beyond this declared surface is a defect; report it as above.

## Supply chain

- Dependencies are pinned and minimal; this package currently
  declares none (see Declared surface). Adding one requires review
  of its provenance and maintenance, and it must be pinned to an
  exact version.
- No install-time scripts and no vendored binaries without source
  and license.
- Until a signed release with published checksums/provenance
  exists, no release artifact of this package is claimed signed or
  verified; when one ships, verify the checksum/provenance stated
  in its release notes before use, and fail closed on mismatch.

## Scope

In scope: this package's code and its published release artifacts.
Out of scope: the Blood toolchain itself (report upstream),
third-party services this package merely connects to, and
vulnerabilities that require an attacker to already control the
machine, the deployment environment, or the application's own
secrets. When in doubt, report privately and let maintainers triage.
