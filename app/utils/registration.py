import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.print_utils as prnt
import app.utils.utils as ut
import app.constants.my_dataclasses as dc
from app.constants.language_mapping import DIFF_LANG_MSGS
import app.utils.his_apis as his_api
import app.utils.appt_utils as aut
import json
import re

import app.utils.whatsapp_utils as whatsapp_utils
import app.utils.db_utils as db_ut


REGISTRATION_FEE = int(os.getenv("REGISTRATION_FEE", 0))

# def verify_patient_registration_for_payment(arguments: dict) -> dict | str:
#     """
#     Before a user can pay for an appointment that had been booked earlied or was just rescheduled by them, check whether the patient is registered or not. If not, then share the registration form before the payment link; otherwise the payment link directly.
#     """
#     prnt.prPurple(
#         "Checking if the user for whom payment is being made is already registered"
#     )

#     patient_number = arguments.get("patient_number")
#     patient_name = arguments.get("patient_name")
#     language = arguments.get("language", "English")

#     # TODO : update default value for prod
#     hospital = arguments.get("hospital_name")
#     # if hospital == "demo":
#     #     hospital = "gurgaon"
#     print(f"this is the hospital {hospital}")

#     if not patient_number or not patient_name:
#         prnt.prRed("Missing required patient details: 'phone' or 'name'")
#         return (
#             DIFF_LANG_MSGS["internal_error"][language] 
#         )

#     # Get session ID
#     session_id = his_api.login_and_get_session_id(hospital)
#     prnt.prGreen(f"\nsession_id: {session_id}\npatient_details: {arguments}")

#     # Call HIS API
#     response = his_api.call_get_user_info_api(patient_number, session_id)
#     prnt.prPurple(f"Response type from HIS API: {type(response)}")

#     # Validate response
#     if not response:
#         prnt.prRed("No response from HIS API")
#         return DIFF_LANG_MSGS["internal_error"][language] 

#     try:
#         response_data = response.json()
#     except Exception as e:
#         prnt.prRed(f"Failed to parse JSON response: {e}")
#         return (
#             DIFF_LANG_MSGS["internal_error"][language]
#         )

#     prnt.prLightPurple(json.dumps(response_data, indent=2))

#     registered_patients = response_data.get("data", {}).get("patient")

    # if registered_patients is None:
    #     prnt.prRed("Incorrect format of HIS API response")
    #     return (
    #         DIFF_LANG_MSGS["internal_error"][language]
    #     )

#     patient_name_without_title = ut.remove_title_from_name(patient_name)
#     mrno = None  # Initialize MRNO variable
#     matched_patient = None

#     for patient in registered_patients:
#         patient_his_name = patient.get("PatientName", "")
#         if not patient_his_name:
#             continue  # Skip invalid entries
        
#         normalized_his_name = ut.remove_title_from_name(patient_his_name).strip().lower()
#         normalized_input_name = patient_name_without_title.strip().lower()

#         if normalized_his_name in normalized_input_name or normalized_input_name in normalized_his_name:
#             mrno = patient.get("MRNO")
#             matched_patient = patient
        
#         # if ut.remove_title_from_name(patient_his_name) == patient_name_without_title:
#         #     # Found the patient to be already registered
#         #     mrno = patient.get("MRNO")
#         #     matched_patient = patient
    
#     if matched_patient:
#             if mrno:
#                 prnt.prYellow(f"Patient {patient_name} is registered -> Send registration form first")
#                 payment_details = {
#                     "amount": arguments.get("amount", ""),
#                     "registration_fee":0,
#                     "hospital_name": hospital,
#                     "language": language,
#                     "mrno": mrno,
#                     "patient_name": patient_name,
#                     "patient_number": patient_number,
#                 }
#                 return aut.send_to_payment_gateway(payment_details)
# #            else:# if mrno is not detected then Rs 250 charge for registration form fee
# #                original_amount = int(arguments.get("amount", 0))
# #                total_amount_with_reg_fee = original_amount + REGISTRATION_FEE
# #
# #                arguments["amount"] = total_amount_with_reg_fee
# #                arguments["doctor_fee"] = original_amount
# #                arguments["registration_charge"] = REGISTRATION_FEE
# #                arguments["mrno"] = None  # Mark as new patient
# #
# #                prnt.prGreen(
# #                    f"New patient detected. Original amount: ₹{original_amount}, "
# #                    f"Registration fee: ₹{REGISTRATION_FEE}, Total: ₹{total_amount_with_reg_fee}"
# #                )
# #                return aut.send_new_user_to_payment_gateway(arguments)

