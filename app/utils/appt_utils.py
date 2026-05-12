import sys
import os
import re 

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from rapidfuzz import process, fuzz

from app.utils.practo_apis import (
    call_doctors_list_api,
    call_available_slots_api,
    call_create_appointment_api,
    call_reschedule_appointment_api,
    call_cancel_appointment_api,
    call_fetch_appointments_by_number_api,
)
import app.utils.print_utils as prnt
import app.utils.utils as ut
import app.constants.my_dataclasses as dc
from app.constants.hospitals import SPECIALITIES, ALT_SPECIALTY_NAME, ALT_DOCTOR_NAME
from app.constants.language_mapping import DIFF_LANG_MSGS
import app.utils.llm_utils as llm_ut
from app.constants import prompts
from app.src.logger import print_and_log
import app.utils.registration as reg
import app.utils.db_utils as db_ut
import app.utils.his_apis as his_api

import json
from rapidfuzz import process, fuzz
import time
import dataclasses
from datetime import datetime, date
import re
from zoneinfo import ZoneInfo


MAX_ALTERNATIVE_SLOT_DAYS = int(os.getenv("MAX_ALTERNATIVE_SLOT_DAYS",30))  # Configurable: how many days ahead to search for alternatives
REGISTRATION_FEE = int(os.getenv("REGISTRATION_FEE", 0))

def find_nearest_available_slot(
    doctor_name,
    hospital_name,
    start_date,
    preferred_time="08:00 - 21:00",
    language="English",
    filter_available=True,
    max_days=MAX_ALTERNATIVE_SLOT_DAYS,
    search_backward=False,
):
    """
    Search for the next available slot for the doctor at the hospital, starting from start_date, up to max_days.
    Returns a dict with both forward and backward slots if any are found, or None if no slots are found at all.
    """
    from datetime import datetime, timedelta
    import app.utils.utils as ut  # Make sure this import is present at the top

    # Always extract just the date part for date math
    if "T" in start_date:
        date_part = start_date.split("T")[0]
    else:
        date_part = start_date

    date_obj = datetime.strptime(date_part, "%Y-%m-%d")
    today_obj = datetime.strptime(ut.get_current_date().split("T")[0], "%Y-%m-%d")

    # Forward search (always happens)
    forward_slot = None
    for offset in range(1, max_days):
        next_date = (datetime.strptime(date_part, "%Y-%m-%d") + timedelta(days=offset)).strftime("%Y-%m-%d")
        # Convert to ISO format for API consistency
        next_date_iso = ut.convert_to_iso8601_with_timezone(next_date)
        slots = find_slots_by_docname(
            doctor_name=doctor_name,
            hospital_name=hospital_name,
            start_date=next_date_iso,  # Use ISO format
            preferred_time="08:00 - 21:00",  # Search all times for alternatives
            no_of_days=1,
            language=language,
            filter_available=filter_available,
        )
        if slots and slots[0] and len(slots[0]) > 0:
            forward_slot = slots[0]  # {"date": ...}
            break

    # Backward search (only if search_backward=True)
    backward_slot = None
    if search_backward:
        for offset in range(1, max_days):
            prev_date_obj = date_obj - timedelta(days=offset)
            if prev_date_obj < today_obj:
                break  # Don't go before today
            prev_date = prev_date_obj.strftime("%Y-%m-%d")
            prev_date_iso = ut.convert_to_iso8601_with_timezone(prev_date)
            slots = find_slots_by_docname(
                doctor_name=doctor_name,
                hospital_name=hospital_name,
                start_date=prev_date_iso,
                preferred_time="08:00 - 21:00",
                no_of_days=1,
                language=language,
                filter_available=filter_available,
            )
            if slots and slots[0] and len(slots[0]) > 0:
                backward_slot = slots[0]
                break

    # Return None if no slots found at all (preserves original behavior)
    if not forward_slot and not backward_slot:
        return None
    
    # Return dictionary with both slots if at least one is found
    return {"forward": forward_slot, "backward": backward_slot}

# def get_matching_doctors_by_name(doctor_name: str, threshold: int = 70) -> list | None:
#     """
#     Given a doctor's name, find the closest matches from Practo.

#     Returns a list of matching doctors with their metadata like doctor_id, clinics, speciality, image, etc.
#     """
#     prnt.prPurple(f"\nFinding doctors by name: {doctor_name}")

#     practo_response = call_doctors_list_api(doctor_name)

#     if not practo_response:
#         # null response received => something went wrong while calling the API
#         return None

#     active_doctors = []
#     doctor_list = practo_response["body"]["doctors"]  # List of doctors from Practo API
#     if not doctor_list:
#         # No matching doctors found
#         prnt.prLightPurple("No matching doctors returned by the API")
#         return []

#     active_doctors = [d for d in doctor_list if d["active"]]
#     prnt.prLightPurple(
#         f"Found {len(doctor_list)} doctors, out of which {len(active_doctors)} are active.\n{[d['name'] for d in active_doctors]}"
#     )

#     # Extract the doctor names for fuzzy matching
#     doctor_names = [doc["name"] for doc in active_doctors]

#     # Use RapidFuzz to find matches with a score above the threshold
#     matches = process.extract(
#         query=doctor_name,
#         choices=doctor_names,
#         scorer=fuzz.partial_ratio,
#         score_cutoff=threshold,
#     )

#     # Get the matched doctors' metadata
#     matched_doctors = [
#         active_doctors[doctor_names.index(match[0])] for match in matches
#     ]
#     prnt.prLightPurple(f"After fuzzy matching: {len(matched_doctors)} doctors")

#     if not matched_doctors:
#         print_and_log(
#             f"\nNo matches found above the threshold. Returning the whole list.\n{doctor_names}"
#         )
#         return active_doctors

#     print_and_log(f"\nMatched doctors:\n{[doc['name'] for doc in matched_doctors]}")
#     return matched_doctors


def is_in_preferred_range(time_slot: str, preferred_range: list):
    # TODO: Could be made more precise
    time_slot = time_slot.split(":")
    slot_hour = int(time_slot[0])
    # slot_minute = int(time_slot[1])

    preferred_start_time = preferred_range[0].split(":")
    preferred_start_hour = int(preferred_start_time[0])
    # preferred_start_minute = int(preferred_start_time[1])

    preferred_end_time = preferred_range[1].split(":")
    preferred_end_hour = int(preferred_end_time[0])
    # preferred_end_minute = int(preferred_end_time[1])

    # prnt.prLightGray(
    #     f"\n{time_slot}: {slot_hour}, {preferred_start_hour}, {preferred_end_hour}"
    # )

    if preferred_start_hour <= slot_hour <= preferred_end_hour:
        return True

    return False

def get_matching_doctors_by_name(doctor_name: str, threshold: int = 70) -> list | None:
    """
    Given a doctor's name, find the closest matches from Practo.

    Returns a list of matching doctors with their metadata like doctor_id, clinics, speciality, image, etc.
    """
    prnt.prPurple(f"\nFinding doctors by name: {doctor_name}")

    practo_response = call_doctors_list_api(doctor_name)

    if not practo_response:
        # null response received => something went wrong while calling the API
        return None

    active_doctors = []
    doctor_list = practo_response["body"]["doctors"]  # List of doctors from Practo API
    if not doctor_list:
        prnt.prLightPurple("No matching doctors returned by the API")
        return []

    # Filter active doctors
    active_doctors = [d for d in doctor_list if d["active"]]
    prnt.prLightPurple(
        f"Found {len(doctor_list)} doctors, out of which {len(active_doctors)} are active.\n"
        f"{[d['name'] for d in active_doctors]}"
    )

    # Extract the doctor names for fuzzy matching
    doctor_names = [doc["name"] for doc in active_doctors]

    # Fuzzy match using RapidFuzz
    matches = process.extract(
        query=doctor_name,
        choices=doctor_names,
        scorer=fuzz.partial_ratio,
        score_cutoff=threshold,
    )

    # Track matched doctors while avoiding duplicates by doctor_id
    seen_ids = set()
    matched_doctors = []
    for match in matches:
        for idx, name in enumerate(doctor_names):
            if name == match[0]:
                doc_id = active_doctors[idx]["id"]
                if doc_id not in seen_ids:
                    matched_doctors.append(active_doctors[idx])
                    seen_ids.add(doc_id)

    #prnt.prLightPurple(f"After fuzzy matching: {len(matched_doctors)} doctors")

    if not matched_doctors:
        print_and_log(
            f"\nNo matches found above the threshold. Returning the whole list.\n{doctor_names}"
        )
        return active_doctors

    print_and_log(f"\nMatched doctors:\n{[doc['name'] for doc in matched_doctors]}")
    return matched_doctors

def cleanup_slots(
    clinic_data: dict, preferred_time: str, filter_available: bool = True
) -> list:
    """
    Takes in a large dictionary of appointment slots returned by the Practo API
    and simplifies it to a dictionary where the keys are dates and their values are a list of available time slots for each date.
    """
    # TODO (M): Keep only the slots around the user's preferred time
    prnt.prPurple("Cleaning up slots")
    start = time.time()
    
    if not clinic_data or "days" not in clinic_data:
        prnt.prRed("No clinic data or 'days' key missing in clinic_data")
        return []

    preferred_range = preferred_time.split("-")
    preferred_range = [t.strip() for t in preferred_range]
    if len(preferred_range) == 1:
        hour = int(preferred_range[0].split(":")[0])
        preferred_range = [str(hour - 1) + ":00", str(hour + 1) + ":00"]

    prnt.prLightPurple(f"Preferred time range: {preferred_range}")

    # get all the days for the correct clinic/hospital
    final_slots = []
    for day in clinic_data["days"]:
        date = day["date"]
        date = ut.convert_iso8601_to_date_time(str(date))[0]
        prnt.prLightGray(f"\nDate: {date}")
        time_chunks_for_the_day = day["slots"]
        available_slots_for_the_day = []
        for time_chunk in time_chunks_for_the_day:
            slots_for_the_day = (
                [
                    f"{slot['hour']}:{slot['min']}"
                    for slot in time_chunk["appointment_times"]
                    if slot["available"]
                ]
                if filter_available
                else [
                    f"{slot['hour']}:{slot['min']}"
                    for slot in time_chunk["appointment_times"]
                ]
            )
            # prnt.prLightPurple(
            #     f"available slots in this timechunk: {slots_for_the_day}"
            # )
            available_slots_in_range = list(
                filter(
                    lambda t: is_in_preferred_range(t, preferred_range),
                    slots_for_the_day,
                )
            )

            # FILTER BY START TIME: Keep only slots >= slot_start_for_day (default: start_time)
            start_time_str = time_chunk.get("slot_start_for_day") or time_chunk.get("start_time") or ""
            start_time_str = start_time_str.strip()
            
            if start_time_str:
                try:
                    start_time_24h = ut.convert_to_24_hour_format(start_time_str)
                    available_slots_in_range = [
                        slot for slot in available_slots_in_range
                        if slot >= start_time_24h
                    ]
                except:
                    pass  # If conversion fails, keep all slots
            # prnt.prLightPurple(f"available_slots_in_range after start_time filter: {available_slots_in_range}")

            # FILTER OUT: Remove any slot that matches the end_time (it's a boundary, not a bookable slot)
            # end_time_str = time_chunk.get("slot_end_for_day", "end_time").strip()
            end_time_str = time_chunk.get("slot_end_for_day") or time_chunk.get("end_time") or ""
            end_time_str = end_time_str.strip()
            # print("@@@@@@@@@@End time str:", end_time_str)
            if end_time_str:
                try:
                    end_time_24h = ut.convert_to_24_hour_format(end_time_str)
                    # print("@@@@@@@@@@End time 24h:", end_time_24h)
                    available_slots_in_range = [
                        slot for slot in available_slots_in_range
                        if slot != end_time_24h
                    ]
                    # print("------Available slots after filtering:", available_slots_in_range)
                except:
                    pass  # If conversion fails, just skip filtering
            prnt.prLightPurple(f"available_slots_in_range: {available_slots_in_range}")

            available_slots_for_the_day += available_slots_in_range

        available_slots_for_the_day = [
            {
                "date": date,
                "time": ut.convert_to_am_pm(slot),
            }
            for slot in available_slots_for_the_day
        ]
        prnt.prLightPurple(f"########Available slots for the day: {available_slots_for_the_day}")   

        # available_slots_for_the_day = {
        #     "date": ut.convert_iso8601_to_date_time(str(date))[0],
        #     "time_slots": [
        #         ut.convert_to_am_pm(slot) for slot in available_slots_for_the_day
        #     ],
        # }

        # final_slots += available_slots_for_the_day
        final_slots.append(available_slots_for_the_day)
        # break  # TODO: Recheck if this is correct

    #prnt.prLightPurple(f"It took {time.time() - start} seconds to clean up slots.\n")

    # prnt.prLightGray(
    #     f"\nFinal slots after cleanup:\n{json.dumps(final_slots, indent=2)}"
    # )

    print(f"\nFinal slots after cleanup:\n{final_slots}")

    return final_slots


