"""Module export : export CSV, affichage du classement dans le terminal et rapport HTML.

Partie de Nawel SKENDRAOUI : F12 (export CSV), F15 (affichage), F17 (rapport HTML).
"""

import csv
import doctest
import io
import sys

from recherche import extrait

# rich est une bibliothèque tierce (requirements.txt) : sans elle, on affiche en texte simple
try:
    from rich.console import Console
    from rich.table import Table
    from rich.text import Text
except ImportError:
    Console = None

# colonnes calculées par stats.py mais utiles seulement à l'intérieur du programme
COLONNES_INTERNES = ["part_ponderee"]


def colonnes_csv(liste_stats, tous=False):
    """Renvoie la liste des colonnes du CSV, dans l'ordre des clés de calculer_stats (F12).
    Les clés qui commencent par "_" (extraits) et les colonnes internes ne sont pas exportées.
    La colonne "retenu" n'est utile qu'avec --tous : sans --tous, tous les documents sont retenus.
    >>> stats = [{"fichier": "a.txt", "occ_python": 2, "part_ponderee": 1.0, "retenu": True,
    ...           "score": 90.0, "_extraits": []}]
    >>> colonnes_csv(stats)
    ['fichier', 'occ_python', 'score']
    >>> colonnes_csv(stats, tous=True)
    ['fichier', 'occ_python', 'retenu', 'score']
    >>> colonnes_csv([])
    []
    """
    if not liste_stats:
        return []
    colonnes = []
    for cle in liste_stats[0]:
        if cle.startswith("_") or cle in COLONNES_INTERNES:
            continue
        if cle == "retenu" and not tous:
            continue
        colonnes.append(cle)
    return colonnes


def exporter_csv(liste_stats, fichier_sortie, tous=False):
    """Écrit le CSV, une ligne par document dans l'ordre du classement (F12).
    Encodage utf-8-sig : UTF-8 avec BOM, pour qu'Excel affiche bien les accents.
    extrasaction="ignore" : DictWriter ignore les clés qui ne sont pas des colonnes.
    Avec une liste vide, on écrit quand même un fichier, qui ne contient que l'en-tête "fichier".
    >>> exporter_csv([{"fichier": "é.txt", "occ_python": 2, "retenu": True, "score": 90.0}], "test_export.csv")
    >>> open("test_export.csv", encoding="utf-8-sig").read().splitlines()
    ['fichier,occ_python,score', 'é.txt,2,90.0']
    >>> open("test_export.csv", "rb").read(3)       # les 3 octets du BOM
    b'\\xef\\xbb\\xbf'
    >>> import os; os.remove("test_export.csv")
    """
    colonnes = colonnes_csv(liste_stats, tous) or ["fichier"]
    with open(fichier_sortie, "w", newline="", encoding="utf-8-sig") as outfile:
        writer = csv.DictWriter(outfile, colonnes, extrasaction="ignore")
        writer.writeheader()
        for stats in liste_stats:
            writer.writerow(stats)


def preparer_extraits(texte, positions, nombre, contexte=30):
    """Renvoie les nombre premiers passages du texte où un motif apparaît (F15).
    Chaque passage est un tuple (morceau, debut, fin) : debut et fin donnent la place
    du motif dans le morceau, pour le surligner. Les retours à la ligne deviennent des espaces.
    Les positions vides (0, 0) des critères de nom sont ignorées.
    Le morceau est découpé par extrait() de recherche.py (Samy).
    >>> preparer_extraits("Le cours de python est le meilleur", [(12, 18)], 1, contexte=6)
    [('rs de python est l', 6, 12)]
    >>> preparer_extraits("python\\net java", [(0, 0), (11, 15), (0, 6)], 5, contexte=3)
    [('python et', 0, 6), ('t java', 3, 7)]
    """
    passages = []
    for debut, fin in sorted(positions):
        if len(passages) == nombre:
            break
        if debut == fin:
            continue
        depart = max(0, debut - contexte)          # même calcul que extrait()
        morceau = extrait(texte, debut, fin, contexte).replace("\n", " ")
        passages.append((morceau, debut - depart, fin - depart))
    return passages


def afficher_classement(classement, top=10, console=None):
    """Affiche dans le terminal un tableau en couleur des top meilleurs documents (F15).
    Sous le tableau, les extraits de chaque document, avec le motif surligné.
    console : la console rich où écrire ; None = le terminal.
    Sans rich, le tableau est affiché en texte simple.
    """
    meilleurs = classement[:top]
    if Console is None:
        print("rang  score  occurrences  fichier")
        for rang, stats in enumerate(meilleurs, start=1):
            print(f"{rang:>4}  {stats['score']:>5}  {stats['occurrences']:>11}  {stats['fichier']}")
            for morceau, _, _ in stats.get("_extraits", []):
                print(f"        ... {morceau} ...")
        return

    console = console or Console()
    tableau = Table(title=f"Classement : {len(meilleurs)} document(s) sur {len(classement)}")
    tableau.add_column("Rang", justify="right")
    tableau.add_column("Fichier", style="cyan")
    tableau.add_column("Score", justify="right", style="bold green")
    tableau.add_column("Occurrences", justify="right")
    tableau.add_column("Critères", justify="right")
    tableau.add_column("Densité", justify="right")
    for rang, stats in enumerate(meilleurs, start=1):
        tableau.add_row(str(rang), stats["fichier"], f"{stats['score']:.1f}",
                        str(stats["occurrences"]),
                        f"{stats['criteres_ok']}/{stats['criteres_total']}",
                        f"{stats['densite']:.1f}")
    console.print(tableau)

    for stats in meilleurs:
        if not stats.get("_extraits"):
            continue
        console.print(f"[bold cyan]{stats['fichier']}[/bold cyan]")
        for morceau, debut, fin in stats["_extraits"]:
            ligne = Text("   … " + morceau + " …")
            ligne.stylize("bold black on yellow", debut + 5, fin + 5)   # 5 = longueur de "   … "
            console.print(ligne)


def exporter_html(classement, fichier_html, top=10):
    """Enregistre le classement et les extraits surlignés dans une page HTML autonome (F17).
    rich enregistre ce qu'il affiche (record=True) puis l'écrit en HTML avec save_html.
    L'affichage se fait dans un io.StringIO, pour ne rien écrire dans le terminal.
    Renvoie False si rich n'est pas installé.
    """
    if Console is None:
        print("Attention : rich n'est pas installé, pas de rapport HTML", file=sys.stderr)
        return False
    console = Console(record=True, file=io.StringIO(), width=120)
    afficher_classement(classement, top, console)
    console.save_html(fichier_html)
    return True


if __name__ == "__main__":
    doctest.testmod()
