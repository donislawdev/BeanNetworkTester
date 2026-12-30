<p align="center">
  <a href="README.md">English</a> | <a href="README.zh-Hans.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.de.md">Deutsch</a> | <a href="README.ko.md">한국어</a> | <b>Français</b> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a>
</p>

# Bean Network Tester 🫘 - simulateur de mauvaises conditions réseau avec outils réseau + MCP
<p align="center">
  <b>Suivez-moi :</b>
  &nbsp
  <a href="https://discord.gg/bDTu8HX"><img src="https://cdn.simpleicons.org/discord/5865F2" alt="Discord" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://facebook.com/donislawdev"><img src="https://cdn.simpleicons.org/facebook/0866FF" alt="Facebook" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://x.com/donislawdev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/x/FFFFFF"><img src="https://cdn.simpleicons.org/x/000000" alt="X (Twitter)" height="26" align="absmiddle"></picture></a>
  &nbsp
  <a href="https://bsky.app/profile/donislawdev.bsky.social"><img src="https://cdn.simpleicons.org/bluesky/0285FF" alt="Bluesky" height="26" align="absmiddle"></a>
  &nbsp
 <a href="https://store.steampowered.com/developer/DonislawDev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/steam/FFFFFF"><img src="https://cdn.simpleicons.org/steam/000000" alt="Steam" height="26" align="absmiddle"></picture></a>
</p>

