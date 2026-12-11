# Future-work library

| Proposed extension | Primary source and evidence | Evaluation needed here |
|---|---|---|
| Bluebird scenario investigator | [Pepper et al.](https://arxiv.org/abs/2601.03113) demonstrates a simulator with uncertain dynamics and an agent interface. [Andriuškevičius and Sun](https://arxiv.org/abs/2409.09717) evaluated function calls in scripted BlueSky scenarios, a different simulator. | Start with a matched replay of delayed observations. Keep the same simulated truth, flight, seed and forecast horizon. Verify that the answer links only to simulated evidence. |
| Controller-facing explanation | [Westin et al., MAHALO](https://mahalo01.lr.tudelft.nl/wp-content/uploads/2022/12/Westin-et-al-2022-Personalized-and-transparent-AI-support-for-ATC-conflict-detection-and-resolution-an-empirical-study-SID-2022.pdf) tested advisory transparency and conformance with controllers in simulations, with scenario-dependent results. | Study qualified users and measure correct interpretation and completion time before claiming workload or trust benefits. |
