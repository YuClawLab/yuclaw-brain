# Atelier YUCLAW des changements de modèle — démarrage rapide

## 1. Ce qu'il fait
Les nouvelles informations sur une société deviennent des propositions de changement d'un modèle de trésorerie sur trois ans. Vous examinez les preuves et les contre-preuves, vous approuvez ou rejetez, et vous recevez un `changes.xlsx` séparé ainsi qu'un dossier de preuves vérifiable par n'importe qui. Votre classeur n'est jamais modifié ; au plus, un changement approuvé est écrit dans une copie.

## 2. États affichés
- Fait : `PARSER_EXTRACTED` ou `MODEL_EXTRACTED` (en attente) → `OWNER_REVIEWED`, `OWNER_CORRECTED`, `DISPUTED` ou `UNRESOLVABLE` après votre revue.
- Proposition : `REVIEW_REQUIRED` → `APPROVED` ou `REJECTED` → `APPLIED` ; `INVALIDATED` lorsqu'un fait ou une source cité a changé ; `WITHDRAWN` lorsque son auteur l'a remplacée.
- Valeurs : `OBSERVED`, `DERIVED`, `ASSUMED` (un scénario explicite) ou `UNKNOWN` (jamais zéro).

## 3. Exemple reproductible (données fictives)
```
python3 -m v9.delta selftest
python3 -m v9.delta demo --workspace /tmp/delta-demo/ws --out /tmp/delta-demo/out
python3 -m v9.delta verify /tmp/delta-demo/out/fict_expansion_packet.zip
```
Le vérificateur indique PASS pour l'intégrité et l'arithmétique. La correspondance avec la source reste `NOT_VERIFIED` et le libellé du réviseur `NOT_AUTHENTICATED`, par conception.

## 4. Revoir les faits
1. Démarrer l'atelier en boucle locale : `python3 -m v9.delta serve --workspace <ledger> --out <dir> --port 0 --batch <BATCH.json>`
2. Ouvrir la page de revue des faits (`/review/facts`), choisir le lot, lire chaque passage, la lecture proposée, l'interprétation concurrente et le résultat du modèle touché.
3. Choisir CONFIRMED, CORRECTED (avec valeur et classe d'erreur), REJECTED (avec classe d'erreur) ou UNRESOLVABLE. Rien n'est présélectionné.
4. En ligne de commande : `python3 -m v9.delta review-fact --workspace <ledger> --fact <id> --decision CONFIRMED --reviewer <nom> --role OWNER --reason "<motif>"`

Seules les décisions enregistrées avec le rôle OWNER deviennent des libellés d'évaluation.

## 5. Exporter et vérifier
Dans la vue d'export, produire `changes.xlsx` et le dossier, puis lancer `python3 -m v9.delta verify <dossier.zip>` sur toute machine disposant du paquet.

## 6. Limites
- Un hachage montre que les octets n'ont pas changé ; il ne montre pas qu'un passage soutient une interprétation.
- Les chiffres sont des sensibilités du modèle à des entrées typées. Ce ne sont ni des prévisions, ni des valorisations, ni des conseils.
- Un besoin de financement est signalé, jamais comblé par un financement supposé.
- L'atelier est un outil mono-utilisateur en boucle locale. Un libellé de réviseur n'est pas une identité authentifiée.
