# January 2 gateway verification — reject

Reported build 535b7983; localhost:4001, sequential GET limit 10. [Baseline](PROBE_BASELINE_20270102.md). Excluded both earlier runs begun during swap (no request timestamps then). Accepted UTC intervals:

- `python scripts/quality_probe.py`: 2027-01-02T08:42:14.586166Z to 2027-01-02T08:42:28.519519Z.
- Same with `--fresh --suffixes 'india prices' 'in india today' 'india shopping offers'`: 2027-01-02T08:42:33.052181Z to 2027-01-02T08:43:54.252486Z.

All 50 HTTP 200, no retries. Exact repeats within 300 s are warm candidates, including potentially stale responses. Distinct suffixes per route are cold proxies, not identical relevance tests. No X-Cache on any response; actual cache state and image identity unverified.

|Issue|Gate|Baseline → exact post-swap|
|---|---|---|
|1 Fast buying|FAIL|Zero not reproduced. Ajio 10 → 10 but six titles “Access Denied”; boat earbuds 10 → 2 (Python docs and MDN). Regular search 10 and 8. Fresh fast 10 and 8.|
|2 Cards|FAIL|6/11 → 1/11 nonempty shopping.results (only Ajio, one card). Nike running shoes 0 → 0, Myntra 2 → 0, boat under 2000 6 → 0, buy boat earbuds present → absent. Myntra also zero organic.|
|3 Fast comparisons|FAIL|Nike/boat/phone 10 each → 5/1/1. Reddit 0/2/0 → 2/0/0. Nike had three other comparison titles; both singletons only The Verge Tech page.|
|4 Geography|FAIL|Fast iPhone and shoes no obvious US shops but unrelated results (Rust docs, arXiv, Angular). Regular iPhone still T-Mobile, Best Buy, Walmart and Amazon.com; shoes Amazon.com, REI and Zappos.|
|5 Search phone|FAIL|18.007 s timeout then 0/10 community → 5.385 s without timeout but only Vijay Sales, 0/1 Reddit/XDA.|
|6 Latency|FAIL|Exact misses 12/25 → 2/25; fresh misses 13/25 (fast 0/7, search 6/7, shopping 7/11). No controlled speedup claim.|
|7 Wireless|FAIL|Two Noise cards → no cards. Seller diversity unverified. Fresh variant also zero organic.|

Fresh checks: 7/10 Ajio fast titles were Access Denied. Fast Nike/boat/phone Reddit counts 2/2/0; regular phone 0/10 Reddit/XDA. Fast iPhone included T-Mobile, Best Buy, Amazon.com and Walmart; shoes included Amazon.com, REI and Zappos. Fresh shopping had cards only for iPhone and boat under 2000, the latter a coupon headline.

## Seconds / organic count (bold ≥4 s)

|Query|Exact fast|Exact search|Exact shopping|Fresh fast|Fresh search|Fresh shopping|
|---|---|---|---|---|---|---|
|ajio jeans|.457/10|.107/10|.034/10|.477/10|3.905/2|3.047/0|
|buy boat earbuds under 2000|.043/2|.049/8|.053/8|.204/8|**7.007/2**|3.087/0|
|nike vs ultraboost|.020/5|**4.224/5**|.037/5|.110/5|**4.158/3**|**4.001/3**|
|boat vs noise|.035/1|.021/6|.051/6|.112/9|**4.204/2**|**4.962/5**|
|iphone 15|.076/5|.051/5|.117/5|.234/10|**4.994/8**|**4.151/7**|
|running shoes|.034/3|.028/10|.059/10|.219/6|**5.196/9**|**4.849/10**|
|iphone 15 vs pixel 9|.028/1|**5.385/1**|.061/1|.160/4|**5.103/10**|3.722/5|
|boat under 2000|—|—|.076/1|—|—|**5.385/9**|
|myntra kurta|—|—|2.766/0|—|—|**4.209/6**|
|nike running shoes|—|—|.052/8|—|—|**4.691/10**|
|wireless earbuds|—|—|.025/3|—|—|2.963/0|
