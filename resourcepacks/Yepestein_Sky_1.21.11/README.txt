===============================================================================
  YEPESTEIN SKY  --  Minecraft Java Edition 1.21.11
  Custom sky resource pack, gebouwd uit je eigen 5 sky-afbeeldingen
===============================================================================

INSTALLEREN
-----------
1. Zet Yepestein_Sky_1.21.11.zip in je resourcepacks-map:
      Windows :  %appdata%\.minecraft\resourcepacks
      macOS   :  ~/Library/Application Support/minecraft/resourcepacks
      Linux   :  ~/.minecraft/resourcepacks
2. Start Minecraft 1.21.11 -> Options -> Resource Packs -> pack naar rechts
   schuiven -> Done.
De ZIP is al goed opgebouwd: pack.mcmeta en assets/ staan direct in de root,
er zit geen extra map omheen.


BELANGRIJK: WAT WERKT WAAR
--------------------------
Een volledige cubemap-sky in de overworld is in vanilla 1.21.11 technisch
NIET mogelijk. Dat is geen keuze van mij maar een harde grens van de game:
de overworld-lucht wordt in 1.21.11 getekend door de core shader
assets/minecraft/shaders/core/sky.fsh, en die shader heeft helemaal geen
texture-sampler - hij tekent alleen een kleurverloop met fog. Een resource
pack kan er dus geen afbeelding in hangen. (1.21.11 heeft wel een nieuw
data-driven "environment_attribute" systeem met o.a. visual/sky_color en
visual/fog_color, maar dat zijn kleuren via een DATApack, geen skybox-textures
via een resource pack.)

