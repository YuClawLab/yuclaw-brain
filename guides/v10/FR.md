# YUCLAW 10 • L’entreprise pourra-t-elle payer à temps ?

[English](README.md) · [Les 47 fonctions](FONCTIONS.md) · [Versions sur GitHub](https://github.com/YuClawLab/yuclaw-brain/releases)

YUCLAW relie une question de trésorerie aux chiffres, aux dates et aux hypothèses qui déterminent la réponse. Vérifiez un montant dans une source archivée, comparez des options de financement et expliquez ce qui ferait changer le résultat. Outil de recherche et de formation. Aucun conseil en placement.

## Exemple de calendrier

Une entreprise fictive dispose de 4 000 $ au début de la journée. Elle attend 6 000 $ et doit verser 10 000 $ le jour même. Elle ne bénéficie ni d’une marge de crédit ni d’un délai de grâce. Les montants sont en dollars canadiens.

| Quel événement survient en premier ? | Fonds disponibles à l’échéance | Résultat |
|---|---:|---|
| L’encaissement | 10 000 $ | Le paiement intégral est possible. |
| L’échéance du paiement | 4 000 $ | Il manque alors 6 000 $. |
| L’ordre est inconnu | 4 000 $ ou 10 000 $ | Les heures de comptabilisation pourraient changer la réponse. |

Le total de la journée masque cette différence. Cherchez les heures de comptabilisation et vérifiez les restrictions d’utilisation des fonds. Le paiement intégral ne renseigne pas sur les obligations absentes du plan.

## Démarche de recherche

1. **Fixez une date limite.** Précisez la société, la devise et la période. Distinguez la date de l’événement du moment où sa source est devenue accessible.
2. **Suivez les fonds.** Reliez chaque donnée à un passage ou à une cellule de tableau. Vérifiez les unités et les restrictions. Indiquez les hypothèses.
3. **Modifiez une condition.** Décalez l’encaissement d’un jour ou comparez un autre financement. Examinez la dilution et les paiements non couverts. Limitez vos conclusions aux intervalles examinés.
4. **Conservez les sources.** Enregistrez un point de contrôle et comparez les versions. Passez à l’anglais pour revoir le même dossier. Distinguez les citations des conclusions dans votre note.

## Portée et limites

- **Confidentialité.** Les profils ordinaire et privé diffèrent. Vérifiez le profil actif, le lecteur et les réglages réseau. Une adresse locale ne suffit pas à démontrer l’isolation.
- **Compatibilité.** Les essais les plus complets concernent Linux sur ARM64. Deux contrôles PDF sur Mac restent à effectuer. Les essais dans Excel et l’examen indépendant restent en attente. La compréhension par les utilisateurs reste à établir.
- **Récupération.** Un démarrage refusé peut inscrire un diagnostic dans l’espace de travail. Conservez une sauvegarde antérieure à la mise à niveau et une copie d’essai. Les anciennes versions ne lisent pas le nouveau format de l’historique.
- **Interprétation.** Examinez les hypothèses concernant les sources sans heure le jour de la date limite, les fractions d’actions et les taux de change manquants. Les relevés de positions peuvent être incomplets. L’historique des corrections ne garantit pas la possibilité de soumettre une nouvelle contestation dans le navigateur.

## Installation dans un environnement distinct

Utilisez un dossier vide et le fichier wheel de la version 10.0.0. Comparez d’abord son empreinte SHA-256 au manifeste de la version. Ces commandes supposent Python 3.12 et peuvent télécharger des dépendances. Le module conserve le nom `v9.delta` pour assurer la compatibilité. Utilisez uniquement des données fictives. Arrêtez-vous en cas d’échec.

```sh
python3.12 -m venv .yuclaw-10
. .yuclaw-10/bin/activate
python -m pip install ./yuclaw-10.0.0-py3-none-any.whl
python -I -m v9.delta installed --expect-wheel ./yuclaw-10.0.0-py3-none-any.whl
python -I -m v9.delta practice-init ./yuclaw-practice --question-journey --action-sources --financing --funding
python -I -m v9.delta start ./yuclaw-practice --port 0 --profile private
```

Ouvrez l’adresse locale indiquée dans le terminal. Pour quitter, appuyez sur Ctrl-C. Si le lecteur protégé ou le profil privé ne démarre pas, laissez les protections actives et consultez le diagnostic. Pour revenir en arrière, restaurez ensemble l’application précédente et la sauvegarde correspondante. Conservez séparément les modifications récentes.
