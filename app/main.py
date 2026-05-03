from __future__ import annotations

try:
    from app.asgi import app
except (ImportError, RuntimeError):
    app = None


def main() -> None:
    from app.pipeline import run_valuation

    report = run_valuation()
    print(report.markdown)


if __name__ == "__main__":
    main()
