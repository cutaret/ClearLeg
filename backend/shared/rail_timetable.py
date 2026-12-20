from typing import Dict, List
AIRPORT_INFO: Dict[str, Dict[str, str]] = {
    "VIDP": {"iata": "DEL", "city": "Delhi", "cat3": "true"},
    "VICG": {"iata": "IXC", "city": "Chandigarh", "cat3": "false"},
    "VIAR": {"iata": "ATQ", "city": "Amritsar", "cat3": "true"},
    "VILK": {"iata": "LKO", "city": "Lucknow", "cat3": "true"},
    "VIJP": {"iata": "JAI", "city": "Jaipur", "cat3": "true"},
    "VEBN": {"iata": "VNS", "city": "Varanasi", "cat3": "false"},
    "VEPT": {"iata": "PAT", "city": "Patna", "cat3": "false"},
    "VIKA": {"iata": "KNU", "city": "Kanpur", "cat3": "false"},
    "VEAB": {"iata": "IXD", "city": "Prayagraj", "cat3": "false"},
    "VIAG": {"iata": "AGR", "city": "Agra", "cat3": "false"},
    "VIDN": {"iata": "DED", "city": "Dehradun", "cat3": "false"},
    "VABB": {"iata": "BOM", "city": "Mumbai", "cat3": "true"},
    "VOBL": {"iata": "BLR", "city": "Bengaluru", "cat3": "true"},
    "VOHS": {"iata": "HYD", "city": "Hyderabad", "cat3": "true"},
    "VECC": {"iata": "CCU", "city": "Kolkata", "cat3": "true"},
    "VOMM": {"iata": "MAA", "city": "Chennai", "cat3": "false"},
    "VAPO": {"iata": "PNQ", "city": "Pune", "cat3": "false"},
    "VAAH": {"iata": "AMD", "city": "Ahmedabad", "cat3": "false"},
    "VOGO": {"iata": "GOI", "city": "Goa", "cat3": "false"},
    "VABP": {"iata": "BHO", "city": "Bhopal", "cat3": "false"},
    "VAID": {"iata": "IDR", "city": "Indore", "cat3": "false"},
    "VANP": {"iata": "NAG", "city": "Nagpur", "cat3": "false"},
    "VISR": {"iata": "SXR", "city": "Srinagar", "cat3": "false"},
    "VIJU": {"iata": "IXJ", "city": "Jammu", "cat3": "false"},
    "VEGT": {"iata": "GAU", "city": "Guwahati", "cat3": "false"},
    "VEBD": {"iata": "IXB", "city": "Bagdogra", "cat3": "false"},
    "VEBS": {"iata": "BBI", "city": "Bhubaneswar", "cat3": "false"},
    "VERC": {"iata": "IXR", "city": "Ranchi", "cat3": "false"},
    "VOCI": {"iata": "COK", "city": "Kochi", "cat3": "false"},
}
# Curated winter timetable (IST HH:MM) for North India trunk corridors
TRUNK_TRAINS: List[Dict] = [
    {"number": "12005", "name": "Kalka Shatabdi", "origin": "NDLS", "dest": "UMB", "dep": "17:15", "arr": "19:48", "class": "CC"},
    {"number": "12011", "name": "Kalka Shatabdi (Morning)", "origin": "NDLS", "dest": "UMB", "dep": "07:40", "arr": "10:15", "class": "CC"},
    {"number": "22447", "name": "Amb Andaura Vande Bharat", "origin": "NDLS", "dest": "UMB", "dep": "05:50", "arr": "08:00", "class": "CC"},
    {"number": "12057", "name": "Una Jan Shatabdi", "origin": "NDLS", "dest": "UMB", "dep": "14:35", "arr": "17:48", "class": "CC"},
    {"number": "12045", "name": "Chandigarh Shatabdi", "origin": "NDLS", "dest": "CDG", "dep": "19:15", "arr": "22:35", "class": "CC"},
    {"number": "20977", "name": "Ajmer-Chandigarh Vande Bharat", "origin": "DEC", "dest": "CDG", "dep": "11:15", "arr": "14:45", "class": "CC"},
    {"number": "12004", "name": "Lucknow Swarna Shatabdi", "origin": "NDLS", "dest": "LKO", "dep": "06:10", "arr": "12:55", "class": "CC"},
    {"number": "82502", "name": "Tejas Express", "origin": "NDLS", "dest": "LKO", "dep": "15:40", "arr": "22:05", "class": "CC"},
    {"number": "12015", "name": "Ajmer Shatabdi", "origin": "NDLS", "dest": "JP", "dep": "06:10", "arr": "10:40", "class": "CC"},
    {"number": "20978", "name": "Delhi-Ajmer Vande Bharat", "origin": "DEC", "dest": "JP", "dep": "18:40", "arr": "22:25", "class": "CC"},
    {"number": "22436", "name": "Varanasi Vande Bharat", "origin": "NDLS", "dest": "BSB", "dep": "06:00", "arr": "14:00", "class": "CC"},
    {"number": "22416", "name": "Varanasi Vande Bharat (Afternoon)", "origin": "NDLS", "dest": "BSB", "dep": "15:00", "arr": "23:05", "class": "CC"},
    {"number": "12310", "name": "Tejas Rajdhani Express", "origin": "NDLS", "dest": "PNBE", "dep": "17:10", "arr": "04:40", "class": "3A"},
    {"number": "12030", "name": "Swarna Shatabdi", "origin": "NDLS", "dest": "ASR", "dep": "07:20", "arr": "13:30", "class": "CC"},
    {"number": "12013", "name": "Amritsar Shatabdi", "origin": "NDLS", "dest": "ASR", "dep": "16:30", "arr": "22:35", "class": "CC"},
    {"number": "22457", "name": "Dehradun Vande Bharat", "origin": "NDLS", "dest": "DDN", "dep": "17:50", "arr": "22:35", "class": "CC"},
    {"number": "12017", "name": "Dehradun Shatabdi", "origin": "NDLS", "dest": "DDN", "dep": "06:45", "arr": "12:55", "class": "CC"},
    {"number": "20172", "name": "Rani Kamalapati Vande Bharat", "origin": "NDLS", "dest": "BPL", "dep": "14:40", "arr": "22:10", "class": "CC"},
    {"number": "22549", "name": "Gorakhpur-Prayagraj Vande Bharat", "origin": "LKO", "dest": "PRYJ", "dep": "10:15", "arr": "13:35", "class": "CC"},
    {"number": "14204", "name": "Lucknow-Varanasi Intercity", "origin": "LKO", "dest": "BSB", "dep": "13:10", "arr": "19:35", "class": "CC"},
]
def _hhmm_to_min(hhmm: str) -> int:
    h, m = hhmm.strip().split(":")
    return int(h) * 60 + int(m)
def find_backup_trains(origin: str, dest: str, after_hhmm: str, limit: int = 3) -> List[Dict]:
    orig = origin.strip().upper()
    dst = dest.strip().upper()
    cutoff = _hhmm_to_min(after_hhmm)
    delhi_stations = {"NDLS", "DEC", "DLI", "NZM"}
    matches = []
    for t in TRUNK_TRAINS:
        same_origin = (t["origin"] == orig) or (orig in delhi_stations and t["origin"] in delhi_stations)
        if same_origin and t["dest"] == dst and _hhmm_to_min(t["dep"]) > cutoff:
            matches.append(t)
    matches.sort(key=lambda t: _hhmm_to_min(t["dep"]))
    return matches[:limit]