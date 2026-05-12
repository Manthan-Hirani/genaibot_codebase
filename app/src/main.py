import urllib3
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.src import scheduler
from app.src.logger import print_and_log


from app import create_app
from dotenv import load_dotenv

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
load_dotenv()
APP_PORT = os.getenv("APP_PORT",5000)

print("APP IS RUNNING ON PORT: {}".format(APP_PORT))

app = create_app()

if __name__ == "__main__":
    print("APP IS RUNNING ON PORT: {}".format(APP_PORT))
    print_and_log("Starting Main App with Redis & Background Scheduler...")
    scheduler.start_redis()  # Start Redis automatically
    scheduler.start_celery_worker()  # Start Celery Worker
    scheduler.start_celery_beat()  # Start Celery Beat Scheduler
    app.run(host="0.0.0.0", port=APP_PORT)
