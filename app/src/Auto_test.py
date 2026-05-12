import sys
import os
# import time

# from app.utils.whatsapp_utils import create_text_message, send_message

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.llm_utils as llm_ut
import app.utils.print_utils as prnt
import app.utils.db_utils as db_ut
import pandas as pd
from dotenv import load_dotenv
import requests
from sentence_transformers import SentenceTransformer, util


load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
Chat_ids = os.getenv("CHAT_IDS").split(",")

# Load SBERT model once (outside functions, for speed)
sbert_model = SentenceTransformer("all-MiniLM-L6-v2")

TEST_USER_NUMBER = "91xxxxxxxxxx"  


def send_csv_to_telegram(file_path):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument"
    for CHAT_ID in Chat_ids:
        with open(file_path, "rb") as f:
                response = requests.post(
                    url, data={"chat_id": CHAT_ID.strip()}, files={"document": f}
                )
        print("Telegram response:", response.json())
        print(f"Sent to {CHAT_ID}, Telegram response:", response.json())

def is_similar(a: str, b: str, threshold: float = 0.75) -> bool:
    """Check semantic similarity between two sentences using Sentence-BERT + cosine similarity."""
    if not isinstance(a, str): 
        a = str(a)
    if not isinstance(b, str): 
        b = str(b)

    # Encode both texts into embeddings
    embeddings = sbert_model.encode([a, b], convert_to_tensor=True)

    # Compute cosine similarity
    cosine_sim = util.cos_sim(embeddings[0], embeddings[1]).item()
    
    return cosine_sim >= threshold

print(is_similar("Please share your symptoms.", "Could you tell me what symptoms you are experiencing?"))
    # True (cosine similarity ~0.88)

def test_questions():
    df = pd.read_csv(
        os.path.join(os.path.dirname(__file__), "..", "rag", "Auto_testing.csv")
    )

    # df["Bot_Responses"] = df["Questions"].apply(process_user_message)
    df["Bot response"] = df.apply(
        lambda x: process_user_message(x["User Input"], bulk_testing=True), axis=1
    )

    if "Actual Output" in df.columns:
        # similarity check
        df["Is_Match"] = df.apply(
            lambda x: is_similar(x["Actual Output"], x["Bot response"]), axis=1
        )

        mismatches = df[~df["Is_Match"]]
        mismatch_ratio = len(mismatches) / len(df)

        print(f"\nTotal rows: {len(df)}, Mismatches: {len(mismatches)}, Ratio: {mismatch_ratio:.2%}")

        if mismatch_ratio > 0.1:  # More than 10% different context
            output_file = os.path.join(os.path.dirname(__file__), "..", "rag", "Auto_testing.csv")
            df.to_csv(output_file, index=None)
            send_csv_to_telegram(output_file)
        else:
            print("\n✅ All good! Less than 10% mismatches.")
    else:
        print("\n⚠️ 'Actual Output' column not found in CSV.")

    # output_file = os.path.join(os.path.dirname(__file__), "..", "rag", "Chatbot_Testing.csv")
    # df.to_csv(output_file, index=None)

    # Send CSV to Telegram after saving
    #send_csv_to_telegram(output_file)

def process_user_message(user_message: str, bulk_testing=True):
    if bulk_testing:
        prnt.prGreen(f"\n--------\nUSER MESSAGE: {user_message}")
    session_data = db_ut.get_user_conversation(TEST_USER_NUMBER)

    # # --- Block logic start ---    
    # now = int(time.time())

    # past_session = db_ut.get_user_past_conversation(TEST_USER_NUMBER)
    # past_session_data = past_session.get("session_data", {})
    # blocked_until = session_data.get("blocked_until", 0) 
    # prnt.prRed(f"\n KNN 537 blocked_until = {blocked_until}, past_session_data = {past_session_data}")
    # blocked_until_past = past_session_data.get("blocked_until",0) 
    # if blocked_until > now or blocked_until_past > now:
    #     block_time = max(blocked_until, blocked_until_past)
    #     print(f"User {TEST_USER_NUMBER} is blocked until {block_time}")
    #     send_message(create_text_message(TEST_USER_NUMBER, "You are temporarily blocked for repeated/unnecessary messages. Please try again later."))
    #     return
  
    bot_message = llm_ut.ai_engine(
        user_number=TEST_USER_NUMBER, user_message=user_message, data=session_data
    )

    if isinstance(bot_message, dict):
        test_bot_message = bot_message.get("body_text", "")
        options = bot_message.get("options", [])
        interactive_msg_type = bot_message.get("type", "")

        if "list" in bot_message.get("type", "") and isinstance(options[0], dict):
            if "section_titles" not in bot_message:
                options = [
                    f"{o[bot_message['option_title_field']]}\n\t{o.get(bot_message['option_description_field'], '')}"
                    for o in options
                ]
                options = "\n\t- ".join(options)
                test_bot_message += f"\n\t- {options}"
            else:
                # multiple sections
                for item in bot_message["options"]:
                    # each item is a dict
                    test_bot_message += f"\n\n- {item['date']}"
                    options = "\n\t- ".join(item["time_slots"])
                    test_bot_message += f"\n\t- {options}"

        elif "buttons" in bot_message.get("type"):
            options = "\n\t- ".join(options)
            test_bot_message += f"\n\t- {options}"

        elif interactive_msg_type == "document":
            test_bot_message += f"\n\t- {bot_message.get('filename', '')}"

        prnt.prCyan(f"\nBOT MESSAGE ({type(bot_message)}): {test_bot_message}")
        return test_bot_message

    if isinstance(bot_message, str):
        prnt.prCyan(f"\nBOT MESSAGE ({type(bot_message)}): {bot_message}")
        return bot_message


if __name__ == "__main__":
    test_questions()
    while True:
        user_message = input("\n--------\nType your message: ")
        process_user_message(user_message)
