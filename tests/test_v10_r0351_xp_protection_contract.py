"""R03-51 xp (MASTER s06 "user-facing protection contract"; XP-CONTRACT-01): the protection page (runtime section, EN and FR) says
  * that the profile and the outbound lock belong to THIS server process for as long as it runs, not to the computer, and what decides the
    NEXT start (--profile private, --egress-lock, YUCLAW_PROFILE=private; otherwise the default profile);
  * how to check (the observed "This server" line; reload after a start) and that a refused private start never falls back by itself;
  * how to leave the private profile (stop, start again without it: an explicit choice, outbound then not blocked);
  * that a hosted provider, if ever configured, is outside this computer and never described as local;
  * the scope: this server and the readers it starts, never the whole computer.
French typography: a no-break space before : ; ? ! and inside guillemets, typographic apostrophes.
Fails on ae3b93ab: none of these sentences exists. Expected sentences written by hand."""
import re
import unittest

from v9.delta import protection_view as PV

EN = ["They belong to this server process for as long as it runs; they are not a setting of your computer and are not switched on or off from this page.",
      "The next start uses what it is started with: --profile private, --egress-lock, or YUCLAW_PROFILE=private in its environment; without them it is the default profile.",
      "A private start either ends with the lock applied and checked, or is refused with a message and nothing left running; it never falls back to an ordinary start by itself.",
      "To leave the private profile: stop the server (Ctrl+C in its window), then start it again without --profile private and without YUCLAW_PROFILE=private.",
      "Hosted AI provider: none is configured. A hosted provider is a service outside this computer; this page never describes one as local.",
      "This protection covers this server and the readers it starts, not the whole computer."]
FR = ["Ils appartiennent à ce processus serveur tant qu’il fonctionne ; ce ne sont pas des réglages de votre ordinateur et cette page ne les active ni ne les désactive.",
      "Le prochain démarrage utilise ce avec quoi il est lancé : --profile private, --egress-lock, ou YUCLAW_PROFILE=private dans son environnement ; sans eux, c’est le profil par défaut.",
      "Un démarrage privé se termine soit avec le verrou appliqué et vérifié, soit par un refus avec un message et rien qui reste en marche ; il ne se rabat jamais de lui-même sur un démarrage ordinaire.",
      "Pour quitter le profil privé : arrêtez le serveur (Ctrl+C dans sa fenêtre), puis relancez-le sans --profile private et sans YUCLAW_PROFILE=private.",
      "Fournisseur d’IA hébergé : aucun n’est configuré. Un fournisseur hébergé est un service hors de cet ordinateur ; cette page ne le présente jamais comme local.",
      "Cette protection couvre ce serveur et les lecteurs qu’il lance, pas l’ordinateur entier."]


class RuntimeContract(unittest.TestCase):
    def test_sentences_in_both_languages(self):
        import html
        for lang, want in (("en", EN), ("fr", FR)):
            h = html.unescape(PV.runtime_html(lang))
            for s in want:
                with self.subTest(lang=lang, s=s[:40]):
                    self.assertIn(s, h)
            self.assertIn('data-contract="SESSION_SCOPE"', h)

    def test_french_typography_of_the_new_lines(self):
        for s in FR:
            with self.subTest(s=s[:40]):
                self.assertNotIn("'", s); self.assertFalse(re.search(r"\S[:;?!](\s|$)", s.replace("http://", "")))
                for m in re.finditer(r"[;:?!]", s):
                    if s[m.start() - 1] != " " and not s[m.start() - 1].isalnum():
                        self.fail(s)

    def test_no_internal_path_or_local_provider_claim(self):
        for lang in ("en", "fr"):
            h = PV.runtime_html(lang)
            self.assertNotRegex(h, r"/home/|/tmp/|\.py\b|Traceback")
            self.assertNotRegex(h.lower(), r"provider is local|fournisseur.{0,20}est local|whole[- ]machine protection|protects (your|the) (whole|entire) computer")


if __name__ == "__main__":
    unittest.main()
