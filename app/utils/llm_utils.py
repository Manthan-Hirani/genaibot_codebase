import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.utils as ut
import app.utils.appt_utils as aut
import app.utils.service_utils as sut
import app.utils.print_utils as prnt
from app.constants import prompts, dispositions
from app.constants.hospitals import HOSPITALS
from app.src import tools
import app.constants.my_dataclasses as dc
from app.constants.language_mapping import DIFF_LANG_MSGS
import app.utils.db_utils as db_ut
from app.src.logger import print_and_log
import app.utils.registration as reg
from app.utils.timestamp import timeit

from openai import OpenAI
from dotenv import load_dotenv
import logging
import json
from datetime import date
import base64
import re
import ast
import time
import requests
from requests.exceptions import Timeout, HTTPError, RequestException
import tiktoken


load_dotenv()

openai_api_key = os.getenv("OPENAI_API_KEY")
openai_client = OpenAI(api_key=openai_api_key)
CHAT_COMPLETION_URL = "https://api.openai.com/v1/chat/completions"
openai_headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {openai_api_key}",
}
MAX_RETRIES = 2

encoding = tiktoken.encoding_for_model("gpt-4.1-2025-04-14")

# from langchain_openai import ChatOpenAI
# from langchain_core.prompts import PromptTemplate

# # Example usage to summarize a conversation
# def summarize_conversation(conversation):
#     llm = ChatOpenAI(
#         model="gpt-4o",
#         temperature=0,
#         openai_api_key=openai_api_key,
#         max_retries=2,
#     )
#     prompt_template = PromptTemplate(
#         input_variables=["conversation"],
#         template=prompts.summarize_conversation_prompt,
#     )
#     output = (prompt_template | llm).invoke({"conversation": conversation})
#     return output.content



JUNK_THRESHOLD = int(os.getenv("JUNK_THRESHOLD", "3"))
LANGUAGE_DETECTION_MESSAGE_LIMIT = int(os.getenv("LANGUAGE_DETECTION_MESSAGE_LIMIT", 3))

tool_map = {
    "get_doctor_fees": (aut.get_doctor_fees, "doctor_fees"),
    "get_doctor_slots": (aut.get_doctor_slots, "available_slots"),
    "check_other_doctor_at_preferred_time": (
        aut.check_other_doctor_at_preferred_time,
        "available_slots",
    ),
    "get_doctors_by_specialities": (aut.get_doctors_by_specialities, "doctors_list"),
    "get_earliest_available_slots": (
        aut.get_earliest_available_slots,
        "available_slots",
    ),
    "book_appointment": (aut.book_appointment, "appointment_booking_status"),
    "reschedule_appointment": (aut.reschedule_appointment, "bot_message"),
    "cancel_appointment": (aut.cancel_appointment, "bot_message"),
    "has_future_appointments_for_number": (aut.has_future_appointments_for_number, "has_future_appointments"),
    # "get_lab_report": (sut.get_lab_report, "filename"),
    # "get_invoice": (sut.get_invoice, "filename"),
    "get_document": (sut.get_document, "filename"),
    "check_patient_registration": (
        reg.check_patient_registration,
        "bot_message",
    ),
    
    "fetch_all_mrno_with_hospital_names": (reg.fetch_all_mrno_with_hospital_names, "mrno_with_hospital_names"),


    "check_doctor_locations": (aut.check_doctor_locations, "doctor_locations"),
    # "validate_chosen_slot": (aut.validate_chosen_slot, "bot_message"),
    "send_to_payment_gateway": (aut.send_to_payment_gateway, "payment_link"),
    "verify_patient_registration_for_payment": (
        reg.verify_patient_registration_for_payment,
        "patient_and_appointment_details",
    ),
    "check_registration_status": (reg.check_registration_status, "registration_status"),
    "proceed_payment_for_new_user": (reg.proceed_payment_for_new_user, "payment_link"),
    "send_new_user_to_payment_gateway": (
        aut.send_new_user_to_payment_gateway,
        "payment_link",
    ),
    "rag_query": (sut.rag_query, "answer"),
    "verify_otp": (sut.verify_otp, "media_id"),
    # "summarise_and_dispose_call": (ut.summarise_and_dispose_call, "bot_message"),
    "fetch_appointments_for_this_number": (
        aut.fetch_appointments_for_this_number,
        "list_of_appointments_for_this_number",
    ),
    "show_appointments_for_this_number": (
        aut.show_appointments_for_this_number,
        "list_of_appointments_for_this_number",
    ),
    # "get_doc_timings": (aut.get_doc_timings, "available_slots"),
    "change_language": (db_ut.change_session_language, "status"),
}

@timeit("llm_utils --> post_tool_chat_completion")
def post_tool_chat_completion(messages, model: str = "gpt-4.1"):
    """Generates an LLM response based on the result of a function"""
    try:
        #print('llm_utils: 87 -Got the message: {}'.format(messages))
        response = openai_client.chat.completions.create(model=model, messages=messages)
        #print("llm_utils: 89 : respomse: {}".format(response))

        return response
    except Exception as e:
        # TODO: Add retries
        prnt.prRed(f"Exception in post-tool chat completion: {e}")

    return None