#     # Found the patient to be unregistered with this phone number
#     # return "I'll need a few details to register the new patient"
#     else:
#         # No matching patient -> This is a future unregistered patient flow
#         prnt.prYellow(f"Patient {patient_name} is NOT registered -> Send registration form first")
#         amount = int(arguments.get("amount", 0))
        
        # payment_details = {
        #     "amount": amount,
        #     "registration_fee": REGISTRATION_FEE,
        #     "hospital_name": hospital,
        #     "language": language,
        #     "patient_name": patient_name,
        #     "patient_number": patient_number,
        # }
        # prnt.prGreen(
        #             f"New patient detected. Original amount: ₹{amount}, "
        #             f"Registration fee: ₹{REGISTRATION_FEE}, Total: ₹{amount+REGISTRATION_FEE}"
        #     )

        # db_ut.update_session_field(patient_number, "is_registered", False)

        # payment_details["registration_fee"] = REGISTRATION_FEE
        # #payment_details["total_amount"] = amount + REGISTRATION_FEE
        # payment_details["mrno"] = None
        # db_ut.update_session_field(patient_number, "is_registered", False)
        # return aut.send_new_user_to_payment_gateway(payment_details)


def verify_patient_registration_for_payment(arguments: dict) -> dict | str:
    """
    Checks if the patient is registered. If not, prompts for registration form.
    """
    prnt.prPurple("Checking if the user for whom payment is being made is already registered")

    patient_number = arguments.get("patient_number")
    patient_name = arguments.get("patient_name")
    language = arguments.get("language", "English")
    hospital = arguments.get("hospital_name")

    if not patient_number or not patient_name:
        prnt.prRed("Missing required patient details: 'phone' or 'name'")
        return DIFF_LANG_MSGS["internal_error"][language]

    # Get session ID
    session_id = his_api.login_and_get_session_id(hospital)
    prnt.prGreen(f"\nsession_id: {session_id}\npatient_details: {arguments}")

    # Call HIS API
    response = his_api.call_get_user_info_api(patient_number, session_id)
    prnt.prPurple(f"Response type from HIS API: {type(response)}")

    if not response:
        prnt.prRed("No response from HIS API")
        return DIFF_LANG_MSGS["internal_error"][language]

    try:
        response_data = response.json()
    except Exception as e:
        prnt.prRed(f"Failed to parse JSON response: {e}")
        return ( 
                DIFF_LANG_MSGS["internal_error"][language]
        )
        
    # prnt.prLightPurple(json.dumps(response_data, indent=2))
    
    registered_patients = response_data.get("data", {}).get("patient")
    
    if registered_patients is None:
        prnt.prRed("Incorrect format of HIS API response")
        return (
            DIFF_LANG_MSGS["internal_error"][language]
        )
    
    patient_name_normalized = ut.remove_title_from_name(patient_name).lower().strip()
    mrno = None
    matched_patient = None

    if registered_patients:
        for patient in registered_patients:
            his_name_normalized = ut.remove_title_from_name(patient.get("PatientName", "")).lower().strip()
            if his_name_normalized == patient_name_normalized:
                mrno = patient.get("MRNO")
                matched_patient = patient
                break

    if matched_patient and mrno:
        amount = int(arguments.get("amount", 0))
        payment_details = {
            "amount": amount,
            "registration_fee": REGISTRATION_FEE,
            "hospital_name": hospital,
            "language": language,
            "mrno": mrno,
            "patient_name": patient_name,
            "patient_number": patient_number,
        }
        db_ut.update_session_field(patient_number, "is_registered", True)
        return aut.send_to_payment_gateway(payment_details)
    else:
        db_ut.update_session_field(patient_number, "is_registered", False)
        # --- Fetch history for registration form ---
        from app.utils.db_utils import get_user_past_conversation
        history_data = get_user_past_conversation(patient_number)
        history = history_data.get("session_data", {}).get("history", [])
        # --- Call create_registration_form and return its output ---
        from app.utils.llm_utils import create_registration_form
        registration_form_payload = create_registration_form(
            user_number=patient_number,
            history=history,
            language=language,
        )
        return registration_form_payload

