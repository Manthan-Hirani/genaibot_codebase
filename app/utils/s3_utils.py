import boto3
import os
import botocore.exceptions
import re
from dotenv import load_dotenv
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.print_utils as prnt
from app.src.logger import print_and_log


load_dotenv()

# S3 bucket and directories configuration
BUCKET_NAME = os.getenv("BUCKET_NAME")
LAB_REPORTS_DIRECTORIES = os.getenv("LAB_REPORTS_DIRECTORIES", "").split(",")

curr_dir = os.path.dirname(__file__)
LAB_REPORTS_LOCAL_FOLDER = os.path.join(curr_dir, "..", "Downloads", "LabReports")
INVOICES_LOCAL_FOLDER = os.path.join(curr_dir, "..", "Downloads", "Invoices")

# Create an S3 client
s3_client = boto3.client("s3")


def check_file_exists(bucket_name, s3_key) -> bool:
    """
    Check if a file exists in the specified S3 bucket and key.
    """
    try:
        s3_client.head_object(Bucket=bucket_name, Key=s3_key)
        return True
    except Exception as e:
        prnt.prRed(f"Exception while checking if a file exists on S3: {e}")
        return False


def get_file_from_s3(filename, filetype: str) -> str | None:
    """
    Download a file from one of the S3 directories.
    """

    directories = None
    local_folder = None
    if filetype == "report":
        directories = LAB_REPORTS_DIRECTORIES
        local_folder = LAB_REPORTS_LOCAL_FOLDER
    elif filetype == "invoice":
        directories = []
        local_folder = INVOICES_LOCAL_FOLDER
        pattern = r"upload/InvoiceReports/\d{4}/[A-Z0-9]+"
        match = re.search(pattern, filename)
        result = match.group() if match else None
        directories.append(result)
        filename = os.path.basename(filename)
        print_and_log(f"Filename : {filename} {directories}")

    # Ensure the local folder exists
    if not os.path.exists(local_folder):
        os.makedirs(local_folder)

    file_found = False
    local_path = None

    for directory in directories:
        s3_key = f"{directory}/{filename}"
        if check_file_exists(BUCKET_NAME, s3_key):
            local_path = os.path.join(local_folder, filename)
            print_and_log(f"Local Path: {local_path}\n")
            try:
                # Download the file
                s3_client.download_file(BUCKET_NAME, s3_key, local_path)
                print_and_log(f"File downloaded successfully to {local_path}")
                file_found = True
                return local_path
            except botocore.exceptions.BotoCoreError as e:
                prnt.prRed(f"Error downloading file: {e}")
                # raise e
                return None

    if not file_found:
        prnt.prRed(f"File '{filename}' not found in any of the directories.")
        # raise FileNotFoundError(f"File '{filename}' not found in both directories.")
        return None


def delete_file(local_path):
    """
    Delete the specified file from the local system.
    """
    if os.path.exists(local_path):
        os.remove(local_path)
        print_and_log(f"File deleted successfully: {local_path}")
    else:
        print_and_log(f"File already deleted or does not exist: {local_path}")


if __name__ == "__main__":
    lab_reports_file_name = "11532_NEH_NEHA.pdf"
    filename="/his/upload/InvoiceReports/2024/CKBWD0000013927/1970192_CKBWD0000013927_Settled.pdf"
    #filetype="invoice"
    filetype="report"

    try:
        downloaded_file_path = get_file_from_s3(
            filename=lab_reports_file_name,
            filetype=filetype,
        )
        # if downloaded_file_path:
        #     delete_file(downloaded_file_path)
    except FileNotFoundError as e:
        print_and_log(e)

# Dummy Number - 9289688680 - Rakesh KUMAR