def handle_error_wih_retries(exception_type: str, params: dc.ChatCompletionRequest):
    if params.retries < MAX_RETRIES:
        params.retries += 1
        prnt.prYellow(f"Retrying: Attempt {params.retries} of {MAX_RETRIES}...")
        time.sleep(2)  # Wait for 2 seconds before retrying
        return chat_completion_with_tools(params)  # Retry the request
    else:
        prnt.prYellow(f"Max retries reached for: {exception_type}")
        return None


def chat_completion_with_tools(params: dc.ChatCompletionRequest):
    """Generates an LLM response to the last user message. Optionally uses tools."""

    # print_and_log("\nCalling Chat Completion")
    # print_and_log(f'\nSystem: {system_prompt}')
    # print_and_log(f'\nUser prompt: {user_prompt}')
    if params.system_prompt and params.user_prompt:
        params.messages = [
            {"role": "system", "content": params.system_prompt},
            {"role": "user", "content": params.user_prompt},
        ]

    data = {
        "model": params.model,
        "messages": params.messages,
        "temperature": 0,
        "response_format": {"type": params.response_format_type},
        "tools": params.available_tools,
    }

    try:
        # To simulate an exception
        # raise Timeout("Request timed out")
        #print(" llm_utils->chat_completion_with_tools: 133. \n URL: {}, \n HEADERS: {}, \n DATA: {}".format(CHAT_COMPLETION_URL,openai_headers, data ) )

        response = requests.post(
            url=CHAT_COMPLETION_URL,
            headers=openai_headers,
            data=json.dumps(data),
            timeout=20,  # Increase from 10 to 20 seconds (because slot clearing can take time)
        )
        # increase the timeout to 20 seconds to allow for longer processing times for clearing slots
        #print("llm_utils->chat_completion_with_tools: 141. \n RESPONSE: {}".format(response))

        # Check if the request was successful
        response.raise_for_status()

        # Parse the response JSON
        response = response.json()

        # print_and_log(f'\nCompletion:\n{completion}')
        # print_and_log(f"\nCompletion Content: {completion.choices[0].message.content}")
        # return completion, tool_choices
        return response

    except (
        HTTPError,
        Timeout,
        RequestException,
    ) as e:
        prnt.prRed(f"{e}")
        handle_error_wih_retries(exception_type=e, params=params)

    except Exception as e:
        # Catch any other unexpected errors
        print_and_log(f"An unexpected error occurred: {e}")
        return None


def log_http_response(response):
    logging.info(f"Status: {response.status_code}")
    logging.info(f"Content-type: {response.headers.get('content-type')}")
    logging.info(f"Body: {response.text}")


def run_tool(function_name, arguments):
    """Executes the given function using the given arguments."""

    prnt.prPurple(f"\nRunning tool {function_name.upper()} with:\n")
    prnt.prLightPurple(f"{json.dumps(arguments, indent=2)}")
    result = tool_map[function_name][0](arguments)  # output from the function

    return result


def get_llm_response_to_tool_runs(
    tool_choices, tool_results, messages, language="English"
):
    """
    After each of the tools suggested by the LLM has been run, format the results of the tools and pass them to the LLM along with the original messages so that the LLM can generate a response based on the results.
    """

    prnt.prPurple(f"\nGenerating LLM response to tool run of\n{tool_choices}")
    # \nwith results:\n{tool_results}"
    start = time.time()

    for idx, tool in enumerate(tool_choices):
        # function_name = tool.function.name
        # arguments = json.loads(tool.function.arguments)
        function_name = tool["function"]["name"]
        arguments = json.loads(tool["function"]["arguments"])

        # formatting the function output in the format required by the LLM
        function_call_result_message = ut.get_function_call_result_message(
            # tool.id,
            tool["id"],
            arguments,
            result_name=tool_map[function_name][1],
            result=tool_results[idx],
        )
        messages.append(function_call_result_message)

    post_tool_run_completion = post_tool_chat_completion(
        model="gpt-4.1-2025-04-14", messages=messages
    )
    if not post_tool_run_completion:
        return DIFF_LANG_MSGS["internal_error"][language]

    bot_message = post_tool_run_completion.choices[0].message.content
    # print_and_log(f"Bot: {bot_message}\n{type(bot_message)}")
    if bot_message.startswith("```json"):
        bot_message = re.sub("```json\n", "", bot_message)
        bot_message = re.sub("\n```", "", bot_message)
        bot_message = json.loads(bot_message)["reply"]

    prnt.prYellow(
        f"It took {time.time() - start} seconds to generate LLM response to tool run."
    )

    return bot_message