def filter_slots_by_clinic_id(all_slots: dict, clinic_id: str) -> dict:
    all_clinics_slots = all_slots["data"]["clinics"]
    for c in all_clinics_slots:
        if c["clinic_id"] == clinic_id:
            return c
    return {}


# def find_slots_by_docname(
#     doctor_name: str,
#     hospital_name: str,
#     start_date=ut.get_current_date(),
#     preferred_time: str = "08:00 - 21:00",
#     no_of_days: int = 1,
#     get_slot_details: bool = False,
#     language: str = "English",
#     filter_available: bool = True,
# ) -> list | str:
#     """
#     Given a doctor and a hospital, find the available slots starting from the start date for the specified number of days.
#     """

#     # TODO: Instead of calling this function again, the doctor id can be passed
#     matched_doctors = get_matching_doctors_by_name(doctor_name)

#     if not matched_doctors:
#         return None

#     # select the first match (TODO: Is this the right thing to do?)
#     matched_doc = matched_doctors[0]

#     if not hospital_name:
#         # Hospital name was not inferred and passed correctly. So check all hospitals for the doctor name
#         hospitals_visited_by_doc = [
#             clinic["name"]
#             for clinic in matched_doc["clinics"]
#             if "CK Birla" in clinic["name"]
#         ]
#         # hospital_name = "demo"
#         for h in hospitals_visited_by_doc:
#             if "gurgaon" in h.lower():
#                 hospital_name = "gurgaon"
#                 break
#             elif "delhi" in h.lower():
#                 hospital_name = "delhi"
#                 break

#     clinic_id = ut.get_clinic_id(hospital_name)

#     print_and_log(
#         f"\nSelected doctor:\ndoctor_name: {matched_doc['name']}\nstart_date: {start_date}\npreferred_time: {preferred_time}\nno_of_days: {no_of_days}\nclinic_id: {clinic_id}"
#     )

#     print_and_log(f"Start Date: {start_date}")
#     available_slots = call_available_slots_api(
#         doctor_id=matched_doctors[0]["id"],
#         start_date=ut.convert_to_iso8601_with_timezone(start_date),
#         #start_date=ut.convert_to_iso, # select the first match (TODO: Is this the right thing to do?)8601_with_timezone(start_date),
#         no_of_days=no_of_days,
#         clinic_id=clinic_id,
#     )

#     if not available_slots:
#         return (
#             DIFF_LANG_MSGS["internal_error"][language]
#         )

#     # retain the data only for the desired clinic/hospital
#     available_slots = filter_slots_by_clinic_id(available_slots, clinic_id)
#     prnt.prCyan(f'available_slots 1: {available_slots}')

#     if not get_slot_details:
#         # clean up the Practo API response to retain only dates and available time slots for each date
#         print(f"going to call cleanup_slots with \n available_slots: {available_slots} \n preferred_time: {preferred_time} \n filter_available: {filter_available}")
#         available_slots = cleanup_slots(
#             available_slots, preferred_time, filter_available
#         )
#         if no_of_days == 1 and len(available_slots) > 0:
#             # keep the slots only for the first date
#             available_slots = available_slots[:1]
#     prnt.prCyan(f'available_slots 2: {available_slots}')

#     prnt.prGreen(
#         f"\nNum Available slots in the {no_of_days} days starting from {start_date}: {len(available_slots)}\n Available Slots : {available_slots}"
#     )

#     return available_slots

def find_slots_by_docname(
    doctor_name: str,
    hospital_name: str,
    start_date=ut.get_current_date(),
    preferred_time: str = "08:00 - 21:00",
    no_of_days: int = 1,
    get_slot_details: bool = False,
    language: str = "English",
    filter_available: bool = True,
) -> list | str:
    """
    Given a doctor and a hospital, find the available slots starting from the start date for the specified number of days.
    """

    # TODO: Instead of calling this function again, the doctor id can be passed
    matched_doctors = get_matching_doctors_by_name(doctor_name)

    if not matched_doctors:
        # return None
        return []
    
    # Try to find the doctor whose clinic matches the requested hospital_name
    matched_doc = None
    if hospital_name:
        for doc in matched_doctors:
            for clinic in doc.get("clinics", []):
                if hospital_name.lower() in clinic.get("name", "").lower():
                    matched_doc = doc
                    break
            if matched_doc:
                break

    # If no exact match found, fall back to the first matched doctor
    if not matched_doc:
        matched_doc = matched_doctors[0]

    if not hospital_name:
        # Hospital name was not inferred and passed correctly. So check all hospitals for the doctor name
        hospitals_visited_by_doc = [
            clinic["name"]
            for clinic in matched_doc.get("clinics", [])
            if "CK Birla" in clinic.get("name", "")
        ]
        for h in hospitals_visited_by_doc:
            if "gurgaon" in h.lower():
                hospital_name = "gurgaon"
                break
            elif "delhi" in h.lower():
                hospital_name = "delhi"
                break

    clinic_id = ut.get_clinic_id(hospital_name)
    
    print_and_log(
        f"\nSelected doctor:\ndoctor_name: {matched_doc.get('name')}\ndoctor_id: {matched_doc.get('id')}\nstart_date: {start_date}\npreferred_time: {preferred_time}\nno_of_days: {no_of_days}\nclinic_id: {clinic_id}"
        )

    print_and_log(f"Start Date: {start_date}")
    available_slots = call_available_slots_api(
        # doctor_id=matched_doctors[0]["id"],
        doctor_id=matched_doc.get("id"),
        start_date=ut.convert_to_iso8601_with_timezone(start_date),
        #start_date=ut.convert_to_iso, # select the first match (TODO: Is this the right thing to do?)8601_with_timezone(start_date),
        no_of_days=no_of_days,
        clinic_id=clinic_id,
    )

    if not available_slots:
        return (
            DIFF_LANG_MSGS["internal_error"][language]
        )

    # retain the data only for the desired clinic/hospital
    available_slots = filter_slots_by_clinic_id(available_slots, clinic_id)
    #prnt.prCyan(f'available_slots 1: {available_slots}')

    if not get_slot_details:
        # clean up the Practo API response to retain only dates and available time slots for each date
        print_and_log(f"going to call cleanup_slots with \n available_slots: {available_slots} \n preferred_time: {preferred_time} \n filter_available: {filter_available}")
        available_slots = cleanup_slots(
            available_slots, preferred_time, filter_available
        )
        if no_of_days == 1 and len(available_slots) > 0:
            # keep the slots only for the first date
            available_slots = available_slots[:1]
    #prnt.prCyan(f'available_slots 2: {available_slots}')

    prnt.prGreen(
        f"\nNum Available slots in the {no_of_days} days starting from {start_date}: {len(available_slots)}\n Available Slots : {available_slots}"
    )

    return available_slots

def check_other_doctor_at_preferred_time(arguments: dict) -> dict | str:
    """
    Handles the scenario:
      - User has a preferred date & preferred time.
      - Their selected doctor has no slots.
      - User asks: "check another doctor" / "any other doctor" for the SAME preferred time.

    Behavior:
      1. Use the previously shown doctor_list.
      2. Skip the doctor user already checked (skip_doctor_name).
      3. For the next doctor, check only preferred date/time using find_slots_by_docname().
      4. If slots exist → return slots_list (same format as get_doctor_slots).
      5. If no slots → call a dedicated LLM prompt (no_slot_at_preferred_time_prompt)
         to inform the user & ask if they want to choose another doctor or talk to a representative.
    """

    # Extract parameters
    language = arguments.get("language", "English")
    hospital_name = arguments.get("hospital_name", "gurgaon")
    preferred_date = arguments.get("preferred_date")            # ISO YYYY-MM-DD
    preferred_time = arguments.get("preferred_time", "08:00 - 21:00")
    # doctor_list = arguments.get("doctor_list", [])
    speciality = arguments.get("speciality")
    skip_doctor_name = arguments.get("skip_doctor_name")

    if speciality and hospital_name:
        try:
            docs_response = get_doctors_by_specialities(
                {
                    "specialities": speciality,
                    "hospital_name": hospital_name,
                    "language": language,
                }
            )
            if isinstance(docs_response, dict) and docs_response.get("options"):
                doctor_list = docs_response["options"]
            else:
                doctor_list = []
        except Exception as e:
            prnt.prRed(f"check_other_doctor_at_preferred_time: speciality fetch failed: {e}")
            doctor_list = []

    if not doctor_list:
        return DIFF_LANG_MSGS["no_doc_for_speciality"][language]

    # Select the next doctor from the list 
    candidate = None

    for d in doctor_list:
        name = d.get("doctor_name") or d.get("name")
        if not name:
            continue
        if skip_doctor_name and name.strip().lower() == skip_doctor_name.strip().lower():
            continue
        candidate = d
        break

    if not candidate:
        # No further doctors available
        return DIFF_LANG_MSGS["no_doc_for_speciality"][language]

    candidate_name = candidate.get("doctor_name") or candidate.get("name")

    prnt.prLightPurple(
        f"check_other_doctor_at_preferred_time: checking candidate doctor '{candidate_name}' "
        f"for preferred time {preferred_time}"
    )

    # Check slots ONLY for preferred time using your existing logic 
    slots = find_slots_by_docname(
        doctor_name=candidate_name,
        hospital_name=hospital_name,
        start_date=preferred_date,
        preferred_time=preferred_time,
        no_of_days=1,
        language=language,
        filter_available=True,
    )

    # Normalize empty slot conditions
    no_slots = (not slots) or (isinstance(slots, list) and all(not day for day in slots))

    # If NO SLOTS → call LLM using new prompt 
    if no_slots:
        prnt.prLightPurple(
            f"check_other_doctor_at_preferred_time: no slots for '{candidate_name}' "
            f"at preferred time {preferred_time}"
        )

        user_prompt = prompts.no_slots_at_preferred_time_prompt.format(
            doctor_name=candidate_name,
            hospital_name=hospital_name,
            preferred_time=preferred_time,
        )

        messages = [
            {
                "role": "system",
                "content": prompts.generic_system_prompt.format(language=language),
            },
            {"role": "user", "content": user_prompt},
        ]

        chat_request = dc.ChatCompletionRequest(messages=messages)
        completion = llm_ut.chat_completion_with_tools(chat_request)

        if not completion:
            return DIFF_LANG_MSGS["internal_error"][language]

        llm_response = completion["choices"][0]["message"]["content"]
        prnt.prLightPurple(f"LLM no-slot response: {llm_response}")
        return llm_response

    # If SLOTS EXIST → format as slots_list (same as get_doctor_slots) 
    available_slots = slots[0] if isinstance(slots, list) else slots

    if isinstance(available_slots, list) and len(available_slots) > 10:
        available_slots = available_slots[:10]

    date_for_display = ut.convert_iso8601_to_date_time(preferred_date)[0]

    body_text = DIFF_LANG_MSGS["choose_a_slot"][language].format(
        doctor_name=candidate_name,
        date=date_for_display,
    )

    return {
        "type": "slots_list",
        "body_text": body_text,
        "options_heading": "Available Slots",
        "options": available_slots,
        "option_title_field": "time",
        "option_description_field": "",
    }

def normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"dr\.?\s*", "", text)
    text = re.sub(r"[^a-z\s]", "", text)
    return text.strip()

def first_token(text: str) -> str:
    return normalize(text).split()[0]


def get_doctor_fees(arguments: dict) -> str | None:

    """
    Get the doctor's fees based on the provided arguments.
    Uses fuzzy matching to improve search results.
    """

    doctor_name = arguments.get("doctor_name")
    if doctor_name and not doctor_name.lower().startswith("dr"):
        doctor_name = "Dr. " + doctor_name

    language = arguments.get("language", "English")

    if doctor_name:
        json_path = os.path.join(os.path.dirname(__file__), "..", "rag", "doctors_info1.json")
        with open(json_path, "r") as f:
            doctors_info = json.load(f)

        # Prepare list of doctor names from JSON
        # doctor_names = [doc["name"] for doc in doctors_info]

        doctor_names = []
        name_to_index = {}

        for idx, doc in enumerate(doctors_info):
            names = [n.strip() for n in doc["name"].split("/") if n.strip()]
            for name in names:
                doctor_names.append(name)
                name_to_index[name] = idx

        user_first = first_token(doctor_name)

        filtered_names = [
            name for name in doctor_names
            if first_token(name) == user_first
        ]

        candidates = filtered_names if filtered_names else doctor_names


        
        # Use fuzzy matching to find the best match
        # match, score, idx = process.extractOne(
        #     doctor_name, doctor_names, scorer=fuzz.token_sort_ratio
        # )

        normalized_map = {normalize(name): name for name in candidates}

        match_norm, score, _ = process.extractOne(
            normalize(doctor_name),
            normalized_map.keys(),
            scorer=fuzz.partial_ratio
        )
    
        match = normalized_map[match_norm]
        idx = name_to_index[match]


        # Set a threshold for match confidence (e.g., 80)
        if score >= 50:
            doctor = doctors_info[idx]
            # print("doctor------------>", doctor)

            fees = doctor.get("fees")
            prnt.prLightPurple(f"\nMatched doctor: {doctor['name']} with score: {score}")   
            print("FEES OF THE DOCTOR:",fees)
            if fees:
                return DIFF_LANG_MSGS['consultation_fee'][language].format(
                    doctor_name=doctor["name"], fee=fees
                )
            return DIFF_LANG_MSGS["doctor_fees_not_found"][language].format(doctor_name=doctor["name"])
        else:
            # No good match found
            prnt.prRed(f"\nNo good match found for doctor name: {doctor_name} with score: ")
            return DIFF_LANG_MSGS["doctor_fees_not_found"][language].format(doctor_name=doctor_name)

def get_doctor_fee_value(arguments: dict) -> int:
    """
    Returns ONLY the doctor's fee without any natural language text.
    This is a utility version of get_doctor_fees for internal usage (payment calculations).
    """

    doctor_name = arguments.get("doctor_name")

    # Normalize input doctor name
    if doctor_name:
        doctor_name = doctor_name.strip()
        if not doctor_name.lower().startswith("dr"):
            doctor_name = "Dr. " + doctor_name

    default_fee = 0

    if not doctor_name:
        return default_fee

    # Load doctor info JSON
    json_path = os.path.join(os.path.dirname(__file__), "..", "rag", "doctors_info.json")
    with open(json_path, "r") as f:
        doctors_info = json.load(f)

    matched_doctor = None
    for doc in doctors_info:
        if doc.get("name", "").strip().lower() == doctor_name.strip().lower():
            matched_doctor = doc
            print_and_log(f"\nExact match found for doctor name: {doctor_name} for fee extraction.")
            break


    if not matched_doctor:
        return default_fee

    fees = matched_doctor.get("fees", default_fee)

    try:
        print_and_log(f"\nExtracted fee: {fees} for doctor: {doctor_name}")
        return int(fees)
    except:
        print_and_log(f"Returning default fee for doctor: {doctor_name} due to conversion error.")
        return default_fee
    

def get_doctor_slots(arguments: dict) -> dict | str | None:
    from datetime import datetime, timedelta
    import app.utils.utils as ut
    # print_and_log(f"\nArgs to get_doc_slots: {arguments}")

    language = arguments.get("language", "English")
    doctor_name = arguments["doctor_name"]
    hospital_name = arguments.get(
        "hospital_name", "gurgaon"
    )  # TODO: change default value for prod
    purpose = arguments.get("purpose")

    # update data to a format compatible with Practo
    date = arguments.get("start_date")
    print_and_log(f"Start date before: {date}")
    formatted_date = date
    
    

    # Always extract just the date part for date math
    if "T" in formatted_date:
        date_part = formatted_date.split("T")[0]
    else:
        date_part = formatted_date

        date_obj = datetime.strptime(date_part, "%Y-%m-%d")
        today_obj = datetime.strptime(ut.get_current_date().split("T")[0], "%Y-%m-%d")
    
        days_diff = (date_obj - today_obj).days
        max_back_days = min(MAX_ALTERNATIVE_SLOT_DAYS, max(0, days_diff))
        
    if date:
        # TODO (J): debug this so that "+00:00" doesn't need to be added at the end
        formatted_date = ut.format_date(date, output_format="ISO")

        if not formatted_date:
            return (
                DIFF_LANG_MSGS["date_error"][language]
            )

        print_and_log(f"Start date after: {formatted_date}")

    num_days = arguments.get("num_days", "1")
    if num_days > 10:
        num_days=10
    preferred_time = arguments.get("preferred_time", "08:00 - 21:00")
    from_a_list = arguments.get("from_a_list")

    available_slots = find_slots_by_docname(
        doctor_name=doctor_name,
        hospital_name=hospital_name,
        start_date=formatted_date,
        preferred_time=preferred_time,
        no_of_days=int(num_days),
        language=language,
    )
    
    if not available_slots or (num_days == 1 and not available_slots[0]):
    # No slots at preferred day/date, try to find the nearest available slot
        nearest_slots_result = find_nearest_available_slot(
            doctor_name=doctor_name,
            hospital_name=hospital_name,
            start_date=formatted_date,
            preferred_time=preferred_time,
            language=language,
            filter_available=True,
            search_backward=True, # Searching backward to get both options
        )
        
        # Case 1: No slots found at all (nearest_slots_result is None)
        if nearest_slots_result is None:
            user_prompt = prompts.no_available_slots_prompt.format(
                doctor_name=doctor_name,
                max_alternate_days=MAX_ALTERNATIVE_SLOT_DAYS, 
                language=language,
                max_backward_days=max_back_days,
            )
            messages = [
                {
                    "role": "system",
                    "content": prompts.generic_system_prompt.format(language=language),
                },
                {"role": "user", "content": user_prompt},
            ]
            chat_completion_request = dc.ChatCompletionRequest(messages=messages)
            completion = llm_ut.chat_completion_with_tools(chat_completion_request)
            if not completion:
                return DIFF_LANG_MSGS["internal_error"][language]
            else:
                llm_response = completion["choices"][0]["message"]["content"]
                prnt.prLightPurple(f"\nLLM's response: {llm_response}")
                return llm_response
        
        # Case 2: At least one slot (forward or backward or both) is found
        forward_slot = nearest_slots_result.get("forward")
        backward_slot = nearest_slots_result.get("backward")

        nearest_available_slots_for_llm = []
        nearest_available_date_for_llm = []

        if forward_slot:
            # forward_slot is already a list of slot dictionaries
            nearest_available_slots_for_llm.extend(forward_slot) 
            # Extract date from the first slot in the list, if the list is not empty
            if forward_slot and len(forward_slot) > 0:
                nearest_available_date_for_llm.append(forward_slot[0]["date"])
        if backward_slot:
            # backward_slot is already a list of slot dictionaries
            nearest_available_slots_for_llm.extend(backward_slot)
            # Extract date from the first slot in the list, if the list is not empty
            if backward_slot and len(backward_slot) > 0:
                nearest_available_date_for_llm.append(backward_slot[0]["date"])

        # If for some reason both are None here (should be caught by nearest_slots_result is None, but for safety)
        if not nearest_available_slots_for_llm:
            user_prompt = prompts.no_available_slots_prompt.format(
                doctor_name=doctor_name,
                max_alternate_days=MAX_ALTERNATIVE_SLOT_DAYS, 
                language=language,
                max_backward_days=max_back_days,    
            )
            messages = [
                {
                    "role": "system",
                    "content": prompts.generic_system_prompt.format(language=language),
                },
                {"role": "user", "content": user_prompt},
            ]
            chat_completion_request = dc.ChatCompletionRequest(messages=messages)
            completion = llm_ut.chat_completion_with_tools(chat_completion_request)
            if not completion:
                return DIFF_LANG_MSGS["internal_error"][language]
            else:
                llm_response = completion["choices"][0]["message"]["content"]
                prnt.prLightPurple(f"\nLLM's response: {llm_response}")
                return llm_response

        # Convert list of dicts to a string representation for the prompt
        nearest_slots_str_for_llm = json.dumps(nearest_available_slots_for_llm)
        nearest_dates_str_for_llm = ", ".join(sorted(list(set(nearest_available_date_for_llm))))

        user_prompt = prompts.nearest_available_slots_summary_prompt.format(
            doctor_name=doctor_name,
            nearest_available_slots=nearest_slots_str_for_llm, # Pass the stringified list of slot dicts
            nearest_available_date=nearest_dates_str_for_llm,
        )
        messages = [
            {
                "role": "system",
                "content": prompts.generic_system_prompt.format(language=language),
            },
            {"role": "user", "content": user_prompt},
        ]

        chat_completion_request = dc.ChatCompletionRequest(messages=messages)
        completion = llm_ut.chat_completion_with_tools(chat_completion_request)
        if not completion:
            return DIFF_LANG_MSGS["internal_error"][language]
        else:
            llm_response = completion["choices"][0]["message"]["content"]
            prnt.prLightPurple(f"\nLLM's response: {llm_response}")
            return llm_response


    if (
        not available_slots
        or (isinstance(available_slots, list) and all(not day for day in available_slots))
    ):
        #print("\n############################ENTERED IF NOT###############################\n")
        nearest_slots_result = find_nearest_available_slot(
            doctor_name=doctor_name,
            hospital_name=hospital_name,
            start_date=formatted_date,
            preferred_time=preferred_time,
            language=language,
            filter_available=True,
            max_days=MAX_ALTERNATIVE_SLOT_DAYS,
            search_backward=True,
        )
        
        # Initialize lists to collect all relevant slots and dates for the LLM
        nearest_available_slots_for_llm = []
        nearest_available_date_for_llm = []

        if nearest_slots_result:
            forward_slot = nearest_slots_result.get("forward")
            backward_slot = nearest_slots_result.get("backward")

            if forward_slot:
                # forward_slot is already a list of slot dictionaries
                nearest_available_slots_for_llm.extend(forward_slot) 
                # Extract date from the first slot in the list, if the list is not empty
                if len(forward_slot) > 0:
                    nearest_available_date_for_llm.append(forward_slot[0]["date"])
            if backward_slot:
                # backward_slot is already a list of slot dictionaries
                nearest_available_slots_for_llm.extend(backward_slot)
                # Extract date from the first slot in the list, if the list is not empty
                if len(backward_slot) > 0:
                    nearest_available_date_for_llm.append(backward_slot[0]["date"])

            # If after checking both forward and backward, we still have no slots, then it's truly unavailable
            if not nearest_available_slots_for_llm:
                user_prompt = prompts.no_available_slots_prompt.format(
                    language=language,
                    doctor_name=doctor_name,
                    max_alternate_days=MAX_ALTERNATIVE_SLOT_DAYS,
                    max_backward_days=max_back_days,
                )
            else:
                nearest_slots_json_str = json.dumps(nearest_available_slots_for_llm)
                nearest_dates_str = ", ".join(sorted(list(set(nearest_available_date_for_llm)))) # Unique and sorted dates

                user_prompt = prompts.nearest_available_slots_summary_prompt.format(
                    doctor_name=doctor_name,
                    nearest_available_slots=nearest_slots_json_str,
                    nearest_available_date=nearest_dates_str,
                    language=language 
                )
        else: # nearest_slots_result was None, meaning no slots found at all
            user_prompt = prompts.no_available_slots_prompt.format(
                language=language,
                doctor_name=doctor_name,
                max_alternate_days=MAX_ALTERNATIVE_SLOT_DAYS,
                max_backward_days=max_back_days,
            )

        messages = [
            {
                "role": "system",
                "content": prompts.generic_system_prompt.format(language=language),
            },
            {"role": "user", "content": user_prompt},
        ]

        chat_completion_request = dc.ChatCompletionRequest(messages=messages)
        completion = llm_ut.chat_completion_with_tools(chat_completion_request)
        if not completion:
            return DIFF_LANG_MSGS["internal_error"][language]
        else:
            llm_response = completion["choices"][0]["message"]["content"]
            prnt.prLightPurple(f"\nLLM's response: {llm_response}")
            return llm_response
    
    # TODO: This logic isn't getting triggered but leaving it here as a backup for now
    if (num_days == 1) and ("-" not in preferred_time) and from_a_list:
        # This means the user has selected an exact date and time from a list
        # Now validate if that slot is indeed available, and if yes, check patient registration.
        try:
            date = ut.convert_iso8601_to_date_time(str(date))[0]
            preferred_time = ut.convert_to_am_pm(preferred_time)
        except Exception as e:
            prnt.prRed(f"Exception: {e}")
            return (
                DIFF_LANG_MSGS["internal_error"][language]
            )
        validated = validate_chosen_slot(date, preferred_time, available_slots)
        if validated:
            if purpose == "book_appointment":
                return reg.check_patient_registration(
                    {
                        "hospital_name": hospital_name,
                        "patient_number": arguments.get("patient_number"),
                        "purpose": "new_appointment_booking",
                        "language": language,
                    }
                )
            elif purpose == "reschedule":
                return "Slot has been validated to be available. Ask the user to recheck all the details."
        else:
            return DIFF_LANG_MSGS["invalid_slot"][language]

    # section_titles = [item["date"] for item in available_slots]
    if (num_days == 1) and (not available_slots[0]):
        return None

    if (num_days == 1) and (len(available_slots[0]) <= 10):

        if len(available_slots[0]) == 1:
            available_slots = available_slots[0]  # Keep the single slot
        # elif len(available_slots[0]) == 1 and 
        else:
            available_slots = available_slots[0][:10]
            # available_slots = available_slots[0][:-1]  # Exclude the last slot for multiple slots
        if not available_slots:
            return None
    elif (num_days == 1) and ("-" not in preferred_time):
        if (num_days == 1) and (len(available_slots[0]) <= 10):
        # only one date's slots had to be fetched, keeping only 10
            # available_slots = available_slots[0][:-1]
            if len(available_slots[0]) == 1:
                available_slots = available_slots[0]  # Keep the single slot
            else:
                available_slots = available_slots[0][:10]
                # available_slots = available_slots[0][:-1]  # Exclude the last slot for multiple slots
        elif (num_days == 1) and (len(available_slots[0]) > 10):
            available_slots = available_slots[0][:10]
        if not available_slots:
            return None
    else:
        # use LLM to return a summary of slots over multiple dates
        available_slots = available_slots[:num_days]
        user_prompt = prompts.available_slots_summary_prompt.format(
            language=language, doctor_name=doctor_name, available_slots=available_slots
        )
        messages = [
            {
                "role": "system",
                "content": prompts.generic_system_prompt.format(language=language),
            },
            {"role": "user", "content": user_prompt},
        ]

        chat_completion_request = dc.ChatCompletionRequest(messages=messages)
        completion = llm_ut.chat_completion_with_tools(chat_completion_request)
        if not completion:
            return DIFF_LANG_MSGS["internal_error"][language] 
        else:
            llm_response = completion["choices"][0]["message"]["content"]
            prnt.prLightPurple(f"\nLLM's response: {llm_response}")
            return llm_response

    # reformatted_date = str(ut.format_date(date, "MMM DD, YYYY"))
    body_text = DIFF_LANG_MSGS["choose_a_slot"][language].format(
        doctor_name=doctor_name, date=ut.convert_iso8601_to_date_time(formatted_date)[0]
    )

    data = {
        "type": "slots_list",
        "body_text": body_text,
        "options_heading": "Available Slots",
        # "section_titles": section_titles,
        "options": available_slots,
        "option_title_field": "time",
        "option_description_field": "",
    }
    # prnt.prLightPurple(
    #     f"\nCreating interactive list with data:\n{json.dumps(data, indent=2)}"
    # )
    return data


