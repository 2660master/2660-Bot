# Kukirin G2 — Safe mode (webversie)

Eén bestand: `index.html`. Zelfde knop als de iOS-app, maar dan via Web
Bluetooth — geen Mac, geen Xcode, niet elke 7 dagen opnieuw installeren.

## Openen

**Op je Windows-laptop (werkt meteen):**
Download `index.html`, dubbelklik erop. Hij opent in je standaardbrowser —
zorg dat dat **Chrome of Edge** is. Firefox en Safari kunnen geen Web Bluetooth.

Klaagt de pagina over "secure context", start hem dan via localhost:

```
cd de-map-met-index.html
npx serve            # of:  python -m http.server 8000
```
en open `http://localhost:3000` (of `:8000`).

**Op je iPhone:**
Installeer **Bluefy – Web BLE Browser** (gratis, App Store) en open de pagina
daarin. Safari en Chrome op iOS ondersteunen Web Bluetooth niet — Bluefy wel.
Bluefy heeft een https-adres nodig, dus het bestand moet ergens gehost staan
(GitHub Pages op een publieke repo, of een andere gratis statische host).

## Invullen

Alles staat bovenaan in `index.html`, in het blok gemarkeerd met
`⚙️ DIT IS HET ENIGE BLOK DAT JE HOEFT AAN TE PASSEN` — zes genummerde secties,
dezelfde als in de iOS-versie. Opslaan, pagina verversen, klaar.

Zie [`../ios/PROTOCOL-SNIFFING.md`](../ios/PROTOCOL-SNIFFING.md) om de UUIDs en
command-bytes te vinden.

## Verschillen met de iOS-app

| | iOS-app | Webversie |
|---|---|---|
| Nodig om te bouwen | Mac + Xcode | niets |
| `serviceUUID` | optioneel | **verplicht** — zie hieronder |
| Naamfilter | "bevat" | "begint met" (`namePrefix`) |
| Verbinden | volautomatisch | één klik op "Verbind" nodig |
| GATT-tabel uitlezen | volledig | alleen opgegeven services |

De eerste twee komen door hoe Web Bluetooth werkt: je krijgt alleen toegang tot
services die je vooraf opgeeft, en de browser laat het verbinden bewust niet
zonder klik gebeuren. Daardoor kun je met deze pagina niet blind ontdekken welke
services de scooter heeft — gebruik daarvoor **nRF Connect** (gratis, ook op
iPhone) en zet de gevonden UUIDs daarna hier in. Twijfel je tussen meerdere
services, zet ze dan in `probeServiceUUIDs` en ze verschijnen in de GATT-dump
onder het tandwiel.
