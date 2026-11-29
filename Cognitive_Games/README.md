# Cognitive Games

Cognitive Games contains standalone spelling and mathematics activities. They
run without loading a movement recording or camera. Vide Code appears beside
them in the Education section, but its parser and reconstruction tools live in
the separate `Vide_Code/` application folder.

## Start

From the `AIHMapps` folder, run:

```powershell
python Cognitive_Games/main.py
```

## Check

```powershell
python -m pytest Cognitive_Games/tests
```

The shared word dictionary and per-user settings are local runtime data; do
not add personal copies to source control.