def run_tools(tool_choices, messages, user_number, language, temp_data=None):
    """Run each tool suggested by the LLM."""

    tool_results = []
    for tool in tool_choices:
        # function_name = tool.function.name
        # arguments = json.loads(tool.function.arguments)
        function_name = tool["function"]["name"]
        arguments = json.loads(tool["function"]["arguments"])

        # Add phone number to arguments just in case it's needed
        arguments.update({"patient_number": user_number, "language": language})
        if temp_data:
            arguments.update(temp_data)

        # language = arguments.get("language", "English")

        # Call the suggested function with the arguments suggested by the LLM
        result = run_tool(function_name, arguments)
        # print_and_log(f"\n Result: \n{result}")
        tool_results.append(result)

        # If you want to handle certain function outputs in a specific way, this is where they can be intercepted.
        if function_name == "check_doctor_locations" and (
            isinstance(result, str)
            or (isinstance(result, dict) and len(result.get("options", [])) <= 10)
        ):
            return result

        # Tools whose response should be returned directly without going through an LLM only as long as their response is not null
        if (
            function_name
            in [
                "get_document",
                "send_to_payment_gateway",
                "send_new_user_to_payment_gateway",
                "verify_otp",
                "rag_query",
                "connect_to_human",
                # "get_doctor_slots",
                "check_patient_registration",
                "book_appointment",
                "reschedule_appointment",
                "cancel_appointment",
                "fetch_appointments_for_this_number",
                "show_appointments_for_this_number",
                "get_doctors_by_specialities",
                "proceed_payment_for_new_user",
            ]
            and result
        ):
            return result

        # Tools whose response should be returned directly without going through an LLM only if their response is a string
        print_and_log(f" function name is : {function_name}")
        if (function_name == "get_earliest_available_slots") and (
            isinstance(result, str)
        ):
            return result

        if function_name == "verify_patient_registration_for_payment":
            return result

        if result and (function_name == "get_doctor_slots"):
            if isinstance(result, str) and (
                "Ask the user to recheck all the details." in result
            ):
                pass
            else:
                return result

        if (function_name == "change_session_language") and (
            "success" in result.lower()
        ):
            language = arguments.get("requested_language", language)

    # Use this only if you want the LLM to generate a response based on the tool's output
    bot_message = get_llm_response_to_tool_runs(
        tool_choices, tool_results, messages, language
    )

    return bot_message


def create_registration_form(
    user_number: str, history: list, language: str = "English"
):
    """create the registration form with some fields auto-filled"""

    prnt.prLightPurple("\nTrying to create registration form")
    user_prompt = prompts.registration_details_prompt.format(
        user_number=user_number, history=history
    )
    messages = [{"role": "user", "content": user_prompt}]
    chat_completion_request = dc.ChatCompletionRequest(
        messages=messages,
        response_format_type="json_object",
    )
    completion = chat_completion_with_tools(chat_completion_request)
    if not completion:
        return DIFF_LANG_MSGS["internal_error"][language]

    # user_data = completion.choices[0].message.content
    user_data = completion["choices"][0]["message"]["content"]

    # # Hindi variant
    body_text = DIFF_LANG_MSGS["registration_form"][language]

    prnt.prLightPurple(f"\nThis is user data: {user_data}")
    data = {
        "type": "registration_flow",
        "body_text": body_text,
        "user_data": user_data,
    }
    return data

@timeit("llm_utils --> detect_language_and_intent")
def detect_language_and_intent(user_message: str, history: list, session_language: str):
    #prnt.prPurple("Detecting language & intent in one call")

    #user_prompt = prompts.language_prompt.format(user_message=user_message, previous_language=session_language)
    user_prompt = prompts.detect_language_and_intent_prompt .format(
        history=history,
        user_message=user_message, 
        previous_language=session_language
    )

    chat_completion_request = dc.ChatCompletionRequest(
        system_prompt=prompts.intent_system_prompt,
        user_prompt=user_prompt,
        response_format_type = 'json_object'
        
    )

    gpt_language=None
    try:
        completion = chat_completion_with_tools(chat_completion_request)
        #prnt.prGreen(f"detect_language_and_intent @@@@@@@@@@@@@@: {completion}")
        llm_response = completion["choices"][0]["message"]["content"]
        llm_response = json.loads(llm_response)
        gpt_language = llm_response.get("language", "English").capitalize()
        #intent = completion["choices"][0]["message"]["content"]
        intent = llm_response.get("intent", "unclear")

        prnt.prYellow(f"Identified Language: {gpt_language}")
        prnt.prGreen(f"Detected Intent: {intent}")

        return gpt_language, intent

    except Exception as e:
        prnt.prRed(f"detect_language_and_intent failed: {e}")
        return "English", "unclear"
   
def find_user_language(user_message: str, session_language: str):
    language, _ = detect_language_and_intent(user_message, [], session_language)
    return language

def get_intent(history: list) -> str | None:
    # Since we don’t have the current message or session language here,
    # just call detect_language_and_intent with defaults
    _, intent = detect_language_and_intent("", history, "English")
    return intent


# def find_user_language(user_message: str, session_language: str):
#     prnt.prPurple("Trying to find the language of the conversation")
#     user_prompt = prompts.language_prompt.format(user_message=user_message, previous_language=session_language)

#     chat_completion_request = dc.ChatCompletionRequest(
#         system_prompt="You're a helpful assistant.",
#         user_prompt=user_prompt,
#         response_format_type="json_object",
#     )
#     # if not completion:
#     #     prnt.prYellow(
#     #         "\nAn error occurred while trying to find language. Setting it to English."
#     #     )
#     #     return "English"
#     gpt_language=None
#     try:
#         completion = chat_completion_with_tools(chat_completion_request)
#         llm_response = completion["choices"][0]["message"]["content"]
#         llm_response = json.loads(llm_response)
#         gpt_language = llm_response.get("language")
#         prnt.prYellow(f"Identified Language: {gpt_language}")
#     except Exception as e:
#         prnt.prRed(f"GPT language detection failed: {e}")

