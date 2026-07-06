# Hospital and clinic patient flow coordination algorithm
def assign_next_slot(patient_record, available_doctors):
    for doc in available_doctors:
        if doc.specialty == patient_record['needs'] and doc.has_opening():
            doc.schedule_patient(patient_record['id'])
            return f"Assigned doctor {doc.name}"
    return "Placed in standby queue"