# Round 5 — REJECT

Reported f3a94974; localhost:4001, serial GET limit 10. Excluded a preliminary run ending 12:43:40Z before reported cutoff. Scored replay began 12:57:27Z after 300 s expiry. `python scripts/quality_probe.py` then `--fresh --suffixes 'india prices' 'in india today' 'india shopping offers'`. All 50 HTTP 200, no retries. No X-Cache: exact shopping first seven potential warm repeats, distinct fresh variants cold proxies only. UTC 2027-01-02; bold ≥4 s through body receipt. Cards = shopping.results.

|Issue|Gate|Evidence vs [round 4](PROBE_POSTDEPLOY2_20270102.md)|
|---|---|---|
|1 Fast empty|PASS|14/14 pages returned ten. Ajio Access Denied titles 8 → 0 exact and 5 → 0 fresh.|
|2 Cards|FAIL|5/11 exact unchanged; boat under 2000 two products ₹999/1299, Myntra one ₹1049. Nike 3 → 0 and buy boat earbuds 1 → 0. Fresh 5/11 blocks.|
|3 Fast comparisons|PASS|All six pages returned ten. Nike/boat/phone Reddit.com 2/2/0 exact and 1/1/0 fresh. Comparison titles present, including phone coverage from Android Authority and CNET.|
|4 Geography|FAIL|Top-level market IN 50/50. No T-Mobile or Best Buy on tested iPhone pages; exact running shoes still DSW ×1 and Champs Sports ×2 on both fast and regular.|
|5 Search phone|FAIL|0/10 Reddit/XDA both, no timeout. Reviews do not satisfy community criterion.|
|6 Latency|FAIL|Exact misses 2 → 4/25, fresh 3 → 7/25. Fast 0/14, regular 5/14, shopping 6/22. Internal deadline behavior not independently observable.|
|7 Wireless sellers|FAIL|Noise-only symptom gone, but only Flipkart: exact RUGNIIX ₹486, fresh also TECHIO ₹286. Neither had cards last round.|

Fresh shopping zero pages rose 2 → 3: buy boat earbuds, Nike vs Ultraboost and boat vs Noise (previously 8, 10 and 10 results). Prior empty iPhone and boat under 2000 recovered to ten each. No exact zero pages.

## Exact

|Route|Query|Start UTC|End UTC|Seconds|Organic|Cards|
|---|---|---|---|---:|---:|---:|
|search/fast|ajio jeans|12:57:27.500469|12:57:29.650187|2.14648|10|0|
|search/fast|buy boat earbuds under 2000|12:57:29.651152|12:57:30.124343|0.47153|10|0|
|search/fast|nike vs ultraboost|12:57:30.124988|12:57:30.599533|0.47179|10|0|
|search/fast|boat vs noise|12:57:30.600056|12:57:30.930953|0.32893|10|0|
|search/fast|iphone 15|12:57:30.931591|12:57:31.285974|0.35304|10|0|
|search/fast|running shoes|12:57:31.286648|12:57:31.526595|0.23795|10|0|
|search/fast|iphone 15 vs pixel 9|12:57:31.527249|12:57:31.832745|0.30418|10|0|
|search|ajio jeans|12:57:31.833345|12:57:34.822180|2.98785|10|0|
|search|buy boat earbuds under 2000|12:57:34.822754|12:57:37.842151|3.01787|10|0|
|search|nike vs ultraboost|12:57:37.842768|12:57:40.822324|2.97774|10|0|
|search|boat vs noise|12:57:40.822906|12:57:45.534547|**4.70996**|10|0|
|search|iphone 15|12:57:45.534988|12:57:50.800899|**5.25993**|7|2|
|search|running shoes|12:57:50.801702|12:57:53.804359|3.0016|10|0|
|search|iphone 15 vs pixel 9|12:57:53.804868|12:57:56.807413|3.00154|10|0|
|shopping|ajio jeans|12:57:56.807943|12:57:59.813392|3.00448|10|1|
|shopping|buy boat earbuds under 2000|12:57:59.814046|12:58:03.712914|3.89691|9|0|
|shopping|nike vs ultraboost|12:58:03.713572|12:58:08.443577|**4.7287**|10|0|
|shopping|boat vs noise|12:58:08.444056|12:58:08.478009|0.03235|10|0|
|shopping|iphone 15|12:58:08.478639|12:58:08.522450|0.04233|7|2|
|shopping|running shoes|12:58:08.523394|12:58:11.527180|3.00229|10|0|
|shopping|iphone 15 vs pixel 9|12:58:11.528204|12:58:15.389369|3.85968|10|0|
|shopping|boat under 2000|12:58:15.390055|12:58:18.837431|3.4454|10|2|
|shopping|myntra kurta|12:58:18.838422|12:58:22.480854|3.64029|10|1|
|shopping|nike running shoes|12:58:22.481557|12:58:26.840612|**4.35643**|10|0|
|shopping|wireless earbuds|12:58:26.841770|12:58:30.028189|3.18307|10|1|

