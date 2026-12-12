"""Spelling fixes, copied from CORRECTIONS in the old dashboard. Edit freely."""
import re

# Guest name spellings -> correct spelling
NAMES = {
    "Setup Mgnr": "Setup Manager",
    "Shunya Ji": "Shoonya Ji", "Sunyaji": "Shoonya Ji", "Sunya Ji": "Shoonya Ji",
    "Prathna Ji": "Prathana Ji",
    "Abhishek Mendwa": "Abhishek Menwada",
    "Sumil Bina": "Sunil Bina",
    "Abhishek Vidisha": "Abhishek Vidhisha",
    "Bharti Ji": "Bharti Maa",
}

# Staff and driver names typed in more than one way in the Expenses sheet
PEOPLE = {"RAJU KANGANE": "RAJU KANGNE", "NAVNATH N": "NAVNATH NANNAVRE"}

# Vehicle numbers typed differently -> number in Vehicle Master
VEHICLES = {
    "4784": "MH20PP4784", "3966": "MH20ED3966", "MH21BV0476": "MH21BV0746",
    "2983": "MH21CE2983", "MH21AX4544": "MH21AZ4544",
}

# Volunteers' own vehicles: not in Vehicle Master, and that is not an error
PERSONAL = {
    "MH21BV9234": "Personal 4 Wheeler",
    "MH20EB3483": "Personal 4 Wheeler",
    "MH05DD6304": "Personal 4 Wheeler",
    "MH21BH3391": "Personal 2 Wheeler (expense of 8 days)",
    "MH28BG4312": "Personal 2 Wheeler",
}


def fix_guest_names(text: str) -> str:
    for wrong, right in NAMES.items():
        text = re.sub(rf"(?<![A-Za-z]){re.escape(wrong)}(?![A-Za-z])", right, text, flags=re.I)
    return text


def fix_person(name: str) -> str:
    cleaned = " ".join(name.split())
    return PEOPLE.get(cleaned.upper(), cleaned)
