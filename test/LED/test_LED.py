print("START TEST HUE")

import requests
import urllib3
from getpass import getpass

print("Python-modules geladen")

urllib3.disable_warnings()

BRIDGE_IP = "192.168.1.1"

HUE_KEY = getpass("Geef je Hue API-sleutel: ")

print("API-sleutel ontvangen")
print("Verbinden met Hue Bridge...")

url = f"https://{BRIDGE_IP}/api/{HUE_KEY}/lights"

try:
    response = requests.get(
        url,
        verify=False,
        timeout=10
    )

    print("HTTP status:", response.status_code)
    print("Antwoord:", response.text)

except Exception as e:
    print("FOUT:", repr(e))

print("TEST KLAAR")