# Round 4 — reject

Reported build 615df8aa, localhost:4001. Serial GET limit 10 via `python scripts/quality_probe.py`, then `--fresh --suffixes 'india prices' 'in india today' 'india shopping offers'`. All 50 HTTP 200, no retries. Prior replay ended 08:43:54Z, well outside 300 s. No X-Cache anywhere: exact shopping first seven are warm candidates following search; fresh route-specific strings are cold proxies. Other clients and actual cache state unknown. Start/end bound probe processing; seconds measure through body receipt.

|Issue|Gate|Evidence vs [baseline](PROBE_BASELINE_20270102.md) and [round 3](PROBE_POSTDEPLOY_20270102.md)|
|---|---|---|
|1 Fast empty|PASS for nonempty only|Ajio/boat 10/5 vs baseline 10/10; fresh 10/10. Boat now includes relevant stores. Ajio quality fails: Access Denied titles 6 → 8 exact vs round 3; fresh 7 → 5.|
|2 Cards|FAIL|Exact 5/11 vs baseline 6 and round 3 one. Nike now three including Nike CA; Myntra none; both boat queries show only a coupon headline priced 500. Fresh iPhone and boat under 2000 zero organic.|
|3 Fast reviews|PASS for reported Nike/boat symptom|Nike 9 results including comparison articles and two Reddit; boat 4 including one Reddit. Phone 10 comparison results but no Reddit. Fresh Reddit counts also 2/1/0 vs baseline exact 0/2/0.|
|4 Geography|FAIL|Exact fast iPhone Best Buy; fresh adds T-Mobile. Exact fast shoes Nike.com ×3 and Amazon.com. Regular iPhone T-Mobile, Walmart, Best Buy; shoes REI, Amazon.com and Zappos.|
|5 Search phone community|FAIL|0/7 exact and 0/10 fresh Reddit/XDA, no timeout vs baseline timeout and 0/10 retry.|
|6 Latency|FAIL|Exact 2/25 misses vs baseline 12 and round 3 two. Fresh 3/25 vs round 3 thirteen. Search iPhone and shoes failed in both suites; fresh shopping wireless also failed.|
|7 Wireless sellers|FAIL|Two Noise cards at baseline → none in either round 4 run despite 7/10 organic results respectively. No seller diversity to verify.|

**Market:** No exact response identified the localhost default via top-level geography or market headers. Eight fresh responses explicitly reported geo_location.country_code IN, including regular iPhone/shoes and shopping wireless. These contain India in the query, so they establish India for those rows only, not the unqualified default. Exact Nike shopping cards all used USD (180, 450, 75); exact wireless mixed Amazon.com, Best Buy, Amazon.in and boAt.

## Exact

UTC on 2027-01-02. Bold misses the strict target. Cards = shopping.results.

|Route|Query|Start UTC|End UTC|Seconds|Organic|Cards|
|---|---|---|---|---:|---:|---:|
|search/fast|ajio jeans|10:02:25.329322|10:02:25.674123|0.34124|10|0|
|search/fast|buy boat earbuds under 2000|10:02:25.675473|10:02:25.714698|0.0382|5|0|
|search/fast|nike vs ultraboost|10:02:25.715136|10:02:25.744501|0.0281|9|0|
|search/fast|boat vs noise|10:02:25.745089|10:02:28.642235|2.89647|4|0|
|search/fast|iphone 15|10:02:28.642579|10:02:28.966227|0.32122|10|0|
|search/fast|running shoes|10:02:28.966973|10:02:29.185707|0.21757|10|0|
|search/fast|iphone 15 vs pixel 9|10:02:29.186272|10:02:29.280100|0.09292|10|0|
|search|ajio jeans|10:02:29.280495|10:02:32.269153|2.98759|10|0|
|search|buy boat earbuds under 2000|10:02:32.269648|10:02:35.637385|3.36688|5|0|
|search|nike vs ultraboost|10:02:35.638192|10:02:35.668188|0.02897|7|0|
|search|boat vs noise|10:02:35.669095|10:02:39.393130|3.72281|10|0|
|search|iphone 15|10:02:39.393678|10:02:43.843782|**4.44766**|10|2|
|search|running shoes|10:02:43.844785|10:02:48.234176|**4.38725**|10|2|
|search|iphone 15 vs pixel 9|10:02:48.234995|10:02:48.271624|0.03559|7|0|
|shopping|ajio jeans|10:02:48.271956|10:02:51.550851|3.27752|10|0|
|shopping|buy boat earbuds under 2000|10:02:51.551312|10:02:54.549162|2.99703|5|1|
|shopping|nike vs ultraboost|10:02:54.549941|10:02:54.580099|0.02908|7|0|
|shopping|boat vs noise|10:02:54.580799|10:02:54.613918|0.03065|10|0|
|shopping|iphone 15|10:02:54.614466|10:02:54.655039|0.03788|10|2|
|shopping|running shoes|10:02:54.656200|10:02:54.696706|0.03715|10|2|
|shopping|iphone 15 vs pixel 9|10:02:54.697849|10:02:54.736019|0.03713|7|0|
|shopping|boat under 2000|10:02:54.736595|10:02:57.920639|3.18258|10|1|
|shopping|myntra kurta|10:02:57.921587|10:02:57.946528|0.02376|6|0|
|shopping|nike running shoes|10:02:57.947002|10:02:57.970473|0.02202|10|3|
|shopping|wireless earbuds|10:02:57.971480|10:02:57.997290|0.02403|7|0|

