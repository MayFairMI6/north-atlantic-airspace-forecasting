# Signed clearance and scenario selection

A Luna low analyst selected two of eight simulated Bluebird scenarios in 12 fixed profiles, six per boundary. Each decision followed one native SDK consultation. Advisors used Luna low or Astra medium with the same six ordered maps and two independent proposals. The clearance arms also received the signed distance from each closed forecast region to the displayed meridian.

Loss measures the absolute difference between the selected pair's mean signed report-gap by turn interaction and the full panel mean. All 48 decisions were sealed and checked against receipts before scoring.

| Advisor and evidence | Mean loss (km) | Loss SD (km) | Changed pair | Both winds | Correct region claims | Mean SDK workflow (s) | Mean attributed cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Luna low · map | 0.0356 | 0.0746 | 3/12 | 12/12 | 96/96 | 6.46 | $0.00277 |
| Luna low · map + clearance | 0.0358 | 0.0746 | 2/12 | 12/12 | 96/96 | 6.04 | $0.00277 |
| Astra medium · map | 0.0125 | 0.0099 | 3/12 | 12/12 | 96/96 | 10.10 | $0.17266 |
| Astra medium · map + clearance | 0.0112 | 0.0100 | 4/12 | 12/12 | 96/96 | 12.26 | $0.17852 |

The cross-wind random baseline averaged 0.1601 km across its 16 eligible pairs per profile. Uniform selection from all 28 distinct pairs averaged 0.1398 km. The best eligible pair after unblinding averaged 0.0022 km. The scenario and surveillance proposals averaged 0.0143 and 0.0601 km, respectively.

| Paired loss contrast | Mean (km) | Exploratory 95% bootstrap interval (km) | Lower, higher, tied profiles | Exact sign p |
|---|---:|---:|---:|---:|
| Clearance minus map mean | -0.0005 | [-0.0030, +0.0020] | 2, 1, 9 | 1.000 |
| Astra minus luna mean | -0.0238 | [-0.0681, -0.0006] | 3, 1, 8 | 0.625 |
| Clearance by advisor interaction | -0.0016 | [-0.0065, +0.0034] | 3, 1, 8 | 0.625 |
| Clearance minus map luna | +0.0003 | [+0.0000, +0.0008] | 0, 1, 11 | 1.000 |
| Clearance minus map astra | -0.0013 | [-0.0065, +0.0037] | 3, 1, 8 | 0.625 |
| Astra minus luna map | -0.0231 | [-0.0670, +0.0005] | 2, 2, 8 | 1.000 |
| Astra minus luna clearance | -0.0246 | [-0.0695, +0.0000] | 3, 1, 8 | 0.625 |

Inference uses the 12 paired profile differences. Intervals resample profiles within boundary. Sign tests condition on non-ties. The intervals and tests are exploratory and use no multiplicity adjustment.

The representative profiles contained 0 intersections among 96 region geometries. Signed clearances spanned +17.857 to +101.644 km. The results data give confusion counts and classification metrics by exact clearance band.

The completed run recorded 168 provider calls, including 24 independent proposals and 144 decision calls. The token-priced estimate totalled $4.28065. Each arm's mean attributed cost includes a quarter of its profile's proposal costs. SDK workflow time covers each analyst–advisor–analyst sequence.

The findings apply to these simulated issue-time decision panels and tested model and effort settings.

[Protocol](protocol.json) · [Input manifest](input_manifest.json) · [Frozen choices](frozen_choices.json) · [Results](results.json)
