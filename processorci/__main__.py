"""Allow ``python -m processorci`` from the checkout."""

from processorci.cli import main


raise SystemExit(main())
