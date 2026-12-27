# IntentForge — Search UI & API Study

**Date:** 2026-12-08 · **Repo:** `C:/Users/Likhith/Documents/projects/intentforge` · **Branch state:** HEAD `c74c480`
**Scope:** (A) Read-only map of the gateway API, services, and current frontend state. (B) Cited web research on modern search-UX expectations (Google, Bing, DuckDuckGo, Brave, Kagi, Startpage, Ecosia). (C) Gap analysis for public hosting, affiliate links, and the shopping/product API, with prioritised recommendations for the December 2026 goals (public hosting, affiliate networks, shopping API).

> **Provenance note:** no partial report existed at this path (`docs/research/` did not exist). This file is written fresh from the code and the sources below. Internal claims cite repo files/lines; external claims carry numbered citations resolved in **Sources** at the end.

## TL;DR

- **The backend is real; the frontend is not in this repo.** Zero `.html/.js/.ts/.tsx/.css` files exist outside build artefacts. The only UI artefact is `UI_PROMPT_GOOGLE_STITCH.md` (a 302-line generation spec), and git history shows a UI prototype was deliberately removed (`a4ebf1d chore: remove UI prototype from backend repo`). `GET /` returns plain text `IntentForge-v2 Gateway`.
- **The API is wider than the README table suggests:** 14 open paths (root/health, `/search` + `/search/fast`, 3 verticals, 6 introspection, leaderboard) and 10 keyed paths (shopping, commerce extract, 7 goals paths, consents).
- **Shopping is already designed honestly** — post-rank affiliate decoration, exact-model-only gate, per-result provenance (`observed_at`, `source`), snippet-derived facts labelled, offer comparisons grouped by GTIN/SKU. The blockers are integration-shaped, not concept-shaped: `/shopping` sits behind the API-key middleware (a public browser app cannot hold that key), there is no CORS layer, the Rakuten env-var names in `affiliate.json` are misspelled `RAKTUEN_*`, offer comparison sorts prices numerically with **no currency guard**, and no affiliate key names appear in `.env.example` or the prod compose.
- **Every competitor now leads with an answer, not a link list** — Google AI Overviews, Bing AI Overview/AI Mode, Brave Ask Brave, DuckDuckGo Search Assist, Kagi instant answers. IntentForge already computes the ingredients (`intent`, `distribution`, `spell_corrected_query`, `geo_location`, `expanded_queries`, `deep_result`) but exposes no answer/instant-answer endpoint and no suggestions endpoint.
- **Speed is the hardest UX gap:** documented cold `/search` is ~3.8–4.9 s (cached ~3–15 ms, `/search/fast` ~13 ms). The fix the codebase already prescribes — fire fast + full in parallel and progressively replace — must be the default UI pattern, because waiting ~5 s for first paint fails modern responsiveness expectations (INP "good" is ≤200 ms at the 75th percentile[11]).

---

## 1. API map (Part A — verified against code)

Source of truth used: `services/gateway/src/main.rs` router (lines 14570–14604), `services/gateway/src/auth.rs`, `services/gateway/src/affiliate.rs`, `API_REFERENCE.md` (2,522 lines, largely live-verified 2026-08/09), `README.md`. The gateway is a single Rust/Axum binary on port **4000** (`GATEWAY_PORT` env override), with a global 30 s `TimeoutLayer`.

### 1.1 Routes

| Method | Path | Auth | Purpose | Key params | Response |
|---|---|---|---|---|---|
| GET | `/` | open | Service identifier | — | `text/plain` "IntentForge-v2 Gateway" |
| GET | `/health` | open | Liveness | — | `text/plain` "OK" (static — not dependency-aware) |
| GET | `/search` | open | Full federated search: intent + constraints + spell + geo + rank | `q`, `limit`/`count`/`n` (default 24), `offset`, `snapshot_id`, `ip` | `UnifiedResponse` (see 1.3) |
| GET | `/search/fast` | open | Local Tantivy index only, ~13 ms | `q`, `limit` (default 10) | `{source:"local", count, results[]}` |
| GET | `/images` | open | Image vertical (2× SearXNG) | `q`, `limit` | `{count, query, results[]}` — `title,url,image_url,thumbnail_url,description,source,score` |
| GET | `/videos` | open | Video vertical (SearXNG + Invidious) | `q`, `limit` (default 20) | `{count, query, results[]}` — `title,url,description,video_id,thumbnail,source,score` |
| GET | `/news` | open | News vertical | `q`, `limit` | `{count, query, results[]}` — `title,url,description,published_at,source,score` |
| GET | `/shopping` | **key** | Same ranking as `/search` + commerce facts + affiliate + offer comparisons | same as `/search` | `UnifiedResponse` + per-result `commerce`, `commerce_provenance`, `affiliate`; top-level `offer_comparisons` |
| POST | `/commerce/extract` | **key** | Run the honest extractor on supplied HTML/URL (verification primitive) | body `{html?, url?}` | `CommerceOffer` (all fields optional) |
| GET | `/spellcheck` | open | Whole-query correction | `q` | `{query, corrected, changed, corrections[]}` |
| GET | `/analyze` | open | Negation-gate transparency | `q` | exclusions / declined / manner qualifiers / decisions |
| GET | `/inspect` | open | Full `/search` reasoning surface in one call | `q` | spelling + negation + intent + constraints + recency + quality |
| GET | `/geolocate` | open | Show IP/query location resolution | `q`, `ip?` | resolved location + source |
| GET | `/intent` | open | Intent classification only | `q` | intent/category/confidence/distribution/expanded queries |
| GET | `/video` | open | Video-intent + non-video pin decision | `q` | `video_intent`, `would_pin_non_video_sources`, … |
| GET | `/goals/leaderboard` | open* | Public leaderboard (bare JSON array) | — | `[]` or entries |
| GET/POST | `/goals` | **key** | List/create roadmaps | body per goals API | goal + questions/roadmap |
| POST | `/goals/quick` | **key** | One-shot roadmap from a goal string | body | roadmap |
| GET | `/goals/:goal_id` | **key** | Fetch goal | — | goal |
| POST | `/goals/:goal_id/answers` | **key** | Submit discovery answers | body | roadmap |
| POST | `/goals/:goal_id/phases/:phase_id/complete` | **key** | Complete a phase | — | goal |
| GET/POST | `/goals/:goal_id/progress` | **key** | Read/update progress | body `{phase_id,is_completed}` | goal |
| POST | `/goals/claim` | **key** | Claim anonymous goal into an account | body | goal |
| PUT | `/consents/:purpose` | **key** | Set consent | body | consent |