def get_speciality_code_by_speciality_name(
    clinic_id: str, speciality_name: str
) -> list:
    """
    Uses LLM to find the best-matching speciality code based on speciality_name.

    Args:
        clinic_id (str): The clinic ID to filter by.
        speciality_name (str): The speciality name to match against.
        threshold (int): Minimum similarity score (0-100) for a match.

    Returns:
        str: The specialty code of the best-matched specialty or None.
    """

    prnt.prPurple(f"\nTrying to find the speciality code for {speciality_name}")

    # Mapping clinic_id to clinic_name
    clinic_mapping = {
        "962973a4-1590-4ec6-b83e-0966accb6db2": "Gurgaon",
        "0b3edc1e-ebe2-4d80-b994-b48d6fd592c8": "West Delhi",
        "fbe6d103-4d96-4b97-9da7-57776b5063e8": "Demo",
    }

    clinic_name = clinic_mapping.get(clinic_id, "")
    print_and_log(f"Clinic: {clinic_name}")

    # Filter specialties by clinic
    filtered_specialties = [
        item for item in SPECIALITIES if item["branch"] == clinic_name
    ]

    if not filtered_specialties:
        print_and_log(f"No specialties found for clinic: {clinic_name}")
        return None

    # Prepare input for LLM
    # system_prompt = (
    #     "You are an AI that helps find the best matching medical specialty from a list."
    # )
    system_prompt = (
        "You are an AI that finds the best matching medical specialty from a list, even if the input is vague, misspelled, or abbreviated. If the input matches a specific specialty in the current clinic, return only that specialty. If it maps to a canonical name in ALT_SPECIALITY_NAME, return all specialties under that canonical name for the current clinic." 
    )

    user_prompt = prompts.get_speciality_code_by_speciality_name_prompt.format(
        specialties=json.dumps(filtered_specialties, indent=2),
        speciality_name=speciality_name,
        alternative_specialities = ALT_SPECIALTY_NAME,
    )

    params = dc.ChatCompletionRequest(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_format_type="json_object",
    )

    response = llm_ut.chat_completion_with_tools(params)

    if response and "choices" in response:
        try:
            content = json.loads(response["choices"][0]["message"]["content"])

            #print(f"BEST MATCH : {content}")

            best_match_code = content.get("result")

            if best_match_code:
                print_and_log(f"Best Match Specialty Code: {best_match_code}")
                return best_match_code
            else:
                print_and_log(f"No suitable match found for {speciality_name}")
                return None

        except json.JSONDecodeError:
            print_and_log("Error decoding LLM response.")
            return None

    print_and_log("No response from LLM.")
    return None


def get_specialists_at_a_hospital(speciality: str, hospital_name: str) -> list | None:
    """
    Given one hospital and one speciality, get a list of active doctors of that speciality at the specified hospital.
    """


    # TODO: This function has multiple chance of getting failed, need to handle it

    clinic_id = ut.get_clinic_id(hospital_name)

    if not clinic_id:
        prnt.prRed(f"Clinic code for {hospital_name} is not found")
        return None
        # return f"Couldn't find Clinic code for {hospital_name}. Would you like to speak to an agent from CK Birla hospital?"

    speciality_codes = get_speciality_code_by_speciality_name(clinic_id, speciality)

    if not speciality_codes:
        # The requested speciality does not exist at the hospital
        prnt.prRed(f"\nSpeciality code for {speciality} not found at {hospital_name}")
        return None
        # return f"Couldn't find {speciality} at {hospital_name}. Would you like to speak to an agent from CK Birla hospital?"

    doctors = []
    for speciality_code in speciality_codes:
        practo_response = call_doctors_list_api(
            speciality_code=speciality_code["specialty_code"]
        )
        # prnt.prLightPurple(f"\nPracto response:\n{practo_response}")

        if not practo_response:
            prnt.prRed("\nNull response from Practo.")
            # return None
            # return "I'm afraid I'm having trouble getting this information due to some internal error. Would you like me to connect you to an agent from CK Birla Hospital?"

        if (
            practo_response.get("status", {}).get("message")
            == "Speciality code Mapping not found!"
        ):
            prnt.prRed(f"\n{speciality} not available at {hospital_name}")
            # return None
            # return f"It seems like {speciality} is not available at {hospital_name}. Would you like to speak to an agent from CK Birla hospital?"

        all_docs_by_speciality = practo_response.get("body", {}).get("doctors", [])
        active_docs_by_speciality = [d for d in all_docs_by_speciality if d["active"]]
        prnt.prLightPurple(
            f"\nFound {len(all_docs_by_speciality)} doctors, out of which {len(active_docs_by_speciality)} are active."
        )
        doctors.extend(active_docs_by_speciality)
    return doctors if doctors else None


# def get_doctors_by_specialities(arguments: dict) -> dict | str:
#     """
#     Given one or more hospitals and one or more specialities, get a list of active doctors of those specialities at the specified hospital(s).
#     """
#     specialities = arguments.get("specialities", "")
#     hospital_name = arguments.get("hospital_name", "any")
#     language = arguments.get("language", "English")

#     specialities = specialities.split(",")

#     hospital_names = ["Delhi", "Gurgaon"] if hospital_name == "any" else [hospital_name]

#     # Find the list of doctors for each speciality at each hospital and keep adding them to a list
#     active_docs_by_speciality = []
#     for h in hospital_names:
#         for s in specialities:
#             active_docs = get_specialists_at_a_hospital(s, h)
#             if active_docs is not None:
#                 active_docs_by_speciality += active_docs

#     # Print/log the original list (before deduplication)
#     # print_and_log(f"\nOriginal doctor list (may have duplicates):\n{json.dumps(active_docs_by_speciality, indent=2)}")

#     # Deduplicate doctors by their 'id'
#     unique_docs = {}
#     for doc in active_docs_by_speciality:
#         doc_id = doc.get("id")
#         if doc_id and doc_id not in unique_docs:
#             unique_docs[doc_id] = doc
#     deduped_docs = list(unique_docs.values())

