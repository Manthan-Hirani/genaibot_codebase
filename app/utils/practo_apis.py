import os
import sys
import logging
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import hashlib
import json
from dotenv import load_dotenv
import app.utils.utils as ut
import app.utils.print_utils as prnt
import requests
from app.src.logger import print_and_log
from zoneinfo import ZoneInfo


load_dotenv()


STAGING_KEY = os.getenv("PRACTO_STAGING_KEY")
STAGING_SALT = os.getenv("PRACTO_STAGING_SALT")
PROD_KEY = os.getenv("PRACTO_PROD_KEY")
PROD_SALT = os.getenv("PRACTO_PROD_SALT")
base_url = os.getenv("PRACTO_URL")

MODE = "prod"  # "staging" or "prod"
KEY = STAGING_KEY if MODE == "staging" else PROD_KEY
SALT = STAGING_SALT if MODE == "staging" else PROD_SALT
prnt.prYellow(f"Using {MODE} APIs for Practo")


def generate_signature(*params):

    data = "|".join([KEY, *[param for param in params if param is not None], SALT])
    # print_and_log(data)
    return hashlib.sha512((data).encode()).hexdigest()


def generate_headers(signature):
    return {
        "Content-type": "application/json",
        "key": KEY,
        "signature": signature,
    }


def call_qikwell_api(
    url: str,
    signature: str,
    params: dict = None,
    api_name: str = "Not passed",
    payload: dict = None,
    request_type: str = None,
) -> dict | None:
    prnt.prPurple(f"\nCalling {api_name} Practo API")

    headers = generate_headers(signature)

    prnt.prLightPurple(f"HEADERS : {headers}")
    prnt.prLightPurple(f"PAYLOAD:{json.dumps(payload, indent=2)}")
    prnt.prLightPurple(f"PARAMS: {json.dumps(params, indent=2)}")
    response = None
    try:
        if params or request_type == "get":

            response = requests.get(
                f"{base_url}{url}",
                json=payload,
                headers=headers,
                params=params,
                timeout=10,
            )
            # response.raise_for_status()
        elif payload:
            # print_and_log(
            #     f"\nURL: {base_url}{url}\nHEADERS: \n{json.dumps(headers, indent=2)},

            response = requests.post(
                f"{base_url}{url}", json=payload, headers=headers, timeout=10
            )
            # response.raise_for_status()
    # except requests.Timeout:
    #     prnt.prRed(f"{api_name}: Timeout")
    #     return {"status": "error", "message": "Request timed out"}, 408
    # except requests.RequestException as e:
    #     prnt.prRed(f"Request failed due to: {e}")
    #     return {"status": "error", "message": f"{api_name}: {e}"}
    except Exception as e:
        prnt.prRed(f"Request failed due to: {e}")
        # return {"status": "error", "message": f"{api_name}: {e}"}
        return None

    if not response:
        prnt.prRed(f"Null response received for {api_name}\nResponse : {response.text}")
        return response

    response = response.json()
    if api_name in ["available_slots", "doctors_list"]:
        prnt.prGreen("\nPRACTO API RESPONSE was received.")
    else:
        prnt.prGreen(f"\nPRACTO API RESPONSE IS:\n{json.dumps(response, indent=2)}")
    # logging.info(f"\nPRACTO API RESPONSE IS:\n{json.dumps(response, indent=2)}")

    # if (
    #     isinstance(response.get("status"), dict)
    #     and response["status"].get("response_code", None) != 200
    # ) or response.get("status") == 0:
    #     prnt.prRed(f"Practo API {api_name} request failed: {response['status']}")
    #     # TODO (M): still the response should be returned to take an action based on the error message?
    # else:
    return response


def call_doctors_list_api(doctor_name: str = None, speciality_code: str = None):
    signature = generate_signature(doctor_name)

    params = {
        "query_string": doctor_name,
        "speciality_code": speciality_code,
    }

    return call_qikwell_api(
        url="/api/v1/doctors/list",
        signature=signature,
        params=params,
        api_name="doctors_list",
    )


