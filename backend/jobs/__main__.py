from .daily import run_all, summary

if __name__ == "__main__":
    results = run_all()
    for result in results:
        print(summary(result))
    raise SystemExit(1 if any(result["failed"] for result in results) else 0)
