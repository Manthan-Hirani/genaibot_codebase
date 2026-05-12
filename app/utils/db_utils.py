from pymongo import MongoClient
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import uuid
import os
import sys
from dotenv import load_dotenv



sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.utils as ut
import app.utils.whatsapp_utils as wa_ut
import app.utils.print_utils as prnt
from app.constants.language_mapping import DIFF_LANG_MSGS
import json

from app.src.logger import print_and_log

load_dotenv()

mongo_uri = os.getenv("MONGO_URI")
mongo_database=os.getenv("MONGO_DATABASE")
print(f'mongo_db= {mongo_database}')
# MongoDB client setup
client = MongoClient(mongo_uri)  # TODO (J): Exception handling
db = client[mongo_database]
conversations_collection = db.conversations
active_sessions_collection = db.active_sessions


def get_user_conversation(user_number):
    """
    Fetch the conversation for a specific user from the active sessions collection.
    If the user doesn't exist, create one and return the new user data.
    If the last session's status is not active or the last session was more than 10 minutes ago, create a new session.
    Otherwise, return the last active session.
    """
    # Fetch the user document from active_sessions_collection
    user_data = active_sessions_collection.find_one({"user_number": user_number})

    if not user_data:
        
        prnt.prYellow(
            "\nCreating new session because this user not present in active sessions"
        )
        new_user_data = create_new_session(user_number)
        new_user_session = new_user_data
        return {"session_data": new_user_session}
        

    # Retrieve the last session from active sessions
    last_session = user_data["sessions"]

    return {"session_data": last_session}

def get_user_past_conversation(user_number):
    """
    Fetch the conversation for a specific user from the active sessions collection.
    Return the session with the latest last_message_timestamp.
    """
    user_data = conversations_collection.find_one({"user_number": user_number})

    if not user_data:
        prnt.prYellow("\nCreating new session because this user not present in active sessions")
        
        return {"session_data": {}}

    sessions = user_data.get("sessions")

    # Case 1: if sessions is a single dict, not a list
    if isinstance(sessions, dict):
        return {"session_data": sessions}

    # Case 2: if sessions is a list, get the one with latest last_message_timestamp
    if isinstance(sessions, list):
        # Sort sessions by last_message_timestamp in descending order and pick the first
        latest_session = max(
            sessions,
            key=lambda s: s.get("last_message_timestamp", "")
        )  # Default to the last session
        return {"session_data": latest_session}

    # Fallback if sessions is not in expected format
    prnt.prRed("\nSession data is not in expected format")
    return {"session_data": None}



def create_new_session(user_number):
    """
    Create a new session for the given user.
    If the last session was completed or the timestamp is more than 10 minutes old, create a new session.

    Args:
        user_number (str): The unique identifier for the user.

    Returns:
        dict: The newly created session object.
    """
    # prnt.prYellow("Creating new session")
    timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
    timestamp_part = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d-%m-%Y-%H-%M")

    # Create a short UUID or full UUID
    unique_id = str(uuid.uuid4())

    # Combine them
    session_id = f"{timestamp_part}-{unique_id}"

    # Create a new session object
    new_session = {
        "id": session_id,
        "conversation": [],
        "summarised_and_disposed": False,
        "last_message_timestamp": timestamp,
        "status": "active",
        "language": "English",
        "appointment_details" : [],
        "payment_status" : False
    }

    active_sessions_collection.insert_one(
        {"user_number": user_number, "sessions": new_session}
    )

    return new_session

def add_appointment_to_session(user_number, appointment_data):
    """
    Appends a new appointment object to the appointment_details list.
    Use this when a NEW booking or rescheduling occurs.
    """
    try:
        result = active_sessions_collection.update_one(
            {"user_number": user_number},
            {
                "$push": {
                    "sessions.appointment_details": appointment_data
                }
            }
        )
        if result.modified_count:
            print_and_log(f"New appointment appended for user {user_number}")
    except Exception as e:
        print_and_log(f"Error appending appointment: {e}")


def update_latest_appointment(user_number, update_fields):
    """
    Updates the LAST appointment in the list safely.
    Solves the 'empty list' problem by creating a blank entry if none exists.
    """
    try:
        # 1. Fetch the current session to get the list
        session_doc = active_sessions_collection.find_one({"user_number": user_number})

        if not session_doc or "sessions" not in session_doc:
            print_and_log(f"No session found for {user_number}")
            return

        # 2. Get the list (default to empty list if missing)
        details_list = session_doc["sessions"].get("appointment_details", [])

        # 3. THE FIX: Check if list is empty
        if not details_list:
            # List is empty, so we create a new blank entry first
            details_list.append({})

            # 4. Now safely update the last item [-1]
        # We update the dictionary with the new fields (e.g., payment=True)
        details_list[-1].update(update_fields)

        # 5. Save the modified list back to MongoDB
        active_sessions_collection.update_one(
            {"user_number": user_number},
            {
                "$set": {
                    "sessions.appointment_details": details_list
                }
            }
        )
        print_and_log(f"Latest appointment updated for user {user_number}")

    except Exception as e:
        print_and_log(f"Error updating latest appointment: {e}")