def call_available_slots_api(doctor_id, start_date, no_of_days=1, clinic_id=None):
    start_date = ut.convert_to_iso8601_with_timezone(start_date)
    signature = generate_signature(doctor_id)

    params = {
        "doctor_id": doctor_id,
        "start_date": start_date,
        "no_of_days": no_of_days,
        "clinic_id": clinic_id,
    }

    return call_qikwell_api(
        url="/api/v1/appointments/availableSlots",
        signature=signature,
        params=params,
        api_name="available_slots",
    )


def call_create_appointment_api(appointment_details):
    """
    appointment_details should have :
    Example :-
    patient_name : `Mr.Nithin Kumar` (required, string)
    patient_email : `kv.nithin.90@gmail.com` (required, string)
    patient_mobile : `9035380643` (required, string)
    patient_mobile_country_code : `+91` (required, string)
    patient_registration_number : `TEST` (optional, string)
    patient_age : `26` (optional, string)
    patient_gender : `Male` (optional, string)
    appointment_slot_id : `0f093d03-d494-4f22-bad4-5927ec127e2b` (required, string)
    appointment_procedure_id : `54750c49-288c-4382-97da-c01aaf387685` (required, string)
    appointment_source : `100` (required, string)
    appointment_time : `2017-03-28T14:20:00.000+00:00` (required, string)
    appointment_type : `N` (required, string)
    first_timer : 0 (required, number)
    """

    signature = generate_signature(
        appointment_details["appointment_time"],
        appointment_details["patient_mobile"],
        appointment_details["patient_name"],
    )

    return call_qikwell_api(
        url="/api/v3/appointments/create_appointment",
        signature=signature,
        api_name="create_appointment",
        payload=appointment_details,
    )


def call_reschedule_appointment_api(reschedule_details):
    """
    reschedule_appointment_details should have :
    Example :-
    original_appointment_id : `293ab3af-3a0f-4f78-a2b3-e7f0a7b30454`(required, string)
    patient_mobile : `9035380643` (required, string)
    appointment_slot_id : `0f093d03-d494-4f22-bad4-5927ec127e2b` (required, string)
    appointment_procedure_id : `54750c49-288c-4382-97da-c01aaf387685` (required, string)
    appointment_source : `100` (required, string)
    appointment_time : `2017-03-24T18:59:00.000+00:00` (required, string)
    appointment_type : `N` (required, string)
    first_timer : 0 (required, number)

    """
    signature = generate_signature(
        reschedule_details["original_appointment_id"],
        reschedule_details["appointment_time"],
    )

    return call_qikwell_api(
        url="/api/v3/appointments/reschedule_appointment",
        signature=signature,
        api_name="reschedule_appointment",
        payload=reschedule_details,
    )


def call_cancel_appointment_api(cancel_details):
    """
    cancel_details should have:
    Example:
    id: `293ab3af-3a0f-4f78-a2b3-e7f0a7b30454` (required, string)
    mobile: `9035380643` (required, string)
    reason: "Cancelled By Patient" (required, string, should always be this value)
    source: `1` (required, integer)
    """

    # Ensure reason is always "Cancelled By Patient"
    cancel_details["reason"] = "Cancelled By Patient"
    cancel_details["source"] = 888

    signature = generate_signature(
        cancel_details["appointment_id"], cancel_details["mobile"]
    )

    return call_qikwell_api(
        url="/api/v1/appointments/cancel_appointment",
        signature=signature,
        api_name="cancel_appointment",
        payload=cancel_details,
    )


def call_doctors_specialties_api(doctor_name: str = None, speciality_code: str = None):
    # TODO: This is not being used anywhere. Do we need to keep it?
    signature = generate_signature(doctor_name, speciality_code)

    params = {
        "query_string": doctor_name,
        "speciality_code": speciality_code,
    }

    data = call_qikwell_api(
        url="/api/v1/doctors/specialties",
        signature=signature,
        params=params,
        api_name="doctors_specialties",
    )

    # Extract and filter active specialities
    active_specialties = []
    if "body" in data and "specialities" in data["body"]:
        specialities = data["body"]["specialities"]
        active_specialties = [
            item for item in specialities if item.get("active") is True
        ]

    with open("practo_mappings.py", "w") as file:
        file.write("SPECIALITIES = [\n")
        for item in active_specialties:
            file.write("    {\n")
            for keys, value in item.items():
                file.write(f"        {repr(keys)}: {repr(value)},\n")
            file.write("    },\n")
        file.write("]\n")

        prnt.prGreen("Filtered specialities saved to mappings.py")


