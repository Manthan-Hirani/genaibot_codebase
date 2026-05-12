import sys
import os
import random
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.utils.redshift_utils import get_latest_labresult, get_latest_invoice
from app.utils.s3_utils import get_file_from_s3, delete_file

import app.utils.whatsapp_utils as wa_ut
import app.utils.print_utils as prnt
from app.src.rag_query import rag_langchain_without_history
from app.src.generate_otp import send_otp_gupshup
from app.constants.language_mapping import DIFF_LANG_MSGS
from app.src.logger import print_and_log

TEMP_FILE_PATH_IN=os.getenv('TEMP_FILE_PATH_IN')
TEMP_FILE_PATH_RE=os.getenv('TEMP_FILE_PATH_RE')

def get_document(arguments: dict) -> dict | None:
    """
    Given the patient's MRN, fetch the filename of their latest lab report from RedShift so that it can be downloaded from S3 later.
    """
    print(100*'+')
    print(f'get_documents -> arguements: {arguments}')
    print(100*'+')
    mrno = arguments.get("mrno")
    filetype = arguments.get("filetype")
    language = arguments.get("language", "English")

    # fetch data from RedShift
    print_and_log("Fetching data from RedShift")
    filename = None

    ### Exception added for few MRNOs 
    print(f'MRNO = {mrno}')

    print("MRNO fetched from env = ", os.getenv("MRNO_LIST"))

    if mrno in os.getenv("MRNO_LIST","['CKBWD0000072285','CKBWD0000073044']"):
        print_and_log('MRNO: {mrno} found in env')
        if filetype == "report":
            filename=TEMP_FILE_PATH_RE
        elif filetype == "invoice":
            filename=TEMP_FILE_PATH_IN
        else:
            return None

        print(f'inside   MRNO = {mrno} and filename = {filename}')
    else:
        if filetype == "report":
            filename = get_latest_labresult(mrno)
        elif filetype == "invoice":
            filename = get_latest_invoice(mrno)  # this is actually the filepath in S3
        else:
            # TODO: better handling
            # return DIFF_LANG_MSGS["internal_error"][language]
            return None

    if filename:
        # We found a file. Now send an OTP before downloading the file.
        print_and_log(f"{filetype.capitalize()} Filename: {filename}")
        otp = str(random.randint(1000, 9999))
        send_otp_gupshup(recipient_number=arguments["patient_number"], otp=otp)
        print_and_log(f"OTP generated: {otp}")

        body_text = DIFF_LANG_MSGS["enter_otp"][language]
        if arguments.get("attempt_number", 1) > 1:
            body_text = DIFF_LANG_MSGS["enter_new_otp"][language]
        return {
            "type": "otp",
            "otp": otp,
            "body_text": body_text,
            "filename": filename,
            "filetype": filetype,
        }

    return None


# def get_lab_report(arguments: dict) -> dict | None:
#     """
#     Given the patient's MRN, fetch the filename of their latest lab report from RedShift so that it can be downloaded from S3 later.
#     """
#     mrno = arguments.get("mrno")
#     patient_number = arguments["patient_number"]
#     language = arguments.get("language", "English")

#     # fetch data from RedShift
#     filename = get_latest_labresult(mrno)

#     if filename:
#         # We found a file. Now send an OTP before downloading the file.
#         print_and_log(f"Lab Report Filename: {filename}")
#         otp = str(random.randint(1000, 9999))
#         send_otp_gupshup(recipient_number=patient_number, otp=otp)
#         print_and_log(f"OTP generated: {otp}")

#         # # status = send_otp_sms(otp) # using OTP service
#         # # Hindi variant
#         body_text = DIFF_LANG_MSGS["enter_otp"][language]
#         return {
#             "type": "otp",
#             "otp": otp,
#             "body_text": body_text,
#             # "media_id": media_id,
#             "filename": filename,
#             "filetype": "report",
#         }

#     return None


# def get_invoice(arguments: dict) -> dict | None:
#     """
#     Given the patient's MRN, fetch the filename of their latest lab report from RedShift so that it can be downloaded from S3 later.
#     """
#     mrno = arguments.get("mrno")
#     patient_number = arguments["patient_number"]
#     language = arguments.get("language", "English")

#     print_and_log(f"\nInvoice arguments : {arguments}")
#     # fetch data from RedShift
#     print_and_log("Fetching data from RedShift")
#     filename = get_latest_invoice(mrno)  # this is actually the filepath in S3
#     if filename:
#         print_and_log(f"Invoice Filepath: {filename}")

#         # We found a file. Now send an OTP before downloading the file.
#         otp = str(random.randint(1000, 9999))
#         send_otp_gupshup(recipient_number=patient_number, otp=otp)
#         print_and_log(f"OTP generated: {otp}")

