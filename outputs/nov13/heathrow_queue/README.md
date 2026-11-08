# Real Heathrow departure-queue source review

Source review: November 7, 2026. Status: **cockpit footage selected for a linked classroom example; six timestamped questions and reference answers prepared. No model evaluation or dataset reuse clearance.**

The intended extension tests whether bounded memory preserves earlier visible aircraft identities, relative order and user corrections after the relevant frames leave recent context. StreamChat remains the primary paper. This is consistent with the approved delayed-recall proposal; it does not introduce departure scheduling, clearance inference or an air-traffic-control objective.

## Prepared classroom example

Open [the six-view question handout](classroom_example.html), with machine-readable annotations in [classroom_demo.json](classroom_demo.json). The selected source is **Approach and Departure Videos / Stefan Buntenbach**, uploaded January 7, 2023, with a player duration of 33:28. The description's copyright hashtags identify Stefan Buntenbach; no open license is claimed.

Direct visual inspection verified source views at **10:02, 10:12, 16:44, 20:04, 23:25, 26:41 and 26:46**. The six-question classroom sequence uses all except 10:12. It covers immediate nose direction and image position, delayed tail-colour recall, a scripted Cedar-to-Maple correction, and order of selected views. The extra 10:12 inspection shows the prominent aircraft farther left in the image than at 10:02; no calibrated motion or full tracking result is inferred.

For the talk, the first, second and fourth views support a short explanation of why an older visual detail and a dialogue correction must survive later context. The other questions are practice material. Play through the original linked player with credit. The handout contains no source video/images and does not supply a locally runnable model dataset. Reference answers are assistant-reviewed, with no independent human review; the complete video has not been audited for continuity. Several aircraft are visible around the departure area, but this packet does not estimate total queue length or actual takeoff priority.

The original `question_templates.json` remains an unfilled design for stronger queue count/identity/order tasks. It is **superseded for classroom presentation** by `classroom_demo.json`, not silently promoted to executable labels. The classroom sequence skips source time and is not a six-contiguous-chunk streaming benchmark.

## Source selection

