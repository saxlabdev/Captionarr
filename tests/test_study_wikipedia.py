"""Synthetic pages for the offline Wikipedia term extractor."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from tools import study_wikipedia as wiki


def page(title, text):
    return {"parse": {"title": title, "revid": 1, "text": text}}


class Names(unittest.TestCase):
    def test_only_labeled_characters_and_scoped_world_terms_are_candidates(self):
        html = """
        <p>A prelude with Captain Marsh in the introduction.</p>
        <div class="mw-heading"><h2>Characters</h2><span class="mw-editsection">edit</span></div>
        <dl>
          <dt>Mira Vale <span lang="ja">(見良 ヴェール)</span><sup>[1]</sup></dt>
          <dd><p>Voiced by <b>Rowan Bell</b> in English.</p></dd>
        </dl>
        <ul><li><b>Pell Arden</b> is a sailor, voiced by <b>Ren Hatch</b>.</li></ul>
        <h3>Voice cast</h3><p><b>Lyra Quinn</b> as a merchant.</p>
        <h2>Setting</h2>
        <p>They travel to <b>Lantern Quay</b> and work for the Cinder Guild.</p>
        <dl><dt>Harbor Lanterns Bureau</dt><dt>Code Reactor</dt></dl>
        <div class="hatnote">See also: Meadow Reach.</div>
        <figure><figcaption>Harbor Hall</figcaption></figure>
        <h2>Terminology</h2><dl><dt>Tidecall</dt><dd>Used by Corin Flint.</dd></dl>
        <h2>Production</h2><p>Directed by <b>Hollow Art</b>.</p>
        <h2>References</h2><p><b>Bay Herald</b></p>
        """
        found = wiki.collect([page("Lantern Harbor", html)])
        self.assertEqual(found["character"], ["Mira Vale", "Pell Arden"])
        self.assertEqual(found["place"], ["Lantern Quay"])
        self.assertEqual(found["group"], ["Cinder Guild", "Harbor Lanterns Bureau"])
        self.assertEqual(found["phrase"], ["Code Reactor", "Tidecall"])

    def test_dedicated_character_lists_can_put_names_in_headings(self):
        html = """
        <h2>Kingdom of Ash inhabitants</h2>
        <h3>Pell Arden</h3><p>Voiced by Rowan Bell.</p>
        <h3>Other characters</h3>
        <dl><dt>Isla Sedge</dt></dl>
        <h2>External links</h2><h3>Reed Publishing</h3>
        """
        found = wiki.collect([page("List of Lantern Harbor characters", html)])
        self.assertEqual(found["character"], ["Isla Sedge", "Pell Arden"])
        self.assertEqual(found["place"], ["Kingdom of Ash"])

    def test_multiple_pages_deduplicate_spelling_without_losing_the_kind(self):
        pages = [
            page("Lantern Harbor", "<h2>Places</h2><dl><dt>Lantern Quay</dt></dl>"),
            page("List of Lantern Harbor characters", "<h2>Characters</h2><dl><dt>Pell Arden</dt></dl>"
                 "<h2>Places</h2><dl><dt>Lantern Quay</dt></dl>"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for n, article in enumerate(pages):
                path = Path(folder) / f"{n}.json"
                path.write_text(json.dumps(article), encoding="utf-8")
                paths.append(str(path))
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(wiki.main(paths), 0)
        self.assertEqual(json.loads(output.getvalue())["place"], ["Lantern Quay"])

    def test_bad_api_response_has_a_generic_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "0.json"
            path.write_text('{"error":{"info":"private title"}}', encoding="utf-8")
            error = io.StringIO()
            with redirect_stderr(error):
                self.assertEqual(wiki.main([str(path)]), 2)
        self.assertEqual(error.getvalue(), "error: invalid_wikipedia_page\n")
