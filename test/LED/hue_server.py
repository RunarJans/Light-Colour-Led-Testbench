import requests
import urllib3
from flask import Flask, render_template_string, redirect, url_for

print("START HUE WEBSERVER")

urllib3.disable_warnings()

# ---------------------------------
# INSTELLINGEN
# ---------------------------------

BRIDGE_IP = "192.168.137.65"
PC_IP = "10.181.0.156"
PORT = 5000

# Gebruik hier je nieuwe Hue API-sleutel.
# De sleutel blijft op deze pc en wordt niet naar de browser gestuurd.
HUE_KEY = input("Geef je Hue API-sleutel: ").strip()

BASE_URL = f"https://{BRIDGE_IP}/api/{HUE_KEY}"

app = Flask(__name__)

# ---------------------------------
# HUE FUNCTIES
# ---------------------------------

def haal_lampen_op():
    response = requests.get(
        BASE_URL + "/lights",
        verify=False,
        timeout=10
    )
    response.raise_for_status()
    return response.json()


def zet_lamp(lamp_id, gegevens):
    response = requests.put(
        f"{BASE_URL}/lights/{lamp_id}/state",
        json=gegevens,
        verify=False,
        timeout=10
    )
    response.raise_for_status()
    return response.json()


# ---------------------------------
# WEBPAGINA
# ---------------------------------

HTML = """
<!DOCTYPE html>
<html lang="nl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Philips Hue bediening</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background: #20232a;
            color: white;
            margin: 20px;
        }
        h1 { color: #ffcc33; }
        .lamp {
            background: #303640;
            padding: 18px;
            margin: 12px 0;
            border-radius: 12px;
        }
        button {
            padding: 10px 18px;
            margin: 5px;
            border: 0;
            border-radius: 7px;
            cursor: pointer;
            font-size: 15px;
        }
        .aan { background: #ffcc33; }
        .uit { background: #aaaaaa; }
        input[type=range] { width: 220px; }
        .status { color: #cccccc; }
    </style>
</head>
<body>

<h1>Philips Hue bediening</h1>
<p class="status">Bediening via de Hue Bridge</p>

{% for id, lamp in lampen.items() %}
<div class="lamp">
    <h2>{{ lamp.name }}</h2>

    <p>
        Status:
        {% if lamp.state.on %}
            <strong style="color:#ffcc33">AAN</strong>
        {% else %}
            <strong>UIT</strong>
        {% endif %}
    </p>

    <form method="post" action="/lamp/{{ id }}/power/on">
        <button class="aan">Lamp AAN</button>
    </form>

    <form method="post" action="/lamp/{{ id }}/power/off">
        <button class="uit">Lamp UIT</button>
    </form>

    {% if lamp.state.on %}
    <form method="post" action="/lamp/{{ id }}/brightness">
        <p>Helderheid: {{ lamp.state.bri }}</p>
        <input type="range" name="brightness"
               min="1" max="254"
               value="{{ lamp.state.bri }}">
        <button class="aan">Helderheid instellen</button>
    </form>
    {% endif %}
</div>
{% endfor %}

<p><a href="/" style="color:#ffcc33">Pagina vernieuwen</a></p>

</body>
</html>
"""


@app.route("/")
def index():
    try:
        lampen = haal_lampen_op()
        return render_template_string(HTML, lampen=lampen)
    except Exception as e:
        return f"Fout bij ophalen lampen: {str(e)}", 500


@app.route("/lamp/<lamp_id>/power/<state>", methods=["POST"])
def power(lamp_id, state):
    if state not in ("on", "off"):
        return "Ongeldige opdracht", 400

    try:
        zet_lamp(lamp_id, {"on": state == "on"})
    except Exception as e:
        return f"Fout bij bedienen lamp: {str(e)}", 500

    return redirect(url_for("index"))


@app.route("/lamp/<lamp_id>/brightness", methods=["POST"])
def brightness(lamp_id):
    from flask import request

    try:
        waarde = int(request.form["brightness"])
        waarde = max(1, min(254, waarde))

        zet_lamp(lamp_id, {"bri": waarde})
    except Exception as e:
        return f"Fout bij instellen helderheid: {str(e)}", 500

    return redirect(url_for("index"))


# ---------------------------------
# SERVER STARTEN
# ---------------------------------

if __name__ == "__main__":
    print("Verbinden met Hue Bridge...")

    try:
        lampen = haal_lampen_op()
        print("Hue Bridge verbonden!")
        print("Aantal lampen:", len(lampen))

        for lamp_id, lamp in lampen.items():
            print(lamp_id, "-", lamp["name"])

        print("")
        print("Webserver gestart!")
        print("Op deze pc: http://localhost:5000")
        print("Op andere pc: http://" + PC_IP + ":5000")

        app.run(
            host="0.0.0.0",
            port=PORT,
            debug=False
        )

    except Exception as e:
        print("FOUT BIJ VERBINDING:", repr(e))
