import sys
import os
from datetime import datetime, date
from zoneinfo import ZoneInfo
import base64
import random
import app.utils.print_utils as prnt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.llm_utils as llm_ut
import app.utils.transcribe as trns
import app.utils.utils as all_utils
from app.utils.db_utils import get_user_conversation, get_user_past_conversation , update_conversation
from app.src.logger import set_session
import logging
from flask import current_app, jsonify
import json
import requests
import re
from dotenv import load_dotenv
from pydub import AudioSegment
import time
from app.src.logger import print_and_log
from urllib.parse import urlparse, parse_qs
import ast

load_dotenv()

KARIX_TOKEN = os.getenv("KARIX_TOKEN")
BOT_NUMBER = os.getenv("BOT_NUMBER")
HEADERS1 = {"Authorization": f"Bearer {os.getenv('ACCESS_TOKEN')}"}
SEND_MESSAGE_URL = f"https://graph.facebook.com/{os.getenv('VERSION')}/{os.getenv('PHONE_NUMBER_ID')}/messages"

MEDIA_UPLOAD_URL = f"https://graph.facebook.com/{os.getenv('VERSION')}/{os.getenv('PHONE_NUMBER_ID')}/media"


def create_text_message(user_number, text):

    payload = {
        "message": {
            "channel": "WABA",
            "content": {
                "preview_url": False,
                "text": text,
                "type": "TEXT",
            },
            "recipient": {
                "to": user_number,
                "recipient_type": "individual",
                "reference": {
                    "cust_ref": "Some Customer Ref",
                    "messageTag1": "Message Tag Val1",
                    "conversationId": "Some Optional Conversation ID",
                },
            },
            "sender": {"from": BOT_NUMBER},
            "preferences": {"webHookDNId": "mcxnnxcmxcuweuiew"},
        },
        "metaData": {"version": "v1.0.9"},
    }
    return json.dumps(payload)


def create_generic_interactive_message(
    user_number, data: dict, message_type: str
) -> dict:
    """Create the payload with the common attributes of an interactive WhatsApp message."""

    response = {
        "message": {
            "channel": "WABA",
            "content": {
                "preview_url": False,
                "shorten_url": False,
                "type": "INTERACTIVE",
                "interactive": {
                    "type": message_type,
                    "action": {},
                },
            },
            "recipient": {
                "to": user_number,
                "recipient_type": "individual",
                "reference": {
                    "custPayRef": "receipt-value",
                    "paymentTags": ["pay1", "pay2"],
                },
            },
            "sender": {"from": BOT_NUMBER},
            "preferences": {"webHookDNId": "1001"},
        },
        "metaData": {"version": "v1.0.9"},
    }

    # Body may be optional
    if data.get("body_text"):
        response["message"]["content"]["interactive"]["body"] = {
            "text": data.get("body_text")
        }

    # Header is optional
    if data.get("header_text"):
        response["message"]["content"]["interactive"]["header"] = {
            "type": "text",
            "text": data.get("header_text"),
        }

    # Footer is optional
    if data.get("footer_text"):
        response["message"]["content"]["interactive"]["footer"] = {
            "text": data.get("footer_text")
        }

    return response


