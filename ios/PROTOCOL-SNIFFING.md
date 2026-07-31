# Het BLE-protocol van de Kukirin G2 achterhalen

Doel: vier dingen vinden, zodat je ze in `BLEConfig.swift` kunt invullen.

| # | Wat | Waar vandaan |
|---|---|---|
| 1 | Advertised device name | **Route A** (5 min, alleen iPhone) |
| 2 | Service-UUID | **Route A** |
| 3 | Write- en notify-characteristic-UUID | **Route A** |
| 4 | **De safe-mode command-bytes** | **Route B of C** — dit is het echte werk |

Nummer 1 t/m 3 kun je in vijf minuten met je iPhone doen. Nummer 4 kan niet
vanaf een iPhone: iOS laat je geen BLE-verkeer van andere apps meelezen. Daar
heb je een Android-telefoon of de APK voor nodig.

---

## Route A — UUIDs uitlezen (iPhone, ~5 minuten)

### Optie A1: met deze app zelf

Deze app heeft er een Diagnose-scherm voor. Geen extra installatie nodig.

1. Zet de scooter **aan** en zorg dat de officiële app op je telefoon **niet
   verbonden** is (afsluiten, of Bluetooth op dat toestel uit) — een BLE-apparaat
   accepteert meestal maar één verbinding tegelijk.
2. Start de app en tik rechtsboven op het **tandwiel**.
3. Onder **"Gevonden apparaten"** verschijnt alles in de buurt. Zoek de scooter.
   Loop desnoods een paar meter weg en kijk welk apparaat in signaalsterkte
   zakt — dat is een betrouwbare manier om te bepalen wélk apparaat het is.
   > Noteer de naam → dit is **sectie 1**, `deviceNameFilters`.
4. Tik op dat apparaat. Er wordt verbonden en onder **"GATT van verbonden
   apparaat"** verschijnt de volledige tabel:
   ```
   SERVICE  0000XXXX-0000-1000-8000-00805F9B34FB
     CHAR   0000YYYY-0000-1000-8000-00805F9B34FB  [WRITE_NO_RESPONSE]
     CHAR   0000ZZZZ-0000-1000-8000-00805F9B34FB  [NOTIFY]
   ```
5. Lezen doe je zo:
   - De service met daarin een `WRITE`/`WRITE_NO_RESPONSE`-characteristic
     én een `NOTIFY`-characteristic is bijna altijd de juiste →
     **sectie 2**, `serviceUUIDString`.
   - De characteristic met `WRITE` of `WRITE_NO_RESPONSE` →
     `writeCharacteristicUUIDString`. Staat er `WRITE_NO_RESPONSE`, zet dan ook
     `writeType` op `.withoutResponse`.
   - De characteristic met `NOTIFY` of `INDICATE` →
     `notifyCharacteristicUUIDString`.
   - **Negeer** de standaard-services `1800` (Generic Access), `1801` (Generic
     Attribute), `180A` (Device Information) en `180F` (Battery) — die zitten op
     bijna elk BLE-apparaat en doen niets met snelheid.
6. Tik **"Kopieer volledig rapport"** en plak dat ergens veilig neer (of stuur
   het mij door, dan vul ik het voor je in).

> Zie je meerdere kandidaat-services? Kopieer het rapport en stuur het door, dan
> kijken we samen welke het is. Gok niet — schrijven naar de verkeerde
> characteristic doet meestal niets, maar het kost je onnodig veel tijd.

### Optie A2: met nRF Connect

Zelfde resultaat, andere app. Handig als tweede mening.

1. Installeer **nRF Connect for Mobile** van Nordic Semiconductor (gratis, App
   Store en Play Store).
2. Tab **SCANNER** → **SCAN**. Zoek de scooter (filter op RSSI > -60 dBm helpt
   om alleen apparaten dichtbij te zien).
3. **CONNECT** → je krijgt de servicelijst. Klap elke service open.
4. Achter elke characteristic staan icoontjes; tik erop voor de properties. Zoek
   dezelfde combinatie: één met Write, één met Notify.
5. Lang indrukken op een UUID kopieert hem.

---

## Route B — Command-bytes uit de officiële app (aanrader)