#     # Print/log the deduplicated list
#     # print_and_log(f"\nDeduplicated doctor list (unique by id):\n{json.dumps(deduped_docs, indent=2)}")

#     if len(deduped_docs) > 0:
#         # retain only relevant fields from the practo response
#         return retain_relevant_fields(
#             deduped_docs,
#             option_description_field="clinic_speciality_fee",
#             language=language,
#         )
    
#     return DIFF_LANG_MSGS["no_doc_for_speciality"][language]

def get_doctors_by_specialities(arguments: dict) -> dict | str:
    """
    Given one or more hospitals and one or more specialities, get a list of active doctors of those specialities at the specified hospital(s).
    """
    specialities = arguments.get("specialities", "")
    hospital_name = arguments.get("hospital_name", "any")
    language = arguments.get("language", "English")

    specialities = specialities.split(",")

    hospital_names = ["Delhi", "Gurgaon"] if hospital_name == "any" else [hospital_name]

    # Find the list of doctors for each speciality at each hospital and keep adding them to a list
    active_docs_by_speciality = []
    for h in hospital_names:
        for s in specialities:
            active_docs = get_specialists_at_a_hospital(s, h)
            if active_docs is not None:
                active_docs_by_speciality += active_docs

    # Print/log the original list (before deduplication)
    # print_and_log(f"\nOriginal doctor list (may have duplicates):\n{json.dumps(active_docs_by_speciality, indent=2)}")

    # Deduplicate doctors by their 'id'
    unique_docs = {}
    for doc in active_docs_by_speciality:
        doc_id = doc.get("id")
        if doc_id and doc_id not in unique_docs:
            unique_docs[doc_id] = doc
    deduped_docs = list(unique_docs.values())

    # Print/log the deduplicated list
    # print_and_log(f"\nDeduplicated doctor list (unique by id):\n{json.dumps(deduped_docs, indent=2)}")

    if len(deduped_docs) > 0:
        # retain only relevant fields from the practo response
        return retain_relevant_fields(
            deduped_docs,
            option_description_field="clinic_speciality_fee",
            language=language,
        )
        
        # If no doctors found in the requested hospital(s), check availability in other hospitals
    if len(deduped_docs) == 0:
        # Identify which hospital(s) we did NOT check
        all_hospitals = ["Delhi", "Gurgaon"]
        other_hospitals = [h for h in all_hospitals if h not in hospital_names]

        available_elsewhere = []

        # Search for the same specialities in the other hospital(s)
        for other_h in other_hospitals:
            for s in specialities:
                other_docs = get_specialists_at_a_hospital(s, other_h)
                if other_docs:
                    available_elsewhere.append(other_h)
                    break 
        
    if len(available_elsewhere) > 0:
        searched_hosp_str = ", ".join(hospital_names)
        other_hosp_str = ", ".join(available_elsewhere)

        msg_template = DIFF_LANG_MSGS["speciaity_available_elsewhere"][language]
        final_message = msg_template.format(
            searched_hosp=searched_hosp_str,
            other_hosp=other_hosp_str
        )
        
        return final_message

    # Not available in any hospital 
    return DIFF_LANG_MSGS["no_doc_for_speciality"][language]

def get_earliest_available_slots(arguments: dict):
    purpose = arguments.get("purpose")
    language = arguments.get("language", "English")
    doctor_name = arguments.get("doctor_name", "")

    # default values
    num_days = 10
    filter_available = True
    start_date = ut.get_current_date()

    if purpose == "timings":
        num_days = 7
        filter_available = False
        start_date = ut.get_tomorrow_date()

    available_slots = find_slots_by_docname(
        doctor_name=arguments.get("doctor_name"),
        hospital_name=arguments.get("hospital_name", ""),
        start_date=start_date,
        no_of_days=int(num_days),
        language=language,
        filter_available=filter_available,
    )
    available_slots = available_slots[:num_days]
    
    if ( not available_slots or (isinstance(available_slots, list) and all(not day for day in available_slots))):
        
        nearest_slot = find_nearest_available_slot(
            doctor_name=arguments.get("doctor_name"),
            hospital_name=arguments.get("hospital_name", ""),
            start_date=start_date,
            preferred_time="08:00 - 21:00",
            language=language,
            filter_available=True,
            max_days=MAX_ALTERNATIVE_SLOT_DAYS,
        )
        if nearest_slot:
            nearest_date = nearest_slot[0]['date'] if nearest_slot else ""
            user_prompt = prompts.earliest_available_slots_summary_prompt.format(
                language=language,
                doctor_name=doctor_name,
                nearest_available_slots=nearest_slot,
                nearest_available_date=nearest_date,
            )
            messages = [
                {
                    "role": "system",
                    "content": prompts.generic_system_prompt.format(language=language),
                },
                {"role": "user", "content": user_prompt},
            ]
            chat_completion_request = dc.ChatCompletionRequest(messages=messages)
            completion = llm_ut.chat_completion_with_tools(chat_completion_request)
            if not completion:
                return DIFF_LANG_MSGS["internal_error"][language]
            else:
                llm_response = completion["choices"][0]["message"]["content"]
                prnt.prLightPurple(f"\nLLM's response: {llm_response}")
                return llm_response
        else:
            user_prompt = prompts.no_earliest_available_slots_prompt.format(
                language=language,
                doctor_name=doctor_name,
                # nearest_available_slots=[],
                # nearest_available_date="",
                max_alternate_days=MAX_ALTERNATIVE_SLOT_DAYS,
            )
            messages = [
                {
                    "role": "system",
                    "content": prompts.generic_system_prompt.format(language=language),
                },
                {"role": "user", "content": user_prompt},
            ]
            chat_completion_request = dc.ChatCompletionRequest(messages=messages)
            completion = llm_ut.chat_completion_with_tools(chat_completion_request)
            if not completion:
                return DIFF_LANG_MSGS["internal_error"][language]
            else:
                llm_response = completion["choices"][0]["message"]["content"]
                prnt.prLightPurple(f"\nLLM's response: {llm_response}")
                return llm_response


    # if purpose == "timings":
    prnt.prPurple("Asking the LLM to format slots into timings format")
    messages = [
        {
            "role": "system",
            "content": prompts.generic_system_prompt.format(language=language),
        },
        {
            "role": "user",
            "content": prompts.timings_prompt.format(
                available_slots=available_slots, doctor_name=doctor_name
            ),
        },
    ]

    chat_completion_request = dc.ChatCompletionRequest(messages=messages)
    completion = llm_ut.chat_completion_with_tools(chat_completion_request)
    if not completion:
        # # Hindi variant
        return DIFF_LANG_MSGS["internal_error"][language] 
    else:
        llm_response = completion["choices"][0]["message"]["content"]
        prnt.prLightPurple(f"\nLLM's response: {llm_response}")
        return llm_response

    # return available_slots


# def remove_docs_with_no_consultation_fee(all_docs):
#     consulting_docs = []
#     for doc in all_docs:
#         consultation_fees = list(
#             filter(
#                 lambda x: x["name"].strip().lower() == "consultation",
#                 doc["clinics"][0]["departments"][0]["slots"][0]["procedures"],
#             )
#         )
#         if consultation_fees:
#             # This doctor has a consultation fee listed. Keep them in the list.
#             doc["consultation_fees"] = consultation_fees[0]["fees"]
#             consulting_docs.append(doc)
#         else:
#             prnt.prRed(f"{doc['name']} has no consultation fees listed. Removing.")

#     return consulting_docs

def remove_docs_with_no_consultation_fee(all_docs):
    consulting_docs = []

    for doc in all_docs:
        has_fee = False  # Track if at least one clinic has a fee
        for clinic in doc.get("clinics", []):
            clinic_fee = None
            # Loop through all departments
            for dept in clinic.get("departments", []):
                # Loop through all slots
                for slot in dept.get("slots", []):
                    # Loop through all procedures
                    for proc in slot.get("procedures", []):
                        if proc.get("name", "").strip().lower() == "consultation":
                            clinic_fee = proc.get("fees")
                            break
                    if clinic_fee is not None:
                        break
                if clinic_fee is not None:
                    break

            if clinic_fee is not None:
                clinic["consultation_fees"] = clinic_fee
                has_fee = True

        if has_fee:
            consulting_docs.append(doc)
        else:
            # prnt.prRed(f"{doc.get('name', 'Unknown doctor')} has no consultation fees listed. Removing.")
            prnt.prRed(f"{doc['name']} has no consultation fees listed. Removing.")

    return consulting_docs

# def retain_relevant_fields(
#     all_details: list, option_description_field: str, language: str = "English"
# ) -> dict:
#     """
#     Retain only relevant fields of doctor details from the practo response
#     """
#     prnt.prPurple(f"Keeping only relevant details. Language: {language}")
#     consulting_docs = remove_docs_with_no_consultation_fee(all_details)

#     relevant_details = [
#         {
#             "id": doc["id"],
#             "name": doc["name"],
#             "speciality": doc["speciality"],
#             "clinics": [
#                 clinic["name"]
#                 for clinic in doc["clinics"]
#                 if "CK Birla" in clinic["name"]
#             ],
#             "fees": doc["consultation_fees"],
#             "qualification": doc["profile"]["qualification"],
#         }
#         for doc in consulting_docs
#     ]

#     for r in relevant_details:
#         if option_description_field == "speciality_fee":
#             description = f"{r['speciality']} (Fee: Rs. {str(r['fees'])})"
#             if len(description) > 70:
#                 r["speciality"] = ALT_SPECIALTY_NAME[r["speciality"]]
#                 description = f"{r['speciality']} (Fee: Rs. {str(r['fees'])})"
#                 if len(description) > 70:
#                     prnt.prRed(
#                         f"Description `{description}` is too long: {len(description)} chars"
#                     )
#                     description = (
#                         f"{r['speciality'].split(',')[0]} (Fee: Rs. {str(r['fees'])})"
#                     )
#                     prnt.prRed(
#                         f"New Description `{description}`: {len(description)} chars"
#                     )
#             r["speciality_fee"] = description
#         elif option_description_field == "clinic_speciality_fee":
#             location = ut.get_location_from_hospital_name(r["clinics"][0])
#             description = f"{r['speciality']} ({location}, Fee: Rs. {str(r['fees'])})"
#             if len(description) > 70:
#                 r["speciality"] = ALT_SPECIALTY_NAME.get(
#                     r["speciality"], r["speciality"]
#                 )
#                 description = (
#                     f"{r['speciality']} ({location}, Fee: Rs. {str(r['fees'])})"
#                 )
#                 if len(description) > 70:
#                     prnt.prRed(
#                         f"Description `{description}` is too long: {len(description)} chars"
#                     )
#                     description = f"{r['speciality'].split(',')[0]} ({location}, Fee: Rs. {str(r['fees'])})"
#                     prnt.prRed(
#                         f"New Description `{description}`: {len(description)} chars"
#                     )

#             r["clinic_speciality_fee"] = description

#         if len(r["name"]) > 24:
#             r["name"] = ALT_DOCTOR_NAME.get(r["name"], r["name"])

#     body_text = DIFF_LANG_MSGS["choose_a_doctor"][language]
#     return {
#         "type": "doctors_list",
#         "body_text": body_text,
#         "options_heading": "List of Doctors",
#         "options": relevant_details,
#         "option_title_field": "name",
#         "option_description_field": option_description_field,
#     }

