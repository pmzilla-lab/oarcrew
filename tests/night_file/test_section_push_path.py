"""The push path section of the night file, read-only, on invented push records and push journal. Window: the seven days of the settings zone ending on the day of the end of the range.
The short tree of the journal is the first 12 characters of the tree of the record.

    python3 -I -B -m unittest discover -s tests/night_file -q
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_night_file import AvecDossier  # noqa: E402

HEX = "0123456789abcdef"


def arbre(n):
    """Un arbre fictif de 40 caracteres hexadecimaux, distinct pour chaque n, dont les 12 premiers caracteres sont distincts."""
    return (f"{n:012x}" + HEX * 4)[:40]


class AvecChemin(AvecDossier):
    def releve(self, n, debut, duree, verdict="vert", **ecart):
        """Un releve ci/before-push/<tree>.json as the pass before a push writes it (format 1, debut UTC)."""
        a = arbre(n)
        corps = {"format": 1, "arbre": a, "debut": debut, "duree_s": duree, "verdict": verdict}
        corps.update(ecart)
        self.ecrire(self.donnees / "ci" / "before-push" / (a + ".json"), json.dumps(corps))
        return a

    def jour(self, durees, jour="2026-11-25"):
        """Un releve par duree, a midi UTC du jour donne ; rend les arbres."""
        return [self.releve(n + 1, f"{jour}T12:00:00Z", d) for n, d in enumerate(durees)]

    def journal(self, lignes):
        self.ecrire(self.donnees / "ci" / "push.jsonl", "".join("\t".join(map(str, l)) + "\n" for l in lignes))

    def ligne_poussee(self, a, enveloppe, cause="poussee", releve=200):
        return ("2026-11-25T14:00:00", "ff", "a" * 40, "b" * 40, a[:12], cause, releve, enveloppe)

    def summer_records(self):
        return self.jour([0, 200, 700], jour="2026-07-25")

    def summer_section(self):
        """In summer the settings zone is four hours behind UTC. The machine is set four hours further behind, so that neither UTC nor the machine gives the day of the project."""
        return self.section(plage=("2026-07-26 22:00", "2026-07-27 07:00"), extra={"TZ": "Etc/GMT+8"})

    def section(self, langue="fr", plage=("2026-11-26 22:00", "2026-11-27 07:00"), extra=None):
        args = ("--language", langue) if langue != "fr" else ()
        r = self.dossier_de_nuit(*args, "--from", plage[0], "--until", plage[1], extra=extra)
        marque = "chemin de poussée" if langue == "fr" else "push path"
        bas = r.sortie.lower()
        debut = bas.find("## " + marque)
        self.assertGreaterEqual(debut, 0, "la section « " + marque + " » est absente :\n" + r.sortie)
        suite = r.sortie[debut:]
        fin = suite.find("\n#", 1)
        return r, (suite if fin < 0 else suite[:fin])


class Chiffres(AvecChemin):

    def test_scenario_chiffres_sur_sept_jours(self):
        self.jour([0, 200, 700])
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("## Chemin de poussée (7 jours)", s)
        self.assertIn("chemin de poussée : 3 relevés, médiane 200 s, maximum 700 s, 1 au-delà de 300 s (33 %) ; cible médiane ≤ 300 s : tenue", s)

    def test_scenario_nombre_pair_de_releves(self):
        self.jour([100, 200, 400, 600])
        _, s = self.section()
        self.assertIn("4 relevés, médiane 300 s, maximum 600 s, 2 au-delà de 300 s (50 %)", s)

    def test_mediane_arrondie_a_la_seconde_a_la_hausse_a_la_moitie(self):
        self.jour([200, 201])   # mediane 200,5 -> 201 (demi vers le haut)
        _, s = self.section()
        self.assertIn("médiane 201 s", s)

    def test_scenario_mediane_a_la_demi_seconde_100_et_201(self):
        self.jour([100, 201])   # mediane 150,5 -> 151 (demi vers le haut, jamais l'arrondi pair de Python)
        _, s = self.section()
        self.assertIn("2 relevés, médiane 151 s, maximum 201 s", s)

    def test_scenario_part_a_la_demi_pour_cent_7x0_et_400(self):
        self.jour([0] * 7 + [400])   # 1 sur 8 : 12,5 % -> 13 %
        _, s = self.section()
        self.assertIn("1 au-delà de 300 s (13 %)", s)

    def test_record_of_the_next_day_of_the_project_is_out_of_the_window(self):
        self.summer_records()
        self.releve(53, "2026-07-28T04:30:00Z", 2700)   # 00:30 a New York le 2026-07-28 : apres le dernier jour de la fenetre
        self.releve(54, "2026-07-28T12:00:00Z", 3700)
        _, s = self.summer_section()
        self.assertIn("3 relevés, médiane 200 s, maximum 700 s", s)

    def test_part_arrondie_au_pour_cent_a_la_hausse_a_la_moitie(self):
        self.jour([50] * 7 + [400])   # 1 sur 8 : 12,5 % -> 13 %
        _, s = self.section()
        self.assertIn("1 au-delà de 300 s (13 %)", s)

    def test_exactement_la_cible_n_est_pas_au_dela(self):
        self.jour([300, 301])
        _, s = self.section()
        self.assertIn("1 au-delà de 300 s (50 %)", s)

    def test_scenario_releve_hors_fenetre(self):
        self.jour([0, 200, 700])
        self.releve(50, "2026-11-20T12:00:00Z", 8700)   # sept jours de New York avant la fin : hors de la fenetre
        _, s = self.section()
        self.assertIn("3 relevés, médiane 200 s, maximum 700 s", s)

    def test_day_read_in_the_time_zone_of_the_project(self):
        self.summer_records()
        self.releve(51, "2026-07-21T04:30:00Z", 1700)   # 00:30 a New York le 2026-07-21 : premier jour de la fenetre
        self.releve(55, "2026-07-28T03:30:00Z", 100)   # 23:30 a New York le 2026-07-27, le 28 en UTC : dernier jour de la fenetre
        _, s = self.summer_section()
        self.assertIn("5 relevés", s)
        self.assertIn("maximum 1700 s", s)

    def test_eve_of_the_first_day_in_the_time_zone_of_the_project_is_out(self):
        self.summer_records()
        self.releve(52, "2026-07-21T03:30:00Z", 1700)   # 23:30 a New York le 2026-07-20 : hors de la fenetre
        _, s = self.summer_section()
        self.assertIn("3 relevés", s)
        self.assertIn("maximum 700 s", s)

    def test_anglais(self):
        self.jour([0, 200, 700])
        _, s = self.section("en")
        self.assertIn("## Push path (7 days)", s)
        self.assertIn("push path: 3 records, median 200 s, maximum 700 s, 1 over 300 s (33 %); median target ≤ 300 s: met", s)

    def test_pas_de_nom_de_branche_d_arbre_ni_de_chemin(self):
        a = self.jour([0, 200, 700])
        r, s = self.section()
        for interdit in (a[0], a[0][:12], "before-push", "push.jsonl", str(self.donnees)):
            self.assertNotIn(interdit, s)


class Cible(AvecChemin):

    def test_mediane_a_la_cible_tenue(self):
        self.jour([200, 400])   # mediane 300
        _, s = self.section()
        self.assertTrue(s.rstrip().splitlines()[-1].endswith("cible médiane ≤ 300 s : tenue") or "cible médiane ≤ 300 s : tenue" in s, s)
        self.assertNotIn("hors cible", s)

    def test_mediane_au_dessus_de_la_cible_hors_cible(self):
        self.jour([200, 402])   # mediane 301
        _, s = self.section()
        self.assertIn("médiane 301 s", s)
        self.assertIn("cible médiane ≤ 300 s : hors cible", s)
        self.assertNotIn(": tenue", s)

    def test_hors_cible_en_anglais(self):
        self.jour([200, 402])
        _, s = self.section("en")
        self.assertIn("median target ≤ 300 s: off target", s)


class Enveloppe(AvecChemin):

    def un_releve(self, duree=200):
        return self.jour([duree])[0]

    def test_scenario_poussee_journalisee(self):
        a = self.un_releve(200)
        self.journal([self.ligne_poussee(a, 20)])
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("1 relevés, médiane 220 s, maximum 220 s", s)
        self.assertNotIn("journal des poussées", s)

    def test_scenario_duree_du_journal_comptee_une_fois(self):
        a = self.un_releve(200)
        # septieme champ (duree du releve repetee) 180.0, huitieme (enveloppe) 20 : seul le huitieme s'ajoute au releve
        self.journal([self.ligne_poussee(a, 20, releve="180.0")])
        _, s = self.section()
        self.assertIn("1 relevés, médiane 220 s, maximum 220 s", s)

    def test_scenario_aucune_poussee_pour_l_arbre(self):
        a = self.un_releve(200)
        self.journal([self.ligne_poussee(a, 20, cause="releve-rouge")])
        _, s = self.section()
        self.assertIn("médiane 200 s, maximum 200 s", s)

    def test_journal_sans_ligne_pour_l_arbre(self):
        a = self.un_releve(200)
        self.journal([self.ligne_poussee(arbre(99), 20)])
        _, s = self.section()
        self.assertIn("médiane 200 s, maximum 200 s", s)

    def test_la_derniere_ligne_de_poussee_de_l_arbre_l_emporte(self):
        a = self.un_releve(200)
        self.journal([self.ligne_poussee(a, 20), self.ligne_poussee(a, 30)])
        _, s = self.section()
        self.assertIn("médiane 230 s", s)

    def test_un_refus_apres_la_poussee_ne_masque_pas_la_poussee(self):
        a = self.un_releve(200)
        self.journal([self.ligne_poussee(a, 20), self.ligne_poussee(a, 99, cause="releve-rouge")])
        _, s = self.section()
        self.assertIn("médiane 220 s", s)

    def test_scenario_journal_absent(self):
        self.un_releve(200)
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("journal des poussées : absent, durée de l'enveloppe non comptée", s)
        self.assertIn("médiane 200 s", s)

    def test_journal_absent_en_anglais(self):
        self.un_releve(200)
        _, s = self.section("en")
        self.assertIn("push journal: absent, envelope duration not counted", s)

    def test_scenario_journal_illisible_code_1(self):
        a = self.un_releve(200)
        self.ecrire(self.donnees / "ci" / "push.jsonl", "")
        (self.donnees / "ci" / "push.jsonl").write_bytes(b"\xff\xfe\x00\xff\n")   # decodage UTF-8 impossible
        r, s = self.section()
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("journal des poussées : illisible, durée de l'enveloppe non comptée", s)
        self.assertIn("médiane 200 s", s)

    def test_journal_illisible_en_anglais(self):
        self.un_releve(200)
        self.ecrire(self.donnees / "ci" / "push.jsonl", "")
        (self.donnees / "ci" / "push.jsonl").write_bytes(b"\xff\xfe\x00\xff\n")
        r, s = self.section("en")
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("push journal: unreadable, envelope duration not counted", s)

    def test_scenario_ligne_malformee_ignoree_les_autres_lues(self):
        a, b, c = self.jour([200, 200, 200])
        bonne = self.ligne_poussee(a, 20)
        courte = self.ligne_poussee(b, 20)[:7]                       # sept champs
        non_numerique = self.ligne_poussee(c, "vingt")               # duree de l'enveloppe non numerique
        self.journal([bonne, courte, non_numerique])
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("3 relevés, médiane 200 s, maximum 220 s", s)

    def test_enveloppe_negative_ignoree(self):
        a = self.un_releve(200)
        self.journal([self.ligne_poussee(a, -5)])
        _, s = self.section()
        self.assertIn("médiane 200 s, maximum 200 s", s)


class AbsentsEtIllisibles(AvecChemin):

    def test_scenario_aucun_dossier_de_releves(self):
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("aucune donnée", s)
        self.assertNotIn("médiane", s)

    def test_aucun_releve_dans_la_fenetre_aucune_donnee(self):
        self.releve(1, "2026-11-10T12:00:00Z", 300)
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("aucune donnée", s)

    def test_scenario_releve_illisible_compte_a_part_code_1(self):
        self.jour([0, 200])
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(7) + ".json"), "pas du json\n")
        r, s = self.section()
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("2 relevés, médiane 100 s, maximum 200 s", s)
        self.assertIn("relevés illisibles : 1", s)
        self.assertNotIn("pas du json", r.sortie)

    def test_releve_illisible_dont_le_jour_est_lisible_hors_fenetre_n_est_pas_compte(self):
        """seuls les illisibles de la fenetre ou de jour inconnu comptent ; hors fenetre, ni comptes ni code 1."""
        self.jour([0, 200])
        mauvais = {"format": 1, "arbre": arbre(7), "debut": "2026-11-10T12:00:00Z", "duree_s": -1, "verdict": "vert"}
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(7) + ".json"), json.dumps(mauvais))
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("2 relevés, médiane 100 s, maximum 200 s", s)
        self.assertNotIn("illisibles", s)

    def test_releve_illisible_a_date_impossible_est_compte_code_1(self):
        """debut de forme valide mais date impossible (30 fevrier) et duree illisible : jour inconnu, donc compte, code 1 (jamais 4)."""
        self.jour([0, 200])
        mauvais = {"format": 1, "arbre": arbre(7), "debut": "2026-02-30T12:00:00Z", "duree_s": -1, "verdict": "vert"}
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(7) + ".json"), json.dumps(mauvais))
        r, s = self.section()
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("2 relevés, médiane 100 s, maximum 200 s", s)
        self.assertIn("relevés illisibles : 1", s)

    def test_formes_illisibles_chacune_comptee(self):
        self.jour([0, 200])
        bon = {"format": 1, "debut": "2026-11-25T12:00:00Z", "duree_s": 100, "verdict": "vert"}
        formes = {
            1: dict(bon, arbre=arbre(1), format=2),                      # mauvais format
            2: dict(bon, arbre=arbre(99)),                               # arbre different du nom du fichier
            3: dict(bon, arbre=arbre(3), duree_s=-1),                    # duree negative
            4: dict(bon, arbre=arbre(4), duree_s=True),                  # booleen
            5: dict(bon, arbre=arbre(5), duree_s="12"),                  # texte
            6: dict(bon, arbre=arbre(6), debut="2026-11-25 12:00:00"),   # forme de la date
            7: {k: v for k, v in dict(bon, arbre=arbre(7)).items() if k != "debut"},
        }
        for n, corps in formes.items():
            if n == 1:
                continue   # arbre(1) est celui d'un releve lisible : ecrit sous un autre nom ci-dessous
            nom = arbre(10 + n)   # un fichier distinct par forme, jamais celui d'un releve lisible
            if n != 2 and corps.get("arbre") == arbre(n):
                corps = dict(corps, arbre=nom)   # l'arbre du contenu suit le nom du fichier
            self.ecrire(self.donnees / "ci" / "before-push" / (nom + ".json"), json.dumps(corps))
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(8) + ".json"), json.dumps(dict(bon, arbre=arbre(8), format=2)))
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(9) + ".json"), json.dumps([1, 2]))   # pas un objet
        r, s = self.section()
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("2 relevés, médiane 100 s, maximum 200 s", s)
        self.assertIn("relevés illisibles : 8", s)

    def test_releve_illisible_en_anglais(self):
        self.jour([0, 200])
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(7) + ".json"), "pas du json\n")
        r, s = self.section("en")
        self.assertEqual(r.code, 1, r.texte)
        self.assertIn("unreadable records: 1", s)

    def test_aucune_ligne_illisible_quand_tous_lisibles(self):
        self.jour([0, 200])
        r, s = self.section()
        self.assertNotIn("illisibles", s)

    def test_scenario_fichier_temporaire_ignore(self):
        self.jour([0, 200])
        self.ecrire(self.donnees / "ci" / "before-push" / (".tmp-" + arbre(7) + ".json"), "a moitie ecrit")
        self.ecrire(self.donnees / "ci" / "before-push" / ("." + arbre(8) + ".json.tmp"), "a moitie ecrit")
        r, s = self.section()
        self.assertEqual(r.code, 0, r.texte)
        self.assertIn("2 relevés", s)
        self.assertNotIn("illisibles", s)

    def test_scenario_releve_rouge_compte(self):
        self.releve(1, "2026-11-25T12:00:00Z", 0, verdict="vert")
        self.releve(2, "2026-11-25T12:00:00Z", 600, verdict="rouge")
        self.releve(3, "2026-11-25T12:00:00Z", 300, verdict="autre")
        r, s = self.section()
        self.assertIn("3 relevés, médiane 300 s, maximum 600 s, 1 au-delà de 300 s (33 %)", s)


class LectureSeule(AvecChemin):

    def etat(self):
        return sorted((str(p.relative_to(self.dossier)), p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else b"") for p in self.dossier.rglob("*") if ".git" not in p.parts)

    def test_scenario_dossier_de_donnees_inchange(self):
        a = self.jour([0, 200, 700])[0]
        self.journal([self.ligne_poussee(a, 20)])
        self.ecrire(self.donnees / "ci" / "before-push" / (arbre(7) + ".json"), "pas du json\n")
        for p in self.donnees.rglob("*"):
            os.utime(p, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))   # anciens : toute ecriture deplacerait l'heure
        avant = self.etat()
        r, _ = self.section()
        self.assertIn(r.code, (0, 1), r.texte)
        self.assertEqual(self.etat(), avant)