Dit is de betrouwbaarste route, want je ziet niet alleen *wat* er wordt
gestuurd, maar ook *hoe* het is opgebouwd (checksums, framing). Je hebt een
Windows/Mac/Linux-computer nodig; een Android-telefoon helpt maar is niet strikt
noodzakelijk als je de APK anders te pakken krijgt.

### B1. De APK bemachtigen

Zoek eerst uit wélke app het is: kijk in de handleiding van de scooter, op de
sticker/QR op het frame, of in de App Store onder de merknaam.

De schoonste manier is hem van je eigen Android-toestel trekken — dan weet je
zeker dat je de versie hebt die daadwerkelijk met jouw scooter praat:

```bash
# Ontwikkelaarsopties + USB-debugging aanzetten op de telefoon, dan:
adb shell pm list packages | grep -i <deel van de appnaam>
adb shell pm path <package.naam>          # geeft /data/app/..../base.apk
adb pull /data/app/..../base.apk ./officiele-app.apk
```

Heb je geen Android-toestel, dan zijn er APK-mirrorsites. Wees daar kritisch op:
controleer of het pakketnaam en de uitgever kloppen met wat in de Play Store
staat, en draai hem niet op een toestel waar je iets belangrijks op hebt staan.

### B2. Decompileren met jadx

```bash
# macOS
brew install jadx
# of download de release-zip van https://github.com/skylot/jadx

jadx-gui officiele-app.apk
```

jadx-gui opent de app als leesbare Java/Kotlin. Groot bestand, dus geef hem even.

### B3. Waar je op moet zoeken

Gebruik in jadx-gui **Navigation → Text search** (⌘/Ctrl+Shift+F). In deze
volgorde:

**Stap 1 — vind de BLE-laag.** Zoek op:
```
UUID.fromString
```
Je krijgt een lijst met alle UUID-constanten in de app. Zoek daartussen de
UUIDs die je in Route A hebt gezien — dan weet je meteen in welke klasse de
BLE-code zit. Die klasse heet vaak iets als `BleManager`, `BluetoothService`,
`BleHelper`.

**Stap 2 — vind waar er geschreven wordt.** Zoek in die klasse op:
```
writeCharacteristic
setValue(
```
Daar zie je hoe een commando wordt opgebouwd vlak voordat het de deur uit gaat.
Let op regels als `bArr[0] = ...; bArr[1] = ...;` — dat is je byte-array.

**Stap 3 — vind de safe-mode-functie.** Zoek op de termen die in de UI van de
officiële app staan, en op deze:
```
speedLimit
setSpeed
limitSpeed
speedMode
25
```
De methode die uiteindelijk 25 (of `0x19`) ergens in een byte-array zet, is
degene die je zoekt. Volg hem terug naar de plek waar hij `writeCharacteristic`
aanroept.

**Stap 4 — let op de checksum.** Zie je vlak vóór het schrijven een lusje als
```java
for (int i = 0; i < n; i++) { sum += bArr[i]; }
bArr[n] = (byte) sum;
```
dan heeft het protocol een checksum. Die zet je in `BLEConfig.finalize()` —
er staan al drie kant-en-klare varianten in commentaar klaar (XOR, som,
twee-complement).

**Wat je uiteindelijk nodig hebt:** de exacte byte-array zoals hij de deur
uitgaat, in hex. Bijvoorbeeld `[0xA5, 0x12, 0x19, 0x00, 0xD0]` → in
`BLEConfig.swift` wordt dat:
```swift
static let safeModeOnBytes: [UInt8] = [0xA5, 0x12, 0x19, 0x00, 0xD0]
```
(dit voorbeeld is verzonnen om de schrijfwijze te laten zien — het zijn **niet**
de echte bytes van de G2).

> Zit je vast in jadx? Kopieer de methode die je hebt gevonden en stuur hem
> door, dan lees ik hem met je mee.

---

## Route C — Command-bytes van de lijn plukken (Android HCI-log)

Werkt zonder decompileren, maar je ziet alleen ruwe bytes zonder uitleg. Vereist
een **Android**-toestel — vanaf iOS kan dit niet.

1. Op de Android-telefoon: **Instellingen → Over de telefoon** → 7× op
   *Build-nummer* tikken om ontwikkelaarsopties aan te zetten.