\* `/goals/leaderboard` is registered on the **open** router (main.rs:14584) and `auth_middleware` additionally exempts it (main.rs:56). The README auth table saying otherwise is doc drift — see §4.

Unknown routes return JSON `404 {error:"not_found", message:"Unknown route"}` via `json_not_found` + `normalize_framework_errors` (405 likewise normalised).

### 1.2 Auth — three credential classes, one middleware

The merged sub-router (`/commerce/extract`, `/shopping`, `/goals*`, `/consents/*`) is wrapped by `auth_middleware` (main.rs:49–78). A request passes if **any** of:

1. **API key** — `x-api-key: <key>` or `Authorization: Bearer <key>`, matched against `INTENTFORGE_API_KEYS` (comma-separated). `INTENTFORGE_DEV_MODE=1` additionally accepts the built-in `intentforge-dev-key` (dev compose only). Fail-closed: with neither configured, every key is rejected. Failure: `401 {"error":"unauthorized"}` (note: no `message` field on this one).
2. **Supabase JWT** — accepted **only** on `/goals*` and `/consents*`. `auth.rs` validates by calling Supabase `GET /auth/v1/user` with the `SUPABASE_URL` + publishable/anon key and caching the subject UUID for 5 minutes (no local JWKS crypto).
3. **Anonymous owner** — `x-anonymous-owner: <ref>` header, accepted **only** on `/goals*` (never `/shopping` or `/commerce/extract`), subject to `goals::valid_owner_ref`.

Search, verticals, and all introspection endpoints are **open and unauthenticated**.

### 1.3 `/search` response shape (`UnifiedResponse`, main.rs:934)

Always present: `query`, `intent`, `category`, `confidence` (~0.30–0.90), `constraints[]`, `structured_constraints{}`, `expanded_queries[]`, `distribution{}` (8 subtypes), `results[]`, `results_before_filter`, `results_after_filter`, `total`, `limit`, `offset`, `has_more`.

Optional (omitted when absent — **never rely on nulls**): `applied_constraints`, `spell_corrected_query`, `query_quality` (low/junk), `geo_location`, `warnings`, `ignored_constraints`, `partial_results`, `price_verified`, `recall_gap_terms`, `deep_result` (download/vendor detection: `result_type, vendor_name, direct_download_url, …`), `snapshot_id`, and `shopping` (see 1.6).

`MergedResult` (main.rs:856): `url, title, content, score, authority, sources[]` (e.g. `["bing","brave","local"]`), `is_local`, `quality`, optional `published_date`, `price`, `currency`, `commerce`, `commerce_provenance`. **There is no thumbnail/image field on web results** — product imagery only exists inside `commerce.data.image` (OfferFacts, main.rs:3580) when structured data was present.

### 1.4 Query language, filters, pagination

Operators parsed from `q` into `structured_constraints` + `applied_constraints`: `site:`, `filetype:`, `intitle:`, `inurl:`, `intext:`, `related:`, `lang:`, `after:`/`before:` (plus natural-language ranges: "past 7 days", "latest", … auto-convert), `price:<N`, `price:>N`, `price_min:`, `price_max:`, soft `not X` (entity-gated), and hard `NOT:<term>` / `NOT:"<phrase>"` (unconditional drop, alt-listing exemption). Date/price filters are **fail-open**: dateless results are kept rather than emptying the set — the UI must never claim a filter "removed everything".

Pagination: `limit`/`offset` (+ `count`/`n` aliases), `total`, `has_more = offset+limit < total`. **Stable paging needs the snapshot token:** pass back `snapshot_id` from page 1 (immutable 120 s); without it each page is a fresh fan-out and `total` is an estimate. Invalid numerics (`limit=abc`, `-5`, `1.5`) return the JSON envelope `400 invalid_parameter` naming the field.

### 1.5 Errors

