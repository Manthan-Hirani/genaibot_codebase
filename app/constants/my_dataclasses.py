from dataclasses import dataclass


@dataclass
class Patient:
    """Mandatory attributes of a patient registered with a hospital"""

    phone: str
    name: str
    dob: str = None
    # email: str = None
    gender: str = None
    address: str = None
    hospital: str = None  # name of the hospital patient is registered at
    mrno: str = None
    language: str = None


@dataclass
class ChatCompletionRequest:
    system_prompt: str = None
    user_prompt: str = None
    messages: list = None
    model: str = "gpt-4.1-2025-04-14"
    response_format_type: str = "text"  # the other option is "json_object"
    available_tools: list = None
    retries: int = 0
