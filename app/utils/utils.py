import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.lsq_apis as lsq
import app.utils.llm_utils as llm_ut
import app.utils.print_utils as prnt
from app.constants.hospitals import CLINIC_IDS
import app.utils.db_utils as db_ut
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import re
import json
from app.constants.language_mapping import DIFF_LANG_MSGS
from app.src.logger import print_and_log


def get_current_date():
    # TODO: This can be made much simpler

    # Define the India timezone
    india_timezone = ZoneInfo("Asia/Kolkata")

    # Get the current date in IST
    current_date_india = datetime.now(india_timezone).date()

    # Convert the current date to UTC midnight
    utc_midnight = datetime(
        current_date_india.year,
        current_date_india.month,
        current_date_india.day,
        0,
        0,
        0,
        tzinfo=timezone.utc,
    )

    # Format the date as ISO string ending with T00:00:00+00:00
    formatted_date = utc_midnight.isoformat()

    return formatted_date


def get_tomorrow_date():
    # TODO: This can be made much simpler + this is sort of redundant. Use get_current_date() function to get this somehow

    # Define the India timezone
    india_timezone = ZoneInfo("Asia/Kolkata")

    # Get the current date in IST
    today = datetime.now(india_timezone).date()
    tomorrow = today + timedelta(days=1)

    # Convert the current date to UTC midnight
    tomorrow_utc = datetime(
        tomorrow.year,
        tomorrow.month,
        tomorrow.day,
        0,
        0,
        0,
        tzinfo=timezone.utc,
    )

    # Format the date as ISO string ending with T00:00:00+00:00
    tomorrow_iso = tomorrow_utc.isoformat()

    return tomorrow_iso


def format_date(date_str, output_format="ISO"):
    try:
        # Convert string to datetime object
        date_obj = datetime.strptime(date_str, "%Y-%m-%d")

        # Format as requested
        if output_format == "MMM DD, YYYY":
            return date_obj.strftime("%b %d, %Y")

        # if output_format == "ISO":
        return (
            date_obj.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            + "+00:00"
        )
    except Exception as e:
        prnt.prRed(f"Exception while formatting the date to ISO format: {e}")
        return None


def strip_phone_country_code(phone_number):
    # remove the leading country code from the phone number, if present
    matches = re.search(r"\+?(91)? ?(\d{10})", phone_number)
    phone_number = matches.group(2)
    print_and_log(f"PHONE NUMBER: {phone_number}")

    return phone_number


def get_function_call_result_message(tool_id, arguments, result_name, result):
    """
    Format the result of a tool run in the format required by the LLM.
    """

    params = {a: arguments[a] for a in arguments}
    params[result_name] = result

    function_call_result_message = {
        "role": "tool",
        "content": json.dumps(params),
        "tool_call_id": tool_id,
    }

    return function_call_result_message


def convert_to_24_hour_format(time_str):
    """
    Convert a time string in the am/pm format to the 24-hour format.
    """

    # Regular expression to match formats like "1pm", "1:15pm", "1 pm", "1:15 pm", "3:4pm"
    pattern = r"(\d{1,2})(?::(\d{1,2}))?\s?(am|Am|aM|pm|Pm|pM|AM|PM)?"
    match = re.match(pattern, time_str.strip())

    if not match:
        raise ValueError(f"Invalid time format: {time_str}")

    hours = int(match.group(1))
    minutes = int(match.group(2) or 0)  # Default to 0 if no minutes are specified
    meridian = match.group(3).lower() if match.group(3) else ""

    if meridian == "pm" and hours != 12:
        hours += 12
    elif meridian == "am" and hours == 12:
        hours = 0

    # Format to ensure two-digit hours and minutes
    return f"{hours:02}:{minutes:02}"


def convert_to_am_pm(time_str):
    """
    Convert a time string the 24-hour format to the am/pm format.
    """

    hour_min = time_str.split(":")
    hour = int(hour_min[0])
    minute = hour_min[1]
    # print_and_log(f"\nOriginal hour and minute: {hour}, {minute}")

    am_pm = "am"

    if hour > 12:
        hour = hour - 12
        am_pm = "pm"
    elif hour == 0:
        hour = 12
    elif hour == 12:
        am_pm = "pm"

    return str(hour) + ":" + minute + " " + am_pm


def convert_to_iso8601_with_timezone(date_str):
    """
    Converts a date string in "YYYY-MM-DD" format to "YYYY-MM-DDT00:00:00+00:00" format.

    Args:
        date_str (str): The input date string in "YYYY-MM-DD" format.

    Returns:
        str: The formatted date string in "YYYY-MM-DDT00:00:00+00:00" format.
    """
    try:
        # Parse the input date string
        date = datetime.strptime(date_str, "%Y-%m-%d")
        # Convert to ISO 8601 format with timezone
        formatted_date = date.strftime("%Y-%m-%dT%H:%M:%S+05:30")
        return formatted_date
    except ValueError:
        return date_str


def get_clinic_id(hospital_name: str) -> str | None:
    "Return the hospital's id based on its full or partial name"
    print_and_log(f"Inside get_clinic_id: {hospital_name}")

    if not hospital_name:
        prnt.prRed("Hospital name is null.")
        return None

    for location, clinic_id in CLINIC_IDS.items():
        if location in hospital_name.lower():
            return clinic_id

    return CLINIC_IDS[hospital_name]