def call_fetch_appointments_api(date_since):
    print_and_log(f"Fetching appts for 24 hrs from: {date_since}")
    date_since = ut.convert_to_iso8601_with_timezone(date_since)
    signature = generate_signature(date_since)

    payload = {
        "since": date_since,
        # "page": 1
    }

    response = call_qikwell_api(
        url="/api/v1/appointments/sync_appointments",
        signature=signature,
        api_name="fetch_appointments",
        payload=payload,
    )

    # if response.get("status", "") == "error":
    # prnt.prRed(f"Exception while fetching appointments: {response.get('message')}")
    # return None

    # if not response:
    # TODO (M): temporarily hard-coding the response. Remove before deployment.
    # return APPTS

    return response


def call_fetch_appointments_by_number_api(patient_phone, date_since):
    print_and_log(f"Fetching appts : {date_since}")
    date_since = ut.convert_to_iso8601_with_timezone(date_since)

    # Define Asia/Kolkata timezone
    kolkata_tz = ZoneInfo("Asia/Kolkata")

    # Convert to datetime object
    dt = datetime.fromisoformat(date_since).replace(tzinfo=kolkata_tz)
    new_dt = dt - timedelta(weeks=12)
    # Convert back to ISO format
    new_timestamp = new_dt.isoformat()

    signature = generate_signature(patient_phone)
    # print_and_log(signature)
    print_and_log(
        f"The time in current timezone : \nnew_timestamp: {new_timestamp}\nnew_dt : {new_dt}\ndt : {dt}"
    )
    payload = {
        "start_time": new_timestamp,
        "patient_phone": patient_phone,
        "end_time": None,
    }

    response = call_qikwell_api(
        url="/api/v3/appointments/history",
        signature=signature,
        api_name="fetch_appointments_by_number",
        payload=payload,
        request_type="get",
    )

    return response


if __name__ == "__main__":
    # print_and_log(search_doctors(doctor_name=None, speciality_code="24"))
    # get_specialties_mapping()

    # call_doctors_specialties_api()
    # doctor_name="Aruna Kalra", speciality_code="Obstetrics And Gynaecology")

    # Example usage
    # clinic_id_to_search = '0b3edc1e-ebe2-4d80-b994-b48d6fd592c8'
    # specialty_to_search = 'ENT'

    # filtered_specialties = get_speciality_code_by_speciality_name(clinic_id_to_search, specialty_to_search)
    # print_and_log(filtered_specialties)

    # res = call_available_slots_api(
    #     "f92a7190-f60c-11e4-a5b6-22000b13063d",
    #     "2024-12-31",
    #     1,
    #     "962973a4-1590-4ec6-b83e-0966accb6db2",
    # )

    date_since = "2025-01-06"
    # print_and_log(json.dumps(call_fetch_appointments_api(date_since), indent=2))

    # payload = {
    #     "patient_name": "Neha Yadav",
    #     "patient_mobile_country_code": "+91",
    #     "patient_mobile": "8448971139",
    #     "appointment_slot_id": "690e0588-db42-4471-9e8b-5c62f0947fd7",
    #     "appointment_procedure_id": "f103cdd6-7ce6-432d-94a3-11f93d63284e",
    #     "appointment_source": "10",
    #     "appointment_time": "2025-01-16T11:00:00.000+00:00",
    #     "appointment_type": "N",
    #     "first_timer": 0,
    # }
    # print_and_log(json.dumps(call_create_appointment_api(payload), indent=2))
    cancel = {
        "appointment_id": "54b38d37-b414-4f96-91da-c7d6f1c6f2a8",
        "mobile": "6374138668",
    }
    call_cancel_appointment_api(cancel)
    print_and_log(call_cancel_appointment_api(cancel))