def create_new_user_conversation(user_number):
    """Create a new conversation template for the user."""
    timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
    timestamp_part = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d-%m-%Y-%H-%M")

    # Create a short UUID or full UUID
    unique_id = str(uuid.uuid4())

    # Combine them
    session_id = f"{timestamp_part}-{unique_id}"

    return {
        "user_number": user_number,
        "sessions": [
            {
                "id": session_id,
                "conversation": [],
                "last_message_timestamp": timestamp,
                "status": "active",
                "language": "English",
                "summarised_and_disposed": False,
                "appointment_details": {},
                "payment_status": False,
            }
        ],
        "payment_ids": [],
    }


def update_conversation(session_data, user_number):
    """
    Update the whole session object in the active session collection
    after adding a user and bot message to the conversation.

    Args:
        session_data (dict): The session object containing the conversation.
        user_number (str): The identifier for the user.

    Returns:
        dict: Updated session data.
    """
    timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()

    # Update the session's last message timestamp
    session_data["last_message_timestamp"] = timestamp

    for item in session_data['conversation']:
        bot_response = item.get('bot')
        if isinstance(bot_response, dict) and bot_response.get('type') == 'document':
            bot_response['attachmentData'] = 'PDF File in base64 format'
            


    # Update the database with the entire modified session in active_sessions_collection
    active_sessions_collection.update_one(
        {"user_number": user_number}, {"$set": {"sessions": session_data}}
    )

    return session_data

def update_session_field(user_number, field_name, field_value):
    """
    Updates a specific field (appointment_details or payment_status)
    in the active session of the user.

    :param user_number: str - WhatsApp user number
    :param field_name: str - "appointment_details" or "payment_status"
    :param field_value: any - The new value to set
    """

    if field_name not in ["appointment_details", "payment_status","is_registered"]:
        print_and_log(f"Invalid field name: {field_name}")
        return

    try:
        result = active_sessions_collection.update_one(
            {"user_number": user_number},
            {
                "$set": {
                    f"sessions.{field_name}": field_value,
                }
            },
        )

        if result.modified_count:
            print_and_log(f"{field_name} updated successfully for user {user_number}")
        else:
            print_and_log("No active session updated. Check if user exists.")

    except Exception as e:
        print_and_log(f"Error updating session field for user {user_number}: {e}")


# def update_session_field(field_name, field_value, user_number):
#     """
#     Update the whole session object in the active session collection
#     after adding a user and bot message to the conversation.

#     Args:
#         session_data (dict): The session object containing the conversation.
#         user_number (str): The identifier for the user.

#     Returns:
#         dict: Updated session data.
#     """
#     timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()

#     user = active_sessions_collection.find_one({"user_number": user_number})
#     session_data = user["sessions"]

#     # Update the session's last message timestamp
#     session_data["last_message_timestamp"] = timestamp

#     # TODO (J): Validate the field name before updating the value
#     session_data[field_name] = field_value

#     # Update the database with the entire modified session in active_sessions_collection
#     active_sessions_collection.update_one(
#         {"user_number": user_number}, {"$set": {"sessions": session_data}}
#     )

#     return session_data


def update_payment_ids(payment_id, user_number):
    """
    Updates the payment_ids list for the specified user by appending the payment_id,
    ensuring no duplicates are added.

    Args:
        payment_id (str): The payment ID to be added.
        user_number (str): The user's unique phone number.

    """
    try:
        # result = conversations_collection.update_one(
        #     {"user_number": user_number},  # Filter to find the user document
        #     {
        #         "$addToSet": {"payment_ids": payment_id}
        #     },  # Ensure no duplicate payment_id is added
        # )
        result = conversations_collection.update_one(
            {"user_number": user_number},  # Find the document by user_number
            {
                "$setOnInsert": {
                    "user_number": user_number,  # Set user_number if new
                    "sessions": [],  # Initialize an empty sessions array
                },
                "$addToSet": {
                    "payment_ids": payment_id
                },  # Add payment_id (prevent duplicates)
            },
            upsert=True,  # Create document if it doesn't exist
        )

        if result.matched_count > 0:
            if result.modified_count > 0:
                print_and_log(
                    f"Payment ID {payment_id} added successfully for user {user_number}."
                )
                return True
            else:
                print_and_log(
                    f"Payment ID {payment_id} already exists for user {user_number}."
                )
                return False
        else:
            print_and_log(f"No user found with user_number {user_number}.")
            return False
    except Exception as e:
        print_and_log(f"Error updating payment IDs: {e}")
        return False


