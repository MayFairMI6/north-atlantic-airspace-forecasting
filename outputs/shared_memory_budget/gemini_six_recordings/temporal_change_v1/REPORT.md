# Four-frame temporal coverage follow-up

The selector splits the observed historical span into four equal time quarters. It retains the largest adjacent ResNet18 feature change in each quarter. Earliest time breaks ties. Each run uses the same two current frames, 24 questions, structured citation interface and Gemini 3.8 Flash settings. Baseline answers and references are frozen. This follow-up was designed after inspecting the prior six-recording diagnostic.

| Selector | Mean historical time span | Correct answers / 18 | Correct with complete citations / 18 | Grounded two-frame answers / 5 | Correct control abstentions / 6 |
|---|---:|---:|---:|---:|---:|
| Recent | 3.00 s | 2 | 1 | 0 | 6 |
| Global feature change | 13.50 s | 4 | 2 | 0 | 6 |
| One change per time quarter | 17.67 s | 3 | 2 | 0 | 6 |

The new rule covered all four quarters in every recording and kept a wider span on average. It retained both required times for zero of five two-frame questions. In the Haneda pitch question, for example, it kept 20 seconds and 25 seconds, while the reference requires 20 and 27 seconds. The JFK size comparison had correct answer text with incomplete cited support. The same case lacked complete support under global change selection.

The two fully grounded answers were the Haneda runway-height and Frankfurt apron-tail questions. One answer used the 20-second image to answer a question about 19 seconds and incorrectly denied the pole overlap. All 24 responses passed the structured format check. Format validity and exact-time support are scored separately. The two-frame evidence remained sparse despite wider temporal coverage.

Each condition retains four historical and two current images. Exact token counts matched the prior recent-history request in 16 of 24 pairs. The remaining input counts differed by at most two tokens because frame labels and timestamps changed. All six recording groups and labels are unchanged. The results remain an assistant-reviewed development diagnostic.

Free token counts verified an upper bound of $0.30692325 before generation. The previous cumulative usage was $1.00253550. This run added $0.19744575 to conservative gross usage, for $1.19998125 total and $3.80001875 left under the $5 cap. The allowance is scoped to these 24 request identities. The calculation uses no credit discount.

[Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash)

The frozen protocol, request plan, raw answers, cost records, coverage audit and case scores are in this folder.
