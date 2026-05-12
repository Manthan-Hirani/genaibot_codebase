import sys
import os
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.utils.whatsapp_utils import (
    process_karix_message,
)
from app.utils.zaakpay_paymnet_utils import handle_zaakpaypay
import logging
from flask import Blueprint, request, jsonify
from app.utils.flows import handle_flows


webhook_blueprint = Blueprint("webhook", __name__)

# The flow starts from here after reaching the API
def handle_karix_message():
    body = request.get_json()
    print(f"Request body : {body}")
    
    # Check if it's a WhatsApp status update
    if isinstance(body, dict):
        # print("\nINSTANCE IS :", body)
        if "encrypted_flow_data" in body:
            print("\nRUNNING FLOW MESSAGE :", body)
            flow_res = handle_flows(body)
            return flow_res
        else:
            try:
                if body.get("eventContent", {}):
                    # print("\nBODY IS : ", body)
                    process_karix_message(body)
                    return jsonify({"status": "ok"}), 200
                else:
                    # if the request is not a WhatsApp API event, return an error
                    return (
                        jsonify(
                            {"status": "error", "message": "Not a WhatsApp API event"}
                        ),
                        404,
                    )
            except json.JSONDecodeError:
                logging.error("Failed to decode JSON")
                return (
                    jsonify({"status": "error", "message": "Invalid JSON provided"}),
                    400,
                )


@webhook_blueprint.route("/health", methods=["POST", "GET"])
def healthCheck():
    return "200: OK"



@webhook_blueprint.route("/karix_webhook", methods=["POST", "GET"])
def karix_post_webhook():
    print('views: -> reached here at /karix_webhook: using {} request'.format(request.method))

    if request.method == "GET":
        # Handle GET request
        message = request.args.get('message')
        if message:
            return f"Received message: {message} \n", 200
        else:
            return "No message provided", 400

    elif request.method == "POST":
        # Handle POST request
        return handle_karix_message()



# https://fitting-fleet-tuna.ngrok-free.app/zaakpay_webhook
@webhook_blueprint.route("/zaakpay_webhook", methods=["POST","GET"])
def zaakpay_webhook():
    print('views: -> reached here at /zaakpay_webhook')
    return handle_zaakpaypay()
