# Light-Colour-Led-Testbench

Project Embedded (PXL en Brightest).

## Inhoud

1. [Over het project](#1-over-het-project)
2. [Schema en aansluitingen](#2-schema-en-aansluitingen)
3. [Sensorkeuze](#3-sensorkeuze)
4. [Code en documentatie](#4-code-en-documentatie)
5. [Bewijs van uitgevoerd werk](#5-bewijs-van-uitgevoerd-werk)
6. [Bijdrage per groepslid](#6-bijdrage-per-groepslid)
7. [Stand van zaken en volgende stappen](#7-stand-van-zaken-en-volgende-stappen)
8. [Mapstructuur](#8-mapstructuur)

---

## 1. Over het project

Een ESP32-testbank (MicroPython) die een Philips Hue-lamp test op kleur en lichtsterkte, en een Hue-bewegingssensor met een servo. De resultaten gaan via MQTT naar het Brightsense-systeem (BrightLinq).

| Onderdeel | Wat gebeurt er |
|---|---|
| Lamp-test | De lamp loopt door kleuren en wit-tinten in een donkere doos. De TCS3472 en AS7341 meten de kleur, de VEML7700 de lux. |
| Bewegingstest | Een servo (HXT900) beweegt 10 keer een warm plaatje voor de Hue-sensor. De Hue Bridge meldt of de sensor reageerde. Score: X/10. |
| Test-RGB-led | Een RGB-led met gekende kleuren om de kleursensor te controleren en te kalibreren zonder Hue-lamp. |
| Rol binnen emBright | De ESP32 draait de Brightsense-client en meldt zich via MQTT aan bij de BrightLinq-server. |

**Gebruikte onderdelen**

| Onderdeel | Functie | Bus / pin |
|---|---|---|
| ESP32 (MicroPython) | Sturing, wifi, USB-serieel naar dashboard | |
| TCS3472 (TCS34725-bordje) | Kleur: R, G, B en clear, met IR-filter en witte LED | I2C 0x29 |
| AS7341 (Adafruit) | Spectrum: 8 banden van 415 tot 680 nm, plus clear, NIR en flicker | I2C 0x39 |
| VEML7700 | Lichtsterkte in lux | I2C 0x10 |
| Servo Hextronik HXT900 (9 g) | Beweegt het warme plaatje voor de bewegingstest | PWM 50 Hz |
| RGB-ledmodule (V-R-B-G) | Alleen om te testen: gekende kleuren voor de kleursensor | PWM 1 kHz |

## 2. Schema en aansluitingen

### Blokschema

```mermaid
flowchart LR
    SRV["BrightLinq-server<br/>REST API en MQTT"]
    BR["Hue Bridge"]
    LAMP["Hue-lamp"]
    PIR["Hue-bewegingssensor"]
    ESP["ESP32<br/>MicroPython"]
    TCS["TCS3472<br/>kleur"]
    AS["AS7341<br/>spectrum"]
    VE["VEML7700<br/>lux"]
    SRVO["Servo HXT900"]
    RGB["RGB-led<br/>(test)"]
    PC["Dashboard<br/>(pc, USB)"]

    SRV <-->|MQTT| ESP
    ESP <-->|HTTP over wifi| BR
    BR <-->|Zigbee| LAMP
    BR <-->|Zigbee| PIR
    ESP <-->|I2C| TCS
    ESP <-->|I2C| AS
    ESP <-->|I2C| VE
    ESP -->|PWM| SRVO
    ESP -->|PWM| RGB
    PC <-->|USB-serieel| ESP
    LAMP -.->|licht| TCS
    LAMP -.->|licht| AS
    LAMP -.->|licht| VE
```

### Aansluitschema

Alle sensoren hangen **parallel op dezelfde I2C-bus** (SDA, SCL, 3V3 en GND doorlussen). Elke sensor heeft een eigen adres.

```mermaid
flowchart LR
    subgraph ESP32
        V33["3V3"]
        V5["5V / VIN"]
        GND["GND"]
        G21["GPIO 21 (SDA)"]
        G22["GPIO 22 (SCL)"]
        G4["GPIO 4"]
        G13["GPIO 13"]
        G25["GPIO 25"]
        G26["GPIO 26"]
        G27["GPIO 27"]
    end
    subgraph I2C["I2C-sensoren (VIN, GND, SDA, SCL)"]
        TCS["TCS3472 0x29"]
        AS["AS7341 0x39"]
        VE["VEML7700 0x10"]
    end
    subgraph Servo["Servo HXT900"]
        SB["bruin"]
        SR["rood"]
        SY["geel/oranje"]
    end
    subgraph LED["RGB-led V-R-B-G"]
        LV["V"]
        LR["R"]
        LG["G"]
        LB["B"]
    end

    V33 --- I2C
    GND --- I2C
    G21 --- I2C
    G22 --- I2C
    G4 ---|LED-pin| TCS
    V5 --- SR
    GND --- SB
    G13 --- SY
    V33 --- LV
    G25 --- LR
    G26 --- LG
    G27 --- LB
```

| Onderdeel | Pin onderdeel | ESP32 | Opmerking |
|---|---|---|---|
| TCS3472, AS7341, VEML7700 | VIN | 3V3 | Parallel |
| | GND | GND | |
| | SDA | GPIO 21 | De code herkent ook omgewisselde SDA/SCL |
| | SCL | GPIO 22 | |
| TCS3472 | LED | GPIO 4 | Witte LED op het bordje aan/uit |
| Servo HXT900 | bruin | GND | |
| | rood | 5V / VIN | Niet aan 3V3 |
| | geel/oranje | GPIO 13 | Signaal, 50 Hz |
| RGB-ledmodule | V | 3V3 | Gemeenschappelijke anode |
| | R | GPIO 25 | |
| | G | GPIO 26 | Let op de volgorde op de module: V-R-**B**-**G** |
| | B | GPIO 27 | |

Aandachtspunten:
- Zet een elco (470–1000 µF) **tussen 5V en GND** bij de servo, nooit op de signaaldraad. Herstart de ESP32 toch nog, voed de servo dan apart op 5V met een gemeenschappelijke GND.
- Sluit geen VEML6040 aan samen met de VEML7700: beide hebben adres 0x10.
- Een RGB-module zonder weerstanden krijgt 150–220 Ω voor R en 47–100 Ω voor G en B.

## 3. Sensorkeuze

We meten drie dingen: **de kleur van de lamp**, **het volledige spectrum** en **de lichtsterkte**. Elke sensor doet daarvan één taak goed.

| Sensor | Waarom gekozen |
|---|---|
| **TCS3472** (kleur) | Kanalen R, G, B en clear, met een **IR-filter**. Zo telt het onzichtbare infrarood van lampen niet mee in de kleur. **Gain van 1 tot 60×** en integratietijd van 2,4 tot 614 ms: werkt zowel met een felle lamp als met een gedimde. Met het clear-kanaal schat hij ook lux en kleurtemperatuur. Een **witte LED op het bordje** laat meten met teruggekaatst licht. Het Brightsense-framework heeft al een driver (`lib/tcs3472.py`). |
| **AS7341** (spectrum) | **8 smalle banden (415–680 nm)** plus clear en NIR. Twee lampen met dezelfde RGB-waarde kunnen een ander spectrum hebben; de AS7341 ziet dat verschil. Hij **detecteert flicker** (100/120 Hz), wat nuttig is om lampen te keuren. Hij is ook de reserve als de TCS3472 ontbreekt. CIE x,y en kleurtemperatuur uit de AS7341 zijn nog niet gekalibreerd: goed om lampen te vergelijken, niet als absolute waarde. |
| **VEML7700** (lux) | Gevoeligheid zoals het menselijk oog. Met 4 gains en 6 integratietijden meet hij van ±0,01 tot ±120 000 lux; onze code kiest het bereik zelf. **Nagemeten met een geijkte luxmeter: de waarden kloppen.** |

**Geteste of bekeken alternatieven die we niet gebruiken**

| Sensor | Waarom niet |
|---|---|
| **VEML6040** (RGBW) | Getest ([code](code/sensoren/veml6040/README.md)). **Geen gain**: alleen de integratietijd (40–1280 ms) is in te stellen. Onder een felle lamp verzadigt hij snel, bij weinig licht moet je lang meten. Hij heeft **hetzelfde I2C-adres (0x10) als de VEML7700**, dus beide kunnen niet samen op de bus. Er zit geen LED op het bordje. |
| **ISL29125** (RGB) | Getest ([testscript](test/Sensor/ISL29125.py)). Alleen R, G en B, **zonder clear-kanaal**. Hij heeft maar **twee meetbereiken** (375 en 10 000 lux), dus minder speling dan de gain van de TCS3472. Er zit geen LED op het bordje en het Brightsense-framework heeft geen driver voor hem. |
| **BH1750** (lux) | Werkt en zit als reserve in de testbank (een driver en een Brightsense-module bestaan). Hij meet in stappen van 0,5–1 lux tot ±65 000 lux. Bij weinig licht is hij minder fijn dan de VEML7700, en bij fel licht kan hij minder hoog. |

De RGB-led en de servo HXT900 zijn geen sensoren. De RGB-led geeft gekende kleuren om de kleursensor te testen. De HXT900 is een kleine 9 g-servo die op 5 V werkt en met standaard 50 Hz-PWM rechtstreeks door de ESP32 gestuurd wordt.

## 4. Code en documentatie

De code en de uitleg met codevoorbeelden staan in de README van elke map:

| Map | Inhoud |
|---|---|
| [code/testbank](code/testbank/README.md) | **Alles samen**: TCS3472, AS7341, VEML7700 (en BH1750), RGB-led, servo, Hue-lamptest en dashboard. Ook uitleg hoe de drivers in het Brightsense-framework passen. |
| [code/sensoren/tcs3472](code/sensoren/tcs3472/README.md) | Losse kleurmeter met test-RGB-led, kalibratie in 5 punten en servobediening |
| [code/sensoren/veml7700](code/sensoren/veml7700/README.md) | Losse luxmeter met automatisch meetbereik |
| [code/sensoren/veml6040](code/sensoren/veml6040/README.md) | Geteste, niet gekozen kleursensor |
| [test/brightsense](test/brightsense/python-brightsense-develop/README.md) | Brightsense-framework (client op de ESP32) |
| [test/Sensor](test/Sensor) | Eerste testscripts per sensor (BH1750, ISL29125, VEML6040, VEML7700) |

| Document | Door | Inhoud |
|---|---|---|
| [Tutorial_Brightsense_Brightlinq.md](documentatie/Tutorial_Brightsense_Brightlinq.md) | Milan | Hoe het framework in elkaar zit: de BrightLinq-server met zijn REST API en de Brightsense-client op de ESP32, en welke bestanden wij moeten aanpassen. |
| [Sensordata_naar_Brightsense.md](documentatie/Sensordata_naar_Brightsense.md) | Runar | Welke data elke sensor levert, het MQTT-berichtformaat van Brightsense en hoe je een module maakt met onze drivers. |
| [Communicatietest.md](documentatie/Communicatietest.md) | Runar | Test met een nepsensor op de ESP32 en een laptop-server: stappenplan, code en foutoplossing. |
| [BOM_Hue_RGB_lamptester9.xlsx](documentatie/BOM_Hue_RGB_lamptester9.xlsx) | Runar, Milan | Kostenanalyse: onderdelen, bestelreferenties, prijzen, verzending, alternatieven en compatibiliteit. |
| [Applicatienote kleurenspectrum](documentatie/AN_2627_PRE_KleurenspectrumLicht.pdf) | Milan | Kleur en kleurtemperatuur van licht |
| [datasheets](documentatie/datasheets) | | VEML7700, BH1750 |

## 5. Bewijs van uitgevoerd werk

| Soort | Waar | Stand |
|---|---|---|
| Schema | Hierboven, deel 2 | Klaar |
| Lichtsterkte | [VEML7700](code/sensoren/veml7700/README.md), vergeleken met een geijkte luxmeter | **Klopt** |
| Kleur | [TCS3472](code/sensoren/tcs3472/README.md): kalibratie in 5 punten en testrun met de RGB-led | Werkend |
| Spectrum | [Testbank](code/testbank/README.md), paneel Spectrum (AS7341) | Werkend, nog niet absoluut gekalibreerd |
| Servo | HXT900 via het dashboard (hoek, heen en weer, bereik instellen) | Werkend |
| Sensorvergelijking | VEML6040 en ISL29125 getest, zie deel 3 | Klaar |
| Hue-lamptest | [Testbank](code/testbank/README.md#hue-lamptest) | Code klaar; wifi naar de bridge wordt nog getest |
| Berekeningen | [BOM](documentatie/BOM_Hue_RGB_lamptester9.xlsx), tabblad BOM | Klaar |
| Framework en API | [Tutorial_Brightsense_Brightlinq.md](documentatie/Tutorial_Brightsense_Brightlinq.md) | Klaar |

## 6. Bijdrage per groepslid

| Naam | Bijdrage |
|---|---|
| Runar | Kostenanalyse (BOM), communicatietest, sensortests en testbank-code (TCS3472, AS7341, VEML7700, VEML6040, RGB-led, servo, Hue), README |
| Milan | Uitleg BrightLinq en Brightsense, applicatienote, kleurenspectrum, eerste sensortests (`test/Sensor`), Brightsense-modules (VEML7700, BH1750) |

De volledige geschiedenis per persoon staat in de commits.

## 7. Stand van zaken en volgende stappen

| Stap | Status |
|---|---|
| Concept, onderdelenlijst en kostenanalyse | Klaar |
| Sensoren getest en gekozen | Klaar |
| Lux nagemeten met een geijkte luxmeter | Klaar, klopt |
| Testbank met dashboard (alle sensoren, RGB-led, servo) | Werkend |
| Hue Bridge aansturen vanaf de ESP32 | Bezig (wifi-verbinding) |
| TCS3472, AS7341 en VEML7700 als Brightsense-modules (MQTT) | Volgende stap; drivers in `code/testbank` zijn bruikbaar |
| Bewegingstest met servo en Hue-sensor | Daarna |
| AS7341 kalibreren (CIE x,y en kleurtemperatuur) | Daarna |

## 8. Mapstructuur

| Map | Inhoud |
|---|---|
| `code/testbank/` | Volledige testbank-code en dashboard |
| `code/sensoren/` | Losse tests per sensor (tcs3472, veml7700, veml6040) |
| `test/Sensor/` | Eerste testscripts per sensor |
| `test/LED/` | Hue-tests vanaf de laptop |
| `test/brightsense/` | Brightsense-framework |
| `documentatie/` | Tutorial, communicatietest, BOM, applicatienote, datasheets |
| `images/` | Figuren |
