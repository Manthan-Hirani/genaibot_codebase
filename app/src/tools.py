appointment_tools = [
    {
        "type": "function",
        "function": {
            "name": "get_doctor_slots",
            "description": "Given a specific doctor and hospital, Call this function when the patient provides a preferred time range (e.g., 'next week', 'next month', 'next weekend') or a specific date/day/time (e.g., 'next Monday', 'tomorrow', '28 Jan', '28-09-2025'). This function SHOULD NOT be used if the bot has already shown summary of available time slots for a particular day to the patient and the patient has selected a single exact time from an interactive list.",
            # This function SHOULD NOT be used if the bot has already shown some available time slots to the patient and the patient chooses one of them.
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital that the patient wants to see the doctor at.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor that the patient wants to consult.",
                    },
                    "start_date": {
                        "type": "string",
                        "format": "date",
                        "description": "The start date of appointment according to user's preference. Format should be YYYY-MM-DD",
                    },
                    "num_days": {
                        "type": "number",
                        "description": "The number of days for which available slots need to be fetched. If the user specifies a particular date, then its value should be 1.",
                    },
                    "preferred_time": {
                        "type": "string",
                        "description": "The preferred time of appointment in 24-hour format between 08:00 and 21:00. It could be a specific time like '09:00', '15:30', etc. If the user specifies a time period like 'after 11 am' , convert it to a range '11:00 - 18:00', convert 'morning' to '08:00 - 12:00', 'afternoon' to '12:00 - 16:00', 'evening' to '16:00 - 21:00'. If the user hasn't specified a time in the conversation history, ask for their preference. If they don't have a preference, convert it to '08:00 - 21:00'.",
                    },
                    "from_a_list": {
                        "type": "boolean",
                        "description": "True if the 'preferred_time' was chosen by the user from a list shown by the bot, False if no list was shown or the preferred_time was not one of the slots shown in the list.",
                        # "description": "True if the user's selected time was prefaced by the string `I choose : ",
                    },
                    "purpose": {
                        "type": "string",
                        "description": "The purpose of the conversational flow for which this function is being called. This should be inferred from the conversation history. DO NOT ASK THE USER for this. Should be one of 'reschedule', 'book_appointment', or 'others'.",
                    },
                },
                "required": [
                    "doctor_name",
                    "start_date",
                    "preferred_time",
                    "num_days",
                    "from_a_list",
                    "purpose",
                    "hospital_name",
                ],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_other_doctor_at_preferred_time",
            "description": "Checks other doctors (from the same speciality and hospital) to find available appointment slots specifically at the user's preferred date and time. This function must only be called when the user explicitly asks for another doctor at the SAME preferred time after the originally selected doctor has no slots available.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "The hospital where the appointment is being requested."
                    },
                    "speciality": {
                        "type": "string",
                        "description": "The name of the speciality the user wants consultation for."
                    },
                    "preferred_date": {
                        "type": "string",
                        "format": "date",
                        "description": "The preferred date of the user in YYYY-MM-DD format."
                    },
                    "preferred_time": {
                        "type": "string",
                        "description": "The preferred time provided by the user in 24-hour format or time-range format."
                    },
                    "skip_doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor to skip (the doctor who had no slots at the preferred time)."
                    },
                    "language": {
                        "type": "string",
                        "description": "User's language preference."
                    }
                },
                "required": [
                    "hospital_name",
                    "speciality",
                    "preferred_date",
                    "preferred_time",
                    "skip_doctor_name",
                    "language"
                ],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_earliest_available_slots",
            "description": "Given a specific doctor and a hospital, the patient wants the earliest possible appointment or does not specify any particular date/time but need appointment on urgent basis(e.g: 'as soon as possible', 'earliest', 'jitni jaldi ho sake', 'need appointment urgently' or any such similar phrase), then we call this function to provide earliest available slots to the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital or clinic that the patient wants to go to, or the hospital or clinic that the doctor is available at. Should be 'gurgaon', 'delhi'. Note that 'West Delhi' or 'Punjabi Bagh' should also be mapped to 'delhi'. Infer it from the converstation history, if the user hasn't mentioned it explicitly.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor that the patient wants to consult.",
                    },
                    "purpose": {
                        "type": "string",
                        "description": "The purpose of the conversational flow for which this function is being called. This should be inferred from the conversation history. DO NOT ASK THE USER for this. Should be one of 'get_earliest_slot', 'timings', or 'others'.",
                    },
                },
                "required": ["hospital_name", "doctor_name", "purpose"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": "Once a patient rechecks and confirms all the appointment details shared by the bot in a summary message (patient's full name, doctor's name,  hospital, date, time and fees), book their appointment.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient for whom appointment is being booked.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor that the patient wants to consult.",
                    },
                    "date": {
                        "type": "string",
                        "format": "date",
                        "description": "The date of appointment confirmed by the patient. Format should be YYYY-MM-DD ",
                    },
                    "time": {
                        "type": "string",
                        "format": "time",
                        "description": "The time slot selected by the patient for the appointment.",
                    },
                    "amount": {
                        "type": "number",
                        "description": "The appointment booking fees that the user needs to pay.",
                    },
                    "first_timer": {
                        "type": "number",
                        "description": "1 if the appointment is for a new patient, 0 otherwise.",
                    },
                },
                "required": ["doctor_name", "date", "time", "hospital_name", "amount"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reschedule_appointment",
            "description": "Once a patient rechecks and confirms all the appointment details shared by the bot in a summary message (patient's full name, doctor's name,  hospital, date, time and fees) for rescheduling, reschedule their appointment.",
            "parameters": {
                "type": "object",
                "properties": {
                    "original_appointment_id": {
                        "type": "string",
                        "description": "The id of the appointment originally booked",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient for whom appointment is being booked.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital that the patient wants to see the doctor at.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor that the patient wants to consult.",
                    },
                    "new_date": {
                        "type": "string",
                        "format": "date",
                        "description": "The date to which the user wants to reschedule the appointment to.",
                    },
                    "new_time": {
                        "type": "string",
                        "format": "time",
                        "description": "The time slot to which the user wants to reschedule the appointment to.",
                    },
                    "new_amount": {
                        "type": "number",
                        "description": "The appointment booking fees that the user needs to pay for the rescheduled appointment.",
                    },
                },
                "required": [
                    "original_appointment_id",
                    "patient_name",
                    "doctor_name",
                    "new_date",
                    "new_time",
                    "hospital_name",
                    "new_amount",
                ],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_appointment",
            "description": "Once a patient rechecks and confirms all the appointment details shared by the bot in a summary message (patient's full name, doctor's name,  hospital, date, time and fees) for cancellation, cancel their appointment.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {
                        "type": "string",
                        "description": "The id of the appointment originally booked",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient for whom appointment is being booked.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital that the patient wants to see the doctor at.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor that the patient wants to consult.",
                    },
                },
                "required": [
                    "appointment_id",
                    "patient_name",
                    "doctor_name",
                    "hospital_name",
                ],
                "additionalProperties": False,
            },
        },
    },
]