def retain_relevant_fields(
    all_details: list, option_description_field: str, language: str = "English"
) -> dict:
    """
    Retain only relevant fields of doctor details from the practo response.
    """
    prnt.prPurple(f"Keeping only relevant details. Language: {language}")

    # Keep only doctors that have consultation fees (existing helper in your code).
    consulting_docs = remove_docs_with_no_consultation_fee(all_details)

    relevant_details = []

    # For each doctor, iterate clinics and create one entry per matching CK Birla clinic.
    for doc in consulting_docs:
        doc_id = doc.get("id")
        doc_name = doc.get("name", "")
        doc_speciality = doc.get("speciality", "")
        doc_qualification = doc.get("profile", {}).get("qualification", [])

        clinics = doc.get("clinics", []) or []
        # count how many CK Birla clinics this doc has (for logging / debugging)
        ck_clinic_count = sum(1 for c in clinics if "CK Birla" in (c.get("name") or ""))
        prnt.prPurple(f"Doctor `{doc_name}` has {ck_clinic_count} CK Birla clinic(s)")

        for clinic in clinics:
            clinic_name = (clinic.get("name") or "").strip()
            # only include CK Birla hospitals (matching your previous logic)
            if "CK Birla" not in clinic_name:
                continue

            # Get the consultation fee for THIS clinic, not from the doctor level
            clinic_fee = clinic.get("consultation_fees") or doc.get("consultation_fees")

            # Build a single entry for this doctor+clinic
            entry = {
                "id": doc_id,
                "name": doc_name,
                "speciality": doc_speciality,
                "clinics": [clinic_name],  # single-clinic list for this entry
                "fees": clinic_fee,
                "qualification": doc_qualification,
            }

            relevant_details.append(entry)

    # Now build description fields and apply existing truncation/alt-name logic
    for r in relevant_details:
        if option_description_field == "speciality_fee":
            description = f"{r['speciality']} (Fee: Rs. {str(r['fees'])})"
            if len(description) > 70:
                r["speciality"] = ALT_SPECIALTY_NAME.get(r["speciality"], r["speciality"])
                description = f"{r['speciality']} (Fee: Rs. {str(r['fees'])})"
                if len(description) > 70:
                    prnt.prRed(
                        f"Description `{description}` is too long: {len(description)} chars"
                    )
                    description = f"{r['speciality'].split(',')[0]} (Fee: Rs. {str(r['fees'])})"
                    prnt.prRed(
                        f"New Description `{description}`: {len(description)} chars"
                    )
            r["speciality_fee"] = description

        elif option_description_field == "clinic_speciality_fee":
            # clinics was set as a single-item list above, so clinics[0] is safe
            location = ut.get_location_from_hospital_name(r["clinics"][0])
            description = f"{r['speciality']} ({location}, Fee: Rs. {str(r['fees'])})"
            if len(description) > 70:
                r["speciality"] = ALT_SPECIALTY_NAME.get(r["speciality"], r["speciality"])
                description = f"{r['speciality']} ({location}, Fee: Rs. {str(r['fees'])})"
                if len(description) > 70:
                    prnt.prRed(
                        f"Description `{description}` is too long: {len(description)} chars"
                    )
                    description = f"{r['speciality'].split(',')[0]} ({location}, Fee: Rs. {str(r['fees'])})"
                    prnt.prRed(
                        f"New Description `{description}`: {len(description)} chars"
                    )

            r["clinic_speciality_fee"] = description

        # shorten doctor name if too long (existing behavior)
        if len(r["name"]) > 24:
            r["name"] = ALT_DOCTOR_NAME.get(r["name"], r["name"])
            
    # final debug: print server-side options to inspect what we're returning
    # print_and_log(f"Final relevant_details (count={len(relevant_details)}): {relevant_details}")

    body_text = DIFF_LANG_MSGS["choose_a_doctor"][language]
    return {
        "type": "doctors_list",
        "body_text": body_text,
        "options_heading": "List of Doctors",
        "options": relevant_details,
        "option_title_field": "name",
        "option_description_field": option_description_field,
    }

def get_doc_timings(arguments: dict) -> dict | str:
    """
    Given a specific doctor, the patient wants to know the doctor's timings.
    """
    doctor_name = arguments["doctor_name"]
    hospital_name = arguments.get("hospital_name", "")

    doctor_name = doctor_name.replace("Dr. ", "")
    available_slots = find_slots_by_docname(
        doctor_name=doctor_name,
        hospital_name=hospital_name,
        no_of_days=7,
        language=arguments.get("language", "English"),
    )

    return available_slots


def check_doctor_locations(arguments: dict) -> dict | str:
    """Given a (possibly incomplete or misspelt) doctor's name, this function calls the Qikwell API to get a list of doctors that match the name. It then applies fuzzy matching on the list to retain only the closest matches.

    Returns the matches with the CKBH locations and speciality for each doctor like their speciality, clinics, qualifications, and image.
    """
    doctor_name = arguments["doctor_name"]
    from_a_list = arguments.get("from_a_list", False)  # <-- NEW
    language = arguments.get("language", "English")
    doctor_name = re.sub(r"doctor ", "Dr. ", doctor_name, flags=re.IGNORECASE)

    matching_doctors = get_matching_doctors_by_name(doctor_name)
    print_and_log(f"\nMatching doctors: {[doc['name'] for doc in matching_doctors]}")
    
    # Better debug: print id, name and clinic names for each matching doctor
    debug_list = []
    for d in matching_doctors:
        clinics = [c.get("name") for c in (d.get("clinics") or [])]
        debug_list.append({"id": d.get("id"), "name": d.get("name"), "clinics": clinics})
    print_and_log(f"\nMatching doctors (id, name, clinics): {debug_list}")

    if len(matching_doctors) > 0:
        # retain only relevant fields from the practo response
        return retain_relevant_fields(
            matching_doctors,
            # option_description_field="speciality_fee",
            option_description_field="clinic_speciality_fee",
            language=language,
        )

    return DIFF_LANG_MSGS["no_doc_for_docname"][language]

def validate_chosen_slot(date, chosen_time, available_slots):
    for slot in available_slots[0]:
        if (slot["date"] == date) and (slot["time"] == chosen_time):
            # slot is available -> check patient registration
            prnt.prYellow(f"{slot['time']} slot has been validated to be available")
            return True

    prnt.prYellow(f"{slot['time']} slot is not available")
    return False


def get_slot_procedure_id(doctor_name, hospital_name, appt_date, appt_time):
    """
    This function is used once the exact appointment slot has been chosen and we need the slot details like slot_id, procedure_id, to book the appoiontment.
    """
    print_and_log(
        f"\nGETTING SLOT DETAILS:\ndoctor_name: {doctor_name}\nhospital_name: {hospital_name}\nappt_date: {appt_date}\nappt_time: {appt_time}"
    )

    appt_date = ut.convert_to_iso8601_with_timezone(appt_date)
    appt_time = ut.convert_to_24_hour_format(appt_time)

    print_and_log(f"\nAPPT_time: {appt_time}")

    all_slots_for_that_date = find_slots_by_docname(
        doctor_name,
        hospital_name,
        start_date=appt_date,
        no_of_days=1,
        get_slot_details=True,
    )
    # all_slots_for_that_date is not always a dictionary. When the API returns an error (like {"meta":{"status":3,"message":"invalid date"}}), your find_slots_by_docname function returns a string (an error message from DIFF_LANG_MSGS["internal_error"][language]), not a dict.

    if not isinstance(all_slots_for_that_date, dict) or "days" not in all_slots_for_that_date:
        prnt.prRed(f"Null response received for available_slots\nResponse : {all_slots_for_that_date}")
        return None, None


    
    for day in all_slots_for_that_date["days"]:
        slot_date = day["date"]
        print_and_log(f"\nSlot Date: {slot_date}")
        if slot_date != appt_date:
            print_and_log(f"appt_date {appt_date} doesn't match slot date {slot_date}")
            continue

        # Found the matching slot date
        for slot in day["slots"]:
            for t in slot["appointment_times"]:
                time_str = f"{t['hour']}:{t['min']}"
                if time_str == appt_time:
                    # found the correct slot
                    print_and_log(
                        f"THIS IS APT TIME AND TIME STR :- : {time_str}, {appt_time}"
                    )
                    return slot.get("slot_id"), slot["procedures"][0]["id"]

    # TODO: Handle this exception
    prnt.prRed(
        f"Couldn't find any matching slot date and time for {appt_date} and {appt_time}"
    )


def prepare_booking_payload(
    doctor_name: str,
    hospital_name: str,
    appt_date,
    appt_time,
    patient_number: str,
    first_timer: int = 0,
):
    """
    Given the basic appointment booking details like doctor's name, hospital, date and time, prepare the complete payload for the appointment booking API by finding the slot_id, procedure_id, and formatting the date and time correctly.
    """
    slot_id, procedure_id = get_slot_procedure_id(
        doctor_name, hospital_name, appt_date=appt_date, appt_time=appt_time
    )
    print_and_log(
        f"SLOT DETAILS:\n\tslot_id: {slot_id}\n\tprocedure_id: {procedure_id}"
    )

    patient_number = ut.strip_phone_country_code(patient_number)

    return {
        "patient_mobile": patient_number,  # without the country code
        "appointment_slot_id": slot_id,
        "appointment_procedure_id": procedure_id,
        "appointment_source": "10",  # 21 CLIENT_PORTAL
        "appointment_time": f"{appt_date}T{appt_time}:00.000+00:00",  # 2017-03-28T14:20:00.000+00:00
        "appointment_type": "N",
        "first_timer": first_timer,
    }