def check_registration_status(arguments: dict) -> dict:
    """
    Checks if the patient is registered or not.
    """
    
    prnt.prPurple("Checking if the patient is already registered or not.")

    # patient_number = arguments.get("patient_number")
    patient_number = ut.strip_phone_country_code(arguments["patient_number"])
    patient_name = arguments.get("patient_name")
    language = arguments.get("language", "English")
    hospital = arguments.get("hospital_name")

    if not patient_number or not patient_name:
        prnt.prRed("Missing required patient details: 'phone' or 'name'")
        return DIFF_LANG_MSGS["internal_error"][language]

    # Get session ID
    session_id = his_api.login_and_get_session_id(hospital)
    prnt.prGreen(f"\nsession_id: {session_id}\npatient_details: {arguments}")

    # Call HIS API
    response = his_api.call_get_user_info_api(patient_number, session_id)
    prnt.prPurple(f"Response type from HIS API: {type(response)}")

    if not response:
        prnt.prRed("No response from HIS API")
        return DIFF_LANG_MSGS["internal_error"][language]

    try:
        response_data = response.json()
    except Exception as e:
        prnt.prRed(f"Failed to parse JSON response: {e}")
        return ( 
                DIFF_LANG_MSGS["internal_error"][language]
        )
        
    patients = response_data.get("data", {}).get("patient")
    if not patients:
        return {"is_registered": False, "mrno": None, "status": "success"}
    
    # Compare names
    user_name_norm = ut.remove_title_from_name(patient_name).lower().strip()

    for p in patients:
        his_name = ut.remove_title_from_name(p.get("PatientName", "")).lower().strip()
        if his_name == user_name_norm:
            return {
                "is_registered": True,
                "mrno": p.get("MRNO"),
                "status": "success"
            }

    return {"is_registered": False, "mrno": None, "status": "success"}

def proceed_payment_for_new_user(arguments: dict) -> dict | str:
    """
    After registration form is filled, call payment gateway for new user.
    """
    patient_number = arguments.get("patient_number")
    patient_name = arguments.get("patient_name")
    language = arguments.get("language", "English")
    hospital = arguments.get("hospital_name")
    amount = int(arguments.get("amount", 0))
    dob=arguments.get("dob")
    gender=arguments.get("gender")
    address=arguments.get("address") 
    doctor_name = arguments.get("doctor_name")
    
    payment_details = {
            "amount": amount,
            "registration_fee": REGISTRATION_FEE,
            "hospital_name": hospital,
            "language": language,
            "patient_name": patient_name,
            "patient_number": patient_number,
            "dob":dob,
            "gender":gender,
            "address":address,
            "doctor_name": doctor_name,
        }
    prnt.prGreen(
                    f"New patient detected. Original amount: ₹{amount}, "
                    f"Registration fee: ₹{REGISTRATION_FEE}, Total: ₹{amount+REGISTRATION_FEE}"
            )

    # db_ut.update_session_field(patient_number, "is_registered", False)

    payment_details["registration_fee"] = REGISTRATION_FEE
    #payment_details["total_amount"] = amount + REGISTRATION_FEE
    payment_details["mrno"] = None
    db_ut.update_session_field(patient_number, "is_registered", False)
    return aut.send_new_user_to_payment_gateway(payment_details)


