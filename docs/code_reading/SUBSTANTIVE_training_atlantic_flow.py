"""SUBSTANTIVE — MODEL TRAINING. North Atlantic conditional-flow forecaster.

Annotated reading copy of flow_model in scripts/run_oceanic_report_forecasts.py.
The executable experiment calls the hash-pinned source via run_oceanic_transfer.py.
Inputs are the source training features x and scaled observed residuals labels.
The returned network has fitted weights. Inference uses sample() in the source.
"""

import torch
from torch import nn

FIT_STEPS = 900
BATCH = 64
WIDTH = 64


def flow_model(x, labels, seed):
    # TRAINING — initialize the network weights for this independent fit.
    torch.manual_seed(seed)
    net = nn.Sequential(nn.Linear(x.shape[1] + 3, WIDTH), nn.SiLU(), nn.Linear(WIDTH, WIDTH),
                        nn.SiLU(), nn.Linear(WIDTH, 2))
    generator = torch.Generator().manual_seed(seed)
    context = torch.as_tensor(x, dtype=torch.float32)
    labels = torch.as_tensor(labels, dtype=torch.float32)
    # TRAINING — AdamW owns the network parameters returned by net.parameters().
    fit = torch.optim.AdamW(net.parameters(), lr=.001)
    for _ in range(FIT_STEPS):
        # Draw a minibatch from the source development set. labels are scaled endpoint residuals.
        indices = torch.randint(len(context), (BATCH,), generator=generator)
        initial = torch.randn((BATCH, 2), generator=generator)
        time = torch.rand((BATCH, 1), generator=generator)
        target = labels[indices]
        # Interpolate between Gaussian noise and an observed residual in the two-dimensional heading frame.
        state = torch.lerp(initial, target, time)
        velocity = net(torch.cat((state, time, context[indices]), dim=1))
        # The target flow velocity is constant along this interpolation.
        loss = torch.mean((velocity - (target - initial)) ** 2)
        fit.zero_grad()
        # TRAINING — differentiate the loss with respect to the network parameters.
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.)
        # WEIGHT UPDATE — AdamW applies the clipped gradients to the weights and biases.
        fit.step()
    return net
