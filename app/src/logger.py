import os
from datetime import datetime
from zoneinfo import ZoneInfo
from contextvars import ContextVar
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


# Context variables for user sessions
user_number_var = ContextVar("user_number")
session_id_var = ContextVar("session_id")

# Dictionary to store loggers
loggers = {}
loggers_lock = None  # No need for async locks in a sync version


class WhatsAppBotLogger:
    def __init__(self, user_number, session_id):
        self.user_number = str(user_number)
        self.session_id = session_id
        self.log_file_path = self._get_log_file_path()

    def _get_log_file_path(self):
        """Creates necessary directories and returns the log file path."""
        ist = ZoneInfo("Asia/Kolkata")
        today_date = datetime.now(ist).strftime("%d-%m-%Y")
        base_folder = os.path.join(os.path.dirname(__file__), "..", "Logs")
        date_folder = os.path.join(base_folder, today_date)
        user_folder = os.path.join(date_folder, self.user_number)

        os.makedirs(user_folder, exist_ok=True)  # Ensure directories exist
        return os.path.join(user_folder, f"{self.session_id}.log")

    def log(self, message):
        """Writes logs synchronously to prevent blocking."""
        if message.strip():
            ist = ZoneInfo("Asia/Kolkata")
            timestamp = datetime.now(ist).strftime("%d-%m-%Y - %H:%M:%S")
            formatted_message = f"[{timestamp}] : {message.strip()}"

            with open(self.log_file_path, "a") as log_file:
                log_file.write(formatted_message + "\n")

            # print_and_log(formatted_message)  # Also print to console


def get_logger():
    """Retrieves or creates a logger based on the stored session."""
    user_number = user_number_var.get(None)
    session_id = session_id_var.get(None)

    if not user_number or not session_id:
        raise ValueError("Session not set!")

    key = (user_number, session_id)

    if key not in loggers:
        loggers[key] = WhatsAppBotLogger(user_number, session_id)
        loggers[key].log(
            f"Logger initialized for user: {user_number}, session: {session_id}"
        )

    return loggers[key]


def set_session(user_number, session_id):
    """Stores session info in context variables."""
    user_number_var.set(user_number)
    session_id_var.set(session_id)


def print_and_log(message, flag=True):
    """Logs and prints messages."""
    if flag:
        print(message)

    try:
        logger = get_logger()  # Retrieve logger from context variables
        logger.log(message)
    except:
        return None
     
    return True