def register_user(patient_details: dc.Patient) -> str | None:
    """
    Register a new user at the specified hospital

    Returns the MR number of the new patient if registration is successful, None otherwise
    """
    prnt.prPurple(f"Trying to register new user\n{patient_details}")
    hospital = patient_details.get("hospital", "")
    session_id = his_api.login_and_get_session_id(hospital)
    language = patient_details.get("language", "English")
    # TODO : Need to handle if there is no session_id
    prnt.prGreen(f"\nsession_id: {session_id}\npatient_details: {patient_details} ")

    if session_id:
        registration_details = {
            "gender": patient_details["gender"],
            "patientName": patient_details["name"],
            "dob": patient_details["dob"],
            # "emailId": patient_details["email"],
            "siteId": his_api.SITE_IDS[hospital],
            "mobileNo": patient_details["phone"],
        }

        response = his_api.call_register_user_api(
            payload=registration_details, session_id=session_id
        )

        if not response:
            prnt.prRed("No response from HIS API")
            return (
                DIFF_LANG_MSGS["internal_error"][language]
            )

        # response = response.json()
        try:
            response = response.json()
        except Exception as e:
            prnt.prRed(f"[register_user] JSON parsing failed: {e}")
            return DIFF_LANG_MSGS["internal_error"][language]


        if response.get("meta", {}).get("message") == "success":
            # Get the newly-created unique MRN
            return response.get("data", {}).get("mrn")

        prnt.prRed("Failed to register the new user")
        prnt.prYellow(f"Full Response: {response}")
    else:
        prnt.prRed("Failed to get session_id from HIS API while registering user")
        return (
            DIFF_LANG_MSGS["internal_error"][language]
        )

    # return DIFF_LANG_MSGS["internal_error"][language]

def check_patient_registration(arguments: dict) -> dict | str:
    """
    Get the list of patients registered against the phone number provided.
    """
    # prnt.prPurple("Checking for patients registered with this number")

    hospital_name = arguments.get("hospital_name", "")
    patient_number = arguments.get("patient_number")
    purpose = arguments.get("purpose")
    language = arguments.get("language", "English")

    all_hospitals_to_search = ["delhi", "gurgaon"]
    if hospital_name in all_hospitals_to_search:
        # search only the hospital mentioned by the user
        all_hospitals_to_search = [hospital_name]
    # elif hospital_name in ["demo", "other"]:
    #     # TODO (M): this hard-coding is only for testing till we are working with demo hospital. Add exception handling.
    #     all_hospitals_to_search = ["gurgaon"]
    # else search both hospitals for this number's registration

    response = None
    for h_name in all_hospitals_to_search:
        session_id = his_api.login_and_get_session_id(h_name)
        if not session_id:
            prnt.prRed("Trouble connecting with HIS API and getting session_id")
            return (
                DIFF_LANG_MSGS["internal_error"][language]
            )
        else:
            response = his_api.call_get_user_info_api(
                ut.strip_phone_country_code(patient_number), session_id
            )
            #print(f"Response type from HIS API: {type(response)}")
            if response:
                response = response.json()

            prnt.prLightPurple(json.dumps(response, indent=2))

        patients_details = None
        if response.get("data", {}).get("patient"):
            patients_details = response["data"][
                "patient"
            ]  # list of registered patients
            break

    if not patients_details:
        if purpose == "new_appointment_booking":
            return DIFF_LANG_MSGS["register_new_patient"][language]
        else:
            return DIFF_LANG_MSGS["no_registered_patients"][language]

    # prnt.prLightPurple(f"\nPatients' Details:\n{patients_details}")

    registered_patients = [
        {
            "name": p["PatientName"],
            "mrno": "MR Number: " + p["MRNO"],
        }
        for p in patients_details
    ]

    if purpose == "new_appointment_booking":
        # add the New Patient option to the list of registered patients
        registered_patients.append(
            {
                "name": "New Patient",
                "mrno": "",
            }
        )

    body_text = DIFF_LANG_MSGS["choose_a_patient"][language]
    return {
        "type": "patients_list",
        "body_text": body_text,
        "options_heading": "Registered Patients",
        "options": registered_patients,
        "option_title_field": "name",
        "option_description_field": "mrno",
    }