def book_appointment(arguments: dict) -> dict | str:
    language = arguments.get("language", "English")
    appt_date = arguments.get("date")

    appointment_details = prepare_booking_payload(
        doctor_name=arguments.get("doctor_name"),
        hospital_name=arguments.get("hospital_name"),
        appt_date=appt_date,
        appt_time=arguments.get("time"),
        patient_number=arguments.get("patient_number"),
    )

    appointment_details.update(
        {
            "patient_name": arguments.get("patient_name"),
            "patient_mobile_country_code": "+91",
        }
    )

    response = call_create_appointment_api(appointment_details)
    print_and_log(f"\n\n\n\n appt_utils: 972 -> book_appointment  RESPONSE: \n {response}\n\n\n\n")
    # below code is to handle the case when the API returns a response with status 0 which means failure in booking the appointment
    if response and int(response.get("status")) != 1 :
        prnt.prRed("appointment booking failed" \
        "\nResponse: " + str(response)
        )
        print_and_log(f"response failed: {response}")
        #update session data to indicate that the appointment booking failed
        appointment_details.update(
            {
                "status": "failed",
                "error_message": response.get("message", "Unknown error occurred | error message not received from practo"),
                "appointment_id" : response.get("id", ""),

            }
        )
        db_ut.update_session_field(
            user_number=arguments.get("patient_number"),
            field_name="appointment_details",
            field_value=appointment_details,
        )

        return (
        DIFF_LANG_MSGS["internal_error"][language] 
        )
    
    try:
    # appointment booked successfully
        appointment_id = response.get("id")
    except Exception as e:
        print_and_log(f"Failed to fetch the Appointment ID from practo: {e}")

        return {
            "type": "appointment_booking",
            "status": "failed",
            "body_text": "I am unable to book the appointment for this slot at the moment. Please try again later.",
            "appointment_id": None,
            "amount": arguments.get("amount"),
        }

        
    user_friendly_date = ut.convert_date_format(appt_date)
    if not user_friendly_date:
        user_friendly_date = appt_date

    booked_message = DIFF_LANG_MSGS["booked_message"][language].format(
        doctor_name=arguments.get("doctor_name"),
        hospital_name=arguments.get("hospital_name"),
        date=user_friendly_date,
        time=ut.convert_to_am_pm(arguments.get("time")),
    )

    # TODO : Add booked appt details to session data
    db_ut.add_appointment_to_session(
        user_number=arguments.get("patient_number"),
        appointment_data={
            "doctor_name": arguments.get("doctor_name"),
            "hospital_name": arguments.get("hospital_name"),
            "type": "new_appointment",
            "booking_datetime": int(time.time() * 1000),
            "payment": False,
            "date": user_friendly_date,
            "time": ut.convert_to_am_pm(arguments.get("time")),
            "appointment_id": appointment_id,
        },
    )

    patient_number = arguments.get("patient_number")
    patient_name = arguments.get("patient_name")
    # hospital_name = arguments.get("hospital_name")
    amount = int(arguments.get("amount", 0))
    raw_hospital = arguments.get("hospital_name", "gurgaon")

    # Normalize to match SITE_IDS
    if "delhi" in raw_hospital.lower():
        hospital_name = "delhi"
    elif "gurgaon" in raw_hospital.lower():
        hospital_name = "gurgaon"
    else:
        hospital_name = "other"

    print_and_log(f" Normalized hospital name: {hospital_name}")

    session_id = his_api.login_and_get_session_id(hospital_name)

    # session_id = his_api.login_and_get_session_id(hospital_name)
    response = his_api.call_get_user_info_api(patient_number, session_id)
    #prnt.prPurple(f"Response type from HIS API: {type(response)}")

    is_registered = False
    mrno = None

    try:
        patient_list = response.json().get("data", {}).get("patient", [])
        for patient in patient_list:
            if ut.remove_title_from_name(patient.get("PatientName", "")) == ut.remove_title_from_name(patient_name):
                is_registered = True
                mrno = patient.get("MRNO")
                break
    except:
        pass

    payment_payload = {
        "amount": amount,
        "hospital_name": hospital_name,
        "language": language,
        "patient_name": patient_name,
        "patient_number": patient_number,
        "appointment_id": appointment_id,
        "registration_fee":REGISTRATION_FEE,
        "doctor_name": arguments.get("doctor_name"),
    }

    if is_registered:
        payment_payload["mrno"] = mrno
        payment_payload["registration_fee"] = 0
        db_ut.update_session_field(patient_number, "is_registered", True)
        send_to_payment_gateway(payment_payload)
    else:
        payment_payload["amount"] = amount
        payment_payload["registration_fee"] = REGISTRATION_FEE
        payment_payload["total_amount"] = amount + REGISTRATION_FEE
        payment_payload["mrno"] = None
        db_ut.update_session_field(patient_number, "is_registered", False)
        send_new_user_to_payment_gateway(payment_payload)

    return {
        "type": "appointment_booking",
        "status": "success",
        "body_text": booked_message,
        "appointment_id": appointment_id,
        "amount": arguments.get("amount"),
    }


def reschedule_appointment(arguments: dict) -> dict | str:
    reschedule_details = prepare_booking_payload(
        doctor_name=arguments.get("doctor_name"),
        hospital_name=arguments.get("hospital_name"),
        appt_date=arguments.get("new_date"),
        appt_time=arguments.get("new_time"),
        patient_number=arguments.get("patient_number"),
    )

    reschedule_details.update(
        {
            "original_appointment_id": arguments.get("original_appointment_id"),
        }
    )

    language = arguments.get("language", "English")
    response = call_reschedule_appointment_api(reschedule_details)
    if not response:
        prnt.prRed("Got null response from reschedule API")
        # # TODO (M): Only for local testing for Megha
        # response = {
        #     "status": 1,
        #     "message": "Appointment rescheduled succesfully!",
        #     "id": "1234567890",
        # }

        return (
            DIFF_LANG_MSGS["internal_error"][language]
        )

    if response.get("status") == 1:
        # appointment rescheduled successfully
        rescheduled_message = DIFF_LANG_MSGS["rescheduled_message"][language].format(
            doctor_name=arguments.get("doctor_name"),
            hospital_name=arguments.get("hospital_name"),
            new_date=arguments.get("new_date"),
            new_time=arguments.get("new_time"),
        )
        
        db_ut.add_appointment_to_session(
            user_number=arguments.get("patient_number"),
            appointment_data={
                "doctor_name": arguments.get("doctor_name"),
                "hospital_name": arguments.get("hospital_name"),
                "type": "reschedule_appointment",
                "booking_datetime": int(time.time() * 1000),
                "payment": False,
                "date": arguments.get("new_date"),
                "time": arguments.get("new_time"),
            },
        )


        return {
            "type": "appointment_booking",
            "status": "success",
            "body_text": rescheduled_message,
            "appointment_id": arguments.get("orig_appointment_id"),
            "amount": arguments.get("new_amount"),
        }

    prnt.prRed("Status of response from reschedule API is not 1")

    # return "I'm afraid I couldn't reschedule your appointment due to some internal error. Would you like me to connect you to an agent from CK Birla Hospital?"
    return (
        DIFF_LANG_MSGS["internal_error"][language] 
    )


def cancel_appointment(arguments: dict) -> dict | str:

    mobile = arguments.get("patient_number")
    if len(mobile) == 12:
        mobile = mobile[2:]  # Remove the first two digits

    cancel_details = {
        "appointment_id": arguments.get("appointment_id"),
        "mobile": mobile,
    }

    language = arguments.get("language", "English")
    response = call_cancel_appointment_api(cancel_details)
    
    print_and_log(f"\n appt_utils: 1218 -> CANCEL APPOINTMENT RESPONSE: \n {response}")

    if not response:
        prnt.prRed("Got null response from cancel API")
        # # TODO (M): Only for local testing for Megha
        # response = {
        #     "status": 1,
        #     "message": "Appointment cancelled successfully !",
        # }

        return (
            DIFF_LANG_MSGS["internal_error"][language] 
        )

    if response.get("status") == 1:
        # appointment rescheduled successfully
        cancelled_message = DIFF_LANG_MSGS["cancelled_message"][language].format(
            doctor_name=arguments.get("doctor_name"),
            hospital_name=arguments.get("hospital_name"),
        )

        db_ut.add_appointment_to_session(
            user_number=arguments.get("patient_number"),
            appointment_data={
                "doctor_name": arguments.get("doctor_name"),
                "hospital_name": arguments.get("hospital_name"),
                "type": "cancel_appointment",
                "booking_datetime": int(time.time() * 1000),
                "payment": False,
                "appointment_id": arguments.get("appointment_id"),
            },
        )

        return {
            "type": "appointment_booking",
            "status": "success",
            "body_text": cancelled_message,
        }

    prnt.prRed("Status of response from cancel API is not 1")

    # return "I'm afraid I couldn't reschedule your appointment due to some internal error. Would you like me to connect you to an agent from CK Birla Hospital?"
    return DIFF_LANG_MSGS["internal_error"][language] 


def send_to_payment_gateway(arguments: dict) -> str | None:
    """Creates payment link for an already-registered user to click on and complete the payment."""
    # TODO : save pay now as true in session data
    db_ut.update_session_field(
        user_number=arguments.get("patient_number"),
        field_name="payment_status",
        field_value=True,
    )
    
    db_ut.update_session_field(
        user_number=arguments.get("patient_number"),
        field_name="is_registered",
        field_value=True,
    )
    if arguments.get("is_registered", True):
        registration_fee = 0
    amount = arguments.get("amount")
    total_amount = amount + registration_fee
    hospital_name = arguments.get("hospital_name")
    language = arguments.get("language", "English")

    # if ("demo" in hospital_name.lower()) or ("other" in hospital_name.lower()):
    #     hospital_name = "gurgaon"  # TODO (M): For testing. Remove before deployment.

    if hospital_name.lower() not in ["gurgaon", "delhi"]:
        prnt.prRed(f"Invalid hospital name: {hospital_name}")
        # TODO : Shouldn't return None
        return None

    patient = dc.Patient(
        phone=arguments.get("patient_number"),
        name=arguments.get("patient_name"),
        mrno=arguments.get("mrno"),
        hospital=hospital_name,
        language=language,
    )
    # prnt.prLightPurple(f"\nPatient details before creating payment link: {patient}")

    # Create the unique payment link using the payment gateway

    body_text = DIFF_LANG_MSGS["make_payment"][language]

    temp = {
        "type": "karix_order_details",
        "body_text": body_text,
        "button_text": DIFF_LANG_MSGS["payment_button"][language],
        # "button_url": link,
        "order_data": {"total_amount":total_amount,"amount": amount, "registration_fee": registration_fee},
        "patiet_details": dataclasses.asdict(patient),
    }


    print_and_log(f"Payload sent to Payment Gateway: \n \n {temp} ")

    return {
        "type": "karix_order_details",
        "body_text": body_text,
        "button_text": DIFF_LANG_MSGS["payment_button"][language],
        # "button_url": link,
        "order_data": {"total_amount":total_amount,"amount": amount, "registration_fee": registration_fee},
        "patiet_details": dataclasses.asdict(patient),
        "is_registered": True
    }


def send_new_user_to_payment_gateway(arguments: dict) -> str | None:
    """Creates payment link for a new user to click on and complete the payment."""
    # TODO : save pay now as true in session data
    db_ut.update_session_field(
        user_number=arguments.get("patient_number"),
        field_name="payment_status",
        field_value=True,
    )

    db_ut.update_session_field(
        user_number=arguments.get("patient_number"),
        field_name="is_registered",
        field_value=False,
    )
    print_and_log(f"send_new_user_to_payment_gateway -> arguments = {arguments}")
    # total_amount = arguments.get("total_amount")
    # registration_fee = arguments.get("registration_fee", 0)
    doctor_name = arguments.get("doctor_name")
    language = arguments.get("language", "English")
    
    print("---------------GETTING doctor's fee----------------")
    doctor_fee = get_doctor_fee_value({
        "doctor_name": doctor_name,
        "language": language,
        "patient_number": arguments.get("patient_number")
    })
    
    if doctor_fee > 0:
        print("Doctor fee is present:", doctor_fee)
        base_amount = doctor_fee
    else:
        print("No doctor fee present")
        base_amount = arguments.get("amount", 0)

    registration_fee = REGISTRATION_FEE
    amount = base_amount + registration_fee

    hospital_name = arguments.get("hospital_name")
    language = arguments.get("language", "English")


    # if ("demo" in hospital_name.lower()) or ("other" in hospital_name.lower()):
    #     hospital_name = "gurgaon"  # TODO (M): For testing. Remove before deployment.

    if hospital_name.lower() not in ["gurgaon", "delhi"]:
        prnt.prRed(f"Invalid hospital name: {hospital_name}")
        # TODO : Shouldn't return None
        return None

    patient = dc.Patient(
        phone=arguments.get("patient_number"),
        name=arguments.get("patient_name"),
        dob=arguments.get("dob"),
        # email=arguments.get("email"),
        gender=arguments.get("gender"),
        address=arguments.get("address"),
        hospital=hospital_name,
        language=language,
    )
    # prnt.prLightPurple(f"\nPatient details before creating payment link: {patient}")

    # Create the unique payment link using the payment gateway
 
    body_text = DIFF_LANG_MSGS["make_payment"][language]
    temp = {
        "type": "karix_order_details",
        "body_text": body_text,
        "button_text": DIFF_LANG_MSGS["payment_button"][language],
        # "button_url": link,
        "order_data": {"amount": amount,"base_amount":base_amount, "registration_fee": registration_fee}, 
        "patiet_details": dataclasses.asdict(patient),
    }
    print_and_log(f"Payload sent to Payment Gateway for New User: \n \n {temp} ")

    return {
        "type": "karix_order_details",
        "body_text": body_text,
        "button_text": DIFF_LANG_MSGS["payment_button"][language],
        # "button_url": link,
        "order_data": {"amount": amount,"base_amount":base_amount, "registration_fee": registration_fee}, 
        "patiet_details": dataclasses.asdict(patient),
        "is_registered": False
    }
    # if link:  # link successfully created
    #     return {
    #         "type": "payment_cta_url",
    #         "body_text": body_text,
    #         "button_text": DIFF_LANG_MSGS["payment_button"][language],
    #         "button_url": link,
    #     }

    #return None

