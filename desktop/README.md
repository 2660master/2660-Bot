# Claude 2660 — desktopapp met codeslot

Een klein Windows-programma dat je met de **Home-toets** opent. Je moet eerst je
code **`2660`** invoeren; daarna kun je met Claude chatten — zonder browser.

![icoon](assets/icon.png)

## Wat het doet

- Draait op de achtergrond (icoon rechtsonder bij de klok, de "system tray").
- Druk op **Home** → het venster opent op het **slot-scherm**.
- Voer **2660** in → je komt in de **chat** met Claude.
- Elke keer dat je opent moet je de code opnieuw invoeren.
- Rechtsklik op het tray-icoon → **Afsluiten** om te stoppen.

> De code, sneltoets en het AI-model kun je bovenaan in `main.js` aanpassen
> (`UNLOCK_CODE`, `OPEN_HOTKEY`, `MODEL`).

## Je hebt één ding nodig: een Anthropic API-sleutel

Om écht met Claude te praten heeft het programma een API-sleutel nodig:

1. Ga naar **https://console.anthropic.com** → **API Keys** → **Create Key**.
2. Kopieer de sleutel (begint met `sk-ant-...`).
3. De eerste keer dat je chat, vraagt de app erom — plak hem daar.
   De sleutel wordt **alleen lokaal op jouw pc** opgeslagen.

> Let op: gebruik van de API kost geld per bericht (afgerekend bij Anthropic).
> Wil je goedkoper? Zet `MODEL` in `main.js` op `"claude-sonnet-5"` of
> `"claude-haiku-4-5"`.

---

## De .exe krijgen — makkelijkste manier (via GitHub)

Je hoeft zelf niets te installeren. Er staat een automatische bouw klaar:

1. Push deze map naar GitHub (dat is al gebeurd als je dit op GitHub leest).
2. Open op GitHub het tabblad **Actions** → **Build Claude 2660 (.exe)** →
   **Run workflow**.
3. Wacht tot het klaar is (groen vinkje) en download onderaan bij **Artifacts**
   het bestand **`Claude-2660-windows`**. Daar zitten twee `.exe`'s in:
   - `Claude 2660 Setup x.x.x.exe` — installer (maakt een snelkoppeling).
   - `Claude-2660-portable.exe` — draait direct, zonder installeren.

## Zelf bouwen op een Windows-pc (alternatief)

Nodig: [Node.js](https://nodejs.org) (versie 18+).

```bash
cd desktop
npm install
npm run dist        # maakt installer + portable in de map release/
```

Uitproberen zonder te bouwen:

```bash
npm start
```

---

## Bestanden

| Bestand | Wat het is |
| --- | --- |
| `main.js` | Hoofdproces: tray-icoon, Home-sneltoets, slotcontrole, praat met Claude. |
| `preload.js` | Veilige brug tussen de interface en het hoofdproces. |
| `renderer/index.html` | De schermen: slot, instelling, chat. |
| `renderer/styles.css` | Vormgeving. |
| `renderer/renderer.js` | Logica van de interface. |
| `assets/icon.png` | Het app-icoon. |
| `scripts/generate-icon.js` | Maakt het icoon opnieuw (`npm run icon`). |

## Beveiliging — eerlijk gezegd

Dit slot houdt een nieuwsgierige huisgenoot tegen, geen hacker. De code `2660`
en je API-sleutel staan gewoon leesbaar in bestanden op je pc. Zie het als een
handig privacyschermpje, niet als een kluis.
