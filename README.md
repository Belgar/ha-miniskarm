# Miniskärm Kia/HA – Home Assistant add-on

Visar Kia SoC, laddstatus, spotpris med billigaste kvart och staplar,
garage/inne/värmepump samt Björklöven-rad på en Turing Smart Screen 3,5"
(rev A, USB `1a86:5722`, 320×480) kopplad till Pi:n som kör HAOS.
Ingen egen token behövs – add-on:et läser HA via Supervisor-API:t.

## Installation

1. Koppla in skärmen i Pi:n med en USB-C-datakabel.
   Kontrollera i HA: **Settings → System → Hardware** att en seriell
   enhet `/dev/ttyACM0` syns.
2. Kopiera mappen `miniskarm_kia` till `/addons/` på HAOS-maskinen
   (via Samba share add-on:et, mappen `addons`, eller SSH/Terminal).
3. I HA: **Settings → Add-ons → Add-on store**, meny (⋮) → **Check for updates**.
   "Miniskärm Kia/HA" dyker upp under **Local add-ons**.
4. Öppna den → **Install** (första bygget tar några minuter på Pi 5).
5. Fliken **Configuration**: ljusstyrka (40 % lagom, rev A blir varm högre),
   uppdateringsintervall och Björklöven-text.
6. **Start**. Loggen ska visa att den kör utan fel; skärmen uppdateras
   varje minut.

## Felsökning

- **Ingen /dev/ttyACM0 i Hardware**: prova andra USB-C-porten på skärmen
  och en annan kabel (många USB-C-kablar är bara laddkablar).
- **Add-on:et startar men skärmen är svart**: kolla loggen. "No such file
  /dev/ttyACM0" = skärmen inte sedd av HAOS. Bild upp och ner = byt
  `Orientation.PORTRAIT` mot `REVERSE_PORTRAIT` i miniskarm.py, höj
  versionen i config.yaml och tryck Rebuild.
- **Tomma värden**: entiteterna är samma som Kia Laddning-appen använder;
  kontrollera att de finns under Developer tools → States.
