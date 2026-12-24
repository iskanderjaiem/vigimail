<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Demandez à votre maison ce qu'il y a dans vos e-mails
</h1>

<p align="center"><b>Elle répond à voix haute, et vos appareils agissent quand un e-mail le dit.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Version"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 ou plus récent">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E6F78" alt="Licence MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · Français · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

**Vigimail est une intégration [Home Assistant](https://www.home-assistant.io) qui lit votre boîte mail avec l'IA de votre choix :** Google Gemini, OpenAI, Claude, ou une IA locale avec Ollama. Il fonctionne avec Gmail, iCloud, Yahoo, Proton Mail et la plupart des boîtes mail avec IMAP. Tout se passe sur une page du menu, sans YAML.

<div align="center">

![Une question sur un colis reçoit sa réponse. Puis une phrase suffit pour que l'enceinte de la cuisine annonce les colis livrés](docs/images/ask.fr.gif)

</div>

## Un e-mail arrive, votre maison agit

| L'e-mail | Votre maison |
| --- | --- |
| 📦 Votre colis a été livré | l'annonce dans la cuisine |
| 🏬 Votre colis vous attend au point relais | vous le rappelle quand vous ouvrez la porte d'entrée |
| 🎥 Votre visio est à 14 h | met la lampe du bureau en rouge et l'aspirateur en pause jusqu'à la fin de l'appel |
| 🏫 Un message de l'école, de votre chef ou d'un client | allume la lampe d'alerte jusqu'à ce que vous l'ayez lu |
| 🧾 Votre facture internet, plus chère que le mois dernier | met la lampe d'alerte en rouge jusqu'à ce que vous l'ayez vue |
| 📷 Votre caméra est hors ligne | redémarre sa prise connectée |

Une phrase suffit : *Pendant mes visios, mets la lampe du bureau en rouge.* Vigimail trouve ces e-mails, montre ce qu'il a compris, et crée une automatisation ordinaire que vous pouvez ouvrir et modifier. Il pilote vos lumières, prises, enceintes, chauffage, volets, robots, scènes et scripts.

## Demander, ou simplement écouter

*Quand arrive mon colis ? Que me reste-t-il à payer ? À quelle heure est mon train lundi ?* Demandez sur la page, ou à voix haute avec l'[assistant vocal](https://www.home-assistant.io/voice_control/) de la maison. Quand vos e-mails ne le disent pas, Vigimail le dit.

Chaque matin, une enceinte peut aussi résumer votre journée : livraisons, rendez-vous, factures, qui attend une réponse. Elle se tait quand rien ne compte.

![La page Vigimail : la réponse à une question, le point du jour, ce qui vous attend et ce qui est à venir](docs/images/page.fr.png)

## Ce qui le distingue

- **Gemini, ChatGPT et les autres** répondent sur un écran, quand vous demandez. Vigimail parle dans la pièce et agit sur la maison.
- **L'[intégration IMAP](https://www.home-assistant.io/integrations/imap)** vous donne un texte brut, et vous écrivez un modèle pour chaque expéditeur. Ici, une phrase vaut pour tous.
- **[Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages)** suit les colis des transporteurs qu'il connaît. Vigimail lit n'importe quel expéditeur, pour n'importe quel sujet. Les deux vont bien ensemble.

<!-- ha-marketplace:exclude-start -->
## Installer

Il faut Home Assistant 2026.8 ou plus récent.

[![Ouvrir la Marketplace sur Vigimail](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Appuyez sur le bouton ci-dessus, ou ouvrez la Marketplace, choisissez **Ajouter grâce à un lien** et collez `https://github.com/iskanderjaiem/vigimail`. Installez Vigimail, puis redémarrez Home Assistant. (Avant Home Assistant 2026.11, la Marketplace s'appelle HACS : ⋮ > **Dépôts personnalisés**, type **Intégration**.)
2. Allez dans **Paramètres > Appareils et services > Ajouter une intégration** et choisissez **Vigimail**.
3. Saisissez votre adresse. Vigimail trouve le serveur, et vous dit où obtenir un *mot de passe d'application* si votre boîte mail en demande un, comme Gmail, iCloud et Yahoo.
4. Choisissez ce qu'il peut lire : tous vos e-mails sauf les publicités, ou seulement ceux que vous désignez.
5. Ouvrez **Vigimail** dans le menu. Si Home Assistant n'a pas encore d'IA, la page vous aide à en ajouter une.

<details>
<summary>Sans la Marketplace</summary>

Copiez le dossier `custom_components/vigimail` dans le dossier `custom_components` de votre configuration, redémarrez Home Assistant, puis continuez à l'étape 2.
</details>
<!-- ha-marketplace:exclude-end -->

## Vos e-mails restent à vous

- **Lecture seule.** Vigimail ne peut ni envoyer, ni déplacer, ni supprimer un e-mail, ni le marquer comme lu.
- **Aucun serveur à nous.** Votre mot de passe, et quelques courtes notes, restent dans votre Home Assistant.
- **Vous choisissez l'IA.** Avec une IA locale, rien ne quitte la maison. Une IA en ligne reçoit le texte des e-mails, sans les liens ni les numéros de compte. Les e-mails qui contiennent un code de connexion sont mis de côté. Google [peut utiliser ce que vous envoyez](https://ai.google.dev/gemini-api/terms) avec une clé gratuite, sauf dans l'Espace économique européen, en Suisse et au Royaume-Uni.
- **Personne ne joue avec votre maison.** Les faux expéditeurs sont écartés, comme les heures et les montants qui ne sont pas dans l'e-mail. Ni serrure, ni portail, ni alarme dans la liste.

## Bon à savoir

- **Gratuit et open source.** Une clé gratuite de [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) suffit : une requête lit jusqu'à huit e-mails, et Vigimail répartit ses requêtes sur la journée, dans une limite que vous choisissez.
- **Rapide.** Avec Gmail et la plupart des boîtes mail, la maison réagit quelques secondes après l'e-mail. Sinon, dans les 15 minutes.
- **Autres boîtes mail.** Proton Mail demande son [Bridge](https://proton.me/mail/bridge) chez vous. Outlook.com, Hotmail et Microsoft 365 n'acceptent plus de mot de passe : transférez les e-mails vers une autre boîte.
- **Plus loin dans vos automatisations.** Calendriers, capteurs, événements, actions et modèles : [voyez les recettes](docs/automations.md) (en anglais).
- **Pas de Home Assistant ?** Une [édition pour Google Sheets](google-sheets/README.fr.md), plus petite, surveille Gmail une fois par jour.

## Aide

Quelque chose ne marche pas, ou vous avez une idée ? [Dites-le-nous](https://github.com/iskanderjaiem/vigimail/issues/new/choose). Le fichier de diagnostic ne contient ni e-mail, ni nom, ni montant. Pour participer, lisez [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais) : une boîte mail et une IA de démonstration permettent de tout essayer sans les vôtres.

Si Vigimail vous est utile, une étoile sur [GitHub](https://github.com/iskanderjaiem/vigimail) aide d'autres personnes à le trouver.

[Licence MIT](LICENSE). Vigimail n'est affilié ni à Home Assistant, ni à Google, ni à un fournisseur de messagerie.
