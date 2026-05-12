import os
from typing import Optional
import requests
import sys
import json
from dotenv import load_dotenv
import base64
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.print_utils as prnt

from app.src.logger import print_and_log
from app.constants.language_mapping import DIFF_LANG_MSGS

load_dotenv()


HIS_BASE_URL = os.getenv("HIS_BASURL")
HIS_BASE_URL_2 = os.getenv("HIS_BASURL_2")
HIS_GURGAON_USERNAME = os.getenv("HIS_GURGAON_USERNAME")
HIS_DELHI_USERNAME = os.getenv("HIS_DELHI_USERNAME")
HIS_PASSWORD = os.getenv("HIS_PASSWORD")
HIS_LOGINTYPE = os.getenv("HIS_LOGINTYPE")

# HIS credentials
HIS_CREDENTIALS = {
    "gurgaon": {
        "j_username": os.getenv("HIS_GURGAON_USERNAME"),
        "j_password": os.getenv("HIS_PASSWORD"),
        "j_loginType": "rhis",
    },
    "delhi": {
        "j_username": os.getenv("HIS_DELHI_USERNAME"),
        "j_password": os.getenv("HIS_PASSWORD"),
        "j_loginType": "rhis",
    },
}

# TODO (M): Remove the 'other' key before deployment
SITE_IDS = {"gurgaon": 2, "delhi": 254010, "other": 2}
# hospitalId = {"gurgaon": 2, "delhi": 254010, "other": 2}

def call_his_api(
    url: str,
    method: str = "GET",
    cookies: Optional[dict] = None,
    headers: Optional[dict] = None,
    payload: Optional[dict] = None,
    params: Optional[dict] = None,
    api_name: str = "Not passed",
) -> requests.Response | None:
    """
    Call the specified HIS (Hospital Information System) API with the specified parameters and payload.
    """
    prnt.prPurple(f"\nCalling {api_name} HIS API")
    response = None
    try:
        if method == "GET":
            prnt.prLightPurple(f"params: {json.dumps(params, indent=2)}")
            response = requests.get(
                url, headers=headers, cookies=cookies, params=params, verify=False
            )
        elif method == "POST":
            prnt.prLightPurple(
                f"\nPAYLOAD for {api_name}:\n{json.dumps(payload, indent=2)}"
            )
            response = requests.post(
                url,
                headers=headers,
                cookies=cookies,
                params=params,
                json=payload,
                verify=False,
            )

        prnt.prGreen(f" {api_name}:\n{response}")
        response.raise_for_status()
        prnt.prLightPurple(f"RESPONSE : {response}")

        # if api_name == "generate_invoice":
        return response

        # return response.json()

    # except requests.Timeout:
    #     prnt.prRed(f"{api_name}: Timeout")
    #     return e
    #     # return {"status": "error", "message": "Request timed out"}, 408
    # except requests.RequestException as e:
    #     prnt.prRed(f"{api_name}: {e}")
    #     # return {"status": "error", "message": f"{api_name}: Failed"}
    except Exception as e:
        prnt.prRed(f"Request failed due to: {e}")
        print_and_log(f"Exception type: {type(e)}")
        return None
        # return {"status": "error", "message": f"{api_name}: Failed"}


def login_and_get_session_id(hospital: str) -> Optional[str]:
    """
    When we want to download an invoice, session id needs to be given as a cookie and we need to log in to the correct hospital.
    """

    credentials = HIS_CREDENTIALS.get(hospital)
    
    prnt.prLightPurple(f"Inside get session id API: {hospital}")
    
        # Pick correct username depending on hospital
    if hospital == "gurgaon":
        j_username = HIS_GURGAON_USERNAME
    elif hospital == "delhi":
        j_username= HIS_DELHI_USERNAME
    else:
        prnt.prRed(f"Unknown hospital: {hospital}")
        return None
    
    if not j_username:
        prnt.prRed(f"Missing HIS credentials for {hospital}")
        return None
    
    if not credentials:
        prnt.prRed(f"Couldn't get HIS credentials for {hospital}")
        return None

    # url = f"{HIS_BASE_URL}/rhis/j_mobile_security_check"
    url = f"{HIS_BASE_URL_2}/rhis/j_mobile_security_check?j_username={j_username}&j_password={HIS_PASSWORD}&j_loginType={HIS_LOGINTYPE}"
    response = call_his_api(
        url, method="GET", params=credentials, api_name="Login API"
    )

    if response:
        response = response.json()
        session_id = response.get("sessionId") if response else None
        prnt.prLightPurple(f"Session Id: {session_id}")
        return session_id


