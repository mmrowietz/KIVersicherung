from .daily import run_all, summary
from ..database import privacy_record_store

if __name__ == "__main__":
    privacy_record_store.mark_new_installation()
    results = run_all()
    for result in results:
        print(summary(result))
    raise SystemExit(1 if any(result["failed"] for result in results) else 0)
