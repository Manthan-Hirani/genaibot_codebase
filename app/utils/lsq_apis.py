import os
import sys
import json
from typing import Optional
import requests
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import app.utils.print_utils as prnt
from app.src.logger import print_and_log


load_dotenv()

LSQ_BASE_URL = os.getenv("LSQ_BASE_URL")
LSQ_ACCESS_ID = os.getenv("LSQ_ACCESS_ID")
LSQ_SECRET_KEY = os.getenv("LSQ_SECRET_KEY")


def call_lsq_api(
    url: str,
    method: str,
    headers: Optional[dict] = None,
    payload: Optional[dict] = None,
    params: Optional[dict] = None,
    api_name: str = "Not passed",
) -> dict:
    """
    Call the specified LSQ (Lead Sqaured) API with the specified parameters and payload.
    """
    prnt.prPurple(f"\nCalling {api_name} LSQ API")
    try:
        if method == "GET":
            prnt.prLightPurple(f"params: {json.dumps(params, indent=2)}")
            response = requests.get(url, headers=headers, params=params, verify=False)
        elif method == "POST":
            prnt.prLightPurple(
                f"\nPARAMS: {params}\n\nPAYLOAD:\n{json.dumps(payload, indent=2)}"
            )
            response = requests.post(
                url,
                headers=headers,
                params=params,
                json=payload,
                verify=False,
            )
        else:
            raise ValueError("Unsupported HTTP method")

        response.raise_for_status()  # throw an exception for HTTP codes 400-599

    except requests.Timeout:
        prnt.prRed(f"{api_name}: Timeout")
        return {"status": "error", "message": "Request timed out"}
    except Exception as e:
        prnt.prRed(f"Request failed due to: {e}")
        return {"status": "error", "message": f"{api_name}: {e}"}

    return response.json()


def create_or_update_lead(
    phone: str,
    conversation_summary: str,
    disposition: str,
    sub_disposition: str,
    call_human_agent: str,
    other_details: list[dict] = None,
) -> Optional[dict]:
    """
    When we want to download an invoice, session id needs to be given as a cookie and we need to log in to the correct hospital.
    """
    params = {
        "accessKey": LSQ_ACCESS_ID,
        "secretKey": LSQ_SECRET_KEY,
    }
    headers = {"Content-Type": "application/json"}

    url = f"{LSQ_BASE_URL}/v2/ProspectActivity.svc/CreateCustom"  # ?accessKey=<AccessKey>&secretKey=<SecretKey>"

    payload = {
        "LeadDetails": [
            {"Attribute": "Phone", "Value": phone},
            {"Attribute": "SearchBy", "Value": "Phone"},
            {"Attribute": "mx_CC_Lead_Stage", "Value": disposition},
            {"Attribute": "mx_BFI_Lead_Sub_Stage", "Value": sub_disposition},
            {"Attribute": "Lead Activity", "Value": "CKBH Whatsapp GenerativeAI"},
            {"Attribute": "Lead Source", "Value": "CKBH Whatsapp GenerativeAI"},
            {"Attribute": "mx_Hospital_Name", "Value": "CKBH"},
        ],
        "Activity": {
            "ActivityEvent": 269,
            "ActivityNote": conversation_summary,
            "Fields": [
                {"SchemaName": "mx_Custom_1", "Value": sub_disposition},
                {"SchemaName": "mx_Custom_2", "Value": call_human_agent},
            ],
        },
    }

    if other_details:
        payload["LeadDetails"] += other_details

    response = call_lsq_api(
        url,
        method="POST",
        headers=headers,
        params=params,
        payload=payload,
        api_name="Create_Update_Lead",
    )

    return response


if __name__ == "__main__":
    phone = "+91-xxxxxxxxxx"
    summary = 'The user requested their lab report, and the AI assistant provided a list of registered patients associated with the user\'s number, asking for confirmation of the patient. The user identified "Aarohi Ankit" as the patient, but the AI was unable to retrieve the lab report for Aarohi Ankit and offered to connect the user to a human agent for further assistance.'
    disposition = "Service"
    sub_disposition = "Lab reports"
    print_and_log(
        create_or_update_lead(
            phone=phone,
            conversation_summary=summary,
            disposition=disposition,
            sub_disposition=sub_disposition,
            call_human_agent="No",
        )
    )

"""
{
    "LeadDetails": [
        {
            "Attribute": "FirstName",
            "Value": "Sonal"
        },
        {
            "Attribute": "LastName",
            "Value": "Menon"
        },
        {
            "Attribute": "Phone",
            "Value": "+91-xxxxxxxxxx"
        },
        {
            "Attribute": "mx_Gender",
            "Value": "Female"
        },
         {
            "Attribute": "mx_Street1",
            "Value": "Bangalore"
        },
        {
            "Attribute": "SearchBy",
            "Value": "Phone"
        }
    ],
    "Activity": {
        "ActivityEvent": 269,
        "ActivityNote": "SEND THE TRANSCRIPT HERE PLEASE!",
        "Fields": [
            {
                "SchemaName": "mx_Custom_1",
                "Value": "The disposition"
            },
            {
                "SchemaName": "mx_Custom_2",
                "Value": "Yes"
            }
        ]
    }
}
"""
