# colis-tui

Application **TUI** (terminal) de suivi de colis pour **Colissimo**, **Chronopost France**, **Mondial Relay**, **Vinted Go** et **DPD France**.

- Zéro dépendance (Python ≥ 3.11, bibliothèque standard uniquement : `curses`, `urllib`, `tomllib`).
- Tu saisis tes colis dans un **fichier de config** (TOML ou JSON), ou directement dans l'appli / en ligne de commande.
- Suivi **détaillé** : historique complet des étapes, avec les **N dernières étapes surlignées** (3 par défaut).
- Fonctionne aussi en **CLI ponctuel** (`--once`, `track ...`) — pratique pour un cron ou une notification.

## Installation

```bash
pipx install .          # ou: pip install .
# puis lance simplement:
colis-tui
```

Depuis les sources sans installation :

```bash
python3 -m colis_tui --demo      # démo hors-ligne
python3 -m colis_tui             # TUI
```

## Configuration

Le fichier de config est cherché dans cet ordre :

1. `--config CHEMIN`
2. variable d'environnement `COLIS_TUI_CONFIG`
3. `./colis-tui.toml` (puis `colis-tui.json`, `config.toml`, `config.json`) dans le dossier courant
4. `~/.config/colis-tui/config.toml`

Exemple (voir aussi [examples/config.example.toml](examples/config.example.toml)) :

```toml
[settings]
refresh_seconds = 300   # rafraîchissement auto dans la TUI (0 = désactivé)
last_events = 3         # nombre de dernières étapes surlignées
timeout = 15

[[parcels]]
label = "Vinted — robe bleue"
carrier = "vinted_go"     # auto | colissimo | chronopost | mondial_relay | vinted_go
number = "6A12345678901"

[[parcels]]
label = "Colis point relais"
carrier = "mondial_relay"
number = "12345678"       # 8 chiffres
cp = "75001"              # code postal du destinataire : OBLIGATOIRE pour Mondial Relay
```

Gestion de la config en ligne de commande :

```bash
colis-tui add --number 6A12345678901 --carrier vinted_go --label "Vinted — robe"
colis-tui add --number 12345678 --carrier mondial_relay --cp 75001
colis-tui list
colis-tui rm 0
```

## Notifications ntfy