#         # # status = send_otp_sms(otp) # using OTP service

#         # # Hindi variant
#         body_text = DIFF_LANG_MSGS["enter_otp"][language]
#         return {
#             "type": "otp",
#             "otp": otp,
#             "body_text": body_text,
#             # "media_id": media_id,
#             "filename": filename,
#             "filetype": "invoice",
#         }

#     return None


def verify_otp(arguments: dict) -> dict | None | str:
    """
    Check if the user has provided the correct OTP.
    If they have, upload the corresponding file to WhatsApp cloud,
    and create the WhatsApp 'document' message to share the file with the user.
    """
    prnt.prPurple("\nVerifying OTP")
    code_entered_by_user = arguments.get("user_code", "")
    otp_data = arguments["otp_data"]
    otp = otp_data.get("otp")
    filename = otp_data.get("filename")
    filetype = otp_data.get("filetype")
    language = arguments.get("language", "English")

    BYPASS_OTP_VERIFICATION = True if os.getenv("BYPASS_OTP_VERIFICATION", "False").lower() == "true" else False

    if code_entered_by_user == otp or BYPASS_OTP_VERIFICATION:
        print_and_log("\nOTP verified!")
        # Filename hardcoded for few exceptions of MRNOs for testing the flow
        if filename == TEMP_FILE_PATH_IN:
            filepath = TEMP_FILE_PATH_IN
            prnt.prPurple(f"Already Downloaded file from S3 -> filepath = {filepath}")
        elif filename == TEMP_FILE_PATH_RE:
            filepath = TEMP_FILE_PATH_RE
            prnt.prPurple(f"Already Downloaded file from S3 -> filepath = {filepath}")

        else:
            # Download the file to EC2 from S3
            filepath = get_file_from_s3(filename=filename, filetype=filetype)
            prnt.prPurple(f"Downloaded file from S3 -> filepath = {filepath}")

        if not filepath:
            # # Hindi variant
            # return f"I'm afraid I couldn't fetch your {filetype}. Would you like to speak to an agent from CK Birla hospital?"
            return DIFF_LANG_MSGS["internal_error"][language] 

        media_id = None
        attachmentData = None
        
        attachmentData = wa_ut.get_base64_by_uploading_file(filename, filetype)


        if media_id or attachmentData.get("base64", None):
            #delete_file(filepath)
            pass

        body_text = DIFF_LANG_MSGS["share_document"][language].format(
            patient_name=arguments.get("patient_name", ""), filetype=filetype
        )

        prnt.prGreen(f"----------------->>>>>>>>>>>>>>>>  \n attachmentData  :")
        #return None   # Remove it

       
        return {
                "type": "document",
                "attachmentData": attachmentData.get("base64", ""),
                "filename": arguments["patient_name"]
                + "-"
                + filetype.capitalize()
                + ".pdf",
                "body_text": body_text,
            }
        

    prnt.prRed("OTP did not match")
    return None


def rag_query(arguments: dict) -> str | None:
    """
    Applies the RAG pipeline to a generic user query and returns the answer, if found.
    """
    # query = arguments.get("query")

    # answer = rag_langchain_without_history(query=query, language=language)
    answer = rag_langchain_without_history(
        query=arguments.get("query"),
        doctor_name=arguments.get("doctor_name"),
        hospital_name=arguments.get("hospital_name"),
        speciality_name=arguments.get("speciality_name"),
        language=arguments.get("language", "English"),
    )
    # answer = "DUMMY ANSWER"

    # print_and_log("Here's the answer to your query: {answer}")

    return answer


def download_invoice_to_server(filename, payment_receipt_response):
    """
    Download the generated invoice to the server to enable uploading on WhatsApp cloud and sharing on WhatsApp.
    """
    if isinstance(
        payment_receipt_response, requests.Response
    ) and "application/pdf" in payment_receipt_response.headers.get("Content-Type", ""):
        save_dir = "app/Downloads/Invoices"
        os.makedirs(save_dir, exist_ok=True)
        file_path = os.path.join(save_dir, filename)
        print_and_log(f"PDF - Invoice data fetched from HIS ->  data = \n\n {payment_receipt_response.content}\n\n")
        prnt.prYellow(f"PDF - Invoice data fetched from HIS ->  data = \n\n {payment_receipt_response.content}\n\n")

        with open(file_path, "wb") as pdf_file:
            pdf_file.write(payment_receipt_response.content)

        print_and_log(f"PDF saved successfully at: {file_path}")
        return file_path

    prnt.prRed("Failed to download PDF.")
    return None
