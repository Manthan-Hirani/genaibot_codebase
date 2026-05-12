import sys
import os
from dotenv import load_dotenv
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

def configure_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        stream=sys.stdout,
    )

    # Get the root logger's handler
    handler = logging.getLogger().handlers[0]

    # Custom time formatting function
    def ist_time_format(record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, ZoneInfo("Asia/Kolkata"))
        return dt.strftime(datefmt or "%Y-%m-%d %H:%M:%S")

    # Update the formatter with IST timezone
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    formatter.formatTime = ist_time_format  # Override formatTime
    handler.setFormatter(formatter)