#     if gpt_language:
#         final_language = gpt_language
#     else:
#         final_language = "English"

#     return final_language.capitalize()

# @timeit("llm_utils --> get_intent")
# def get_intent(history: list) -> str | None:
#     prnt.prPurple("\nTrying to get intent")
#     messages = [
#         {
#             "role": "system",
#             "content": prompts.intent_system_prompt,
#         },
#         {
#             "role": "user",
#             "content": prompts.intent_prompt.format(
#                 history=history,
#                 # user_message=user_message,
#             ),
#         },
#     ]

#     chat_completion_request = dc.ChatCompletionRequest(messages=messages)
#     completion = chat_completion_with_tools(chat_completion_request)
#     if not completion:
#         return None
#     intent = completion["choices"][0]["message"]["content"]
#     prnt.prGreen(f"INTENT: {intent}")
#     prnt.prYellow(
#         f"Tokens used for intent: {completion['usage']['total_tokens']} (Prompt: {completion['usage']['prompt_tokens']}; Completion: {completion['usage']['completion_tokens']})"
#     )

#     return intent

@timeit("llm_utils --> get_bot_message_with_tokens")
def get_bot_message_with_tokens(
    intent: str,
    history: list,
    user_message: str,
    user_number: str,
    temp_data: dict,
    language: str,
):
    from datetime import datetime
    import pytz

    # 1. Get current date in India (IST) - DATE ONLY
    ist_tz = pytz.timezone('Asia/Kolkata')
    # Format example: "Friday, 12 December 2025"
    today_date_str = datetime.now(ist_tz).strftime("%A, %d %B %Y")
    print("@@@@@@@ Current date in IST:", today_date_str)
    
    prnt.prPurple("\nTrying to get bot message")
    bot_message = None
    user_prompt = None

    if intent != "junk":
        user_prompt = prompts.INTENT_PROMPT_MAP.get(
            intent, prompts.unclear_intent_prompt
        ).format(
            history=history,
            user_message=user_message,
            current_date=date.today(),
            user_number=user_number,
        )
    else:
        user_prompt = prompts.INTENT_PROMPT_MAP["junk"]

    messages = [
        {
            "role": "system",
            "content": prompts.system_prompt.format(
                hospitals=HOSPITALS, language=language,
                date_context=today_date_str
            ),
        },
        {"role": "user", "content": user_prompt},
    ]

    chat_completion_request = dc.ChatCompletionRequest(
        messages=messages,
        available_tools=tools.INTENT_TOOLS_MAP.get(intent),
    )
    #print("444: AKB: chat_completion_request: {}".format(chat_completion_request))

    completion = chat_completion_with_tools(chat_completion_request)
    #print("447: AKB: completion: {}".format(completion))

    if not completion:
        return DIFF_LANG_MSGS["internal_error"][language]

    llm_response = completion["choices"][0]["message"]["content"]
    tool_choices = completion["choices"][0]["message"].get("tool_calls")
    prnt.prYellow(
        f"Tokens used for bot message: {completion['usage']['total_tokens']} (Prompt: {completion['usage']['prompt_tokens']}; Completion: {completion['usage']['completion_tokens']})"
    )

    # llm_response = completion.choices[0].message.content
    # tool_choices = completion.choices[0].message.tool_calls
    # print_and_log(f"\nTOOLS CHOSEN:\n{tool_choices}")

    if llm_response:
        bot_message = llm_response
    elif tool_choices:
        print_and_log(
            f"\n--- GOING DOWN THE TOOL PATH WITH {len(tool_choices)} TOOL(S) ---"
        )
        # messages.append(completion.choices[0].message)
        messages.append(completion["choices"][0]["message"])
        #print(f"AKB: 470 going to run_tools :\n {tool_choices} , \n {messages}, \n {user_number}, \n{language}, \n {temp_data}")
        bot_message = run_tools(
            tool_choices,
            messages,
            user_number,
            language,
            temp_data=temp_data,  # session_data.get("temp_data"),
        )

    # replace double asterisks by a single one if present
    if isinstance(bot_message, str):
        bot_message = bot_message.replace("**", "*")
        # REMOVE PDF / DOCX / FILE LINKS FROM FINAL OUTPUT
        bot_message = re.sub(
            r"https?://\S+\.(pdf|docx|doc)\b",
            "",
            bot_message,
            flags=re.IGNORECASE
        )    
    tokens = completion['usage']

    return bot_message, tokens
    
@timeit("llm_utils --> history_summary")
def history_summary(history: list) -> str:
    
    """
    Summarize the conversation history using the LLM.
    """
    user_prompt = prompts.summarize_conversation_prompt.format(conversation=history)
    messages = [{"role": "user", "content": user_prompt}]
    chat_completion_request = dc.ChatCompletionRequest(
        messages=messages, response_format_type="text",model ="gpt-4o-mini",
    )
    #model ="gpt-4o-mini"
    completion = chat_completion_with_tools(chat_completion_request)
    if not completion:
        return ""
    try:
        summary = json.loads(completion["choices"][0]["message"]["content"]).get("summary", "")
    except Exception:
        summary = completion["choices"][0]["message"]["content"]
    return summary

