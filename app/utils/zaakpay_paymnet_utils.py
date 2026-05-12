import sys
import os
from flask import request, jsonify

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.whatsapp_utils as wa_ut
import app.utils.his_apis as his_api
import app.utils.db_utils as mg_db
import app.utils.utils as all_utils
import app.utils.print_utils as prnt
import app.utils.service_utils as sut
import hmac  # razorpay_client
import hashlib
import json
import razorpay
import uuid
import app.constants.my_dataclasses as dc
import dataclasses
from app.src.logger import print_and_log
from app.constants.language_mapping import DIFF_LANG_MSGS
import app.utils.registration as reg

# Initialize Razorpay client


def send_invoice_on_wa(filename, phone_number: str, language: str):
    """Send a downloaded invoice to the user on WhatsApp"""
    media_id = None
    attachmentData = None

    attachmentData = wa_ut.get_base64_by_uploading_file(filename, "invoice")

    invoice_message = DIFF_LANG_MSGS["get_invoice_message"][language]
    # TODO: Hindi variant
    media_payload = {}
    media_payload = {
        "attachmentData": attachmentData.get("base64", ""),
        "filename": "Patient_Payment_Receipt" + ".pdf",
        "body_text": invoice_message,
    }

    # TODO save these messages in the conversation history

    media_message_payload = wa_ut.create_document_message(phone_number, media_payload)

    try:
        conversation_data = mg_db.get_user_conversation(phone_number)
    except Exception as e:
        print_and_log(f"Couldn't get user conversation: {e}")
        # TODO : Need to handle the try except properly
    session_data = conversation_data["session_data"]
    session_data["conversation"].append(
        {"user": "User received invoice", "bot": invoice_message}
    )
    mg_db.update_conversation(session_data=session_data, user_number=phone_number)

    wa_ut.send_message(media_message_payload)
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    invoice_path = os.path.join(parent_dir, "Downloads", "Invoices", filename)
    all_utils.delete_transcribed_file(invoice_path)
    return {"status": "ok"}, 200

def send_registration_pdf_on_wa(file_path, phone_number: str, language: str):
    """Send registration PDF to the user on WhatsApp"""
    if not file_path or not os.path.exists(file_path):
        prnt.prRed(f"Registration PDF not found at: {file_path}")
        return {"status": "error"}, 400

    filename = os.path.basename(file_path)
    print("filename------->", filename)
    attachmentData = wa_ut.get_base64_by_uploading_file(filename, "Invoices")

    registration_message = DIFF_LANG_MSGS.get("registration_success_message", {}).get(
        language, "Your registration is successful! Here is your registration receipt."
    )
    
    media_payload = {
        "attachmentData": attachmentData.get("base64", ""),
        "filename": filename,
        "body_text": registration_message,
    }

    media_message_payload = wa_ut.create_document_message(phone_number, media_payload)

    try:
        conversation_data = mg_db.get_user_conversation(phone_number)
        session_data = conversation_data["session_data"]
        session_data["conversation"].append(
            {"user": "User received registration PDF", "bot": registration_message}
        )
        mg_db.update_conversation(session_data=session_data, user_number=phone_number)
    except Exception as e:
        print_and_log(f"Couldn't update conversation: {e}")

    wa_ut.send_message(media_message_payload)
    
    # Clean up the file after sending
    all_utils.delete_transcribed_file(file_path)
    
    return {"status": "ok"}, 200

def create_and_send_invoice(
    mrno: str,
    amount: int,
    payment_mode: int,
    location: str,
    phone_number,
    language: str,
):
    """Generates the invoice for the user once payment is successful."""

    session_id = his_api.login_and_get_session_id(location)
    if session_id:
        payload_media = {
            "mrno": mrno,
            "paidAmount": amount,
            "paymentMode": payment_mode,
            "siteId": his_api.SITE_IDS[location],
            "phoneNo": phone_number,
        }
        unique_id = uuid.uuid4()
        filename = f"{unique_id}.pdf"
        response = his_api.call_payment_receipt_api(
            payload_media,
            session_id=session_id,
        )

        if isinstance(response, dict):
            prnt.prRed(f"Error response: {response.get('message')}")
        else:
            downloaded = sut.download_invoice_to_server(filename, response)

            if downloaded:
                return send_invoice_on_wa(filename, phone_number, language)
    else:
        prnt.prRed("Failed to log in. Cannot download the invoice.")

    return {"status": "error"}, 400


