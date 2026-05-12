import psycopg2
from psycopg2 import pool, extras, OperationalError
import os
from dotenv import load_dotenv
import sys
import app.constants.language_mapping as DIFF_LANG_MSGS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.print_utils as prnt
from app.src.logger import print_and_log

load_dotenv()

# Database Configuration
DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "port": os.getenv("DB_PORT"),
    "connect_timeout": 30,  # ⏳ Prevents long waits if connection is unresponsive
}

# Global Connection Pool
db_pool = None


def initialize_db_pool():
    """Initialize a connection pool with min 1 and max 5 connections."""
    global db_pool
    try:
        db_pool = psycopg2.pool.SimpleConnectionPool(1, 5, **DB_CONFIG)
        print_and_log("✅ Database connection pool initialized.")
    except Exception as e:
        db_pool = None  # Prevent using a half-initialized pool
        print_and_log(f"❌ Failed to initialize connection pool: {e}")


def reinitialize_db_pool():
    """Reinitializes the database pool if connections are failing."""
    global db_pool
    print_and_log("♻️ Reinitializing database connection pool...")

    if db_pool:
        db_pool.closeall()  # Close all connections safely

    try:
        db_pool = psycopg2.pool.SimpleConnectionPool(1, 5, **DB_CONFIG)
        print_and_log("✅ Database connection pool reinitialized successfully.")
    except Exception as e:
        db_pool = None  # Ensure no faulty pool is left
        print_and_log(f"❌ Failed to reinitialize connection pool: {e}")

def get_db_connection():
    """Get a connection from the pool and ensure it's valid."""
    global db_pool
    if db_pool is None:
        initialize_db_pool()

    if db_pool is None:
        print_and_log("❌ Error: Database pool is not initialized.")
        return None

    try:
        conn = db_pool.getconn()
        if conn.closed:
            print_and_log("⚠️ Warning: Retrieved a closed connection. Reinitializing...")
            reinitialize_db_pool()  # Fix: Restart pool if a closed connection is found
            conn = db_pool.getconn()

        # Test connection before returning it
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1;")
            cursor.fetchone()

        return conn
    except OperationalError as e:
        print_and_log(f"❌ Database connection issue: {e}. Reinitializing pool...")
        reinitialize_db_pool()
        return db_pool.getconn() if db_pool else None
    except Exception as e:
        print_and_log(f"❌ Error getting connection from pool: {e}")
        return None


def release_db_connection(conn):
    """Release a connection back to the pool or close if faulty."""
    global db_pool
    if db_pool and conn:
        try:
            if conn.closed or conn.notices:
                print_and_log(
                    "⚠️ Warning: Faulty connection detected, closing instead of returning."
                )
                conn.close()
            else:
                # ✅ Check if the connection is still valid before returning
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1;")
                    cursor.fetchone()
                db_pool.putconn(conn)  # Return to pool if healthy
        except Exception as e:
            print_and_log(f"❌ Error releasing connection: {e}")
            conn.close()  # Ensure faulty connections are closed


def execute_query(query, params=(), retry_attempts=1):
    """Executes a SQL query and auto-reconnects on failure."""
    conn = get_db_connection()
    if not conn:
        print_and_log("❌ Error: No database connection available.")
        return None

    print_and_log(
        f"🔍 Connection Status Before Query: {'Closed' if conn.closed else 'Open'}"
    )

    try:
        with conn.cursor(cursor_factory=extras.DictCursor) as cursor:
            cursor.execute(query, params)
            return cursor.fetchone()
    except OperationalError as e:
        print_and_log(f"⚠️ Database connection lost: {e}")

        if retry_attempts > 0:
            print_and_log("♻️ Attempting to reconnect and retry query...")
            release_db_connection(conn)  # Release bad connection
            return execute_query(query, params, retry_attempts - 1)  # Retry query
        else:
            print_and_log("❌ Auto-reconnect failed. Query execution aborted.")
            return None
    except Exception as e:
        print_and_log(f"❌ Error executing query: {e}")
        return None
    finally:
        if conn and not conn.closed:
            release_db_connection(conn)


def get_latest_invoice(mrno: str) -> str:
    """
    Fetches the download_report_url of the latest invoice for a given MRNO.
    """
    prnt.prPurple(f"\n📝 Fetching latest invoice for MRNO: {mrno}")
    if not mrno:
        print_and_log("❌ Error: MRNO is missing.")
        # return None
        return DIFF_LANG_MSGS["internal_error"]["English"]

    query = """
        SELECT download_report_url
        FROM landing_ckb_live.invoice_report_email_generation
        WHERE mrno = %s
        ORDER BY createddatetime DESC
        LIMIT 1;
    """

    result = execute_query(query, (mrno,))
    if not result:
        print_and_log(f"❌ No invoices found for MRNO: {mrno}")
        # return None
        return DIFF_LANG_MSGS["internal_error"]["English"]

    download_report_url = result.get("download_report_url")
    print_and_log(
        f"📄 Download Report URL: {download_report_url}"
        if download_report_url
        else "❌ No `download_report_url` found."
    )
    return download_report_url


def get_latest_labresult(mrno: str) -> str:
    """
    Fetches the download_report_url of the latest lab result for a given MRNO.
    """
    prnt.prPurple(f"\n📝 Fetching latest lab result for MRNO: {mrno}")
    if not mrno:
        print_and_log("❌ Error: MRNO is missing.")
        # return None
        return DIFF_LANG_MSGS["internal_error"]["English"]

    query = """
        SELECT lru.file_name
        FROM landing_ckb_live.labresult_new lr
        INNER JOIN landing_ckb_live.labresult_upload lru
        ON lr.lab_result_id = lru.labresultid
        WHERE lr.mrno = %s AND lr.externalremarks LIKE '%%FILE UPLOAD%%'
        ORDER BY lr.collected_date DESC
        LIMIT 1
    """

    result = execute_query(query, (mrno,))
    if not result:
        print_and_log(f"❌ No lab results found for MRNO: {mrno}")
        # return None
        return DIFF_LANG_MSGS["internal_error"]["English"]

    filename = result.get("file_name")
    print_and_log(f"🧪 Lab Report Filename: {filename}")
    return filename


if __name__ == "__main__":
    initialize_db_pool()  # Ensure pool is initialized

    mrno='HFWG0000010880'

    invoice_url = get_latest_invoice(mrno)
    print_and_log(
        f"📜 Latest Invoice URL: {invoice_url}"
        if invoice_url
        else "❌ No invoice found."
    )

    labresult_url = get_latest_labresult(mrno)
    print_and_log(
        f"🧪 Latest Lab Result URL: {labresult_url}"
        if labresult_url
        else "❌ No lab result found."
    )
