from langchain_openai import ChatOpenAI
import sys
import os
project_root = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.insert(0, project_root)
from app.utils.practo_apis import call_doctors_list_api
import json


def extract_doctor_info(response):
    result = []

    for doctor in response.get('body', {}).get('doctors', []):
        if doctor.get('active'):
            for clinic in doctor.get('clinics', []):
                clinic_name = clinic.get('name', '').lower()
                if 'ck birla hospital - delhi' in clinic_name or 'ck birla hospital - gurgaon' in clinic_name:
                    for department in clinic.get('departments', []):
                        dept_name = department.get('name')
                        for slot in department.get('slots', []):
                            for procedure in slot.get('procedures', []):
                                if procedure.get('name', '').lower() == 'consultation':
                                    result.append({
                                        "name": doctor.get("name"),
                                        "department": dept_name,
                                        "fees": procedure.get("fees")
                                    })
    return result

if __name__ == "__main__":
   
    practo_response = call_doctors_list_api(doctor_name=None)
    if practo_response:
        doctor_info = extract_doctor_info(practo_response)
        if doctor_info:
            with open('doctors_info.json', 'w') as f:
                json.dump(doctor_info, f, indent=4)
            print("Doctor information saved to doctors_info.json")
        else:
            print("No relevant doctor information found.")

 