def create_list_message(user_number, data: dict) -> str:
    print_and_log(
        f"\nCreating interactive list with data:\n{json.dumps(data, indent=2)}"
    )
    response = create_generic_interactive_message(
        user_number, data, message_type="list"
    )
    response["message"]["content"]["interactive"]["action"]["sections"] = []

    if "section_titles" in data:
        # show multiple sections in the list
        print("\nMULTIPLE SECTIONS IN WHATSAPP LIST\n")

        for idx, option in enumerate(data["options"]):
            section = {"title": option["date"], "rows": []}
            list_items = option.get(data.get("option_title_field", ""), "name")
            if len(list_items) > 10:
                list_items = list_items[:10]

            for i, item in enumerate(list_items):
                section["rows"].append(
                    {
                        "id": f"{str(idx)}_{str(i)}",
                        "title": item,
                        # "description": option.get(
                        #     data.get("option_description_field", ""), ""
                        # ),
                    }
                )

            response["message"]["content"]["interactive"]["action"]["sections"].append(
                section
            )

            response["message"]["content"]["interactive"]["action"]["button"] = (
                data.get("options_heading", "")
            )

    else:
        try:
            # Add one section of the list to be shown on WhatsApp
            section = {"title": data.get("options_heading", "")}
            section["rows"] = []

            if len(data.get("options")) > 10:
                return handling_list_greater_than_10(user_number, data)

            for i, option in enumerate(data.get("options")):
                title = option.get(data.get("option_title_field", ""), "name")
                description = option.get(data.get("option_description_field", ""), "")

                # Check if title or description exceeds the length limits
                if len(title) > 24 or len(description) > 72:
                    raise ValueError("Title or description exceeds the allowed length")

                section["rows"].append(
                    {
                        "id": str(i),
                        "title": option.get(data.get("option_title_field", ""), "name"),
                        "description": option.get(
                            data.get("option_description_field", ""), ""
                        ),
                    }
                )
            response["message"]["content"]["interactive"]["action"]["sections"].append(
                section
            )

            response["message"]["content"]["interactive"]["action"]["button"] = (
                data.get("options_heading", "")
            )

        except Exception as e:
            return handling_list_greater_than_10(user_number, data)

    # if data.get("type") == "doctors_list":
    # for id, option in enumerate(data.get("options")):
    #         rows.append({
    #             "id": str(id),
    #             "title": option["name"],
    #             "description": option["speciality"]
    #         })

    # elif data.get("type") == "patients_list":
    #     for id, option in enumerate(data.get("options")):
    #         rows.append({
    #             "id": str(id),
    #             "title": option["name"],
    #             "description": option["MR number"]
    #         })

    return json.dumps(response)


def create_document_message(user_number, data: dict) -> str:
    response = {
        "message": {
            "channel": "WABA",
            "content": {
                "type": "ATTACHMENT",
                "attachment": {
                    "type": "document",
                    "caption": data.get("body_text", ""),
                    "mimeType": "application/pdf",
                    "attachmentData": data.get("attachmentData", ""),
                    "fileName": data.get("filename", ""),
                },
            },
            "recipient": {
                "to": f"{user_number}",
                "recipient_type": "individual",
                "reference": {},
            },
            "sender": {"from": BOT_NUMBER},
            "preferences": {"webHookDNId": "SANDBOXDEMO123"},
        },
        "metaData": {"version": "v1.0.9"},
    }

    return json.dumps(response)


def create_cta_url_message(user_number, data: dict) -> str:
    print(f"\nCREATE CTA FUNCTION CALLED 1 : {json.dumps(data, indent=2)}")
    response = create_generic_interactive_message(
        user_number, data, message_type="cta_url"
    )
    print(f"\nCREATE CTA FUNCTION CALLED 2: {json.dumps(response, indent=2)}")
    response["message"]["content"]["interactive"]["action"]["name"] = "cta_url"
    response["message"]["content"]["interactive"]["action"]["parameters"] = {
        "display_text": data.get("button_text"),
        "url": data.get("button_url"),
    }

    print(f"\nCREATE CTA FUNCTION CALLED 3 : {json.dumps(response, indent=2)}")
    return json.dumps(response)


def create_reply_buttons_message(user_number, data: dict) -> str:
    response = create_generic_interactive_message(
        user_number, data, message_type="button"
    )

    # Add reply buttons to be shown on WhatsApp
    buttons = []
    for i, reply_text in enumerate(data.get("options")):
        buttons.append(
            {
                "type": "reply",
                "reply": {
                    "id": str(i),
                    "title": reply_text,
                },
            }
        )

    response["message"]["content"]["interactive"]["action"]["buttons"] = buttons

    return json.dumps(response)


