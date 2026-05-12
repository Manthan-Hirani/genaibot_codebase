import signal
import sys
import os
import threading
import subprocess
import time
import shutil
import platform
from celery import Celery
import socket

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.src.logger import print_and_log

from app.utils.db_utils import move_inactive_sessions
from dotenv import load_dotenv

load_dotenv()

# Global variables
redis_process = None
worker_thread = None
beat_thread = None


REDIS_HOST=os.getenv("REDIS_HOST","0.0.0.0")
REDIS_PORT=os.getenv("REDIS_PORT", 6380)
REDIS_DB=os.getenv("REDIS_DB",1)

CELERY_BEAT=float(os.getenv("CELERY_BEAT",30.0))
ENVIRONMENT=os.getenv("ENVIRONMENT","DEV")

# Default values are only for debugging purpose. It is expected that environment file must have these values.
APP_NAME=os.getenv("APP_NAME","app")
QUEUE_PREFIX=os.getenv("QUEUE_PREFIX","temp")   

# Start Redis server
def start_redis():
    global redis_process
    try:
        print_and_log("Starting Redis server...")

        # Check if redis-server exists
        if shutil.which("redis-server") is None:
            raise Exception(
                "redis-server not found. Make sure Redis is installed and accessible in PATH."
            )

        redis_process = subprocess.Popen(
            ["redis-server",  "--port", str(REDIS_PORT), "--dbfilename", REDIS_DB,  "--loglevel", "debug" ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            #["redis-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        time.sleep(3)
        print("reached 55")    
        import redis

        client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB)
        print("reached 59")    

        if client.ping():
            print_and_log("Redis server started successfully!")
        else:
            raise Exception("Redis did not start correctly!")
    except Exception as e:
        print_and_log(f"Error starting Redis: {e}")
        sys.exit(1)  # Exit if Redis cannot start

REDIS_SERVER = "redis://{}:{}/{}".format(REDIS_HOST, REDIS_PORT, REDIS_DB)
print('71: REDIS_SERVER = ', REDIS_SERVER)


# Generate unique worker name
hostname = socket.gethostname()
timestamp = int(time.time())

#worker_name = "dev_worker@%h" if ENVIRONMENT == "DEV" else "prod_worker@%h"

if ENVIRONMENT == "DEV":
    worker_name = f"dev_worker_{timestamp}@{hostname}"
else:
    worker_name = f"prod_worker_{timestamp}@{hostname}"


#celery_app = Celery()
celery_app = Celery(APP_NAME, broker=REDIS_SERVER, backend=REDIS_SERVER)

celery_app.conf.update(
        # Redis configuration (different database)
        broker_url=REDIS_SERVER,  # Different DB
        result_backend=REDIS_SERVER,
        
        # Queue configuration (different queue names)
        task_default_queue=f'{QUEUE_PREFIX}_default',

        beat_schedule = { "move-inactive-sessions-every-minute": {
                               "task": "run_move_inactive_sessions",  # Full path
                               "schedule": CELERY_BEAT,
                              }
                        },
        # Worker naming
        worker_name=worker_name,  # This sets the default worker name
                       
        # Serialization
        task_serializer='json',
        accept_content=['json'],
        result_serializer='json',
        
        # Other settings
        timezone = "Asia/Kolkata",
        enable_utc=False,
        worker_prefetch_multiplier=1,
        task_acks_late=True,
        )


# Define periodic task
@celery_app.task(name='run_move_inactive_sessions')
def run_move_inactive_sessions():
    print_and_log("Running move_inactive_sessions...")
    move_inactive_sessions()


# Schedule task
#celery_app.conf.beat_schedule = {
#    "move-inactive-sessions-every-minute": {
#        "task": "app.src.scheduler.run_move_inactive_sessions",  # Full path
#        "schedule": CELERY_BEAT,
#    }
#}



# Start Celery worker
def start_celery_worker():
    global worker_thread

    def run_worker():
        system = platform.system()

        # Use 'prefork' for Linux, 'solo' for Windows & macOS
        pool_type = "solo" if system in ["Windows", "Darwin"] else "prefork"

        # Create unique worker name with timestamp
        hostname = socket.gethostname()
        timestamp = int(time.time())

        if ENVIRONMENT == "DEV":
            worker_name = f"dev_worker_{timestamp}@{hostname}"
        else:
            worker_name = f"prod_worker_{timestamp}@{hostname}"

        print_and_log(f"Starting Celery worker with unique name: {worker_name}")
        print_and_log(f"Environment: {ENVIRONMENT}")
        print_and_log(f"Worker name: {worker_name}")
        try:
            cmd = [
                "celery",
                "-A",
                "app.src.scheduler",
                "worker",
                "-n",
                worker_name,
                f"--pool={pool_type}",
                "--loglevel=info",
                f"--queues={QUEUE_PREFIX}_default",
            ]
            
            print_and_log(f"Running command: {' '.join(cmd)}")

            # Capture output and errors
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True  # Raises exception on non-zero exit code
            )
            print_and_log(f"Celery worker started successfully")
            print_and_log(f"Output: {result.stdout}")

            ''' # Start process without blocking
            global worker_process
            worker_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )'''

            '''
            subprocess.run(
                    [
                        "celery",
                        "-A",
                        "app.src.scheduler",
                        "worker",
                        "-n",
                        "dev_worker@%h",
                        f"--pool={pool_type}",
                        "--loglevel=info",
                        f"--queues={QUEUE_PREFIX}_default",
                        ]
                    )
            if ENVIRONMENT=="DEV": 
                subprocess.run(
                    [
                        "celery",
                        "-A",
                        "app.src.scheduler",
                        "worker",
                        "-n",
                        "dev_worker@%h",
                        f"--pool={pool_type}",
                        "--loglevel=info",
                        f"--queues={QUEUE_PREFIX}_default",
                    ]
                )
            else:
                subprocess.run(
                    [
                        "celery",
                        "-A",
                        "app.src.scheduler",
                        "worker",
                        "-n",
                        "prod_worker@%h",
                        f"--pool={pool_type}",
                        "--loglevel=info",
                        f"--queues={QUEUE_PREFIX}_default",
                    ]
                )

            '''
        except subprocess.CalledProcessError as e:
            print_and_log(f"Error starting Celery worker (exit code {e.returncode}): {e}")
            print_and_log(f"STDOUT: {e.stdout}")
            print_and_log(f"STDERR: {e.stderr}")
        except FileNotFoundError:
            print_and_log("Error: 'celery' command not found. Make sure Celery is installed.")
        except Exception as e:
            print_and_log(f"Unexpected error starting Celery worker: {e}")    

    worker_thread = threading.Thread(target=run_worker, daemon=True)
    worker_thread.start()