| Status | `error` | When |
|---|---|---|
| 400 | `empty_query` | `q` missing/empty/no alphabetic char |
| 400 | `invalid_query` | stopword-only, single unprotected char, or gibberish (`query_quality:"junk"`) |
| 400 | `invalid_parameter` | non-numeric `limit/offset/count/n` |
| 400 | `empty_request` / `invalid_url` | `POST /commerce/extract` (both fields blank / non-http(s) URL) |
| 401 | `unauthorized` | keyed route without a valid credential |
| 404/405 | `not_found` / `method_not_allowed` | unknown route / wrong method (normalised JSON) |
| 422 | `invalid_payload` | malformed goals payloads |
| 200 + `error:"upstream_unavailable"` | — | documented all-engines-down mode (**not yet reproduced live** per API_REFERENCE) |

Inconsistency to fix in the client (or server): verticals/fast endpoints return a **different** 400 shape — `{error:"Missing or empty query parameter 'q'", results:[], count:0}` — where `error` is a sentence, not a code.

### 1.6 Shopping / commerce / affiliate (the monetisation surface)

Design invariants (API_REFERENCE "Commerce Search", affiliate.rs, main.rs `handle_shopping`):

- **No ranking manipulation.** `/shopping` reuses the exact `/search` pipeline; affiliate decoration is a strict post-rank pass on already-ordered results, locked by order-invariance tests (with/without keys, with `bf`/`fbu`).
- **Exact-model-only monetisation.** Affiliate blocks appear only when the query names an exact model (runtime regexes in `data/commerce/exact_model_brands.json`); broad queries ("best wireless earbuds under 50") get **no** affiliate links anywhere, including `/shopping`.
- **Honest facts only.** `commerce.data` (price, currency, availability, merchant, condition, sku, gtin, rating/rating_count, price_low/high, offer_count, name, image, price_valid_until) is extracted from that result's own page (JSON-LD Product, OG `product:*`, microdata) or, as a labelled fallback, from its snippet (`source:"snippet_extracted"`). Missing fact ⇒ field omitted/`null`, never guessed. Every result carries `commerce_provenance {url, observed_at, fetched, reason, source}` — `reason` ∈ `fetched|fetch_failed|not_fetched`; a `null observed_at` means "never observed", and the UI must say so.
- **Main-path strip.** `/search` itself gains a `shopping` field (`{results[≤8], offer_comparisons?}`) when intent is transactional / distribution ≥0.50 / price bound present **and** ≥1 candidate has facts. Enrichment window is top-24 ranked results; the strip is a subsequence of ranked order; `results` is never touched.
- **Offer comparisons** group offers sharing GTIN (preferred) or SKU, sort by extracted price ascending, and flag `mixed_observation_times`. **Bug-shaped gap:** the sort is purely numeric (main.rs:3754) with no currency grouping — a ₹20,000 offer sorts *below* a $198 offer in the same comparison and a UI could present that as "cheapest". Must be fixed server-side (group/sort per currency) or suppressed client-side.
- **Affiliate engine** is data-driven (`data/commerce/affiliate.json`): 5 networks — Sovrn Commerce (`wrap`, supports `bf` bid-floor/`fbu` fallback, fallback validated against IANA doc domains at load), Skimlinks (`wrap`), eBay Partner Network (`append_params`), Amazon Associates (`append_params`, `tag`), Rakuten Advertising (`append_params`). Keys come from env vars named by `key_env`/`param_env`; missing key ⇒ `affiliate:null`, result still returned. No user id, query text, session, or IP is ever placed in an affiliate parameter (coarsest sub-id is the merchant host).
- **Concrete defects found:** (i) Rakuten rows name env vars **`RAKTUEN_LINKSYNERGY_ID` / `RAKTUEN_MERCHANT_ID`** (misspelled) — setting the correctly-spelled names silently never decorates; (ii) **no affiliate key names exist in `.env.example`**, and prod compose passes none through (only dev compose sets a dummy `SOVRN_COMMERCE_KEY`) — so the documented prod path to enable monetisation is missing; (iii) IANA-placeholder `fallback_url` guard exists, shipped Sovrn row has `fallback_url:null` (good).

### 1.7 Services & deployment facts

Prod compose defines **18 services** (dev: 17) — the brief's "13" undercounts: `gluetun` (VPN namespace owner, ProtonVPN/OpenVPN), `vpn-rotator`, `tor`, `tor2`, `searxng`, `searxng2`, `invidious` + `invidious-db` + `invidious-migrate`, `indexer` (Tantivy, :6000), `crawler` (:5001), `intent-engine` (BERT/Candle, :3005), `geolite2-updater`, `gateway` (:4000), `traefik` (prod only), `cloudflared` + `cloudflared-origin` + `cloudflared-watchdog`. All services share gluetun's network namespace; IPs rotate on 429/CAPTCHA signals and every 10 min. `.env` needs VPN credentials and `MAXMIND_LICENSE_KEY` (+ `TUNNEL_TOKEN`, Supabase keys, `INTENTFORGE_API_KEYS` per `.env.example`).

Live check during this study: all dev containers report Up/healthy and `GET /health` returns `OK` from inside the gateway container; host-side `127.0.0.1:4000` refused connections at study time, so **all API claims below rest on code + the 2,522-line transcribed reference, not a fresh host-side probe**.

Performance (documented, live-measured): cold `/search` ~3.8–4.9 s, cached repeat ~3–15 ms (5-min TTL), `/search/fast` ~13 ms, `/images` ~2–4 s, `/news` ~2.3 s, `/videos` ~3–5 s. Gateway timeout 30 s; commerce enrichment wall-capped (~22 s budget shared across passes).

