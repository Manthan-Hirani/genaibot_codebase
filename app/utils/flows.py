from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.backends import default_backend
import base64
import json
from flask import request, jsonify
import os
import hmac
import hashlib
import logging
from dotenv import load_dotenv
from datetime import date
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.src.logger import print_and_log

load_dotenv()
PRIVATE_PEM = os.getenv("PRIVATE_PEM")
public_pem = os.getenv("PUBLIC_PEM")
PEM_PASS = os.getenv("PEM_PASS")
APP_SECRET = os.getenv("ACCESS_TOKEN")


def handle_flows(payload_dict):
    # payload_str = request.data.decode("utf-8")
    # payload_dict = request.get_json()
    # valid = is_request_signature_valid(payload_dict)
    decryptedRequest = None
    # print_and_log("JUST checking ", payload_dict["encrypted_flow_data"])
    try:
        decryptedRequest = decrypt_request(payload_dict, PRIVATE_PEM, PEM_PASS)
        # print_and_log("\nData is \n", decryptedRequest)
    except Exception as e:
        print_and_log(e)
        raise FlowEndpointException(
            421, "Failed to decrypt the request. Please verify your private key."
        )
    aesKeyBuffer = decryptedRequest["aesKeyBuffer"]
    initialVectorBuffer = decryptedRequest["initialVectorBuffer"]
    decryptedBody = decryptedRequest["decryptedBody"]
    print_and_log(
        f"\naesKeyBuffer : {aesKeyBuffer}\ninitialVectorBuffer : {initialVectorBuffer},\ndecryptedBody : {decryptedBody}"
    )

    screenResponse = get_next_screen(decryptedBody)
    print_and_log(f"\n RESPONSE TO INCRIPT IS : {screenResponse}")
    enc_data = encrypt_response(screenResponse, aesKeyBuffer, initialVectorBuffer)
    print_and_log(enc_data)
    return enc_data
    return jsonify({"status": "healthy"}), 200


class FlowEndpointException(Exception):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


