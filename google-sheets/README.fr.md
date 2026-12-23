# Vigimail pour Google Sheets

[English](README.md)

La même idée sans Home Assistant. Un script dans un Google Sheet lit votre Gmail une fois par jour et ne vous écrit que s'il y a quelque chose d'important. C'est gratuit et cela tourne chez Google, même ordinateur éteint.

## Installer

1. Créez une clé Gemini sur [aistudio.google.com/apikey](https://aistudio.google.com/apikey). Elle est gratuite.
2. Créez un [nouveau Google Sheet](https://sheets.new). Ouvrez **Extensions > Apps Script**.
3. Remplacez ce qui s'y trouve par le contenu de [Vigimail.gs](Vigimail.gs), enregistrez, puis rechargez le Sheet.
4. Dans le nouveau menu **Vigimail**, choisissez **1. Installer**. Google demande votre autorisation. Il prévient que l'application n'est pas validée, car c'est votre propre copie : choisissez *Paramètres avancés*, puis *Accéder à…*.
5. Collez votre clé quand elle est demandée.

## Ajouter une surveillance

Écrivez une phrase dans une ligne vide et cochez la case devant. La prochaine vérification remplit le reste, et apprend la situation actuelle sans rien vous dire. **Vigimail > Vérifier maintenant** le fait tout de suite.

| Colonne | Rôle |
| --- | --- |
| Type | un **changement** de valeur, une **annonce**, un **e-mail manquant**, des **dates** à retenir, ou un **total** du mois |
| Recherche Gmail | les e-mails à lire, dans la [langue de Gmail](https://support.google.com/mail/answer/7190?hl=fr) |
| Lire le (jour) | laissez vide pour lire chaque jour, ou indiquez un jour du mois |
| Attendu le (jour) | vous prévient si l'e-mail n'est pas arrivé cinq jours après. Deviné d'après l'année écoulée |
| Ou silence de (jours) | la même chose pour les e-mails irréguliers |
| Seuil | pour un changement, le pourcentage à ignorer. Pour un total, le montant à ne pas dépasser |
| Ce que je sais | les dernières valeurs. Vous pouvez les corriger |

## Bon à savoir

- Après deux e-mails du même expéditeur, le script trouve le montant tout seul. Gemini revient confirmer un changement, et contrôler un e-mail sur dix.
- Une vérification pose 40 questions à Gemini au maximum. Les e-mails restants sont lus le lendemain.
- Le script ne fait que lire votre Gmail et vous envoyer des e-mails. Google affiche une autorisation plus large, car il n'en propose pas en lecture seule pour ce genre de script.
- Les numéros de compte, de carte bancaire et les liens sont retirés du texte avant que Gemini le voie. Ce que Google en fait dépend des [conditions de Gemini](https://ai.google.dev/gemini-api/terms) et de votre pays.
- **Vigimail > Arrêter** met fin à tout. Pour l'enlever, supprimez le Sheet.