def create_flow_interactive_message(user_number, data):
    print("Calling create_flow_interactive_message function")
    res = create_generic_interactive_message(
        user_number=user_number, data=data, message_type="flow"
    )
    print('whatsapp_utils -> create_flow_interactive_message -> res = ', res)
    flow_id = None
    if data["type"] == "registration_flow":
        flow_id = "1330927658356908"  # seems not working. Configured on Developer Facebook WhatsApp Manager -> flows
        # flow_id = "2810542569116056"  # Created a clone of 1330927658356908
        # flow_id = "616386511340615"
    print('whatsapp_utils -> create_flow_interactive_message -> registration_flow activated ')

    user_data = json.loads(data["user_data"])
    print('whatsapp_utils -> create_flow_interactive_message -> user_data =', user_data)

    current_date = date.today()
    formatted_date = current_date.strftime("%Y-%m-%d")
    flow_data = {
        "name": "flow",
        "parameters": {
            "flow_message_version": "3",
            "flow_token": "any",
            "flow_id": flow_id,
            "flow_cta": "New Patient Form",
            "flow_action": "navigate",
            "mode": "published",
            "flow_action_payload": {
                "screen": "DETAILS",
                # by sending these field will get prefilled values of in the flow form
                "data": {
                    "first_name": user_data["first_name"],
                    "last_name": user_data["last_name"],
                    "phone": f"{user_data.get('phone', '')}",
                    "current_date": formatted_date,
                },
            },
        },
    }

    res["message"]["content"]["interactive"]["action"] = flow_data
    print('whatsapp_utils -> create_flow_interactive_message -> returning back with res ', res)

    return json.dumps(res)


def create_order_detail_interactive_message(user_number, data):
    prnt.prGreen(f"@@@@@@@@@create order detils interactive message @@{data}")
    res = create_generic_interactive_message(
        user_number=user_number, data=data, message_type="order_details"
    )
    offset=int(os.getenv("PAYMENT_OFFSET","100"))
    refrence_id = "".join(random.choices("0123456789", k=14))
    orderData = data.get("order_data", {})
    patient_data = data.get("patiet_details", None)
    modeified_patient_data = json.dumps(patient_data, separators=(",", ":"))

    mid = (len(modeified_patient_data) + 1) // 2
    # [modeified_patient_data[:mid], modeified_patient_data[mid:]]

    # Get the timestamp for 5 years from the current time in milliseconds
    future_timestamp = int((time.time() + 5 * 365 * 24 * 60 * 60) * 1000)
    print(
        f"\nThis is order data : {json.dumps(orderData, indent=2)}\n\nThis is patient data :  {patient_data}"
    )
    hospital = patient_data.get("hospital", None)
    configuration_name = "ZaakPay_Config"
    if hospital == "gurgaon":
        configuration_name = "ZaakPay_Config"
    elif hospital == "delhi":
        configuration_name = "ZaakPay_Config"

    PRIVILEGE_NUMBER = os.getenv("PRIVILEGE_NUMBER", "[+91xxxxxxxxxx]")
    try:
        PRIVILEGE_LIST = ast.literal_eval(PRIVILEGE_NUMBER)
        PRIVILEGE_LIST = [str(num).strip() for num in PRIVILEGE_LIST]
    except Exception as e:
        print(f"Error parsing PRIVILEGE_NUMBER: {e}")
        PRIVILEGE_LIST = []
    amount = int(orderData.get("amount"))*100 if user_number not in PRIVILEGE_LIST else int(100) # To Make it in Rs. Amount is stored in Paisa. So, multiply it by 100.


    print_and_log(f"create_order_detail -> amount = {amount}")
    payment_data = {
        "name": "review_and_pay",
        "parameters": {
            "payment_settings": [
                {
                    "type": "payment_gateway",
                    "payment_gateway": {
                        "type": "zaakpay",
                        "configuration_name": configuration_name,
                    },
                }
            ],
            # TODO : plane how to handle the refrence id
            "reference_id": refrence_id,
            "type": "digital-goods",
            "currency": "INR",
            "total_amount": {"value": amount, "offset": offset},
            "order": {
                "status": "pending",
                "expiration": {
                    "description": "cancellation-explanation",
                    "timestamp": f"{future_timestamp}",
                },
                "items": [
                    {
                        "retailer_id": "HC001",
                        "name": "Test Request",
                        "amount": {"value": amount, "offset": offset},
                        "quantity": 1,
                    }
                ],
                "subtotal": {"value": amount, "offset": offset},
                "tax": {"value": 0, "offset": offset, "description": "optional_text"},
            },
        },
    }

    res["message"]["content"]["interactive"]["action"] = payment_data
    res["message"]["recipient"]["reference"]["paymentTags"] = [
        modeified_patient_data[:mid],
        modeified_patient_data[mid:],
    ]

    prnt.prYellow(f"######################\n\n res = {res} \n\n")
    # [
    #     "trail1",
    #     json.dumps(patient_data, separators=(",", ":")),
    # ]

    return json.dumps(res)


