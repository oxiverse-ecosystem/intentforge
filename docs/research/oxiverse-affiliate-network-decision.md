# Oxiverse Affiliate Network — Research-Backed Decision Document

**Status:** For founder review. No implementation started.
**Repo:** `C:/Users/Likhith/Documents/projects/intentforge`
**Prepared:** 2026-12-26
**Scope:** Oxiverse as an independent affiliate network (merchant ↔ Oxiverse ↔ affiliate), with IntentForge as the first affiliate, plus an optional, separately-authorised product-search capability.

---

## 0. How to read this document

Every material claim carries one of four labels:

- **[VERIFIED]** — checked against primary sources or against this repository's code/records during preparation.
- **[INFERRED]** — a reasonable derivation from a source, or from the repo, but not stated outright.
- **[ASSUMPTION]** — our working premise; could be wrong; must be tested.
- **[RECOMMENDATION]** — our judgement, not a fact.

Where a conflict exists between sources, both are shown. Conflicting vendor pages are common (see §6.1) and should never be resolved by guessing.

---

## 1. The decision we are designing around

You have made a business-model decision: **Oxiverse is the network, not the attribution plumbing.**

That means, contractually and financially:

1. Merchant → Oxiverse Systems LLP: affiliate partnership agreement. Merchant pays Oxiverse for validated conversions.
2. Affiliate → Oxiverse Systems LLP: affiliate agreement.
3. Oxiverse retains an agreed, configurable network fee.
4. Oxiverse distributes the remainder to affiliates, and owns statements, adjustments, disputes and payouts.

**[RECOMMENDATION]** Treat this as a *payment and settlement business* with an affiliate product attached, not as an affiliate product with a payment feature. Almost every hard problem below (TDS, GST, KYC/AML, chargebacks, merchant credit risk, cross-border payouts) follows from Oxiverse being the party that receives merchant money and pays affiliates. Design the ledger and the settlement state machine first; the UI follows.

**[ASSUMPTION]** Oxiverse can lawfully act as merchant's collecting agent and affiliate's payer in the jurisdictions it serves. This is the single most important thing to confirm with counsel before signing anything. If it cannot, the fallback is a payment-provider-mediated or merchant-direct model (§9.3), which changes the contracts but not the ledger design.

---

## 2. Verified facts from research (with sources)

### 2.1 What affiliate networks actually charge and pay

**[VERIFIED] Cuelinks (India network)**: free to join; takes a revenue share of commissions; a Cuelinks blog describes a "75–95 : 5–25" publisher-revenue share, i.e. publisher keeps 75–95% **[INFERRED — marketing blog, not contract]**; ₹500 payment threshold; Net-60 validation. Has a publisher Monetization API v3 (33 endpoints, token auth) with campaigns, link conversion, offers/coupons, channels, transactions, reports, invoices, and **missing-transaction claims**. Rate limits not published **[UNKNOWN]**.

**[VERIFIED] vCommission (India/Singapore/UAE/UK/US)**: publisher API key + Network ID, **S2S postback support**, conversion attribution, reporting, NET30 payment.

**[VERIFIED] Admitad**: OAuth 2.0 publisher API; transactions, clicks, payments, link builder, revenues, programme statuses, deals, product feeds; advertiser APIs limited to Accelerate/Advanced plans.

**[VERIFIED] Awin**: publisher API with OAuth (Create Transactions uses `x-api-key`); capabilities include performance data, promotions, **transaction validation**, programme lists, account lists; advertiser APIs limited to higher plans.

**[VERIFIED] CJ**: REST + GraphQL; Publisher Product Feed API (GraphQL, search by price/currency/country/UPC), Advertiser Lookup, Link Search (limit: **25 calls/minute**, publishers only), Automated Offer Feed.

**[VERIFIED] Impact**: REST/Basic Auth; rate limits published per group — performance detail 500/h, aggregate reports 250/h, **product search 3,000/h**, other 1,000/h, report export 100/day, click export 10/day.