def filterout_all_past_appointments(appointments):
    # Get the current time
    current_time = datetime.now(ZoneInfo("Asia/Kolkata"))

    current_time = current_time.replace(tzinfo=None)

    # Filter out appointments with past appointment_time
    filtered_appointments = [
        appt
        for appt in appointments
        if datetime.fromisoformat(appt["appointment_time"][:-6]) >= current_time
        and appt.get("status") == "active"
    ]
    print_and_log(filtered_appointments)
    return filtered_appointments


def fetch_appointments_for_this_number(arguments: dict) -> dict | str:
    """
    Fetches all the appointments booked against this number for 24 hours from the specified date.
    """
    patient_number = ut.strip_phone_country_code(arguments["patient_number"])
    purpose = arguments.get("purpose", "")
    mrno = arguments.get("mrno")
    language = arguments.get("language", "English")

    # print(f"Appointment date: {appointment_date}")
    # TODO: Use the current date after discussion with Practo
    response = call_fetch_appointments_by_number_api(
        patient_number, date_since=str(date.today())
    )  # - timedelta(days=15))
    # response =
    if not response:
        prnt.prRed("Got null response from fetch appts API")
        # TODO (M): Only for local testing for Megha
        # response = APPTS
        return (
            DIFF_LANG_MSGS["internal_error"][language] 
        )

    # filter these only for future appointments
    all_appointments = response["data"]["appointments"]
    print_and_log(
        f"\nFound {len(all_appointments)} by this number. Now filtering for future appts.\n"
    )
    future_appointments = filterout_all_past_appointments(all_appointments)
    print_and_log(f"\nAll future appointments : {future_appointments}")

    # TODO: Is this still needed?
    appointments_with_this_number = [
        appt for appt in future_appointments if appt["patient_phone"] == patient_number
    ]
    prnt.prLightPurple(
        f"\nFound {len(appointments_with_this_number)} appointments for this number"
    )

    relevant_appointments = appointments_with_this_number
    if purpose == "pay_for_appointment":
        # filter appointments by patient name
        # relevant_appointments = [
        #     appt
        #     for appt in relevant_appointments
        #     if appt["appointment_patient_name"].lower() in patient_name.lower()
        # ]
        prnt.prLightPurple(
            f"\nFound {len(relevant_appointments)} appointments for this user"
        )

    if len(relevant_appointments) > 0:
        relevant_details = [
            {
                "id": appt["appointment_id"],
                "patient_name": appt["appointment_patient_name"],
                "mrno": mrno,
                "doc_date_time": (
                appt["doctor_name"]
                + ", "
                + ut.convert_iso8601_to_date_time(appt["appointment_time"])[0]
                + ", "
                + ut.convert_iso8601_to_date_time(appt["appointment_time"])[1]
                + ", "
                + appt.get("clinic_name", "")
                ),
                "slot_id": appt["slot_id"],
                "hospital_name": appt.get("clinic_name", ""),
                "procedure_id": appt["procedure_id"],
                # "doc_hospital": appt["doctor_name"] + ", " + appt["clinic_name"],
                "amount": appt["amount"],
                # "prepaid": appt["prepaid"],
                # "payment_status": appt["payment_status"],
            }
            for appt in relevant_appointments
        ]

        print_and_log(f"\n{relevant_details}")

        # TODO: Customise this body_text based on the purpose. Sometimes, the user might just want to see all their booked appointments.
        body_text = DIFF_LANG_MSGS["choose_an_appointment"][language]
        return {
            "type": "appointments_list",
            "body_text": body_text,
            "options_heading": "Your Appointments",
            "options": relevant_details,
            "option_title_field": "patient_name",
            "option_description_field": "doc_date_time",
        }

    return DIFF_LANG_MSGS["no_appts_for_number"][language]

def show_appointments_for_this_number(arguments: dict) -> dict | str:
    """
    Fetches and shows all the appointments booked against this number for 24 hours from the specified date.
    """
    patient_number = ut.strip_phone_country_code(arguments["patient_number"])
    purpose = arguments.get("purpose", "")
    mrno = arguments.get("mrno")
    language = arguments.get("language", "English")

    # print(f"Appointment date: {appointment_date}")
    # TODO: Use the current date after discussion with Practo
    response = call_fetch_appointments_by_number_api(
        patient_number, date_since=str(date.today())
    )  # - timedelta(days=15))
    # response =
    if not response:
        prnt.prRed("Got null response from fetch appts API")
        # TODO (M): Only for local testing for Megha
        # response = APPTS
        return (
            DIFF_LANG_MSGS["internal_error"][language] 
        )

    # filter these only for future appointments
    all_appointments = response["data"]["appointments"]
    print_and_log(
        f"\nFound {len(all_appointments)} by this number. Now filtering for future appts.\n"
    )
    future_appointments = filterout_all_past_appointments(all_appointments)
    print_and_log(f"\nAll future appointments : {future_appointments}")

    # TODO: Is this still needed?
    appointments_with_this_number = [
        appt for appt in future_appointments if appt["patient_phone"] == patient_number
    ]
    prnt.prLightPurple(
        f"\nFound {len(appointments_with_this_number)} appointments for this number"
    )

    relevant_appointments = appointments_with_this_number
    if purpose == "pay_for_appointment":
        # filter appointments by patient name
        # relevant_appointments = [
        #     appt
        #     for appt in relevant_appointments
        #     if appt["appointment_patient_name"].lower() in patient_name.lower()
        # ]
        prnt.prLightPurple(
            f"\nFound {len(relevant_appointments)} appointments for this user"
        )

    if len(relevant_appointments) > 0:
        relevant_details = [
            {
                "id": appt["appointment_id"],
                "patient_name": appt["appointment_patient_name"],
                "mrno": mrno,
                "doc_date_time": (
                appt["doctor_name"]
                + ", "
                + ut.convert_iso8601_to_date_time(appt["appointment_time"])[0]
                + ", "
                + ut.convert_iso8601_to_date_time(appt["appointment_time"])[1]
                + ", "
                + appt.get("clinic_name", "")
                ),
                "slot_id": appt["slot_id"],
                "hospital_name": appt.get("clinic_name", ""),
                "procedure_id": appt["procedure_id"],
                # "doc_hospital": appt["doctor_name"] + ", " + appt["clinic_name"],
                "amount": appt["amount"],
                # "prepaid": appt["prepaid"],
                # "payment_status": appt["payment_status"],
            }
            for appt in relevant_appointments
        ]

        print_and_log(f"\n{relevant_details}")

        # TODO: Customise this body_text based on the purpose. Sometimes, the user might just want to see all their booked appointments.
        body_text = DIFF_LANG_MSGS["show_appointments"][language]
        return {
            "type": "appointments_list",
            "body_text": body_text,
            "options_heading": "Your Appointments",
            "options": relevant_details,
            "option_title_field": "patient_name",
            "option_description_field": "doc_date_time",
        }

    return DIFF_LANG_MSGS["no_appts_for_number"][language]


def has_future_appointments_for_number(arguments: dict) -> bool:
    """
    Returns True if there are any future appointments for this phone number, else False.
    """
    patient_number = ut.strip_phone_country_code(arguments["patient_number"])
    response = call_fetch_appointments_by_number_api(
        patient_number, date_since=str(date.today())
    )
    if not response:
        return False
    all_appointments = response["data"]["appointments"]
    future_appointments = filterout_all_past_appointments(all_appointments)
    appointments_with_this_number = [
        appt for appt in future_appointments if appt["patient_phone"] == patient_number
    ]
    return len(appointments_with_this_number) > 0


if __name__ == "__main__":
    # print_and_log(
    #     get_doctor_slots(
    #         {
    #             "date": "2024-12-28",
    #             "doctor_name": "Aruna Kalra",
    #             "hospital_name": "Gurgaon",
    #         }
    #     )
    # )
    print_and_log(
        get_speciality_code_by_speciality_name(
            "0b3edc1e-ebe2-4d80-b994-b48d6fd592c8", "Gynaecolog"
        )
    )
# CLINIC_IDS = {
#     "gurgaon": "962973a4-1590-4ec6-b83e-0966accb6db2",
#     "delhi": "0b3edc1e-ebe2-4d80-b994-b48d6fd592c8",
#     "punjabi bagh": "0b3edc1e-ebe2-4d80-b994-b48d6fd592c8",
#     "demo": "fbe6d103-4d96-4b97-9da7-57776b5063e8",  # demo hospital id from API
# }

# 2025-01-03T14:45:00.000+00:00

# This is create appointment data :-
#  {
#   "patient_name": "rahul Singh",
#   "patient_mobile": "9876543210",
#   "patient_mobile_country_code": "+91",
#   "patient_registration_number": "TEST",
#   "appointment_slot_id": "690e0588-db42-4471-9e8b-5c62f0947fd7",
#   "appointment_procedure_id": "f103cdd6-7ce6-432d-94a3-11f93d63284e",
#   "appointment_source": "10",
#   "appointment_time": "2025-01-03T14:45:00.000+00:00",
#   "appointment_type": "N",
#   "first_timer": 1
# }


# def get_closest_time_slots(slots, target_time, preferred_date=None):
#     target_time = ut.convert_to_24_hour_format(target_time)
#     if preferred_date:
#         target_time = f"{preferred_date.strip()} {target_time}"
#     else:
#         target_time = f"{ut.get_current_date().split('T')[0]} {target_time}"
#     print_and_log("Current time is :",target_time)
#     target_date = datetime.strptime(target_time, "%Y-%m-%d %H:%M")

#     slots = [{
#             "id": i + 1,
#             "title": f"{el.get('date').split('T')[0]} {el.get('hour')}:{el.get('min')}",
#             "description": f"Availability  {el.get('available')}"
#             } for i, el in enumerate(slots or [])]
#     slots = [el for el in slots if "True" in el['description']]

#     print_and_log("\n SLOTS ARE : ", slots)
#     sorted_slots = sorted(
#         [
#             {
#                 **slot,
#                 'diff_ms': abs((datetime.strptime(slot['title'], "%Y-%m-%d %H:%M") - target_date).total_seconds())
#             }
#             for slot in slots
#         ],
#         key=lambda x: x['diff_ms']
#     )[:10]

#     sorted_slots = sorted(sorted_slots, key=lambda x: x['id'])

#     return [
#         {
#             'id': slot['id'],
#             'title': ut.convert_to_am_pm(slot['title']),
#             'description': slot['description'],
#         }
#         for slot in sorted_slots
#     ]


# def filter_slots(current_datetime_str, slots, days_no=7):
#     # Parse the current date and time from the string
#     current_datetime = datetime.strptime(current_datetime_str, "%Y-%m-%d %H:%M")

#     # Get the first slot time and calculate the end time (168 hours from first slot)
#     first_slot_time = current_datetime
#     end_time = first_slot_time + timedelta(hours= 24*days_no)
#     print_and_log("first slot time is :",first_slot_time)

#     # Filter slots within the range between the first slot time and 168 hours after it
#     filtered_slots = [
#         slot for slot in slots
#         if first_slot_time <= datetime.strptime(slot["date"], "%Y-%m-%d %H:%M") <= end_time
#         and datetime.strptime(slot["date"], "%Y-%m-%d %H:%M") >= current_datetime
#     ]

#     return filtered_slots

