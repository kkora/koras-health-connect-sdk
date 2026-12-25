# Privacy compliance checklist

> **Owner checklist (2026-12-25).** Lists missing owner information, unresolved compliance gaps and the
> steps to publish the [privacy policy](privacy-policy.md). Completing it is not legal certification,
> provider approval or formal acceptance of any SDK feature, and it activates nothing.

## 1. Missing owner information

Every item must be supplied or confirmed by Koras Technologies LLC. Placeholders in the policy carry the same
IDs.

| ID | Information needed | Where used | Status |
|---|---|---|---|
| O-01 | Effective date (set on publication) | Policy header | Open |
| O-02 | Business address for public notices (not a residential address unless legally required) | Policy §1 | Open |
| O-03 | API client and secret store actually used; confirm cloud sync, workspace sharing and token sharing are off | Policy §7, §12 | Open |
| O-04 | MFA enabled on the company email and every provider developer account | Policy §8 | Open |
| O-05 | Full-disk encryption on the development workstation (WHOOP requires encryption at rest) | Policy §8 | Open |
| O-06 | Maximum retention period for provider data viewed during tests | Policy §9; retention doc §2 | Open |
| O-07 | Retention period for privacy-request records | Policy §9; retention doc §2 | Open |
| O-08 | Response target for access, correction and deletion requests | Policy §11; retention doc §5 | Open |
| O-09 | Service providers that could receive personal data (write "none" where nothing leaves the workstation) | Policy §12 | Open |
| O-10 | Dedicated privacy contact email on a company-controlled domain | Policy §16 | Open |
| O-11 | Whether an EU/UK representative is required, and the contact if so | Policy §17 | Open |
| O-12 | Legal review: is a separate consumer health data privacy policy page required (for example Washington's My Health My Data Act)? | Policy §17 | Open |
| O-13 | Country and state of the company and of the processing location | Policy §18 | Open |

Also confirm as fact (no placeholder, but owner verification needed before publication):

| ID | Statement to verify | Policy section |
|---|---|---|
| V-01 | The Dev application has no hosted server, database, mobile app or webhook receiver | §3, §5 |
| V-02 | Only the owner has access to provider consoles, secrets and test tokens | §3, §8 |
| V-03 | No provider data from the Dev application is entered into any AI tool, chat assistant or MCP server | §13 |
| V-04 | Testers, if any, are adults and individually invited; no public sign-up exists | §3, §15 |
| V-05 | Which providers the Dev application is actually registered with today, matching the onboarding tracker | §3 |
| V-06 | No cookies, analytics or advertising SDKs are used anywhere in the Dev application | §4, §5 |
| V-07 | Personal-use developer access (for example a provider's personal API) is used only with the owner's own account, never for others' data or commercially, and never to validate a commercial integration | §3 |
| V-08 | End-of-session deletion and token revocation (retention doc §4) are adopted as routine practice | §9, §10 |

Statements that need **legal review** before publication (G-11): explicit consent as the lawful basis for
health data (§17), the appeal process (§17), the minimum tester age of 18 (§15), the regional-rights
summaries (§17) and the international-transfer wording (§18).

## 2. Compliance gaps requiring remediation

| ID | Gap | Why it matters | Remediation | Severity |
|---|---|---|---|---|
| G-01 | The policy will be hosted on GitHub, not on a company-controlled domain linked from a company home page | Google OAuth verification expects the policy on a verified domain linked from the app's home page; other reviews may expect the same | Publish the same text on an owned domain (for example a GitHub Pages site on a verified custom domain) and use that URL for Google | High |
| G-02 | No privacy contact channel exists (O-10) | WHOOP §2 requires easily accessible user support contact; every regional law needs a request channel | Create a company-domain mailbox with MFA and monitor it | High |
| G-03 | Encryption at rest on the workstation is unverified (O-05) | WHOOP §2 requires encryption in transit and at rest | Enable and record full-disk encryption | High |
| G-04 | No retention periods decided (O-06, O-07, O-08) | The policy cannot state concrete periods; WHOOP forbids permanent copies | Decide periods, at most the strictest provider limit | High |
| G-05 | Local API client request history may retain provider responses | Retention and deletion commitments depend on manual history clearing | Adopt the end-of-session procedure (retention doc §4); consider disabling history saving | Medium |
| G-06 | Washington My Health My Data Act and similar consumer health data laws not legally reviewed (O-12) | Such laws may require a separate consumer health data policy, consent and request rights | Legal review before publication | High |
| G-07 | No tester invitation notice or consent record template | Testers must be told providers, data types and test period (policy §6) | Write a short tester notice; record consent without health data | Medium |
| G-08 | Incident response is a written procedure only; no contacts or drills | Garmin requires notice within 24 hours of a confirmed breach or a discovered security weakness; WHOOP within 48 hours of discovery | Record each provider's notification contact privately; rehearse once | Medium |
| G-09 | WHOOP §5 "Publicity": statements referencing WHOOP or its APIs need WHOOP's prior written approval | Public SDK docs and this policy name WHOOP | Legal review of factual interoperability references; ask WHOOP if needed | Medium |
| G-10 | Provider terms that are behind a sign-in or partner agreement (COROS, Suunto, Garmin, Samsung) are unreviewed | Their privacy obligations may add requirements | Review each agreement at application time and update the provider requirements | Medium |
| G-11 | No lawyer has reviewed the policy | Regional law applicability and wording | Obtain qualified legal review before publication | High |
| G-12 | Audit, deletion and retention in the SDK use in-memory reference implementations | Evidence of deletion depends on the consumer's real storage | Documented as L-06/L-10; any hosted product must implement durable equivalents | Informational |
| G-13 | Google requires in-app disclosure in addition to the policy, and an explanation of data handling on account deletion | The Dev application has no UI of its own | Confirm with Google during verification whether the consent-screen flow suffices; the policy covers deletion in §9 and §10 | Medium |
| G-14 | Google Limited Use restricts human reading of user data; testing involves a developer viewing responses | Viewing without the user's affirmative agreement could breach Limited Use | Tester notice must obtain specific agreement to human viewing (policy §6); owner-only testing views only the owner's own data | High |
| G-15 | This public checklist reveals which security controls are still open | Attackers could target known gaps | Complete G-02 to G-04 promptly; keep evidence private; consider removing the open/closed status column once controls are done | Low |

## 3. Publication steps

1. Fill in O-01 to O-13 and confirm V-01 to V-06.
2. Obtain legal review (G-11) and resolve G-02, G-03, G-04 and G-06 at minimum.
3. Remove the draft banner from the policy; set the effective date and version 1.0 in the version history.
4. Merge the documentation pull request into `develop`, then into `main` (owner approval required for both).
5. Confirm the URL is readable without signing in to GitHub (for example in a private browser window), and
   record the check date here.
6. Only then enter the URL in provider registration forms (WHOOP Developer Dashboard "Privacy Policy URL",
   Google OAuth consent screen after G-01, and others).

## 4. Publication status

| Item | Value |
|---|---|
| Proposed public URL | `https://github.com/kkora/koras-health-connect-sdk/blob/main/docs/legal/privacy-policy.md` |
| Status | **Pending publication.** Not merged into `main`; not in effect. |
| Repository visibility | Public (checked 2026-12-25) |
| Unauthenticated access verified | Not yet: the file does not exist on `main` until merged |

## 5. What this checklist does not change

- No SDK feature status, blocker or acceptance record changes.
- Strava (HC-SDK-002) and Oura (HC-SDK-007) remain on policy hold.
- No provider integration is activated, and live provider access stays disabled.