À chaque **nouvelle étape** d'un colis, l'appli envoie une notification [ntfy](https://ntfy.sh) sur ton serveur (LAN, sans login) :

```toml
[notifications]
enabled = true
url = "http://192.168.86.31:8086"   # serveur ntfy
topic = "colis"                     # sujet ; ou url complète avec topic dans `url`
priority = "default"                # min|low|default|high|urgent
# token = "tk_..."                  # optionnel (Bearer) si auth activée côté serveur
```

- L'état vu/non-vu est mémo dans `state.json` à côté du fichier de config : au premier lancement, les étapes existantes servent de baseline (pas de spam) ; seules les **nouvelles** étapes notifient ensuite (`notify_on_first_run = true` pour changer ça).
- Notifications actives dans la **TUI** (à chaque rafraîchissement) et en **`--once`** — idéal en cron :
  ```cron
  */15 * * * * colis-tui --once
  ```
  puis lis les notifs sur `http://192.168.86.31:8086/colis` ou l'app ntfy (sujet `colis`).
- `--no-notify` désactive les notifications pour une exécution.

## Utilisation

### TUI (par défaut)

```bash
colis-tui
```

| Touche | Action |
|---|---|
| `↑`/`↓` ou `j`/`k` | choisir un colis |
| `r` / `R` | rafraîchir le colis / tous les colis |
| `h` | bascule « dernières étapes seulement » ↔ « historique complet » (les N dernières restent surlignées) |
| `a` | ajouter un colis (libellé, transporteur, n°, code postal) |
| `d` | supprimer le colis sélectionné (du fichier de config) |
| `g` / `G` | début / fin de liste |
| `q` | quitter |

La colonne de gauche liste les colis avec leur dernier statut ; le panneau de droite affiche le détail : statut courant, livraison estimée, lien de suivi, et la chronologie des événements (les 3 dernières étapes apparaissent en vidéo inverse).

### CLI ponctuel

```bash
colis-tui --once                 # rapport de tous les colis, puis quitte
colis-tui --once --all           # historique complet
colis-tui --once --last 5        # surligne les 5 dernières étapes
colis-tui track 6A12345678901 --carrier colissimo --last 3
colis-tui track 12345678 --carrier mondial_relay --cp 75001
colis-tui --demo --once          # démo hors-ligne avec données d'exemple
```

Exemple de sortie `--once` :

```
📦 Vinted — robe bleue   [colissimo]  6A12345678901
   statut : ✅ livré — Votre colis est livré à l'adresse indiquée.
   3 dernière(s) étape(s) sur 5 :
   » 30/11 07:45  Votre colis est en cours d'acheminement. — Hub Roissy
   » 01/12 08:30  Votre colis est dans le site de livraison qui dessert votre adresse.
   » 01/12 11:05  Votre colis est livré à l'adresse indiquée. — Paris 75001
   … 2 étape(s) plus ancienne(s) (--all pour tout afficher)
   lien : https://www.laposte.fr/outils/suivre-vos-envois?code=6A12345678901
```

Code de sortie : `0` si au moins un suivi a réussi, `1` sinon (utile en cron).

## Transporteurs

| Transporteur | Comment ça marche | Remarques |
|---|---|---|
| **Colissimo** | endpoint public de suivi unifié de laposte.fr (`/ssu/sun/back/suivi-unifie/{n°}`), sans compte ni clé | endpoint non officiel, peut changer sans préavis |
| **Chronopost France** | même endpoint La Poste Groupe (produit `chronopost`) | idem |
| **Mondial Relay** | endpoint JSON public du nouveau site (`/_mvc/fr-FR/SuiviExpedition/RechercherJsonResponsive`, n° + **code postal du destinataire**), avec repli sur l'ancienne page `mr_suivi.aspx` | le champ `cp` est obligatoire ; un mauvais CP renvoie la même erreur qu'un numéro inconnu |
| **Vinted Go** | délègue au transporteur réel d'après le format du n° (Colissimo / Chronopost / Mondial Relay) + lien vers vintedgo.com | colle le n° de suivi affiché dans la conversation Vinted |
| **DPD France** | endpoint « suivi unifié » La Poste Groupe (même groupe que DPD/Geopost) puis repli sur `https://trace.dpd.fr/fr/trace/{n°}` (HTML `ligneTableTrace`) | n° à 14 chiffres. Depuis 2026, le suivi public DPD est derrière Cloudflare (challenge JS navigateur) : en direct, l'appli essaie quand même, et si c'est bloqué elle affiche les 3 liens à ouvrir dans un navigateur (`trace.dpd.fr/...`, `my.dpd.fr/...`, `dpdgroup.com/.../my-parcels/search?parcelNumber=...`) |
| `carrier = "auto"` | détection automatique du transporteur d'après le format du numéro | 8 chiffres → Mondial Relay, 14 chiffres → DPD, 13 caractères / S10 `…FR` → Colissimo, etc. |

Aucun compte, mot de passe ou clé API n'est requis.

## Développement

```bash
git clone <ce dépôt>
cd colis-tui
python3 -m unittest discover -s tests -v   # 26 tests (parsers, config, détection, CLI démo)
python3 -m colis_tui --demo                 # TUI de démo hors-ligne
```

Arborescence :

```
colis_tui/
  cli.py            # argparse : TUI, --once, track, add, list, rm
  tui.py            # interface curses (2 panneaux, surlignage, ajout/suppression)
  config.py         # chargement TOML/JSON, ajout/suppression de colis
  carriers/         # laposte.py (colissimo+chronopost), mondial.py, vinted.py
  detect.py         # détection du transporteur depuis le n°
  report.py         # rendu texte (les N dernières étapes marquées »)
  demo.py           # données de démo hors-ligne
tests/              # tests unitaires avec fixtures
```

## Limites

- Les endpoints des transporteurs sont des endpoints publics **non officiels** : ils peuvent évoluer ; en cas d'erreur, le message affiché dans l'appli indique la cause (403/429, numéro inconnu, CP manquant…).
- La Poste peut refuser les requêtes venant d'IP de datacenter (403) ; depuis une connexion domestique ça passe.
- Mondial Relay exige le code postal du destinataire à chaque consultation (un mauvais CP est traité comme un numéro inconnu).
