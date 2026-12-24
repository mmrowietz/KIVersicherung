from .daily import run, summary

if __name__ == "__main__":
    result = run()
    print(summary(result))
    raise SystemExit(1 if result["failed"] else 0)