payment_tools = [
    {
        "type": "function",
        "function": {
            "name": "send_to_payment_gateway",
            "description": "The patient is already registered and has confirmed that they want to pay for the appointment now.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient for whom payment has to be made.",
                    },
                    "mrno": {
                        "type": "string",
                        "description": "The unique MR number or registration number of the patient at the hospital.",
                    },
                    "amount": {
                        "type": "number",
                        "description": "The appointment booking fees that the user needs to pay.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "The location of the hospital that the appointment was/is being booked at. Should be one of 'gurgaon', 'delhi'",
                    },
                },
                "required": [
                    "amount",
                    "mrno",
                ],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_new_user_to_payment_gateway",
            "description": "The patient is not registered yet and has confirmed that they want to pay for the appointment now.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_name": {
                        "type": "string",
                        "description": "The full name of the patient for whom payment has to be made.",
                    },
                    "dob": {
                        "type": "string",
                        "description": "The patient's date of birth. Format it to DD/MM/YYYY format",
                    },
                    # "email": {
                    #     "type": "string",
                    #     "description": "Patient's email address",
                    # },
                    "gender": {
                        "type": "string",
                        "description": "Patient's gender. One of the two options: Male or Female",
                    },
                    "address": {
                        "type": "string",
                        "description": "Patient's address with the 6-digit pincode",
                    },
                    "amount": {
                        "type": "number",
                        "description": "The appointment booking fees that the user needs to pay.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "The location of the hospital that the appointment was/is being booked at. Should be one of 'gurgaon', 'delhi'.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "Name of the doctor for whom the appointment was booked. "
                    },
                },
                "required": [
                    "patient_name",
                    "amount",
                    # "email",
                    "gender",
                    "address",
                    "doctor_name",
                ],
                "additionalProperties": False,
            },
        },
    },
]