**Not found anywhere in the gateway:** CORS headers/layer, inbound per-client rate limiting (the `RateLimitTracker` is *outbound* — it rotates VPN IPs when SearXNG 429s), an OpenAPI/Swagger spec, a `/suggest` endpoint, streaming/SSE, or a dependency-aware health check.

---

## 2. Current frontend / search UI state

**There is no frontend in this repo.** A full-tree scan found zero HTML/JS/TS/CSS app files (excluding Rust `target/`). `GET /` is a plain-text identifier. The last UI code was removed in commit `a4ebf1d`.

What exists instead is a **spec**: `UI_PROMPT_GOOGLE_STITCH.md` describes the intended product in detail — tabbed shell (Search/Goals/Settings/API-key, Shopping, placeholders for Unified Search, Products, Local, Admin/Dashboard, Submit); large search box with advanced-options dropdown; result cards with title/snippet/host + source badges (`via VPN`, `via Tor`, `local index`); an "intelligence panel" (intent, confidence, expanded-query chips, applied constraints, "Did you mean…?"); Web/Images/Videos/News tabs sharing one query; parallel `/search/fast` + `/search` with progressive replacement; offset pagination; goals wizard + roadmap view + leaderboard; API-key settings stored client-side only; shopping block with provenance labels and an offer-comparison table; and hard rules (no analytics/trackers/external fonts, self-host everything, omitted-not-null fields, never show stale prices as current, 1-indexed phases, anonymous-goal 6 h TTL countdown).

That spec is broadly aligned with the live API (shapes in its §6 match the reference), with known drift: it inherits the README's stale auth description for `/goals/leaderboard`, and its rule 5 claims pagination caching behaviour that the snapshot mechanism supersedes. **Treat the Stitch prompt as requirements input, not as a description of shipped UI.** Any public launch needs the frontend built (or the removed prototype restored and audited) — plus the gateway changes in §4–§5 that the spec assumes but the API does not yet provide (CORS, a public-safe shopping path, suggestions).

---

## 3. What users now expect — research (Part B)

### 3.1 The six engines, as they present themselves today

| Engine | Answer layer | Verticals / rich results | Privacy cue (their words) | Control differentiators |
|---|---|---|---|---|
| **Google** | AI Overviews: an "AI-generated snapshot with key information and links to dig deeper" shown when systems judge generative AI helpful; Google warns "AI responses may include mistakes" and offers a Web filter that shows "only text-based links" without AI features[1]. Knowledge panels give "a quick snapshot" for entities as information boxes sourced across the web[2]. | Images, video, news, shopping, maps, flights; product rich results carry price/availability/ratings in-line[15] | Account-based personalisation; privacy is a settings topic, not the product | Follow-up ask-bar into AI Mode; "Web" escape hatch[1] |
| **Bing** | AI Overview puts a "clear, summarized answer… at the top" with source links; AI Mode supports follow-ups, media results, and full reference lists ("Show all")[3]. | Shopping ("compare prices, read reviews on millions of products")[3], images/video, knowledge panels | Microsoft-account personalisation | AI Mode vs traditional search split; suggestion cards[3] |
| **DuckDuckGo** | Search Assist: optional brief AI answer that "always link[s] directly to one or two sources", expandable, with follow-ups in Duck.ai; frequency is user-settable — often / sometimes / on-demand / **never**[5]. | "regular links, images, videos, news, sports, weather, stocks, quick facts"[4]; 13,566 `!bang` shortcuts incl. a Shopping category[18] | "never tracks your searches"; no search-history filter bubble[4] | Bangs; one-tap "Use DuckDuckGo Without AI"[5][18] |
| **Brave Search** | Ask Brave "combines AI chat with the familiarity of a search results page" — summaries plus supporting "videos, websites, products" and follow-ups, on the same SERP[6]. | Web/images/news/video; AI answers cite supporting pages/products[6] | "doesn't profile you… we don't collect it in the first place"; own built-from-scratch index[6] | Goggles: community re-ranking/filter rules; independent index transparency[6] |
| **Kagi** | Instant AI answers above results on demand; Assistant with web access, lenses apply to it too[8] | Images/news verticals (each counts as a search)[8] | "no ads, no tracking, no noise… fully funded by its users"[7]; domain ranking up/down/block, Lenses, SlopStop filters[8] | **Paid** ($5–$25/mo tiers): users pay money instead of attention; heavy personalisation (rank/block domains)[7][8] |
| **Startpage / Ecosia** | No native AI answer layer in their positioning | Startpage: Google results fetched anonymously; **Anonymous View** proxies the destination page to hide IP/identifiers[19]. Ecosia: Bing/Google results + "Instant Responses" from specialised sources[9] | Startpage: "does not log IP addresses or search history nor pass any part of an IP address to search partners" (2021 comparison)[19]. Ecosia (honest-counterpoint): it **does** send IP + search terms to Bing/Google, anonymising IPs after max 7 days[9] | Startpage: anonymous browsing of results. Ecosia: profits fund tree planting; consented personalisation only[9] |

### 3.2 Cross-cutting expectations

