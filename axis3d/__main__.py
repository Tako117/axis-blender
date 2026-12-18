"""``python -m axis3d`` runs the ``axis`` command line."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