# Start Celery Beat
def start_celery_beat():
    global beat_thread

    def run_beat():
        print_and_log("Starting Celery Beat...")
        try:
            subprocess.run( 
                    ["celery", "-A", "app.src.scheduler", "beat", "--loglevel=info" ]
                )
#            if ENVIRONMENT=="DEV": 
#                subprocess.run( 
#                    ["celery", "-A", "app.src.scheduler", "beat", "--loglevel=info" ]
#                )
#            else:
#                subprocess.run( 
#                    ["celery", "-A", "app.src.scheduler", "beat", "--loglevel=info"]
#                )
        except Exception as e:
            print_and_log(f"Error starting Celery Beat: {e}")

    beat_thread = threading.Thread(target=run_beat, daemon=True)
    beat_thread.start()

    # Give some time for Celery Beat to initialize before proceeding
    time.sleep(2)
    print_and_log("Celery Beat started successfully!")


# Stop Redis server
def stop_redis():
    global redis_process
    if redis_process:
        print_and_log("Stopping Redis server...")
        if platform.system() == "Windows":
            redis_process.terminate()  # Windows method
        else:
            subprocess.run(
                ["redis-cli", "-p", str(REDIS_PORT), "shutdown"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        redis_process.wait()


# Graceful shutdown
def shutdown_handler(signum, frame):
    print_and_log("\nShutting down gracefully...")

    # Stop Celery worker & beat
    print_and_log("Stopping Celery worker & beat...")
    if worker_thread and worker_thread.is_alive():
        worker_thread.join(timeout=5)

    if beat_thread and beat_thread.is_alive():
        beat_thread.join(timeout=5)

    # Stop Redis
    stop_redis()

    print_and_log("All background tasks stopped. Exiting.")
    sys.exit(0)


# Register signal handlers
signal.signal(signal.SIGINT, shutdown_handler)
signal.signal(signal.SIGTERM, shutdown_handler)