create_interactive_message_map = {
    "list": create_list_message,
    "button": create_reply_buttons_message,
    "document": create_document_message,
    "cta_url": create_cta_url_message,
    "flow": create_flow_interactive_message,
    "order_details": create_order_detail_interactive_message,
    
    "doctor_list": create_list_message,
}


def send_message(data: str):
    print_and_log(f"\nTHIS IS send_message DATA :\n{data}")
    # data = get_document_template_message("91xxxxxxxxxx",{"media_id": "1132105251649814","caption":"This Is Your Latest-Lab-Report.pdf"})

    headers = {
        "Content-type": "application/json",
        "Authentication": f"Bearer {KARIX_TOKEN}",
    }
    SEND_MESSAGE_URL = "https://rcmapi.instaalerts.zone/services/rcm/sendMessage"

    print_and_log(f"going to send to {SEND_MESSAGE_URL} with payload data: \n {data} \n headers: \n {headers} \n")
    try:
        response = requests.post(
            SEND_MESSAGE_URL, data=data, headers=headers, timeout=10
        )  # 10 seconds timeout as an example
        

        print_and_log(f"response for message {data} and karix response is {response.json()}")

        response.raise_for_status()  # Raises an HTTPError if the HTTP request returned an unsuccessful status code
    except requests.Timeout:
        logging.error("Timeout occurred while sending message")
        return jsonify({"status": "error", "message": "Request timed out"}), 408
    except (
        requests.RequestException
    ) as e:  # This will catch any general request exception
        logging.error(f"Request failed due to: {e}")
        # if 'response' in locals() and response is not None:  # Ensure response exists
        # error_details += f"\nStatus Code: {response.status_code}"
        # error_details += f"\nHeaders: {response.headers}"
        # error_details += f"\nBody: {response.text}"

        # logging.error(error_details)
        return jsonify({"status": "error", "message": "Failed to send message"}), 500
    else:
        # Process the response as normal
        llm_ut.log_http_response(response)
        return response


# This is the entry point for the Bot.

