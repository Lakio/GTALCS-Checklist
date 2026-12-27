# GTA Liberty City Stories Checklist

Checklist 100 % de **Grand Theft Auto: Liberty City Stories** (PlayStation 2, version européenne SLES-54135), jouée dans l'émulateur [PCSX2](https://pcsx2.net/).

**[⬇ Télécharger GTALCS_Checklist.exe](https://github.com/Lakio/GTALCS-Checklist/releases/latest/download/GTALCS_Checklist.exe)**. C'est un fichier unique qui fonctionne sans Python. Toutes les versions sont sur la [page des releases](https://github.com/Lakio/GTALCS-Checklist/releases). Le launcher [GTA Checklist](https://github.com/Lakio/GTA-Checklist-Launcher) peut aussi la télécharger et la mettre à jour.

## Ce qu'elle suit

Le 100 % de LCS compte 171 points de progression. L'appli suit chacun d'eux :

- les 70 missions de l'histoire, rangées par île puis par donneur (Vincenzo, Ma Cipriani, JD O'Toole, Salvatore, Maria, Ray, Donald Love, Ned Burner, Toshiko) ;
- les 43 missions annexes : taxi, ambulancier, justicier, pompier, Trash Dash, livraisons de pizzas et de nouilles, les 6 courses de rue, les radiocommandés, les 10 circuits de Bumps & Grinds, les Avenging Angels de chaque île et les autres défis (Car Salesman, Bike Salesman, Scrapyard Challenge, Slash TV…) ;
- les 100 paquets cachés, avec leurs coordonnées. Chaque tranche de 10 paquets compte pour un point ;
- les 20 saccages, avec ce qu'il faut faire ;
- les 26 sauts uniques, et le point bonus quand ils sont tous réussis ;
- les 16 voitures du « Car-azy Car Give Away » de Love Media.

Le pourcentage affiché est calculé comme dans le jeu.

Les missions, les paquets, les saccages, les sauts et leurs positions sont lus dans **ta propre image disque** (fichier `.iso` de la version européenne). L'appli ne fournit ni l'image disque ni aucune donnée du jeu.

## Lecture du jeu

- **Partie en cours** : quand LCS tourne dans PCSX2, l'appli lit la progression, l'argent et ta position dans la mémoire de l'émulateur. Elle lit seulement, elle n'écrit jamais dans le jeu.
- **Sauvegardes** : sinon, elle lit les sauvegardes des cartes mémoire de PCSX2 de type **dossier** (dans `Documents\PCSX2\memcards`). La plus récente est lue par défaut ; **Fichier → Sauvegarde lue** permet d'en choisir une autre, et **Fichier → Ouvrir un fichier de sauvegarde** d'en lire une rangée ailleurs.

Les cartes mémoire de type « fichier » (`Mcd001.ps2`) ne sont pas lues : dans PCSX2, crée une carte de type dossier pour LCS (**Paramètres → Cartes mémoire → Créer**).

## La carte

Liberty City de LCS a le même plan que celle de GTA III. Si GTA III (PC) est installé, ou si la checklist de GTA III a déjà fabriqué sa carte, l'appli s'en sert comme fond. Sinon, la carte reste un fond uni quadrillé, et les points restent à leur place. **Fichier → Fond de carte** permet d'en choisir un autre (image carrée qui couvre le monde de -2000 à 2000).

La carte place les paquets, les saccages, le départ des sauts uniques et le garage de Love Media, et indique les trois choses à faire les plus proches de toi. Quand PCSX2 est lancé, ta position est suivie en direct ; coche **Suivre ma position** pour que la carte te suive. Sans PCSX2, c'est l'endroit de la sauvegarde qui sert, ou les coordonnées que tu tapes dans **Ma position**.

Un clic sur un élément de la liste le montre sur la carte. Une coche manuelle remplace la détection automatique ; clic droit pour revenir à la détection.

## Lancer depuis les sources

`Lancer.bat` installe les dépendances (Python 3.10+, PySide6, Pillow) puis lance l'appli. `build_exe.bat` construit `dist\GTALCS_Checklist.exe`.

Les réglages et les coches sont dans `%APPDATA%\GTALCS_Checklist`.