def get_session_data(user_number):
    try:
        # Fetch the user document
        user_data = active_sessions_collection.find_one({"user_number": user_number})

        if not user_data:
            return {"error": "User not found in active sessions"}

        session_data = user_data["sessions"]

        return session_data
    except Exception as e:
        return {"error": str(e)}


def move_one_inactive_session_for_one_user(user_number, session):
    # Mark session as completed
    session["status"] = "inactive"

    # Call Summary And Dispose API
    if (
        ut.summarise_and_dispose_call(
            {"patient_number": user_number, "status": "inactive"}
        )
        == "success"
    ):
        session["summarised_and_disposed"] = True

    move_session_to_conversations_collection(user_number, session)

    print_and_log(f"Updated One User Number: {user_number}")


def move_session_to_conversations_collection(user_number: str, session):
    # Check if user exists in conversations collection
    try:
        existing_user = conversations_collection.find_one({"user_number": user_number})
        if existing_user:
            # Append session to existing user's sessions
            conversations_collection.update_one(
                {"user_number": user_number}, {"$push": {"sessions": session}}
            )
        else:
            # Create a new user with the session
            conversations_collection.insert_one(
                {"user_number": user_number, "sessions": [session], "payment_ids": []}
            )

        # Remove the session from active_sessions
        print(f'before deleting user_number: {user_number}')
        active_sessions_collection.delete_one({"user_number": user_number})
        print(f'after deleting user_number: {user_number}')
    except Exception as e:
        prnt.prRed(f"Exception while moving session to conversations collection: {e}")
        return


def move_completed_session(user_number: str, disposition_status: bool):
    """
    Moves sessions that have been completed, summarised and disposed from active_sessions to conversations.
    Updates the session as 'completed' and returns a list of affected user numbers.
    """
    try:
        completed_session = active_sessions_collection.find_one(
            {"user_number": user_number}
        )
        # print_and_log("COMPLETED session: {}".format(completed_session))
        session = completed_session["sessions"]
        session["status"] = "completed"
        session["summarised_and_disposed"] = disposition_status
    except Exception as e:
        prnt.prRed(f"Exception while fetching completed session: {e}")
        return

    move_session_to_conversations_collection(user_number, session)


def change_session_language(arguments: dict) -> str:
    requested_language = arguments.get("requested_language", "")
    user_number = arguments.get("patient_number")

    if requested_language.lower() not in ["english", "hindi"]:
        return f"I don't know {requested_language}"

    try:
        user = active_sessions_collection.find_one({"user_number": user_number})
        session = user["sessions"]
        session["language"] = requested_language.capitalize()
        # session["temp_data"]["language"] = requested_language.capitalize()
        prnt.prLightPurple(
            f"\nSession data after updating language:\n{json.dumps(session, indent=2)}"
        )
        update_conversation(session, user_number)
        prnt.prLightPurple(f"Changed session language to {requested_language}")
        return f"Successfully changed language to {requested_language}"
    except Exception as e:
        prnt.prRed(f"Exception while fetching the user session: {e}")

    return f"failed to change language to {requested_language} due to technical glitch"


def move_sessions_to_conversations_end_of_chat(user_number, session_data):
    """
    Moves all sessions from active_sessions to conversations collection at the end of the chat.
    This is typically called when the chat is completed or the user has finished their interaction.
    """
    try:
        # Move session to conversations collection
        move_session_to_conversations_collection(session_data, user_number)
        
        # Prepare thank you message in the user's language
        language = session_data.get("language", "English")
        thank_you_msg = DIFF_LANG_MSGS.get("thank_you_for_chatting", {}).get(language, "Thank you for chatting with us!")
        response = wa_ut.create_text_message(user_number, thank_you_msg)
        wa_ut.send_message(response)
        
        print_and_log(f"Session for {user_number} moved to conversations and thank you message sent.")
    except Exception as e:
        print_and_log(f"Error in move_session_to_conversation_and_thank: {e}")


def move_sessions_to_conversations_block_chat(user_number, session_data):
    """
    Moves all sessions from active_sessions to conversations collection at the end of the chat.
    This is typically called when the chat is completed or the user has finished their interaction.
    """
    try:
        # Move session to conversations collection
        
        # move_session_to_conversations_collection(session_data, user_number)
        
        # Prepare thank you message in the user's language
        language = session_data.get("language", "English")
        blocked_msg = DIFF_LANG_MSGS.get("blocked_number", {}).get(language, "I'm sorry, but it seems that your number is blocked. Please contact our representative for assistance.")
        response = wa_ut.create_text_message(user_number, blocked_msg)
        wa_ut.send_message(response)
        print_and_log(f"Session for {user_number} blocked message sent.")
    except Exception as e:
        print_and_log(f"Error in move_session_to_conversation_and_thank: {e}")