def handle_successful_payment(data):
    """
    Send an appropriate success message and the generated invoice to the user when their payment succeeds.
    """
    print("zaakpay_utils -> handle_successful_payment -> data: \n {} \n \n".format(data))
    # Extract relevant data
    payment_link_entity = data["eventContent"]["payments"]
    amount = data["eventContent"]["payments"]["amount"]["value"] / 100
    #amount = data["eventContent"]["payments"]["amount"]["value"] 
    prnt.prCyan(f'@@@@@@@@@@@@@@@@@@@@@@@@ \n\n\n\n handle successful payment -> amount = {amount} \n\n\n\n')
    # user_info = payment_link_entity["customer"]
    patient_details = "".join(payment_link_entity["reference"]["paymentTags"])
    # (
    #     payment_link_entity["reference"]["paymentTags"][0]
    #     + payment_link_entity["reference"]["paymentTags"][1]
    # )  # dict
    patient_details = json.loads(patient_details)
    print_and_log(
        f"\nPayment Link Paid: ID={payment_link_entity['reference_id']}, Amount={amount} {payment_link_entity['currency']}"
    )
    print_and_log(f"\nCustomer details are\n : {json.dumps(patient_details, indent=2)}")
    # payment_done = mg_db.update_payment_ids(
    #     payment_link_entity["reference_id"],
    #     user_number=patient_details["phone"],
    # )
    payment_done = True

    if payment_done:
        # payment_entity = data["payload"]["payment_link"]["entity"]
        language = patient_details["language"]
        successful_payment_message = DIFF_LANG_MSGS["successful_payment_message"][
            language
        ].format(amount=amount)

        try:
            conversation_data = mg_db.get_user_conversation(patient_details["phone"])
        except Exception as e:
            print_and_log(f"Couldn't get user conversation: {e}")

        # TODO : Need to handle the try except properly
        session_data = conversation_data["session_data"]
        session_data["conversation"].append(
            {"user": "Tried payment", "bot": successful_payment_message}
        )
        mg_db.update_conversation(
            session_data=session_data, user_number=patient_details["phone"]
        )

        payment_success_message = wa_ut.create_text_message(
            patient_details["phone"],
            successful_payment_message,
        )
        send_success_payment_msg = wa_ut.send_message(payment_success_message)

        mg_db.update_session_field(
            user_number=patient_details["phone"],
            field_name="payment_status",
            field_value=False,
        )

        mg_db.update_latest_appointment(
            user_number=patient_details["phone"],
            update_fields={"payment": True}
        )

        mrno = None
        registration_pdf_path = None
        if not patient_details["mrno"]:
            # It's a new user who needs to be registered
            # TODO: Remove before prod deployment
            if not reg.is_patient_already_registered(patient_details):
                prnt.prPurple("New patient - Starting registration")
                # mrno = reg.register_user(patient_details)
                # TODO: Handle the scenario when the registration HIS API fails
                # Get session ID for registration
                session_id = his_api.login_and_get_session_id(patient_details["hospital"])
                
                if session_id:
                    # Prepare registration payload
                    registration_payload = {
                        "gender": patient_details.get("gender", "Male"),
                        "patientName": patient_details.get("name", ""),
                        "dob": patient_details.get("dob", "01/01/2000"),
                        "emailId": patient_details.get("email", ""),
                        "siteId": his_api.SITE_IDS[patient_details["hospital"]],
                        "mobileNo": patient_details["phone"],
                    }
                    
                    # Call registration API
                    unique_reg_id = uuid.uuid4()
                    reg_filename = f"registration_{unique_reg_id}.pdf"
                    registration_result = his_api.call_register_user_api(
                        registration_payload, 
                        session_id,
                        filename=reg_filename
                    )

                    if registration_result and isinstance(registration_result, dict):
                        pdf_path = registration_result.get("pdf_path")
                        mrno = registration_result.get("mrno")
                        
                        if pdf_path and os.path.exists(pdf_path):
                            prnt.prGreen(f"Registration PDF saved at: {pdf_path}")
                            send_registration_pdf_on_wa(
                                pdf_path,
                                patient_details["phone"],
                                language
                            )
                        else:
                            prnt.prRed("No PDF file returned from registration response")
                        
                        if mrno:
                            prnt.prGreen(f"Received MRNO from registration: {mrno}")
                        else:
                            prnt.prRed("MRNO not found in registration response, fallback to reg.register_user()")
                            mrno = reg.register_user(patient_details)
                    else:
                        prnt.prRed("Failed to generate registration PDF")
                        mrno = reg.register_user(patient_details)
                        return DIFF_LANG_MSGS["internal_error"][language]

                else:
                    prnt.prRed("Failed to get session ID for registration")
                    mrno = reg.register_user(patient_details)
                    # return DIFF_LANG_MSGS["internal_error"][language] # Might use later
            else:
                prnt.prRed("A patient by this name and phone number already exists")
                return {"status": "ok"}, 200
        else:
            # already registered user
            mrno = patient_details["mrno"]

        prnt.prPurple("Trying to create invoice")
        response, status_code = create_and_send_invoice(
            mrno=mrno,
            amount=amount,
            payment_mode=1003507123,  # TODO (S): remove hard-coded value  ,  # Not DONE since payment method is going to be change
            location=patient_details["hospital"],
            phone_number=patient_details["phone"],
            language=language,
        )
        prnt.prLightPurple(f"Trying to create invoice {response} \n {status_code}")
        # TODO: Handle the scenario when the create invoice HIS API fails

        # sending 200 status so that webhook do not fire the event one it is done
        return response, 200

    return {"status": "ok"}, 200


