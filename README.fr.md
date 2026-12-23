[English](README.md) · [Українська](README.uk.md) · [Español](README.es.md) · **Français**

# Sunshine Store

Un magasin d’applications pour Linux basé sur **Arch, Debian, Fedora et openSUSE** (et pour Windows), construit sur le
[gestionnaire de paquets UNI](https://github.com/tak0dan/UNI-pkg-manager). Une seule recherche couvre **les dépôts de votre distribution**
(pacman, apt, dnf ou zypper), l’**AUR** sur Arch, **Flatpak**, **AppImage** et **Snap**, et la même application disponible à plusieurs endroits s’affiche sur une seule carte.
Conçu pour [SunshineOS](https://github.com/tak0dan/SunshineOS), où le Store est le lieu graphique pour parcourir et gérer les applications à travers les différents Sun. Il fonctionne aussi seul sur les distributions Linux prises en charge et sous Windows.

**Version actuelle :** Sunshine Store 0.12.18, avec UNI 0.8.9. Des paquets pour Arch sont disponibles sous les noms `uni-pkg-git` et `sunshine-store-git`.

![Home](screenshots/store-home.png)

**Site web :** [tak0dan.github.io/sunshine-store](https://tak0dan.github.io/sunshine-store/) : essayez les dispositions et les thèmes
et récupérez les commandes d’installation.

## Une interface pour UNI
Sunshine Store dessine ; [**UNI**](https://github.com/tak0dan/UNI-pkg-manager) travaille. Son moteur gère le catalogue et la
recherche, toutes les sources de paquets, les commandes de la file d’attente, l’assistant privilégié, les extensions, les widgets, les profils, les actualités, les icônes et
le magasin en terminal. Le magasin lui-même est la fenêtre : dispositions, thèmes et pages qui montrent ce que propose le moteur (et
l’endroit où se brancheront les futures extensions). Installer le magasin installe d’abord UNI : sur Arch, la construction produit deux
paquets, `uni-pkg-git` et `sunshine-store-git` ; sous Windows, l’installateur met en place UNI puis ajoute la fenêtre.

## Widgets
La page **Widgets** liste ce qu’offre votre bureau et l’active :

| Bureau | Ce que vous pouvez faire |
|---|---|
| KDE Plasma | ajouter des widgets installés au bureau, les retirer, en obtenir d’autres depuis KDE Store |
| Xfce | ajouter des modules au tableau de bord, en installer d’autres depuis les dépôts (les retirer depuis le menu du tableau de bord) |
| GNOME | activer et désactiver les extensions du Shell |
| Windows | installer des programmes de widgets (Rainmeter, TrafficMonitor, PowerToys, ModernFlyouts) et les lancer avec Windows |

![Widgets](screenshots/store-widgets.png)

## Dispositions
Choisissez-en une dans *Réglages → Disposition* ; chaque disposition fonctionne avec chaque thème. Il y en a huit : Modern (par défaut), Classic, Sleek,
Minimalistic, Gaming (accès rapide et un coin avec actualités, tendances et commandes), Magazine, Compact et Dock. Les captures d’écran se trouvent dans le
[README en anglais](README.md#layouts).

## Mondes
Dix-huit thèmes avec leur propre art de fond, formes de cartes, boutons et polices de titres, dans *Réglages → Mondes*. Ils fonctionnent
avec toutes les dispositions. Douze utilisent des illustrations fournies (`src/art/`) ; les six autres dessinent leurs fonds par le code (`src/skins.py`). Les fonds des thèmes de jeux
montrent des personnages, véhicules ou scènes de ces jeux ; une partie des illustrations est générée par IA. Les thèmes de jeux sont non officiels, de simples styles de fans ; toutes les marques appartiennent à leurs propriétaires. De plus belles
polices sont utilisées si elles sont installées (par exemple Rajdhani, Cinzel, Monocraft, Oswald, IM Fell English) ; sinon une
police installée similaire est utilisée. Toutes les captures des thèmes se trouvent dans le [README en anglais](README.md#worlds).

## Dans le terminal
`sunshine-store-tui` (aussi `sunshine-store --tui`, ou `uni store`) est tout le magasin sans fenêtre : catégories,
recherche, installées, mises à jour, file d’attente, extensions, actualités, favoris, profils et réglages. Touches : `/` rechercher, `a` file d’attente,
`i` installer, `f` favori, `u` tout mettre à jour, `q` quitter. Les commandes s’exécutent dans votre terminal : les demandes de mot de passe fonctionnent comme d’habitude.
Sur Arch, le paquet apporte `python-textual` avec lui.

![Terminal: categories](screenshots/tui-explore.png)

## Nouveautés de la 0.12.18
- **Bouton d’annulation.** Après une exécution qui a écrit un script d’annulation, le panneau du terminal le propose sous forme de bouton.

## Nouveautés de la 0.12.17
- **Compatibilité avec UNI 0.8.9.** Le paquet actuel du Store exige UNI 0.8.9 ou plus récent : les étapes de la file d’attente sont vérifiées deux fois et reçoivent un script d’annulation, et la ligne Microsoft Store explique pourquoi elle est indisponible.

## Nouveautés de la 0.12.16
- **Compatibilité avec UNI 0.8.8.** Le paquet actuel du Store exige UNI 0.8.8 ou plus récent.
- **Centres d’intérêt au premier lancement** (jeux, musique, design, études, programmation…) déterminent les étagères que montre la page d’accueil.
- **La commande d’installation est toujours visible** et copiable, et elle change avec la source choisie.
- **Terminal lié.** Un terminal en bas (bascule avec Ctrl+`) exécute chaque installation et suppression, avec une sortie
  en couleur complète et une progression en direct, et répond aux invites saisies dedans. Faites glisser son bord supérieur pour le redimensionner ; la hauteur est mémorisée.
- **Changeur de thèmes.** 20 thèmes de couleur de base dans *Réglages → Apparence*, appliqués instantanément.
  *Créer un thème à partir d’un fond d’écran…* produit une palette à partir de n’importe quelle image. Le contraste du texte est vérifié pour que chaque thème reste lisible.
- **Bouton « Tout mettre à jour »** dans la barre de titre : paquets natifs, sources du bureau et paquets de langages gérés en une seule fois, dans le terminal ci-dessous.
- **Choisissez vos sources.** Dans la recherche, activez n’importe quelle combinaison de sources disponibles ; le choix est mémorisé.
- **Applications et jeux Windows.** Une page *Windows* avec une zone de glisser-déposer exécute un installateur avec Wine (ou Proton via umu-launcher) dans le terminal, un préfixe par programme, puis crée l’entrée de menu.
- Versions associées (`-bin`, `-git`, …) de l’AUR sur chaque page de produit.

L’historique complet des changements jusqu’à la 0.12.15 et avant se trouve dans le [README en anglais](README.md).

## Installation

**Windows 10 / 11** (PowerShell, sans droits d’administrateur) :

```powershell
irm https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.ps1 | iex
```

**Arch Linux et dérivées** : `yay -S sunshine-store` (le paquet AUR est mis à jour à chaque version)

**Debian, Ubuntu, Fedora, openSUSE et dérivées** (relancez-le pour mettre à jour) :

```sh
curl -fsSL https://raw.githubusercontent.com/tak0dan/sunshine-store/main/install.sh | sh
```

L’installation et les mises à jour viennent uniquement des étiquettes de version, ne reviennent jamais d’elles-mêmes à une version plus ancienne et
ne passent à la nouvelle version que lorsqu’elle est prête.

**Vérification des mises à jour.** Hors d’Arch (où votre assistant AUR s’en charge), le magasin cherche une fois par jour une étiquette de
version plus récente et vous prévient ; vous mettez à jour avec le bouton du magasin. C’est un minuteur utilisateur systemd
(`sunshine-store-update.timer`), une entrée de démarrage automatique XDG là où il n’y a pas de systemd, et une tâche planifiée
sous Windows. Il n’installe jamais rien tout seul. Désactivez-le avec le réglage « Rechercher les mises à jour » ou lancez
l’installateur avec `SUNSTORE_NO_UPDATE_CHECK=1` (mémorisé pour les mises à jour suivantes ; `=0` le rétablit).
Sous Linux, retirez-le à la main avec `systemctl --user disable --now sunshine-store-update.timer` ou en supprimant
`~/.config/autostart/sunshine-store-update.desktop`.

**L’installateur Windows comme programme.** `SunshineStoreSetup.exe` installe et met à jour : relancez-le pour mettre à jour,
`--check` ne fait que vérifier, `--repair` réinstalle. Il demande avant de modifier
quoi que ce soit (`--yes --quiet` pour un usage sans surveillance). Il récupère le `install.ps1` de la dernière version, qui installe
Python s’il manque. Le programme **n’est pas signé**, donc Windows SmartScreen vous avertira. Construisez-le
vous-même avec `sh windows/updater/build.sh` (Docker ou Podman).

Après avoir changé des thèmes, des dispositions ou des captures, reconstruisez le site web avec `python3 tools/build-site.py`.
Depuis les sources : installez d’abord [UNI](https://github.com/tak0dan/UNI-pkg-manager), puis `sudo make install` ici.
Développement : clonez UNI à côté de ce dépôt (ou définissez `UNI_PATH`) ; la fenêtre utilise cette copie. Tests : `make test`.

Testé dans des conteneurs propres Debian 13, Fedora et openSUSE Tumbleweed (installation, catalogue, installation et suppression
d’un paquet via l’assistant, et démarrage de la fenêtre sans écran).

Sur Arch, il faut `python-pyqt6`, `polkit` ; recommandés : `libjxl` (icônes des applications des dépôts), `paru` ou `yay` (installations AUR), `flatpak`, `wine` (applications Windows), `pacman-contrib` (nombre de mises à jour),
`archlinux-appstream-data`, `inter-font`, `ttf-cormorant`. Les résultats Snap n’apparaissent que si `snapd` est installé.
Activez l’actualisation du catalogue en arrière-plan : `systemctl --user enable --now uni-catalog.timer` (ou via les Réglages).

## Langue
Le magasin (fenêtre et terminal) est disponible en anglais, ukrainien, espagnol et français. La langue est prise dans les paramètres régionaux du système ;
changez-la dans *Réglages → Comportement → Langue* ou avec la variable `SUNSHINE_STORE_LANG=fr` (`en`, `uk`, `es`, `fr`).
Un texte non traduit s’affiche en anglais.

## Comment fonctionne le catalogue
- **Générations.** Les données des paquets sont écrites par source dans des instantanés que les lecteurs ne voient pas. Publier une génération du catalogue est
  une petite transaction de base de données : une actualisation interrompue ou échouée ne peut donc jamais abîmer le catalogue que vous utilisez. La
  génération précédente est conservée pour un retour en arrière, puis nettoyée.
- **Une source en échec n’est jamais une source vide.** Si un téléchargement échoue, ou si un instantané est suspectement petit, cette source garde
  ses dernières bonnes données et est marquée *périmée* ; les sources saines sont publiées. Les sources inchangées (ETag / Last-Modified / empreinte de la base de données de
  pacman) ne coûtent rien et ne reconstruisent rien. Un coordinateur d’actualisation tourne par utilisateur : l’application et le service systemd
  partagent un verrou, donc ils n’indexent jamais en même temps.
- **Identités et relations.** Chaque paquet appartient à une identité logicielle ; les identités sont reliées par des relations typées
  (`client_for`, `integration_for`, `fork_of`) trouvées à partir des noms de paquets, des descriptions et, en option, des données de forks GitHub
  (en cache, au plus 25 requêtes d’API par actualisation ; définissez `GITHUB_TOKEN` pour relever la limite). Chaque lien a une confiance et ses
  preuves, visibles en infobulle. Le catalogue principal ne dépend jamais de cet enrichissement.
- **Vos corrections.** Ajoutez `~/.config/sunshine-store/identities.json` pour ajouter des alias ou des relations, ou pour masquer une relation erronée :
  `{"aliases": {"discord": ["my-discord-build"]}, "relations": [{"src": "oxycode", "dst": "discord", "kind": "client_for"}], "deny": [{"src": "x", "dst": "y"}]}`.
  Le graphe des identités est reconstruit automatiquement après chaque modification.
- **La mise à niveau** conserve votre catalogue existant : il est migré sur place et reste consultable pendant la construction du nouvel index.

## Ligne de commande
La ligne de commande est celle d’UNI : `uni catalog refresh | status | search`, `uni addons`, `uni widgets`, `uni profile`, `uni news`,
`uni update`, `uni queue` (`sunstore`, `uni cli` et `uni-cli` sont le même programme). Voir le [README d’UNI](https://github.com/tak0dan/UNI-pkg-manager).

## « Cannot read ... (permissions) »
Un paquet construit dans un dossier dont les droits par défaut (ACL) excluent les autres utilisateurs peut installer des fichiers que seul root
peut lire. Le magasin nomme ces fichiers au démarrage, avec le paquet auquel ils appartiennent et la commande qui les ouvre ; il ne
modifie jamais rien lui-même. Nos propres paquets et installateurs définissent des droits lisibles.

## Licence
GPL-3.0-or-later. Voir [LICENSE](LICENSE). Cela couvre le code. **Les images et graphiques inclus ne sont pas couverts par la GPL**
([SunshineOS Image License](src/art/NOTICE)) : usage personnel non lucratif, plateformes de logiciels libres qui ne gagnent pas d’argent
et forks sous licence GPL-3.0 ou AGPL-3.0 ; lisez la licence pour les conditions. Le matériel tiers conserve les droits de ses propriétaires.

L’interface est du code original de ce projet. Sa disposition reprend les idées générales communes aux magasins d’applications comme GNOME
Software et KDE Discover (un sélecteur de vues, des tuiles de catégories, des cartes d’applications), et les noms des catégories viennent de la
spécification des menus de bureau de freedesktop.org. Aucun code source ni graphisme de ces programmes n’est inclus.
