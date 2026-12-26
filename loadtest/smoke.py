"""One 30-second CI smoke; no secrets, real providers or noisy tail-latency target."""

from loadtest.run import check_smoke, run_once
from loadtest.runtime import compose
from loadtest.setup import setup


def main() -> None:
    setup()
    validate_streams()
    run = run_once("smoke", 5, 30, 1, 1)
    check_smoke(run)


def validate_streams() -> None:
    """Run structural stream checks without HTTP before trusting CI measurements."""
    compose(
        "run", "--rm", "--no-deps", "k6", "run", "--quiet", "/scripts/stream-validation.test.js"
    )


if __name__ == "__main__":
    main()
