# Timestamp-guided retrieval under a four-frame history budget

Gemini 3.8 Flash answered the same 24 questions on the same six recordings. The selector extracts seconds from the question, retrieves the nearest observed frame within 0.51 s for each requested time, and fills unused historical slots by adjacent ResNet18 feature change. The two current frames stay fixed. Selection uses question text and the observed frame archive. Frozen reference answers and citation groups are used for scoring. Frankfurt ran first.

| History selection | Correct answers / 18 | Correct with all required citations / 18 | Grounded two-frame answers / 5 | Correct abstentions / 6 |
|---|---:|---:|---:|---:|
| Recent | 2 | 1 | 0 | 6 |
| Global feature change | 4 | 2 | 0 | 6 |
| One feature change per time quarter | 3 | 2 | 0 | 6 |
| Timestamp-guided | 18 | 18 | 5 | 6 |

The timestamp selector retrieved complete reference evidence for every answerable question. All 24 outputs passed the response-format check. At Frankfurt it grounded six answers and abstained on both controls. In the de-icing comparison it cited the frames at 14 s and 37 s and correctly identified the later boom position. The six-image input held constant across arms. Input token counts matched recent history in 20 of 24 pairs, with a maximum difference of one token.

This is an assistant-reviewed diagnostic on previously inspected clips. All answerable prompts specify the evidence times. The archive is available at question time, and the four historical frames are a limit on Gemini's input. The streaming retention question requires a separate experiment with irreversible eviction. Untimestamped queries also require separate evaluation. Forecast accuracy remains a separate outcome.

## Cost

The free preflight bounded the run at $0.30692925, for a cumulative upper bound of $1.50691050 before making any of the 24 generation calls. The conservative ledger added $0.17103675, bringing total usage to $1.37101800 and leaving $3.62898200 under the $5 cap. The budget uses gross cost before credit discounts. Full output allowance is reserved when usage omits thought tokens. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash)

## EU application

Frankfurt is the first EU case and Schiphol is a candidate for a second site. Additional taxi-out time is the proposed link to the Single European Sky environmental monitoring scheme. Visible stop/restart or queue progression can be labeled from video. The EU indicator requires actual off-block and takeoff times plus an appropriate reference duration. [EU airport scope](../../../../docs/EU_AIRPORT_SCOPE.md)

The protocol, request plan, coverage audit, raw responses, case scores and budget records are stored alongside this report.