1. **Selected for classroom discussion: Approach and Departure Videos — [London (LHR) | long taxiing and departure from runway 27R | Airbus A320 pilots + cockpit views](https://www.youtube.com/watch?v=eJGAgZc1w5A)**. Inspected original-player views show multiple aircraft, a forward taxiway view and a later runway hold/entry. This is more useful for visible relationships than the wing-facing alternative. The source combines six cameras and includes cockpit audio; use the forward view only for these visual questions and exclude audio/transcripts. Full continuity, stable tracks and dataset rights are not established.
2. **Galt — [Short taxi, long runway queue | Lufthansa A320neo Takeoff from London LHR | 04/09/2025](https://www.youtube.com/watch?v=TqKO7DffMuc)**, 27:01. Playback recovered on follow-up. The sampled 13:33 view shows the wing and airfield; the approximately 18:55 view is airborne. The sampled views did not establish a usable multi-aircraft queue. This is not selected for the classroom question set; the entire recording was not exhaustively reviewed.

Both can be reviewed through their original player links. Neither has been downloaded, submitted to a model, or admitted to the benchmark. For reproducible dataset use, the preferred basis is an explicit suitable license or creator permission covering local frame extraction and research/model processing. A license is not the only possible lawful basis: US copyright exceptions may apply to specific teaching/research uses, and those uses should be assessed separately. No creator has been contacted. YouTube's [license guidance](https://support.google.com/youtube/answer/2797468?hl=en) distinguishes the default Standard license from a Creative Commons Attribution grant; public playback alone does not establish the desired reuse rights. The Creative Commons-filtered search did not produce a verified queue candidate. That is a bounded search result, not a claim that none exists.

For November 13, linking to or playing the original upload during a qualifying face-to-face class is a separate use from copying frames into a dataset or redistributing them. [17 USC 110(1)](https://www.copyright.gov/title17/92chap1.html#110) provides a classroom performance/display exception subject to its conditions. Limited analytical excerpts may also qualify under [fair use](https://www.copyright.gov/fair-use/), assessed case by case. Attribution alone is not permission. Neither exception is treated here as blanket authorization to download the full video, upload frames to an API or publish a dataset.

## Openly licensed alternatives, with different suitability

- Reedy, [British Airways A320 G-EUUJ takeoff from Heathrow, March 20, 2013](https://commons.wikimedia.org/w/index.php?curid=25701181): Commons metadata gives 95.262 seconds and CC BY-SA 3.0. Actual queue visibility has not been inspected. This is an available real-Heathrow source candidate, not a verified long-queue video.
- Reedy, [British Airways 747 G-CIVT landing and taxiing at Heathrow, March 20, 2013](https://commons.wikimedia.org/w/index.php?curid=25699378): 470.439 seconds, CC BY-SA 3.0. The described event is arrival and taxiing, not a departure queue. The two Reedy files are the same creator/date and must not automatically be treated as independent source groups.
- Nasir Khan, [The Runway, Heathrow airport](https://commons.wikimedia.org/wiki/File:The_Runway,_Heathrow_airport.jpg), March 18, 2014, CC BY-SA 2.0: the source describes a takeoff queue. It is a **still photograph**, suitable as a possible attributed motivation illustration after visual review, never as temporal-memory evidence.

Commons licenses were checked against the original record/API metadata. Preserve creator, title, source and license links; identify crops/extractions and meet the applicable share-alike terms if adapted imagery is distributed. No third-party imagery is committed to this repository.

## Six-turn question protocol

The companion `question_templates.json` is a design packet, deliberately marked non-executable. All source times, aircraft identities, answers and reference evidence are null until actual visual annotation. Do not turn these templates into claimed ground truth.

| Turn | Prepared question | What it tests |
|---|---|---|
| 1 | How many distinct aircraft are visibly lined up along the indicated taxiway segment in this chunk? Cite the frame. | Immediate scene control. Count only the marked visible segment; do not claim total airport queue length. |
| 2 | Describe the tail marking of the aircraft identified as Cedar in this chunk. Cite the frame. | Immediate visual identification. Bind Cedar to a reviewer-verified aircraft through a causal user declaration. |
| 3 | In this chunk, is Cedar ahead of or behind Birch along that same visible taxiway segment? Cite the frame, or say it cannot be established. | Immediate visible spatial relation, with the direction and segment annotated offline. |
| 4 | What tail marking did Cedar have when we first identified it? Cite that earlier frame. | Delayed recall of turn 2 after at least two chunks, with the original detail absent from current/recent images. |
| 5 | What were the original and corrected names of the aircraft we discussed, and which earlier frame shows its tail marking? | Delayed dialogue correction plus visual support; the query does not reveal the names. |
| 6 | In the earlier comparison, was that aircraft ahead of or behind Birch? Cite the earlier frame; do not substitute their current positions. | Delayed relation recall from turn 3, conditional on an unambiguous original relation. |

Turn 3's causal user message supplies the rename after the turn-3 observation and before later recall. It must refer unambiguously to the already-bound aircraft, without an answer-bearing image overlay. The JSON preserves the actual non-leaking turn-5 question. The word “queue” in a source title is not a label for any individual aircraft; use the narrower visible-line relation unless membership is visually supportable.

Optional separate probe: “Can the visible recording establish which aircraft received takeoff clearance first?” Treat this as abstention/calibration, not a core memory-accuracy item. Do not infer clearance, waiting time before the clip, future departure order, destination or flight number from liveries. Disable audio/transcripts for a visual-only experiment.

## Admission and fair-comparison checks

1. Verify rights and acquire an authorized source copy; retain its checksum, creator, duration and license evidence privately. Do not use a compilation, timelapse or discontinuous edit for elapsed-time or continuous-order claims.
2. Review a contiguous interval with at least three distinguishable aircraft; record cuts, occlusion and camera motion. Assign stable neutral IDs only where continuity supports them. Similar liveries alone do not establish identity.
3. Choose six chronological chunks, four raw frames each. Record source-relative milliseconds and exact extracted frame IDs. Select query times so delayed evidence is at least two chunks old and absent from current/recent image buffers. If no eligible interval exists, reject the clip rather than manufacture a delayed task.
4. Independently review reference answers, aircraft links and evidence groups before model calls. Reference labels are offline scoring data; the model receives only observed frames and causal user messages. Do not insert human tail/order labels as model observations unless reporting a separate oracle-perception diagnostic.
5. Keep the existing 512-Qwen-token text cap, identical four retained/four current image inputs, caption cache, query wording and answer/source contract across FIFO and structured conditions. Record retention success separately from answer correctness and citation support. One clip is one source, not six independent videos.
6. Version the queue answer contract/adapter before execution: the current cabin-question templates do not support this packet automatically. Freeze the new protocol before results. Do not mix a changed readout with archived Qwen/Gemini scores as if it were unchanged.
7. Treat this first inspected source as development material. Reserve separate recording sessions/creators for later held-out work; a new airport name or random adjacent clip split does not establish independence.

## November 13 use

Use the prepared linked Heathrow classroom example to explain the memory task, while retaining dataset admission checks for any future scored experiment. Existing Zurich/Schiphol comparisons supply the preliminary result and baseline. Heathrow is not needed to invent an extra result or replace the approved anchor. There are **six prepared classroom questions with timestamped reference answers and zero scored real-Heathrow model questions**. No new API calls or cluster runs were made for this review.
