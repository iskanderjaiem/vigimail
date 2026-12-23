<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Demandez à votre maison ce qu'il y a dans vos e-mails
</h1>

<p align="center"><b>Elle répond à voix haute, résume votre journée le matin, et agit quand un e-mail le dit.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Version"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 ou plus récent">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iskanderjaiem/vigimail" alt="Licence MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · Français · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

*Quand arrive mon colis ? Que me reste-t-il à payer ? À quelle heure est mon train lundi ?* Vos e-mails le savent. Votre maison peut maintenant vous le dire.

**Vigimail est une intégration [Home Assistant](https://www.home-assistant.io) qui lit votre boîte mail avec l'IA de votre choix.** Posez une question, écoutez votre journée au petit-déjeuner, ou reliez un e-mail à un scénario. Tout se passe sur une page du menu, sans une ligne de code.

Il fonctionne avec Gmail, iCloud, Yahoo, Proton Mail et la plupart des boîtes mail avec IMAP. Vous choisissez l'IA : Google Gemini, OpenAI, Claude, ou un modèle local avec Ollama.

<div align="center">

![Une question sur un colis reçoit sa réponse. Puis une phrase relie les prochains colis à un scénario, 10 minutes avant leur arrivée](docs/images/ask.fr.gif)

</div>

## Demander, écouter, agir

**Demander.** Écrivez votre question sur la page Vigimail, ou posez-la à l'[assistant vocal](https://www.home-assistant.io/voice_control/) de la maison, sur un appareil vocal ou sur votre téléphone. Vous obtenez le jour, l'heure ou le montant. Quand vos e-mails ne le disent pas, Vigimail le dit.

**Écouter.** Chaque matin, une enceinte peut résumer votre journée en quelques phrases : les livraisons, les rendez-vous, qui attend une réponse, ce qu'il reste à payer. Vous choisissez l'heure et la pièce. Elle peut attendre que quelqu'un entre, et se tait quand rien ne compte.

**Agir.** Écrivez *Quand un colis est prévu, lance le scénario Livraison 10 minutes avant*. Vigimail trouve ces e-mails, montre ce qu'il a compris, et crée une automatisation ordinaire que vous pouvez ouvrir et modifier. Quand un autre e-mail déplace la livraison, la maison suit.

![La page Vigimail : la réponse à une question, le point du jour, ce qui vous attend et ce qui est à venir](docs/images/page.fr.png)

## 10 idées pour commencer

| | Vous demandez, ou écrivez | Votre maison |
| ---: | --- | --- |
| 1 | *Quand arrive mon colis ?* | donne le jour et le créneau, quel que soit le magasin ou le transporteur |
| 2 | *À quoi ressemble ma journée ?* | raconte les livraisons, les rendez-vous et ce qui presse. D'elle-même chaque matin, si vous voulez |
| 3 | *Que me reste-t-il à payer ?* | énumère les factures qui vous attendent, avec leur montant et le dernier jour |
| 4 | *Qui attend ma réponse ?* | nomme les personnes, pas les newsletters |
| 5 | *À quelle heure est mon train lundi ?* | retrouve le billet, même acheté il y a deux mois. Demandez aussi le numéro de dossier |
| 6 | *Quand un colis est prévu, lance le scénario Livraison 10 minutes avant* | le fait pour chaque colis, même quand le créneau change |
| 7 | *Quand ma facture internet dépasse 40 €, allume la lampe du bureau* | suit tout montant qui revient dans vos e-mails : un prix, un tarif, un solde |
| 8 | *Préviens-moi si le rapport de sauvegarde de la nuit n'arrive pas* | remarque l'e-mail qui manque |
| 9 | *Mets mes horaires de travail dans le calendrier* | le tient à jour, pour votre tablette murale et votre réveil |
| 10 | *Quand une coupure de courant est annoncée, charge la batterie la veille au soir* | se prépare pendant que vous pensez à autre chose |

Les questions 1 à 5 marchent aussi à voix haute. Utilisez vos mots, dans votre langue. Qui que soit l'expéditeur, et quelle que soit la forme de l'e-mail, l'IA trouve les jours, les heures et les montants, et Vigimail les vérifie dans l'e-mail.

## Ce qui le distingue

| | Les autres | Vigimail |
| --- | --- | --- |
| Gmail, Gemini et les autres assistants | répondent sur un écran, quand vous les ouvrez | répond dans la pièce, parle de lui-même le matin, et agit sur la maison |
| L'[intégration IMAP](https://www.home-assistant.io/integrations/imap) | vous donne le texte de chaque e-mail. À vous d'écrire un modèle pour chaque mise en page | comprend votre question ou votre phrase, quelle que soit la mise en page |
| [Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages) | suit les colis des transporteurs qu'il connaît | lit n'importe quel expéditeur, pour n'importe quel sujet. Les deux vont bien ensemble |
| Une intégration par magasin ou par fournisseur | existe pour quelques-uns, et casse quand leur site change | marche avec tous ceux qui envoient des e-mails |

<!-- ha-marketplace:exclude-start -->
## Installer

Il faut Home Assistant 2026.8 ou plus récent.

[![Ouvrir la Marketplace sur Vigimail](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Ouvrez la Marketplace (HACS avant Home Assistant 2026.11), puis ⋮ > **Dépôts personnalisés**.
2. Ajoutez `https://github.com/iskanderjaiem/vigimail` comme **Intégration**, et téléchargez Vigimail.
3. Allez dans **Paramètres > Appareils et services > Ajouter une intégration** et choisissez **Vigimail**.

<details>
<summary>Sans la Marketplace</summary>

Copiez le dossier `custom_components/vigimail` dans le dossier `custom_components` de votre configuration, redémarrez Home Assistant, puis faites l'étape 3.
</details>
<!-- ha-marketplace:exclude-end -->

## Régler

1. **Votre boîte mail.** Saisissez votre adresse. Vigimail trouve le serveur et vous dit où obtenir le mot de passe. Gmail, iCloud et Yahoo demandent un *mot de passe d'application* : il se crée en une minute et se révoque quand vous voulez.
2. **Ce qu'il peut faire.** Lire tous vos e-mails sauf les publicités, pour connaître votre journée, ou seulement ceux que vous désignez. Répondre à voix haute, ou seulement sur sa page.
3. **Une IA.** Vigimail utilise celle de votre Home Assistant : [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) avec une clé gratuite, [OpenAI](https://www.home-assistant.io/integrations/openai_conversation), [Claude](https://www.home-assistant.io/integrations/anthropic), [Ollama](https://www.home-assistant.io/integrations/ollama) ou [llama.cpp](https://www.home-assistant.io/integrations/llama_cpp) sur votre propre ordinateur, ou toute autre qui propose les [tâches d'IA](https://www.home-assistant.io/integrations/ai_task). Sans IA, Vigimail sait tout de même remarquer un e-mail qui n'arrive pas.
4. **C'est tout.** Ouvrez **Vigimail** dans le menu : quelques minutes plus tard, votre journée y est.

## Partout dans Home Assistant

La page n'est que le début. Vigimail ajoute aussi :

- un **calendrier** avec tout ce que vos e-mails prévoient, et des capteurs pour ce qui vous attend et pour le point du jour, prêts pour vos tableaux de bord ;
- un **appareil par surveillance**, avec son calendrier, le montant ou le total et leurs valeurs passées, et un événement quand quelque chose est prévu, changé, annulé ou manquant ;
- une **alerte** sur vos téléphones, quand vous en voulez une ;
- deux **actions**, `vigimail.ask` et `vigimail.news`, pour vos propres scripts.

[Les recettes](docs/automations.md) (en anglais) montrent quoi en faire, et [un modèle](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) s'occupe de l'avant, du pendant et de l'après d'un événement.

## Peu de requêtes à l'IA, exprès

Chercher de nouveaux e-mails n'utilise aucune IA : Vigimail le fait tout seul, dès que votre messagerie en annonce un, et toutes les 15 minutes.

Si vous le laissez lire tous vos e-mails, il écarte les publicités, lit les autres une seule fois, jusqu'à huit à la fois, et n'en garde qu'une courte note. Le point du jour prend une requête de plus, une question une ou deux.

Les surveillances sont encore plus légères. Après deux factures du même expéditeur, Vigimail retient où le montant est écrit et lit les suivantes tout seul. L'IA revient confirmer un changement avant de vous prévenir, et contrôler un e-mail sur dix.

Une limite quotidienne, 60 requêtes par défaut, vous évite les surprises. Elle ne bloque jamais vos questions.

## Vos e-mails restent à vous

- **Lecture seule.** Vigimail ne peut ni envoyer, ni déplacer, ni supprimer un e-mail, et ne le marque même pas comme lu.
- **Aucun serveur à nous.** Votre mot de passe, et les courtes notes que Vigimail garde 45 jours, restent dans votre Home Assistant.
- **Ce que l'IA voit.** Si vous l'acceptez, le texte de vos e-mails sauf les publicités, sans les liens et avec les numéros de compte et de carte bancaire cachés. Sinon, seulement les e-mails qui correspondent à une surveillance et, quand vous en créez une, une liste d'expéditeurs et d'objets parmi lesquels choisir.
- **Pas de codes de connexion.** Les e-mails qui apportent un code à usage unique sont mis de côté : ni l'IA ni votre enceinte ne les reçoivent.
- **Qui peut demander.** La page est réservée aux administrateurs de votre Home Assistant. Tout le monde à la maison peut poser une question à voix haute, sauf si vous le désactivez.
- **Vous choisissez l'IA.** Avec une IA locale, rien ne quitte la maison. Celles en ligne ont leurs propres règles. Google, par exemple, [peut utiliser ce que vous envoyez](https://ai.google.dev/gemini-api/terms) avec une clé gratuite et demande de ne pas envoyer d'informations personnelles, sauf dans l'Espace économique européen, en Suisse et au Royaume-Uni, où les clés gratuites suivent les règles des clés payantes.

## Boîtes mail

| Boîte mail | Accès |
| --- | --- |
| Gmail, Google Workspace, iCloud, Yahoo, AOL | avec un mot de passe d'application |
| Orange, Free, SFR, La Poste, votre propre domaine | le serveur est trouvé tout seul, ou vous le saisissez |
| Proton Mail | avec [Proton Mail Bridge](https://proton.me/mail/bridge) chez vous |
| Outlook.com, Hotmail, Microsoft 365 | pas directement : Microsoft n'accepte plus de mot de passe. Transférez les e-mails à suivre vers une autre boîte |
| Tuta | non, sans accès IMAP |

## Questions

### Est-ce que ça marche avec Gmail ?

Oui, avec un mot de passe d'application. Il n'y a aucun projet Google Cloud à créer. Vigimail voit aussi les e-mails qu'un filtre écarte de la boîte de réception.

### Est-ce gratuit ?

Oui, et le code est ouvert. Une IA locale ne coûte rien. Une clé gratuite de Google Gemini non plus : quand sa limite quotidienne est atteinte, vos e-mails attendent.

### Quel assistant vocal faut-il ?

Aucun pour la page. Pour demander à voix haute, n'importe quel [assistant de Home Assistant](https://www.home-assistant.io/voice_control/), sur votre téléphone ou sur un appareil vocal. Celui de base connaît les questions courantes en six langues. Un assistant qui utilise une IA les comprend toutes.

### À quelle vitesse réagit-il ?

Une question prend quelques secondes. Avec Gmail et la plupart des boîtes mail, une surveillance lit un e-mail quelques secondes après son arrivée. Sinon, dans les 15 minutes.

### Un e-mail peut-il tromper ma maison ?

N'importe qui peut vous écrire, alors Vigimail est prudent. Un e-mail au faux expéditeur est laissé de côté quand votre messagerie le repère. Une heure ou un montant qui n'est pas dans l'e-mail est refusé, comme une date qui le contredit. Seul l'expéditeur d'une date peut la déplacer. L'IA n'a aucun outil et ne fait que répondre à des questions, et aucun lien n'arrive jusqu'à vos alertes.

Une IA peut quand même se tromper, et n'importe qui peut vous écrire. C'est pourquoi la page ne propose ni serrure, ni portail, ni alarme.

### Et sans Home Assistant ?

Une [édition pour Google Sheets](google-sheets/README.fr.md), plus petite, surveille une boîte Gmail une fois par jour. Il ne faut rien d'autre qu'un compte Google.

## Aide

- Quelque chose ne marche pas ? [Dites-le-nous](https://github.com/iskanderjaiem/vigimail/issues/new/choose), avec le fichier de diagnostic (Vigimail > ⋮ > *Télécharger les diagnostics*). Il ne contient ni e-mail, ni nom, ni montant.
- Envie d'aider ? Lisez [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais). Une boîte mail et une IA de démonstration permettent de tout essayer sans les vôtres.
- Votre maison lit maintenant vos e-mails ? Une étoile sur [GitHub](https://github.com/iskanderjaiem/vigimail) aide les autres à trouver Vigimail.

[Licence MIT](LICENSE). Vigimail n'est lié ni à Home Assistant, ni à Google, ni à un fournisseur de messagerie.