## Fresh

|Route|Query|Start UTC|End UTC|Seconds|Organic|Cards|
|---|---|---|---|---:|---:|---:|
|search/fast|ajio jeans india prices|12:58:31.809158|12:58:32.403710|0.59196|10|0|
|search/fast|buy boat earbuds under 2000 india prices|12:58:32.404326|12:58:32.560778|0.1544|10|0|
|search/fast|nike vs ultraboost india prices|12:58:32.561451|12:58:32.988325|0.42553|10|0|
|search/fast|boat vs noise india prices|12:58:32.988977|12:58:33.213862|0.22354|10|0|
|search/fast|iphone 15 india prices|12:58:33.214426|12:58:33.449903|0.23407|10|0|
|search/fast|running shoes india prices|12:58:33.450440|12:58:33.688622|0.23687|10|0|
|search/fast|iphone 15 vs pixel 9 india prices|12:58:33.689294|12:58:33.988756|0.29821|10|0|
|search|ajio jeans in india today|12:58:33.989496|12:58:38.292034|**4.30087**|10|1|
|search|buy boat earbuds under 2000 in india today|12:58:38.292745|12:58:41.987536|3.69351|6|0|
|search|nike vs ultraboost in india today|12:58:41.988220|12:58:45.044525|3.05275|10|0|
|search|boat vs noise in india today|12:58:45.045202|12:58:48.164654|3.11798|10|0|
|search|iphone 15 in india today|12:58:48.165187|12:58:53.528759|**5.36165**|8|2|
|search|running shoes in india today|12:58:53.529688|12:58:58.201316|**4.67002**|10|1|
|search|iphone 15 vs pixel 9 in india today|12:58:58.201873|12:59:01.713002|3.51015|10|0|
|shopping|ajio jeans india shopping offers|12:59:01.713515|12:59:05.870772|**4.15556**|10|1|
|shopping|buy boat earbuds under 2000 india shopping offers|12:59:05.871757|12:59:09.449565|3.57756|0|0|
|shopping|nike vs ultraboost india shopping offers|12:59:09.450179|12:59:13.021616|3.57104|0|0|
|shopping|boat vs noise india shopping offers|12:59:13.022163|12:59:16.602069|3.57957|0|0|
|shopping|iphone 15 india shopping offers|12:59:16.602477|12:59:21.157662|**4.55314**|10|6|
|shopping|running shoes india shopping offers|12:59:21.159075|12:59:25.962681|**4.80219**|10|1|
|shopping|iphone 15 vs pixel 9 india shopping offers|12:59:25.963477|12:59:29.332815|3.36838|10|0|
|shopping|boat under 2000 india shopping offers|12:59:29.333316|12:59:32.756505|3.42147|10|3|
|shopping|myntra kurta india shopping offers|12:59:32.757495|12:59:35.920869|3.16133|10|0|
|shopping|nike running shoes india shopping offers|12:59:35.921428|12:59:40.774568|**4.85172**|10|0|
|shopping|wireless earbuds india shopping offers|12:59:40.775078|12:59:43.849275|3.07223|10|2|