2. **Ontwikkelaarsopties → Bluetooth HCI-snoop-logboek aanzetten**.
3. **Bluetooth uit en weer aan** — anders begint het loggen niet.
4. Open de officiële app, verbind met de scooter, en zet **alleen** safe mode
   aan. Doe verder niets: hoe minder ruis, hoe makkelijker terugvinden.
   Onthoud ongeveer op welk moment je op de knop drukte.
5. Log ophalen:
   ```bash
   adb bugreport bugreport.zip
   ```
   In de zip zit `FS/data/misc/bluetooth/logs/btsnoop_hci.log` (op oudere
   Android soms direct `adb pull /sdcard/btsnoop_hci.log`).
6. Open dat `.log`-bestand in **Wireshark** (gratis, wireshark.org). Filter op:
   ```
   btatt.opcode == 0x52 || btatt.opcode == 0x12
   ```
   `0x52` is Write Command (write without response), `0x12` is Write Request
   (write with response). Wil je ook de antwoorden zien:
   ```
   btatt
   ```
   en kijk naar de `Handle Value Notification`-regels.
7. Klik de write aan die op jouw knopdruk volgde. Onderin in het bytes-paneel
   staat de **Value** — dat zijn je command-bytes. Wireshark toont ook de
   characteristic-handle en meestal de UUID, waarmee je Route A kunt kruischecken.
8. **Doe het twee keer.** Zet safe mode uit en weer aan, en vergelijk. Zijn de
   bytes identiek, dan is het een simpel statisch commando en kun je het
   rechtstreeks overnemen. Verschillen ze (teller, timestamp, sessie-token), dan
   is replay niet genoeg en heb je Route B nodig om te zien hoe het wordt
   opgebouwd.

Een hardware-sniffer (nRF52840-dongle + Wireshark met de Nordic BLE-plugin) doet
hetzelfde zonder dat je iets op de telefoon hoeft aan te zetten, en werkt ook
als de officiële app alleen op iOS bestaat. Kost ~€10-25.

---

## Als het niet direct werkt

Je hebt bytes ingevuld, de app zegt "verstuurd", maar de scooter doet niets.
Loop dit af:

1. **Schrijf je naar de goede characteristic?** Check in Diagnose of de
   write-UUID daadwerkelijk in de GATT-tabel voorkomt. Zit hij er niet in, dan
   toont de app dat expliciet als fout.
2. **Klopt het write-type?** `WRITE_NO_RESPONSE` en `WRITE` zijn op protocolniveau
   verschillende pakketten. Staat in de GATT-dump alleen `WRITE_NO_RESPONSE`,
   dan moet `writeType` op `.withoutResponse`.
3. **Is er een handshake?** Veel scooters willen eerst een login/unlock-commando
   voordat ze iets anders accepteren. In het HCI-log zie je dat als één of meer
   writes die *altijd* meteen na het verbinden komen, vóór de knopdruk. Zet die
   in `handshakeBytes`.
4. **Ontbreekt er een checksum?** Zie Route B stap 4.
5. **Moeten notificaties eerst aan staan?** Sommige apparaten sturen én
   accepteren pas iets nadat de client notificaties heeft ingeschakeld. Deze app
   doet dat automatisch, maar alleen als je de notify-UUID hebt ingevuld — dus
   vul die in, ook al gebruik je hem verder niet.
6. **Zijn de bytes elke keer anders?** Dan zit er een teller of token in en werkt
   kopiëren niet. Route B laat zien hoe het veld wordt berekend.
7. **Gebruikt de app bonding/encryptie?** Zie je in Wireshark een
   pairing-uitwisseling, dan moet je iPhone ook gekoppeld zijn. Koppel de
   scooter één keer via **Instellingen → Bluetooth** op de iPhone; daarna kan
   deze app de versleutelde characteristics wel benaderen.

Kom je er niet uit: zet Diagnose open, tik **"Kopieer volledig rapport"** en
stuur dat door, samen met wat je in jadx of Wireshark hebt gevonden. Met de
GATT-dump en de ruwe bytes erbij is het meestal snel te zien wat er misgaat.