def process_karix_message(body):
    prnt.prGreen('whatsapp_utils 462 -> Reached process_karix_message')
    start = time.time()
    message_type = body["eventContent"]["message"]["messageType"]
    message = body["eventContent"]["message"]
    # message_subtype = None
    message_body = None
    mobile_number = body["eventContent"]["message"]["from"]
    user_number = mobile_number
    sent_message_timestamp = body["events"]["timestamp"]

    response = None
    # TODO check the datetime module instead pytz
    ist = ZoneInfo("Asia/Kolkata")  # IST timezone
    current_time = datetime.now(ist)
    receive_message_time_server = int(current_time.timestamp())


    if receive_message_time_server - int(sent_message_timestamp) > int(os.getenv("MESSAGE_TIME_OUT", 60)):
        print_and_log("\n message taking more than 60 sec")
        print_and_log(
        f"\nThis is unix_time : {receive_message_time_server}\nThis is current time : {current_time}\n this is message_timestamp : {sent_message_timestamp}\nTime take to reach the server : {receive_message_time_server - int(sent_message_timestamp)}"
    )
        return
    print_and_log(
        f"\nThis is unix_time : {receive_message_time_server}\nThis is current time : {current_time}\n this is message_timestamp : {sent_message_timestamp}\nTime take to reach the server : {receive_message_time_server - int(sent_message_timestamp)}"
    )

    if message_type == "interactive":
        # message_subtype = message[message_type]
        print("THIS MESSAGE IS INTERACTIVE", json.dumps(body, indent=2))
        response_type = message["interactive"]["type"]
        if response_type == "nfm_reply":
            response_body = message["interactive"][response_type]["response_json"]
            val = json.loads(response_body)
            formatted_date = all_utils.convert_date_format(val["dob"])
            val["dob"] = formatted_date
            print(f"\nResponse body: {json.dumps(val, indent=2)}")
            # message_body = "hi"
            message_body = val
        else:
            message_body = message["interactive"][response_type]["title"]
            message_body = f"I choose : {message_body}"
    elif message_type == "text":
        message_body = message["text"]["body"]

    elif message_type == "audio":
        # DONE (S): This block of code is too long. Refactor and modularise it by using functions.
        #print("\nmessage body is : ", json.dumps(message, indent=2))
        audio_url = message["audio"]["fileLink"]
        # audio_id = message["id"]
        audio_id = audio_url

        #print("*"*100)

        #print("whatsapp_utils: 491: audio_url or audio_id = {}".format(audio_url))
        #print("whatsapp_utils: 491: audio_id = {}".format(audio_id))
        #print("*"*100)

        # message_body = handle_incoming_voice_message(audio_id=audio_url)

        message_body = handle_incoming_voice_message(audio_id=audio_id)

    # print("\nmessage body is : ", message_body)

    session_data = get_user_conversation(user_number )
    session = session_data.get("session_data", {})  # This is now always a single dict
    conversation = session.get("conversation", [])

    # # --- Block logic start ---
    
    now = int(time.time())

    # Get the latest past session (returns a dict or empty dict)
    past_session = get_user_past_conversation(user_number)
    past_session_data = past_session.get("session_data", {})

    # Safely get blocked_until values (default to 0 if not present)
    blocked_until = session.get("blocked_until", 0) 

    prnt.prRed(f"\n KNN 537 blocked_until = {blocked_until}, past_session_data = {past_session_data}")

    blocked_until_past = past_session_data.get("blocked_until",0) 

    # Check if user is currently blocked
    if blocked_until > now or blocked_until_past > now:
        prnt.prRed(f"\n KNN 545 inside if condition blocked_until = {blocked_until}, blocked_until_past = {blocked_until_past}")
        block_time = max(blocked_until, blocked_until_past)
        print_and_log(f"User {user_number} is blocked until {block_time}")
        block_msg = "You are temporarily blocked for repeated/unnecessary messages. Please try again later."
        send_message(create_text_message(user_number, text=block_msg))
        return
    

    if conversation:
        last_message = conversation[-1]

        if "bot" not in last_message or not last_message["bot"]:
            if last_message.get("user") == message_body:
                print_and_log(
                    f"Not responding to this message, as it might be a duplicate: {message_body}"
                )
                return

    set_session(user_number=user_number, session_id=session_data["session_data"]["id"])
    bot_response = llm_ut.ai_engine(user_number, message_body, session_data)
    #print_and_log(f"\nBOT MESSAGE:\n{bot_response}")

    if isinstance(bot_response, dict):
        # this is an interactive message from the bot
        # structure it in the format required by WhatsApp
        prnt.prGreen(f"\n process_karix_message 566: bot_response = {bot_response} \n")
        for(
                msg_type,
                interactive_msg_fnc,
            ) in create_interactive_message_map.items():
                if msg_type in bot_response.get("type", ""):
                    # create the interactive message of the required type
                    response = interactive_msg_fnc(user_number, bot_response)
                    break
    else:
         response = create_text_message(user_number, bot_response)

    end = time.time()
    print_and_log(f"\nMessage took {end - start} seconds.\n")
    print_and_log(f"\n582: whatsapputils -> process_karix_message -> going to send_message : \n {response} \n")
    
    # TODO: account for error in sending response
    #print_and_log(f"response = {response}")
    send_message(response)


def is_valid_whatsapp_message(body):
    """
    Check if the incoming webhook event has a valid WhatsApp message structure.
    """
    return (
        body.get("object")
        and body.get("entry")
        and body["entry"][0].get("changes")
        and body["entry"][0]["changes"][0].get("value")
        and body["entry"][0]["changes"][0]["value"].get("messages")
        and body["entry"][0]["changes"][0]["value"]["messages"][0]
    )


def get_base64_by_uploading_file(
    file_name: str, file_type: str, document_type: str = "application/pdf"
) -> dict:
    """
    Converts a file to its base64-encoded string.

    Args:
        file_name (str): Name of the file to be converted.
        file_type (str): Type of file (report or invoice).
        document_type (str): MIME type of the file. Defaults to "application/pdf".

    Returns:
        dict: A dictionary with the base64 string or error details.
    """
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    print("\nWAUTILS: FILE PATH IS base_dir \n", base_dir)
    print("\nWAUTILS: FILE PATH IS file_name \n", file_name)
    
    # Split the file
    from pathlib import Path
    path = Path(file_name)
    file_name=path.name

    print("\nWAUTILS: FILE PATH IS file_name \n", file_name)


    if file_type == "report":
        file_path = os.path.join(base_dir, "Downloads", "LabReports", file_name)
    else:
        print("\nWAUTILS: Inside else")
        file_path = os.path.join(base_dir, "Downloads", "Invoices", file_name)
        # file_path = os.path.join(base_dir, "Downloads", "Registrations", file_name)

    print("\nWAUTILS: FILE PATH IS\n", file_path)

    try:
        with open(file_path, "rb") as file:
            encoded_string = base64.b64encode(file.read()).decode("utf-8")
        return {"status": "success", "base64": encoded_string}
    except FileNotFoundError:
        logging.error(f"File not found: {file_path}")
        return {"status": "error", "message": "File not found"}
    except Exception as e:
        logging.error(f"Error encoding file to base64: {e}")
        return {"status": "error", "message": str(e)}