Daarom levert dit pack twee dingen tegelijk:

  A. PURE VANILLA - werkt meteen, zonder mods
     - eigen zon                (textures/environment/celestial/sun.png)
     - eigen maan, alle 8 fases (textures/environment/celestial/moon/*.png)
     - eigen End-sky            (textures/environment/end_sky.png)
     - titelscherm-panorama in jouw sky, met "Yepestein" erin
       (textures/gui/title/background/panorama_0..5.png)
     - "Yepestein" op het opstart-laadscherm
       (textures/gui/title/mojangstudios.png)

  B. VOLLEDIGE DYNAMISCHE CUSTOM SKY - met een gratis, vanilla-compatibele mod
     Installeer EEN van deze twee (allebei tegelijk hoeft niet):

       * Skyboxify   (Fabric, ondersteunt 1.21.11)
         https://modrinth.com/mod/skyboxify
         Leest de OptiFine-sky-indeling die in dit pack zit.

       * Nuit  (opvolger van FabricSkyBoxes; Fabric + NeoForge, target 1.21.11)
         https://modrinth.com/mod/nuit
         Leest de eigen Nuit-JSON die ook in dit pack zit.

     OptiFine zelf werkt ook, als er een 1.21.11-versie van is - het pack
     gebruikt het standaard sky.properties-formaat. Er is dus GEEN
     OptiFine-only feature gebruikt: hetzelfde bestandsformaat wordt door de
     moderne, vanilla-compatibele mods hierboven gelezen.

Zonder mod krijg je dus A, met mod krijg je A + B. Het pack geeft nooit een
fout of een missende texture in beide gevallen.


DE SKY ZELF
-----------
Alle 5 aangeleverde afbeeldingen zijn gebruikt. Vier ervan waren echte 3x2
cubemap-sheets (6 vlakken per afbeelding) en zijn als basis gebruikt:

  afbeelding 3  ->  dag, zon in het OOSTEN   (zonsopkomst-kant)
  afbeelding 2  ->  dag, zon in het WESTEN   (zonsondergang-kant)
  afbeelding 5  ->  nacht, gloed in het OOSTEN
  afbeelding 4  ->  nacht, gloed in het WESTEN
  afbeelding 1  ->  zie de opmerking onderaan; de kleur ervan is gebruikt als
                    zwartpunt van de nachtlucht

De zon in jouw afbeeldingen staat exact op de kardinale richtingen (yaw 90 =
west, yaw 270 = oost). Dat past precies op de baan van de Minecraft-zon, dus de
lucht is 1-op-1 overgenomen zonder te draaien of te vervormen. Er is een vijfde
laag bijgemaakt voor het diepe midden van de nacht: die neemt per pixel de
donkerste van je twee nachtafbeeldingen, zodat de horizongloed rond middernacht
wegvalt in plaats van als een nep-zonsopkomst te blijven staan.

Dag-nacht schema (Minecraft-ticks, 0 = zonsopkomst, 6000 = middag,
12000 = zonsondergang, 18000 = middernacht):

     0 - 5000    dag, gloed in het oosten
  5000 - 7000    overgang over de middag heen
  7000 - 12000   dag, gloed in het westen
 12000 - 13600   zonsondergang
 13600 - 16000   avond -> nacht
 16000 - 19500   diepe nacht
 19500 - 21000   nacht -> voor de dageraad
 21000 - 22200   gloed in het oosten
 22200 - 23400   overgang terug naar zonsopkomst

De onderste laag staat altijd op vol, zodat er nooit een gat valt waar de
vanilla-lucht doorheen schijnt. De vanilla sunrise/sunset-tint blijft aan, zodat
de lucht met de Minecraft-belichting meekleurt.


"YEPESTEIN" IN DE LUCHT
-----------------------
De tekst staat in het noorden, ongeveer 15 tot 40 graden boven de horizon, in
Alex Brush (een handgeschreven/fantasy script) met een zachte gouden gloed.
Hij is niet als plat UI-vlak geplakt maar op de sky-bol geprojecteerd via
yaw/pitch, dus hij buigt mee met de lucht en staat er echt in. De breedte is
62 graden: dat past in een keer in beeld bij de standaard FOV, dus de tekst
wordt nooit afgesneden als je rondkijkt. Hij ligt als losse additieve laag over
de sky, dus je eigen afbeeldingen zijn niet beschadigd.


KWALITEIT
---------
- 1024 x 1024 per cubevlak voor de sky (sheets van 3072 x 2048),
  1536 per vlak voor de tekstlaag.
- De cubemap-naden zijn weggewerkt. In de originele afbeeldingen zat op de
  randen tussen sommige vlakken een kleurstapje tot ~18/255; die zijn dichtgetrokken
  door elk vlak bij de rand met zijn buurvlak te mengen, zodat beide kanten
  exact dezelfde kleur geven.
- Bij het opschalen is dithering gebruikt zodat er geen banding in de
  kleurverlopen komt.
- Geen zwarte vlakken: de nachtlucht is opgebouwd zodat de donkerste plek nog
  altijd ~7/255 is in plaats van pikzwart.
- De Nuit- en de OptiFine-versie van elke sky zijn los uitgerekend uit de
  richtingen, omdat die twee engines hun vier zijvlakken anders in het 3x2
  raster leggen. Beide versies zijn gecontroleerd en komen overeen.


LET OP - AFBEELDING 1
---------------------
Afbeelding 1 kwam bij mij binnen als een plaatje van 3 x 2 PIXELS (alle pixels
bijna zwart, #000001). De upload is onderweg dus platgeslagen tot een
mini-thumbnail; de echte inhoud was er niet meer. Wat ervan over was - de kleur -
is gebruikt als zwartpunt van de nachtlucht. Wil je die afbeelding echt in de
sky? Stuur hem dan opnieuw (het liefst als PNG), dan bouw ik het pack opnieuw.


BESTANDEN
---------
pack.mcmeta                                     pack_format 75 = 1.21.11
pack.png
assets/minecraft/textures/environment/celestial/sun.png
assets/minecraft/textures/environment/celestial/moon/*.png      (8 fases)
assets/minecraft/textures/environment/end_sky.png
assets/minecraft/textures/gui/title/background/panorama_0..5.png
assets/minecraft/textures/gui/title/mojangstudios.png           opstart-laadscherm
assets/minecraft/optifine/sky/world0/sky1..sky6.properties + .png
  (elke .properties verwijst met source=./skyN.png naar zijn eigen texture)
assets/nuit/sky/*.json
assets/yepestein/textures/sky/*.png

De vanilla wolken zijn expres niet vervangen: Minecraft kleurt wolken
automatisch mee met de lucht, dus ze passen vanzelf bij de nieuwe sky.

Let op: de zon- en maanpaden (environment/celestial/...) zijn NIEUW in 1.21.11.
In 1.21.10 en ouder heten die bestanden environment/sun.png en
environment/moon_phases.png. Dit pack is dus specifiek voor 1.21.11.


OPSTART-LAADSCHERM
------------------
Het Mojang-logo op het laadscherm bij het opstarten is vervangen door
"Yepestein". Dat bestand is een 512x512 masker waarin het woordmerk in tweeen
is geknipt: de bovenste 512x256 is de LINKERhelft, de onderste 512x256 de
RECHTERhelft, en de game plakt ze naast elkaar tot een beeld van 1024x256.
De tekst is wit gehouden, net als vanilla, omdat de game deze texture inkleurt.

De tekst DRAAIT niet, en dat kan ook niet met een resource pack. Deze texture
zit niet in de GUI-atlas (assets/minecraft/atlases/gui.json pakt alleen
gui/sprites en mob_effect), dus animatie via .mcmeta werkt er niet op, en een
resource pack heeft sowieso geen manier om een GUI-texture te roteren.
Draaiende tekst zou een client-mod vereisen.


CREDITS
-------
Sky-afbeeldingen: aangeleverd door de gebruiker.
Lettertype: Alex Brush, SIL Open Font License 1.1 (zie OFL.txt in de repo).
Het lettertype is alleen gebruikt om de tekst als afbeelding te renderen.

===============================================================================
  ENGLISH SUMMARY
===============================================================================
A full cubemap sky is not possible in vanilla 1.21.11: the overworld sky is
drawn by shaders/core/sky.fsh, which has no texture sampler at all. So this pack
ships both a pure-vanilla layer (custom sun, all 8 moon phases, End sky and a
title-screen panorama made from your images, all working with no mods) and a
full time-of-day cubemap sky for Skyboxify or Nuit - free, vanilla-compatible
Fabric/NeoForge mods. The sky files use the standard OptiFine sky.properties
format plus Nuit's own JSON, so no OptiFine-only feature is required.
Install: drop the ZIP in .minecraft/resourcepacks and enable it in
Options -> Resource Packs.
