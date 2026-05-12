from openai import OpenAI
import os
import json
from dotenv import load_dotenv
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.src.logger import print_and_log
load_dotenv()



# Initialize the OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def transcribe_audio(file_path):
    """
    Transcribe an audio file using Whisper API in the source language.

    :param file_path: Path to the audio file.
    :return: Transcribed text in the source language.
    """
    try:
        with open(file_path, "rb") as audio_file:
            print_and_log("Uploading audio file for transcription...")
            transcription = client.audio.transcriptions.create(
                file=audio_file, model="whisper-1"
            )
        source_text = transcription.text
        # print_and_log("Transcription completed in source language:\n", source_text)
        return source_text
    except Exception as e:
        print_and_log("An error occurred during transcription:", e)
        return None


def translate_text_to_english(text):
    """
    Translate text to English using GPT-4o with chat completions.

    :param text: Text in the source language.
    :return: Translated English text.
    """
    try:
        print_and_log("Translating text to English...")
        completion = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful translator assistant.",
                },
                {
                    "role": "user",
                    "content": f"Translate the following text to English and give the response in json formate json object will be having keys original_text and translated_text :\n{text}",
                },
            ],
        )
        english_translation = completion.choices[0].message.content
        # print_and_log("Translation completed:\n", english_translation)
        return english_translation
    except Exception as e:
        print_and_log(f"An error occurred during translation:  {e}")
        return None


if __name__ == "__main__":
    # Ensure your OpenAI API key is set as an environment variable
    # Example: export OPENAI_API_KEY="your_openai_api_key"
    if not os.getenv("OPENAI_API_KEY"):
        print_and_log(
            "OpenAI API key not found. Please set it in your environment variables."
        )
    else:
        # Path to your audio file
        # audio_path = "./audios/tamil.m4a"
        # script_dir = os.path.dirname(os.path.abspath(__file__))
        # audio_path = os.path.join(script_dir, "audios", "tamil.m4a")
        # test_path = os.path.join(script_dir)
        # Move one directory back
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        audio_path = os.path.join(
            parent_dir, "Downloads", "whatsapp_voice_media", f"{1250146699379907}.ogg"
        )
        # print_and_log("Path is :", test_path)

        # Step 1: Transcribe audio in the source language
        source_transcription = transcribe_audio(audio_path)

        if source_transcription:
            # Step 2: Translate the transcription to English
            english_translation = translate_text_to_english(source_transcription)

            if english_translation:
                english_translation = json.loads(english_translation)
                print_and_log(
                    f"\nFinal Translated Text (English):\n{english_translation}"
                )