def call_payment_receipt_api(payload: dict, session_id: str, save_dir: str = "app/Downloads/Payments", filename: str = "payment_receipt.pdf"):
    """
    Generate the payment receipt i.e., the invoice for the payment made by the user.
    Response is Base64 PDF -> decode and save.
    Example payload:
    {
        "mrno": "CKBHG0000211969",
        "paidAmount": 10,
        "paymentMode": 1003507123,
        "siteId": 2,  # relates to the hospital
        "phoneNo": "918888888888"
    }
    """
    # url = f"{HIS_BASE_URL}/rhis/df/whatsapp/patientPaymentReceipt"
    url = f"{HIS_BASE_URL_2}/rhis/df/whatsapp/patientPaymentReceipt"
    cookies = {"JSESSIONID": session_id}
    headers = {"Content-Type": "application/json"}

    response = call_his_api(
        url,
        method="POST",
        cookies=cookies,
        headers=headers,
        payload=payload,
        # api_name="Payment Receipt API",  
        api_name="generate_invoice"
    )

    return response

    # if not response:
    #     return None

    # try:
    #     resp_json = response.json()
    #     base64_pdf = response.get("pdfBase64")   # confirm correct key

    #     # # Check if the API returned an error
    #     # if resp_json.get("meta", {}).get("status") != 200:
    #     #     error_msg = resp_json.get("meta", {}).get("message", "Unknown error")
    #     #     prnt.prRed(f"Payment Receipt API error: {error_msg}")
    #     #     print_and_log(f"Full error response: {resp_json}")
    #     #     return None
        
    #     # # Extract PDF data - try different possible keys
    #     # base64_pdf = resp_json.get("pdfBase64") or resp_json.get("data", {}).get("pdfBase64")

    #     if not base64_pdf:
    #         prnt.prRed("No PDF data found in Payment response")
    #         prnt.prYellow(f"Response structure: {list(resp_json.keys())}")
    #         # if "data" in resp_json:
    #         #     prnt.prYellow(f"Data structure: {list(resp_json['data'].keys())}")
    #         return None

    #     Path(save_dir).mkdir(parents=True, exist_ok=True)
    #     file_path = os.path.join(save_dir, filename)

    #     with open(file_path, "wb") as f:
    #         f.write(base64.b64decode(base64_pdf))

    #     prnt.prGreen(f"Payment Receipt PDF saved: {file_path}")
    #     return file_path
    
    # except json.JSONDecodeError as e:
    #     prnt.prRed(f"Invalid JSON response from Payment API: {e}")
    #     print_and_log(f"Raw response: {response.text}")
    #     return None
    # except Exception as e:
    #     prnt.prRed(f"Error handling Payment API response: {e}")
    #     print_and_log(f"Raw response: {response.text}")
    #     return None


def call_get_user_info_api(mobile_number: str, session_id: str):
    """
    Fetch a registered user's info from the HIS.

    Sample response:
    {"data": {"patient": [
        {"MRNO": "CKBHG0000164213",
        "PatientName": "Miss MADHURA G"},
        {"MRNO":"CKBHG0000164214",
        "PatientName":"Mr NARESH G"}
    ]},
    "meta": {"message": "success", "status": 200}}
    """
    # url = f"{HIS_BASE_URL}/rhis/df/whatsapp/searchPatient?mobileNo={mobile_number}"
    url = f"{HIS_BASE_URL_2}/rhis/df/whatsapp/searchPatient?mobileNo={mobile_number}"
    cookies = {"JSESSIONID": session_id}
    response = call_his_api(
        url, method="GET", cookies=cookies, api_name="get_user_info"
    )
    return response