@timeit("llm_utils --> preprocess_history")
def preprocess_history(history: list, session_data=None) -> list:
    """Preprocess the conversation history for the AI model.

    history: The conversation history to preprocess.
    """
    processed = [{'past_conversation_summary': ''}]
    HISTORY_SUMMARY_LIMIT = int(os.getenv("HISTORY_SUMMARY_LIMIT", 50))
    for entry in history:
        user_message = entry.get("user", "")
        bot_message = entry.get("bot", "")
        processed.append({"user": user_message, "bot": bot_message})
    if len(processed) > HISTORY_SUMMARY_LIMIT:
        past_conversation_summary = history_summary(history[-(HISTORY_SUMMARY_LIMIT - 1):])
        # Keep only the summary and the last N messages
        processed = [ {'past_conversation_summary': past_conversation_summary} ] + processed[-(HISTORY_SUMMARY_LIMIT - 1):]
    else:
        # If not enough messages, just update the summary
        past_conversation_summary = history_summary(history)
        processed[0]['past_conversation_summary'] = past_conversation_summary
     # Store in session_data if provided
    if session_data is not None:
        session_data["past_conversation_summary"] = past_conversation_summary

    return processed


def count_user_tokens(user_message):
    try:
        # Handle dict or list by converting to JSON
        if isinstance(user_message, (dict, list)):
            user_message = json.dumps(user_message, ensure_ascii=False)

        # Handle numbers, bool, etc.
        elif not isinstance(user_message, str):
            user_message = str(user_message)

        # Now safely tokenize
        return len(encoding.encode(user_message))

    except Exception as e:
        print(f"[Error] Failed to count tokens: {e}")
        return 0

