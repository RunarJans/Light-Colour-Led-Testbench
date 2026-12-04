import requests
import urllib3
import json

urllib3.disable_warnings()

bridge_ip = "192.168.3.149"

url = f"https://{bridge_ip}/api"

gegevens = {
    "devicetype": "windows_hue_dashboard#pc"
}

response = requests.post(
    url,
    json=gegevens,
    verify=False,
    timeout=10
)

print("HTTP status:", response.status_code)
print("Antwoord Hue Bridge:")
print(json.dumps(response.json(), indent=4))