- **The answer comes first, links second.** Every major engine now summarises at the top and keeps the classic link list below as evidence/depth[1][3][6]. Google explicitly keeps a no-AI "Web" filter because users want the escape hatch[1]; DuckDuckGo lets users set AI frequency down to "never"[5]; Kagi frames AI as on-demand. Expectation: *optional, cited, dismissible* AI — never an uncited wall.
- **Users scan in pinball patterns, not F-patterns.** NNGroup's eyetracking found modern SERPs with rich features make users bounce nonlinearly between results and features, hunting salient keywords and quick answers ("elements that gave quick answers also received a lot of attention")[10]. Design implication: each result/feature must be scannable in isolation — clear title, host, snippet, date, and badges at a glance; nothing essential buried below a fold of chrome.
- **Knowledge panels / instant answers for entities and simple questions.** Google's panels are entity boxes ("people, places, organizations, things") auto-sourced across the web[2]; DuckDuckGo ships sports/weather/stocks "quick facts" as first-class SERP elements[4]. Users expect the tall-is-the-Eiffel-Tower class of query to be answered inline, with the source one click away.
- **Verticals are tabs + inline carousels.** Images/videos/news are universal (DuckDuckGo lists them as baseline[4]); shopping appears both as a tab/filter and as in-line product cards with price, availability, and ratings[15][6]. IntentForge already has the four endpoints — it lacks the *inline* surfacing except for shopping.
- **Filters are expected to be visible controls, not query syntax.** Date range, site, file type, language, price — users expect these as chips/dropdowns with counts, even though power users also type operators. IntentForge's operators exist server-side; there is no structured filter parameter, so the UI must either inject operators into `q` or the API needs filter params.
- **Privacy cues are product copy, and must be literally true.** Brave's pitch is non-profiling + independent index[6]; DuckDuckGo's is never-tracked search[4]; Startpage's is IP-masking to partners[19]. Ecosia is the cautionary template: it states plainly that IP + search terms go to Bing/Google and IPs are anonymised within 7 days[9]. IntentForge's honest version: queries leave via VPN (SearXNG-1) and Tor (SearXNG-2) so upstream engines never see the user's IP; geolocation is a local MaxMind lookup; no analytics/cookies. Say exactly that — no more, no less.
- **Autocomplete/suggestions in the box.** The W3C APG combobox pattern describes the search field that "may suggest similar or previous searches to save the user time", with defined keyboard behaviour (arrows, home/end, escape) and `aria-autocomplete` modes[12]. Users expect suggestions while typing; IntentForge has **no suggestion endpoint** (only whole-query `/spellcheck` and the sparse local index behind `/search/fast`).
- **Mobile is the primary surface.** Brave markets desktop+mobile SERP screenshots side by side[6]; sticky search box, thumb-reach tabs, large tap targets, and image adjacency are table stakes. Nothing in this repo can be audited for mobile yet — there is no UI.
- **Accessibility is a baseline, not a feature.** WCAG 2.2 conformance covers keyboard operability, visible focus, error identification/suggestion, and target-size minimums[20]; the APG combobox pattern specifies the exact roles/states for a search box with suggestions[12]. A search UI that traps keyboard focus in the suggestion popup or hides the spell-correction suggestion from screen readers will fail both users and audits.
- **Speed = perceived speed.** INP "good" is ≤200 ms (75th percentile, mobile and desktop segmented); >500 ms is poor responsiveness[11]. A search page whose first meaningful results land at 4–5 s feels broken against competitors whose first paint is near-instant — hence the parallel fast/full pattern, skeleton rows, and keeping the typed query + filters editable while results stream.
- **Shopping cards carry price, availability, rating, merchant — with provenance.** Google's product experiences show exactly these fields in results[15], and Brave's Ask Brave surfaces "products" alongside summaries[6]. Users also expect the price to be *current*; IntentForge's `observed_at` labelling (including "observation time unknown" and non-simultaneous-spread warnings) is ahead of typical practice — keep it visible, don't bury it in a tooltip.

### 3.3 Table-stakes vs differentiators

**Table-stakes (absence = "broken search"):** instant-feeling first results (fast local + skeleton → full), classic link list with title/host/snippet/date, Web/Images/Video/News tabs, spell-correction notice ("Showing results for X"), pagination or continuous scroll that doesn't lose place, working filters (any time / site / file type / language / price), cited AI/instant answer block with a Web-only escape, entity/quick-answer panel for obvious factoids, mobile-first responsive layout, full keyboard + screen-reader operability (APG combobox), HTTPS, shareable/bookmarkable query URLs (`?q=` state), empty/error states that explain and offer retry.

**Differentiators (where IntentForge can win):** (1) **Radical provenance** — per-result source badges (Bing/Brave/local, via VPN/Tor), intent + confidence + applied/ignored constraints shown honestly (no competitor exposes "we declined this exclusion" like `/analyze` does); (2) **honest commerce** — observed-at prices, labelled snippet-derived facts, non-simultaneous comparison warnings, no rank manipulation, exact-model-only affiliate (vs ad-laden shopping); (3) **privacy architecture made visible** — VPN/Tor egress per result path, no cookies/analytics/trackers, local spell/geo; (4) **transparent recall gaps** (`recall_gap_terms`) — admitting an index gap competitors hide; (5) **user-controlled AI frequency** (often→never, following DuckDuckGo[5]/Google-Web-filter[1] patterns) with every AI claim linked to 1–2 sources; (6) **domain-level control** (Kagi-style rank/block + lens presets[8]) without an account; (7) Indian-market shopping truth set: ₹/INR-first price comparison across Flipkart/Amazon.in/Croma-style merchants — directly aligned with the affiliate goal.