service_tools = [
    {
        "type": "function",
        "function": {
            "name": "get_document",
            "description": "Fetch the latest lab report or invoice/bill/receipt of a patient, once the user has confirmed the name of the patient.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mrno": {
                        "type": "string",
                        "description": "Return only the 15-character MR number. Do not include any label or other text.",
                    },
                    "filetype": {
                        "type": "string",
                        "description": "The kind of document the user wants to fetch. Should be either 'report' or 'invoice'.",
                    },
                    "attempt_number": {
                        "type": "number",
                        "description": "The number of the attempt to send an OTP and fetch a document. Should be 1 for the first attempt, 2 for the second, and so on.",
                    },
                },
                "required": ["mrno", "filetype"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_otp",
            "description": "Check if the code entered by the user matches the originally-generated OTP.",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_code": {
                        "type": "string",
                        "description": "The code entered by the user when asked to enter the OTP received on their phone.",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient whose report needs to be fetched.",
                    },
                },
                "required": ["user_code", "patient_name"],
                "additionalProperties": False,
            },
        },
    },
]

misc_tools = [
    {
        "type": "function",
        "function": {
            "name": "get_doctor_fees",
            "description": "Fetch the consultation fees for a specific doctor.",
            "parameters": {
                "type": "object",
                "properties": {
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor whose fees need to be fetched.",
                    },
                    "language": {
                        "type": "string",
                        "description": "The language in which the user wants to see the response.",
                    },
                },
                "required": ["doctor_name", "language"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_patient_registration",
            "description": "Fetch all the patients that are registered against the given phone number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital that the patient wants an appointment at, or where they got a test done. Should be 'gurgaon', 'delhi'. Note that 'West Delhi' or 'Punjabi Bagh' should also be mapped to 'delhi'.",
                    },
                    "purpose": {
                        "type": "string",
                        "description": "The purpose of the conversational flow in which the patient registration is being checked for. Should be one of 'new_appointment_booking', 'lab_report', 'invoice', or 'others'. DO NOT ASK THE USER for this.",
                    },
                },
                "required": ["purpose"],
                "additionalProperties": False,
            },
        },
    },

    {
        "type": "function",
        "function": {
            "name": "fetch_all_mrno_with_hospital_names",
            "description": "Fetch all the patients that are registered against the given phone number, along with the hospitals they are registered at.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_number": {
                        "type": "string",
                        "description": "The phone number of the patient whose registration is being checked. This should be the same as the phone number used to book the appointment or get a test done.",
                    },
                    "language": {
                        "type": "string",
                        "description": "The language in which the user wants to see the response. Should be 'Hindi', 'English', or 'other'.",
                    },
                },
                "required": ["patient_number",],
                "additionalProperties": False,
            },
        },
    }


    ,
    {
        "type": "function",
        "function": {
            "name": "rag_query",
            "description": "Try to get a RAG response to the user's query.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The standalone query of the user based on the conversation.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "Name of the doctor if the query is about a doctor, otherwise empty string.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "Location of the hospital if the user specified it in the query (should be 'Delhi', 'Gurgaon', or 'other'. Punjabi bagh should be mapped to 'Delhi'.), otherwise empty string.",
                    },
                    "speciality_name": {
                        "type": "string",
                        "description": "Name of the speciality if the if the user specified it in the query, otherwise empty string.",
                    },
                },
                "required": [
                    "query",
                    "doctor_name",
                    "hospital_name",
                    "speciality_name",
                ],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "change_language",
            "description": "The user requests the bot to change to a different language (between Hindi and English)",
            "parameters": {
                "type": "object",
                "properties": {
                    "requested_language": {
                        "type": "string",
                        "description": "Language requested by patient. Should be 'Hindi', 'English', or 'other",
                    },
                },
                "required": ["requested_language"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_doctors_by_specialities",
            "description": "When the patient doesn't have a specific doctor in mind, but has specified symptoms or the hospital speciality, fetch the list of all doctors for one or more specialities at the specified hospital.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "The name of the hospital that the patient wants to go to. It could be 'Delhi', 'Gurgaon'. ",
                    },
                    "specialities": {
                        "type": "string",
                        "description": "Comma-separated list of the specialities whose doctor the patient wants to consult, eg. dermatology, cardiology, gynaecology, etc. General Medicine or General Physician should be mapped to 'Internal Medicine'.",
                    },
                },
                "required": ["specialities"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_doctor_locations",
            "description": "Given a specific doctor, check which hospitals the doctor visits.",
            "parameters": {
                "type": "object",
                "properties": {
                    "doctor_name": {
                        "type": "string",
                        "description": "The name of the doctor",
                    },
                    "from_a_list": {
                        "type": "boolean",
                        "description": "True if the doctor was selected from an interactive list, False otherwise.",
                    },
                },
                "required": ["doctor_name"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_appointments_for_this_number",
            "description": "Fetch the list of all future appointments booked againt the user's number. Values of 'purpose' 'patient_name' and 'mrno' should be inferred from the conversation history. DO NOT ASK THE USER for these.",
            "parameters": {
                "type": "object",
                "properties": {
                    "purpose": {
                        "type": "string",
                        "description": "The purpose of the conversational flow for which the appointments are being fetched. This should be inferred from the conversation history. DO NOT ASK THE USER for this. Should be one of 'reschedule_appointment', 'pay_for_appointment', or 'others'.",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient. DO NOT ASK THE USER for this.",
                    },
                    "mrno": {
                        "type": "string",
                        "description": "The unique MR number or registration number of the patient. DO NOT ASK THE USER for this.",
                    },
                },
                "required": ["purpose"],
                "additionalProperties": False,
            },
        },
    },

    {
        "type": "function",
        "function": {
            "name": "show_appointments_for_this_number",
            "description": "Fetch and show the list of all future appointments booked againt the user's number. Values of 'purpose' 'patient_name' and 'mrno' should be inferred from the conversation history. DO NOT ASK THE USER for these.",
            "parameters": {
                "type": "object",
                "properties": {
                    "purpose": {
                        "type": "string",
                        "description": "The purpose of the conversational flow for which the appointments are being fetched. This should be inferred from the conversation history. DO NOT ASK THE USER for this. Should be one of 'reschedule_appointment', 'pay_for_appointment', 'cancel_appointment' or 'others'.",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The name of the patient. DO NOT ASK THE USER for this.",
                    },
                    "mrno": {
                        "type": "string",
                        "description": "The unique MR number or registration number of the patient. DO NOT ASK THE USER for this.",
                    },
                },
                "required": ["purpose"],
                "additionalProperties": False,
            },
        },
    },

    {
        "type": "function",
        "function": {
            "name": "has_future_appointments_for_number",
            "description": "Check if there are any future appointments for this phone number. Returns true if there is at least one future appointment, false otherwise.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_number": {
                    "type": "string",
                    "description": "The phone number of the patient (should be inferred from the conversation or session, DO NOT ASK THE USER).",
                    },
                },
                "required": ["patient_number"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_patient_registration_for_payment",
            "description": "Verify if a patient is registered against the given phone number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "Name of the hospital that the appointment was booked at. Should be 'gurgaon', 'delhi'. Note that 'West Delhi' or 'Punjabi Bagh' should also be mapped to 'delhi'.",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The full name of the patient for whom payment has to be made.",
                    },
                    "amount": {
                        "type": "number",
                        "description": "The appointment booking fees that the user needs to pay.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The doctor's name extracted from the user's selected appointment. MUST NOT be asked from the user."
                    },
                },
                "required": ["hospital_name", "patient_name", "amount"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_registration_status",
            "description": "Use this tool to verify if a patient is registered at a specific hospital. This is the primary tool for the 'check_registration_details' intent. Call this when the user asks about the registration status of any patient.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hospital_name": {
                        "type": "string",
                        "description": "The hospital where the appointment was booked or where the patient is trying to verify registration. Should be one of: 'gurgaon', 'delhi'. Variants like 'West Delhi' or 'Punjabi Bagh' must also be mapped to 'delhi'. Infer this from the conversation. If missing, ask the user."
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "The full name of the patient whose registration status is being checked. Infer this from the conversation. If missing, ask the user."
                    },
                    "patient_number": {
                        "type": "string",
                        "description": "The phone number of the patient whose registration is being checked. This should be the same as the phone number used to book the appointment or get a test done."
                    },
                    "language": {
                        "type": "string",
                        "description": "Language preference for the response. Should be 'English' or 'Hindi'. Default is English."
                    }
                },
                "required": ["hospital_name", "patient_name", "patient_number"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "proceed_payment_for_new_user",
            "description": "After the registration form is filled for a new patient, call this to generate the payment link.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_name": {
                        "type": "string",
                        "description": "The full name of the patient for whom payment has to be made.",
                    },
                    "dob": {
                        "type": "string",
                        "description": "The patient's date of birth. Format it to DD/MM/YYYY format",
                    },
                    # "email": {
                    #     "type": "string",
                    #     "description": "Patient's email address",
                    # },
                    "gender": {
                        "type": "string",
                        "description": "Patient's gender. One of the two options: Male or Female",
                    },
                    "address": {
                        "type": "string",
                        "description": "Patient's address with the 6-digit pincode",
                    },
                    "amount": {
                        "type": "number",
                        "description": "The appointment booking fees that the user needs to pay.",
                    },
                    "hospital_name": {
                        "type": "string",
                        "description": "The location of the hospital that the appointment was/is being booked at. Should be one of 'gurgaon', 'delhi'.",
                    },
                    "doctor_name": {
                        "type": "string",
                        "description": "The doctor's name extracted from the user's selected appointment. MUST NOT be asked from the user."
                    },
                },
                "required": [
                    "patient_name",
                    "amount",
                    # "email",
                    "gender",
                    "address",
                ],
                "additionalProperties": False,
            },
        },
    },
]

all_tools = appointment_tools + service_tools + misc_tools

INTENT_TOOLS_MAP = {
    "appointment_booking": appointment_tools + payment_tools + misc_tools,
    "appointment_cancel": appointment_tools + misc_tools,
    "appointment_reschedule": appointment_tools + payment_tools + misc_tools,
    "pay_for_new_appt": payment_tools + misc_tools,
    "pay_for_rescheduled_appt": payment_tools + misc_tools,
    "pay_for_appt": payment_tools + misc_tools,
    "service_request": service_tools + misc_tools,
    # "inpatient_procedure": generic_query_prompt,
    "generic": misc_tools,
    # "junk": junk_query_prompt,
    "unclear": misc_tools,
    "accept_agent": misc_tools,
    "show_appointments": misc_tools,
    "check_registration_details": misc_tools,
}