import app.src.rag_query as rag 
@timeit("llm_utils --> ai_engine")
def ai_engine(user_number: str, user_message: str, data: object) -> str | dict:
    """Get the chatbot's response to the user message.

    user_message: The message from the user in the current conversation.
    data: data is past conversation history and metadata.

    """
    prnt.prGreen(f"\n--------\nInside llm_ut.ai_engine: USER MESSAGE: {user_message}")

    if not data:
        return "Sorry, something went wrong. Please try again later."

    start_total = time.time()
    # --- Preprocess history ---
    t0 = time.time()

    session_data = data["session_data"]
    history = session_data["conversation"]

    # if dont want to store summery in mongodb the remove session_data
    # history = preprocess_history(history, session_data=session_data)
    prnt.prLightGray(f"[TIMING] preprocess_history: {time.time()-t0:.2f}s")

    prnt.prRed(f"\n--------------\nProcessed History:\n{history}\n--------------")

    # Update the session's conversation history
    # session_data["conversation"].append({"user": user_message, "user_timestamp": int(time.time() * 1000)}) # this is for mongodb update
    history.append({"user": user_message}) # this is for in-memory update 

    if not user_message:
        bot_message = DIFF_LANG_MSGS["empty_user_message"][session_data["language"]]
        session_data["conversation"][-1]["bot"] = bot_message
        session_data["conversation"][-1]["bot_timestamp"] = int(time.time() * 1000)
        db_ut.update_conversation(session_data, user_number)
        return bot_message

    # db_ut.update_conversation(session_data, user_number)

    # Use the user's first message to find the language the conversation should be in
    # t0 = time.time()
    # current_language = session_data["language"] 
    # language = find_user_language(user_message, current_language)
    # session_data["language"] = language
    # prnt.prLightGray(f"[TIMING] before find_user_language: {time.time()-t0:.2f}s")
    # db_ut.update_conversation(session_data, user_number)
    # prnt.prLightGray(f"[TIMING] after find_user_language: {time.time()-t0:.2f}s")
    '''
    language = "English"
    if (len(history) <= LANGUAGE_DETECTION_MESSAGE_LIMIT) and (session_data["language"] == "English"):
        language = find_user_language(user_message)
        session_data["language"] = language
        db_ut.update_conversation(session_data, user_number)
    else:
        language = session_data["language"]
    '''

    t0 = time.time()
    session_data["conversation"][-1]["user"] = user_message
    session_data["conversation"][-1]["user_timestamp"] = int(time.time() * 1000)
    session_data["conversation"][-1]["user_msg_tokens"] = count_user_tokens(user_message)
    current_language = session_data["language"]
    language, intent = detect_language_and_intent(user_message, history, current_language)
    session_data["language"] = language
    session_data["conversation"][-1]["intent"] = intent
    db_ut.update_conversation(session_data, user_number)

    # Find the intent if not already known
    # t0 = time.time()
    # intent = get_intent(history)
    # prnt.prLightGray(f"[TIMING] before get_intent: {time.time()-t0:.2f}s")
    # print(f"@@@@@@@@@@\nIntent: {intent}@@@@@@@@@@@@" )
    
    # db_ut.update_conversation(session_data, user_number)
    # prnt.prLightGray(f"[TIMING] after get_intent: {time.time()-t0:.2f}s")

    #this means block time is over and user can engage with the bot again
    if session_data.get("blocked_until", 9999999999) < int(time.time()):
        # Block expired, reset junk count and status
        session_data["junk_count"] = 0
        session_data["status"] = str(intent)
        prnt.prLightPurple("User is unblocked now. Can engage with the bot again.")
        db_ut.update_conversation(session_data, user_number)
    
    if not intent:
        return DIFF_LANG_MSGS["internal_error"][language]
    
    if intent == "junk":
        session_data["junk_count"] = session_data.get("junk_count", 0) + 1
    # else:
    #     session_data["junk_count"] = 0
 
    if session_data.get("junk_count",0) > JUNK_THRESHOLD:
        # intent = 'end_of_chat'
        prnt.prLightPurple("User wants unnecessary engagement. Marking the session as junk")
        session_data["blocked_until"] = int(time.time()) + 60 * int(os.getenv("BLOCK_DURATION",10))  # Block the user for 10 minutes
        session_data["status"] = "junk"
        db_ut.update_conversation(session_data, user_number)
        return db_ut.move_sessions_to_conversations_block_chat(user_number=user_number, session_data=session_data)


    if intent == "greetings":        
        return DIFF_LANG_MSGS['greet_user'][language]

    if intent == "end_of_chat":
        prnt.prLightPurple("Marking the session as completed")
        session_data["status"] = "completed"
        db_ut.update_conversation(session_data, user_number)
        return db_ut.move_sessions_to_conversations_end_of_chat(user_number=user_number,session_data=session_data)
    else:
        session_data["status"] = intent

    # for blocking user for engaging the bot unnecessrily
    '''
    if intent == "unnecessary_engagement":
        prnt.prLightPurple("User wants unnecessary engagement. Marking the session as completed")
        session_data["blocked_until"] = int(time.time()) + 60 * 5  # Block the user for 5 minutes
        session_data["status"] = "completed"
        db_ut.update_conversation(session_data, user_number)
        return db_ut.move_sessions_to_conversations_block_chat(user_number=user_number,session_data=session_data)
    '''

  # --- Store "Follow-up" selection if user just selected it ---
    # Normalize user message for comparison
    prnt.prGreen(f'user_message: {user_message}')

    # Solution 1: Check if user_message is a string or dict
    if isinstance(user_message, dict):
        # Handle dictionary case - you might want to extract specific fields
        # or convert to string representation
        user_msg_norm = str(user_message).strip().lower()
        # Or extract specific field if that's what you need:
        # user_msg_norm = user_message.get('first_name', '').strip().lower()
    elif isinstance(user_message, str):
        user_msg_norm = user_message.strip().lower()
    else:
        user_msg_norm = str(user_message).strip().lower()


    followup_variants = ["follow up", "follow-up", "followup"]
    if user_msg_norm in followup_variants:
        if "appointment_details" not in session_data:
            session_data["appointment_details"] = {}
        session_data["appointment_details"]["follow_up_payment"] = True
        db_ut.update_conversation(session_data, user_number)

    # --- Bot message generation (likely the heaviest) ---
    t0 = time.time()
    rag_answer = None
    if intent in ["generic", "info", "inquiry", "question"]:
        try:
            rag_answer = rag.rag_langchain_without_history(
                query=user_message,
                doctor_name="",
                hospital_name="",
                speciality_name="",
                patient_number=user_number,
                language=language
            )
        except Exception as e:
            prnt.prRed(f"RAG failed: {e}")

    #  If RAG gives answer → use it
    if rag_answer:
        bot_message = rag_answer
        tokens = {"completion_tokens": 0, "prompt_tokens": 0}
    else:
        #  Else → fallback to normal LLM
        bot_message, tokens = get_bot_message_with_tokens(
            intent,
            history,
            user_message,
            user_number,
            session_data.get("temp_data"),
            language,
        )

    # # Get the bot's response from the AI engine
    # bot_message, tokens = get_bot_message_with_tokens(
    #     intent,
    #     history,
    #     user_message,
    #     user_number,
    #     session_data.get("temp_data"),
    #     language,
    # )
    prnt.prLightGray(f"[TIMING] get_bot_message_with_tokens: {time.time()-t0:.2f}s")

    prnt.prYellow(f"[TIMING] ai_engine total inner: {time.time()-start_total:.2f}s")

    # print_and_log(f"\nAfter getting bot message: {type(bot_message)}")
    if isinstance(bot_message, dict):
        if bot_message.get("type", "") == "otp":
            # User must have received an OTP and needs to verify it
            if "temp_data" not in session_data:
                session_data["temp_data"] = {}
            session_data["temp_data"]["otp_data"] = {
                "otp": bot_message.get("otp"),
                "filename": bot_message.get("filename"),
                "filetype": bot_message.get("filetype"),
            }
            bot_message = bot_message.get("body_text")

        elif bot_message.get("type", "") == "document":
            # OTP verification must have succeeded. Remove otp_data from session_data
            session_data["temp_data"].pop("otp_data")
            #session_data["temp_data"].pop("attachmentData") # here i want to remove the attachmentData which is base64 encoded data

        elif bot_message.get("type", "") == "appointment_booking":
            bot_message = bot_message.get("body_text")

    # Create an appropriate WhatsApp interactive message where needed
    #bot_message_for_wa = bot_message.copy()
    
    import copy
    
    bot_message_for_wa = copy.deepcopy(bot_message)


    if isinstance(bot_message, str):
        prnt.prYellow(f'624: Inside bot_message is str')
        bot_message_for_wa = convert_bot_msg_to_WA_format(
            bot_message, user_number, history, language, session_data.get("temp_data")
        )

    # Update the session's conversation history
    session_data["conversation"][-1]["bot"] = bot_message
    session_data["conversation"][-1]["bot_timestamp"] = int(time.time() * 1000)
    session_data["conversation"][-1]["bot_msg_tokens"] = tokens['completion_tokens']
    session_data["conversation"][-1]["prompt_tokens"] = tokens['prompt_tokens']

    # TODO (M): See if this can be called only when
    get_session_data_result = db_ut.get_session_data(user_number)
    
    if get_session_data_result:
        session_data["language"] = get_session_data_result.get("language", "")
        session_data["appointment_details"] = get_session_data_result.get(
            "appointment_details", {}
        )
        if session_data["appointment_details"]:
            session_data["payment_status"] = get_session_data_result.get(
                "payment_status", False
            )

    '''
    prnt.prGreen(f'BEFORE: bot_message_for_Wa = {bot_message_for_wa}')
    
    for item in session_data['conversation']:
        bot_response = item.get('bot')
        if isinstance(bot_response, dict) and bot_response.get('type') == 'document':
            bot_response['attachmentData'] = 'PDF File in base64 format'
            break
    '''    
    db_ut.update_conversation(session_data, user_number)
    
    # prnt.prRed(f'AFTER : bot_message_for_Wa = {bot_message_for_wa}')
    # prnt.prLightGray(
    #     f"\nHistory:\n{json.dumps(session_data['conversation'], indent=2)}"
    # )

    return bot_message_for_wa