def download_whatsapp_audio(
    media_id: str, save_dir: str = "app/Downloads/whatsapp_voice_media"
):
    """
    Downloads an audio file from the WhatsApp Business API and saves it in MP3 format.

    Args:
        media_id (str): The media ID of the audio file.
        save_dir (str): Directory to save the downloaded audio file.

    Returns:
        str: File path of the downloaded audio file in MP3 format.
    """
    # Step 1: Get the media URL
    # print("whatsapp_utils: 588 - media_id = {} , HEADERS1 = {}".format(media_id, HEADERS1 ))
    # media_url_endpoint = f"https://graph.facebook.com/v20.0/{media_id}"
    # print("whatsapp_utils: 590 - media_path = {}".format(media_url_endpoint))
    # media_url_endpoint = "https://rcmmedia.instaalerts.zone/services/media/download?filedata=Qpvm2VUt%2BBLczOEySl8Guh88cUGKXeB94v%2FUzh1qSjmlGhju6WxGxbsd%2F3ViYACo"
    
    headers = {
    'Authentication': 'Bearer 751sJ9a4E18b5C89HU9hJQ=='
    }

    #print('617')
    parsed_url = urlparse(media_id)
    query_params = parse_qs(parsed_url.query)
    # Extract filedata
    filedata = query_params.get("filedata", [None])[0]
    #print("filename or filedata = {}".format(filedata))
    safe_filename = filedata.replace("/", "_").replace("\\", "_")


    #print(" * whatsapp_utils: 624 - media_url_endpoint -> media_id = {}, \n HEADERS = {}".format(media_id, headers))
    # response = requests.get(url=media_id, headers=headers, allow_redirects=True)
    # print("622: response received after get request: ", response)
    # print("623: response in json: ", response.text)
    # if response.status_code == 200 and response.headers.get("Content-Type", "").startswith("audio/"):
    #         with open('abc.ogg', 'wb') as f:
    #             f.write(response.content)
    #         print("✅ File successfully downloaded and saved as abc.ogg")
    try:
        #print('going in try')

        # response = requests.get(media_id, headers=HEADERS2)
        # response = requests.get(media_url_endpoint, headers=HEADERS1)
        response = requests.get(url=media_id, headers=headers, allow_redirects=True)
        # print("638: response received")
        
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        temp_file_path = os.path.join(parent_dir, "Downloads", "whatsapp_voice_media", f"{safe_filename}.ogg")
        #print('642: temp_file_path: {}, \n \n response.status_code={} \n \n response.headers={}'.format(temp_file_path, response.status_code, response.headers.get("Content-Type")))
        # temp_file_path = os.path.join(save_dir, f"{safe_filename}.ogg")
        # print('1. response.content= \n{}'.format(response.content))

        # print('2. response.content= \n{}'.format(response.content))


        if response.status_code == 200 and response.headers.get("Content-Type", "").startswith("audio/"):
            # print('650: Inside the response status code 200, going to write the ogg file: temp_file_path = {}'.format(temp_file_path))
            # print("651: Current working directory:", os.getcwd())
            os.makedirs(os.path.dirname(temp_file_path), exist_ok=True)

            with open(temp_file_path, 'wb') as f:
                f.write(response.content)
            print("✅ File successfully downloaded and saved as : {}".format(temp_file_path))
        else:
            print(f"❌ Failed to download file. Status code: {response.status_code}")
            # Print the response content safely without assuming it's JSON
            print("Response content (truncated):", response.text[:500])
            response.raise_for_status()

    except requests.RequestException as e:
        print_and_log(f"Failed to fetch media URL: {e}")
        return None

    # media_url = response.json().get("url")
    media_url = response.url
    #print('649: media_url : {}'.format(media_url))
    if not media_url:
        print_and_log("Media URL not found in response")
        return None
    #print('654')
    # Step 2: Download the media
    try:
        media_response = requests.get(media_url, headers=headers, stream=True)
        media_response.raise_for_status()
    except requests.RequestException as e:
        print_and_log(f"Failed to download media: {e}")
        return None



    # Step 3: Save the audio file in OGG format temporarily
    os.makedirs(save_dir, exist_ok=True)
    temp_file_path = os.path.join(save_dir, f"{safe_filename}.ogg")
    with open(temp_file_path, "wb") as temp_file:
        for chunk in media_response.iter_content(chunk_size=8192):
            temp_file.write(chunk)

    # Step 4: Convert OGG to MP3
    try:
        audio = AudioSegment.from_file(temp_file_path, format="ogg")
        mp3_file_path = os.path.join(save_dir, f"{safe_filename}.mp3")
        audio.export(mp3_file_path, format="mp3")
        # os.remove(temp_file_path)  # Remove the temporary OGG file
        print_and_log(f"Audio file downloaded and converted to MP3: {mp3_file_path}")
        return mp3_file_path
    except Exception as e:
        print_and_log(f"Failed to convert OGG to MP3: {e}")
        return None


