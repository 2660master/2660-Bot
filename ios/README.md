# Kukirin G2 — Safe Mode (native iOS-app)

Eén knop die via Bluetooth de 25 km/u-begrenzer van een Kukirin G2 aanzet.
Swift + SwiftUI + CoreBluetooth, geen dependencies.

> **Status:** de app is compleet. Wat nog ontbreekt zijn de BLE-gegevens van de
> scooter (UUIDs + command-bytes). Die staan op één plek —
> [`KukirinSafeMode/KukirinSafeMode/BLEConfig.swift`](KukirinSafeMode/KukirinSafeMode/BLEConfig.swift) —
> en zijn met [`PROTOCOL-SNIFFING.md`](PROTOCOL-SNIFFING.md) zelf te achterhalen.
> Zolang ze leeg zijn start en draait de app gewoon, maar toont hij op het
> beginscherm wat er nog mist.

---

## 1. Openen en draaien

Je hebt nodig: een Mac met Xcode, een iPhone, en een (gratis) Apple ID.

```
open ios/KukirinSafeMode/KukirinSafeMode.xcodeproj
```

Dan in Xcode:

1. Klik links op het blauwe projecticoon **KukirinSafeMode** → target
   **KukirinSafeMode** → tab **Signing & Capabilities**.
2. Zet **Team** op je eigen Apple ID (bij "Add an Account…" log je in met je
   normale Apple ID — een betaald developer-account is niet nodig).
3. Verander de **Bundle Identifier** naar iets unieks, bv.
   `com.jouwnaam.KukirinSafeMode`. Met de standaard `com.example.…` weigert
   Xcode te signeren.
4. Sluit je iPhone aan met een kabel, kies hem bovenin als run-target, druk ⌘R.
5. Eerste keer op de telefoon: **Instellingen → Algemeen → VPN en
   apparaatbeheer → jouw Apple ID → Vertrouw**. Daarna start de app.

> Een app die met een gratis Apple ID gesigneerd is, werkt **7 dagen**. Daarna
> opnieuw ⌘R'en vanuit Xcode. Met een betaald developer-account (€99/jaar) is
> dat een jaar.

**Testen kan alleen op een echte iPhone** — de simulator heeft geen Bluetooth.

## 2. De BLE-gegevens invullen

Alles wat je moet invullen staat in dat ene bestand, in zes genummerde secties:

| Sectie | Wat | Verplicht? |
|---|---|---|
| 1 | `deviceNameFilters` — de naam waaronder de scooter adverteert | naam óf service-UUID |
| 2 | `serviceUUIDString`, `writeCharacteristicUUIDString`, `notifyCharacteristicUUIDString` | write is verplicht |
| 3 | `safeModeOnBytes` (+ optioneel off/handshake), `writeType` | ja |
| 4 | `finalize()` — checksum, als het protocol die heeft | nee |
| 5 | `ackMatchBytes` — hoe een "gelukt"-antwoord eruitziet | nee |
| 6 | timeouts, auto-reconnect | nee |

Verder hoef je nergens in de code te zoeken. Sla op, ⌘R, klaar.

## 3. Het Diagnose-scherm

Tandwiel-icoon rechtsboven. Dit is er expres in gebouwd om stap 2 makkelijker
te maken en houdt het hoofdscherm simpel. Je ziet er:

- **welke apparaten** in de buurt adverteren, met naam, signaalsterkte en
  geadverteerde service-UUIDs → hiermee vul je sectie 1 in;
- een knop om **handmatig te verbinden** met een apparaat uit die lijst, ook als
  het naamfilter nog leeg is;
- de volledige **GATT-tabel** van dat apparaat: alle services, alle
  characteristics en hun properties (`WRITE`, `NOTIFY`, …) → hiermee vul je
  sectie 2 in, zonder dat je nRF Connect nodig hebt;
- een **live log** van alles wat er over de lijn gaat, inclusief de bytes die de
  scooter terugstuurt → hiermee controleer je sectie 3 en vul je sectie 5 in;
- **"Kopieer volledig rapport"** — zet alles bovenstaande als tekst op je
  klembord, zodat je het kunt plakken en opsturen.

Dus: de UUIDs kun je met deze app zelf vinden. Voor de **command-bytes** heb je
`PROTOCOL-SNIFFING.md` nodig — die kun je niet uit de scooter uitlezen, die moet
je uit de officiële app halen of van de lijn plukken.

## 4. Wat de app doet

- Scant bij het openen automatisch en verbindt zonder tussenkomst.
- Onthoudt het apparaat (`UserDefaults`), zodat hij de volgende keer direct
  verbindt via `retrievePeripherals(withIdentifiers:)` — geen scan nodig.
- Neemt een bestaande verbinding over als iOS de scooter al verbonden had.
- Verbindt automatisch opnieuw als de verbinding wegvalt.
- Stuurt eerst de optionele handshake-commando's, daarna pas het safe-mode-commando.
- Bevestigt visueel:
  - 🟢 **bevestigd** — de scooter stuurde een antwoord dat matcht met `ackMatchBytes`;
  - 🟠 **verstuurd** — de write is aangekomen, maar er is geen (herkend) antwoord;
  - 🔴 **mislukt** — iOS gaf een fout, of er was geen verbinding.

## 5. Bestanden

```
ios/
├── README.md                    ← dit bestand
├── PROTOCOL-SNIFFING.md         ← hoe je de UUIDs en bytes vindt
└── KukirinSafeMode/
    ├── KukirinSafeMode.xcodeproj
    ├── project.yml              ← alleen nodig als je het project wilt regenereren
    └── KukirinSafeMode/
        ├── BLEConfig.swift        ← ⚙️ ALLEEN DIT AANPASSEN
        ├── ScooterBLEManager.swift  CoreBluetooth: scan/connect/write/notify
        ├── ContentView.swift        hoofdscherm: status + de ene knop
        ├── DiagnosticsView.swift    hulpscherm achter het tandwiel
        ├── KukirinSafeModeApp.swift app entry point
        └── Assets.xcassets
```

Raakt het `.xcodeproj` ooit stuk, dan regenereer je het met
[XcodeGen](https://github.com/yonaskolb/XcodeGen):

```
brew install xcodegen
cd ios/KukirinSafeMode && xcodegen generate
```

## 6. Waar je op moet letten

- De app verandert **niets** aan de firmware. Hij stuurt dezelfde
  runtime-commando's als de officiële app; zet je de scooter uit en aan, dan
  geldt weer wat de scooter zelf onthoudt.
- Safe mode aanzetten is de richting die de scooter *legaal* maakt op de
  Nederlandse weg (25 km/u). Dat is precies de bedoeling hier.
- Werkt de official app met **bonding/pairing of een versleutelde handshake**,
  dan is een simpele replay van de bytes soms niet genoeg. Dat merk je vanzelf:
  de write lukt, maar de scooter reageert niet. Zie de laatste sectie van
  `PROTOCOL-SNIFFING.md`.
- iOS geeft geen MAC-adressen vrij; de app werkt met de per-toestel
  peripheral-UUID. Dat is prima voor herkennen en herverbinden, maar het
  betekent dat de UUID uit dit scherm een andere is dan het MAC-adres dat je in
  een Android-tool ziet.