def convert_bot_msg_to_WA_format(bot_message, user_number, history, language, temp_data=None):
    prnt.prYellow(f"\nBot message before formatting for WA: {bot_message}\n")
    bot_message_for_wa = bot_message

    # --- Prevent payment if follow-up was already selected ---
    session_data = db_ut.get_session_data(user_number)
    appointment_details = session_data.get("appointment_details", {})
    is_registered = session_data.get("is_registered")
    #print(f":is_registered :  {type(is_registered)}")
    # if appointment_details.get("follow_up_payment"):
    #     prnt.prYellow("Follow Up payment already selected. Not offering payment options.")
    #     return DIFF_LANG_MSGS["follow_up_no_payment"][language]

    if "Would you like to pay now or later at the hospital" in bot_message:
        bot_message_for_wa = {
            "type": "payment_buttons",
            "body_text": bot_message,
        }
         
        if "booked" in bot_message:
            if is_registered:
                bot_message_for_wa["options"] = ["Pay Now", "Pay later"]
            else:
                bot_message_for_wa["options"] = ["Pay now", "Pay later"]
        elif "rescheduled" in bot_message:
            if is_registered:
                bot_message_for_wa["options"] = ["Pay now", "Pay later"]
            else:
                bot_message_for_wa["options"] = ["Pay now", "Pay later"]

        bot_message = bot_message_for_wa["body_text"]
    
    elif "Kya aap abhi online payment karna chahenge" in bot_message:
        # add payment options in Hindi to the message
        bot_message_for_wa = {
            "type": "payment_buttons",
            "body_text": bot_message,
        }
        
        if "book" in bot_message:
            if is_registered:
                bot_message_for_wa["options"] = ["Abhi Pay karein", "Baad mein"]
            else:
                bot_message_for_wa["options"] = ["Pay karein","Baad mein"]
        elif "badal" in bot_message:
            if is_registered:
                bot_message_for_wa["options"] = [
                    "Abhi pay karein",
                    "Baad mein",
                ]
            else:
                bot_message_for_wa["options"] = [
                    "Pay karein",
                    "Baad mein",
                ]

        bot_message = bot_message_for_wa["body_text"]

    elif "Tap the button below to complete your payment" in bot_message:
        bot_message_for_wa = {
            "type": "payment_buttons",
            "body_text": bot_message,
        }
        # is_new_patient = not temp_data.get("mrno") if temp_data else True

        if "booked" in bot_message:
            if is_registered:
                bot_message_for_wa["options"] = ["Pay Now"]
            else:
                bot_message_for_wa["options"] = ["Pay now"]
        
        bot_message = bot_message_for_wa["body_text"]
    
    elif "Payment karne ke liye ye button dabayein" in bot_message:
        # add payment options in Hindi to the message
        bot_message_for_wa = {
            "type": "payment_buttons",
            "body_text": bot_message,
        }
        # is_new_patient = not temp_data.get("mrno") if temp_data else True
        
        if "book" in bot_message:
            if is_registered:
                bot_message_for_wa["options"] = ["Abhi Pay karein"]
            else:
                bot_message_for_wa["options"] = ["Pay karien"]

        bot_message = bot_message_for_wa["body_text"]
    
    elif ("I'll need a few details to register the new patient" in bot_message) or (
        "Payment karne se pahle mujhe aapse naye patient ke kuch detail chahiye honge"
        in bot_message
    ):
        # create the registration form with some fields auto-filled
        bot_message_for_wa = create_registration_form(user_number, history, language)

    return bot_message_for_wa


