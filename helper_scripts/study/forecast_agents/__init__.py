"""PROCEDURAL. Inspectable OpenAI workflows for the North Atlantic forecast study."""

import os

# Live command-line entry points load credentials before importing the package.
if os.environ.get("OPENAI_API_KEY"):
    from .concurrency import install_limits
    install_limits()
