# AutoFiler

Suggests the right project folder for every file in your Downloads, and files it with one click.
Fully offline: file contents never leave the laptop. Nothing moves until you click, and every move can be undone.

Lives inside the dpdp-scanner repository for now; it shares no code at run time and can move to its own repository.

## How it decides

For each file in an inbox folder it scores every project folder on:

| Signal | Example |
| --- | --- |
| Your past choices | you filed `HMIS_*` files into one folder 3 times |
| Download site (Windows stores it with each download) | files from the same portal went to the same folder |
| Folder name match | `Siwan_ANC_Nov.xlsx` -> `imcc _Siwan` |
| Similar file names in the folder | `ANC register` files already there |
| Similar words inside (English and Hindi) | a PDF about ASHA incentives |
| Recent activity | folders touched in the last 14 days get a small boost |

It shows the top 3 folders with the reason for each, grouped Sure / Maybe / Not sure.

## Use

1. Run `AutoFiler-v<ver>.exe`. In Settings add your inbox (Downloads) and the folders that hold your projects. Save and index.
2. Inbox tab: "Find folders for my files". Click a folder (or press 1, 2, 3) to file a file. "Accept all sure" files the confident ones in one go.
3. History tab: undo any move.

Command line (`autofiler-cli-v<ver>.exe` or `python -m autofiler`):

```
autofiler setup --inbox "C:\Users\me\Downloads" --root "E:\Projects"
autofiler index
autofiler census          # what is sitting in the inbox
autofiler suggest         # dry run report (HTML + CSV), moves nothing
autofiler selftest        # accuracy: hides files from your folders and checks the guess
autofiler move FILE FOLDER | undo | history
```

Data (index, move log `moves.csv`, reports) is kept in `%LOCALAPPDATA%\AutoFiler`.

## Safety

Moves only, never deletes or overwrites (a clash becomes `name (2).ext`). Files still downloading
(`.crdownload`, `.part`) or open in another app are skipped.