[![CI](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml/badge.svg)](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/donislawdev/BeanNetworkTester?sort=semver)](https://github.com/donislawdev/BeanNetworkTester/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/donislawdev/BeanNetworkTester/total)](https://github.com/donislawdev/BeanNetworkTester/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/donislawdev/BeanNetworkTester/badge)](https://scorecard.dev/viewer/?uri=github.com/donislawdev/BeanNetworkTester)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/14154/badge)](https://www.bestpractices.dev/projects/14154)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624)

**Bean Network Tester** est un outil pour les testeurs et les développeurs : il permet de vérifier
comment votre application se comporte sur une mauvaise connexion. Comme Clumsy ou NetLimiter, il
vous laisse dégrader le réseau volontairement - ajouter du ping, abandonner des paquets, plafonner
le débit, couper des connexions, et plus encore. Il fonctionne en interceptant le trafic grâce au
pilote **[WinDivert](https://www.reqrypt.org/windivert.html)** (via
**[PyDivert](https://github.com/ffalcinelli/pydivert)**), et propose à la fois une interface
fenêtrée claire, avec des infobulles, et un mode ligne de commande pour la CI.

⭐ **S'il vous a fait gagner du temps, laissez une étoile.** C'est ainsi que le prochain testeur qui
en a besoin apprendra qu'il existe.

**Ce qu'il sait faire**

- **Ajouter de la latence et de la gigue** - un délai fixe ou aléatoire, plus des pics occasionnels.
- **Abandonner, corrompre ou dupliquer des paquets** - la perte peut arriver par rafales, comme
  une vraie liaison sans fil qui défaille.
- **Plafonner le débit en téléchargement et en envoi** - limitez à un nombre fixe de KB/s, avec un
  tampon qui ajoute un délai de file d'attente avant de commencer à abandonner des paquets.
- **Couper des connexions** - réinitialisations TCP, liaison morte, ou nouvelles connexions qui
  ne s'établissent jamais.
- **Faire osciller la liaison** - des coupures qui vont et viennent.
- **Casser le chemin, pas seulement les paquets** - un trou noir MTU, des délais d'inactivité
  façon NAT et un NAT qui ne laisse entrer que les réponses.
- **Bloquer des ports ou des IP** - un petit pare-feu intégré, plus le mode LAN (sans Internet) et
  le mode Internet seul (sans réseau local).
- **Choisir ce qui est visé** - une ou plusieurs applications (par nom de processus ou PID), des IP
  et des ports distants, ou une seule famille d'adresses. Sans choix, tout l'ordinateur est concerné.
- **Réseaux prêts à l'emploi, et les vôtres** - modem 56k, Wi-Fi de café, satellite, Wi-Fi en avion et
  plus encore.
- **Exécuter des scénarios scriptés** - des étapes minutées qui modifient le réseau toutes seules.
- **Programmer la limite de débit** - une chronologie répétée de débits, sans écrire de scénario.
- **Reproductible grâce à une graine** - rejouez exactement la même perte et la même gigue
  aléatoires.
- **Transmettre un bug** - un rapport avec tous les réglages, les compteurs et la ligne de commande
  qui refait l'exécution.
- **Observer en direct** - graphique, compteurs, tableau des connexions avec recherche et liste des
  événements.
- **Exporter en CSV** - les compteurs, le débit au fil du temps, les événements et le tableau des
  connexions.
- **Mode ligne de commande** - scriptable pour la CI, avec des codes de sortie et une sortie JSON.
- **Dans les tests** - une fixture pytest et une fixture Playwright Test ralentissent le vrai
  réseau pendant un test, en visant un serveur.
- **Avec votre assistant IA** - Claude, Codex, Copilot dans VS Code et d'autres applications
  d'assistant peuvent planifier un test avec vous et le lancer, une fois activé dans Paramètres.
- **Des outils réseau dans la même fenêtre** - un ping continu avec graphique, gigue et perte de
  paquets, un scanner de ports TCP et UDP, une vérification du NAT et du TURN pour les appels,
  chaque socket de cet ordinateur avec le programme qui le tient, une vérification des ports
  locaux libres, l'état de chaque connexion TCP et les cartes réseau.
- **Pour le réseau de la maison et les jeux** - les appareils de votre réseau, l'endroit où une
  connexion en panne se coupe (cet ordinateur, le routeur, le fournisseur ou le serveur), de combien
  tout ralentit pendant que quelqu'un télécharge, et lequel de plusieurs serveurs de jeu répond le
  mieux d'ici.
- **Aucune télémétrie** - le programme n'envoie rien de lui-même.

<p align="center">
  <img src="docs/demo.gif" alt="Bean Network Tester ajoutant du lag et de la perte de paquets à un ping en direct" width="820">
</p>

<p align="center">
  <a href="https://github.com/donislawdev/BeanNetworkTester"><img src="docs/star.gif" alt="Il vous plaît ? Mettez une étoile à Bean Network Tester sur GitHub" width="820"></a>
</p>

**Table des matières**

- [Démarrage rapide (3 étapes)](#démarrage-rapide-3-étapes)
- [Langue](#langue)
- [Prérequis](#prérequis)
- [La fenêtre](#la-fenêtre)
- [Toutes les options expliquées](#toutes-les-options-expliquées)
- [Syntaxe des filtres (processus / IP / port)](#syntaxe-des-filtres-processus--ip--port)
- [Statistiques (ce que signifient les compteurs)](#statistiques-ce-que-signifient-les-compteurs)
- [Fichier de configuration](#fichier-de-configuration)
- [Mode ligne de commande (CLI)](#mode-ligne-de-commande-cli)
- [Assistants IA (MCP)](#assistants-ia-mcp)
- [Colonnes de la page Connexions](#colonnes-de-la-page-connexions)
- [Exports CSV](#exports-csv)
- [Format du fichier de scénario](#format-du-fichier-de-scénario)
- [Recettes CI/CD](#recettes-cicd)
- [Construire un .exe](#construire-un-exe)
- [Pièges à connaître (à lire avant de signaler un
  bug)](#pièges-à-connaître-à-lire-avant-de-signaler-un-bug)
- [Tests](#tests)
- [Organisation du projet](#organisation-du-projet)
- [Fonctionnement (en bref)](#fonctionnement-en-bref)
- [Remarques et limitations](#remarques-et-limitations)
- [Articles sur Bean Network Tester](#articles-sur-bean-network-tester)
- [Contribuer](#contribuer)
- [Soutenir le projet](#soutenir-le-projet)
- [Auteur](#auteur)
- [Licence](#licence)
- [Composants tiers](#composants-tiers)
- [Vie privée : aucune télémétrie](#vie-privée--aucune-télémétrie)
- [À propos de SmartScreen et des antivirus](#à-propos-de-smartscreen-et-des-antivirus)

## Démarrage rapide (3 étapes)

1. Téléchargez `BeanNetworkTester` : le **zip** s'exécute sans rien installer, le **`.msi`**
   l'installe pour tous les utilisateurs de l'ordinateur, dans le `PATH` et dans le menu Démarrer
   (il demande les droits d'administrateur). Ou construisez-le vous-même :
   `pyinstaller --noconfirm BeanNetworkTester.spec`.
2. Lancez `BeanNetworkTester.exe` - le programme **demande lui-même les droits d'administrateur**
   (WinDivert en a besoin). Depuis le dépôt : `python bean_network_tester.py`.
3. Cliquez sur un réseau, par exemple *Réseau 3G*, puis sur **Démarrer la session**. **Arrêter la
   session** vous rend votre réseau normal.

Le **même fichier** exécute le mode texte : `BeanNetworkTester.exe --simulate --loss 10 --duration 5`.

Tant que vous n'avez pas choisi un programme dans l'onglet **Cible**, une session touche tous les
programmes de cet ordinateur. La barre du haut dit toujours ce que fait la session, et à qui.
Pointez un champ pour lire ce qu'il fait, ou appuyez sur `F1` pour l'aide de la page.

> Choisir un réseau ne fait que remplir les valeurs. Rien ne change avant **Démarrer la session**. Sans les droits
> d'administrateur, le pilote WinDivert ne se chargera pas.

Vous cherchez une tâche précise plutôt que le manuel complet ci-dessous ? Les
[guides du site web](https://beannetworktester.donislawdev.com/fr/) expliquent pas à pas la perte de
paquets, la latence, les limites de débit, comment viser une seule application et comment tester
sans Internet, chacun avec les valeurs qui valent la peine d'être essayées et la commande qui les
applique. Deux autres guides montrent comment trouver quel programme occupe un port, et quoi
utiliser à la place de `tc netem` ou de Network Link Conditioner. Les guides sont rédigés en 22
langues, de l'anglais et du polonais à l'arabe et au vietnamien.

## Langue

La fenêtre parle **19 langues** : anglais, allemand, chinois (simplifié et traditionnel), coréen,
espagnol, français, indonésien, italien, japonais, néerlandais, polonais, portugais du Brésil,
roumain, russe, tchèque, turc, ukrainien et vietnamien. Tant que vous n'avez pas choisi de langue,
le programme démarre dans la langue de votre système s'il la connaît, et sinon en anglais. La liste
**Langue** des **Paramètres** la change aussitôt, pendant une session aussi, et votre choix est
mémorisé.

Chaque langue est un fichier, **`lang/<code>.json`**. Au démarrage, l'application **analyse le
dossier `lang/`** et propose toutes les langues qu'elle y trouve.

**Tout** dans la fenêtre est traduit, jusqu'au journal et aux messages d'erreur. Le code n'utilise
que des **clés** (par ex. `win.bar.start`) et le texte provient du fichier de langue. Lorsqu'une clé
manque dans la langue choisie, l'anglais est utilisé, et en dernier recours la clé elle-même. (La
ligne de commande - CLI - est **toujours en anglais**, quelle que soit la langue du système et de
l'interface.)

**Ajouter une nouvelle langue** ne demande aucune modification du code : copiez `lang/en.json` vers
par exemple `lang/sv.json`, traduisez les valeurs et renseignez l'en-tête
`"_meta": {"code": "sv", "name": "Svenska"}` - la langue apparaît dans la liste après un
redémarrage. Un fichier de langue endommagé n'est pas utilisé et ne fait pas planter l'application :
quand vous choisissez cette langue, la fenêtre le signale et garde la langue actuelle.

## Prérequis

- Windows 10/11 (64 bits)
- Droits d'administrateur
- Depuis les sources : Python 3.10+ avec `pydivert` (capture du trafic) et `psutil` (solution de repli,
  voir plus bas), et `PySide6-Essentials` (Qt) pour la fenêtre. Les téléchargements contiennent tout.

```bash
pip install --require-hashes -r requirements.txt -r requirements-gui.txt
python bean_network_tester.py
```

La ligne de commande n'a pas besoin de Qt : sans la fenêtre, `requirements.txt` suffit.

L'installation depuis les sources fonctionne avec Python 3.10 et les versions plus récentes. La CI
teste et construit **uniquement avec la version 3.15** - c'est la version avec laquelle le `.exe`
publié est figé, les versions plus anciennes sont donc prises en charge mais pas revalidées à
chaque commit.

Sous Windows, Python 3.10 à 3.12 mesurent le temps par pas de 15,6 ms. Chaque paquet est daté par
cette horloge : la latence, la gigue et les limites de débit plus fines qu'un pas sont donc
arrondies à des pas entiers, et `--doctor` vous en avertit. Python 3.13 et les versions plus
récentes, ainsi que le `.exe`, mesurent en microsecondes.

`psutil` est installé avec l'outil mais ce n'est pas lui qui fait fonctionner le ciblage de processus
sous Windows. Là-bas, la table des sockets et les noms de processus viennent directement du système,
et le ciblage continue de fonctionner même si `psutil` est entièrement retiré (mesuré : 310 ports
associés, 37 noms sur 37 résolus). C'est la solution de repli pour tout le reste, et c'est ainsi que
les tests du moteur s'exécutent sous Linux sans aucun pilote.

### Image Docker

Depuis la 1.1.0, chaque version stable est aussi une image de conteneur,
`ghcr.io/donislawdev/beannetworktester`, étiquetée avec sa version et `latest`. Les versions
candidates n'en ont pas. C'est le paquet Linux, inchangé, sur Ubuntu 24.04, pour x86_64.
Elle ne contient que la ligne de commande : la fenêtre n'y est pas, et
sans argument l'image affiche `--help`.

Une capture a besoin de trois capacités en plus de celles de Docker par défaut, et pas de
`--privileged`. Pour ralentir le trafic d'un conteneur nommé `api` vers une adresse :

```bash
docker run --rm --network container:api --cap-add BPF --cap-add PERFMON --cap-add NET_ADMIN \
  ghcr.io/donislawdev/beannetworktester:1.3.0 --dst-ip 203.0.113.10 --latency 100 --duration 60
```

La même chose dans Docker Compose, à côté du service qu'elle ralentit. Sans `--dst-ip` ni
`--dst-port`, comme ici, tout le trafic de ce service est ralenti :

```yaml
services:
  api:
    image: your-api-image
  slow-network:
    image: ghcr.io/donislawdev/beannetworktester:1.3.0
    network_mode: "service:api"
    cap_add: [BPF, PERFMON, NET_ADMIN]
    command: ["--latency", "200", "--loss", "2", "--duration", "300"]
```

- **Quel trafic elle atteint.** `--network container:<nom>` (dans Compose `network_mode:
  "service:<nom>"`) place le programme dans le réseau de ce conteneur. Il atteint chaque programme
  de ce réseau, y compris un autre conteneur démarré dedans de la même façon, et jamais l'hôte ni
  les conteneurs qui ont leur propre réseau. `--dst-ip`, `--dst-port` et `--target` le
  restreignent.
- **Un programme de ce conteneur.** `--target <nom>` demande aussi `--pid container:<nom>`. Sans
  cela, le programme ne voit aucun processus de l'autre conteneur et dit qu'il ne ralentit rien.
- **Un programme de l'hôte Linux lui-même.** Avec `--network host --pid host`, et en plus
  `--cap-add SYS_PTRACE --security-opt apparmor=unconfined` : sans les deux, la lecture des
  connexions d'un programme hors du conteneur est refusée (mesuré sous Ubuntu 26.04). Avec
  `--network host`, la session change le trafic de l'hôte lui-même : gardez-la étroite
  (`--target`, `--dst-ip`, `--dst-port`) et courte (`--duration`).
- **Docker Desktop sous Windows et macOS.** Les conteneurs tournent dans la machine virtuelle
  propre à Docker. L'image change le trafic des conteneurs, jamais celui des programmes Windows ou
  macOS. Pour un programme Windows, utilisez la version Windows.
- **Puce Apple et autres machines arm64.** L'image est x86_64, Docker l'exécute donc là en
  émulation, et une capture peut ne pas fonctionner. Mesuré sur un Mac M2 avec l'émulation QEMU de
  Colima : l'image démarre et `--simulate` fonctionne, mais une capture s'arrête aussitôt avec
  `Function not implemented`.
- **Fichiers.** Montez un dossier sur `/work` (`-v "$PWD:/work"`) pour `--log-conns`,
  `--repro-out`, des fichiers CSV ou un fichier `--scenario`. Ils appartiennent à root.
- **Arrêt.** `docker stop` termine la session proprement (code de sortie 143) et le trafic
  redevient normal aussitôt. Après `docker kill`, il circule de nouveau en 3 secondes environ.

Le guide avec toutes les mesures : [Simuler la latence réseau dans
Docker](https://beannetworktester.donislawdev.com/fr/latence-reseau-docker/). Pour vérifier une
image téléchargée :

```bash
gh attestation verify oci://ghcr.io/donislawdev/beannetworktester:1.3.0 --owner donislawdev --predicate-type https://slsa.dev/provenance/v1
```

### Dans les tests : pytest et Playwright

Depuis la 1.1.0, chaque version stable est aussi un paquet Python et un paquet npm, tous deux
nommés `beannetworktester`, pour les tests qui ont besoin d'un réseau lent, avec pertes ou coupé.
Chacun contient le programme de la version pour Windows x64 et Linux x64, et le lance pour un test :
visant un serveur ou le processus du test lui-même, jamais toute la machine, et arrêté à la fin du
test.

```python
# pip install beannetworktester
def test_checkout_survives_a_slow_api(bad_network):
    bad_network(server="http://localhost:8000", latency=300, loss=2)
    ...
```

```js
// npm install --save-dev beannetworktester
import { test, expect } from 'beannetworktester/playwright';

test('the spinner shows on a slow network', async ({ page, badNetwork }) => {
  await badNetwork({ server: 'http://localhost:3000', latency: 800 });
  await page.goto('http://localhost:3000');
});
```

- Les réglages sont les options de ce programme, sous leur nom, comme `latency`, `jitter`,
  `loss` et `preset`.
- Modifier le réseau demande les droits d'administrateur sous Windows, et root ou `sudo` sans
  mot de passe sous Linux. Les runners Windows et Ubuntu de GitHub les ont.
- Playwright seul peut mettre une page hors ligne ou ralentir Chromium. Ceci agit sur le
  réseau lui-même, donc Chromium, Firefox et WebKit sont ralentis de la même façon, WebSockets
  compris.
- Une seule session tourne à la fois sur une machine, donc les workers de test en parallèle
  s'attendent.

La page de chaque paquet explique le reste : [PyPI](https://pypi.org/project/beannetworktester/) et
[npm](https://www.npmjs.com/package/beannetworktester).

## La fenêtre

<p align="center">
  <img src="docs/window-simulation.png" alt="La page Simulation : des réseaux prêts à l'emploi, les valeurs du lien et la liste de ce que fera la session" width="820">
</p>

Les images montrent la fenêtre en anglais. Le panneau de gauche mène aux pages. La barre du haut est la
même partout : elle dit si une session est en cours, ce qu'elle fait et à quels programmes, et elle
contient **Démarrer la session**, **Arrêter la session** et **Appliquer les changements**.

| Page | À quoi elle sert |
|---|---|
| **Simulation** | Choisir le réseau à imiter et ce qui est touché |
| **En direct** | Ce qui arrive en ce moment à votre trafic, les événements et les détails de la session |
| **Connexions** | Chaque connexion passée par le programme, avec ce qu'elle a perdu |
| **Outils** | Ping, scan de ports, sockets ouverts et dix autres, sans session aussi |
| **Paramètres** | Thème, tailles, langue, raccourcis clavier et assistants IA |
| **À propos** | Version, licences et le dossier avec vos fichiers |

`F1` explique la page où vous êtes, et en pointant un champ vous lisez à quoi il sert. La flèche en haut
du panneau, ou `Ctrl+B`, le replie pour ne laisser que les icônes quand vous voulez plus de place.

### Simulation

1. **Réseau** - cliquez sur une carte, par exemple *LTE / 4G* ou *Wi-Fi faible*, et elle remplit en
   dessous la vitesse, la latence, la perte et le reste. Changez ce que vous voulez pour faire le
   vôtre. **Tous les réseaux** ouvre la liste complète avec une recherche. L'étoile d'un réseau le
   garde en haut.
2. **Cible** - choisissez les programmes, les serveurs ou les types de trafic à toucher. Tant que
   cet onglet est vide, une session touche **tous les programmes de cet ordinateur**.
3. **Blocage et NAT** - coupez Internet, le réseau local, des adresses ou des ports, et choisissez
   comment le routeur traite les connexions.
4. **Session** - la durée de la session, la graine qui répète les mêmes pertes aléatoires et un
   fichier de scénario qui change le réseau étape par étape.

Le panneau de droite énumère avec des mots tout ce que vous avez réglé. La croix à côté d'une ligne
annule ce réglage, et **Tout effacer** les annule tous (vous pouvez les récupérer). Dans une fenêtre
étroite, cette liste est un onglet nommé **Résumé**.

**Enregistrer...** garde les valeurs du lien sous un nom à vous. **Fichier de paramètres** enregistre ou
charge *tous* les paramètres, de tous les onglets. Le champ de recherche en haut trouve un réseau ou un
réglage par son nom ou par son option de ligne de commande, comme `--loss`.

### Quand les changements prennent effet

**Rien ne s'applique tout seul.** Un réseau, un fichier chargé et un champ modifié ne font que
remplir le formulaire. Avant une session, ils attendent **Démarrer la session**. Pendant une
session, ils attendent **Appliquer les changements**, et jusque-là :

- le champ et son onglet portent une marque ambrée, et l'infobulle du champ dit ce que la session a
  encore,
- la barre du haut nomme ce qui n'est pas encore appliqué,
- la liste de droite montre l'ancienne valeur à côté de la nouvelle.

**Annuler les changements** revient à ce que la session a maintenant.

Quelques réglages, comme le type de trafic, ne comptent qu'au début d'une session. Ils sont verrouillés
tant qu'elle est en cours. Un réglage qui ne fait rien pour le moment est grisé avec son nom :
"Une rupture dure", par exemple, se réveille quand vous réglez "Connexions rompues".

Une valeur impossible devient rouge pendant la saisie, avec la raison en dessous (la perte va de 0 à
100 %, la latence de 0 à 600000 ms), et le démarrage attend que vous la corrigiez. La ligne de
commande a les mêmes bornes : `--loss 250` est une erreur.

### En direct

<p align="center">
  <img src="docs/window-live.png" alt="La page En direct pendant une session : le débit, les paquets en attente, la part non remise et un graphique" width="820">
</p>

- **Vue d'ensemble** - le débit en ce moment, les paquets qui attendent, la part qui n'a pas été
  remise et pourquoi, un graphique du débit et tous les compteurs. [Ce que signifient les
  compteurs](#statistiques-ce-que-signifient-les-compteurs).
- **Événements** - quand la session a démarré, s'est arrêtée, a changé ou a atteint l'étape suivante
  d'un scénario, et les bugs que vous avez marqués. **Écrire une note** ajoute vos mots à une
  marque.
- **Détails de la session** - le réseau imité avec ses valeurs, les bugs que vous avez marqués avec vos
  notes, la graine, la durée, la quantité de données, ainsi que le nom et les adresses de cet
  ordinateur. Chaque valeur se copie séparément. **Copier la commande CLI** donne la commande qui
  répète la session, et **Enregistrer le rapport de reproduction...** écrit un fichier pour la personne
  qui corrigera le bug.

**Marquer un bug** est en haut de chaque page pendant une session. Ce bouton note l'heure à laquelle
vous avez vu un bug et vous permet d'ajouter quelques mots. **Copier pour le rapport de bug** copie un
texte à coller dans votre outil de suivi des bugs. **Rompre les connexions TCP** ferme les connexions TCP ouvertes, pour voir si un programme se reconnecte tout seul.
**Exporter en CSV** enregistre les compteurs, le débit au fil du temps ou les événements.

### Connexions

Chaque connexion passée par le programme pendant la session a une ligne, et la ligne reste quand la
connexion se termine. Le ping (ICMP) n'a pas de ports : il occupe une ligne par adresse, avec ces
cellules vides. Pointez le nom d'une colonne pour lire ce qu'elle signifie, ou voyez [Colonnes de la
page Connexions](#colonnes-de-la-page-connexions).

- **Cherchez** n'importe quel texte, ou dans une seule colonne : `port:443`, `ip:10.0.0.0/8`,
  `proc:chrome`. Le point d'interrogation à côté du champ en montre plus.
- **Figer le tableau** garde les lignes immobiles pendant que vous lisez. La session continue.
- **Faites un clic droit sur une ligne** pour copier ce qu'elle contient, pour ne montrer que les
  lignes semblables ou les masquer, ou pour l'utiliser sur la page Simulation : **Cibler ce
  processus**, **Laisser ce processus tranquille**, **Limiter à cette IP:port** ou **Bloquer cette
  adresse IP**.
- **Réinitialiser cette connexion**, dans le même menu, coupe aussitôt cette seule connexion, avec
  ou sans session : le programme qui l'utilise reçoit une erreur, l'autre côté un TCP reset. Pendant
  une session, le reset traverse les dégradations comme n'importe quel paquet, une forte perte peut
  donc l'abandonner. Sous Windows, cela fonctionne pour TCP sur IPv4 (Windows n'a aucun moyen de
  réinitialiser une connexion IPv6) et il faut les droits d'administrateur. Sous Linux, cela
  fonctionne aussi avec IPv6.
- **Afficher la santé TCP** et **Envoyer un ping à cette adresse** ouvrent ces outils pour la ligne.

"Téléchargé" et "Envoyé" sont ce que le programme a réellement reçu et envoyé. Les colonnes
"Réception, capturée" et "Envoi, capturé", masquées au départ, sont ce qu'il y avait avant les
dégradations. La différence représente les dégâts causés à cette connexion.

Une nouvelle session commence avec un tableau vide : exportez d'abord la précédente si vous en avez
encore besoin. Le nombre de lignes affichées se règle dans Paramètres (50 000 au départ, 0 pour
aucune limite). Le tableau reste rapide avec des centaines de milliers de lignes.

**Chaque tableau s'arrange à votre façon**, ici et dans les outils. Faites glisser le nom d'une
colonne pour la déplacer, et le trait à côté pour changer sa largeur. Le bouton **Colonnes**, ou un
clic droit sur le nom d'une colonne, mène à la liste où vous choisissez les colonnes visibles.
`Ctrl+A` sélectionne toutes les lignes, et `Ctrl+C` copie celles qui sont sélectionnées, avec les
colonnes visibles et dans leur ordre. Tout est gardé pour la prochaine fois.

### Paramètres

- **Apparence** - sept thèmes (clair, sombre, contraste élevé, terminal et d'autres) ou celui du
  système, la taille de l'interface (80-200 %) et la taille du texte (90-150 %). `Ctrl` avec `+`,
  `-` et `0` change la taille aussitôt.
- **Général** - la langue, l'unité de débit, la durée que montre le graphique, les sons et une petite
  fenêtre avec le temps de la session, qui reste au-dessus des autres programmes.
- **Raccourcis clavier** - voir [Raccourcis clavier](#raccourcis-clavier).
- **Assistants IA** - ce qu'un assistant peut faire avec ce programme. Rien tant que vous ne
  l'autorisez pas. Voir [Assistants IA (MCP)](#assistants-ia-mcp).

La fenêtre s'ouvre là où vous l'avez laissée, sur un second écran aussi. Si cet écran n'est plus là,
elle s'ouvre sur celui qui reste. Sa netteté suit l'échelle de chaque écran. Vos choix sont gardés
dans `bean_network_tester_ui.json`, à côté des réseaux que vous avez enregistrés, et **À propos** a
un bouton qui ouvre le dossier.

Le 14e jour différent où vous utilisez le programme, une fois que vous avez terminé quelque chose
(une session, le travail d'un outil, un export), une fenêtre demande une fois, et une seule, si vous
souhaitez soutenir son développement. Elle ne le demande jamais au démarrage. Les jours sont comptés
sur cet ordinateur seulement et ne sont envoyés nulle part.

### Raccourcis clavier

| Raccourci | Action |
|---|---|
| `Ctrl+E` | Démarrer ou arrêter une session |
| `Ctrl+Enter` | Appliquer les changements |
| `Ctrl+S` / `Ctrl+O` | Enregistrer les paramètres dans un fichier / ouvrir un fichier de paramètres |
| `Ctrl+1` ... `Ctrl+4` | Ouvrir Simulation, En direct, Connexions ou Outils |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Page suivante / précédente |
| `Ctrl+,` | Ouvrir les Paramètres |
| `Ctrl+F` | Rechercher sur cette page |
| `Ctrl+L` | Afficher ou masquer le journal |
| `Ctrl+B` | Replier ou déplier le panneau de gauche |
| `Ctrl+M` | Marquer un bug pendant une session |
| `Ctrl+T` | Afficher ou masquer la petite fenêtre de session (elle est là pendant une session) |
| `Ctrl++` / `Ctrl+-` / `Ctrl+0` | Plus grand, plus petit, taille normale |
| `F1` | Aide de cette page |
| `Shift+F10` | Dans un tableau : le menu de la ligne |

**Les modifier.** Cliquez sur la case à côté d'une action dans Paramètres > Raccourcis clavier, puis
appuyez sur les touches. `Backspace` supprime un raccourci. Ceux qui appartiennent à la fenêtre
elle-même, comme `F1` et `Ctrl+F`, restent tels quels.

**Depuis un jeu ou un autre programme.** La même page active des raccourcis qui fonctionnent pendant
qu'un autre programme est au premier plan : démarrer ou arrêter une session, la petite fenêtre de
session, marquer le moment d'un bug (`Alt+Shift+M` sous Windows, `Ctrl+Alt+M` sous Linux) et trois
réseaux. Chacun demande deux touches parmi `Ctrl`, `Alt` et `Shift` (`Alt+Shift+S` démarre et arrête
sous Windows, `Ctrl+Alt+S` sous Linux). Ils restent désactivés tant que vous ne les activez pas, car
les autres programmes ne reçoivent plus ces touches pendant que Bean Network Tester tourne.

Sous Linux avec Wayland, c'est le bureau qui décide : à l'activation, il peut ouvrir sa propre
fenêtre pour les ajouter et attribuer une autre combinaison que la vôtre. Paramètres montre celle
qu'il a attribuée. Il ne les attribue qu'aux programmes de son menu d'applications : les activer y
ajoute donc aussi Bean Network Tester, et les désactiver propose de l'en retirer. Ubuntu 24.04 ne
peut pas les attribuer sous Wayland.

### Outils

<p align="center">
  <img src="docs/window-tools.png" alt="La page Outils : treize outils en quatre groupes" width="820">
</p>

Des aides pour les questions qu'on se pose avant ou pendant un test. Aucune session n'est nécessaire. Un
outil continue à travailler pendant que vous regardez une autre page, et ses derniers résultats restent
jusqu'à la fermeture du programme. L'étoile d'un outil le garde en haut de la liste.

**Réseau**

- **Ping** - Vérifie si une adresse répond et en combien de temps.
- **NAT et STUN** - Montre comment votre routeur change votre adresse et si d'autres peuvent vous
  joindre.
- **Scan de ports** - Vérifie quels ports sont ouverts à l'adresse que vous saisissez.
- **Appareils** - Trouve les appareils de votre réseau local.

**Maison et jeux**

- **Où est le problème ?** - Dit si le problème vient du routeur, du fournisseur, du DNS ou du serveur.
- **Lag en charge** - Mesure de combien le ping augmente quand quelqu'un télécharge des fichiers.
- **Comparer des serveurs** - Envoie un ping à plusieurs serveurs à la fois et désigne le plus rapide.

**Cet ordinateur**

- **Sockets ouverts** - Liste les ports ouverts et les programmes qui les utilisent.
- **Santé TCP** - Montre le délai des connexions choisies et la quantité de données qu'il a fallu
  renvoyer.
- **Un port est-il libre ?** - Dit si un port de cet ordinateur est libre pour un programme.
- **Adaptateurs** - Montre les adresses, passerelles, serveurs DNS et la vitesse de chaque
  adaptateur réseau, ainsi que le proxy.

**Ce programme**

- **Testeur de filtres** - Montre ce qu'un filtre capture avant que vous l'utilisiez.
- **Diagnostic** - Des informations sur le programme et le système pour un rapport de bug.

<details>
<summary><b>En savoir plus sur chaque outil</b></summary>

- **Appareils** - qu'y a-t-il d'autre dans votre réseau ? Choisissez le réseau et appuyez sur
  **Scanner**. En une dizaine de secondes, chaque appareil allumé et connecté est une ligne, même
  s'il ne répond pas aux pings : son nom, son adresse, son fabricant, son temps de réponse et son
  adresse MAC. Le programme se souvient des appareils trouvés sur cet ordinateur seulement, dans
  `bean_network_tester_devices.json`, à côté de ses réglages. Un appareil vu pour la première fois
  dans ce réseau au cours des dernières 24 heures est marqué **nouveau**. Faites un clic droit sur
  une ligne pour donner à l'appareil un nom à vous, lui envoyer un ping ou scanner ses ports.
  **Oublier les appareils...** efface tout d'un coup. Un réseau de plus de 1022 adresses n'est
  scanné qu'autour de cet ordinateur (254 adresses). **Enregistrer en CSV** écrit les lignes dans
  un fichier : il contient les adresses MAC et les noms que vous avez donnés, alors relisez-le
  avant de le transmettre.
- **Où est le problème ?** - est-ce cet ordinateur, le routeur, le fournisseur ou la page elle-même
  ? Appuyez sur **Vérifier** et lisez la phrase en gras : elle dit où la connexion se coupe et ce
  qu'il faut faire. Un endroit qui se tait alors que ceux qui le suivent répondent n'est pas
  considéré comme une panne. La vérification continue jusqu'à **Arrêter**, même quand vous regardez
  une autre page, et note chaque coupure d'au moins deux tours de suite (environ quatre secondes en
  général) avec son début, sa fin et sa durée. **Copier les résultats** vous donne la liste pour le
  fournisseur.
- **Lag en charge** - le jeu saccade dès que quelqu'un à la maison regarde un film ? Appuyez sur
  **Mesurer** : la ligne calme est mesurée d'abord, puis l'outil vous demande de lancer un gros
  téléchargement et mesure la ligne occupée. Le résultat dit combien de temps de plus prennent
  alors les réponses. L'outil lui-même ne télécharge rien.
- **Comparer des serveurs** - Francfort, Varsovie ou Stockholm ? Saisissez jusqu'à 20 serveurs et
  appuyez sur **Comparer**. Tous sont interrogés au même instant, deux fois par seconde, et le
  meilleur est en haut. Le score est le temps moyen en ms, plus la gigue, plus 10 pour chaque pour
  cent de réponses perdues. Un serveur qui ne répond pas aux pings est interrogé par une connexion
  TCP.
- **Sockets ouverts** - tous les sockets TCP et UDP de cet ordinateur, comme `netstat -ano`, sans
  qu'aucune session soit nécessaire : ce qui écoute, ce qui est connecté, son état (LISTEN,
  ESTABLISHED, TIME_WAIT...) et le programme qui le possède. Servez-vous-en pour voir sur quel port
  votre application écoute avant de la dégrader, ou quel programme occupe un port. La table est lue
  à l'ouverture de l'outil et quand vous appuyez sur **Actualiser**, et avec **Actualiser
  automatiquement** toutes les 1, 2 ou 5 secondes tant que vous la regardez. Recherchez-y comme dans
  la table des connexions (`lport:8080`, `state:listen`, `proc:chrome`), et faites un clic droit sur
  une ligne pour cibler son programme, le laisser tranquille, ou limiter ou bloquer son adresse
  distante. Les noms de programmes s'affichent sans droits d'administrateur.
- **Un port est-il libre ?** - votre programme peut-il utiliser un port ? Saisissez un port, une
  liste ou une plage, comme vous saisissez les ports sur la page Simulation (`8080`, `80, 443`,
  `9000-9100`), puis appuyez sur **Vérifier** (ou sur Entrée), ou sur **Tous les ports** pour
  vérifier tous les ports de 1 à 65535 (**Arrêter** l'arrête avant la fin). Chaque port est
  vérifié pour les protocoles et versions d'IP cochés (TCP et UDP, IPv4 et IPv6), et marqué
  **Libre**, **Occupé** (avec le programme qui l'occupe et son PID) ou **Réservé par Windows** -
  une plage que Windows a mise de côté, la raison habituelle pour laquelle un serveur ne démarre
  pas sur un port que rien ne semble utiliser. Les plages sont propres à chaque protocole, un port
  peut donc être libre pour UDP et pas pour TCP. Pour chaque port, l'outil interroge le système
  sur l'adresse de bouclage de cet ordinateur et rend aussitôt le port. Le programme qui occupe un
  port vient de la même table que **Sockets ouverts**. Faites un clic droit sur une ligne pour cibler le
  programme qui occupe le port ou le laisser tranquille.
- **Adaptateurs** - toutes les cartes réseau de cet ordinateur et les réglages dont dépend un test,
  ceux qu'affiche `ipconfig /all` (Windows uniquement). La carte par laquelle sort votre trafic
  Internet est en tête, puis viennent celles qui sont actives. Choisissez-en une pour voir ses
  adresses avec leurs préfixes, la passerelle, les serveurs DNS, le DHCP, l'adresse MAC, le MTU et
  la vitesse de la liaison. Une note avertit quand un autre appareil utilise la même adresse. La
  liste est lue à l'ouverture de l'outil et quand vous appuyez sur **Actualiser**. Faites un clic
  droit sur une passerelle ou un serveur DNS pour placer son adresse dans **Adresses de serveurs**
  de la page Simulation (les ports qui s'y trouvent restent). La première ligne, **Proxy**, indique
  si les programmes passent par un proxy : les réglages de ce compte (détection automatique, script
  de configuration, serveur proxy et ce qui le contourne), le proxy que les services Windows
  utilisent (WinHTTP) et les variables `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` et `NO_PROXY`. Un
  programme qui utilise un proxy se connecte au proxy, pas à votre cible - faites un clic droit sur
  le serveur proxy pour limiter les dégradations à son adresse. Un proxy donné sous forme de nom
  n'est pas résolu, et les mots de passe présents dans une adresse sont masqués. **"Copier le
  rapport"** copie en anglais toutes les cartes et les réglages de proxy - le texte contient les
  adresses et les adresses MAC de cet ordinateur.
- **Testeur de filtres** - choisissez un champ de la page Simulation (programmes, adresses ou ports de
  serveurs, adresses ou ports bloqués), saisissez une expression et une valeur, et voyez aussitôt si
  elles correspondent. Il montre aussi quelle partie de l'expression a retenu la valeur, quelle
  partie `!` l'a exclue, et comment le programme interprète ce que vous avez saisi. Une valeur qui
  n'est ni une adresse, ni un port, ni un PID est signalée comme telle, et non comme "ne
  correspond pas". **"Utiliser dans la page Simulation"** place l'expression dans ce champ, en
  remplaçant ce qui s'y trouve. Ce que vous saisissez reste jusqu'à la fermeture du programme,
  même si vous changez de langue.
- **Diagnostic** - pourquoi une session ne démarre pas, sans console. Il exécute les mêmes
  vérifications que `--doctor` (droits d'administrateur, pilote WinDivert, restes dans le dossier
  temporaire...) et marque chacune OK, Avertissement ou Problème. **"Nettoyer le pilote"**
  décharge un pilote WinDivert resté chargé (administrateur uniquement, jamais pendant une
  session). **"Copier le rapport d'environnement"** copie la ligne `--version` et la sortie de
  `--doctor`, prêtes à coller dans un rapport de bug. Le rapport contient des chemins de dossiers,
  et un chemin peut contenir votre nom d'utilisateur Windows. Cochez **"Ajouter les adaptateurs
  réseau"** ou **"Ajouter les paramètres de proxy"** pour ajouter aussi les cartes ou le proxy au
  rapport - les deux sont désactivés tant que vous ne les cochez pas, car les adresses disent à
  quel réseau cet ordinateur est relié.

</details>

**Ce que les outils envoient.** Seuls **Ping**, **NAT et STUN**, **Scan de ports**, **Appareils**,
**Où est le problème ?**, **Lag en charge** et **Comparer des serveurs** envoient quelque chose sur
le réseau, chacun seulement après un clic sur son bouton et au plus jusqu'à "Arrêter". **Ping**
envoie des requêtes d'écho à l'adresse que vous saisissez. **NAT et STUN** envoie quelques requêtes
aux deux serveurs que vous saisissez et de petits paquets de test à la propre adresse publique de ce
réseau. **Scan de ports** se connecte aux ports que vous choisissez, à l'adresse que vous saisissez.
**Appareils** demande à chaque adresse du réseau choisi si un appareil s'y trouve, puis envoie un
ping à ceux qu'il a trouvés et cherche leurs noms. **Où est le problème ?** interroge votre routeur,
le réseau de votre fournisseur, 1.1.1.1 (Cloudflare), 8.8.8.8 (Google), votre serveur DNS et le
serveur que vous saisissez. **Lag en charge** envoie des pings à 1.1.1.1 ou à 8.8.8.8. **Comparer
des serveurs** interroge les serveurs que vous saisissez. Ne scannez que des ordinateurs et des
réseaux que vous avez le droit de tester.

## Toutes les options expliquées

Les noms sont ceux de la fenêtre. L'option de ligne de commande de chacun se trouve dans
[Tous les paramètres de la CLI](#tous-les-paramètres-de-la-cli).

**Trafic** (onglet Cible) - quel trafic capturer. Options : les deux directions
(TCP+UDP+ICMP), sortant uniquement, entrant uniquement, TCP uniquement, UDP uniquement, ICMP
uniquement (ping), bouclage uniquement (127.0.0.1/::1 - pour tester la communication entre
processus locaux). Chaque filtre couvre **IPv4 et IPv6**. (Si le ping "ne réagit pas", c'est presque
toujours parce que le filtre choisi n'inclut pas l'ICMP.)

**Le trafic de bouclage compte comme de l'envoi.** Windows remet les deux directions d'une
conversation entre deux programmes de cet ordinateur comme sortantes, quel que soit le filtre
choisi. Pour ce trafic, **Téléchargement**, la colonne de téléchargement du plan et **Le routeur
oublie après** n'ont aucun effet, pas plus que les valeurs principales lorsque l'envoi a ses propres
valeurs. La limite **Envoi** s'applique aux deux directions ensemble, et un programme choisi n'est
touché que par ce qu'il envoie. Avec le filtre de bouclage, le programme le signale lorsque de tels
réglages sont appliqués.

Pour restreindre par port, utilisez **Ports de serveurs**, qui comprend les listes, les plages et les
exclusions (`80,443,8000-8100`, `!53`).

Le type de trafic est appliqué au début d'une session, il est donc **verrouillé** pendant qu'elle
tourne : arrêtez la session, choisissez-en un autre et redémarrez.

**Couper : Internet** (onglet Blocage et NAT, le mode LAN de la ligne de commande) - rejette
le trafic vers et depuis les adresses publiques (Internet) et laisse passer le réseau local :
10.0.0.0/8, 172.16-31.x, 192.168.x, bouclage, lien local et CGNAT. Cela simule "le LAN fonctionne,
Internet est en panne" - un test de la façon dont l'application se comporte sans accès à Internet
(par ex. pas de passerelle ni de WAN, un portail captif).

**Couper : Le réseau local** - son miroir, dans la même liste. Cela abandonne le trafic vers et
depuis ces mêmes adresses locales et laisse Internet fonctionner, de sorte que vous pouvez tester
une application qui parle à un serveur intranet, à un NAS ou à une imprimante alors que le WAN va
bien. Il y a deux choses que cela ne fait pas, et toutes deux comptent :

- **Le bouclage continue de fonctionner.** 127.x et `::1` passent dans les deux cas, donc un serveur
  de développement local, une base de données sur votre propre machine et tout ce qui utilise le
  bouclage pour se parler à soi-même ne sont pas touchés. C'est voulu : votre propre machine qui se
  parle à elle-même n'est pas "le réseau local".
- **Le routeur fait partie du réseau local.** Si votre PC demande le DNS au routeur, les
  résolutions de noms s'arrêtent avec lui, et Internet paraît alors en panne alors que le trafic
  Internet est bel et bien laissé passer. Utilisez un résolveur public pendant ce test si cela vous
  gêne.

Un fichier de paramètres ou la ligne de commande peuvent régler les deux à la fois. C'est permis et
cela coupe tout sauf le bouclage : le programme le dit dans le journal, et chacun des deux compteurs
rend compte de sa propre moitié.

**Programmes** - restreindre l'effet à des applications choisies : nom de processus (par ex.
`chrome.exe`), PID, liste séparée par des virgules, plage de PID, caractère générique ou expression
régulière - voir [Syntaxe des filtres](#syntaxe-des-filtres-processus--ip--port). Le reste du
trafic de la machine n'est pas touché. Champ vide = tout le trafic.

**Limite de débit** - débit maximal séparément pour le téléchargement (entrant) et l'envoi
(sortant), en KB/s. 0 = pas de limite. Le ping se compose de petits paquets, une limite de débit ne
le change donc presque pas - pour tester la limite, utilisez un téléchargement de fichier. Une
valeur positive limite toujours quelque chose : une limite extrêmement petite (inférieure à 1 B/s)
est ramenée à 1 B/s, elle ne se transforme pas silencieusement en "pas de limite".

**Unité de débit** (Paramètres) - indique si la page En direct, le graphique et
l'affichage à côté de ces deux champs montrent le débit en `KB/s`, `Mbit/s` ou `MB/s`. Cela change
ce que vous LISEZ, jamais ce que vous saisissez : les limites elles-mêmes restent en KB/s, car c'est
le nombre que portent un fichier de configuration enregistré, la planification de débit, les
scénarios fournis, `--down`/`--up` et la sortie NDJSON. Choisissez une unité et un `(= 8.39 Mbit/s)`
grisé apparaît à côté du champ, pour que vous puissiez saisir le nombre voulu par l'outil tout en
lisant celui dans lequel votre liaison est vendue.

> **Ici, `K` vaut 1024, et un mégabit est un million décimal** - les deux conventions ne se
> compensent pas, donc 1024 KB/s font **8.39 Mbit/s**, et non 8. C'est la conversion honnête, pas une
> erreur d'arrondi : un octet fait 8 bits, `1024 x 1024 x 8 = 8 388 608` bits par seconde, et mégabit
> signifie 10^6 bits partout où une liaison est vendue. Divisez par 8,39 et non par 8 quand vous
> voulez qu'une limite corresponde à un débit annoncé.

**Tampon du lien** - la capacité du tampon de la liaison pour une limite de débit, en millisecondes
(0 = tampon illimité). Il fixe la quantité de délai de file d'attente qui peut s'accumuler sur une
liaison à débit limité avant qu'elle commence à abandonner l'excédent (bufferbloat). Sans ce tampon,
le seau à jetons pouvait "s'emballer" et partir des dizaines de secondes dans le futur : les paquets
subissaient des délais extrêmes, et relever la limite en cours de session (par ex. une étape de
planification "la liaison se rétablit") restait sans effet, car l'arriéré avalait chaque étape plus
rapide. Avec un tampon de `N` ms, le délai est borné à ~`N` ms, l'excédent part sous "Au-dessus de
la limite de débit" (un compteur à part, ni "Perdus au hasard" ni "Débordement de file"), et après
avoir relevé la limite, le débit se rétablit en ~`N` ms. 1000 ms par défaut. Actif uniquement
lorsqu'une limite de téléchargement ou d'envoi ou une planification est définie. Le temps passé dans
le tampon s'ajoute à la *Latence*, comme sur une vraie liaison : avec 200 ms de latence et un tampon
plein de 150 ms, un paquet arrive après environ 350 ms.

**Latence et ordre des paquets** - *Latence* : combien de ms ajouter à chaque paquet. *Gigue*
: variation aléatoire du délai (+/- ms), qui fait sauter le ping et réordonne les paquets. Trois
points à connaître :

(0) **Le ping augmente d'environ le double de la latence réglée.** Le délai est ajouté à chaque
paquet, et avec le filtre de trafic par défaut, qui couvre les deux sens, cela concerne la requête
comme la réponse - `--latency 100` se traduit donc par environ +200 ms de ping (mesuré : `--latency 200`
a fait passer un ping de bouclage de moins de 1 ms à ~408 ms). Choisissez la moitié du ping voulu. La
gigue ne double **pas** de la même façon : chaque paquet tire sa propre valeur, donc la fluctuation
augmente d'environ 1,4x, et n'atteint 2x qu'aux extrêmes. Les profils prêts à l'emploi intégrés sont
calibrés ainsi - `Satellite (geostationary)` porte 340 ms et délivre le ping d'environ 680 ms d'une
vraie liaison géostationnaire.

(1) la gigue ajoute un délai aléatoire indépendant à chaque paquet, si bien que des paquets peuvent
se doubler dans la file - la gigue **réordonne** intrinsèquement **les paquets** (un vrai réseau
fait de même).
(2) Les écarts négatifs sont ramenés à zéro, donc quand la gigue est **supérieure à la latence**, le
délai moyen ajouté dépasse la latence elle-même (par ex. latence 0, gigue 50 ms : environ la moitié
des paquets sans délai et une moyenne de ~12 ms, et non 0). Quand la latence est supérieure à la
gigue, l'effet est négligeable.

*Probabilité du pic* et *Taille du pic* : un pic est lui aussi de la latence, occasionnelle
et élevée. Avec la probabilité donnée, il ajoute un délai supplémentaire (ms) à
**un seul paquet**, ce qui est la façon dont le "lag" ponctuel arrive réellement. La probabilité
s'applique par paquet et **dans chaque direction**, un aller-retour y est donc exposé environ deux
fois plus souvent que le nombre ne le laisse croire.

**Tester la livraison dans le désordre** - c'est à cela que sert la paire des pics. Un paquet touché
par un pic arrive après des paquets envoyés plus tard que lui, de sorte que *Probabilité du pic* et
*Taille du pic* réordonnent le trafic **sans** étaler le délai de tous les autres paquets comme le
fait la gigue - ce qui compte quand ce qu'on teste est un protocole UDP qui doit survivre seul au
réordonnancement : un jeu, QUIC, de la télémétrie, de la voix. Réglez une taille de pic supérieure à
l'écart entre vos paquets, faute de quoi aucun paquet n'en doublera un autre.

Savoir si cela s'est réellement produit est une question distincte de savoir si c'était configuré,
l'outil le compte donc : **Réordonnés** sur la page En direct (et `packets_reordered` dans le CSV
des statistiques). 0 avec un pic réglé signifie que votre trafic était trop clairsemé pour qu'un
paquet en double un autre - pas que le réglage a été ignoré. Le compte est par direction, deux
connexions chargées peuvent donc se doubler sans que ni l'une ni l'autre extrémité ne voie quoi que
ce soit en désordre.

**Dégradations** - *Perte* : pourcentage de paquets qui disparaissent sans laisser de trace (5 % est
déjà un réseau nettement défaillant). *Corruption* : pourcentage de paquets dont un bit de données
est inversé - cela n'affecte **que les paquets qui transportent des données**. Les paquets sans
données (par ex. un simple ACK, un SYN) n'ont rien à inverser, ils passent donc intacts et ne sont
**pas comptés comme corrompus**. *Duplication* : pourcentage de paquets envoyés deux fois.

**Pertes d'affilée** - les vraies liaisons perdent rarement les paquets un par un. Un four
à micro-ondes, un ascenseur ou un changement d'émetteur prive la connexion de signal un instant, et
tout ce qui est envoyé à ce moment-là est perdu. Ce champ indique combien de paquets sont perdus à la
suite **en moyenne**, tandis que *Perte* décide toujours de la quantité perdue au total. Cela compte
plus qu'il n'y paraît : 5 % répartis, la plupart des connexions les absorbent, alors que les mêmes
5 % par séquences de vingt bloquent un transfert, cassent une connexion active et envoient une
application sur son chemin de reconnexion. Réglez 0 pour répartir la perte uniformément, ce que
l'outil faisait avant l'existence de ce réglage.

Deux limites à connaître, et le journal énonce les deux quand vous appliquez les réglages. Une perte
très élevée ne peut pas arriver en séquences très courtes, car des séquences aussi courtes laissent
trop peu de place entre elles, et la séquence indique donc ce qu'elle délivrera vraiment. Et une
longue séquence espace fortement les séquences les unes des autres, si bien qu'une session courte
peut ne pas en voir du tout. Chaque direction a ses propres séquences, donc une séquence de vingt
signifie vingt à la suite dans cette direction, et avec des valeurs à part pour l'envoi, le journal
énonce aussi les deux limites pour l'envoi. À 100 % de perte, tous les paquets sont perdus, la
longueur des séquences ne change donc rien.

**Coupures de lien (flapping)** - perte totale cyclique du trafic : *Une coupure toutes les* tant de
secondes, la liaison est morte pendant le pourcentage de temps indiqué (*Pourcentage de coupure*).
Simule une connexion qui vacille. Ce n'est **pas** la même chose que les pertes à la suite :
l'oscillation est un cycle fixe que l'on peut prévoir, alors que les séquences ci-dessus sont
aléatoires et courtes, au milieu d'un trafic par ailleurs normal.

**Quels serveurs ?** - *Adresses de serveurs* et *Ports de serveurs* : ne toucher que le trafic vers
et depuis des serveurs choisis. Les deux champs acceptent les listes, les plages, le CIDR, les
caractères génériques, les comparaisons, les exclusions et les expressions régulières - voir
[Syntaxe des filtres](#syntaxe-des-filtres-processus--ip--port). Par ex. adresses
`10.0.0.1-10.0.0.50,!10.0.0.7`, ports `80,443,8000-8100`. Vide = n'importe lequel.

**Routeur et connexions** (onglet Blocage et NAT) :
- *Tentatives de connexion perdues* - pourcentage de paquets d'ouverture de connexion abandonnés.
  Simule une connexion qui ne s'établit pas (test des nouvelles tentatives) - utile pour les tests
  derrière un NAT.
- *Paquet le plus grand* - abandonner les paquets plus grands que N octets. Reproduit un "trou noir
  MTU" causé par les tunnels, les VPN ou un NAT (les petits paquets passent, les grands
  disparaissent). 0 = désactivé.
- *Le routeur oublie après* - si une connexion reste silencieuse plus de N secondes, le paquet entrant
  suivant est abandonné (la correspondance "disparaît"). Un test de keep-alive. 0 = désactivé.
- *Laisser entrer seulement les réponses à ce que cet ordinateur a envoyé* - abandonne ce qui entre
  sans y avoir été invité, comme le fait un routeur domestique : l'UDP n'entre que depuis une
  adresse et un port vers lesquels cet ordinateur a d'abord envoyé, depuis le même port, et une
  connexion TCP seulement si cet ordinateur a lui-même tenté de l'ouvrir. Les réponses et les
  connexions déjà ouvertes passent, tout comme le loopback et le DHCP. Pour vérifier si un appel
  pair à pair ou un jeu multijoueur se connecte encore quand l'autre côté ne peut pas commencer la
  conversation. *Laisser entrer les réponses de n'importe quel port d'une adresse* laisse répondre
  n'importe quel port de cette adresse, comme le font certains routeurs. Visez l'ordinateur avec
  lequel vous testez (*Adresses de serveurs*) : sans cible, il arrête aussi tout autre ordinateur
  qui essaie de joindre celui-ci en premier. Compté comme "Refusés par le routeur".
- *Connexions rompues* - la probabilité qu'un paquet coupe sa connexion TCP (RST). Force les
  reconnexions. **TCP uniquement** (le RST est un concept TCP, UDP ne peut pas être "coupé" -
  utilisez la perte ou l'oscillation de liaison). *Une rupture dure* tant de secondes : la connexion
  rompue reste bloquée pendant ce temps. Le bouton **Rompre les connexions TCP** de la page En
  direct coupe d'un coup toutes celles qui sont ouvertes.

**Plan de vitesse** (onglet Réseau) :
- *Plan* - une limite de débit qui change dans le temps : `time:download:upload` en KB/s, séparés
  par des virgules. Par ex. `2:100:0, 2:500:0` = 2 s à 100 KB/s, puis 2 s à 500, en boucle.
  Lorsqu'il n'est pas vide, il **remplace** les valeurs fixes "Téléchargement" et "Envoi", et la
  fenêtre les grise et le dit. La durée d'une étape est supérieure à 0 et d'au plus 86400 s, et
  chaque débit va de 0 (pas de limite) à 10000000 KB/s, comme les champs fixes. Une étape hors de
  ces bornes est refusée et nommée.

**Session :**
- *Durée d'exécution* - après cette durée (des secondes ou, par exemple, `30m`, `1h30m` ou
  `1:30:00`), **la session s'arrête** : vous retrouvez votre réseau normal et le pilote est libéré.
  `0` = elle tourne jusqu'à ce que vous l'arrêtiez. L'équivalent en CLI est `--duration`. Comme le
  type de trafic, elle n'est prise en compte **qu'au début** (**Appliquer les changements** n'y
  touche pas). La valeur est enregistrée dans le fichier de configuration et dans la commande de
  reproduction.

**Test reproductible et scénario :**
- *Graine* - saisissez un nombre quelconque pour que chaque exécution tire ses aléas de la même
  façon (un bug devient reproductible). Vide = différent à chaque fois. Prise en compte **uniquement
  au début**, donc verrouillée pendant qu'une session tourne.
- *Scénario* - un fichier JSON qui modifie les réglages en temps réel (par ex. après 10 s ajouter du
  ping, après 20 s couper). **Recommencer après la dernière étape** le rejoue sans fin. Exemples
  dans `scenarios/` (Wi-Fi de café, mobile LTE->3G, VPN congestionné, DNS défaillant, serveur de jeu
  surchargé, envoi interrompu en cours de route, backend/API bloqué). Vous choisissez le fichier
  avant une session, il est donc verrouillé pendant qu'elle tourne. **Appliquer les changements**
  pendant un scénario fonctionne : voir [Format du fichier de
  scénario](#format-du-fichier-de-scénario).
- *Échelle de chemins...* - écrit un scénario pour tester les appels : il bloque un à un les chemins
  qu'emprunte un appel à travers le réseau, puis les rouvre. Voir
  [Une échelle de chemins pour les appels](#une-échelle-de-chemins-pour-les-appels).

**Réseaux** - il y en a de prêts à l'emploi, appelés presets en ligne de commande, **du meilleur au
pire** : Réseau parfait, Bon Wi-Fi, Réseau 5G, DSL à la maison (VDSL), LTE / 4G, Satellite (orbite
basse), Serveur lointain (autre continent), Wi-Fi faible, Café (Wi-Fi encombré), Ligne domestique
saturée (bufferbloat), Train / métro (tunnels), Réseau 3G, Itinérance à l'étranger, Satellite
(géostationnaire), Wi-Fi en avion, Modem 56k, Réseau exécrable, plus les vôtres, enregistrés sous un
nom. Le programme **démarre sur "Réseau parfait"**, qui ne change rien, sauf si vous activez
**Ouvrir avec le dernier réseau** dans Paramètres. Le menu d'un réseau à vous permet de le renommer,
de le remplacer ou de le supprimer.

Les réseaux sans fil perdent aussi **par séquences** plutôt qu'un paquet à la fois, parce que c'est
ce que fait une liaison radio : l'évanouissement du signal, les interférences et les transferts entre
cellules retirent le canal pendant un moment. Les réseaux filaires (DSL, modem 56k) gardent leur
perte répartie uniformément, parce que là, la perte vient d'une file pleine et non d'une radio qui
s'éloigne.

Leurs valeurs proviennent de mesures publiées partout où des mesures existent (médianes
Ookla® Speedtest® pour le satellite et le mobile, études à comité de lecture pour la reconfiguration
de 15 secondes de Starlink, pour le Wi-Fi en avion et pour le nombre de paquets Wi-Fi perdus à la
suite). Chaque chiffre est attribué dans le bloc de commentaires en tête de
`beantester/presets.py`, avec les auteurs, la revue et un DOI, pour que vous puissiez le vérifier
plutôt que de vous y fier. Là où aucun chiffre de ce genre n'existe - le "Wi-Fi faible" n'est pas une
grandeur mesurable - le commentaire placé à côté de la valeur le dit au lieu d'inventer une source.
Quelques-uns méritent une phrase :

- **Satellite (orbite basse)** - modélisé sur Starlink. Son régime établi est bon (environ 40 ms de
  ping, 100 Mbit/s). Ce qui le distingue, c'est la reconfiguration toutes les 15 secondes, qui
  interrompt brièvement la transmission et se manifeste par un pic de latence occasionnel plutôt que
  par de la perte.
- **Serveur lointain (autre continent)** - une liaison rapide sans rien de cassé, simplement
  lointaine (~120 ms de ping). C'est celui qui met en évidence les protocoles bavards et le code qui
  suppose que le serveur est juste à côté.
- **Ligne domestique saturée (bufferbloat)** - au repos, il a l'air correct (20 ms de ping). La
  dégradation, c'est la file d'attente. ⚠️ **Elle ne mord que lorsque votre application sature
  réellement la liaison**, car le tampon fait partie du limiteur de débit : envoyez un mince filet de
  trafic de test et vous verrez une simple liaison à 8 Mbit/s en réception et 1 Mbit/s en envoi, et
  rien d'autre. Saturez les 1 Mbit/s d'envoi et regardez le ping grimper vers deux secondes - le cas
  de "l'appel vidéo qui meurt dès que quelqu'un lance une sauvegarde".
- **Train / métro (tunnels)** - le seul profil qui coupe complètement la liaison pendant plusieurs
  secondes d'affilée (3 s toutes les 30), de sorte que l'application doit **se reconnecter** et non
  simplement ralentir.
- **Wi-Fi en avion** - le classique de type satellite : ~750 ms de ping et 7 % de perte, ce qui est
  la médiane mesurée, pas un pire cas. Les avions dotés d'un équipement en orbite basse plus récent
  se comportent plutôt comme "Satellite (orbite basse)".

Un réseau enregistré mémorise **ce qu'est la liaison** : la perte, la part qui arrive à la suite, la
corruption, la duplication, la latence, la gigue, les pics de latence, les coupures de liaison
(oscillation), les limites de débit et le tampon. Tout le reste (les programmes, les serveurs, le
blocage, le routeur, le plan, la graine) en est exclu, et l'enregistrement vous dit ce qu'il laisse
de côté. **Fichier de paramètres** > **Enregistrer tous les paramètres dans un fichier...** garde
tout. Choisir un réseau règle **toutes** les valeurs du lien à la fois, y compris celles que ce
réseau ne mentionne pas : celles-là reprennent leur valeur par défaut, de sorte que "Réseau parfait"
signifie vraiment parfait. S'il a remplacé des valeurs que vous aviez saisies, **Rétablir mes
valeurs** vous les rend. Les profils enregistrés par une version antérieure sont là aussi, parmi vos
propres réseaux.

En CLI (`--preset`), un réseau peut être donné par son **identifiant canonique** ou
par un **nom dans n'importe quelle langue de l'interface** (sans distinction de casse ni de
diacritiques polonais - `"Perfect network"` fonctionne aussi). Identifiants :
`presets.perfect`, `presets.good_wifi`, `presets.5g`, `presets.dsl`, `presets.lte`, `presets.leo`,
`presets.distant`, `presets.weak_wifi`, `presets.cafe`, `presets.bufferbloat`, `presets.metro`,
`presets.3g`, `presets.roaming`, `presets.satellite`, `presets.inflight`, `presets.modem56k`,
`presets.terrible`.

## Syntaxe des filtres (processus / IP / port)

Trois champs - **Programmes**, **Adresses de serveurs** et **Ports de serveurs** - parlent le
même mini-langage. La même syntaxe sera employée dans chaque futur champ de filtrage que l'outil
accueillera. Elle fonctionne à l'identique dans l'interface et en CLI (`--target`, `--dst-ip`,
`--dst-port`).

### Éléments de base

| Notation | Signification | Exemple |
|---|---|---|
| `a,b,c` | **liste** - n'importe laquelle des valeurs correspond | `80,443` |
| `a-b` | **plage**, bornes **incluses** | `8000-8100`, `10.0.0.1-10.0.0.50` |
| `>` `<` `>=` `<=` | **comparaison** (numérique, pour une IP selon la valeur de l'adresse) | `>1024`, `<=80`, `>10.0.0.5` |
| `!` | **exclusion** - "différent de" | `!53` |
| `*` `?` | **caractère générique** (`*` = n'importe quelle suite, `?` = un caractère) | `chrome*`, `192.168.1.*` |
| `re:` | **expression régulière** (`re` de Python, insensible à la casse) | `re:^chrome\.exe$` |
| `x.x.x.x/n` | **CIDR** (champ IP uniquement) | `192.168.1.0/24`, `2001:db8::/32` |

Un champ vide = **tout** (aucun filtrage). Les espaces autour des virgules et des termes sont
ignorés.

### Comment les termes se combinent

```
matches = (no positive terms OR any positive term matches) AND no "!" term matches
```

En d'autres termes : **les termes positifs s'additionnent (OU), les exclusions se soustraient
(ET NON)**. L'ordre des termes n'a aucune importance - `80,!53` signifie exactement la même chose
que `!53,80`.

| Saisie | Signification |
|---|---|
| *(vide)* | tout |
| `443` | port 443 uniquement |
| `80,443` | 80 **ou** 443 uniquement |
| `!53` | **tout sauf** 53 (il n'y a aucun terme positif) |
| `!53,!443` | tout sauf 53 et 443 |
| `1000-2000,!1500` | 1000-2000 mais sans 1500 |
| `>1024,!3389` | tout ce qui dépasse 1024 mais pas 3389 |
| `80,443,8000-8100,>9000,!8080` | 80, 443, 8000-8100 et tout ce qui dépasse 9000 - sauf 8080 |

### Le champ "Programmes"

Un terme peut être un **nom** ou un **PID** - vous pouvez les mélanger dans un même champ.

* Un **nom** (sans `*` et sans `re:`) fonctionne comme une **sous-chaîne insensible à la casse** :
  `chrome` attrape `chrome.exe` **et** `chromedriver.exe`. (Cela a toujours fonctionné ainsi - conservé
  volontairement pour que les anciennes configurations et les anciens profils fonctionnent encore.)
* Un **PID** - un nombre seul (`12345`), une plage (`1000-2000`) ou une comparaison (`>1000`).
* Un **caractère générique** et **`re:`** s'appliquent au **nom** du processus.
* Les comparaisons `>` `<` `>=` `<=` n'ont de sens que pour un **PID** (des nombres). `>chrome` est
  une **erreur** - l'outil le dit explicitement au lieu de ne rien trouver en silence.

```
chrome.exe                     all processes with "chrome.exe" in the name
chrome, !chromedriver          chrome but NOT chromedriver
chrome.exe, firefox.exe        two apps at once
12345                          a specific PID
12345, 6789                    two PIDs
1000-2000                      all processes with a PID in that range
>1000                          all processes with a PID > 1000
firefox*                       a name starting with "firefox"
re:^(chrome|firefox)\.exe$      exactly chrome.exe or firefox.exe
firefox, 12345                 a name and a PID in one field
```

Tous les processus correspondants apportent leurs ports locaux - le ciblage couvre l'**union** de
leurs ports. L'ensemble des ports est tenu à jour pendant la session à partir des événements de
sockets du système, de sorte que les connexions nouvellement ouvertes par le processus sont
interceptées dès leur ouverture (sous Linux et en simulation, l'outil analyse plutôt la table des
sockets quelques fois par seconde).

**Ce que signifie "ses ports locaux" en pratique.** Un paquet porte des adresses et des ports, jamais
un nom de programme, l'outil ne peut donc pas filtrer directement sur "Chrome". Il cherche quels
ports **locaux** le processus possède et retient chaque paquet qui passe par son port local.

C'est pourquoi `443` n'apparaît jamais ici. Quand Chrome charge une page, `443` est le port du
**serveur** - l'extrémité de Chrome dans cette connexion est un port temporaire comme `15597`, et ce
numéro appartient à un seul processus à la fois, son trafic est donc intercepté avec précision.

Quelques ports fonctionnent différemment. mDNS (5353), SSDP (1900) et DHCP (67/68) sont détenus par
plusieurs programmes à la fois, parce que c'est ainsi que les programmes trouvent les appareils de
votre réseau. Là, le numéro de port ne dit plus à qui appartient le trafic, c'est donc tout ou rien :
soit tout ce qui passe par ce port est dégradé, soit rien ne l'est. Le journal l'indique quand cela
arrive et nomme celle des deux situations qui s'applique. Le trafic ordinaire n'est pas affecté.

### Le champ "Adresses de serveurs"

**IPv4 et IPv6** sont pris en charge. Une règle ne correspond jamais à une adresse de l'autre
famille - une règle IPv4 n'attrapera pas une adresse IPv6, et inversement (vous pouvez les mélanger
sans risque dans un même champ).

```
1.2.3.4                        one address
1.2.3.4, 8.8.8.8               two addresses
10.0.0.1-10.0.0.50             a range (both ends inclusive)
10.0.0.1-10.0.0.50, !10.0.0.7  a range with a hole
192.168.1.0/24                 a whole subnet (CIDR)
192.168.1.*                    the same via wildcard
!8.8.8.8                       everything except 8.8.8.8
>10.0.0.5                      addresses "greater" than 10.0.0.5
2001:db8::/32                  an IPv6 subnet
2001:db8::1-2001:db8::ff       an IPv6 range
10.0.0.0/8, 2001:db8::/32      IPv4 and IPv6 in one field
re:^10\.                        anything starting with 10.
```

La notation de l'adresse n'a pas d'importance : `2001:0db8:0000:0000:0000:0000:0000:0001` et
`2001:db8::1` sont la même adresse pour l'outil.

### Le champ "Ports de serveurs"

```
443                            one port
80,443                         a list
8000-8100                      a range (both ends inclusive)
>1024                          high ports
<=1024                         privileged ports
!53                            everything except DNS
80,443,8000-8100,!8080         a mix
```

La plage autorisée est **0-65535**. `99999` est une erreur, pas une omission silencieuse.

### Expressions régulières (`re:`)

Le préfixe `re:` est **obligatoire** - sans lui, un terme est une simple valeur. Ainsi, `chrome.exe`
est un nom de fichier (un point est un point), et non un motif d'expression régulière.

| Motif | Attrape |
|---|---|
| `re:^chrome` | les noms qui commencent par `chrome` |
| `re:^chrome\.exe$` | **exactement** `chrome.exe` (pas `chromedriver.exe`) |
| `re:^(chrome\|firefox)\.exe$` | exactement `chrome.exe` ou `firefox.exe` |
| `re:(node\|python)` | les noms qui contiennent `node` ou `python` |
| `re:^\d+$` | (dans un champ de port ou de PID) un nombre seul |
| `re:^10\.` | (dans un champ IP) les adresses qui commencent par `10.` |
| `!re:^chrome` | **tout sauf** les noms qui commencent par `chrome` |

Les motifs sont **insensibles à la casse** et cherchent une correspondance n'importe où
(`re.search`) - si vous voulez une correspondance du début à la fin, utilisez `^` et `$`.

**Une virgule à l'intérieur d'une expression régulière doit être échappée par une barre oblique
inverse** (`\,`), car la virgule sépare les termes :

```
re:^ch.{1\,8}e\.exe$          correct - {1,8} with a backslash before the comma
re:^ch.{1,8}e\.exe$           WRONG - it is split into "re:^ch.{1" and "8}e\.exe$"
```

Les deux moitiés sont des motifs valides, donc aucun avertissement n'apparaît : le champ
correspond sans bruit à autre chose.

### Cas qui piègent

* **`chrome` attrape aussi `chromedriver`, mais `chrome.exe` non.** Un nom seul est une
  *sous-chaîne* : le texte "chrome" apparaît dans `chromedriver.exe`, mais le texte "chrome.exe"
  n'y apparaît pas (on y trouve `chrome` + `driver.exe`). Donc `chrome.exe` -> uniquement
  `chrome.exe`. `chrome` -> `chrome.exe` **et** `chromedriver.exe`.
* **`chrome*` est plus large qu'il n'y paraît.** L'étoile signifie "n'importe quelle suite", donc
  `chrome*` attrape `chromedriver.exe` exactement comme `chrome`. Vous voulez exactement une seule
  application ? Utilisez `re:^chrome\.exe$` ou ajoutez une exclusion : `chrome, !chromedriver`.
* **`8*` dans un champ de port est un caractère générique appliqué au texte du nombre**, il attrape
  donc `8`, `80`, `8080` et `8443` - mais **pas** `443`. Vous vouliez presque toujours une plage :
  `8000-8999`. N'utilisez les caractères génériques de port qu'en connaissance de cause.
* **`80,443,!8080` équivaut simplement à `80,443`.** Une exclusion qui ne retranche rien n'est pas une
  erreur - elle est simplement inutile.
* **`!53` couvre aussi le trafic sans port** (par ex. ICMP/ping). "Tout sauf 53" signifie
  littéralement "tout ce qui n'est pas le port 53", et un paquet ICMP n'est pas le port 53. Si vous ne
  voulez que TCP/UDP, choisissez un autre type sous **Trafic**.
* **`80,!` est une erreur** : un `!` doit être suivi de quelque chose. Une place vide entre deux
  virgules est ignorée, donc `80,,443` se lit `80,443`. Un **champ entièrement** vide signifie
  "tout".
* **L'IP et le port se combinent avec ET.** `IP=10.0.0.0/8` + `port=443` signifie "le trafic vers le
  réseau 10.x **et en même temps** sur le port 443". Vous voulez "l'un ou l'autre" ? Laissez l'autre
  champ vide et faites deux exécutions.
* **`>chrome` est une erreur.** Les comparaisons portent sur des nombres (PID), pas sur des noms.
* **`2000-1000` est une erreur** (plage inversée), pas un ensemble vide.
* **Un caractère générique n'est pas une expression régulière.** Dans `chrome*`, l'étoile signifie
  "n'importe quelle suite". Dans `re:chrome*`, elle signifie "la lettre `e` répétée 0 fois ou plus".
  Si vous écrivez `re:`, vous écrivez une expression régulière.
* **Une répétition dans une répétition est refusée car trop lente**, par exemple `re:^(\w+)+$` ou
  `re:^([0-9:]+)+$`. Un tel motif peut prendre des secondes sur un seul nom ou une seule adresse qui
  correspond presque, et une adresse est vérifiée à chaque paquet. N'écrivez la répétition qu'une
  fois : `re:^\w+$`.

Chaque erreur de syntaxe est signalée **immédiatement** : dans l'interface, le champ devient rouge
avec la raison en dessous (dans la langue de l'interface), et la CLI se termine par un `error: ...`
lisible - jamais un silencieux "rien ne marche".

## Statistiques (ce que signifient les compteurs)

La page En direct compte en trois groupes. Chaque nombre est une somme depuis le début de la session.

| Dégâts aléatoires | ce qu'il compte |
|---|---|
| Perdus au hasard | abandonnés par **Perte** |
| Séries de paquets perdus | en combien de séries cette perte est arrivée (voir "Pertes d'affilée") |
| Corrompus, Dupliqués | paquets dont un bit a changé, paquets envoyés deux fois |
| Réordonnés | paquets repartis dans un autre ordre que celui de leur arrivée |
| Coupure de lien, Retardés par une coupure | abandonnés pendant une coupure, ou retenus par elle et remis plus tard |

| Limites et blocages | ce qu'il compte |
|---|---|
| Au-dessus de la limite de débit | abandonnés par le tampon plein d'une limite de débit. C'est normal quand un programme envoie plus que la limite ne laisse passer |
| Bloqués, Internet coupé, Réseau local coupé | abandonnés par ce que vous avez bloqué ou coupé |
| Oubliés par le routeur, Refusés par le routeur | arrivés trop tard (**Le routeur oublie après**), ou arrivés sans y être invités (**Laisser entrer seulement les réponses à ce que cet ordinateur a envoyé**) |
| Trop grands, Tentatives de connexion perdues | abandonnés par **Paquet le plus grand** et par **Tentatives de connexion perdues** |
| De connexions rompues, Connexions rompues | les paquets d'une connexion rompue, et combien ont été rompues |

| Perdus par ce programme | ce qu'il compte |
|---|---|
| Débordement de file | ce programme n'arrivait plus à suivre |
| Échec d'envoi | capturés, mais la connexion est tombée ou le pilote les a refusés |
| Rejetés à l'arrêt | ils attendaient encore quand la session s'est arrêtée |

Le dernier groupe, c'est ce programme qui perd vos paquets, pas le réseau que vous imitez. Il ne
fait **pas** partie de "Non remis". Quand l'un de ces compteurs n'est pas à zéro, une partie de la
perte que vous mesurez est de notre fait.

**Copier.** Quand vous pointez un compteur, un bouton de copie apparaît à côté. L'onglet Détails de
la session en a un à côté de chaque valeur, et **Tout copier** copie les détails et tous les
compteurs sous forme de texte. Il contient le nom et les adresses de cet ordinateur : relisez-le
avant de le transmettre.

### Reproduire un bug (l'onglet "Détails de la session")

Conçu pour que, après un bug, vous puissiez recréer exactement les mêmes conditions :

- **Graine** - même si vous laissez le champ Graine vide, le programme tire et mémorise
  une graine concrète. Saisissez-la plus tard dans le champ Graine et relancez pour obtenir les
  mêmes tirages.
- **Coupures répétables** - le motif de coupure de liaison est mesuré depuis le début de la
  session, donc avec les mêmes réglages il se répète à l'identique d'une exécution à l'autre (il ne
  dépend pas de l'horloge système).
- **Ce que la graine reproduit** - la graine reproduit les **décisions** du moteur (quels paquets
  sont abandonnés, corrompus, dupliqués, et de combien ils sont retardés), pas le **nombre de
  paquets**. Le trafic qui traverse la liaison dépend de ce que font vos applications et le système à
  ce moment-là, deux exécutions avec la même graine donnent donc les mêmes *proportions* (par ex.
  15,8 % de perte dans les deux) mais pas des compteurs identiques au paquet près. Pour les
  comparaisons en CI, utilisez des taux (%), pas des nombres de paquets bruts.
- **Début, Durée, Non remis, Maximum de paquets en attente, Pic réception/envoi** - un aperçu
  rapide de l'exécution.
- **Ce que compte "Non remis"** - la part du trafic que vous avez visé que **cet outil** a
  abandonnée, pour **chaque** raison que vous avez réglée : la perte aléatoire, la limite de débit,
  le blocage, ce que vous avez coupé, les coupures de lien, les connexions rompues et le routeur.
  Quand des programmes ou des serveurs sont choisis, seul leur trafic compte, de sorte que les
  autres applications ne peuvent pas le diluer. Les paquets que **l'outil** a jetés sont
  volontairement exclus - "Débordement de file", "Rejetés à l'arrêt" et "Échec d'envoi" sont ses
  propres défaillances, pas celles de la liaison, et ils ont leurs propres compteurs. Le
  `effective_loss_pct` du rapport est le même nombre, à côté de `packets_in_scope`.
- **Attente la plus longue dans le pilote** - le plus long temps qu'un paquet avait **déjà** attendu
  dans WinDivert quand cet outil l'a reçu. Il est mesuré, pas estimé : le pilote appose sur chaque
  paquet une heure de capture, et l'outil l'échantillonne 20 fois par seconde. Sur une machine au
  repos, c'est une fraction de milliseconde (mesuré ici : 0,05-0,16 ms). S'il augmente, l'outil
  ajoute un délai qui n'apparaît dans aucun autre compteur, car il se produit dans la file du
  pilote, en amont de la sienne - et dès qu'il atteint 50 ms, l'outil le dit au-dessus de la page,
  dans le journal et dans la liste d'événements. Vide avec `--simulate`, qui n'a pas de pilote.
- **Il mesure cette machine, pas Internet.** L'outil voit les paquets qui traversent la pile réseau
  de cet ordinateur, donc un paquet perdu sur le réseau - la réponse qui n'est jamais revenue - n'arrive
  jamais ici et rien ici ne peut le compter. Un ping propre de 30 paquets qui perd une réponse montre
  **59** paquets sur la ligne de connexion et **zéro** abandon, et les deux chiffres sont justes :
  30 requêtes sont parties, 29 réponses sont revenues, et l'outil n'en a cassé aucune. La perte de
  bout en bout, ce sont les chiffres de votre propre application (ou le "Lost" de `ping`) qui la
  donnent.
- **Téléchargé, Envoyé, Données transférées** - combien de données le programme a reçues et envoyées
  depuis le début, avec le débit moyen. (Le rapport contient aussi les "attempted MB" - ce que
  l'application voulait envoyer avant que la perte et les limites soient soustraites.)
- **Événements** - avec l'heure de chacun : démarrage, réglages modifiés, étapes de scénario, connexions
  rompues et les bugs que vous avez marqués, avec vos notes.
- **Marquer un bug** - cliquez exactement au moment où vous voyez le bug. L'heure est notée, et vous
  pouvez ajouter quelques mots.
- **Copier pour le rapport de bug** - un texte pour votre outil de suivi des bugs : le réseau avec ses
  valeurs, chaque changement avec son heure, vos bugs avec les notes et une commande pour chaque réseau
  où un bug a été vu. Le nom et les adresses de cet ordinateur n'y figurent pas.
- **Enregistrer le rapport de reproduction...** - un seul fichier JSON qui contient tout : graine,
  tous les réglages, compteurs, métriques, journal d'événements, connexions et une **commande CLI
  prête à l'emploi** qui recrée les conditions. Il consigne aussi **la file WinDivert derrière
  laquelle la session a tourné** (`session.driver_queue` : longueur, temps et taille). C'est le
  tampon propre au pilote, en amont de celui de cet outil, et les trois valeurs sont des plafonds,
  pas un délai fixe : tant que l'outil suit, les paquets y attendent à peine (voir **Attente la plus
  longue dans le pilote** plus haut). Elle ne se remplit que lorsque l'outil prend du retard. Alors
  les paquets attendent plus longtemps, et une fois qu'elle est pleine, le pilote les abandonne
  avant que cet outil les voie. Une file plus petite ne supprimerait pas cette attente, elle la
  transformerait en paquets perdus qu'aucun compteur ne peut montrer, c'est pourquoi l'outil laisse
  les réglages propres au pilote tranquilles. Un rapport venant d'une machine que vous n'avez pas
  sous les yeux dit quelle file a produit ses chiffres. Les trois mêmes valeurs vont dans le journal
  au début.
- **Copier la commande CLI** - directement dans le presse-papiers :
  `BeanNetworkTester.exe --seed ... --loss ... --duration ...` (la commande s'adapte à la version :
  depuis le dépôt, vous obtenez `python bean_network_tester.py ...`).
- **Ce que décrivent le rapport et la commande** - la dernière session, pas le formulaire : les
  réglages avec lesquels elle a commencé, mis à jour par chaque **Appliquer les changements**, avec sa
  graine et son scénario (`--scenario`, plus `--loop` s'il tournait en boucle). Un changement que
  vous avez saisi sans l'appliquer est laissé de côté, de même qu'un réseau choisi après la session.
  Pendant un scénario, **Appliquer les changements** devient la base sur laquelle ses étapes suivantes
  se construisent, la commande reprend donc aussi ces réglages. Un scénario fourni avec le programme
  est nommé à partir du dossier du programme (`scenarios\...` depuis les sources,
  `_internal\scenarios\...` à côté du `.exe`), et la commande le retrouve depuis n'importe quel
  dossier où vous l'exécutez. Tout autre fichier est nommé par le chemin que vous avez choisi. Avant
  la première session, **Copier la commande CLI** copie les réglages du formulaire.

## Fichier de configuration

**Fichier de paramètres**, sur la page Simulation, enregistre tous les réglages en JSON et les
recharge. Le même fichier fonctionne en CLI via `--config`. Ordre de priorité : valeurs par défaut <
fichier < profil < options.

Chaque valeur est vérifiée selon son type à la lecture du fichier, et une étape de scénario l'est de
la même façon. Un interrupteur (`lan_mode`, `internet_only`, `narrow_filter`...) vaut `true` ou
`false`, ou `1` ou `0`. Le texte `"false"` est refusé, il n'est pas lu comme "activé". `filter` est
l'un des choix de `--filter`, et `seed` est un nombre entier (`-1` pour une graine aléatoire). Une
valeur du mauvais type arrête la CLI avec le code `3` et nomme le réglage. La fenêtre affiche le même
message et laisse le formulaire tel qu'il était.

## Mode ligne de commande (CLI)

La CLI s'exécute **depuis le même `BeanNetworkTester.exe`** que l'interface : le lancer avec n'importe
quel argument démarre le mode texte (pas de fenêtre), et sans argument la fenêtre s'ouvre.
Les messages et `--help` sont toujours en anglais.

```bat
:: GUI
BeanNetworkTester.exe

:: CLI (from the same exe)
BeanNetworkTester.exe --loss 5 --latency 100 --down 1024 --target chrome.exe
BeanNetworkTester.exe --preset "3G network" --duration 60
```

> Vous travaillez depuis le dépôt (sans compilation) ? Partout, remplacez `BeanNetworkTester.exe` par
> `python bean_network_tester.py` - toutes les options et tous les codes de sortie sont identiques.

### Codes de sortie (le contrat CI/CD)

Chaque façon de se terminer a son propre code - un pipeline n'a pas besoin d'analyser du texte :

| Code | Nom | Quand |
|---|---|---|
| `0` | ok | la session s'est exécutée et toutes les vérifications ont réussi |
| `1` | runtime | impossible de démarrer (pas de `pydivert`, pilote, défaillance du moteur) |
| `2` | usage | ligne de commande incorrecte (option inconnue, mauvais type) - le code d'argparse |
| `3` | config | réglages invalides : expression, planification, plage, profil, fichier de configuration |
| `4` | scenario | le fichier de scénario est absent ou mal formé |
| `5` | io | un artefact n'a pas pu être écrit (rapport de reproduction, configuration enregistrée) |
| `6` | assertion | l'exécution a abouti mais `--min-packets` / `--fail-on-no-traffic` n'est pas passé |
| `7` | permission | les droits d'administrateur (Windows), ou root ou CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN et CAP_NET_RAW (Linux), sont requis et absents |
| `130` | interrupted | Ctrl+C (SIGINT) |
| `143` | terminated | SIGTERM (annulation d'une tâche, `docker stop`), Ctrl+Break, ou fermeture de la fenêtre de la console |

`BeanNetworkTester.exe --help` affiche les mêmes codes.

### Sortie : les journaux sur stderr, les données sur stdout

- **stderr** - le journal lisible par l'humain, préfixé `[bean]` (démarrage, graine, erreurs, raison
  de l'arrêt),
- **stdout** - les données : lignes de rapport, et avec `--format json` du **NDJSON** (un objet JSON
  par ligne : un objet `start` dès que la capture tourne, des objets `sample` successifs, puis un
  `summary` final avec le code de sortie, la graine et la commande de reproduction). Un programme qui
  lance celui-ci peut attendre `start` avant d'envoyer le trafic qu'il veut ralentir.

```bat
BeanNetworkTester.exe --simulate --duration 30 --format json > run.ndjson
```

### Tous les paramètres de la CLI

**Dégradation de la liaison**

| Option | Unité | Description |
|---|---|---|
| `--loss` | % | pourcentage de paquets abandonnés |
| `--loss-burst` | paquets | nombre moyen de paquets perdus à la suite (0 = perte répartie uniformément). Façonne `--loss`, ne s'y ajoute pas |
| `--corrupt` | % | pourcentage de paquets dont un bit est inversé |
| `--dup` | % | pourcentage de paquets envoyés deux fois |
| `--latency` | ms | délai fixe ajouté à chaque paquet |
| `--jitter` | ms | variation aléatoire du délai (+/-) |
| `--down` `--up` | KB/s | limite de débit (0 = pas de limite) |
| `--buffer` | ms | tampon de la liaison pour la limite de débit (0 = pas de limite). Borne le délai de file d'attente, l'excédent part sous "Au-dessus de la limite de débit" |
| `--spike-prob` `--spike-ms` | % / ms | avec la probabilité donnée, ajoute un délai supplémentaire |
| `--syn-drop` | % | pourcentage de paquets TCP SYN abandonnés |
| `--max-size` | B | "trou noir MTU" - abandonne les paquets plus grands que N octets (0 = désactivé) |
| `--nat-timeout` | s | après N s de silence, la correspondance NAT "disparaît" (0 = désactivé) |
| `--nat-filter` `--nat-filter-any-port` | - | ne laisser entrer que les réponses, comme un routeur domestique : l'UDP venant d'où cet ordinateur n'a pas d'abord envoyé et les connexions TCP qu'il n'a pas ouvertes sont abandonnés (comptés comme "Refusés par le routeur"). Avec `--nat-filter-any-port` en plus (seul, il ne change rien), tout port d'une adresse vers laquelle cet ordinateur a envoyé peut répondre. À viser avec `--dst-ip` |
| `--rst-prob` `--rst-cooldown` | % / s | pourcentage de connexions coupées par RST et durée pendant laquelle la coupure est maintenue |
| `--flap-period` `--flap-down` | s / % | coupure cyclique de la liaison : à quelle fréquence et sur quelle fraction de la période |
| `--rate-schedule` | - | débit variable : `"time:download:upload,..."` en KB/s, en boucle. Durée supérieure à 0 et d'au plus 86400 s, débits de 0 (pas de limite) à 10000000 |
| `--asym` | - | donne à l'envoi ses propres valeurs. Sans cette option, un seul jeu de nombres s'applique dans les deux sens, ce qui est le comportement par défaut |
| `--loss-up` `--corrupt-up` `--dup-up` | % | les trois mêmes dégradations, pour les paquets que cette machine ENVOIE. Utilisés uniquement avec `--asym` |
| `--latency-up` `--jitter-up` | ms | le délai et sa variation, pour les paquets que cette machine ENVOIE. Utilisés uniquement avec `--asym` |
| `--spike-prob-up` `--spike-ms-up` | % / ms | le délai plus long occasionnel, pour les paquets que cette machine ENVOIE. Utilisés uniquement avec `--asym` |
| `--ipv4-only` `--ipv6-only` | - | ne dégrade qu'une seule famille d'adresses. L'autre continue de circuler sans être touchée - cela vise l'outil, cela ne bloque pas un protocole. Fonctionne aussi avec `--dst-ip` vide, c'est-à-dire toutes les adresses. Les deux options à la fois s'excluent mutuellement, rien n'est dégradé, et le journal le dit |
| `--lan-mode` | - | mode LAN : coupe Internet (adresses publiques), conserve le réseau local |
| `--internet-only` | - | son miroir : coupe le réseau local (10.x, 172.16-31.x, 192.168.x, lien local, CGNAT), conserve Internet. Le bouclage continue de fonctionner. Attention : le DNS demandé à votre routeur est du trafic local, Internet peut donc cesser de fonctionner avec lui |
| `--narrow-filter` | - | pousse `--dst-ip`/`--dst-port` dans le filtre WinDivert pour que le pilote ne remette jamais du trafic qui ne pourrait pas être dégradé (bien plus rapide à débit de paquets élevé). Uniquement au début. Tant qu'il est actif, En direct et Connexions ne couvrent que le trafic restreint. Avec `--nat-filter-any-port`, la restriction porte sur l'adresse, pas sur le port |

**Ciblage** (les trois acceptent la [syntaxe de filtre](#syntaxe-des-filtres-processus--ip--port)
complète : listes, plages, `!`, `>`, `<`, `>=`, `<=`, caractères génériques, `re:`, et `--dst-ip`
accepte en plus le CIDR)

| Option | Description | Exemples |
|---|---|---|
| `--target` | processus : nom, PID, plage de PID, caractère générique, expression régulière | `--target chrome.exe`<br>`--target "chrome,!chromedriver"`<br>`--target ">1000"` |
| `--dst-ip` | adresses IP distantes (IPv4 et IPv6) | `--dst-ip 1.2.3.4`<br>`--dst-ip "10.0.0.1-10.0.0.50,!10.0.0.7"`<br>`--dst-ip "192.168.1.0/24"`<br>`--dst-ip "2001:db8::/32"` |
| `--dst-port` | ports distants (0-65535) | `--dst-port 443`<br>`--dst-port "80,443,8000-8100"`<br>`--dst-port "!53"`<br>`--dst-port ">1024"` |
| `--filter` | quel trafic capturer, tout simplement (IPv4 + IPv6) : `both,no-loopback,out,in,tcp,udp,ping,loopback` | `--filter tcp` |

**Blocage (pare-feu)** - abandonne tout le trafic vers les destinations choisies. Le blocage se
déclenche sur **IP OU port** (un champ vide est ignoré, donc `--block-port 443` seul bloque le 443
vers n'importe quelle adresse). Même [syntaxe de filtre](#syntaxe-des-filtres-processus--ip--port)
que ci-dessus. Il respecte le ciblage par processus (ne bloque que le trafic de la cible).

| Option | Description | Exemples |
|---|---|---|
| `--block-ip` | bloque des adresses IP distantes (IPv4 et IPv6) | `--block-ip 1.2.3.4`<br>`--block-ip "10.0.0.0/8,!10.0.0.1"` |
| `--block-port` | bloque des ports distants (0-65535) | `--block-port 443`<br>`--block-port "80,443,8000-8100"` |
| `--block-reject` | refuse les connexions TCP bloquées au lieu de les abandonner en silence | `--block-port 443 --block-reject` |

**Refusé ou ignoré** - par défaut, une connexion bloquée ne reçoit aucune réponse, et le
programme que vous testez attend jusqu'à abandonner de lui-même. Avec `--block-reject`, elle est
refusée à la place, et le programme signale "connection refused" en deux secondes environ, comme
il le ferait pour un port réellement fermé. Ce sont deux chemins de code différents dans la plupart
des applications, et une suite de tests qui n'en a jamais vu qu'un seul n'a testé que celui-là.
Le refus couvre les **connexions que cet ordinateur initie, en TCP** : le trafic UDP, et les
connexions qui arrivent de l'extérieur, restent bloqués en silence.

> Dans `cmd.exe`/PowerShell, **mettez l'expression entre guillemets** si elle contient une virgule,
> `!`, `>`, `<`, `*` ou `^` - sinon l'interpréteur de commandes la comprend à sa façon (`cmd.exe`
> supprime un `^` isolé, si bien que `re:^edge` arriverait sous la forme `re:edge`). La commande qui
> recrée la session (`Copy CLI command` et la ligne `Reproduce:`) les met entre guillemets pour vous.

**Exécution et rapports**

| Option | Description |
|---|---|
| `--preset NAME` | profil prêt à l'emploi par identifiant canonique ou par un nom dans n'importe quelle langue de l'interface |
| `--config FILE` / `--save-config FILE` | charge / enregistre les réglages (JSON, partagé avec l'interface) |
| `--scenario FILE` `--loop` | un scénario chronologique (JSON) et sa lecture en boucle |
| `--seed N` | graine d'aléa - la même exécution peut être répétée |
| `--duration TIME` | **durée d'exécution** : des secondes ou, par exemple, `30m`, `1h30m` ou `1:30:00` (0 = jusqu'à Ctrl+C, ou jusqu'à ce qu'une chronologie `--scenario` soit épuisée). Le même champ existe dans l'interface ("Session") |
| `--row-limit N` | un réglage **propre à l'interface** : nombre maximal de lignes dans les tables (0 = pas de limite, 50 000 par défaut). En CLI sans fenêtre, il ne fait rien - il est seulement enregistré dans le fichier de configuration et prend effet quand cette configuration est ouverte dans l'interface. L'équivalent de "Lignes du tableau des connexions" dans les paramètres |
| `--interval N` | fréquence des rapports, en secondes (supérieure à 0, au plus 86 400 - le même plafond que `--duration`, de sorte qu'un intervalle qui ne pourrait jamais se déclencher est refusé au lieu d'être accepté) |
| `--log-conns` | affiche les connexions observées à la fin |
| `--repro-out FILE` | enregistre un rapport de reproduction (JSON) |
| `--simulate` | trafic synthétique à la place d'une vraie capture (sans pilote de capture, sans droits d'administrateur ni de root) |
| `--gui` | ouvre l'interface. Valide **seule uniquement** - l'interface a ses propres commandes, la combiner avec des options de réglages est donc une erreur d'usage (sortie 2) plutôt qu'une exécution silencieuse sans fenêtre |
| `--mcp` | permet à une application d'assistant IA (Claude Desktop, Claude Code, VS Code et d'autres) de lancer le programme et de dialoguer avec lui par l'entrée et la sortie standard. Valide **seule uniquement** - c'est ainsi que l'application lance le programme, la combiner avec d'autres options est donc une erreur d'usage (sortie 2). Chaque requête est refusée tant que les interrupteurs de **Paramètres > Assistants IA** sont éteints |
| `--version` | affiche la version et quitte |

**Sortie et diagnostics**

| Option | Description |
|---|---|
| `-v`, `--verbose` | journalise ce que fait le programme : réglages effectifs, filtres compilés, ports de processus résolus, étapes de scénario, ouverture et fermeture du pilote |
| `-q`, `--quiet` | erreurs uniquement : ni journal ni rapports périodiques |
| `--log-level {error,warn,info,debug}` | niveau de journalisation explicite (remplace `-v`/`-q`) |
| `--log-file FILE` | ajoute aussi le journal (et les rapports) à un fichier - un artefact de CI prêt à l'emploi |
| `--format {text,json}` | format de stdout : texte lisible ou NDJSON pour un pipeline |

**Pour la CI/CD**

| Option | Description |
|---|---|
| `--dry-run` | vérifie la configuration et quitte (ne touche pas au pilote, ne fait passer aucun trafic) - idéal pour valider des fichiers de configuration dans un pipeline. Un `--scenario` est lui aussi lu et validé, de sorte que l'essai à blanc et l'exécution réelle concordent |
| `--print-config` | affiche les réglages effectifs (après `defaults < file < preset < flags`) en JSON et quitte |
| `--min-packets N` | quitte avec le code `6` si moins de N paquets ont été interceptés |
| `--fail-on-no-traffic` | raccourci pour `--min-packets 1` - **détecte un filtre qui n'a rien intercepté** |
| `--stop-on-stdin-close` | termine la session quand l'entrée standard se ferme, comme une fin normale : le résumé est écrit et son `stop_reason` vaut `stdin`. Un programme qui lance celui-ci l'arrête en fermant le tube, et si ce programme meurt, la session s'arrête aussitôt au lieu de continuer jusqu'à `--duration` |
| `--doctor` | vérifie l'environnement (administrateur, `pydivert`, état du pilote WinDivert, restes dans `%TEMP%`, possibilité d'écrire dans le dossier du programme sans droits d'administrateur, finesse de mesure du temps par l'horloge) et quitte |
| `--cleanup-driver` | décharge un pilote WinDivert bloqué (libère le fichier `.sys` verrouillé **sans redémarrer le système**) et quitte. Chaque ligne dit ce qu'il est advenu d'un service. Le code de sortie est `0` même si un service n'a pas pu être arrêté |

Ordre de priorité : **defaults < `--config` < `--preset` < flags**. Liste complète :
`BeanNetworkTester.exe --help`.

### Exemples de ciblage

```bat
:: only the browser, but not its test driver
BeanNetworkTester.exe --loss 10 --target "chrome,!chromedriver"

:: only HTTPS traffic to a test server and its backup address
BeanNetworkTester.exe --latency 300 --dst-ip "10.0.0.5,10.0.0.9" --dst-port 443

:: the whole test subnet except one host, on application ports
BeanNetworkTester.exe --down 128 --dst-ip "10.0.0.0/24,!10.0.0.1" --dst-port "8000-8100"

:: everything EXCEPT DNS (so name resolution works while the rest breaks)
BeanNetworkTester.exe --loss 20 --dst-port "!53"

:: high-PID processes, traffic to IPv6
BeanNetworkTester.exe --jitter 80 --target ">1000" --dst-ip "2001:db8::/32"
```

### Exemples de blocage (pare-feu)

```bat
:: cut the app off from an external API (the server is "down")
BeanNetworkTester.exe --block-ip 203.0.113.10

:: block all HTTPS - see how the app copes with no connection
BeanNetworkTester.exe --block-port 443

:: block several ports OR the whole backend subnet (blocking is IP OR port)
BeanNetworkTester.exe --block-port "8080,9090" --block-ip 203.0.113.0/24

:: impair only your app's traffic, and cut its link to the payment server entirely
BeanNetworkTester.exe --latency 200 --target myapp.exe --block-ip 198.51.100.7
```

### Le mode `--simulate` (test sans Windows et sans administrateur)

Un aperçu sur du trafic synthétique - n'exige ni WinDivert ni privilèges :

```bat
BeanNetworkTester.exe --simulate --down 500 --loss 10 --duration 4 --interval 1
```

### Répétabilité et scénarios depuis la CLI

```bat
BeanNetworkTester.exe --simulate --seed 42 --loss 20 --duration 10
BeanNetworkTester.exe --simulate --scenario scenarios/cafe-wifi.json
```

`scenarios/<name>.json` (ou `_internal\scenarios\<name>.json`) ouvre depuis n'importe quel dossier un
scénario fourni avec le programme. Si le dossier courant contient un fichier sous ce chemin, c'est ce
fichier qui est utilisé.

La graine garantit des **décisions identiques paquet par paquet** pour la même séquence de paquets.
Les étapes d'un scénario sont cumulatives (chacune modifie l'état), et `action: reset_tcp` coupe les
connexions TCP à ce moment-là. Le fichier de scénario est **validé à son ouverture** - un JSON
quelconque se termine par une erreur lisible, et non par un "scenario with 0 steps", et les réglages
d'une étape sont vérifiés selon les mêmes règles que le formulaire, si bien qu'une valeur que le
programme ne peut pas utiliser est nommée avec son numéro d'étape au lieu d'arrêter l'exécution en
cours de route.

Chaque exécution de la CLI se termine en affichant la **graine effective** et une commande prête à
l'emploi pour la reproduire - avec le fichier `--scenario` tel que vous l'avez saisi, `--loop` et
`--simulate` lorsque l'exécution les avait - et `--repro-out file.json` enregistre le rapport de
reproduction complet avec la même commande.

## Assistants IA (MCP)

Une application d'assistant IA sur cet ordinateur peut planifier un test avec vous, vérifier quels
programmes utilisent le réseau, lancer un test sur un programme et lire ce qu'il a changé. Cela
fonctionne avec Claude Desktop, Claude Code, Codex et l'application de bureau ChatGPT, Copilot
dans VS Code, Gemini CLI, Grok Build, Kimi Code, Qwen Code et d'autres applications compatibles
MCP. C'est **désactivé tant que vous ne l'activez pas**, et rien n'écoute sur le réseau :
l'application d'assistant lance elle-même le programme (`--mcp`) et dialogue avec lui par l'entrée
et la sortie standard.

**Mise en place.** Ouvrez **Paramètres > Assistants IA**, choisissez votre application sous
**App d'assistant IA** et copiez le texte de configuration affiché en dessous. Le texte dit où il
va - pour Claude Code, c'est une commande à lancer dans un terminal, pour la plupart des autres
applications, quelques lignes à ajouter à un fichier de réglages. Activez ensuite les
interrupteurs :

- **Autoriser les assistants IA à lire et à planifier** - l'assistant voit l'état et les réglages du
  programme, quels programmes utilisent le réseau avec leurs adresses et leurs ports, comment se
  portent leurs connexions, vos cartes réseau et vos réglages de proxy (sans mots de passe) et si un
  port est libre. Il peut planifier un test avec vous, mais pas en lancer un.
- **Les autoriser aussi à lancer des tests et des vérifications réseau** - l'assistant peut aussi
  lancer et arrêter des tests qui ralentissent ou bloquent le trafic d'un programme, d'une adresse
  ou d'un port qu'il nomme, et lancer les vérifications réseau de la page Outils : Ping, Scan de
  ports, NAT et STUN, Appareils, Où est le problème ?, Lag en charge et Comparer des serveurs. Un
  test a toujours besoin d'une cible. Un test qui ralentirait aussi l'application d'assistant
  elle-même ne démarre que si vous dites à l'assistant qu'il le peut. Cet interrupteur ne fonctionne
  que tant que le premier est activé.

**Où ses tests s'exécutent.** Tant que la fenêtre est ouverte, les tests de l'assistant s'y
exécutent : vous voyez chacun d'eux, et **Arrêter la session** l'arrête. Si vous modifiez un tel
test et appuyez sur **Appliquer les changements**, il devient votre test, et l'assistant ne peut
plus le modifier ni l'arrêter. Un test simulé, et un test que l'assistant demande de lancer en
arrière-plan, tourne au contraire comme un programme à part : la fenêtre ne l'affiche pas et ne
l'arrête pas. Fenêtre fermée, un vrai test sous Windows exige que l'application d'assistant tourne
en tant qu'administrateur, et sous Linux le système peut demander votre mot de passe avant chaque
test. Un test simulé n'a besoin ni de l'un ni de l'autre.

**Sans droits d'administrateur (ou root sous Linux)**, certaines vérifications voient moins. Les
programmes des autres comptes apparaissent sans nom. Sous Windows, Scan de ports affiche un port UDP
fermé comme sans réponse, et Santé TCP ne fonctionne pas. Certains systèmes Linux ne laissent pas
une personne envoyer un ping. L'assistant apprend lesquelles de ces limites s'appliquent sur votre
ordinateur, pour planifier en conséquence ou vous dire quoi changer.

**Arrêter.** Désactiver un interrupteur, ou quitter l'application d'assistant, arrête en moins
d'une seconde les tests qu'elle a lancés. Ses vérifications n'envoient plus rien, mais une requête
déjà envoyée attend encore sa réponse. Une vérification longue, comme l'analyse de nombreux ports,
continue en arrière-plan après les 20 premières secondes : l'assistant en demande le résultat plus
tard, ou l'arrête.

**Ce qui quitte votre ordinateur.** Ce que le programme dit à l'assistant - résultats de tests, noms
de programmes, adresses - va au service d'IA qu'utilise l'application d'assistant. **NAT et STUN**
et **Où est le problème ?** ne transmettent pas à l'assistant les adresses publiques de ce réseau.
**Appareils** lui donne les adresses, les fabricants et les noms réseau des appareils, mais pas
leurs adresses matérielles (MAC), ni d'adresses publiques, ni les noms que vous leur avez donnés.
Tant que les deux interrupteurs sont activés, n'importe quel programme qui tourne sous votre compte
utilisateur peut demander un test à la fenêtre ouverte de la même façon, alors désactivez-les quand
vous n'utilisez pas d'assistant.

## Colonnes de la page Connexions

Vingt-trois colonnes. Cliquez sur le nom d'une colonne pour trier, et pointez-le pour lire la même
explication qu'ici. Onze sont affichées au départ. Les autres attendent derrière le bouton
**Colonnes**.

| colonne | ce qu'elle contient |
|---|---|
| Programme | Le programme qui a ouvert la connexion. `Inconnu` signifie que le système n'a pas donné le nom - exécutez en tant qu'administrateur. |
| PID (masquée au départ) | Identifiant du processus qui possède le port local, résolu au moment où le paquet a été capturé. |
| Protocole | Protocole de transport : TCP / UDP / ICMP / IP. |
| ICE (masquée au départ) | Pour un appel ou une autre connexion ICE (WebRTC et semblables) : quel chemin est cette connexion, lu dans ses messages STUN. `LAN` - des vérifications vers une adresse de ce réseau. `NAT` - des vérifications vers l'adresse publique de ce réseau, que le routeur renvoie vers l'intérieur. `WAN` - des vérifications vers l'adresse publique de quelqu'un d'autre. `TURN` - la connexion à un relais TURN. `STUN` - une question à un serveur STUN sur l'adresse publique de ce réseau. Vide quand la connexion n'a porté aucun STUN. Un relais TURN sur TCP ou TLS n'est pas reconnu. |
| Adresse distante | L'adresse avec laquelle cette machine communique. Un clic droit sur une ligne permet de ne toucher que cette adresse. |
| Réseau (masquée au départ) | Où se trouve l'adresse distante. `LAN` - une adresse privée, donc ce réseau ou un VPN. `multicast` - un groupe d'appareils de ce réseau, qui sert aux imprimantes, téléviseurs et autres à se trouver. `ce PC` - un programme d'ici qui parle à un autre programme d'ici. `internet` - tout le reste, y compris un appareil de la maison joint par son adresse IPv6 publique, car seule l'adresse est examinée. Cherchez `net:lan` (ou `net:internet`...) pour ne voir qu'une sorte. |
| Port distant | Port côté distant (443 = HTTPS, 53 = DNS, 80 = HTTP). Vide pour le trafic sans port, comme le ping. |
| Port local | Port sur cette machine - ce qui relie la connexion à un processus. Vide pour le ping/ICMP, ce qui explique aussi pourquoi ces lignes n'ont généralement pas de nom de processus. |
| Paquets | Paquets vus sur cette connexion depuis son apparition. |
| Concernée | Quelle part de la connexion la session a **touchée**, au lieu de seulement l'observer : `oui` si ce sont tous ses paquets, `non` si aucun, et une part comme `97%` (ou `<1%`) quand vos choix en ont laissé certains de côté. La valeur reste après la fermeture de la connexion. Sans aucun choix, tout est touché. |
| Non remis | Paquets abandonnés sur cette connexion par ce que vous avez réglé (perte, limite de débit, une coupure, blocage, connexions rompues...). |
| Non remis, % | La part des paquets de cette connexion qui ont été abandonnés. En dessous de 0,1 pour cent, elle affiche `<0.1`, donc `0` veut toujours dire que rien n'a été abandonné. |
| Téléchargé | Données qui ont réellement **atteint** le programme. |
| Envoyé | Données qui ont réellement **quitté** cette machine. |
| Au total (masquée au départ) | Le reçu et l'envoyé, ensemble. |
| Réception, capturée (masquée au départ) | Données que l'outil a **capturées** en entrée, avant toute dégradation - ce que la connexion offrait. |
| Envoi, capturé (masquée au départ) | Données que l'outil a **capturées** en sortie - ce que l'application a essayé d'envoyer. |
| Paquet moyen (masquée au départ) | Taille moyenne d'un paquet sur cette connexion (total d'octets / paquets). |
| Débit moyen (masquée au départ) | Données passées par seconde, en moyenne, du premier au dernier paquet de cette connexion - pas la vitesse du moment. Vide pour une connexion de moins d'une demi-seconde. L'unité est celle choisie dans les Paramètres. |
| Durée (masquée au départ) | Le temps entre le premier et le dernier paquet de cette connexion dans cette session. |
| Silence depuis (masquée au départ) | Le temps depuis le dernier paquet. Cesse de compter quand la session s'arrête. |
| Premier paquet (masquée au départ) | Heure à laquelle cette session a vu le premier paquet de la connexion, selon l'horloge de cette machine - à comparer avec le journal d'un serveur. Une connexion ouverte avant le début de la session est plus ancienne. Si c'était un autre jour, la date est affichée aussi. |
| Dernier paquet (masquée au départ) | Heure du dernier paquet de la connexion jusqu'ici, selon l'horloge de cette machine. Si c'était un autre jour, la date est affichée aussi. |

**Les cinq colonnes de trafic portent leur propre unité.** Chaque cellule est affichée dans celle de
B, KB, MB ou GB qui lui convient, si bien qu'un flux de 5 GB se lit `5.00 GB` au lieu de `5242880.0`
et qu'une réponse DNS de quatre-vingt-dix octets se lit `90 B` au lieu de `0.0`. La ligne sous le
tableau fait de même pour ses totaux. **Paquet moyen** reste en octets. Le tri et l'export CSV ne
sont pas affectés - tous deux travaillent sur le nombre brut d'octets, jamais sur le texte de la
cellule.

**"Téléchargé" et "Réception, capturée" forment une paire.** Quand rien n'est changé, elles sont
égales. Avec de la perte ou une limite de débit elles se séparent, et **l'écart entre elles
représente les dégâts causés à cette connexion**.

**Quel chemin un appel a pris.** Un agent ICE essaie plusieurs chemins vers son correspondant à la
fois et en garde un, donc un appel peut afficher quatre ou cinq lignes avec une étiquette dans la
colonne **ICE**. Un appel qui était déjà en cours quand la session a démarré reçoit ses étiquettes
quelques secondes plus tard, à la prochaine vérification qu'il envoie pour garder la connexion, et
son relais aussi. Une fois par seconde, le programme regarde les connexions étiquetées qui ont porté
des médias et combien chacune a livré pendant les trois dernières secondes (1500 octets ou plus
comptent comme des données, et les vérifications qui maintiennent un appel en vie en font bien
moins). Une connexion est nommée dès qu'elle mène deux secondes de suite, et celle qui est nommée
garde sa place tant qu'elle porte encore des données, sauf si une autre en porte plus du double.
Chaque changement met une entrée `CHEMIN` dans la liste des événements, par exemple
`ICE path: LAN 192.168.0.20:50000 -> TURN 203.0.113.10:3478`, et dans le rapport de reproduction.
Quand aucun chemin n'a porté de données pendant cinq secondes, l'entrée indique
`ICE path: no data (was ...)`. Un chemin que cette session bloque ne livre rien, il n'est donc
jamais celui qui est nommé. Cherchez avec `ice:turn` (ou `ice:lan`, `ice:nat`...) pour ne voir qu'un
seul type de chemin.

## Exports CSV

**Exporter en CSV** sur la page En direct demande ce que vous voulez : **Compteurs et détails de la
session...**, **Débit au fil du temps (la dernière heure au plus)...** ou **Événements...** vont
chacun dans un fichier que vous choisissez. **Ajouter une ligne avec les compteurs à
bean_network_tester_stats.csv** fait autre chose : une ligne de plus à chaque fois dans ce seul
fichier de votre propre dossier, `%LOCALAPPDATA%\BeanNetworkTester`, avec vos réseaux et l'état de
la fenêtre (ou à la racine du projet quand on exécute depuis les sources), pour comparer des
sessions. **Exporter en CSV** sur la page Connexions demande où enregistrer et propose un nom avec
la date et l'heure, dans le dernier dossier utilisé (votre propre dossier la première fois). Le
programme écrit le chemin complet dans le journal à chaque enregistrement. Votre propre dossier est
tenu hors du dossier du programme pour que la mise à jour du programme - à la main ou par un
gestionnaire de paquets, qui remplace ce dossier - ne puisse pas emporter vos fichiers avec lui.
Définissez `BEAN_DATA_DIR` sur un dossier de votre choix pour tout garder ailleurs, par exemple sur
la même clé qu'une copie portable.

Le dossier appartient au compte Windows sous lequel le programme s'exécute. Sur un compte sans
droits d'administrateur, accepter l'invite d'élévation exécute le programme sous le compte
administrateur dont le mot de passe a été saisi, et il utilise alors le dossier de CE compte - les
réseaux que vous avez enregistrés sans élévation ne sont donc pas ceux que vous voyez avec elle.
"À propos" et `--doctor` affichent tous deux le dossier utilisé, pour que vous puissiez toujours
savoir lequel vous regardez. Pour donner à tous les comptes de la machine un dossier commun, un
administrateur peut définir `BEAN_DATA_DIR` comme variable d'environnement système.

| | **Une ligne avec les compteurs** (En direct) | **Exporter en CSV** (Connexions) |
|---|---|---|
| fichier | `bean_network_tester_stats.csv` | celui que vous choisissez - proposé sous le nom `bean_network_tester_connections_<date>_<heure>.csv` |
| mode | **Ajoute** une ligne à chaque fois - un journal à partir duquel construire un graphique sur plusieurs exécutions | **Un fichier par export** - un instantané de la table telle qu'elle est maintenant (choisir un fichier existant le remplace) |
| écriture | atomique (fichier temporaire + renommage), donc un plantage en cours d'écriture ne peut pas le tronquer | idem |
| votre recherche / tri | sans objet | **respectés** - le fichier correspond à ce que vous regardiez |
| "Compter seulement le trafic choisi" | **ignoré volontairement** - voir ci-dessous | **respecté** |
| "Lignes du tableau des connexions" (Paramètres) | sans objet | **ignoré** - toutes les lignes filtrées sont exportées, pas seulement celles qui sont dessinées |
| les colonnes changent d'une version à l'autre | l'ancien fichier est renommé avec un horodatage et un nouveau est commencé, pour que les lignes ne se décalent jamais sous un en-tête périmé | sans objet |
| encodage | UTF-8 sans marque d'ordre des octets. Ouvert par double-clic, Excel lit un tel fichier dans la page de codes Windows et abîme les lettres qui en sortent (noms de processus en polonais ou en chinois). Ouvrez-le via **Données > Obtenir des données > À partir d'un fichier > À partir du texte/CSV** (**Data > Get Data > From File > From Text/CSV** dans Excel en anglais) et réglez **Origine du fichier** (**File Origin**) sur **65001: Unicode (UTF-8)** | idem |

Le fichier qui grandit ne suit pas l'interrupteur "Compter seulement le trafic choisi" : un fichier
dont les colonnes signifient une chose dans certaines lignes et une autre dans les autres est pire
qu'inutile pour le tableur auquel il est destiné. Il porte à la place **les deux** totaux
(`bytes_in`/`bytes_out` et `delivered_in_scope_bytes_*`), si bien que vous pouvez le restreindre
vous-même tout en voyant lequel est lequel. **"Capturer seulement les serveurs choisis" ne peut pas
être annulé de cette façon** - cela change ce que `packets_seen` a compté dès l'origine - c'est
pourquoi chaque ligne l'enregistre dans `capture_narrowed`.

### Colonnes du CSV des compteurs

`time`, le périmètre de capture de la session, puis chaque compteur, dans cet ordre :

| colonne | signification |
|---|---|
| `time` | l'heure à ce moment-là |
| `capture_narrowed` | `yes` quand "Capturer seulement les serveurs choisis" était actif pour cette session, de sorte que chaque nombre de la ligne couvre **uniquement** le trafic de votre destination. `no` signifie que la ligne couvre tout le trafic du type choisi. Sans cette colonne, deux lignes avec le même `packets_seen` pourraient décrire un trafic complètement différent |
| `packets_seen` | paquets capturés |
| `packets_in_scope` | parmi eux, ceux visés par le ciblage choisi pour la dégradation |
| `dropped_loss` | abandonnés par le réglage Perte |
| `loss_runs` | en combien de SÉQUENCES cette perte est arrivée (voir "Pertes d'affilée"). 0 avec une longueur de séquence définie signifie que la session était trop courte pour en voir une, ou que la perte est de 100 % et qu'il n'y a donc pas de séquences distinctes |
| `dropped_overflow` | abandonnés parce que la propre file de l'outil était pleine (voir la remarque plus bas) |
| `corrupted` | paquets dont la charge utile a été inversée |
| `duplicated` | copies supplémentaires mises en file |
| `packets_reordered` | paquets qui sont sortis de l'outil dans un ordre différent de celui d'entrée. 0 avec une gigue ou un pic configuré signifie que les paquets étaient trop espacés pour que l'un d'eux en double un autre. Compté par direction, donc deux connexions chargées peuvent se doubler sans que ni l'une ni l'autre extrémité ne voie quoi que ce soit en désordre |
| `dropped_syn` | SYN TCP abandonnés ("connexions qui ne s'ouvrent jamais") |
| `dropped_mtu` | abandonnés pour dépassement de la taille maximale (trou noir MTU) |
| `dropped_nat` | abandonnés parce que la correspondance NAT avait expiré |
| `dropped_nat_filter` | arrivés d'où cet ordinateur n'avait pas d'abord envoyé, donc abandonnés par le filtrage NAT |
| `dropped_rst` | trafic englouti pendant qu'une connexion était maintenue coupée après une réinitialisation |
| `dropped_lan` | abandonnés parce qu'Internet était coupé |
| `dropped_local_network` | abandonnés parce que le réseau local était coupé |
| `dropped_block` | abandonnés par les champs de blocage (pare-feu) |
| `dropped_link_outage` | abandonnés pendant une coupure d'oscillation |
| `dropped_rate_limit` | abandonnés par un tampon de limite de débit plein |
| `dropped_at_stop` | paquets en file d'attente jetés à l'arrêt de la session |
| `dropped_send_failed` | le pilote a refusé de les réinjecter |
| `connections_reset` | connexions réellement coupées |
| `connections_refused` | connexions bloquées qui ont été refusées au lieu d'être ignorées (`--block-reject`) |
| `rst_sent` | paquets RST qui ont atteint la pile |
| `bytes_in` / `bytes_out` | octets livrés, tout le trafic capturé |
| `bytes_in_total` / `bytes_out_total` | octets capturés, avant dégradation |
| `delivered_in_scope_bytes_down` / `delivered_in_scope_bytes_up` | octets livrés, trafic ciblé uniquement |
| `queue_len` / `queue_peak` | paquets en attente dans la file de délai, maintenant et au pic |
| `driver_wait_peak_ms` | le plus long temps que le pilote a fait attendre un paquet avant que l'outil le voie, compté une fois que l'outil lit (les paquets interceptés pendant que la session démarrait encore sont exclus) |

Les trois derniers compteurs d'abandon - `dropped_overflow`, `dropped_at_stop`, `dropped_send_failed` -
sont les pertes **propres à l'outil** et non une dégradation que vous avez demandée, ce qui explique
pourquoi ils sont comptés à part.

### Colonnes du CSV des connexions

Les mêmes lignes que la table, mais **les en-têtes ne sont pas les libellés de la table** - ils
écrivent en toutes lettres ce que la table abrège. Le fichier a toujours les mêmes colonnes dans le
même ordre, quelle que soit la disposition de la table, et Réseau, "Non remis, %", Débit moyen,
Premier paquet et Dernier paquet n'y figurent pas :

| colonne du CSV | colonne de la table |
|---|---|
| `process`, `pid`, `proto`, `remote_ip`, `remote_port`, `local_port`, `packets` | les mêmes |
| `impaired` | Concernée (`yes` / `no`) |
| `dropped` | Non remis |
| `delivered_down_bytes`, `delivered_up_bytes`, `delivered_total_bytes` | Téléchargé, Envoyé, Au total - **toujours des octets bruts ici**, jamais l'unité choisie par l'écran |
| `captured_down_bytes`, `captured_up_bytes`, `captured_total_bytes` | Réception, capturée et Envoi, capturé (plus leur total) |
| `avg_bytes` | Paquet moyen |
| `duration_s`, `idle_s` | Durée, Silence depuis |
| `ice` | ICE (`LAN`, `NAT`, `WAN`, `TURN`, `STUN` ou vide) - la **dernière** colonne, pour qu'un lecteur qui prend les colonnes par leur position ne soit pas décalé |

## Format du fichier de scénario

Un scénario est une chronologie : une liste d'étapes, chacune avec un temps en secondes et ce qu'il
faut faire à ce moment-là. Le fichier est du JSON, soit un objet, soit une simple liste d'étapes :

```json
{
  "loop": true,
  "steps": [
    { "at": 0,  "settings": { "latency": 20, "jitter": 15, "loss": 1, "down": 1024, "up": 256 } },
    { "at": 20, "settings": { "loss": 3, "down": 512 } },
    { "at": 45, "action": "reset_tcp", "duration": 5 },
    { "at": 60, "settings": { "loss": 0, "flap_period": 0 } }
  ]
}
```

**Niveau du fichier**

| clé | signification |
|---|---|
| `steps` | obligatoire - la liste des étapes. Un simple `[ ... ]` au niveau supérieur fonctionne aussi, et signifie `loop: false`. |
| `loop` | facultatif, `false` par défaut. Rejoue la chronologie sans fin, en recommençant après le `at` de la DERNIÈRE étape. Les réglages et l'action de la dernière étape sont appliqués juste avant chaque redémarrage, ils ne durent donc qu'un instant dans une boucle - pour tenir une phase finale, ajoutez une étape plus tardive. |

**Appliquer les changements pendant qu'un scénario tourne** - il est appliqué immédiatement, et
chaque étape suivante s'appuie sur lui plutôt que sur les réglages avec lesquels la session a
commencé. Un réglage qu'aucune étape ne touche (les programmes, les serveurs) garde
sa nouvelle valeur jusqu'à la fin. Un réglage que les étapes définissent ne garde la nouvelle valeur
que jusqu'à l'étape suivante, qui remet la valeur du scénario.

**Niveau de l'étape** - une étape a besoin de `settings`, de `action`, ou des deux. Une étape qui n'a
ni l'un ni l'autre est une erreur, pas une pause.

| clé | signification |
|---|---|
| `at` | obligatoire - secondes depuis le début de la session (`>= 0`). Les étapes sont triées selon cette valeur, leur ordre dans le fichier n'a donc pas d'importance. |
| `settings` | un objet de réglages **partiel**. **Cumulatif** : chaque étape modifie l'état laissé par les précédentes, une valeur reste donc en place jusqu'à ce qu'une étape ultérieure la change à nouveau. |
| `action` | `reset_tcp` - coupe les connexions TCP dans le périmètre à ce moment-là. **C'est la seule action.** L'ancienne orthographe `reset_now`, d'avant la 1.3, a été supprimée, un fichier qui l'utilise encore échoue donc au chargement avec un message qui nomme l'étape. |
| `duration` | secondes pendant lesquelles la réinitialisation maintient les connexions coupées (`3` par défaut), plus de 0 et au plus 3600. Valide uniquement avec une `action`. |

**Quels noms dans `settings`** - n'importe quel réglage de l'outil, sous le **même nom que dans le
fichier de configuration** (c'est-à-dire son option de ligne de commande, les tirets devenant des
tirets bas) : `loss`, `latency`, `jitter`,
`down`, `up`, `buffer`, `spike_prob`, `flap_period`, `dst_ip`, `block_port`, `target`,
`rate_schedule`, `max_size`, `nat_timeout`, `rst_prob`, `lan_mode`, `internet_only` et les
autres. Lancez
`--print-config` pour obtenir l'ensemble complet des noms avec leurs valeurs actuelles. Une étape ne
peut pas modifier `filter`, `duration`, `narrow_filter`, `row_limit` ni `seed` : une session prend les
trois premiers et `seed` uniquement au début, et seules les tables de la fenêtre lisent
`row_limit`, jamais le moteur. Une étape qui en définit un ne change rien - le fichier se charge
quand même, et le dit.

**Tout est validé au chargement du fichier, et une erreur se désigne d'elle-même.** Un réglage
inconnu, une action inconnue, une clé inconnue, une `duration` qui n'est pas un nombre, une étape qui
ne fait rien, une liste d'étapes vide ou de plus de **1000** étapes - chacun échoue avec un message
qui pointe le numéro de l'étape. Cela compte plus qu'il n'y paraît : une clé mal orthographiée était
autrefois **silencieuse**, si bien que `"duraton"` laissait tranquillement la réinitialisation à sa
valeur par défaut de 3 secondes et que `"lop"` désactivait tranquillement la boucle, et dans les deux
cas l'outil avait l'air d'ignorer le fichier.

Les étapes sont appliquées par un minuteur qui bat **toutes les 0,1 s**, les temps inférieurs à la
seconde sont donc respectés à cette précision près. `--dry-run` valide un `--scenario` sans toucher
au pilote, ce qui en fait une vérification peu coûteuse dans un pipeline.

### Les scénarios fournis dans `scenarios/`

Tous bouclent, sauf `upload-drop-midway.json`, vous pouvez donc en lancer un et le laisser tourner.

| fichier | ce qu'il reproduit |
|---|---|
| `cafe-wifi.json` | Un café qui se remplit en 85 s : une liaison correcte se dégrade jusqu'à ~240 ms de ping, 6 % de perte et 2 Mbit/s, avec la connexion qui coupe complètement toutes les 12 s au pire moment, puis se rétablit. |
| `mobile-lte-to-3g.json` | Un téléphone qui sort de la couverture LTE : de 33 Mbit/s à 0,8 en 3G, puis une **coupure totale avec une réinitialisation TCP** à 60 s, puis une reprise partielle et le retour en LTE. Celui à utiliser pour tester ce que fait votre application quand le réseau meurt en pleine requête. |
| `congested-vpn.json` | Un VPN dont l'**envoi** s'effondre alors que la réception reste correcte (de 512 à 160 KB/s), avec des pics de latence, un MTU de 1400 et des réinitialisations occasionnelles. |
| `failing-dns.json` | Vise **uniquement le port 53** (DNS - pour laisser le DNS sur TCP tranquille, réglez Trafic sur "UDP uniquement" avant de démarrer) : la résolution de noms se dégrade jusqu'à 60 % de perte et 1,5 s de ping, devient **100 % morte pendant 13 s**, puis revient. Tout le reste de la machine continue de fonctionner, ce qui en fait un test DNS plutôt qu'un test de panne. |
| `overloaded-game-server.json` | Un serveur qui plie sous la charge : le ping, la gigue, la perte et la duplication montent ensemble, avec des pics de latence jusqu'à 800 ms sur 45 % des paquets. |
| `same-loss-in-runs.json` | La même perte de 5 % pendant toute l'exécution, arrivant de quatre façons différentes : répartie uniformément, puis par séquences de 5, 15 et 40 paquets. Rien d'autre ne change, donc ce qui casse, c'est la FORME de la perte et non son importance. Celui à utiliser pour savoir si votre chemin de reconnexion fonctionne. |
| `upload-drop-midway.json` | **Ne boucle pas** - un tir unique : un envoi qui démarre bien, se dégrade, est **ramené à zéro en plein transfert** avec une réinitialisation TCP, puis se rétablit partiellement. Pour tester les envois reprenables et les barres de progression qui mentent. |
| `blocked-endpoint.json` | Un backend (`203.0.113.0/24`) est **bloqué** à 20 s alors que tout le reste continue de fonctionner, puis débloqué. Pour tester les délais d'attente, les nouvelles tentatives et les solutions de repli face à une seule dépendance. |

### Une échelle de chemins pour les appels

*Échelle de chemins...*, à côté de **Ouvrir un scénario...** dans l'onglet Session de la page
Simulation, écrit un scénario pour tester un appel entre cet ordinateur et un autre. Un appel a
plusieurs chemins à travers le réseau : directement par le réseau local, par le routeur (STUN) et
par un relais (TURN). Le scénario les bloque un à un - d'abord les adresses de l'autre ordinateur,
puis l'adresse publique de ce réseau, puis le serveur TURN -, rouvre ensuite ces adresses et se
termine une étape plus tard, pour que vous ayez le temps de voir si l'appel revient. Seule l'adresse
de l'autre ordinateur est obligatoire, et chaque étape dure 60 secondes sauf si vous choisissez une
autre durée (5 à 3600). La fenêtre remplit ce que la page Connexions et l'outil NAT et STUN ont déjà
vu, et prévient quand une adresse est le routeur de cet ordinateur, car bloquer le routeur bloque
aussi ce que cet ordinateur lui demande, comme les noms (DNS). Lancez l'appel, démarrez la session
et regardez si l'appel passe au chemin suivant ou échoue. Les étapes ne changent que **Adresses
bloquées** : les ports bloqués restent bloqués. Le fichier enregistré est un scénario ordinaire :
`--scenario path-ladder.json` le lance en ligne de commande, et un assistant IA crée le même avec
l'outil MCP `path_ladder`.

## Recettes CI/CD

### 1. Dégrader la liaison en arrière-plan de tests E2E (GitHub Actions, Windows)

Les tests s'exécutent avec 300 ms de délai et 5 % de perte. Le shaper s'arrête de lui-même après
120 s, donc aucune étape "bloquée" ne laisse un réseau cassé sur l'agent.

```yaml
- name: Start the network shaper (background, self-stopping)
  shell: pwsh
  run: |
    $p = Start-Process -FilePath dist\BeanNetworkTester\BeanNetworkTester.exe `
      -ArgumentList '--latency','300','--loss','5','--duration','120',
                    '--dst-port','443','--fail-on-no-traffic',
                    '--format','json','--log-file','shaper.log' `
      -RedirectStandardOutput shaper.ndjson -PassThru
    "SHAPER_PID=$($p.Id)" >> $env:GITHUB_ENV

- name: Run the E2E suite under bad network
  run: npm run test:e2e

- name: Stop the shaper and check it actually impaired something
  if: always()
  shell: pwsh
  run: |
    Stop-Process -Id $env:SHAPER_PID -ErrorAction SilentlyContinue
    Get-Content shaper.ndjson | Select-Object -Last 1
```

> **Remarque :** lancez le processus d'arrière-plan avec `--duration` - c'est le filet de sécurité.
> Même si l'étape "Stop" ne s'exécute jamais (annulation de la tâche, délai dépassé), la session se
> ferme d'elle-même, le pilote est libéré et l'agent retrouve son réseau normal.

### 2. Validation de la configuration en pre-commit / PR (sans pilote, sans administrateur)

```bat
BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```
Le code `0` = le fichier est valide. `3` = il y a une erreur (avec un message lisible sur stderr).
Un réglage mal orthographié compte comme une erreur et dit de quelle clé il s'agit - il était
autrefois ignoré en silence, de sorte que la vérification passait puis que l'exécution partait sans ce
réglage.

`--dry-run` vérifie les **réglages**, pas la machine : il ne s'enquiert jamais des droits
d'administrateur ni du pilote, il répond donc `0` sur un agent de build qui ne pourrait pas réellement
lancer une capture. C'est voulu - valider une configuration à un endroit et l'exécuter à un autre est
normal. Quand vous voulez que les deux moitiés aient leur réponse, lancez la paire :

```bat
BeanNetworkTester.exe --doctor && BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```

### 3. Une exécution courte et répétable avec un artefact

```bat
BeanNetworkTester.exe --preset presets.3g --seed 42 --duration 60 ^
  --repro-out repro.json --format json --fail-on-no-traffic > run.ndjson
```
Les artefacts (`run.ndjson`, `repro.json`) suffisent à recréer les conditions à l'identique -
`repro.json` contient un `cli_command` prêt à l'emploi.

### 4. Nettoyer l'environnement de l'agent

```bat
BeanNetworkTester.exe --doctor
BeanNetworkTester.exe --cleanup-driver
```

## Construire un .exe

Sous Windows :

```bat
pip install --require-hashes -r requirements.txt -r requirements-gui.txt -r requirements-build.txt
pyinstaller --noconfirm BeanNetworkTester.spec
```

Résultat : **`dist\BeanNetworkTester\BeanNetworkTester.exe`** (un dossier avec l'exe, le pilote
WinDivert, les traductions et l'icône). Ce fichier unique exécute **à la fois l'interface et la CLI**.

Trois choix de build délibérés (ne les changez pas sans nécessité - chacun corrige un vrai bug) :

- **sous-système console** (pas `--noconsole`) : sinon l'exe n'a ni `stdout` ni `stderr`, et
  `cmd.exe` et PowerShell **n'attendent pas** un processus graphique - la CI ne verrait ni la sortie
  ni le code de sortie. Au démarrage de l'interface, le programme se détache lui-même de la console,
  si bien qu'un double-clic ne laisse aucune fenêtre noire.
- **onedir** (pas `--onefile`) : `pydivert` embarque `WinDivert64.sys`, et onefile le dépaquetait dans
  `%TEMP%\_MEIxxxx`. Le noyau garde un handle ouvert sur le `.sys` chargé, si bien que le dossier
  **ne pouvait pas être supprimé** avant un redémarrage. Dans la version en dossier, le pilote se
  trouve à côté de l'exe, sur un chemin stable.
- **`asInvoker`** (pas `--uac-admin`) : `requireAdministrator` crée toujours un **nouveau** processus
  lors de l'élévation - ce qui perd les tubes et le code de sortie de l'appelant. Désormais,
  l'interface demande elle-même l'élévation, et la CLI se termine avec le code `7` et un message clair
  lorsque les droits manquent (`--simulate` n'en a pas besoin).

L'icône peut être régénérée avec un script Pillow (`pip install pillow`), mais Pillow n'est pas
nécessaire pour un fonctionnement normal.

## Pièges à connaître (à lire avant de signaler un bug)

- **`--duration` est un filet de sécurité, pas seulement un confort.** Sans elle, une session dure
  jusqu'à `Ctrl+C`. En CI, passez **toujours** `--duration`. La seule exception est un
  scénario avec chronologie : `--scenario` avec un fichier qui ne boucle pas et comporte plus d'une
  étape termine désormais l'exécution à la fin du scénario, et le dit au démarrage. Un scénario en
  boucle ou à étape unique n'a pas de fin où s'arrêter, il avertit donc et continue jusqu'à ce que
  vous l'arrêtiez.
- **Fermer la fenêtre de la console arrête proprement une exécution, se déconnecter non.** Fermer la
  fenêtre de la console termine l'exécution comme le fait Ctrl+Break : la capture s'arrête, le
  résumé est affiché, le rapport `--repro-out` et le `--log-file` sont écrits si vous les avez
  demandés, le pilote WinDivert est déchargé, le journal indique `Terminated (console window closed).`
  et le code de sortie est `143`. Windows n'attend qu'environ 5 secondes pour ce nettoyage. Se
  déconnecter ou éteindre met fin au programme sur-le-champ. Windows ferme quand même sa capture,
  donc aucun trafic ne reste dégradé, mais après une déconnexion le pilote peut rester chargé jusqu'à
  `--cleanup-driver` ou un redémarrage.
- **Pas de trafic = une exécution verte.** Si le filtre n'intercepte pas un seul paquet, le programme
  fonctionne correctement et se termine avec le code `0`. Vous voulez que ce soit une erreur ->
  `--fail-on-no-traffic`.
- **Le filtre de trafic et la durée ne comptent qu'au début** (comme dans la fenêtre) :
  **Appliquer les changements** n'y touche pas.
- **Après la fin d'une session, les paquets en attente dans la file de délai sont abandonnés.** Avec
  `--latency 5000`, cela peut représenter pas mal de paquets d'un coup - ce n'est pas une fuite,
  c'est la fin de la session.
- **La limite de débit a un tampon (`--buffer`, 1000 ms par défaut).** Avec une charge offerte
  supérieure à la limite, une fois le tampon plein, l'excédent part sous "Au-dessus de la limite de
  débit" (un compteur à part) - c'est le comportement d'une liaison engorgée, pas un bug. Relever la
  limite en cours de session ne prend effet qu'une fois le tampon vidé (jusqu'à ~`--buffer` ms).
  Vous voulez l'ancien tampon illimité (des paquets au lieu d'abandons, au prix d'un délai
  croissant) ? Réglez `--buffer 0`.
- **`--dst-port "!53"` attrape aussi le trafic sans port** (par ex. ICMP) : un paquet sans port "n'est
  pas le port 53".
- **Un nom de processus seul est une sous-chaîne** : `--target chrome` attrape aussi
  `chromedriver.exe`. Pour être précis : `--target "re:^chrome\.exe$"`.
- **Les plages sont inclusives aux deux bouts** (`80-80` = un seul port), comme dans nmap/iptables.
- **La CLI est toujours en anglais**, quelle que soit la langue de l'interface et du système.
- **`-q` est vraiment silencieux** : en cas de succès, il n'affiche rien. Lisez le résultat dans le
  code de sortie (ou ajoutez `--format json`).
- **Lancer sans droits d'administrateur** (et sans `--simulate`) se termine par le code `7` - pas par
  du "silence".
- **Le pilote a verrouillé un fichier dans `%TEMP%` ?** C'est un vestige des anciennes versions
  onefile : `BeanNetworkTester.exe --cleanup-driver` le libère sans redémarrer le système.

## Tests

Le moteur est séparé de WinDivert, les tests s'exécutent donc sur n'importe quel système (ils n'ont
besoin ni de Windows, ni de droits d'administrateur, ni d'écran). La suite repose sur **pytest** :

```bat
pip install --require-hashes -r requirements.txt -r requirements-gui.txt
pip install -r requirements-dev.txt
python -m pytest tests
```

Ils couvrent chaque mécanisme : perte, latence, gigue, limitation de débit par direction,
corruption, duplication, expressions de filtre (listes, plages, `!`, `>`, `<`, caractères
génériques, `re:`, CIDR, IPv6), ciblage par processus et par destination, abandon des SYN, MTU,
oscillation, expiration NAT, injection de RST, pics de latence, la planification, le journal des
connexions, la répétabilité (graine), les scénarios, le fichier de configuration, le résumé (PL/EN),
les traductions de l'interface et la reproduction (graine effective, journal d'événements, rapport
et commande CLI). La fenêtre est dessinée en mémoire avec sa vraie bibliothèque et utilisée : toutes
les pages, dans toutes les tailles et toutes les langues. Les conventions du dépôt (nommage, aucune
bibliothèque graphique dans le paquet central, découpage en couches autorisé) sont gardées par des
tests.

Le **contrat CLI pour la CI/CD** est gardé séparément :
- `tests/test_cli_runtime.py` - codes de sortie (0/1/3/4/5/6/130/143), précision de `--duration` (pas
  "au rapport le plus proche"), séparation stdout/stderr, NDJSON, `-q`/`-v`, `--dry-run`,
  `--print-config`, `--min-packets`, priorité de `--duration` sur le fichier de configuration. La
  boucle de rapport reçoit une horloge injectée, les tests de durée s'exécutent donc en microsecondes.
- `tests/test_failsafe.py` - la session s'arrête d'elle-même après `duration`, un thread de capture
  mort provoque un *fail-open* (libérer le pilote = le réseau revient), la fenêtre survit à une
  exception dans son horloge, le thread de ciblage ne touche jamais la fenêtre, la fermer libère
  toujours le moteur.

**GitHub Actions** exécute les mêmes tests à chaque push (`.github/workflows/ci.yml`), sur une matrice
Linux + **Windows** : la suite derrière un **seuil de couverture** (avec la fenêtre dessinée
en mémoire), des assertions sur les codes de sortie, une vérification du NDJSON, `--doctor` et
`--license`, puis **un build de l'`.exe` avec un test de fumée du fichier construit** (`--version`,
`--simulate`, une mauvaise configuration -> code 3) ainsi qu'une vérification que le pilote WinDivert
est bien livré à côté de l'exe, avec un artefact téléchargeable.

<!-- ci-jobs:start -->
Chaque job de ce workflow, et ce que signifie un job rouge :

| job | ce qu'il fait |
|---|---|
| `quick-checks` | trois vérifications courtes sur une seule machine, chacune avec son propre résultat. **ruff** : le code mort, les formes de bug, le plafond de complexité et le plafond d'arguments font échouer l'exécution, la famille sécurité est rapportée et ne bloque jamais. **mypy** sur le paquet. Sur une pull request, aussi ses messages de commit et sa description : en anglais, avec des tirets simples, rien de propre à une machine |
| `semgrep` | le jeu de règles par défaut du registre. ERROR, HIGH et CRITICAL font échouer l'exécution, le reste est affiché |
| `mutations` | casse chaque comportement gardé et prouve que son test passe au rouge. Une pull request exécute les entrées qu'elle a touchées, l'exécution hebdomadaire les exécute toutes |
| `fuzz` | les tests qui donnent au programme des réglages, des paquets, des fichiers et des clics aléatoires, avec 15 fois plus d'entrées que sur une pull request et de nouvelles à chaque fois. Chaque semaine, et au lancement manuel |
| `audit` | **pip-audit** sur l'ensemble figé. Chaque semaine, pour demander si le monde a bougé sous des versions qui n'ont pas bougé, et sur une pull request qui modifie un fichier de dépendances, pour demander si l'ensemble a bougé. L'exécution hebdomadaire ouvre une issue, et une pull request qui fige quelque chose de vulnérable échoue tout simplement |
| `tests` | la suite avec la fenêtre dessinée en mémoire, les vérifications de l'ancienne fenêtre et les assertions de la CLI, sous Linux et Windows |
| `linux-capture` | la capture sous Linux sur un vrai noyau : la ligne de commande en root, dans son propre espace de noms réseau. La latence et la perte doivent atteindre la cible et rien d'autre. Non requis pour fusionner |
| `build` | l'exécutable Windows : sa fenêtre ouverte, sa ligne de commande testée en fumée, la vérification du pilote et l'analyse du registre des licences |
| `cron-issue` | ouvre une issue quand l'exécution hebdomadaire passe au rouge, dédoublonnée selon les jobs en échec. Une tâche cron est facile à manquer et rien d'autre n'en annonce une. Il répond aussi à une exécution lancée à la main, ce qui est le seul moyen de l'exercer sans attendre un lundi rouge. Ne s'exécute jamais sur une pull request, et ne ferme jamais une issue de lui-même |
<!-- ci-jobs:end -->

**Trois vérifications statiques tournent à côté des tests**, uniquement sous Linux, parce qu'elles
lisent le code source au lieu de l'exécuter. **ruff** fait échouer une pull request sur un constat
de code mort ou de forme de bug (`F` et `B`) et rapporte la famille sécurité (`S`, `ASYNC`) sous
forme d'annotations qui ne bloquent jamais. Deux de ses règles sont des plafonds plutôt que des
opinions : `C90` pour le nombre de chemins à travers une fonction et `PLR0913` pour le nombre
d'arguments qu'elle prend, tous deux réglés sur le plus large qui existe aujourd'hui, ils sont donc
silencieux jusqu'à ce que quelque chose les dépasse. **mypy** vérifie les types du paquet.
**semgrep** analyse avec son jeu de règles par défaut du registre, et un constat de niveau ERROR,
HIGH ou CRITICAL fait échouer l'exécution, tandis que tout ce qui est en dessous est affiché en
entier. Les versions des trois outils sont figées, si bien qu'une nouvelle version d'un linter ne
peut pas faire passer au rouge une pull request qui n'a rien changé : ruff et mypy dans
`requirements-lint.txt`, que la CI installe par empreintes exactes de fichiers, et semgrep dans
`requirements-scan.txt`, figé sur une version seulement. Semgrep est le seul endroit où une version
figée ne peut de toute façon pas promettre une réponse stable, car il télécharge ses règles à
l'exécution.

**Les dépendances sont vérifiées sous trois angles.** Le job `audit` exécute pip-audit sur l'ensemble
d'exécution et de build tel qu'installé. `review new dependencies`
(`.github/workflows/dependency-review.yml`) fait échouer une pull request qui ajoute une dépendance
avec un avis de sécurité connu ou une licence que le projet ne peut pas distribuer.
**OSV-Scanner** (`.github/workflows/osv-scanner.yml`) lit chaque fichier de dépendances figées
contre la base OSV : sur `master` et chaque semaine, il rapporte dans l'onglet Security, et sur une
pull request, il n'échoue que lorsque cette pull request apporte un nouvel avis.

**La fenêtre est mesurée, pas seulement ouverte.** Les tests dessinent la vraie fenêtre en mémoire,
dans toutes les langues, à la plus petite et à la plus grande taille, et ils échouent quand un mot
est coupé, quand deux choses se recouvrent ou quand une page est plus large que la fenêtre. Les mots
allemands et ukrainiens sont plus longs que les anglais, c'est là que les mises en page cassent, et
cela a révélé des défauts invisibles en anglais. Chacune de ces règles voit d'abord une faute placée
exprès, si bien qu'une règle qui ne voit rien échoue aussi.

Les versions sont publiées par un second workflow (`.github/workflows/release.yml`) sur un tag `v*`.
Il compare le tag à `VERSION.txt`, refuse de publier tant que les journaux des modifications sont
encore ouverts, construit l'exe et le teste en fumée, puis ouvre un **brouillon** accompagné du SBOM
SPDX. Il ne publie volontairement aucune archive : la clé de signature vit sur une carte matérielle
qu'aucun runner ne peut atteindre, l'archive est donc signée sur la machine du mainteneur
(`tools/sign_release.py`) et envoyée depuis là, puis un troisième workflow atteste les octets qui sont
réellement livrés.

Une version publiée comporte donc le zip, le `SHA256SUMS.txt` que ce README vous dit de vérifier, le
SBOM et le bundle d'attestation. Une version complète comporte un cinquième fichier, l'installeur
`.msi`. Une version candidate n'en a pas, car Windows Installer ignore le `-rc.1` et traiterait une
candidate et sa version finale comme la même version.

## Organisation du projet

Le code est découpé dans le paquet `beantester/`. Un lanceur léger `bean_network_tester.py` reste à
la racine, si bien que toutes les commandes existantes (README, rapports de reproduction,
PyInstaller) fonctionnent sans changement.

```
bean_network_tester.py   lanceur + façade de compatibilité (réexporte l'API publique)
beantester/              le paquet d'implémentation
  core.py                noyau de décision pur, paquet par paquet (BeanCore)
  flow_table.py          suivi des flux à taille strictement limitée, pour le NAT et les réinitialisations (pur)
  damage.py              ampleur des dégâts d'une session : raisons d'abandon, parts de perte/corruption
  engine.py              threads de capture/réinjection, statistiques (BeanEngine)
  connlog.py             le journal des connexions de la session : une ligne par flux, et son plafond
  eventlog.py           la liste des événements de la session : ce qui a changé, et les moments que vous avez marqués
  wallclock.py           l'heure du jour d'un instant mesuré par l'horloge propre à la session
  ice.py                 la colonne ICE : quels flux UDP portent du STUN, et le chemin que prennent les données
  driverwait.py          combien de temps les paquets ont attendu dans la file du pilote avant l'outil
  matchers.py            expressions de filtre (liste/plage/!/>/</générique/re:) - partagées
                         par les champs processus, IP et port : une seule source de vérité
  settings.py            modèle des réglages, fichier de configuration, apply_settings
  scenario.py  presets.py  filters.py  summary.py  repro.py  views.py
  cli.py                 analyseur d'arguments, mode CLI et répartiteur interface/CLI
  exitcodes.py           CODES DE SORTIE - le contrat CLI/CI-CD (source unique de vérité)
  clilog.py              sortie de la CLI : journal sur stderr ([bean]), données sur stdout (texte/NDJSON)
  winenv.py              Windows : administrateur, élévation (UAC), détachement de la console, DPI
  driver.py              cycle de vie du pilote WinDivert + --doctor / --cleanup-driver
  fields.py              REGISTRE DES CHAMPS - source unique de vérité : type, libellé, unité,
                         plage, section du formulaire, portée du profil, option CLI
  validators.py          validation des nombres et des plages (partagée par l'interface, la CLI et le fichier de configuration)
  portmap.py             table des sockets : port local -> PID (iphlpapi/ctypes, repli psutil),
                         et chaque socket avec son état pour les outils
  adapters.py            cartes réseau et route de sortie (iphlpapi/ctypes), pour les outils
  proxy.py               le proxy que ce compte et cette machine utilisent (winhttp/ctypes et le
                         registre), en lecture seule, pour les outils
  tcpreset.py            réinitialise une connexion TCP (iphlpapi/ctypes), pour le menu de ligne
                         de la page Connections
  targeting.py           ensemble des ports cibles en direct : arbre de processus, demande une reconstruction en cas de manque
  target_resolver.py     reconstruit cet ensemble de ports sur son propre thread, hors du chemin des paquets
  socketwatch.py         port local -> PID en direct à partir des événements SOCKET de WinDivert (source pilotée par les événements)
  jsonfile.py            écriture atomique + mise en quarantaine des fichiers utilisateur corrompus
  ladder.py              l'échelle de chemins : quelles adresses le scénario d'un appel bloque, étape par étape (pur)
  crashlog.py            journal de plantage : quiet/note/once, quarantaine, rapport en arrière-plan
  appinfo.py             identité de l'application et lecteur de version (une seule source : VERSION.txt)
  i18n.py  paths.py  utils.py  processes.py  synthetic.py  legal.py  scenario_runner.py
  nettools/              la logique derrière les outils, un module par outil - pas de fenêtre,
                         donc testée sans elle
  window/                la fenêtre, en PySide6
    start.py             l'ouvre : le programme, l'aspect, la fenêtre, puis ce qui peut attendre
    core/                tout ce qu'il y a derrière la fenêtre, sans bibliothèque graphique : le
                         formulaire, la session, les mesures, les tableaux, les fichiers, les
                         raccourcis, l'aide. Il survit à une fenêtre reconstruite dans une autre
                         langue ou une autre taille
      toolbox/           ce que chaque outil demande, fait et dit, un fichier par outil
    look/                les thèmes, les tailles et les icônes : le seul endroit avec des valeurs brutes
    widgets/             les pièces dont chaque page est faite. Elles ne savent rien du programme
    pages/               les pages, et une page cachée qui montre chaque pièce dans chaque état
      toolbox/           la page d'un outil : une pour tous, et les quelques-unes qui diffèrent
    shell/               le cadre autour d'une page : le panneau, la barre de session, le journal
  gui/                   la fenêtre d'avant celle-ci, en tkinter. Elle ne s'ouvre plus, mais la
                         fenêtre utilise encore quelques-uns de ses modules
    app.py               composition de la fenêtre, état, start/stop, état modifié
    logview.py           la zone de journal : sa file, son tampon de lignes et son widget
    form.py              formulaire généré à partir de fields.FIELD_DEFS
    form_search.py       rapprochement d'une requête saisie avec le registre des champs (pur)
    scaling.py           DPI, pixels mis à l'échelle, géométrie fenêtre/graphique/infobulle
    wheel.py             normalisation de la molette de la souris (une fonction pure)
    scrollable.py        ScrollableFrame + UN répartiteur global de la molette
    accordion.py         sections repliables
    ui_state.py          persistance de l'état de la fenêtre (bean_network_tester_ui.json)
    prefs.py             préférences de l'interface (langue, graphique, journal) stockées dans ui.json
    pages/               registre des pages : control, stats (3 sous-onglets), conns, toolbox (Tools)
    toolbox/             son onglet Tools : le registre d'outils et un panneau par outil
    field_actions.py     remplir un champ de la page Control depuis ailleurs (menus de ligne des tables, onglet Tools)
    clipboard.py         copier un texte entier, confirmé en relisant le presse-papiers
    links.py             les boutons Donate et GitHub - le seul code qui ouvre une page web
    configure.py         configurer un widget avec seulement les options qui changent réellement
    panels/              fenêtres secondaires : "About", "Settings" et le journal d'événements détaché
    widgets/             SortableTree (tri, différentiel de lignes, menu de ligne), son en-tête (ordre, masquage et
                         largeurs des colonnes, glisser) et la copie des lignes
    table_layouts.py     la disposition des colonnes de chaque table, gardée dans ui.json d'un lancement à l'autre
    table_menu.py        les entrées de copie du menu d'une ligne, les mêmes dans toutes les tables
    columns_dialog.py    la fenêtre "Columns" : quelles colonnes une table affiche, et dans quel ordre
    model_worker.py      reconstruit le modèle d'une table sur un thread de travail (l'interface ne bloque jamais)
    windows.py           classe de base et registre des fenêtres secondaires
    dialogs.py           remplacements sombres, intégrés à l'application, de messagebox/simpledialog
    ladder_dialog.py     la fenêtre "Path ladder" et ce qu'elle remplit
    rates.py             moyenne du débit et pic de chaque vue (pur, testable)
    scope.py             ce que couvrent les nombres à l'écran (un seul verdict pur)
    crash.py             ce que l'interface dit au journal de plantage : contexte du rapport, fil d'Ariane
    csv_export.py        les deux exports CSV et les noms de colonnes qu'ils écrivent
    session_repro.py     avec quoi la session a tourné : le rapport de reproduction et "Copy CLI command"
    applied.py           ce à quoi "Apply changes" compare le formulaire (une fonction pure)
    theme.py  chart.py  tooltip.py  profiles.py  icon.py  labels.py
lang/                    traductions, un fichier par langue
python/                  l'aide pour pytest publiée sur PyPI (beannetworktester)
npm/                     l'aide pour Playwright Test publiée sur npm (beannetworktester)
tests/                   tests pytest
smoke_gui.py             test de fumée de la fenêtre d'avant celle-ci, sur un faux tkinter
BeanNetworkTester.spec   la recette de build (onedir, console, asInvoker)
```

## Fonctionnement (en bref)

Le noyau `BeanCore.decide()` est une fonction pure qui décide du sort d'un paquet, dans cet ordre :
ciblage -> mode LAN -> blocage (pare-feu) -> NAT -> RST -> oscillation -> MTU -> SYN -> perte ->
corruption -> délai/gigue/pic -> limite de débit (un seau à jetons avec un tampon borné,
éventuellement issu de la planification) -> duplication. Le thread de capture lit les paquets et
exécute la décision. Le thread de réinjection les renvoie au moment choisi. Tout l'aléa passe par un
seul générateur (éventuellement initialisé par une graine).

## Remarques et limitations

- L'outil modifie tout le trafic du type choisi. Pour des tests plus ciblés, choisissez
  **Programmes** ou **Adresses de serveurs**.
- Ping = ICMP : pour l'affecter, choisissez un filtre qui inclut l'ICMP.
- Une limite de débit se voit mal sur un ping (petits paquets) - testez avec un téléchargement de
  fichier.
- Couper une vraie connexion (RST) demande un pilote de capture : WinDivert sous Windows,
  eBPFDivert sous Linux. La logique est confirmée par des tests qui s'exécutent partout.
- Un outil pour tester vos propres applications et vos propres réseaux.

### Comportements à connaître

- **La planification boucle** - après la dernière étape, elle revient à la première (`2:100:0, 2:500:0`
  alterne 2 s à 100 KB/s et 2 s à 500 KB/s, sans fin). Appliquer une planification modifiée en cours de
  session fait repartir le cycle de la première étape. Appliquer la même une seconde fois, ou changer
  n'importe quel autre réglage, laisse le cycle là où il en est.
- **La planification prime sur une limite fixe** - lorsque le champ "Plan" n'est pas vide, les
  valeurs "Réception/Envoi" (KB/s) sont ignorées, car le débit provient des étapes de la
  planification.
- **La planification est facultative mais doit être valide** - un champ vide = pas de planification,
  tandis qu'une saisie incorrecte (par ex. `1:100`, `2:abc:0`) est signalée comme une erreur :
  la fenêtre ne démarre pas la session et la CLI se termine avec un message. Rien n'est ignoré en
  silence.
- **Les expressions de filtre sont validées** - une saisie invalide dans le champ processus/IP/port
  (par ex. `999.1.1.1`, `2000-1000`, `>chrome`, `re:[`) est signalée comme une erreur au lieu de ne
  rien faire en silence : dans l'interface, le champ devient rouge avec la raison en dessous, et la CLI
  se termine par un message `error: ...`. La comparaison d'adresses ne dépend pas de la notation (une
  forme IPv6 courte et une forme complète sont la même adresse).
- **Les termes positifs s'additionnent, les exclusions se soustraient** - `80,443,!8080` signifie
  "80 ou 443 mais pas 8080", et `!53` seul signifie "tout sauf 53". L'ordre des termes n'a pas
  d'importance. Détails et cas limites : [Syntaxe des
  filtres](#syntaxe-des-filtres-processus--ip--port).
- **Les plages sont inclusives aux deux bouts** - `8000-8100` couvre 8000 et 8100 (comme dans
  nmap/iptables), et `80-80` est exactement un seul port.
- **Adresses de serveurs et Ports de serveurs se combinent avec ET** - renseigner les deux champs
  restreint au trafic qui satisfait **les deux** conditions à la fois.
- **Une limite de débit très basse = une vraie perte** - avec le tampon par défaut (1000 ms),
  l'excédent au-dessus de la limite est abandonné dès que le tampon est plein et compté comme
  **"Au-dessus de la limite de débit"** (un compteur à part, pas "Perdus au hasard") - c'est ainsi
  que se comporte une liaison engorgée, "Non remis" peut donc alors être supérieur à la perte que
  vous avez réglée. Ce n'est qu'avec `--buffer 0` (un tampon illimité) que la file de l'outil
  grossit jusqu'à son plafond strict de **20 000** paquets ou **512 Mo**, et l'excédent est alors
  compté comme **"Débordement de file"**. Le trafic hors de la cible dispose d'autant de place en
  plus et continue donc de passer.
- **Un champ Graine vide = une graine aléatoire** - le programme tire quand même une valeur concrète
  et l'affiche dans les détails de la session. Dans les fichiers de configuration, la valeur `-1`
  signifie "aléatoire", `-1` ne peut donc pas servir de graine ordinaire (tout autre nombre, y
  compris négatif, fonctionne normalement).
- **Le ciblage de processus inclut les processus enfants** - un socket appartient à la cible si le
  processus **qui l'a ouvert, ou l'un de ses ancêtres**, correspond. C'est pourquoi `chrome.exe` (ou le
  PID de la fenêtre du navigateur) attrape aussi son processus réseau - celui qui détient toutes les
  connexions. Une exclusion explicite l'emporte : `chrome, !chromedriver` n'attirera pas `chromedriver`
  par l'intermédiaire d'un parent.
- **Le ciblage de processus est piloté par des événements de sockets, pas par une lente
  interrogation.** WinDivert nous remet un paquet, pas un PID, nous associons donc un paquet à son
  processus par le **port local**. Sous Windows, l'outil surveille les événements de sockets du
  système (connect / bind / accept / close) au moment où ils se produisent, si bien qu'une nouvelle
  connexion **ou un nouveau flux UDP** d'un programme **déjà** dans le périmètre est dégradé dès son
  tout premier paquet - cela couvre les requêtes DNS et QUIC, qui prennent chacun un nouveau port.
  L'exception est la *première* connexion du programme : tant qu'il ne possède pas au moins un socket,
  il n'y a rien pour le reconnaître, et cette connexion passe donc intacte. Sous Linux et en
  simulation, l'outil analyse plutôt la table des sockets quelques fois par seconde : les premiers
  paquets de toute connexion toute neuve peuvent passer à travers, et un échange très court (une
  requête DNS) peut passer en entier. Dans les deux
  cas, la surveillance tourne sur son propre thread, jamais sur celui qui traite vos paquets, elle ne
  peut donc jamais se transformer en trafic perdu.
- **Si le programme testé redémarre, visez par son NOM, pas par son identifiant de processus.**
  Mesuré : une cible qui se termine et revient sous un nouvel identifiant de processus est reprise
  toute seule, et le redémarrage coûte exactement une connexion - celle qu'elle ouvre avant de
  posséder le moindre socket. Viser un **identifiant de processus** ne se rétablit jamais, parce que
  cet identifiant désignait le processus qui s'est terminé : tout ce qui suit le redémarrage est
  laissé intact. Un programme à qui Windows attribue plus tard le même numéro est lui aussi laissé
  intact - un identifiant de processus ne désigne jamais que le processus qui le portait quand vous
  avez défini la cible. En ligne de commande, l'exécution le signale quand cela arrive, et se termine
  en indiquant quelle part du trafic capturé était réellement dans le périmètre. Dans la fenêtre, c'est
  un avertissement au-dessus de la page.
- **Une exclusion seule couvre aussi tout ce que l'outil ne peut pas identifier.** `!chrome` dans le
  champ processus signifie "dégrade tout sauf chrome" - et "tout" inclut toute connexion dont le
  processus propriétaire n'a pas pu être déterminé : les processus système protégés que l'outil ne
  peut pas ouvrir et - sur le repli par interrogation - les premiers paquets d'un socket tout neuf.
  **N'utilisez donc pas une exclusion pour protéger une application.** Si vous voulez qu'une
  application soit laissée tranquille, nommez celle que vous voulez VOIR casser (`--target thatapp`) -
  alors tout ce qui n'est pas identifié passe intact, ce qui est le sens sûr. C'est le pendant de
  `!53` sur les ports, plus bas.
- **Un ciblage qui n'attrape rien ne casse rien** - si aucun processus correspondant n'a de
  connexion ouverte, le trafic passe intact. Cela couvre un programme qui ne tourne pas et un
  programme qui tourne mais reste inactif. Quand un tel programme ouvre une connexion, l'outil
  l'ajoute en quelques millisecondes, si bien que les premiers paquets de cette connexion peuvent
  passer intacts et que le reste est dégradé. Le programme le dit explicitement (un avertissement
  au-dessus de la page et une entrée de journal), parce qu'"une exécution où rien n'a cassé"
  ressemble à s'y méprendre à "l'application a tenu".
- **Un nom de processus seul est une sous-chaîne** - `chrome` attrape aussi `chromedriver.exe`. C'est
  conservé volontairement (compatibilité avec les anciennes configurations). Pour de la précision,
  utilisez `re:^chrome\.exe$` ou l'exclusion `chrome, !chromedriver`.
- **Une cible qui désigne tous les programmes ne restreint rien** - `*.exe`, `exe` ou `*` correspondent
  à presque tous les processus qui ont une connexion, si bien qu'une telle exécution reçoit le même
  avertissement au démarrage qu'une exécution sans aucune cible.
- **En direct et Connexions montrent TOUT le trafic capturé par défaut** - tout celui du type
  choisi. Le ciblage (programmes, serveurs, ports) décide uniquement **de ce qui est cassé**, pas de
  ce qui est visible dans les tables et les compteurs. Deux interrupteurs de Paramètres, dans la
  carte **"Ce qui est compté"**, changent cela, et ce n'est pas la même chose :
  - **"Compter seulement le trafic choisi"** restreint les compteurs, le graphique, le tableau
    Connexions et son CSV aux programmes et aux serveurs que vous avez choisis. Cela change ce que
    vous VOYEZ - jamais ce qui est capturé, jamais ce qui est dégradé, et vous pouvez le basculer à
    tout moment.
  - **"Capturer seulement les serveurs choisis"** restreint *la capture elle-même* : le pilote cesse
    de remettre autre chose que le trafic de votre destination, de sorte que les pages couvrent ce
    trafic parce qu'il n'y a rien d'autre à couvrir. Il est fixé au démarrage de la session, et ne
    fonctionne que pour une destination que le langage de filtre du pilote sait exprimer - une
    adresse simple, une liste, une plage ou un CIDR. Un caractère générique, un motif `re:` ou un
    ciblage de processus seul ne peuvent pas être poussés dans le pilote, et l'option ne fait alors
    rien. Les Paramètres disent lequel des deux vous obtenez **avant** la session, le journal le
    redit au début, et **"Trafic capturé"** dans les détails de la session l'enregistre pour
    l'exécution.

  Quel que soit celui qui est actif, **une ligne sur les pages En direct et Connexions dit ce que
  les chiffres couvrent**, y compris le cas où la capture est restreinte *et* où une cible de
  processus est définie - l'outil capture alors le trafic de votre destination venant de tous les
  processus et dégrade la part d'un seul processus, si bien que les compteurs couvrent plus que la
  dégradation. **Trois compteurs restent sur le trafic complet même avec "Compter seulement le
  trafic choisi" activé** : "Débordement de file", "Rejetés à l'arrêt" et "Échec d'envoi" comptent
  des paquets que *cet outil* a perdus, y compris du trafic que vous n'avez jamais ciblé, et les
  masquer cacherait les propres dégâts de l'outil. Le fichier qui grandit ne suit pas non plus cet
  interrupteur : il porte les deux totaux dans des colonnes séparées. Une capture restreinte est
  bien notée par ligne dans `capture_narrowed`, parce qu'elle change ce qui a été compté tout court.
  Le rapport de reproduction et `--format json` portent toujours les deux nombres.
- **La limite de débit façonne la MOYENNE** - le seau à jetons laisse passer de brèves rafales, le
  "Pic réception/envoi" (moyenné sur une fenêtre de 1 s) peut donc être un peu supérieur à la limite
  fixée. Les doublons comptent dans la limite (la seconde copie parcourt elle aussi la liaison).
- **La durée se compte à partir du début** - elle est verrouillée pendant une session. Quand le
  temps est écoulé, la session s'arrête et laisse les résultats à l'écran.
- **Arrêter une session abandonne les paquets qui attendent dans la file de délai** - la fin est
  immédiate. Avec une `latency` élevée, cela se voit comme un "trou" ponctuel. Ce n'est pas un bug.
- **Une défaillance en cours de session se termine toujours par un réseau rétabli** - si le thread
  de capture ou de réinjection meurt, ou cesse de progresser pendant 10 secondes, le moteur arrête
  la session de lui-même et libère le pilote (*fail-open*), au lieu de garder un handle ouvert que
  personne n'atteint (c'était un vrai chemin vers "l'utilisateur n'a soudain plus Internet"). La
  raison va dans le journal et dans la liste des événements. Un thread encore bloqué après cela est
  laissé de côté plutôt qu'attendu, et la session suivante le dit dans le journal.
- **Fermer le programme libère le pilote WinDivert** - pas après chaque session (un redémarrage de
  session doit être instantané), mais **une seule fois, à la sortie**. Tant que le pilote est chargé,
  le noyau garde ouvert le `WinDivert64.sys` situé à côté de l'exe - et alors **le dossier du programme
  ne peut pas être supprimé, même s'il paraît vide** (Windows vous laisse supprimer un fichier dont un
  handle est ouvert : il disparaît de la liste mais reste en *suppression en attente* et bloque le
  dossier). S'il reste quelque chose, le sauvetage sans redémarrage est
  `BeanNetworkTester.exe --cleanup-driver` (ou `sc stop
  WinDivert` + `sc delete WinDivert`). À la sortie, le programme ne touche qu'au service `WinDivert`
  qu'il charge, et le laisse chargé tant qu'une autre copie de ce programme l'utilise.
  `--cleanup-driver` arrête aussi `WinDivert1.4` et `WinDivert1.1`, que d'autres programmes installent.

## Articles sur Bean Network Tester

- [How to Test Applications Under Poor Network Conditions with Bean Network
  Tester](https://www.softwaretestingmagazine.com/knowledge/how-to-test-applications-under-poor-network-conditions-with-bean-network-tester/) -
  Software Testing Magazine (en anglais)
- [Symulacja niekorzystnych warunków sieciowych podczas testowania aplikacji z Bean Network
  Tester](https://testerzy.pl/baza-wiedzy/narzedzia/symulacja-niekorzystnych-warunkow-sieciowych-podczas-testowania-aplikacji-z-bean-network-tester) -
  testerzy.pl (en polonais)

## Contribuer

Les contributions sont les bienvenues. [CONTRIBUTING.md](CONTRIBUTING.md) explique comment configurer
les tests et quelles conventions le projet suit. Veuillez aussi lire le
[Code de conduite](CODE_OF_CONDUCT.md). Les rapports de bug et les demandes de fonctionnalités passent
par les modèles d'issue, et les problèmes de sécurité sont traités en privé via la
[politique de sécurité](SECURITY.md).

## Soutenir le projet

Le projet est développé par **DonislawDev** et il est gratuit. Si l'outil vous fait gagner du temps et
que vous souhaitez voir apparaître plus de fonctionnalités, vous pouvez **volontairement** soutenir son
développement :

**https://donislawdev.com/support/**

Le soutien est entièrement facultatif - toutes les fonctionnalités marchent sans lui. **Faire un
don** dans le panneau de gauche du programme y mène. Le bouton **GitHub** à côté ouvre la page de ce
projet.

## Auteur

**DonislawDev** - https://donislawdev.com/

Bean Network Tester est développé avec une méthode de travail assistée par IA.

## Licence

Bean Network Tester est un **logiciel libre et open source**, sous licence **GNU General Public
License, version 3 (GPLv3)** - voir le fichier [LICENSE](LICENSE).

En bref : vous êtes libre de l'utiliser à n'importe quelle fin (privée ou commerciale), d'étudier son
fonctionnement et de le modifier, et d'en redistribuer des copies - y compris modifiées - à condition
de transmettre le programme sous les mêmes termes GPLv3 et de rendre le code source correspondant
disponible. Le programme est fourni "EN L'ÉTAT", sans garantie ni responsabilité de la part de
l'auteur. L'auteur est **DonislawDev**.

### Marques et chiffres des réseaux

Ookla, Speedtest, Starlink, HughesNet et Viasat sont des marques de leurs propriétaires respectifs.
Elles ne sont nommées dans ce projet que pour une seule raison : dire de **quelles mesures publiées**
proviennent les chiffres d'un réseau. Bean Network Tester n'est ni affilié à aucune d'elles, ni
approuvé, ni sponsorisé par elles, et aucune de leurs données n'est redistribuée ici - seulement des
chiffres isolés, cités avec leur source, comme n'importe quel document technique en cite un.

### Ce que vous produisez avec est à vous

**La GPL couvre le programme, pas ce qu'il produit.** Les fichiers de scénario que vous écrivez, les
réseaux enregistrés et les fichiers de paramètres, les rapports de reproduction, les CSV exportés,
les fichiers journaux et les captures d'écran sont votre propre travail. Utiliser Bean Network Tester
ne les place pas sous la GPL et ne vous oblige à rien publier. Gardez-les privés, livrez-les avec un
produit propriétaire, vendez-les - c'est votre choix.

Une seule chose à garder à part : les scénarios d'exemple qui sont fournis **avec** le programme, dans
le dossier `scenarios/`, font partie du projet et sont sous GPLv3 comme le reste. Un scénario que vous
écrivez vous-même ne l'est pas, même si vous êtes parti de l'un d'eux en changeant les chiffres.

### Les paquets pour les tests : MPL-2.0

Le code des paquets `beannetworktester` pour les tests (pip et npm, la partie que vos tests
importent, ici dans `python/beannetworktester` et `npm/beannetworktester`) est sous Mozilla Public
License 2.0 (MPL-2.0), pas sous la GPL. Vous pouvez l'utiliser dans les tests de n'importe quel
projet, y compris propriétaire, et vos tests restent les vôtres. Si vous modifiez l'un de ces
fichiers et le diffusez, ce fichier reste sous MPL-2.0. Le programme que contiennent les paquets est
le même programme sous GPLv3 que partout ailleurs, et il s'exécute comme un programme à part.

## Composants tiers

Le programme utilise des bibliothèques d'autres auteurs, sous leurs propres licences - parmi elles
**[WinDivert](https://www.reqrypt.org/windivert.html)** et
**[PyDivert](https://github.com/ffalcinelli/pydivert)** sous **LGPLv3**,
**[psutil](https://github.com/giampaolo/psutil)** (BSD), **[CPython](https://www.python.org/)**
(PSF), **[Qt](https://www.qt.io/)** et **[Qt for Python](https://doc.qt.io/qtforpython-6/)**
(LGPLv3), **[OpenSSL](https://www.openssl.org/)** (Apache 2.0, dans le zip Windows, pour le TLS de
l'outil NAT et STUN - le paquet Linux utilise celui du système) et le chargeur d'amorçage de
**[PyInstaller](https://pyinstaller.org/)**. La liste complète, les versions et les adresses des
sources se trouvent dans [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md), et les textes complets
des licences dans le dossier `licenses/`. Depuis le programme : `--license` (CLI) ou le bouton **À
propos** de l'interface.

Les bibliothèques LGPL peuvent être remplacées par vos propres versions compatibles avec l'interface,
et les deux se remplacent différemment. **WinDivert** est une DLL et un pilote chargés depuis le
disque à l'exécution, vous remplacez donc les fichiers dans `_internal\pydivert\windivert_dll\` - c'est
pourquoi le programme est construit en **onedir** plutôt qu'en fichier unique. **PyDivert** est du
Python pur et est compilé dans le .exe, il se remplace donc en reconstruisant le programme avec votre
version, ou en l'exécutant depuis les sources. Déposer une copie modifiée à côté du .exe ne
fonctionne pas, et
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) le dit plutôt que de vous laisser le découvrir. La
GPLv3 est compatible avec les licences de ces composants, et rien dans la licence du projet ne
restreint les droits qui en découlent.

## Vie privée : aucune télémétrie

Bean Network Tester **n'envoie rien de lui-même**. Il n'a ni télémétrie, ni vérification de mise à
jour, ni service externe. L'outil capture le trafic réseau sur votre ordinateur - et ces données
**ne le quittent jamais**. Quelque chose ne sort que quand vous le demandez, de trois façons.

**Une page dans votre navigateur** - la page de soutien ou la page du projet sur GitHub, quand vous
cliquez sur le bouton correspondant.

**Les outils de la page Outils qui envoient quelque chose**, chacun seulement après un clic sur son
bouton :

- **Ping** envoie des requêtes d'écho à l'adresse que vous saisissez, de Ping à "Arrêter".
- **NAT et STUN** envoie, quand vous appuyez sur "Vérifier", quelques requêtes aux deux serveurs que
  vous saisissez et de petits paquets de test à la propre adresse publique de ce réseau.
- **Scan de ports** envoie une connexion TCP ou un datagramme UDP vers chaque port que vous
  choisissez à l'adresse que vous saisissez, et une fois de plus vers un port resté sans réponse et
  interrogé à nouveau, de "Scanner" jusqu'à la fin ou à "Arrêter".
- **Appareils** envoie un datagramme UDP vide à chaque adresse du réseau choisi, deux pings à chaque
  appareil trouvé et une question sur son nom, de "Scanner" jusqu'à la fin ou à "Arrêter". Les noms
  sont cherchés comme dans n'importe quel programme : votre routeur répond le plus souvent, et un
  serveur DNS hors de votre réseau peut recevoir la question si cet ordinateur en utilise un. Les
  appareils trouvés et les noms que vous leur donnez restent dans un fichier sur cet ordinateur.
- **Où est le problème ?** interroge toutes les deux secondes (deux fois par seconde pendant les dix
  premiers tours), de "Vérifier" à "Arrêter", votre routeur, le premier appareil du réseau de votre
  fournisseur, 1.1.1.1 (Cloudflare) et 8.8.8.8 (Google), votre serveur DNS (sur le nom de l'un de
  ces deux) et le serveur que vous saisissez.
- **Lag en charge** envoie des pings à 1.1.1.1 (Cloudflare), ou à 8.8.8.8 (Google) si le premier ne
  répond pas, quatre fois par seconde, de "Mesurer" jusqu'à la fin ou à "Arrêter". Il ne télécharge
  rien.
- **Comparer des serveurs** interroge les serveurs que vous saisissez, deux fois par seconde, de
  "Comparer" jusqu'à la fin ou à "Arrêter".

Quand un endroit ne répond pas aux pings, les trois derniers outils ouvrent à la place une connexion
TCP à son port 443 ou 80, ou au port que vous saisissez, et la ferment aussitôt. Sur un réseau sans
IPv4, ce sont les adresses IPv6 de Cloudflare et de Google qui sont interrogées.

Si vous saisissez un nom au lieu d'une adresse, le système le résout d'abord, comme pour n'importe
quel programme.

**Une application d'assistant IA**, si vous en ajoutez une et activez **Autoriser les assistants IA
à lire et à planifier** dans **Paramètres > Assistants IA** : ce que Bean Network Tester lui dit
(résultats de tests, noms de programmes, adresses) va au service d'IA qu'utilise cette application.
Si le second interrupteur est activé lui aussi, les vérifications réseau qu'elle demande vont là où
elle le demande. **NAT et STUN** et **Où est le problème ?** ne transmettent pas les adresses
publiques de ce réseau, et **Appareils** ne transmet ni les adresses matérielles (MAC), ni les
adresses publiques, ni les noms que vous avez donnés. Plus de détails dans [Assistants IA
(MCP)](#assistants-ia-mcp).

## À propos de SmartScreen et des antivirus

**Depuis la 0.5.0, le .exe est signé**, avec un certificat dont la clé privée vit sur une carte
matérielle qui ne quitte jamais le bureau du mainteneur - Windows nomme donc l'éditeur au lieu
d'afficher "Éditeur inconnu". Sachez ce que cela apporte et ce que cela n'apporte pas : un nouveau
certificat n'a pas encore de réputation SmartScreen, un avertissement peut donc encore apparaître
pendant un temps, et certains antivirus peuvent encore lever une fausse alerte sur un programme qui
demande les droits d'administrateur et charge un pilote réseau. Ce qui change, c'est que
l'avertissement dit maintenant qui l'a signé. Le **pilote WinDivert lui-même est signé numériquement
par son auteur**. Vous pouvez toujours comparer la somme de contrôle SHA-256 de la version
(`SHA256SUMS.txt`) pour confirmer que le fichier est arrivé intact.

**Vous pouvez aussi vérifier ce que contient le téléchargement, pas seulement qu'il est intact.**
Chaque archive de version porte une déclaration signée qui liste tout ce qu'elle contient, établie par
le propre workflow de ce dépôt sur les octets exacts que vous avez téléchargés :

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip -R donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Une somme de contrôle prouve que le fichier correspond à ce que dit la page de la version. Ceci prouve
que la nomenclature (bill of materials) qui l'accompagne décrit ces mêmes octets, et que la déclaration
a été établie par un workflow de ce dépôt plutôt que par la personne qui vous a remis le fichier.

`--predicate-type` n'est pas facultatif. Sans lui, `gh` cherche une déclaration de provenance du build
et répond `HTTP 404`, parce que l'archive que vous téléchargez a été **signée sur la machine du
mainteneur**, et non construite sur un runner - la clé de signature est sur une carte qu'aucun runner
ne peut atteindre. La provenance est attestée pour le build non signé dans le workflow. Ce qui voyage
avec la version, c'est la nomenclature portant sur le fichier signé.

Cette commande demande à GitHub quelles attestations existent. La preuve est aussi livrée **sous forme
de fichier**, `BeanNetworkTester-vX.Y.Z.sigstore.json`, pour que vous puissiez vérifier l'archive
contre une preuve qui a voyagé avec elle :

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip --bundle BeanNetworkTester-v0.5.0.sigstore.json --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Les deux options supplémentaires sont nécessaires et aucune n'est décorative. `--repo` nomme le dépôt
auquel l'identité de signature doit correspondre. `--predicate-type` est là parce que ce bundle est
l'attestation du **SBOM**, et `gh` cherche une attestation de provenance de build sauf indication
contraire - sans elle, vous obtenez "no attestations found with predicate type", ce qui est l'outil
qui se montre précis et non défaillant. Quand le fichier est bon, il n'affiche rien et se termine avec
0. Changez un seul octet et il se termine avec 1.

Trois déclarations, et il vaut la peine de savoir qu'elles répondent à des questions différentes. La
**signature** dit qui se porte garant du fichier. Le **bundle ci-dessus** lie cette archive exacte à sa
nomenclature, et il est établi après la signature, sur les octets que vous avez téléchargés. La
**provenance du build** dit quel commit et quel workflow ont produit le build qui a ensuite été signé
- elle décrit forcément le build non signé, parce que la signature change les octets, et elle vit
dans le magasin d'attestations de ce dépôt plutôt que dans le téléchargement.

### Ce que contient le téléchargement, et comment le vérifier

Chaque version porte un **SBOM** - une liste, au format standard SPDX, de chaque composant tiers du
build avec sa version, sa licence et l'endroit où se trouve son code source. C'est la même liste que
celle qu'affiche `BeanNetworkTester.exe --license`, sous une forme qu'un outil peut lire.

Le SBOM est **signé contre l'archive qu'il décrit**, les deux ne peuvent donc pas être séparés :

```bash
gh attestation verify BeanNetworkTester-vX.Y.Z-windows-x64.zip --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Une somme de contrôle vous dit que le fichier est arrivé intact. L'attestation vous dit que *cette*
nomenclature appartient à *cette* archive, et que la déclaration a été établie par le workflow de
version de ce dépôt. Omettez `--predicate-type` et `gh` cherche à la place une déclaration de
provenance du build et répond `HTTP 404`.
