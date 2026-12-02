[Français](README.md) | **English**

# Final Fantasy XI in French (Horizon XI)

⚠️ Translation in progress, mainly for missions that need to be manually mapped out. This is volunteer work, please be patient.

This project brings back Final Fantasy XI's **official French translation** of the dialogue. Square Enix discontinued the French version, but the French text is still present in the game client.

- Ready-to-use DATs, in two versions:- **`Traduction des zones complètes/`** ("full zones"): every line that has an official French translation (no menu or items), and mission summary in the menus.
- **`Traduction que des missions/`** ("missions only"): only mission scenes, everything else stays in English.
- The **Traduction FFXI** tool rebuilds them, lets you fill in missing lines and lets you edit translations.

It is made for **Horizon XI** and also works with other servers and clients (see [Other servers and clients](#other-servers-and-clients)).

>
> The tool's interface is in French. Button names are given below in French, with their meaning in English.
>

---

## 1. Installing the translation (DATs + Pivot)

The translated DATs **do not replace any game file**. They are loaded by **XIPivot**, an overlay plugin that already ships with Horizon, and you can turn them on and off at any time.

1. **Download** this repository (*Code → Download ZIP*, then extract it).
2. **Pick a version** and open its folder:


| Folder                            | Content                                                           |
|-----------------------------------|-------------------------------------------------------------------|
| `Traduction des zones complètes` | every zone: NPCs, quests, missions…                             |
| `Traduction que des missions`     | only the mission scenes marked so far; everything else in English |

```
Each one contains a **`traduction_fr`** folder: that is the overlay. Both versions deliberately use the same name, so only one can be installed at a time.
```

1. **Copy that whole `traduction_fr` folder** into Pivot's overlay folder:

		HorizonXI\Game\polplugins\DATs\traduction_fr\Keep the folder structure as it is, for example `...\DATs\traduction_fr\ROM2\18\57.DAT` (Norg). A `57.DAT` placed directly in the root would be ignored.**To switch versions**, just replace this folder with the other version's.
2. **Enable the overlay** in the **Horizon launcher**, **Pivot** menu: tick `traduction_fr`.*Without the launcher:* add a line to `HorizonXI\Game\config\pivot\pivot.ini`, in the `[overlays]` section, continuing the existing numbering:

		 [overlays]    


0=horizonoverrides  
1=xiview  
2=ffxi-map-dats  
3=traduction_fr

1. **Restart the game.** Zoning is not enough: log out and start the game again.


**To go back to English**, untick `traduction_fr` in the Pivot menu and restart the game.

> 
> ⚠️ **After a Horizon update**, disable the translation until the DATs have been rebuilt for the new version. Pivot replaces the whole file, so a DAT made for an older version can show the wrong lines. This repository will be updated, or you can rebuild the DATs yourself with the tool (section 3).
> 

---

## 2. What is translated, and what is not

**Translated** (most of the text you read while playing):

- **NPC dialogue**, **cutscenes** (missions, quests) and zone-specific messages;
- for **zones 0 to 255**: starting nations, Zilart, Promathia, Aht Urhgan (ToAU), Wings of the Goddess;
- depending on the zone, **90 to 97% of the lines** are in French. This is Square Enix's official text, as it was when the French version stopped.

**Not translated** (stays in English):

- **item and key item names**. They stay in English, even inside a French sentence (« … qu'on ne peut ouvrir qu'avec *Sahagin Key*. »). This is deliberate: the French format of these fields freezes the English client;
- **menus**, the **user interface**, **names** of NPCs, monsters and zones, **battle messages** and general system messages;
- **content released after the French version ended** (around 2014), which has no official translation. You can translate it yourself with the tool;
- zones 256 and up (Adoulin…). Horizon stops at ToAU.

**Known small imperfections:**

- when a word agrees with an item (« [vu/vue] »), the first form is kept;
- French hyphenation hints (aven·tu·rier) are removed for safety, so words may wrap differently at the end of a line;
- a line whose official French no longer matches today's English (a menu changed after 2014, etc.) stays in English.

---

## 3. The « Traduction FFXI » tool

Use it to **rebuild the DATs** (new Horizon version, another client), **translate the remaining lines** or **edit** a translation.

### Requirements and launching

- **Windows** and **Python 3.8 or later** ([python.org](https://www.python.org/downloads/)). During installation, tick *"Add python.exe to PATH"*. Nothing else to install.
- Double-click **`Lancer_Traduction.bat`**. A black window opens (keep it open), then the interface appears in your browser. It is only reachable from your own PC. Close the black window to stop everything.
- **The game is never modified.** The tool only reads the client's files and writes only to your work folder.

### Settings (*Réglages*), on first launch

Choose the game folder and a work folder. The install folder is enough for the game: the `FINAL FANTASY XI` folder inside it is found automatically.

<img src="captures/reglages.jpg" width="640" alt="Settings tab">

### Zones: building the DATs

- **Traiter toutes les zones** (*Process all zones*) aligns the official French text with today's English, then writes the DATs. It takes 3 to 7 minutes per zone, about 15 to 20 hours for everything.
- **You can stop at any time.** Finished zones are kept, and running it again picks up where it stopped. *Arrêt après X h* (*Stop after X h*) lets you run it in chunks.
- **After a game update**, only zones whose files changed are processed again (state *à refaire*, "to redo").
- **Tracking**: the *Traitée le* ("processed on") and *DAT le* ("DAT built on") columns show when each zone was last aligned and when its DAT was last built. Click a header to sort. A DAT date **in orange** means the DAT is older than the game file and needs rebuilding. Every operation is also logged in `historique.csv`, in the work folder.
- **Générer tous les DAT** (*Build all DATs*) rewrites the DATs of processed zones, for example after edits. Only zones where something changed (translations, missions, mode, tool version) are rewritten; the others are skipped.
- The DATs are written to **`<work folder>\overlays\traduction_fr\`**. That is the folder to copy into Pivot (section 1). The mode chosen in the Missions tab (*Tout traduire* = translate everything, or *Missions seulement* = missions only) decides which of the two versions you get.

<img src="captures/zones.jpg" width="700" alt="Zones tab">

### Traduction: review, edit, complete

- English and French are shown side by side. A badge shows where each line comes from: **SE** (official), **SE modifiée** (official, edited), **Perso** (your own translation) or **Anglais** (English).
- **Filters**:- *À traduire* ("to translate"): lines with no official French;
- *VF refusée* ("French rejected"): the official French no longer matches today's English;
- *Lignes techniques* ("technical lines"): debug lines, nothing to translate;
- text search, and picking a zone by typing its name.
- The block of messages **shared by every zone** (mog tablets, Kupo Power…) is hidden by default. A shared line is translated once, for all zones.
- **Modifier** (*Edit*): game codes appear as tags (*Joueur* = player name, *Objet* = item, *▸* = wait for a click…). Clicking a tag from the English line inserts it into your text. A text whose structure differs from the English is **rejected**, so you cannot break the game.
- Your translations are stored by English text. They survive Horizon updates, and the original Square Enix text stays visible.

<img src="captures/traduction.jpg" width="700" alt="Traduction tab: editing a line">

### Missions: translating the storylines only

Use this to play the missions in French while keeping everything else in English, or simply to find your way through the scenes:

1. Type a sentence from the scene. It **can be approximate**: copied from a video or from your chat log, in English or in French.
2. Click the right result. Mark the **first** and **last** line of the scene (*Début* / *Fin*, "start" / "end"), then give it a name (e.g. "ZM2 - Welcome t'Norg").
3. In *Mode de génération* ("build mode"), pick **Missions seulement** ("missions only"), then click *Générer tous les DAT*.


Mission ranges are backed up automatically, and can be **exported / imported** (*Exporter* / *Importer*) to share them.

<img src="captures/missions_recherche.jpg" width="700" alt="Approximate search for a line">

<img src="captures/missions_scene.jpg" width="700" alt="Marking the range of a mission scene">

---

## Other servers and clients

The tool works with **any FFXI client that still contains the French dialogue files**, and with any loader that uses **XIPivot**. That means Ashita; XIPivot also exists for Windower, see its documentation for where overlays go.

- **The DATs in this repository match the Horizon client** as of the date of the release. For another server or client version, **rebuild them with the tool**: in *Réglages*, choose your game folder, then *Traiter toutes les zones*. A DAT made for another version may show the wrong lines.
- The server must send the same message numbers as the client, which is the case when client and server are in sync.

---

## How it works (technical summary)

- The official French text is read from the dialogue DATs still present in the client. File IDs come from `VTABLE`/`FTABLE`: English = 6420 + zone ID, French = 56285 + zone ID.
- The French is **aligned by content**, not by line number, with today's English: tags, proper nouns, numbers, length and order. Lines have been added, removed or moved since the French version ended.
- The generated DAT keeps **the structure of today's English DAT**, so the server's message numbers stay valid. A French line is only copied if its structure is compatible: prompts, menus, number of options, parameters, items. Otherwise the English line is kept.

---

## Repository layout

```
Traduction des zones complètes/      
traduction_fr/          translated DATs, all zones (copy into Pivot)      
Traduction que des missions/      
traduction_fr/          translated DATs, missions only (copy into Pivot)      
Lancer_Traduction.bat     starts the tool      
outils/                   the tool (Python, standard library only)      
captures/                 images used in this README
```

The tool's work folder (processed zones, your own translations, missions, backups) lives wherever you chose in *Réglages*.

---

## Credits

Unofficial fan project, not affiliated with Square Enix or the Horizon XI team.FINAL FANTASY XI © SQUARE ENIX. The French text is Square Enix's official translation.

 
