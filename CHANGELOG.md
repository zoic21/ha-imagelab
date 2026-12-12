# Nouveautés d’Image Lab

## 0.3.6

**À vérifier dans vos automatisations.** Si une analyse échoue (caméra indisponible, identifiant introuvable, etc.), l’action `image_lab.analyze` signale désormais une erreur Home Assistant au lieu de renvoyer `status: error`. Pour poursuivre l’automatisation dans ce cas, ajoutez `continue_on_error: true` à l’action et vérifiez que la variable de réponse existe avant de la lire. Un résultat indéterminé conserve le statut `unknown`.

- **Analyses à la demande.** Le bouton « Tester » et les appels à `image_lab.analyze` interrompent le délai de confirmation automatique en cours pour la même analyse et demandent leur propre capture.
- **Capteurs binaires.** Image Lab empêche la suppression d’un état encore associé au capteur. Pour modifier l’association, ouvrez **Réglages → Publication**.
- **Comparaison et historique.** Le moteur Pillow réutilise mieux les images déjà préparées dans les grandes galeries. L’historique s’affiche correctement après un aller-retour rapide entre les onglets.
- **Caméras et couleurs.** Image Lab évite de solliciter une caméra lorsque toutes les analyses prévues sont déjà occupées. Une zone couvrant toute l’image donne la même palette JPEG qu’une analyse sans recadrage.
- **Interface.** Sur mobile, la zone reste verrouillée pendant son enregistrement. Les fenêtres redimensionnables conservent la pleine largeur et les titres des dialogues sont accessibles aux lecteurs d’écran sur Home Assistant 2026.10.

## 0.3.5

- **Fenêtres sur mobile.** Les marges sont harmonisées avec celles d’Alert Manager. Les fenêtres s’affichent sur toute la largeur. Faites glisser la poignée pour ajuster leur hauteur.
- **Images de référence.** Le bouton « + » est placé à droite du champ « Nouvel état », sur la même ligne.

## 0.3.4

- **Sur téléphone**, les fenêtres de réglages, de sélection de zone et d’historique occupent toute la largeur de l’écran. Faites glisser la poignée pour ajuster la hauteur, ou touchez la croix en haut à gauche pour fermer. Vous pouvez tracer une zone sur l’image sans redimensionner la fenêtre.
- **Home Assistant 2026.12.** Image Lab a été testé avec la version bêta. Vous le retrouverez dans la catégorie « Reconnaissance d’images » du Marketplace.

## 0.3.3

- **Installation.** Le README décrit le Marketplace intégré à Home Assistant 2026.11, son ajout depuis un lien et le parcours de configuration. L’installation via HACS reste indiquée pour Core 2026.10.

## 0.3.2

- **Installation.** Home Assistant installe Tarsius et ncnn avec Image Lab avant le chargement de l’intégration, au lieu de les installer lors de la première analyse.
- **HACS.** La recherche dans le catalogue est le premier parcours documenté ; le dépôt personnalisé reste indiqué si Image Lab n’y figure pas encore.

## 0.3.1

- **Comparaison d’images.** La ligne « Référence la plus proche » affiche la vignette, le libellé et le lien vers la référence. La pastille d’état apparaît une seule fois, sur la ligne qui déplie les scores.
- **Liste des analyses.** Un espace de 4 px sépare le nom de chaque analyse de son sous-titre.

## 0.3.0

- **Résultats d’analyse.** Le bouton « Tester » est aligné avec le titre et la date apparaît juste en dessous. Les quatre types d’analyse présentent leurs résultats sous l’image.
- **Détection d’objets.** Chaque type d’objet a sa couleur. Le cadre sur l’image et la pastille qui indique le nom de l’objet et son score utilisent la même couleur.
- **Comparaison d’images.** Un clic sur la pastille d’état déplie les scores sous la capture. Les scores et les panneaux de référence se déplient sans surbrillance.
- **Palette et compteur.** Les couleurs extraites et leurs codes s’affichent sous la capture. La lecture du compteur apparaît dans une pastille avec son unité.
- **Configuration.** Sur ordinateur, les onglets avec icônes sont centrés en haut de la page et la flèche de retour reste à gauche. Le bouton flottant « Enregistrer » apparaît lorsqu’un réglage est modifié.

## 0.2.0

- **Comparaison d’images.** La référence la plus proche apparaît en légende sous la capture analysée. Sa vignette, son état et un lien permettent de retrouver la photo dans la galerie.
- **Réglages.** Le panneau affiche un aperçu de la source et regroupe les réglages de publication de l’entité. Sur mobile, les onglets sont accessibles en bas de l’écran.
- **Confirmation des changements.** La seconde lecture, lorsqu’elle est configurée, s’applique aux analyses planifiées par Image Lab. Les tests depuis le panneau et les analyses lancées par une action ou une automatisation rendent leur résultat dès la première lecture.
- Sur ordinateur et sur mobile, l’accueil regroupe les analyses par type avec leur dernière vignette. Les captures verticales restent dans leur ligne.
- Les formulaires ouverts depuis le panneau pour créer ou renommer une analyse ne font plus apparaître Image Lab parmi les intégrations découvertes.
- **Analyses de caméra.** Image Lab évite un décodage redondant à chaque analyse. Les zones de palette et de détection sont archivées à leur résolution d’origine, avec une compression sans perte plus rapide pour les captures en couleur.
- **Métadonnées des captures.** Pour lire la palette, le relevé du compteur ou les objets détectés, utilisez `GET /api/image_lab/preview/{profile_id}/{image_id}?metadata=1`. Le JSON inclut les dimensions, la date et le résultat. Les clients qui lisaient les en-têtes `X-Image-Lab-*` de l’aperçu peuvent utiliser l’identifiant de capture fourni par son `ETag`.
- **Clients externes.** L’ancien `POST /api/image_lab/preview/{profile_id}` est retiré. Pour lancer une analyse, utilisez l’action Home Assistant `image_lab.analyze` ou la commande WebSocket `image_lab/test_source` avec `profile_id`. Pour régler la fréquence d’une caméra, remplacez `image_lab/set_schedule` par `image_lab/set_publication`, avec `profile_id` et `settings.interval_minutes`.

## 0.1.0

Première version stable d’Image Lab pour Home Assistant. Les images sont analysées localement et les résultats peuvent déclencher vos automatisations.

- **Comparaison d’images.** Apprenez plusieurs états à partir de photos de référence, par exemple « volet ouvert » et « volet fermé ». Vous pouvez corriger une capture depuis l’historique et demander une seconde lecture avant de publier un changement.
- **Couleurs et objets.** Récupérez les couleurs d’une pochette quand le morceau change, ou détectez et comptez des objets dans une zone de l’image d’une caméra.
- **Compteurs mécaniques.** Cadrez les rouleaux et les aiguilles, confirmez l’index de départ et suivez les relevés dans Home Assistant.
- **Configuration.** Le panneau Image Lab réunit les réglages, les tests et l’historique. Les zones se dessinent à la souris ou au doigt.

Installation via HACS en ajoutant `zoic21/ha-imagelab` comme dépôt personnalisé de catégorie **Intégration**. Home Assistant Core **2026.10.4** ou ultérieur est requis.
