# Gateway baseline — January 2, 2027

`python scripts/quality_probe.py --base-url http://localhost:4001` — sequential GETs, limit 10, default locale, fast then search then shopping. Repeated queries across routes may benefit from caching. One sample per pair, not a percentile or deployment check. All completed requests returned HTTP 200. Cells show wall seconds / returned results; **bold** misses the strict <4 s target. 12/25 first attempts missed, including one timeout.

|Query|/search/fast|/search|/shopping|
|---|---:|---:|---:|
|ajio jeans|1.343 / 10|**7.236 / 10**|0.074 / 10|
|buy boat earbuds under 2000|1.617 / 10|**5.800 / 10**|0.040 / 10|
|nike vs ultraboost|2.215 / 10|**8.501 / 10**|**6.556 / 8**|
|boat vs noise|1.638 / 10|**8.042 / 10**|0.052 / 10|
|iphone 15|0.503 / 10|**7.868 / 10**|0.060 / 10|
|running shoes|0.836 / 10|**4.175 / 9**|0.049 / 9|
|iphone 15 vs pixel 9|0.606 / 10|**18.007 timeout**|**8.466 / 10**|
|boat under 2000|—|—|3.214 / 5|
|myntra kurta|—|—|**6.467 / 10**|
|nike running shoes|—|—|**4.365 / 8**|
|wireless earbuds|—|—|**7.756 / 8**|

|Issue|Gate|Observation|
|---|---|---|
|1 Fast empty|PASS|Neither reproduced: 10 each, matching search at limit 10.|
|2 Shopping blocks|FAIL|Nonempty shopping.results on 6/11 (Ajio, buy boat earbuds, iPhone, boat under 2000, Myntra, wireless). Nike running shoes absent. Missing blocks did not reproduce for boat or Myntra, but all six boat cards were unrelated (bass boat, wooden boat, music, three shirts); Myntra had two cards including an NDTV sale headline, not Manyavar.|
|3 Fast comparisons|FAIL|Nike's three-result symptom did not reproduce: seven comparison titles after three brand results. Reddit counts Nike/boat/phone: 0/2/0; only boat had Reddit. Article quality not verified.|
|4 Fast geography|FAIL|No T-Mobile on fast iPhone, but three links targeted touch.com.ua. Fast shoes had 6pm.com ×3, ardmoor.co.uk and nike.com ×1, not ×3. Regular search also had nike.com, not nike.in, and T-Mobile on iPhone.|
|5 Search community|FAIL|Only retry after timeout: 0.318 s, HTTP 200, 0/10 Reddit or XDA (Google, Apple, NanoReview, Mashable, Versus, Specpair, Digital Trends, GSMArena, CNET, Nomophone).|
|6 Latency|FAIL|7/7 search and 5/11 shopping missed; fast 0/7 missed.|
|7 Earbud variety|FAIL|2/2 shopping cards Noise (Combat ₹1,299, Trance ₹999); both comparison offers gonoise.com. No ₹1,399 card.|