**[VERIFIED] Network-fee reality check**: publicly documented networks mostly work on **revenue share of commission** (Cuelinks' model) rather than a flat "% of GMV" fee. A fixed percentage-of-commission network fee is the conventional structure; a flat fee per conversion is less common. **[INFERRED from the above set]** Do not assume a flat fee is standard — but it is a legitimate design choice if you can bear the risk (see §6.2).

### 2.2 Merchant terms that constrain the whole product

**[VERIFIED] These are the load-bearing clauses** (quoted in `docs/research-2026-11/03_COMMERCE_DATA_RESEARCH.md`):

- **Amazon** Operating Agreement §11(12): no selling, reselling, redistributing, sublicensing or transferring Product Advertising Content, **or any application that utilizes the Product Advertising API/Data Feed or incorporates or displays Product Advertising Content**, without express written approval. §11(13): caching limits — images may not be stored (a link to an image may be stored 24h); other content may be cached 24h with refresh.
- **Shopify** API Terms §3.14: no systematic/automated collection "or to build any commerce or product index"; Catalog guidelines: no aggregation, rehosting, syndication, bulk export; external offers are "display only".
- **eBay** API License §4.4: no commercialising, copying or storing eBay Content beyond intermediate purposes.
- **Flipkart** API ToU: no sub-licensing/distributing, no "similar or competitive platform" use; Affiliate Policy lists price-comparison sites as unsuitable, while the Operating Agreement has a carve-out for comparison-engine search — **an unresolved internal tension [CONFIRMED as conflicting]**. Do not rely on the carve-out without written confirmation.
- **Reliance Digital** ToU: explicitly prohibits collecting/using listings, descriptions or prices, and "creating and/or publishing your own database that features parts of the Reliance Digital Platform". **The most explicit prohibition in the report**, and directly on point for a search product.
- **Myntra / Croma / Tata CLiQ / Reliance Digital**: no public product API; participation via networks only. Myntra has a UGC creator programme with KYC and a ₹500 accrual minimum.
- **Flipkart** terms: 10 self-orders per year per affiliate; no purchase during affiliate-initiated sessions for resale/commercial use; unsuitable sites include pop-up/pop-under monetization, cashback framing, misleading offers, and affiliate links on price-comparison sites.

**[VERIFIED] Practical consequence:** a **standing product index** built from these sources is, for most of them, outside the licence. The defensible operating modes are: (a) live per-request proxying with no standing index; (b) link-only monetisation with no product data stored; (c) permissioned feeds under explicit merchant consent. Your model's "merchants provide their own offers; no scraping; no unauthorised permanent indexing" is consistent with (b)/(c) — **but only if the merchant grant actually covers what you display and for how long.** That must be a contractual field, not a hope.

### 2.3 Product-search API availability (the honest picture)

**[VERIFIED]**
- **Amazon**: PA-API 5.0 deprecated → **Creators API** (`/catalog/v1/`: SearchItems, GetItems, GetVariations, GetBrowseNodes). Access is gated: must be an accepted Associates account **and** have ≥10 qualifying sales in the trailing 30 days; runtime-enforced `AssociateNotEligible`. Limits: **1 TPS / 8,640 TPD** for the first 30 days, then scaled by shipped revenue (1 TPS max 10 TPS per $4,320 shipped revenue, updated daily); **access lost after 30 consecutive days with no qualified referring sales**; tokens 1 hour; recommended cache TTLs: Offers 1h, BrowseNodeInfo 1h, other fields 1 day. Only the primary account owner may register; max 2 applications per store, 2 credential sets.
- **Flipkart**: 20 calls/second per affiliate; Product Feed 500 items/request, paginated via `nextUrl`; **search-by-keyword returns at most 10 products per search**; feed URLs expire within **10 hours**; app-install report queryable max 3 months. Requires being a registered Flipkart affiliate with an API token.
- **eBay**: Buy APIs are "Limited Release", production access intended for eBay partners, must apply through EPN; EPN Transaction Data is confidential and usable only for participating in the Network; promotional tools may not be sold/redistributed.
- **Shopify**: Storefront + Catalog APIs exist; agent profile/token; no third-party read of arbitrary merchants' catalogs.
- **Meesho / Tata Cliq / Reliance Digital / JioMart / Croma**: no public product API; Meesho has a partner-gated supplier API; several are network-only.
- **Networks**: Cuelinks has an offers/coupons + link-conversion API but "no redistribution of campaign data" **[INFERRED]**; Admitad exposes product feeds; CJ has a Product Feed API and Link Search at 25 calls/min.

**[VERIFIED] Critical design implication:** the realistic product-search surface is **narrow**. Amazon's search is gated on sales you don't have yet; Flipkart keyword search caps at 10 results; most Indian retailers have no public product API at all. A general "shopping search engine" fed by merchant APIs is not currently achievable at scale. What *is* achievable: a **per-merchant, per-query live lookup** for merchants who grant it, with results capped by the merchant's own limits, and links (not indexes) as the durable artefact.

### 2.4 Payment, tax and settlement reality (India)

**[VERIFIED] from the research report:**
- Flipkart: monthly payment; ₹25,000 threshold for EFT and gift voucher (the FAQ still shows ₹2,500/₹5,000 — a documented **conflict**; treat the dedicated Payment Information page as operative, verify in-account); **5% TDS** if PAN provided, **20%** if not; payment 30–60 days after order, after a 30-day return window; 30-minute attribution session window.
- Amazon: ~60 days after month end, withheld until ₹1,000 for NEFT.
- Croma (via network): monthly detail email end of month + 45 days, credited 15–20 days later; payment requires bank details, PAN, cancelled cheque, GST invoice if GST-registered.
- Cuelinks (per report): ₹500 threshold, Net-60 validation.
- vCommission: NET30.

**[INFERRED]** TDS at 5%/20% on affiliate payments is the Indian withholding regime applied to payments to non-residents/without PAN in the scenarios described; the exact provision and rate depend on the payee's status and the payment type. **This must be confirmed by a CA/lawyer** — do not hard-code these into the ledger without confirmation, and note that the 20%-without-PAN figure makes PAN collection a hard dependency for payout.

**[VERIFIED] Conflict to flag:** Flipkart's own two pages disagree on thresholds (₹25,000 vs ₹2,500/₹5,000). Any ledger that assumes one number will be wrong for some merchants. Per-merchant, effective-dated terms are mandatory.

---

## 3. What the current repo already gives you

**[VERIFIED]** IntentForge already has, in `services/gateway/src/`:

1. `affiliate.rs` — a generic, data-driven **link renderer**: `AffiliateNetwork` with `kind` (`wrap` | `append_params`), `template`, `params` (with `{key}`, `{subid}`, `{param:...}` substitution), `key_env`/`param_env` for secrets, optional per-merchant `host_suffix` matching, `bid_floor`, `fallback_url`. `decorate_affiliate` is a **strict post-ranking pass**: it never mutates `url`, never reorders, degrades to no affiliate block when a key is missing, and sets `subid` to the destination **host only** (explicitly no user id, session id, IP, or query text).
2. `commerce_contract_tests.rs` — tests that lock the invariants: decoration doesn't change ranking, writes `affiliate` not `url`, is idempotent, degrades gracefully without keys, doesn't put query/user/IP in affiliate URLs, and `subid` is coarse host-only. This is exactly the "no commission-based ranking manipulation" guarantee, enforced structurally.
3. `/shopping` + `/commerce/extract` — commerce enrichment with `commerce_provenance` (`observed_at`, `fetched`, `reason`), exact-model-only gating, offer comparisons grouped by GTIN/SKU, and a documented **currency guard** (no cross-currency sorting).
4. `/search` pipeline with intent classification, constraints, and a `shopping` block that is a strict subsequence of ranked results and is omitted for non-commercial queries.
5. `data/commerce/affiliate.json` + `affiliate_programs.json` — operator config for *consuming* third-party networks (Sovrn, Skimlinks, eBay EPN, Amazon Associates, Rakuten).

**[VERIFIED] What it does not have:** merchant accounts, affiliate accounts, a click ledger, conversion intake, commission calculation, statements, or payouts. The `bid_floor`/`fallback_url` fields are data-only reporting fields; they participate in no bidding or decision logic. There is no network concept in the code — it is a renderer for other networks' links.

**[VERIFIED] Relevant prior decisions** (`docs/research-2026-11/10_OPEN_DECISIONS_AND_RISKS.md`): D8 affiliate-first with structural ranking independence; D10 90-day query-log retention; D11 24h takedown SLA; D4A no Amazon price-history retention; D6 no price display from crawled pages without per-source review; D7 global-first sourcing. These constrain the network design and must be respected, not re-litigated silently.

**[VERIFIED] Risk already documented** (`FOUNDER_REVIEW.md`): commerce licensing is "the largest risk"; the crawler lacks SSRF protection, URL validation, size limits, and network isolation; SearXNG's shopping engines return 403 from datacenter/VPN egress and the shopping category silently fell back to web results. If you build product search, you inherit these unless they're fixed first.

---

## 4. Recommended architecture

Five modules with a strict data boundary. **[RECOMMENDATION]**

```
┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│ Merchant     │──▶│ Affiliate    │──▶│ Referral     │──▶│ Conversion   │──▶│ Commission   │
│ Onboarding   │   │ Onboarding   │   │ Attribution  │   │ Intake       │   │ Ledger       │
└──────────────┘   └──────────────┘   └──────────────┘   └──────────────┘   └──────┬───────┘
       │                   │                   │ (click records,        │ (commission,   │
       │                   │                    token→click,           │  holds,        │
       │                   │                    attribution rule)      │  adjustments)  │
       └───────────────────┴───────────┬───────┴───────────────────────┘▼──────────────┘
                                      ▼                          ┌──────────────┐
                             ┌─────────────────┐                 │ Settlement   │
                             │ Product Search  │────────────────▶│ Statements,  │
                             │ (optional,      │  usage/quotas   │ payouts,     │
                             │  authorised)    │                 │ reconciliation│
                             └─────────────────┘                 └──────────────┘
```

### 4.1 Data model (minimum viable entities)

- `merchant`: id, legal name, business email/domain, entity/GST/tax ids (encrypted or restricted), website, verification state, programme terms (see 4.2), status, created_at.
- `merchant_programme`: id, merchant_id, commission model (cpa/cps/revshare/fixed), rate or rule, currency, geo, effective_from/to, attribution window, validation lag, holdback rules, status.
- `affiliate`: id (opaque), email (verified), website/channel, audience/geo, declared categories, verification state, probation_until, payout details (restricted), status.
- `affiliate_programme_opt_in`: affiliate_id, merchant_id/programme_id, commission share override if any, status.
- `click`: click_id (opaque), affiliate_id, programme_id, timestamp_utc, destination_host, coarse country/device **only if** permitted and disclosed, rule_version, status. No customer data. No cookies on your domain.
- `conversion`: conversion_id, merchant_id, merchant_order_id (idempotency), click_id (nullable if merchant cannot map — then it's an unattributed report), amount, currency, tax, status (received/validated/rejected/returned/chargeback), received_at, validated_at, source (postback/api/report), rule_version, signature_verified.
- `commission_line`: id, conversion_id, programme_id, merchant_id, affiliate_id, amount, currency, rate_applied, rule_version, state (pending/approved/payable/held/paid/adjusted/recovered), holds[].
- `network_fee`: per-programme or per-ledger configuration (see §5).
- `settlement_statement`: id, period, counterparty type (merchant/affiliate), currency, gross, fees, deductions (TDS, chargebacks, returns), net, status, issued_at.
- `payout`: id, statement_id, payee, method, reference, amount, status, reconciliation.
- `audit_event`: append-only; actor, action, entity, before/after (redacted), reason, timestamp.

**Boundary rule [RECOMMENDATION]:** identity/payout data lives in a restricted store/module; attribution and commission modules reference IDs only. Nothing that renders a link ever sees bank details; nothing that settles sees raw user data.

### 4.2 Merchant onboarding

States: `draft → domain_verified → authorised → sanctioned → active → paused → terminated`.

- **Domain verification**: DNS TXT or HTML/meta challenge on the exact host; confirm resolution, non-parked, and that the site is a business presence (not a free blog host with no entity) —[INFERRED] a light heuristic, not a judgement about quality.
- **Attestation (separate from verification)**: the merchant authorises (a) tracking referrals to its domain, (b) receipt of conversion reports, (c) the programme terms. Record signatory, timestamp, and the terms version accepted. Ownership ≠ authorisation; keep them distinct.
- **Programme terms**: model, rate/rule, currency, geo, attribution window, validation lag, holdback/return window, network fee basis, data-use scope, allowed affiliate categories/prohibited behaviours, whether product-search API access is included and on what terms.
- **Product-search access as a separate grant**: a merchant may join the network with **no** search API. If they grant search access, record a separate `search_grant` with scope (endpoints), rate limits, caching permitted (TTL), storage permitted (none vs ephemeral), redistribution allowed (no), and expiry. Default is **no** search access.
- **Sanctioning**: a human/compliance sign-off before `active`, at least for the first N merchants and for any merchant whose terms touch restricted categories.

### 4.3 Affiliate onboarding

States: `draft → email_verified → owner_verified → policy_checked → active | probation → suspended | terminated`.

- **Low-friction, defined**: auto-approve when ownership verification passes and no policy flag fires; manual review only when a flag fires or when volume/geo/category triggers a rule. **Publish the criteria and the reason for any rejection** — "easy approval" is a policy, not a vibe, and unreviewable approvals are how networks acquire fraud.
- **Owner verification**: same challenge mechanism (DNS/meta/file) for the declared site/channel; for social platforms, verified-platform or controlled-account evidence where available. **[INFERRED]** platform APIs vary; do not assume a universal check exists.
- **Probation**: new affiliates are `active` for click generation but commissions are `held` (e.g. 30–60 days) until the probation period passes and no fraud flags fire. This is the cheapest fraud control and does not delay approval. **[RECOMMENDATION]**
- **KYC**: gate **payout**, not approval. Collect bank/UPI details and PAN (India) before first payout. This keeps onboarding light while satisfying tax/AML needs. **[RECOMMENDATION]**
- **Disclosures**: require the affiliate to display a disclosure; provide a disclosure snippet/template per jurisdiction and store acceptance. **[INFERRED]** exact obligations vary; counsel must confirm the Indian and any cross-border requirements.

### 4.4 Referral attribution

- **Token design**: opaque link containing affiliate_id + programme_id + per-click nonce. Resolve server-side, write `click`, 302 to the merchant URL with only the parameters the merchant's terms require. If the merchant requires their own sub-id, map it to your nonce; never expose internal ids.
- **No cookies, no cross-site ids, no customer data.** The click belongs to the affiliate's placement, not to a user profile. If a merchant requires their own cookie/tracking, that is the merchant's contract with their customer and must be documented per merchant. **[RECOMMENDATION]**
- **Attribution rules (must be decided and published before launch)**:
  - Window: per programme (merchants differ; 30 minutes is documented for one Indian programme, others are days).
  - Click model: first-click within window (matches "referral origin" and reduces disputes) vs last-click. **[RECOMMENDATION]** first-click, with a published exception process.
  - Multi-affiliate: deterministic resolution (e.g. earliest valid click, ties broken by click_id) — never "whoever the system prefers".
  - Multiple orders from one click: allowed or capped per merchant terms; store per order.
  - Late/unknown conversions: if a conversion arrives for a click outside the window or with no click, mark unattributed; do not silently drop (merchants need to see it) and do not silently credit.
  - Store `rule_version` on every decision so a policy change never retroactively rewrites history.
- **Abuse prevention at click time**: reject tokens for suspended affiliates, blocked geographies if the programme excludes them, and malformed/expired tokens; rate-limit per affiliate and per IP/AS **only as a fraud signal, not a user profile**, and disclose that you do it. **[INFERRED]** IP-based fraud checks are processing of personal data in some jurisdictions — scope and document.

### 4.5 Conversion intake

- **Server-to-server only** for automated reporting: POST to your endpoint with click token/id, merchant order id, status (paid/approved/returned/cancelled/chargeback), amount, currency, tax, timestamps, and a signature/shared secret. Idempotency key = (merchant, merchant_order_id, click_id) so retries never double-count.
- **Adapters per merchant**, because merchants differ: S2S postback (vCommission-style), API report polling (Flipkart-style orders report), email/manual upload (early fallback), or network-side report (if you ever plug into another network — only with permission).
- **State machine**: `received → validated → rejected → disputed → validated` (and `returned/chargeback` as a later transition that can reverse or claw back a commission).
- **Missing-transaction claims**: merchants or affiliates can file a claim; you adjudicate with evidence. Without this, silent under-reporting destroys trust. **[VERIFIED]** Cuelinks exposes missing-transaction claims, so the pattern is expected by publishers.
- **No inference**: a conversion is only a conversion when the merchant reports it. Do not infer from page views, pixels you didn't get told about, or "they must have bought".
- **Reliability**: retries with backoff, dead-letter queue, and a reconciliation report per merchant per period (received vs validated vs rejected vs missing).

### 4.6 Commission management

- Compute from stored inputs + rule version; amount = f(conversion amount, rate/rule, tax/discount handling, currency, programme rules). Round once at the end; document FX if cross-border. **[RECOMMENDATION]**
- Rates are data, effective-dated, per merchant/programme/category/geo. Never hard-code.
- Model deductions as **separate line items**: returns/chargebacks, network fee, TDS/PAN, minimum thresholds, manual adjustments (with approval). Do not net silently — both merchants and affiliates must be able to audit the arithmetic.
- States: `pending → approved → held → payable → paid → adjusted/recovered`. Separate accrued from payable; the gap is risk and uncertainty.
- **Network fee**: configurable, basis chosen per programme or globally. See §5 for the trade-off.

### 4.7 Settlement

- Statement per period per counterparty: gross, fees, deductions, net, payable date, currency.
- Payment model is a decision (§9.3); regardless, require: idempotent payments, append-only ledger, per-payout reconciliation, visible manual adjustments, and a dispute path.
- **Cross-border**: currency, FX source/date, withholding, and documentation per corridor. Start with one corridor (likely domestic India) before adding others.
- **Recovery**: decide clawback vs advance recovery for chargebacks after payout, and publish it.

### 4.8 Product search (optional, separately authorised)

**[RECOMMENDATION]** Make it a separate module and a separate grant, not a feature of the network.

- **Activation**: intent-based. Only when the query is a shopping intent with product-like entities/constraints, and only when a merchant grant covers that merchant/vertical. Do not fire on generic informational queries.
- **Per-merchant quotas**: tokens/quota per merchant credential, per affiliate, per time window. Enforce at the adapter, before the outbound call. Quotas derived from the merchant's documented limits where published, otherwise conservative defaults.
- **Known limits to design against** **[VERIFIED]**: Amazon Creators API 1 TPS/8,640 TPD initial, gated on 10 sales/30 days, revoked after 30 days without qualified sales; Flipkart keyword search ≤10 products, 20 calls/s per affiliate, feed URLs expire in 10h; CJ Link Search 25 calls/min; Impact product search 3,000/h. These are **merchant-specific** and change; store them as configuration with review dates.
- **Caching**: only where the grant permits. Amazon's own guidance suggests short TTLs (Offers 1h, other fields 1 day) and forbids image caching; cache keys must include the grant and expiry, and stale data must be labelled, never presented as live.
- **No standing index by default**: results are served live and stored (if at all) only under the grant's storage clause. Prefer "results + link" over "catalogue rows".
- **Abuse prevention**: per-query cost budget, query complexity limits, blocking of datacenter/bot patterns at the edge, per-affiliate spend caps, and hard stops when quota/cost thresholds are hit. **[RECOMMENDATION]** Budget by *predicted cost per query* (merchant API calls × rate), not just request count, so expensive searches are throttled before they cost money.
- **Usage accounting and cost monitoring**: every outbound call logged with merchant, affiliate, query hash, status, latency, and cost estimate; dashboards for quota consumption and spend; alerts; automatic downgrade to "unavailable" when a merchant's quota is exhausted rather than degrading silently.
- **Fair access for other affiliates**: published policy on who gets search access (e.g. by affiliation tier, geo, or merchant vertical), and a rule that quota allocation is not influenced by commission. If access is tiered, make the tiers explicit and non-discriminatory on their face.
- **Degradation**: when no merchant grant covers the query, fall back to the existing `/search` web results (as `/shopping` already does today) rather than failing.

---

## 5. Network fee: viable approaches and trade-offs

**[VERIFIED context]** Existing networks predominantly use a revenue share of commission (Cuelinks' 5–25% per its blog; others similar in structure). A network that takes a fee from the *merchant* and passes the rest to the affiliate is the standard model.

| Model | How it works | Pros | Cons / risks |
|---|---|---|---|
| **A. % of commission (recommended)** | Merchant pays gross commission; Oxiverse keeps `fee_rate`; pays remainder | Aligns incentives; simple to state; scales with performance; matches industry norm | Small commissions → small absolute fee; needs accurate commission records; rate sensitivity for merchants |
| **B. Flat fee per validated conversion** | Fixed amount per conversion, regardless of value | Predictable per-transaction revenue; easy to reason about | Unfair on high-value/low-value items; merchants with low AOV may object; hard to compare to market |
| **C. % of GMV / order value** | Fee on order value, separate from commission | Larger absolute fee | Conflicts with affiliate economics; merchant sees double-pay; unusual; likely resisted |
| **D. Hybrid: base % + minimum per conversion** | Small % with a floor | Protects revenue on tiny commissions | More complex; can look punitive; needs clear disclosure |
| **E. Free to affiliate, paid merchant tier** | Oxiverse charges merchants a platform fee, no per-commission cut | Simple affiliate payout (full commission); attractive to publishers | Merchant acquisition harder; revenue depends on merchant volume; may conflict with "merchant pays commission to Oxiverse" framing |

**[RECOMMENDATION]** Model A with a configurable rate per programme (and a configurable minimum per conversion if needed). Reasons: it matches market convention, it's transparent to both sides, and it keeps the affiliate's effective commission auditable as `commission − network fee = payout`. Implement the fee as a ledger line, not a subtraction at payout time, so disputes can be resolved. Avoid C. Consider E only if affiliate acquisition is the binding constraint and merchants will accept a platform fee.

**[ASSUMPTION]** A small agreed network fee ("small, agreed") is commercially acceptable to your first merchants. Validate with the first 2–3 merchants before building fee logic beyond a configurable rate.

---

## 6. Unresolved questions and risks (ranked)

### 6.1 Business/legal
1. **Can Oxiverse legally receive merchant commissions and pay affiliates in each target jurisdiction?** If not, the settlement model changes (§9.3). **[HIGH — blocking]**
2. **Contract structure**: merchant agreement (authorisation, data use, conversion reporting, indemnity, termination, post-termination commissions) and affiliate agreement (prohibited traffic, disclosure, clawback, tax duties, termination). **[HIGH]**
3. **GST/TDS/invoicing/reporting**: who is supplier, what is taxable, TDS withholding and filing, PAN collection, e-invoicing if applicable, and how network fee and affiliate payouts are documented. **[HIGH — needs CA/counsel; do not hard-code 5%/20% without confirmation]**
4. **Cross-border payouts**: currency, FX, withholding, contractor vs employee classification, and local registration. Start domestic. **[MEDIUM]**
5. **Payment-provider-mediated settlement**: whether a PSP/escrow/ledger provider is preferable (lower regulatory burden, higher fee, less control). **[MEDIUM — see §9.3]**
6. **Data protection**: what is personal data (affiliate business data, IPs used for fraud checks, any merchant-reported identifiers), retention, and disclosures. **[MEDIUM]**
7. **Consumer disclosure / advertising rules**: affiliate disclosure obligations per market, and whether your search UI's disclosure satisfies them. **[MEDIUM]**
8. **OCL scope**: the network is a new Oxiverse service, so it falls under OCL's "all Oxiverse services" definition. Decide whether the network core ships OCL and whether payout/KYC components stay proprietary (recommended: split). **[MEDIUM — affects "others can use it"]**
9. **Merchant data grant**: explicit licence to display/link offers, storage limits, no standing index, no redistribution, and a per-merchant `redistribution_allowed` default false. **[HIGH — otherwise you repeat the Flipkart/Reliance/Shopify problem]**
10. **Sanctioning/compliance owner**: who signs off merchants and who handles disputes/chargebacks. **[MEDIUM]**

### 6.2 Market/commercial
11. **Network fee benchmark**: verify actual contract terms with 2–3 merchants; the 5–25% figure is a blog, not a contract. **[MEDIUM]**
12. **Merchant acquisition**: which merchants will contract with Oxiverse directly (vs. requiring them to join an existing network)? This determines the entire sales motion. **[HIGH]**
13. **Affiliate acquisition for other publishers**: what makes a third-party publisher choose Oxiverse over Cuelinks/Admitad/vCommission (breadth, payout speed, transparency, approval speed)? Without an answer, "available to others" is a feature, not a business. **[HIGH]**
14. **Conversion reporting reliability by merchant**: some merchants may not support S2S. Plan for report polling and manual uploads, and price the operational cost. **[HIGH]**
15. **Refunds/chargebacks/clawbacks**: who bears the loss, and how it interacts with payout timing. **[HIGH]**

### 6.3 Technical
16. **Attribution window and click model per programme** — must be configured, not global. **[HIGH]**
17. **Idempotency and duplicate conversions** across postback + polling + manual upload. **[HIGH]**
18. **Quota/cost model**: how to estimate cost per query when merchant rate limits and pricing are opaque. **[MEDIUM]**
19. **Security of the click endpoint and conversion endpoint**: auth, replay protection, signature verification, abuse. **[HIGH]**
20. **Existing crawler/SSRF gaps** if any crawling is involved in discovery — fix before use. **[HIGH — already documented]**
21. **Retention**: click/conversion/ledger retention vs privacy and dispute needs. **[MEDIUM]**
22. **Extensibility for future publishers**: API/CLI for link generation, conversion reporting, and statements, so third parties don't need internal access. **[MEDIUM]**

---

## 7. Recommended MVP architecture

**[RECOMMENDATION]** Build the network core and a *narrow* search path, in this order. Nothing here requires a general shopping engine.

**Phase 0 — decisions and contracts (no code)**
- Counsel/CA review of §6.1 items 1–3, 8, 9.
- Merchant term sheet for 2–3 merchants; confirm they will contract with Oxiverse and support conversion reporting (postback or report).
- Decide settlement model (§9.3) and network fee basis (§5).
- Publish the attribution rules and affiliate approval policy.

**Phase 1 — network core (single merchant, IntentForge as first affiliate)**
- Merchant onboarding with domain verification + authorisation attestation (manual/assisted is fine).
- Affiliate onboarding with ownership verification + probation; KYC gating payout only.
- Click endpoint: token resolution, click record, 302. No cookies, no customer data.
- Conversion intake: one adapter (S2S postback if available, else report polling), idempotency, validation states, missing-conversion claims path.
- Commission ledger: rule-versioned computation, network fee as a line, holds, manual adjustments with audit.
- Settlement: statement + manual payout (bank transfer) with reconciliation, run in **shadow mode** first (compute but don't pay) for one full cycle.
- Test harness: property-style tests that commission is a pure function of (conversion, programme terms, rule version), that retries don't double-count, and that fee/holds are visible as separate lines.

**Phase 2 — product search, optional and narrow**
- Adapter for **one** merchant grant that permits live product lookup with a documented quota and storage terms.
- Intent-gated activation, per-merchant and per-affiliate quotas, cost-per-query budgeting, caching only if permitted, clear staleness labelling, and graceful fallback to web results.
- Usage/cost accounting with alerts and automatic unavailability when quota is hit.
- Publish fair-access policy before any second affiliate gets access.

**Explicitly not in MVP**: general shopping index, crawling merchant catalogues, multi-merchant aggregation of product data, cross-border payouts, automated payouts, self-serve merchant provisioning, any customer tracking or advertising profiles.

**Why this order**: the network core is the thing you committed to, and its correctness (attribution + conversion + ledger) is the moat. Product search is the highest legal/operational risk and the least proven demand; it can be added per merchant without changing the core, which is exactly why it must be a separate grant and module.

---

## 8. How the design maps to your constraints

| Your constraint | How this design satisfies it | Where it could still break |
|---|---|---|
| No customer profiling / cross-site surveillance | Click records hold affiliate/programme/destination, not customer; no cookies on your domain; no profiles | Fraud checks using IP/device are personal data in some jurisdictions — scope and disclose; merchant-side tracking is their contract |
| No unauthorised catalogue scraping | Merchant-supplied offers only; ingestion logged with provenance; no crawler for catalogue | Merchant grants must explicitly cover storage/display; otherwise even "merchant-supplied" data may exceed the grant |
| No unauthorised permanent indexing | Search results live by default; storage only per grant; TTLs; label stale data | If you cache "just in case", you've created an index — make storage an explicit grant flag |
| No commission-based ranking manipulation | Network has no code path from commission to search ranking; existing contract tests enforce post-rank decoration only | Any future "boost paid placements" feature would break this — treat as a hard rule |
| Merchant-supplied data + authorised APIs only | `search_grant` and `data_grant` as first-class objects with scope/limits/expiry | Grant management must be auditable; otherwise compliance is manual |
| Transparent network fees and affiliate earnings | Fee as separate ledger line; statements show gross/fee/deduction/net | Fee rate changes need effective dating and back-office clarity |

---

## 9. Decisions that genuinely need resolving before implementation

### 9.1 Legal/structural
1. **Agent vs intermediary**: does Oxiverse receive merchant commission as the merchant's agent, or as its own service? This changes tax, contracts, and liability. **[Blocking]**
2. **Merchant and affiliate agreement templates**, including termination and post-termination commission treatment. **[Blocking]**
3. **Tax/regulatory position** (GST/TDS/invoicing/reporting) and whether a CA/legal opinion is needed before the first payout. **[Blocking]**
4. **OCL licensing decision** for the network core vs payout/KYC components. **[Before public release; before onboarding third parties]**

### 9.2 Payment
5. **Settlement model**:
   - **(a) Direct agent**: Oxiverse collects from merchants, pays affiliates. Best UX; highest regulatory/working-capital exposure; needs banking and likely a PSP/ledger.
   - **(b) PSP-mediated**: a payment provider handles rails/escrow; Oxiverse orchestrates. Lower burden, higher fees, less control. **[RECOMMENDATION for MVP]**
   - **(c) Merchant pays affiliate directly**, Oxiverse coordinates and reconciles. Simplest legally; weaker UX and more manual work.
   **[RECOMMENDATION]** Start with (b) or (c) for the first cycle; move to (a) only if volume and compliance justify it.
6. **TDS/PAN handling**, minimum thresholds, holdback periods, clawback rules, and who bears chargeback loss. **[Blocking for payout]**
7. **Cross-border**: defer; if needed, one corridor at a time with documented FX/withholding.

### 9.3 Integration
8. **Conversion reporting capability per merchant** — postback vs polling vs manual. Confirm with each merchant; this is the adoption gate. **[Blocking for that merchant]**
9. **Product-search grant terms** — endpoints, quotas, caching, storage, expiry, and whether results may be stored at all. **[Blocking for search]**
10. **Attribution parameters** — window, click model, multi-order, late conversions. **[Before launch]**
11. **Which merchants, in which category/geo**, for the first cycle. **[Before launch]**

---

## 10. Recommended next actions (research, not implementation)

1. Write the merchant term sheet and affiliate term sheet skeletons (one page each) so counsel can review the actual obligations, not abstract questions.
2. Contact 2–3 merchants with the specific question set: do you contract with networks directly; do you support S2S conversion postbacks or only report export; what are your attribution windows, validation lags, refund/chargeback rules, and any product-search API with quota/storage terms; and do you permit a network to display/link your offers (and with what storage limits).
3. Get a CA/lawyer review focused on: collecting merchant commission, paying affiliates, TDS/PAN, GST treatment of the network fee, and cross-border if any.
4. Build a spreadsheet-grade prototype of the ledger (conversions → commission → fee → holds → net → payout) for one hypothetical merchant and one affiliate, and stress it with: retries, duplicate postbacks, late conversions, partial refunds, chargebacks, and a rate change mid-period. If the arithmetic can't be audited by a human, the software won't save it.
5. Only then start Phase 1 code, reusing `affiliate.rs` for link rendering and extending the contract tests to cover the ledger's purity and idempotency.

---

## 11. Assumptions to validate (not facts)

- Oxiverse can lawfully act as collector/payer in its target jurisdictions. **[Validate before contracting]**
- A small network fee is acceptable to first merchants. **[Validate with 2–3 merchants]**
- Merchants will support automated conversion reporting (postback or reliable export). **[Validate per merchant]**
- IntentForge's traffic will produce enough shopper intent to make a narrow product-search surface useful. **[Measure; don't assume]**
- Third-party publishers would choose Oxiverse over existing networks on approval speed/transparency. **[Test with a small cohort; it is a hypothesis, not a given]**
- The 5%/20% TDS figures and the ₹25,000/₹1,000/₹500 thresholds are current and applicable. **[Verify with CA and in-account; the Flipkart FAQ/Page conflict already shows vendor pages go stale]**

---

## 12. Sources and internal references

- `docs/research-2026-11/03_COMMERCE_DATA_RESEARCH.md` — merchant programme terms, API limits, licensing clauses, payment terms.
- `docs/research-2026-11/11_COMMERCE_COST_ANALYSIS.md` — commission cards, payment thresholds, Cuelinks revenue-share note, Croma/Cuelinks network terms.
- `docs/research-2026-11/FOUNDER_REVIEW.md` — commerce licensing risk summary; recommendation to build around the permission landscape.
- `docs/research-2026-11/10_OPEN_DECISIONS_AND_RISKS.md` — D6, D7, D8, D10, D11, D4A.
- `docs/research/affiliate-networks-candidates.md` — network candidate list and approval gates.
- `services/gateway/src/affiliate.rs`, `commerce_contract_tests.rs`, `data/commerce/affiliate.json`, `data/commerce/affiliate_programs.json` — existing link-rendering engine and its invariant tests.
- `API_REFERENCE.md` — `/shopping`, `/commerce/extract`, provenance and offer-comparison behaviour.

**Note on source quality:** several vendor pages conflict (Flipkart thresholds; Amazon headline vs rate card; Cuelinks blog vs contract). This document flags those rather than picking silently. Anything marked [INFERRED] or [ASSUMPTION] must be verified before it drives money or contracts.