---

## 4. Gap analysis

### 4.1 Public hosting

| # | Gap | Evidence | Severity |
|---|---|---|---|
| H1 | **No frontend exists.** Public launch = build it (or restore prototype). Root serves text only. | §2; `a4ebf1d` | Blocker |
| H2 | **No CORS** in gateway (and none in Traefik config found). A separately-hosted UI cannot call the API from browsers. Same-origin serving (gateway or Traefik serves static UI) avoids it; cross-origin needs an allowlist layer. | §1.7 | Blocker if split-origin |
| H3 | **Open, unauthenticated, expensive endpoints.** `/search` fans out to VPN+Tor+indexer per query; there is no inbound rate limit, bot defence, or cost ceiling. Public exposure invites abuse/cost blowout (the outbound tracker only rotates IPs). | §1.7 | Blocker for open launch |
| H4 | **`/shopping` + `/commerce/extract` require the shared API key.** A browser app cannot hold it (view-source = leaked key). Public UI must use the open main-path `shopping` field on `/search`, or the gateway needs a public-safe shopping route (no key, exact-model gate + rate limit). | §1.2, §1.6 | Blocker for shopping tab |
| H5 | `/health` is static `"OK"` — uptime checks pass while indexer/intent-engine/SearXNG are down. No dependency-aware readiness, no `/ready`. | main.rs:14572 | High |
| H6 | No OpenAPI spec; docs are a 2,522-line hand-maintained reference with demonstrated drift (leaderboard auth in README vs router; README example shows `null` optionals the serializer omits). Frontend work will chase ghosts. | §1.1–1.3 | High |
| H7 | Inconsistent error shapes across endpoints (sentence-as-`error` on verticals/fast vs coded envelope on `/search`). Client must special-case. | §1.5 | Medium |
| H8 | Host-side :4000 refused during study while container-internal health passed — port/publishing path (gluetun namespace + Traefik/cloudflared) needs a verified public smoke test before announcing. | §1.7 | Medium (verify) |
| H9 | No shareable-URL/SEO shell requirements defined (query-param state, `<title>` per query, robots/noindex policy for `/search`, sitemap for static pages). Search pages must not be indexed as duplicate shells. | §3.2 | Medium |

### 4.2 Affiliate links & joining networks

