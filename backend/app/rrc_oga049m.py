"""Command-line entry point for the guarded OGA049M permit-master parser."""

from __future__ import annotations

import sys

from backend.app.rrc_maf016 import main_oga049m


if __name__ == "__main__":
    sys.exit(main_oga049m())