def decrypt_request(body, private_pem, passphrase):
    encrypted_aes_key = body.get("encrypted_aes_key")
    encrypted_flow_data = body.get("encrypted_flow_data")
    initial_vector = body.get("initial_vector")

    # Load private key
    private_key = load_pem_private_key(
        private_pem.encode(),
        password=passphrase.encode() if passphrase else None,
    )

    try:
        # Decrypt AES key created by client
        decrypted_aes_key = private_key.decrypt(
            base64.b64decode(encrypted_aes_key),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
    except Exception as e:
        print_and_log(e)
        # Failed to decrypt. Please verify your private key.
        # If you change your public key, return HTTP status code 421 to refresh the public key on the client.
        raise FlowEndpointException(
            421, "Failed to decrypt the request. Please verify your private key."
        )

    # Decrypt flow data
    flow_data_buffer = base64.b64decode(encrypted_flow_data)
    initial_vector_buffer = base64.b64decode(initial_vector)

    TAG_LENGTH = 16
    encrypted_flow_data_body = flow_data_buffer[:-TAG_LENGTH]
    encrypted_flow_data_tag = flow_data_buffer[-TAG_LENGTH:]

    # Initialize decryption
    cipher = Cipher(
        algorithms.AES(decrypted_aes_key),
        modes.GCM(initial_vector_buffer, encrypted_flow_data_tag),
    )
    decryptor = cipher.decryptor()

    try:
        decrypted_json_string = (
            decryptor.update(encrypted_flow_data_body) + decryptor.finalize()
        )
    except InvalidSignature:
        raise FlowEndpointException(
            400, "Decryption failed. Invalid signature in the flow data."
        )

    return {
        "decryptedBody": json.loads(decrypted_json_string.decode("utf-8")),
        "aesKeyBuffer": decrypted_aes_key,
        "initialVectorBuffer": initial_vector_buffer,
    }


def encrypt_response(response, aes_key_buffer, initial_vector_buffer):
    # Flip initial vector
    flipped_iv = bytes(~byte & 0xFF for byte in initial_vector_buffer)

    # Encrypt response data
    cipher = Cipher(algorithms.AES(aes_key_buffer), modes.GCM(flipped_iv))
    encryptor = cipher.encryptor()

    response_json = json.dumps(response).encode("utf-8")
    encrypted_data = encryptor.update(response_json) + encryptor.finalize()

    return base64.b64encode(encrypted_data + encryptor.tag).decode("utf-8")


def is_request_signature_valid(req):
    if not APP_SECRET:
        logging.warning(
            "App Secret is not set up. Please add your app secret in the .env file to check for request validation."
        )
        return True

    # Get the signature header from the request
    signature_header = req.headers.get("x-hub-signature-256", "")
    if not signature_header.startswith("sha256="):
        logging.error("Invalid signature header format")
        return False

    # Extract the signature and calculate the digest
    signature = signature_header.replace("sha256=", "")
    signature_bytes = bytes.fromhex(signature)

    hmac_instance = hmac.new(APP_SECRET.encode("utf-8"), req.data, hashlib.sha256)
    digest = hmac_instance.hexdigest()
    digest_bytes = bytes.fromhex(digest)

    # Perform a timing-safe comparison
    if not hmac.compare_digest(digest_bytes, signature_bytes):
        logging.error("Error: Request signature did not match")
        return False

    return True


# SCREEN_RESPONSES = {
#     "id": "DETAILS",
#     "title": "Details",
#     "terminal": True,
#     "layout": {
#         "type": "SingleColumnLayout",
#         "children": [
#             {
#                 "type": "Form",
#                 "name": "details_form",
#                 "children": [
#                     {
#                         "type": "TextInput",
#                         "label": "Name",
#                         "name": "name",
#                         "required": True,
#                     },
#                     {
#                         "type": "TextInput",
#                         "label": "Email",
#                         "name": "email",
#                         "input-type": "email",
#                         "required": True,
#                     },
#                     {
#                         "type": "TextInput",
#                         "label": "Phone",
#                         "name": "phone",
#                         "input-type": "phone",
#                         "required": True,
#                     },
#                     {
#                         "type": "Dropdown",
#                         "label": "Gender",
#                         "name": "gender",
#                         "data-source": [
#                             {"id": "male", "title": "Male"},
#                             {"id": "female", "title": "Female"},
#                             {"id": "others", "title": "Others"},
#                         ],
#                         "required": True,
#                     },
#                     {
#                         "type": "TextInput",
#                         "label": "Address line 1",
#                         "name": "address_line_1",
#                         "required": True,
#                     },
#                     {
#                         "type": "TextInput",
#                         "label": "Address line 2",
#                         "name": "address_line_2",
#                     },
#                     {
#                         "type": "TextInput",
#                         "label": "Zip",
#                         "name": "zip",
#                         "input-type": "number",
#                         "required": True,
#                     },
#                     {
#                         "type": "Footer",
#                         "label": "Register",
#                         "on-click-action": {
#                             "name": "complete",
#                             "payload": {
#                                 "name": "${form.name}",
#                                 "email": "${form.email}",
#                                 "phone": "${form.phone}",
#                                 "gender": "${form.gender}",
#                                 "address_line_1": "${form.address_line_1}",
#                                 "address_line_2": "${form.address_line_2}",
#                                 "zip": "${form.zip}",
#                             },
#                         },
#                     },
#                 ],
#             }
#         ],
#     },
# }

SCREEN_RESPONSES = {
    "id": "DETAILS",
    "title": "Patient details",
    "terminal": True,
    "data": {"name_val": {"type": "string", "__example__": "Your content"}},
    "layout": {
        "type": "SingleColumnLayout",
        "children": [
            {
                "type": "Form",
                "name": "details_form",
                "children": [
                    {
                        "type": "TextInput",
                        "label": "Name",
                        "name": "name",
                        "required": True,
                    },
                    {
                        "type": "TextInput",
                        "label": "Email",
                        "name": "email",
                        "input-type": "email",
                        "required": True,
                    },
                    {
                        "type": "TextInput",
                        "label": "Phone",
                        "name": "phone",
                        "input-type": "phone",
                        "required": True,
                    },
                    {
                        "type": "Dropdown",
                        "label": "Gender",
                        "name": "gender",
                        "data-source": [
                            {"id": "male", "title": "Male"},
                            {"id": "female", "title": "Female"},
                            {"id": "others", "title": "Others"},
                        ],
                        "required": True,
                    },
                    {
                        "type": "CalendarPicker",
                        "label": "Date of Birth",
                        "mode": "single",
                        "helper-text": "Select a date",
                        "name": "dob",
                        "required": True,
                    },
                    {
                        "type": "TextInput",
                        "label": "Address line 1",
                        "name": "address_line_1",
                        "required": True,
                    },
                    {
                        "type": "TextInput",
                        "label": "Address line 2",
                        "name": "address_line_2",
                    },
                    {
                        "type": "TextInput",
                        "label": "Pin code",
                        "name": "pincode",
                        "input-type": "number",
                        "max-chars": 6,
                        "min-chars": 6,
                        "required": True,
                    },
                    {
                        "type": "Footer",
                        "label": "Submit",
                        "on-click-action": {
                            "name": "complete",
                            "payload": {
                                "name": "SKSINGH",
                                "email": "${form.email}",
                                "phone": "${form.phone}",
                                "gender": "${form.gender}",
                                "dob": "${form.dob}",
                                "address_line_1": "${form.address_line_1}",
                                "address_line_2": "${form.address_line_2}",
                                "zip": "${form.pincode}",
                            },
                        },
                    },
                ],
            }
        ],
    },
}
current_date = date.today()
formatted_date = current_date.strftime("%Y-%m-%d")
DETAILS = {
    "screen": "DETAILS",
    "data": {
        "first_name": "akash",
        "last_name": "deep",
        "phone": "91xxxxxxxxxx",
        "current_date": formatted_date,
    },
}


def get_next_screen(decrypted_body):
    screen = decrypted_body.get("screen", None)
    data = decrypted_body.get("data", None)
    version = decrypted_body.get("version", None)
    action = decrypted_body.get("action", None)
    flow_token = decrypted_body.get("flow_token", None)

    # Handle health check request
    if action == "ping":
        return {"data": {"status": "active"}}

    # Handle error notification
    if data and data.get("error"):
        print_and_log(f"Received client error: {data}")
        return {"data": {"acknowledged": True}}

    # Handle initial request when opening the flow and display LOAN screen
    if action == "INIT":
        return DETAILS

    # Action data_exchange only be used when we are having more than one pages in flow, So for now there is no use of data_exchange just having this code for future
    if action == "data_exchange":
        return {
            **SCREEN_RESPONSES["COMPLETE"],
            "data": {},
        }

    print_and_log(f"Unhandled request body: {decrypted_body}")
    raise Exception(
        "Unhandled endpoint request. Make sure you handle the request action & screen logged above."
    )


def encrypt_data(public_key, aes_key, flow_data):
    # Encrypt AES key
    encrypted_aes_key = public_key.encrypt(
        aes_key,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )

    # Encrypt flow data (using AES or other symmetric encryption)
    # For this example, we will assume flow_data is already encrypted with AES.
    encrypted_flow_data = base64.b64encode(flow_data).decode("utf-8")  # Simulated

    return base64.b64encode(encrypted_aes_key).decode("utf-8"), encrypted_flow_data

    # serialization.load_pem_public_key(f.read(), backend=default_backend())


# Example AES key and flow data (you would generate these in your application)
aes_key = b"sixteen_byte_key"  # Example AES key (must be 16, 24, or 32 bytes)
flow_data = (
    b'{"name": "John Doe", "email": "john.doe@example.com"}'  # Example flow data
)

# public_key = load_pem_public_key(public_pem.encode("utf-8"), backend=default_backend())

# if __name__ == "__main__":
#     encrypted_aes_key, encrypted_flow_data = encrypt_data(
#         public_key, aes_key, flow_data
#     )

#     print_and_log("\nEncrypted AES Key:", encrypted_aes_key)
#     print_and_log("\n\nEncrypted Flow Data:", encrypted_flow_data)