def handle_incoming_voice_message(audio_id):
    # print('705: handle_incoming_voice_message -> audio_id: {}'.format(audio_id))
    parsed_url = urlparse(audio_id)
    query_params = parse_qs(parsed_url.query)
    # Extract filedata
    filedata = query_params.get("filedata", [None])[0]
    safe_filename = filedata.replace("/", "_").replace("\\", "_")

    # print("710: handle_incoming_voice_message: filename or filedata = {}".format(safe_filename))

    # TODO: Account for null return value
    # print("713: whatsapp_utils -> handle_incoming_voice_message -> audio_id = {}".format(audio_id))
    downloaded_audio_path = download_whatsapp_audio(audio_id)
    # print("715: whatsapp_utils -> handle_incoming_voice_message -> downloaded_audio_path = {}".format(downloaded_audio_path))
    # audio_id1="voice_message"
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    audio_path = os.path.join(
        parent_dir, "Downloads", "whatsapp_voice_media", f"{safe_filename}.mp3"
    )
    # print("721: whatsapp_utils -> handle_incoming_voice_message -> audio_path = {}".format(audio_path))

    transcription = None
    # Transcribe the audio using Whisper-1 model
    try:
        transcription = trns.transcribe_audio(audio_path)
        print_and_log(f"Whisper-1 transcription: \n \n {transcription} \n \n")
    except Exception as e:
        print_and_log(f"Exception during transcription with Whisper-1: {e}")
    # print('730')

    import whisper

    model = whisper.load_model("base")
    result = model.transcribe(audio_path)
    print(result["text"])
    # print('737')

    # Trancribe the audio in english
    # english_transcription = llm_ut.transcription(audio_path)
    # message_body = english_transcription
    if transcription:
        all_utils.delete_transcribed_file(audio_path)
        print_and_log(
            f"\nAudio id: {audio_id}\nAudio path: {downloaded_audio_path}\nMessage body:\n{transcription}"
        )
    return transcription


def handling_list_greater_than_10(user_number, bot_message):
    test_bot_message = bot_message.get("body_text", "")
    options = bot_message.get("options", [])
    prnt.prRed(f"@@@@@@@@@@@@@@@   reached  options = None ")
    if "list" in bot_message.get("type", "") and (options is not None) and isinstance(options[0], dict):
        options = [
            f"{o[bot_message['option_title_field']]}\n\t  {o[bot_message['option_description_field']]}"
            for o in options
        ]
        # options = "\n\t- ".join(options)
        options = "\n\n\t".join(
            f"{i + 1}. {option}" for i, option in enumerate(options)
        )
        test_bot_message += f"\n\n\t{options}\n"
        return create_text_message(user_number, test_bot_message)
    else:
        prnt.prRed(f"@@@@@@@@@@@@@@@   reached else with options = None ")

        return create_text_message(user_number, test_bot_message)