- **Engine is ready; enrolment and wiring are not.** Five networks are configurable (Sovrn, Skimlinks, eBay EPN, Amazon Associates, Rakuten); adding a network is a data edit. But: no affiliate env names in `.env.example`, none passed in prod compose, Rakuten vars misspelled `RAKTUEN_*` (§1.6). Fix all three before applying anywhere.
- **Amazon.in** enrolment evaluates the identified site and can reject unsuitable ones; the operating agreement requires clearly stating "As an Amazon Associate I earn from qualifying purchases" and compliance with Indian law[14]. The existing `append_params` Amazon row fits — **subject to checking the Participation Requirements** (content/ratings rules) before displaying ratings scraped from pages; ratings in `commerce.data` come from merchant structured data, which is exactly the grey area to verify.
- **Flipkart** (not yet in `affiliate.json`) offers banners/widgets/APIs and category commissions "up to 12%"[16], but its FAQ states a **30-minute click session** eligibility window and EFT payout threshold ₹5,000, with fees withheld for 30-day returns[17]. Short sessions punish slow pages: a product click that lands after a 5 s search + enrichment is still fine, but any interstitial/redirect hop eats the window. Budget for this in funnel design; the December ₹40k goal needs volume × conversion math against these windows, not just network count.
- **Disclosure is mandatory copy, not a tooltip.** FTC guidance: disclose the affiliate relationship "clearly and conspicuously… The closer the disclosure is to your recommendation, the better", e.g. "Paid link" adjacent to the link[13]. The API already emits `affiliate.disclosed:true` and `network` — the UI must render a human sentence ("We may earn a commission…") adjacent to every affiliate-bearing card, plus network-specific statements (Amazon.in's exact line[14]). The current exact-model-only gate is a *strength* here: most cards carry no affiliate link at all.
- **Revenue tension to decide explicitly:** exact-model-only means broad high-intent queries ("best phones under ₹20,000") monetise at ₹0. That honesty is the brand — but with a ₹40k December target, either exact-model volume must be proven sufficient, or a *disclosed, ranking-neutral* category path (e.g. Sovrn/Skimlinks on fact-bearing cards) needs a deliberate policy decision. Do not silently loosen the gate.

### 4.3 Shopping / product API

- **Works:** per-result honest facts + provenance, snippet fallback labelled `snippet_extracted`, main-path `/search` strip (≤8 cards from top-24 enriched), `/shopping` parity, offer comparisons by GTIN/SKU with mixed-time flags, `image/name/rating/price_valid_until` available when structured data exists (fields Google's product experiences expect[15]).
- **Currency bug:** offer comparisons sort mixed-currency prices numerically (§1.6). With INR+USD offers common, "cheapest" ordering is currently meaningless across currencies. Fix server-side (split by currency or normalise with an explicit rate + label) before showing comparisons.
- **No product imagery on web results** (only inside commerce blocks) — category/broad queries will show text-only cards. Acceptable for exact-model strip; a problem for any future category shopping tab. Needs either an `image` on MergedResult (from upstream `thumbnail`/OG) or explicit text-card design.
- **Latency:** enrichment fetches merchant pages (bot-checked Amazon/Walmart/Flipkart in docs). The 22 s shared budget inside a 30 s timeout means shopping cards arrive long after web results. UI must render web results first and slot the strip in when ready (or skeleton it) — never block the SERP on commerce.
- **Freshness:** `observed_at` is per-request fetch time or absent; there is no price-history/caching store. Comparison tables must show observation times and the mixed-time warning (spec already requires this). A later phase could cache facts with TTLs — but then provenance must distinguish cached vs fresh.
- **Filters:** price operators exist in `q`, but there are no structured price/currency/condition/merchant filter params for a shopping tab UI (min/max price inputs, "in stock only", merchant checkboxes need them, or operator injection).

### 4.4 Search UX gaps vs §3 expectations

1. **No answer layer endpoint.** Ingredients exist (`intent`, `confidence`, `distribution`, top results, spell, geo, `deep_result` for downloads) but no `/answer` or instant-answer object (entity panel, calculator, weather, sports). Building "AI summary" on the client from raw results is possible but uncited summaries would violate the trust positioning; DuckDuckGo's 1–2-source rule[5] and Bing's reference lists[3] set the bar.
2. **No suggestions endpoint** for the search box (APG combobox[12] needs data). `/spellcheck` corrects whole queries; `/search/fast` over a small local index won't autocomplete the web. Options: OPENSEARCH/suggest from upstream engines, or ship box-without-suggestions v1 and add later.
3. **Filters are syntax, not controls** (§3.2). UI can inject operators, but applied-filter attribution ("site: not honoured — fail-open") needs `applied/ignored_constraints`, which `/search` returns — the UI must surface them or users will distrust filters silently doing nothing (date filters are fail-open on dateless results by design).
4. **Verticals are separate calls with inconsistent shapes** (thumbnail vs thumbnail_url; sentence-errors). Inline carousels (top images/videos in web SERP) would need 2 extra calls per search — latency budget says: fetch lazily on tab switch, not upfront.
5. **Cold latency 3.8–4.9 s vs INP ≤200 ms expectation[11]** — mitigated only by progressive rendering (fast lane first), instant skeleton, and keeping input responsive. Cached repeats (~15 ms) will feel instant for popular queries; long-tail will not.
6. **No localisation surface:** `lang:` operator + geo exist, but no `hl`/region param, no UI language switching. For an Indian launch, en-IN + Hinglish spell behaviour matters more than breadth.

---

## 5. Prioritised recommendations

### P0 — before any public URL is shared
1. **Ship a minimal same-origin frontend** (static UI served by Traefik/gateway — dodges CORS H2): search box (APG combobox pattern[12], keyboard-complete), Web/Images/Video/News tabs, parallel `/search/fast` → `/search` progressive rendering, query in URL (`?q=&tab=&offset=` + `snapshot_id`), spell-correction notice, results-count + pagination via snapshot, empty/error states with retry. Self-host all assets; zero analytics/trackers/fonts-from-CDN (privacy promise[6][19] is the brand).
2. **Abuse/cost guardrails on open endpoints:** inbound per-IP rate limit + cache-first serving at the edge (Traefik/cloudflare rules), stricter timeouts for anonymous traffic, and a public-safe shopping path (either rely on `/search`'s built-in `shopping` field only — recommended for v1 — or add an unauthenticated, rate-limited `/shopping` variant; **never** embed `INTENTFORGE_API_KEYS` in browser code).
3. **Fix the affiliate wiring defects:** correct `RAKTUEN_*` → `RAKUTEN_*` in `affiliate.json`; document all five networks' env vars in `.env.example`; pass them through prod compose; add a startup log line (names only) of enabled networks.
4. **Fix offer-comparison currency handling** server-side (group by currency; never sort ₹ against $) before rendering any comparison table.
5. **Dependency-aware health:** add `/health/ready` checking indexer + intent-engine + ≥1 SearXNG, keep `/health` as liveness. Smoke-test the public path end-to-end (the :4000 host refusal in §1.7 must be explained).

### P1 — first public weeks (trust & revenue)
6. **Provenance-first result cards:** source badges (`bing`/`brave`/`local`, `via VPN`/`via Tor` where known), `published_date` when present, `is_local` marker; an "intelligence strip" showing intent, applied/ignored constraints, spell correction, and `recall_gap_terms` honest messaging — this transparency panel is the differentiator no competitor offers (§3.3).
7. **Cited answer block, user-controlled:** extractive summary over top results with 1–2 linked sources (DuckDuckGo Search Assist pattern[5]), frequency setting often/sometimes/on-demand/never, and a Web-only view toggle (Google pattern[1]). No uncited generative claims; label any snippet-derived numbers. (Phase 2: entity/instant-answer objects from `/intent`+`/geolocate`+`deep_result`.)
8. **Shopping strip done right:** render `/search`'s `shopping` block as distinct product cards (image, name, price+currency, availability, merchant, rating when present[15]) with **visible** provenance ("Price seen on merchant page · 2 h ago" / "Price from search snippet — unverified" / "Observation time unknown"), mixed-time warnings on comparisons, and adjacent disclosure copy[13][14] on every affiliate card. Never block web results on enrichment.
9. **Join networks in revenue order:** Amazon.in (site identification + exact disclosure line[14]) and Flipkart (widget/API tools[16], mindful of 30-min sessions + ₹5,000 EFT threshold[17]) for India intent; enable already-configured Sovrn/Skimlinks/eBay rows as keys arrive. Add Flipkart as a data row once approved. Track: exact-model query share — if <10% of commercial queries, revisit the category-monetisation policy decision (§4.2) explicitly rather than by drift.
10. **Filters as controls:** any-time/site/filetype/language/price chips that inject operators into `q`, with applied/ignored feedback from the response; "Web only" (no answer/shopping) toggle.

### P2 — depth & polish
11. **Autocomplete:** add a `/suggest` endpoint (upstream suggestions and/or local-index titles) and wire the APG combobox fully (aria-activedescendant, blur/escape semantics[12]); add Indian-English/Hinglish spell data.
12. **Inline verticals:** lazy-fetch image/video strips into the web SERP on capable queries; unify vertical response fields (pick `thumbnail_url` everywhere) and error envelope (coded `error` + `message`) server-side.
13. **OpenAPI spec** generated/aligned from the Axum router; fix README drift (leaderboard auth, null-vs-omitted). Add structured filter params (`after`, `before`, `site`, `price_min/max`, `lang`, `currency`) so UIs stop injecting operators.
14. **Performance budget:** target INP ≤200 ms[11] (measure with web-vitals, no third-party analytics — self-hosted/beacon-to-logs only); first paint is skeleton → fast-lane results, never a spinner over an empty page; preconnect same-origin; cache static assets immutable. Consider streaming partial `/search` (fast lane already covers perceived speed).
15. **Accessibility pass:** WCAG 2.2 AA checklist[20] — keyboard-only SERP tour, visible focus, 44px targets, reduced-motion, screen-reader announcements for result-count changes and spell corrections, contrast for badges (source badges must not be colour-alone).
16. **Kagi-style control (no account):** localStorage domain up/down/block + lens presets ("Shopping IN", "Docs only", "News last 7 days") applied client-side as operator injection + post-filter — differentiator[8] without the account Kagi requires[7].

### Explicit non-goals for v1
No generative chat (Duck.ai/Ask Brave territory[5][6] is a later, separately-cited feature); no accounts for search (goals/supabase stays opt-in); no broad-query affiliate loosening without a written policy decision; no third-party fonts/analytics/CDN anything.

---

## Method & limits

Codebase claims were read from `services/gateway/src/{main,auth,goals,affiliate}.rs`, `services/gateway/data/commerce/*`, both compose files, `.env.example`, `API_REFERENCE.md`, `README.md`, and `UI_PROMPT_GOOGLE_STITCH.md` in repo `intentforge` @ `c74c480`. No code was changed. One live check was made (container health OK; host :4000 refused — §1.7), so live behaviour claims rely on the repo's own transcribed evidence (dated 2026-08/09 in the reference). Web claims rest only on the extracted/cited pages in Sources; competitor feature pages change frequently (Bing's AI page already describes renamed AI Overview/AI Mode[3]) — re-verify before quoting numbers publicly. Affiliate commission/session figures are the networks' own published terms at research time[16][17] and will vary by category and negotiation.

## Sources

[1] https://support.google.com/websearch/answer/14901683 — Google Search Help — AI Overviews
[2] https://support.google.com/knowledgepanel/answer/9163198 — Google Knowledge Panel Help — About knowledge panels
[3] https://explore.microsoft.com/en-us/bing/ai?ep=2499&es=413&cs=3897078889&form=MA13XW — Microsoft Bing — Search with AI (AI Overview and AI Mode)
[4] https://start.duckduckgo.com/duckduckgo-help-pages/results/what-search-features-does-duckduckgo-search-have — DuckDuckGo Help — What search features does DuckDuckGo Search have?
[5] https://start.duckduckgo.com/duckduckgo-help-pages/results/ai-assisted-answers — DuckDuckGo Help — About DuckDuckGo Search Assist
[6] https://brave.com/search — Brave — What is Brave Search?
[7] https://kagi.com/pricing — Kagi — Pricing and Plans
[8] https://help.kagi.com/kagi/faq/faq.html — Kagi Docs — FAQ
[9] https://www.ecosia.org/privacy — Ecosia — Privacy
[10] https://www.nngroup.com/articles/how-people-read-online — Nielsen Norman Group — How People Read Online
[11] https://web.dev/articles/inp — web.dev — Interaction to Next Paint (INP)
[12] https://www.w3.org/WAI/ARIA/apg/patterns/combobox — W3C APG — Combobox Pattern
[13] https://consumer.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking — FTC — Endorsement Guides: What People Are Asking
[14] https://affiliate-program.amazon.in/help/operating/agreement — Amazon.in Associates — Operating Agreement
[15] https://developers.google.com/search/docs/appearance/structured-data/product — Google Search Central — Product structured data
[16] https://affiliate.flipkart.com — Flipkart Affiliate Program
[17] https://affiliate.flipkart.com/faqs — Flipkart Affiliate — FAQs
[18] https://start.duckduckgo.com/bangs — DuckDuckGo — !Bangs
[19] https://safe.startpage.com/privacy-please/privacy-advocate-articles/search-engine-comparison-startpage-vs-ecosia — Startpage Blog — Search Engine Comparison: Startpage vs Ecosia
[20] https://www.w3.org/TR/WCAG22 — W3C — WCAG 2.2
