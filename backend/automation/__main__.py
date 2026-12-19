from .worker import process_next

if __name__ == "__main__":
    count = 0
    while process_next():
        count += 1
    print(f"{count} Ereignisse ausgewertet.")