def delete_transcribed_file(file_path):
    """
    Deletes the file at the specified path.

    :param file_path: The path to the file to be deleted.
    """
    try:
        if os.path.exists(file_path):
            # os.remove(file_path)
            print_and_log(f"File deleted successfully: {file_path}")
        else:
            print_and_log(f"File not found: {file_path}")
    except Exception as e:
        print_and_log(f"An error occurred while deleting the file: {e}")


def convert_iso8601_to_date_time(datetime_str):
    """
    Split a datetime string in the YYYY:MM:DDTHH:MM:SS.000+00.00 to date in DD:MMM:YYYY format and time in HH:MM am/pm format.
    """
    # Parse the string into a datetime object, ignoring the timezone
    parsed_datetime = datetime.fromisoformat(datetime_str)

    # Extract the date and time parts
    date_part = parsed_datetime.strftime("%d %b %Y")  # This gives 'DD MMM YYYY'
    time_part = parsed_datetime.strftime("%H:%M")  # This gives the 'HH:MM'
    time_part = convert_to_am_pm(time_part)

    # print_and_log(f"Date: {date_part}, time: {time_part}")

    return date_part, time_part


def summarise_and_dispose_call(arguments: dict):
    """
    Summarise and dispose the call if the conversation has ended.
    """

    user_name = arguments.get("patient_name")
    user_number = arguments.get("patient_number")
    user_number_without_91 = arguments.get(
                                            "user_number_without_91",
                                            user_number[-10:] if user_number.startswith("91") and len(user_number) == 12 else user_number
                                                )
    callback = arguments.get("callback", False)
    session_status = arguments.get("status", "completed")
    disposition_status = False
    gender = arguments.get("gender")
    address = arguments.get("address")


    # if callback:
    #     message = "You'll receive a call from one of our agents on this phone number shortly. Is there anything else I could help you with in the meantime?"

    # TODO (M): Temporarily hard-coding it to 'No'. Remove this before deployment.
    print(f"CALLBACK :{callback}")
   

    # Generate the conversation summary and assign a disposition
    disposition, sub_disposition = None, None
    summary = llm_ut.get_summary(user_number)
    
    
    if summary:
        summary_text = summary.get("summary")
        gender = summary.get("gender")
        address = summary.get("address")
        user_name = summary.get("patient_name")
        callback = summary.get("callback", False)
    
    #callback = os.getenv("HUMAN_AGENT_CALLBACK_FLAG", "No")

    print_and_log(f"####################  \n\n callback = {callback} \n\n #############")

         
    if summary_text != "An error occurred":
        disposition, sub_disposition = llm_ut.get_disposition(summary_text)

    # Prepare payload for LSQ API
    other_details = []
    if user_name:
        name_parts = user_name.split()
        other_details.append(
            {"Attribute": "FirstName", "Value": " ".join(name_parts[0:-1])}
        )
        if len(name_parts) > 1:
            other_details.append({"Attribute": "LastName", "Value": name_parts[-1]})

    if gender:
        other_details.append({"Attribute": "mx_Gender", "Value": gender})

    if address:
        other_details.append(
            {"Attribute": "mx_Street1", "Value": address}
        )

    # Create or update this lead in LSQ to trigger the call from a human agent
    response = lsq.create_or_update_lead(
        phone=user_number_without_91,  # TODO (M): Check the format the number needs to be in
        conversation_summary=summary_text,
        disposition=disposition,
        sub_disposition=sub_disposition,
        call_human_agent=callback,
        other_details=other_details,
    )

    prnt.prPurple(f"RESPONSE STATUS FROM LSQ API : {response.get('Status')}")
    if response.get("Status") == "Success":
        disposition_status = True

    # if session_status == "completed":
    #     # TODO (M): how to save the last bot_message in the conversation history
    #     db_ut.move_completed_session(user_number, disposition_status)

    if disposition_status:
        return "success"

    return "failed"


def convert_date_format(date_string):
    """
    Convert a date from YYYY-MM-DD format to DD/MM/YYYY format.

    :param date_string: str - The date in YYYY-MM-DD format
    :return: str - The date in DD/MM/YYYY format
    """
    try:
        # Split the date string by the '-' separator
        year, month, day = date_string.split("-")
        # Return the date in DD/MM/YYYY format
        return f"{day}/{month}/{year}"
    except ValueError:
        raise ValueError("Invalid date format. Expected YYYY-MM-DD.")


def get_location_from_hospital_name(hospital_name):
    location = hospital_name.replace("CK Birla", "")
    location = location.replace("Hospital", "")
    location = location.replace("-", "")
    return location.strip()


def remove_title_from_name(name):
    # Remove title like Mr., Mrs., Ms. or Miss
    return re.sub(
        r"^(Mr\.?|Mrs\.?|Ms\.?|Miss)\s+", "", name.strip(), flags=re.IGNORECASE
    ).capitalize()


if __name__ == "__main__":
    print_and_log(format_date("2025-02-29"))
