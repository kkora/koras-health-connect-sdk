# Strava and Oura policy review (HC-SDK-002, HC-SDK-007)

Review date: 2026-12-25. Method: the providers' public legal pages. No account, application, credential or API request
was used. This is engineering due diligence, **not legal advice**.

**Recommendation: keep both on full hold (option A).** Nothing in this document changes the holds. They remain enforced
in code for source IDs and for the writing app of on-device records
([ADR-015](adr/ADR-015-record-origin-policy.md)).

## Why

This SDK exists to bring several sources into one model, for products that may add analytics or AI features. Both
providers restrict exactly that:

- **Strava** bars any AI use of API data, combining it with other data, and abstraction layers over its API.
- **Oura** bars aggregators from passing data to AI, limits combining, and requires registration and approval for each
  end customer.

## Findings

Strava: [API Agreement](https://www.strava.com/legal/api) and [API Policy](https://www.strava.com/legal/api_policy),
effective 2026-06-01. Oura: [API and MCP Agreement](https://cloud.ouraring.com/legal/api-agreement), effective
2026-06-08. "Unclear" means the pages did not settle it.

| Use | Strava | Oura |
|---|---|---|
| Direct access to one's own data | Allowed through an approved app; not reviewed as a route for this SDK | Allowed through a registered app |
| Display to the user | Only to that user | Subject to consent and approval |
| Public SDK distribution | No sublicensing or redistributing access (§5.8); no proxy or abstraction layer (§5.16) | Not addressed directly; each end customer needs registration and approval (§3(e)) |
| Commercial use | No charging for access (§5.8); no competing (§5.2) | No charging users for the MCP Server (§4(a)(xiii)); no competing (§4(a)(ix)) |
| Aggregation and cross-source analytics | Barred (§5.4) | Limited (§4(a)(v)) |
| Derived metrics | Unclear for metrics shown only to the same user | Unclear |
| Retention | 7-day cache (§6.2); no persistent index (§5.5) | Only as long as strictly necessary; no caching by aggregators or through MCP (§3(m)) |
| Third-party disclosure | No sale, and no transfer to third parties, including AI providers, unless expressly permitted (§5.10) | Aggregators may not relay to AI (§2(c)) |
| AI inference | Barred, including in a context window (§5.3) | Only through Oura's MCP Server, and not for aggregators (§4(d)) |
| AI training and embeddings | Barred (§5.3) | Barred (§4(a)(iii)–(iv), §6(g)) |
| Retrieval-augmented generation | Barred (§5.3) | Not addressed directly |
| MCP | The provider's own server, for the subscriber's personal use only (§3.5); no own MCP server (§5.16) | The provider's own server only; no aggregator caching (§3(m)) |
| Deletion and revocation | Reflect deletions within 48 hours (§6.3); delete within 30 days (§7.4) | Within 72 hours (§5(f)) |

An official MCP server is a personal access route. It is not permission to build a KORAS intermediary.

## Options

| Option | Strava | Oura |
|---|---|---|
| **A. Keep the full hold** | **Recommended** | **Recommended** |
| B. Direct retrieval and personal display only | Would need written confirmation that a public adapter is not an abstraction layer, and a product that never combines the data | Would need written confirmation covering SDK adopters as end customers |
| C. The provider's own MCP server | Only as a personal tool outside this SDK | Only as a personal tool outside this SDK, and not for aggregators |
| D. Commercial agreement | The realistic route if the product needs this data; must cover combining, retention and AI | Same; must cover aggregation and AI relay |
| E. Permanent exclusion | Revisit if D is declined | Revisit if D is declined |

## Owner decision needed

Confirm A, or choose to pursue D. Until a decision and its evidence are recorded, nothing changes. Lifting a hold also
needs a separately reviewed code change. Record the outcome here:

| Date | Provider | Decision | Evidence reference |
|---|---|---|---|
| — | — | none yet | — |
