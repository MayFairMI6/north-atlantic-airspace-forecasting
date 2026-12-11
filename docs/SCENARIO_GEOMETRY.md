# What a forecast outline and a selected subset establish

The two geometries answer different questions. On the map, horizontal distance is measured in kilometres. For scenario selection, the distance between candidates is dimensionless and compares observed features. Neither calculation uses a subsequent aircraft position.

## A closed forecast region and a boundary

The displayed forecast ellipse has centre $(c_x,c_y)$, east semiaxis $a>0$ and north semiaxis $b>0$. The [projection](../forecast_agents/visual_frames.py) scales the east radius by the ratio of the cosines of the boundary and report latitudes. In the local display, a boundary meridian has fixed easting $m$.

$$
E=\{(x,y):((x-c_x)/a)^2+((y-c_y)/b)^2\leq 1\}.
$$

Substitute $x=m$. The second term is nonnegative and attains zero at $y=c_y$. A feasible ordinate therefore exists exactly when $(m-c_x)^2\leq a^2$. Equivalently, the signed clearance $g=|m-c_x|-a$ is nonpositive. Equality means tangency. The implementation uses exported coordinates at six decimal places. The separate receipt audit squares the distance and axis in decimal arithmetic and compares the result with the saved label.

For a finite vertical segment $[y_0,y_1]$, use the ordinate $y^*=\min(y_1,\max(y_0,c_y))$ in the ellipse equation. It minimizes the squared vertical displacement over that segment. All evaluated profiles require the complete ellipse in the camera, and the study meridian spans the viewport. A region touching the line gives no observation of a future crossing.

The map review threshold equals half the combined line widths plus one raster pixel. At 132 dots per inch, the two strokes of 1.15 and 1.35 points give $1+(1.15+1.35)132/144=3.292$ pixels. It triggers review of near-tangent outlines. The intersection calculation itself uses zero clearance.

## Why direction weighting works when it works

On an eight-case menu, let $p_d=N_d/8$ be the full share of direction $d$, $q_d=n_d/k$ its selected share and $\bar\Delta_{S,d}$ and $\bar\Delta_d$ the corresponding selected and population mean effects. Assume each populated direction appears in the selection. Giving every selected case in direction $d$ weight $p_d/n_d$ assigns total mass $p_d$ to that direction. The weights are nonnegative and sum to one.

$$
\widehat\mu_{\rm equal}-\mu=
\sum_d(q_d-p_d)\bar\Delta_{S,d}
+\sum_d p_d(\bar\Delta_{S,d}-\bar\Delta_d).
$$

Add and subtract $\sum_d p_d\bar\Delta_{S,d}$ to obtain the identity. Direction weighting removes the first term exactly. The remaining term is selection error within each direction. If all effects agree within each direction, the weighted estimate equals the complete-menu mean. Otherwise the two terms may partly cancel, so removing the first can increase absolute error. A missing direction makes exact balance infeasible. The registered procedure flags this case and uses equal weights. A panel with three eastbound aircraft and one westbound aircraft has target masses 0.75 and 0.25.

Joint adjustment minimizes squared displacement from equal weights subject to nonnegative weights and both observed marginal totals. The code checks active faces of the simplex. Infeasible joint or wind adjustment falls back to direction weighting when possible, then equal weights. Zero weight is permitted. Selection counts and effective contributions can therefore differ.

## Nearest representatives and a geometric error bound

For candidate $i$ let $x_i$ collect heading as a sine/cosine pair, a wind indicator vector, signed clearance and region radius. Each block is standardized by its root mean squared deviation on the eight development profiles. Radius was constant and contributes zero. For a selected set $S$, let $A_i$ be all nearest representatives in $S$ in Euclidean feature distance. The weight of selected case $j$ is

$$
w_j=\frac18\sum_{i=1}^8 \frac{\mathbf1\{j\in A_i\}}{|A_i|}.
$$

Each menu case contributes a total of $1/8$, including at ties. Consequently the weights sum to one. The geometry selector enumerates subsets to minimize $\sum_i \min_{j\in S}\lVert x_i-x_j\rVert_2$. It is an exact finite k-medoids search on these menus.

Suppose only for this bound that $|\Delta_i-\Delta_j|\le L\lVert x_i-x_j\rVert_2$. Expand the weighted estimate as the mean of the nearest representatives' responses. Applying the triangle inequality to each menu case gives

$$
\left|\sum_{j\in S}w_j\Delta_j-\mu\right|
\le \frac{L}{8}\sum_i\min_{j\in S}\lVert x_i-x_j\rVert_2.
$$

The experiment measures the actual loss. The smoothness condition is a mathematical assumption, and no value of $L$ is fitted to the held-out outcomes. This bound motivates the geometry control without guaranteeing its empirical ranking.

[Estimator implementation](../forecast_agents/budget_estimators.py) · [Frozen estimator specification](../outputs/forecast_pilot/atlantic_weighting_v1/estimator_protocol.json) · [Original map test](../forecast_agents/clearance_challenge.py)