## Fresh

UTC on 2027-01-02. Bold misses the strict target. Cards = shopping.results.

|Route|Query|Start UTC|End UTC|Seconds|Organic|Cards|
|---|---|---|---|---:|---:|---:|
|search/fast|ajio jeans india prices|10:02:59.442689|10:02:59.860342|0.4158|10|0|
|search/fast|buy boat earbuds under 2000 india prices|10:02:59.860858|10:02:59.977181|0.11472|10|0|
|search/fast|nike vs ultraboost india prices|10:02:59.977858|10:03:00.170220|0.19121|10|0|
|search/fast|boat vs noise india prices|10:03:00.170674|10:03:00.343884|0.17201|10|0|
|search/fast|iphone 15 india prices|10:03:00.344579|10:03:00.447011|0.10081|10|0|
|search/fast|running shoes india prices|10:03:00.447401|10:03:00.582477|0.13155|10|0|
|search/fast|iphone 15 vs pixel 9 india prices|10:03:00.582966|10:03:00.784481|0.20025|10|0|
|search|ajio jeans in india today|10:03:00.785080|10:03:03.860456|3.07493|2|0|
|search|buy boat earbuds under 2000 in india today|10:03:03.860869|10:03:06.898614|3.03675|6|0|
|search|nike vs ultraboost in india today|10:03:06.899132|10:03:10.145432|3.23957|10|0|
|search|boat vs noise in india today|10:03:10.146182|10:03:13.202184|3.05433|10|0|
|search|iphone 15 in india today|10:03:13.203096|10:03:17.677873|**4.47172**|10|2|
|search|running shoes in india today|10:03:17.678693|10:03:21.919088|**4.2386**|9|1|
|search|iphone 15 vs pixel 9 in india today|10:03:21.920326|10:03:25.678684|3.75697|10|0|
|shopping|ajio jeans india shopping offers|10:03:25.679319|10:03:28.761020|3.08085|6|0|
|shopping|buy boat earbuds under 2000 india shopping offers|10:03:28.761526|10:03:32.010438|3.2479|8|1|
|shopping|nike vs ultraboost india shopping offers|10:03:32.010887|10:03:35.562269|3.54978|10|0|
|shopping|boat vs noise india shopping offers|10:03:35.562917|10:03:38.637482|3.07076|10|0|
|shopping|iphone 15 india shopping offers|10:03:38.638048|10:03:42.204017|3.56573|0|0|
|shopping|running shoes india shopping offers|10:03:42.204375|10:03:45.998337|3.79189|10|1|
|shopping|iphone 15 vs pixel 9 india shopping offers|10:03:45.999150|10:03:49.081259|3.08104|10|0|
|shopping|boat under 2000 india shopping offers|10:03:49.081857|10:03:52.644826|3.5628|0|0|
|shopping|myntra kurta india shopping offers|10:03:52.645270|10:03:55.698419|3.05168|8|0|
|shopping|nike running shoes india shopping offers|10:03:55.698943|10:03:59.664087|3.96361|10|1|
|shopping|wireless earbuds india shopping offers|10:03:59.664924|10:04:03.879159|**4.21244**|10|0|