def call_register_user_api(payload: dict, session_id: str, save_dir: str = "app/Downloads/Invoices", filename: str = "registration.pdf"):
    """
    Register a new patient at a hospital.
    Response is Base64 PDF -> decode and save.

    Example payload:
    {
        "gender": "Female",
        "patientName": "NARESH G",
        "dob": "01/01/1998",
        "emailId": "abc@g.com",
        "siteId": 2,  # relates to the hospital
        "mobileNo": "9191919192",
    }
    """
    prnt.prGreen(f"inside call_registered_user_api $$$$$$$$$")
    # url = f"{HIS_BASE_URL}/rhis/df/whatsapp/registerPatient"
    url = f"{HIS_BASE_URL_2}/rhis/df/whatsapp/registerPatient"

    cookies = {"JSESSIONID": session_id}
    headers = {"Content-Type": "application/json"}

    response = call_his_api(
        url,
        method="POST",
        cookies=cookies,
        headers=headers,
        payload=payload,
        api_name="Register User API",
    )
    
    if not response:
        return DIFF_LANG_MSGS["internal_error"]["English"]


    try:
        resp_json = response.json()
        base64_pdf = resp_json.get("pdfBase64")   # confirm correct 

        # # Check if the API returned an error
        # if resp_json.get("meta", {}).get("status") != 200:
        #     error_msg = resp_json.get("meta", {}).get("message", "Unknown error")
        #     prnt.prRed(f"Registration API error: {error_msg}")
        #     print_and_log(f"Full error response: {resp_json}")
        #     return None
        
        # # Extract PDF data
        # base64_pdf = resp_json.get("pdfBase64")

        if not base64_pdf:
            prnt.prRed("No PDF data found in Registration response")
            prnt.prYellow(f"Response structure: {list(resp_json.keys())}")
            return DIFF_LANG_MSGS["internal_error"]["English"]


        Path(save_dir).mkdir(parents=True, exist_ok=True)
        file_path = os.path.join(save_dir, filename)

        with open(file_path, "wb") as f:
            f.write(base64.b64decode(base64_pdf))

        mrno = resp_json.get("mrn") or resp_json.get("MRN")

        prnt.prGreen(f"Registration PDF saved: {file_path}")
        if mrno:
            prnt.prLightPurple(f"Registered MRNO: {mrno}")
        else:
            prnt.prYellow("MRNO not found in registration response!")

        # Return both MRNO and PDF path
        return {"mrno": mrno, "pdf_path": file_path}

    
    except json.JSONDecodeError as e:
        prnt.prRed(f"Invalid JSON response from Registration API: {e}")
        print_and_log(f"Raw response: {response.text}")
        # return None
        return ( 
                DIFF_LANG_MSGS["internal_error"]["English"]
            )
    except Exception as e:
        prnt.prRed(f"Error handling Registration API response: {e}")
        print_and_log(f"Raw response: {response.text}")
        # return None
        return ( 
                DIFF_LANG_MSGS["internal_error"]["English"]
            )


if __name__ == "__main__":
    # sample_payload = {
    #     "gender": "Male",
    #     "patientName": "NARESH2 Singh",
    #     "dob": "01/01/1998",
    #     "emailId": "abc3928@gmail.com.com",
    #     "siteId": 2,
    #     "mobileNo": "917777779876",
    # }
    sample_session_id = login_and_get_session_id("gurgaon")
    # sample_payload = {
    #     "mrno": "CKBHG0000220625",
    #     "paidAmount": 10,
    #     "paymentMode": 1003507123,
    #     "siteId": 2,
    #     "phoneNo": "917777778888",
    # }
    # res = call_payment_receipt_api(
    #     sample_payload,
    #     # save_dir="app/Downloads/Invoices",
    #     # filename="Invoice2.pdf",
    #     session_id=sample_session_id,
    # )
    # if isinstance(res, dict):
    #     prnt.prRed(f"Error response: {res.get('message')}")
    # else:
    #     downloaded = srv_ut.download_invoice_to_server("filename", res)
    #     # if downloaded:
    #     # return send_invoice_on_wa(filename, phone_number)
    # print_and_log("this is response ", res)
    # # print_and_log(register_user(sample_payload, sample_session_id))
    # # print_and_log(call_get_user_info_api(917777779876, sample_session_id))
    # # print_and_log(sample_session_id)
#########################################################    
    gurgaon_session = login_and_get_session_id("gurgaon")
    delhi_session = login_and_get_session_id("delhi")

    print_and_log(f"Gurgaon Session: {gurgaon_session}")
    print_and_log(f"West Delhi Session: {delhi_session}")
#########################################################
    session_id = login_and_get_session_id("gurgaon")

    if session_id:
        res = call_payment_receipt_api("CKBHG0000226729", session_id)

        if res:
            print_and_log("Receipts API response", res.json())
##########################################################

    # Register patient
    reg_payload = {
        "gender": "Female",
        "patientName": "NARESH G",
        "dob": "01/01/1998",
        "emailId": "abc@g.com",
        "siteId": 2,
        "mobileNo": "9191919192",
    }
    reg_pdf = call_register_user_api(reg_payload, session_id)
    print_and_log("Registration PDF path", reg_pdf)

    # Payment receipt
    pay_payload = {
        "mrno": "CKBHG0000164212",
        "paidAmount": 900,
        "paymentMode": 1003507123,
        "siteId": 2,
        "phoneNo": "9101305132",
    }
    pay_pdf = call_payment_receipt_api(pay_payload, session_id)
    print_and_log("Payment Receipt PDF path", pay_pdf)