def move_inactive_sessions():
    """
    Moves sessions that have been inactive for 3+ minutes from active_sessions to conversations.
    Updates the session as 'completed' and returns a list of affected user numbers.
    """
    three_minutes_ago = datetime.now(ZoneInfo("Asia/Kolkata")) - timedelta(minutes=int(os.getenv("INACTIVE_SESSION_TIMEOUT","5")))
    one_minute_ago = datetime.now(ZoneInfo("Asia/Kolkata")) - timedelta(minutes=1)
    print_and_log(
        f"three_minutes_ago: {three_minutes_ago}, one_minute_ago: {one_minute_ago}"
    )

    # Find sessions where last_message_timestamp is older than 3 minutes
    try:
        inactive_sessions = list(
            active_sessions_collection.find(
                {
                    "$or": [
                        {
                            "sessions.last_message_timestamp": {
                                "$lt": three_minutes_ago.isoformat()
                            }
                        },
                        {
                            "sessions.status": "completed",
                            "sessions.last_message_timestamp": {
                                "$lt": one_minute_ago.isoformat()
                            },
                        },
                    ]
                }
            )
        )
    except Exception as e:
        print_and_log(f"Exception while fetching inactive sessions: {e}")
        return

    updated_users = []

    for entry in inactive_sessions:
        user_number = entry["user_number"]
        user_number_without_91 = user_number[-10:] if user_number.startswith("91") and len(user_number) == 12 else user_number
        
        session = entry["sessions"]
        language = session["language"]

        if session["status"] == "completed" or session["status"] == "junk":
            if (
                ut.summarise_and_dispose_call(
                    {"patient_number": user_number, "status": "completed",
                     "user_number_without_91": user_number_without_91}
                )
                == "success"
            ):
                session["summarised_and_disposed"] = True
            move_session_to_conversations_collection(user_number, session)
            updated_users.append(user_number)

        # elif session["status"] == "junk":
        #     # Do NOT call summarise_and_dispose_call and do NOT move to conversations collection
        #     continue

        else:
            session["status"] = "inactive"
            text_message = DIFF_LANG_MSGS["dispose_inactive_session"][language]
            appt_list = session.get("appointment_details", [])

            if session.get("payment_status") and isinstance(appt_list, list) and len(appt_list) > 0:
                # Get the latest appointment (last item in list)
                latest_appt = appt_list[-1]

                try:
                    text_message = DIFF_LANG_MSGS[
                        "dispose_inactive_session_for_incomplete_payment"
                    ][language].format(
                        # Use .get() to avoid crashing if a specific field is missing
                        doctor_name=latest_appt.get("doctor_name", ""),
                        hospital_name=latest_appt.get("hospital_name", ""),
                        date=latest_appt.get("date", ""),
                        time=latest_appt.get("time", "")
                    )
                except KeyError as e:
                    print_and_log(f"Formatting error for user {user_number}: {e}")
                    # Fallback to generic message if keys are missing
                    text_message = DIFF_LANG_MSGS["dispose_inactive_session"][language]

            response = wa_ut.create_text_message(user_number, text_message)
            wa_ut.send_message(response)
            
            # Calling Summary And Dispose Api
            if (
                ut.summarise_and_dispose_call(
                    {"patient_number": user_number, "status": "inactive"}
                )
                == "success"
            ):
                session["summarised_and_disposed"] = True

            move_session_to_conversations_collection(user_number, session)
            updated_users.append(user_number)
                

    if updated_users:
        print_and_log(f"Updated users: {updated_users}")
    else:
        print_and_log("No inactive sessions found to update.")
# def start_inactive_session_scheduler():
#     """
#     Starts the BackgroundScheduler to run move_inactive_sessions() every 3 minutes.
#     """
#     scheduler = BackgroundScheduler()
#     scheduler.add_job(move_inactive_sessions, "interval", minutes=1)
#     scheduler.start()
#     print_and_log("Inactive session scheduler started.")

#     # Register shutdown hook
#     atexit.register(lambda: scheduler.shutdown(wait=False))


# def run_scheduler_in_thread():
#     scheduler_thread = threading.Thread(target=start_inactive_session_scheduler)
#     scheduler_thread.daemon = (
#         True  # This ensures the thread stops when the main program exits
#     )

#     scheduler_thread.start()


# run_scheduler_in_thread()

if __name__ == "__main__":
    print_and_log(get_session_data("91xxxxxxxxxx"))
