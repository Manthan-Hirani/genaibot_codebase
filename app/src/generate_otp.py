import os
import requests
import sys
from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.src.logger import print_and_log

# urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Load environment variables

gupshup_user_id = os.getenv("GUPSHUP_USER_ID")
gupshup_password = os.getenv("GUPSHUP_PASSWORD")
gupshup_mask = os.getenv("GUPSHUP_MASK")


def send_otp_gupshup(recipient_number, otp):
    """
    Send an OTP using Gupshup API.

    :param recipient_number: Recipient's phone number in E.164 format
    :param otp_message: OTP message text
    """
    url = "https://enterpriseapi.smsgupshup.com/GatewayAPI/rest"
    params = {
        "userid": gupshup_user_id,
        "password": gupshup_password,
        "send_to": recipient_number,
        "method": "SendMessage",
        "msg_type": "TEXT",
        "msg": f"OTP {otp} for receiving your invoice from CK Birla Hospital. Please share with agent for completing the verification process. -CK Birla Healthcare",
        "auth_scheme": "plain",
        "v": "1.1",
        "format": "text",
    }

    response = requests.get(url, params=params)
    if response.status_code == 200:
        print_and_log(f"Message sent successfully: {response.text}")
    else:
        print_and_log(
            f"Failed to send message ({response.status_code}): {response.text}"
        )


if __name__ == "__main__":
    recipient_number = "91xxxxxxxxxx"

    send_otp_gupshup(recipient_number,'654')
    # Uncomment the following line to test Twilio verification
    # print_and_log(verify_otp_twilio(recipient_number, "687"))
