**Français** | [English](README.en.md)

# Final Fantasy XI en français (Horizon XI)

La traduction complète est faite, à la date du 29/11/2026.

⚠Pour l'option que les missions, c'est en cours de réalisation, cela demande un peu de temps car il faut délimiter à la main les emplacements de texte. Je me base sur les cinématique française sur youtube. C'est un travail volontaire soyez patients.

Remet en jeu la **traduction française officielle** des dialogues de Final Fantasy XI. Square Enix a arrêté la version française, mais les textes sont toujours présents dans le client.

- Des DAT prêts à l'emploi, en deux versions :- **`Traduction des zones complètes/`** : tous les dialogues ayant une VF officielle, ainsi que les résumés de mission dans le menu ;
- **`Traduction que des missions/`** : seulement les scènes de mission, le reste du jeu reste en anglais. ([voir l'avancé de la traduction](#Traduction-des-missions-en-cours:))
- L'outil **Traduction FFXI** les réimplantes dans les DAT anglaise et  permet de corriger les traductions avec une interface facile d'utilisation.

Conçu pour **Horizon XI**, utilisable avec d'autres serveurs ou clients (voir [Autres serveurs](#autres-serveurs-et-clients)).

---

## 1. Installer la traduction (DAT + Pivot)

Les DAT traduits ne remplacent **aucun fichier du jeu**. Ils sont chargés par **XIPivot**, un « overlay » déjà fourni avec Horizon. On peut l'activer et le désactiver à volonté.

1. **Téléchargez** ce dépôt (bouton *Code → Download ZIP*, puis extraire).
2. **Choisissez une version**, et ouvrez son dossier :


| Dossier                           | Contenu                                                                          |
|-----------------------------------|----------------------------------------------------------------------------------|
| `Traduction des zones complètes` | toutes les zones : PNJ, quêtes, missions… (pas les items)                     |
| `Traduction que des missions`     | uniquement les scènes de mission déjà délimitées ; tout le reste en anglais |

```
Chacun contient un dossier **`traduction_fr`** : c'est lui qui sert d'overlay. Les deux versions portent volontairement le même nom, une seule peut donc être installée à la fois.
```

1. **Copiez ce dossier `traduction_fr` entier** dans le dossier des overlays de Pivot :

		 HorizonXI\Game\polplugins\DATs\traduction_fr\L'arborescence doit être conservée. Par exemple :`...\DATs\traduction_fr\ROM2\18\57.DAT` (Norg).Un `57.DAT` posé seul à la racine ne serait pas pris en compte.**Pour changer de version**, remplacez simplement ce dossier par celui de l'autre version.
2. **Activez l'overlay:**  
  Dans le **launcher Horizon:** **Settings > Pivot** : cochez `traduction_fr`.


*Sans le launcher :* ajoutez une ligne dans `HorizonXI\Game\config\pivot\pivot.ini`, section `[overlays]`, en suivant la numérotation existante :

```
[overlays]  
```

0=horizonoverrides  
1=xiview  
2=ffxi-map-dats  
3=traduction_fr5. **Relancez le jeu** : un simple changement de zone ne suffit pas, il faut se déconnecter puis relancer.

**Revenir à l'anglais** : décochez `traduction_fr` dans le menu Pivot, puis relancez le jeu.

>
> ⚠️ **Après une mise à jour d'Horizon**, désactivez la traduction tant que les DAT n'ont pas été régénérés pour la nouvelle version. Pivot remplace le fichier entier : un DAT d'une ancienne version peut afficher des répliques décalées. Le dépôt sera mis à jour, ou vous pouvez les régénérer vous-même avec l'outil (section 3).
>

---

## 2. Ce qui est traduit, et ce qui ne l'est pas

**Traduit** (la majorité du texte) :

- les **dialogues des PNJ**, les **cinématiques** (missions, quêtes) et les messages propres à chaque zone ;
- pour les **zones 0 à 255** du jeu : royaumes de départ, Zilart, Promathia, Aht Urhgan (ToAU), Wings of the Goddess ;
- selon la zone, **90 à 97 % des lignes** sont en français. Ce sont les textes officiels de Square Enix, tels qu'ils existaient à l'arrêt de la VF.

**Pas traduit** (reste en anglais) :

- les **noms d'objets** et d'objets clés. Ils restent en anglais, y compris au milieu d'une phrase française (« … qu'on ne peut ouvrir qu'avec *Sahagin Key*. »). C'est volontaire : le format français de ces champs bloque le client anglais ;
- les **menus**, l'**interface**, les **noms** des PNJ, des monstres et des zones, les **messages de combat** et les messages système généraux ;
- le **contenu sorti après l'arrêt de la VF** (environ 2014), qui n'a pas de traduction officielle. On peut le traduire soi-même avec l'outil ;
- les zones 256 et plus (Adoulin…).
- le contenu spécifique à HorizonXI

**Petites imperfections connues** :

- quand un accord dépend de l'objet (« [vu/vue] »), c'est la première forme qui est gardée ;
- les césures du texte français (aven·tu·rier) sont retirées par sécurité : les mots peuvent donc être coupés autrement en fin de ligne ;
- une ligne dont la VF ne correspond plus à l'anglais actuel (menu modifié depuis 2014, etc.) reste en anglais.
- Parfois le texte sort du cadre de la fenêtre de texte, surement lié au césures retirées.

---

## 3. L'outil « Traduction FFXI »

Il sert à **réimplanter la traduction officiel dans les DAT anglais** (nouvelle version d'Horizon, autre client), à **traduire les lignes restantes** ou à **corriger** une traduction.

### Prérequis et lancement

- **Windows** et **Python 3.8 ou plus récent** ([python.org](https://www.python.org/downloads/)). À l'installation, cochez *« Add python.exe to PATH »*. Rien d'autre à installer.
- Double-cliquez sur **`Lancer_Traduction.bat`**. Une fenêtre noire s'ouvre (laissez-la ouverte), puis l'interface s'affiche dans votre navigateur. Elle n'est accessible que depuis votre PC. Fermez la fenêtre noire pour tout arrêter.
- **Le jeu n'est jamais modifié** : l'outil lit les fichiers du client et écrit uniquement dans votre dossier de travail.

### Réglages (au premier lancement)

Indiquez le dossier du jeu (le dossier d'installation suffit, `FINAL FANTASY XI` est détecté automatiquement) et un dossier de travail.

<img src="captures/reglages.jpg" width="640" alt="Onglet Réglages">

### Menu: Zones :
- **Traiter toutes les zones** aligne la VF officielle sur l'anglais actuel, puis écrit les DAT. Comptez 3 à 7 minutes par zone, soit 15 à 20 heures pour tout faire.
- **On peut arrêter à tout moment** : les zones finies sont gardées, et une relance reprend là où le traitement s'était arrêté. L'option *Arrêt après X h* permet de le faire tourner par tranches.
- **Après une mise à jour du jeu**, seules les zones dont le fichier a changé sont refaites (état *à refaire*).
- **Suivi** : les colonnes *Traitée le* et *DAT le* donnent la date du dernier alignement et de la dernière génération de chaque zone. Un clic sur un en-tête trie le tableau. Une date de DAT **en orange** signale un DAT plus ancien que le fichier du jeu, donc à régénérer. Le détail de chaque opération est noté dans `historique.csv`, dans le dossier de travail.
- **Générer tous les DAT** réécrit les DAT des zones déjà traitées (traduits), par exemple après des corrections. Seules les zones avec des modifications sont réécrites (traductions, missions, mode, version de l'outil). Les autres sont sautées.
- Les DAT sont écrits dans **`<dossier de travail>\overlays\traduction_fr\`** : c'est ce dossier qu'il faut copier dans Pivot (section 1). Le mode choisi dans l'onglet Missions (*Tout traduire* ou *Missions seulement*) détermine laquelle des deux versions vous obtenez.

<img src="captures/zones.jpg" width="700" alt="Onglet Zones">

### Menu: Traduction : relire, corriger, compléter

- L'anglais et le français sont affichés côte à côte. Une pastille indique l'origine de chaque ligne : **SE** (officielle), **SE modifiée**, **Perso** (votre traduction) ou **Anglais**.
- **Filtres** :- *À traduire* : lignes sans VF officielle ;
- *VF refusée* : la VF ne correspond plus à l'anglais actuel ;
- *Lignes techniques* : debug, rien à traduire ;
- recherche par texte, et choix de la zone par son nom.
- Le bloc de messages **commun à toutes les zones** (tablettes mog, Kupo Power…) est masqué par défaut. Une ligne commune se traduit une seule fois, pour toutes les zones.
- **Modifier** : les champs rempli automatiquement du jeu apparaissent sous forme d'étiquettes (*Joueur*, *Objet*, *▸* = attente d'un clic…). Un clic sur une étiquette de la ligne anglaise l'insère dans votre texte. Un texte dont la structure diffère de l'anglais est **refusé**, ce qui évite de casser le jeu.
- Vos traductions sont rangées par texte anglais. Elles survivent donc aux mises à jour d'Horizon, et le texte SE d'origine reste consultable.

<img src="captures/traduction.jpg" width="700" alt="Onglet Traduction : modification d'une réplique">

###

### Menu: Missions : traduire seulement les scénarios

Pour jouer avec seulement les missions en français:

1. Tapez une phrase de la scène, **même approximative** : recopiée d'une vidéo, du log de chat, en anglais ou en français.
2. Cliquez le bon résultat, puis marquez la **première** et la **dernière** ligne de la scène (*Début* / *Fin*), et donnez un nom (ex. « ZM2 - Welcome t'Norg »).
3. Dans *Mode de génération*, choisissez **Missions seulement**, puis cliquez *Générer tous les DAT*.


Les découpes sont sauvegardées automatiquement, et peuvent être **exportées / importées** pour les partager.

<img src="captures/missions_recherche.jpg" width="700" alt="Recherche approximative d'une réplique">

<img src="captures/missions_scene.jpg" width="700" alt="Délimitation d'une scène de mission">

---

## Autres serveurs et clients

L'outil fonctionne avec **tout client FFXI qui contient encore les fichiers de dialogue français**, et avec tout launcher qui utilise **XIPivot** (Ashita ; XIPivot existe aussi pour Windower, voir sa documentation pour l'emplacement des overlays).

- **Les DAT de ce dépôt correspondent au client Horizon** à la date indiquée dans les versions publiées. Pour un autre serveur ou une autre version du client,\*\* traduisez\*\*\*\*-les avec l'outil\*\* (*Réglages* → votre dossier de jeu, puis *Traiter toutes les zones*). Un DAT d'une autre version risque d'afficher des répliques décalées.

---

## Comment ça marche (résumé technique)

- Les textes français officiels sont lus dans les DAT de dialogue encore présents dans le client. Les ID de fichiers viennent de `VTABLE`/`FTABLE` : anglais = 6420 + n° de zone, français = 56285 + n° de zone.
- La VF est **alignée par contenu**, et non par numéro de ligne, sur l'anglais actuel : balises, noms propres, nombres, longueur, ordre. Depuis l'arrêt de la VF, des lignes ont été ajoutées, supprimées ou déplacées.
- Le DAT généré garde **la structure du DAT anglais actuel**, donc les mêmes numéros de messages pour le serveur. Chaque ligne française n'est copiée que si sa structure est compatible : invites, menus, nombre d'options, paramètres, objets. Sinon l'anglais est gardé.

---

## Structure du dépôt

```
Traduction des zones complètes/            
  traduction_fr/          DAT traduits, toutes les zones (à copier dans Pivot)            
Traduction que des missions/            
  traduction_fr/          DAT traduits, missions seulement (à copier dans Pivot)            
Lancer_Traduction.bat     lance l'outil            
outils/                   l'outil (Python, bibliothèque standard uniquement)            
captures/                 images de ce README
```

Le dossier de travail de l'outil (zones traitées, traductions perso, missions, sauvegardes) se trouve là où vous l'avez choisi dans les Réglages.

## Traduction des missions en cours:


| Mission   | Traduit |
|-----------|---------|
| Windurst  |    |
| Bastok    |    |
| Sandy     |    |
| Zilart    |    |
| CoP       |    |
| Whitegate |    |


---

## Mentions

Projet de fans non officiel, sans lien avec Square Enix ni avec l'équipe d'Horizon XI.FINAL FANTASY XI © SQUARE ENIX. Les textes français sont ceux de la traduction officielle de Square Enix.

 