def handle_failed_payment_link(data):
    """
    Send an appropriate failure message to the user when their payment fails due to any reason.
    """
    # TODO (S): Log the reason
    payment_entity = data["eventContent"]["payments"]
    patient_details = payment_entity["reference"]["paymentTags"][1]
    patient_details = json.loads(patient_details)
    language = patient_details["language"]
    # failure_resion = payment_entity["error_reason"]
    # prnt.prRed(f"Resion of payment failure : {failure_resion}")
    try:
        conversation_data = mg_db.get_user_conversation(patient_details["phone"])
    except Exception as e:
        print_and_log(f"Couldn't get user conversation: {e}")
    session_data = conversation_data["session_data"]
    payment_failed_message = DIFF_LANG_MSGS["payment_failed_message"][language]
    session_data["conversation"].append(
        {"user": "Tried payment", "bot": payment_failed_message}
    )
    mg_db.update_conversation(
        session_data=session_data, user_number=patient_details["phone"]
    )
    prnt.prLightGray(json.dumps(payment_entity))
    message_payload = wa_ut.create_text_message(
        patient_details["phone"], payment_failed_message
    )
    mg_db.update_session_field(
        user_number=patient_details["phone"],
        field_name="payment_status",
        field_value=False,
    )
    print_and_log(f"\nPayment failed of rupees {payment_entity['amount']}")
    wa_ut.send_message(message_payload)
    return {"status": "ok"}, 200


def handle_failed_payment(data):
    """
    Send an appropriate failure message to the user when their payment fails due to any reason.
    """
    return {"status": "ok"}, 200


def handle_zaakpaypay():
    """
    this function tracks the status of the payment
    either it is success of failed.
    """
    # payload_dict = request.form.to_dict()  # Convert form data to a dictionary
    # payload_dict["txnData"] = json.loads(payload_dict["txnData"])
    # print(data)
    # payload_str = request.data.decode("utf-8")
    data = request.get_json()
    print_and_log(f"\nTHIS IS KARIX RESPONSE {data} \n")
    print_and_log(f"\nWEBHOOK IS TRIGGERED \n {data}\n")
    try:
        # Process the webhook payload
        event = data.get("eventContent", {}).get("payments", {}).get("transaction", {})
        eventpending = (
            data.get("eventContent", {})
            .get("paymentStatus", {})
            .get("payUStatus", None)
        )
        print_and_log(f"\nTHIS IS KARIX RESPONSE event={event}, \n eventpending={eventpending}")
        # data = json.loads(data)

        if eventpending == "pending":
            print_and_log(f"inside status = pending")
            return jsonify({"status": "pending"}), 200

        if event.get("status", None) == "success":  # payment is successful
            print_and_log(f"inside status = success \n data={data}")
            response, status_code = handle_successful_payment(data)
            print_and_log(f"after handling successful payement: response = {response}, status_code={status_code}")
            return jsonify(response), status_code

        if event.get("status", None) == "failed":  # some issue with the payment link
            print_and_log(f"inside status = failed \n data = {data}")
            response, status_code = handle_failed_payment_link(data)
            print_and_log(f"after handling failed payement: response = {response}, status_code={status_code}")
            return jsonify(response), status_code

        # Sending 200 status so that if any other event occurs webhook does not retry to send same event again
        return (
            jsonify({"status": "ok"}),
            200,
        )

    except Exception as e:
        print(f"Error handling webhook: {e}")
        return jsonify({"error": str(e)}), 500


def create_invoice_payload(mrno: str, amount: int, location: str, phone_number, entity):
    method = "card"

    if method == "card":
        return {
            "mrno": mrno,
            "paidAmount": amount,
            "paymentMode": 16,
            "siteId": his_api.SITE_IDS[location],
            "ccNo": "6070936168228812",
            "ccexpiryDate": "01-11-2025",
        }
    elif method == "netbanking":
        return {}
    elif method == "wallet":
        return {
            "mrno": mrno,
            "paidAmount": amount,
            "paymentMode": 93502769,
            "siteId": 2,
            "phoneNo": his_api.SITE_IDS[location],
            "eWalletPaytmentType": 93503974,
        }

    elif method == "bank_transfer":
        return {
            "mrno": mrno,
            "paidAmount": amount,
            "paymentMode": 2000,
            "siteId": 2,
            "bankName": "HDFC",
            "transferDate": "05-01-2023",
        }
    elif method == "UPI":
        return {
            "mrno": mrno,
            "paidAmount": amount,
            "paymentMode": 1003507123,
            "siteId": his_api.SITE_IDS[location],
            "phoneNo": phone_number,
        }
