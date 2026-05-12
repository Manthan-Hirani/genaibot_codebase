import time
from functools import wraps

import csv
import os
from datetime import datetime

LOG_FILE = "latency_log.csv"

# # Ensure header exists
# if not os.path.exists(LOG_FILE):
#     with open(LOG_FILE, mode="w", newline="") as file:
#         writer = csv.writer(file)
#         writer.writerow(["timestamp", "function", "label", "duration_seconds"])

def timeit(label=None):
    """
    A decorator to measure execution time of functions.
    Usage:
        @timeit("Custom Label")
        def my_func():
            ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            result = func(*args, **kwargs)
            duration = time.time() - start

            # # Prepare row
            # timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            # row = [timestamp, func.__name__, label or func.__name__, round(duration, 3)]

            #  # Append to CSV
            # with open(LOG_FILE, mode="a", newline="") as file:
            #     writer = csv.writer(file)
            #     writer.writerow(row)

            print(f"{label or func.__name__} took --> {duration:.2f}s")

            return result
        return wrapper
    return decorator