def fetch_all_mrno_with_hospital_names(patient_number: str, language: str = "English") -> dict | str:
    """
    Fetch all MRNO numbers with their corresponding hospital names for a given patient number.
    
    Args:
        patient_number (str): The patient's phone number
        language (str): Language for response messages (default: "English")
    
    Returns:
        dict: Contains patient details with MRNO and hospital information
        str: Error message if no patients found or API error
    """
    prnt.prPurple(f"Fetching all MRNO numbers with hospital names for: {patient_number}")
    
    # Handle case where patient_number might be passed as dict from arguments
    if isinstance(patient_number, dict):
        patient_number = patient_number.get("patient_number") or patient_number.get("phone", "")
    
    # Validate patient_number
    if not patient_number or not isinstance(patient_number, str):
        prnt.prRed("Invalid or missing patient number")
        return DIFF_LANG_MSGS.get("internal_error", {}).get(language, "Internal error occurred")
    # If patient_number starts with '+' or is 12 digits, strip to last 10 digits
    
    if isinstance(patient_number, str):
        if patient_number.startswith("+") or len(patient_number) == 12:
            patient_number = re.sub(r"\D", "", patient_number)[-10:]
    all_hospitals = ["delhi", "gurgaon"]
    all_patients_with_hospitals = []
    
    for hospital_name in all_hospitals:
        prnt.prGreen(f"Searching in hospital: {hospital_name}")
        
        # Get session ID for the hospital
        session_id = his_api.login_and_get_session_id(hospital_name)
        if not session_id:
            prnt.prRed(f"Trouble connecting with HIS API for {hospital_name}")
            continue
        
        # Call HIS API to get patient info
        response = his_api.call_get_user_info_api(
            ut.strip_phone_country_code(patient_number), session_id
        )
        
        if not response:
            prnt.prYellow(f"No response from HIS API for {hospital_name}")
            continue
        
        try:
            response_data = response.json()
            prnt.prLightPurple(f"Response from {hospital_name}: {json.dumps(response_data, indent=2)}")
            
            patients_details = response_data.get("data", {}).get("patient")
            
            if patients_details:
                # Add hospital name to each patient record
                for patient in patients_details:
                    patient_with_hospital = {
                        "name": patient["PatientName"],
                        "mrno": patient["MRNO"],
                        "hospital_name": hospital_name,
                        "hospital_display": hospital_name.capitalize(),
                        "mrno_display": f"MR Number: {patient['MRNO']}"
                    }
                    all_patients_with_hospitals.append(patient_with_hospital)
                    
                prnt.prGreen(f"Found {len(patients_details)} patient(s) in {hospital_name}")
            else:
                prnt.prYellow(f"No patients found in {hospital_name}")
                
        except Exception as e:
            prnt.prRed(f"Error parsing response from {hospital_name}: {e}")
            continue
    
    # Check if any patients were found across all hospitals
    if not all_patients_with_hospitals:
        return DIFF_LANG_MSGS.get("no_registered_patients", {}).get(language, "No registered patients found")
    
    # Return structured response
    body_text = DIFF_LANG_MSGS.get("choose_a_patient", {}).get(language, "Choose a patient:")
    
    return {
        "type": "patients_list_with_hospital",
        "body_text": body_text,
        "options_heading": "All Registered Patients Across Hospitals",
        "options": all_patients_with_hospitals,
        "option_title_field": "name",
        "option_description_field": "mrno_display",
        "option_hospital_field": "hospital_display",
        "total_patients": len(all_patients_with_hospitals),
        "hospitals_searched": all_hospitals
    }

def is_patient_already_registered(patient_details):
    # TODO: Remove this function for prod?
    prnt.prPurple(
        f"Checking if the user being registered already exists\n{patient_details}"
    )
    # TODO : update default value for prod
    hospital = patient_details.get("hospital", "gurgaon")
    # if hospital == "demo":
    #     hospital = "gurgaon"
    print(f"this is the hospital {hospital}")
    session_id = his_api.login_and_get_session_id(hospital)
    prnt.prGreen(f"\nsession_id: {session_id}\npatient_details: {patient_details} ")

    patient_number = patient_details["phone"]
    patient_name = patient_details["name"]

    response = his_api.call_get_user_info_api(patient_number, session_id)
    #print(f"Response type from HIS API: {type(response)}")

    patients_details = None
    if response:
        response = response.json()
        prnt.prLightPurple(json.dumps(response, indent=2))
        patients_details = response.get("data", {}).get("patient")

    if patients_details:
        formatted_name = (
            re.sub(
                r"^(Mr\.?\s*|Mrs\.?\s*)", "", patient_name.strip(), flags=re.IGNORECASE
            )
            .strip()
            .capitalize()
        )
        return any(
            re.sub(
                r"^(Mr\.?\s*|Mrs\.?\s*)",
                "",
                patient.get("PatientName", "").strip(),
                flags=re.IGNORECASE,
            )
            .strip()
            .capitalize()
            == formatted_name
            for patient in patients_details
        )

    return False