def get_summary(user_number: str) -> str:
    """Summarise the conversation."""

    conversation = db_ut.get_session_data(user_number)
    conversation = conversation["conversation"]

    prnt.prRed(f'conversation = \n \n {conversation}')
    '''
    pdfdata='PDF File sent'

    # Method 1: Check if attachmentData key exists before assigning
    last_bot_message = conversation[-1].get("bot", {})
    if isinstance(last_bot_message, dict) and "attachmentData" in last_bot_message:
        conversation[-1]["bot"]["attachmentData"] = pdfdata
        print("attachmentData updated successfully")
    else:
        print("attachmentData key not found in the last bot message")

    '''
    
    user_first_msg = ""
    if conversation and isinstance(conversation[0], dict):
        user_first_msg = conversation[0].get("user", "")

    user_prompt = prompts.summarise_and_dispose_prompt.format(conversation=conversation)

    messages = [{"role": "user", "content": user_prompt}]

    chat_completion_request = dc.ChatCompletionRequest(
        messages=messages, response_format_type="json_object"
    )
    completion = chat_completion_with_tools(chat_completion_request)
    if not completion:
        return "An error occurred"

    llm_response = json.loads(completion["choices"][0]["message"]["content"])

    if user_first_msg in ["HELLO"]:
        if "summary" in llm_response:
            llm_response["summary"] += "User reach out from website."

    prnt.prGreen(f"SUMMARY : {llm_response}")

    return llm_response


def transcription(file_path, model="gpt-4o-audio-preview"):
    """Transcribe an audio file in English."""

    # Open the local audio file in binary mode
    with open(file_path, "rb") as audio_file:
        audio_data = audio_file.read()

    # Encode the audio file in base64
    encoded_audio = base64.b64encode(audio_data).decode("utf-8")

    completion = openai_client.chat.completions.create(
        model=model,
        modalities=["text", "audio"],
        audio={"voice": "alloy", "format": "mp3"},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompts.audio_transcription_prompt,
                    },
                    {
                        "type": "input_audio",
                        "input_audio": {"data": encoded_audio, "format": "mp3"},
                    },
                ],
            },
        ],
    )

    transcribed_audio = completion.choices[0].message.audio.transcript

    return transcribed_audio


def get_disposition(conversation_summary: str) -> tuple[str] | tuple[None]:
    """
    Dispose the conversation as one of the pre-defined disposition categories based on the conversation summary.
    """
    # prnt.prRed(f"Disposition : {dispositions.dispositions}\n")
    prnt.prPurple("\nTrying to dispose the call now.")

    chat_completion_request = dc.ChatCompletionRequest(
        system_prompt="You're a helpful assistant.",
        user_prompt=prompts.disposition_prompt.format(
            disposition_classes=dispositions.sub_dispositions,
            summary=conversation_summary,
        ),
    )
    completion = chat_completion_with_tools(chat_completion_request)
    if not completion:
        return None, None

    # categories = completion.choices[0].message.content
    categories = completion["choices"][0]["message"]["content"]
    if categories:
        categories = categories.replace("```python", "")
        categories = categories.replace("\n", "")
        categories = categories.replace("```", "")
        categories = ast.literal_eval(categories)
        prnt.prGreen("\nDISPOSITION:")
        prnt.prLightPurple(categories)

    if isinstance(categories, list) and categories:
        sub_disposition = categories[0]
        if sub_disposition == "Patient asked to cancel":
            sub_disposition = "No response from the customer"

        # However, give higher priority to any IP leads even if other sub-dispositions were found
        if "Open IP Leads" in categories:
            sub_disposition = "Open IP Leads"

        disposition = None
        for d, subd_list in dispositions.class_subclass_map.items():
            if sub_disposition in subd_list:
                disposition = d
                break

        prnt.prLightPurple(
            f"Final disposition: {disposition}, sub-disposition: {sub_disposition}"
        )
        return disposition, sub_disposition

    return None, None


if __name__ == "__main__":
    # update_payment_ids('dshjkbakh','91xxxxxxxxxx')
    print_and_log(get_summary("91xxxxxxxxxx"))
    # with open("app/utils/tamil.ogg", "rb") as audio_file:
    #     result = transcription(file=audio_file)
    #     print_and_log(result)
    # audio_url = "app/Downloads/whatsapp_voice_media/1766339024159538.mp3"
    # transcription_result = transcription(audio_url)
    # print_and_log(transcription_result)


"""
def streaming_chat_completion(
    system_prompt: str,
    user_prompt: str,
    model: str = "gpt-4o-mini",
    type: str | None = None,
    image_url: str | None = None,
    response_format_type: str = "json_object",
):
    print_and_log("\n Inside Streaming API call")

    print_and_log(f"\n SYstem: {system_prompt}")
    print_and_log(f"\nUser prompt: {user_prompt}")

    # Stream The Response
    def generate():
        stream = openai_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            # response_format={"type": response_format_type},
            stream=True,
        )
        # print_and_log(f'\nCompletion: {completion}')

        for chunk in stream:
            print_and_log(f"\nChunk: {chunk}")
            yield chunk

    return generate(), {"Content-Type": "text/plain"}
"""
