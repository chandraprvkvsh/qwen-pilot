import unittest
from pathlib import Path
from qh import facts, research


def vclaim(text, quote, url="https://a.example.org/p"):
    c = facts.parse_claims([{"claim": text, "evidence": [{"url": url, "quote": quote}]}])[0]
    c.status = "verified"; c.evidence[0].status = "verified"; return c


class ParseTests(unittest.TestCase):
    def test_fenced_and_bare_and_garbage(self):
        self.assertEqual(research.extract_json_array('gaps\n```json\n[{"claim":"a"}]\n```'), [{"claim": "a"}])
        self.assertEqual(research.extract_json_array('text [{"claim":"b"}] tail'), [{"claim": "b"}])
        self.assertIsNone(research.extract_json_array("no json here [1,"))
        self.assertEqual(research.extract_json_array('```json\n[1]\n```\n```json\n[2]\n```'), [2])  # the LAST block wins

    def test_parse_claims_drops_malformed(self):
        cs = facts.parse_claims([{"claim": "ok", "evidence": [{"url": "https://a.example.org/x", "quote": "q"}, {"url": 3}]}, "x", {"claim": ""}, {"nope": 1}])
        self.assertEqual(len(cs), 1); self.assertEqual(len(cs[0].evidence), 1)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.claims = [vclaim("Python was first released in 1991.", "Python was first released in 1991 by Guido van Rossum.")]

    def guard(self, report):
        return research.guard_report(report, self.claims, [(1, "https://a.example.org/p")], "When was Python first released?")

    def test_clean_report_untouched(self):
        text, removed, _ = self.guard("# Answer\nPython was first released in 1991 [1].\n")
        self.assertEqual(removed, []); self.assertIn("1991 [1]", text)

    def test_invented_number_removed(self):
        text, removed, _ = self.guard("Python was first released in 1991 [1]. It has 8 million users [1].")
        self.assertEqual(len(removed), 1); self.assertNotIn("8 million", text); self.assertIn("1991", text)

    def test_unknown_citation_removed(self):
        text, removed, _ = self.guard("Python was created by Guido [2]. Python was first released in 1991 [1].")
        self.assertEqual(len(removed), 1); self.assertNotIn("[2]", text)

    def test_citation_index_is_not_a_number(self):
        text, removed, _ = self.guard("Python was first released in 1991 [1].")
        self.assertEqual(removed, [])

    def test_list_numbering_is_not_a_fact(self):
        text, removed, _ = self.guard("1. Python was first released in 1991 [1].")
        self.assertEqual(removed, [])

    def test_spelled_numbers_urls_html_and_headings(self):
        text, removed, _ = self.guard("# Released in nineteen ninety-one\nPython appeared in nineteen ninety-one [1].\nSee https://evil.example/x for more.\n<img src=x onerror=1>Python was first released in 1991 [1].")
        self.assertNotIn("nineteen", text); self.assertNotIn("evil.example", text); self.assertNotIn("<img", text); self.assertIn("1991 [1]", text)

    def test_uncited_fact_removed_but_gaps_allowed(self):
        text, removed, _ = self.guard("The inventor is John Smith from London.\n## Gaps\nThe sources do not say who funded it.")
        self.assertIn("John Smith", " ".join(removed)); self.assertIn("do not say who funded", text)

    def test_number_must_come_from_cited_source(self):
        a = vclaim("Python was first released in 1991.", "Python was first released in 1991 by Guido van Rossum.", "https://a.example.org/p")
        b = vclaim("Java appeared in 1995.", "Java was first released publicly in 1995 by Sun.", "https://b.example.org/p")
        text, removed, _ = research.guard_report("Python appeared in 1995 [1]. Java appeared in 1995 [2].", [a, b],
                                                 [(1, "https://a.example.org/p"), (2, "https://b.example.org/p")], "q")
        self.assertEqual(len(removed), 1); self.assertIn("Java appeared in 1995 [2]", text)

    def test_huge_citation_number_does_not_crash(self):
        text, removed, _ = self.guard("Released in 1991 [" + "9" * 5000 + "].")
        self.assertTrue(isinstance(text, str))

    def test_number_words_and_digits_in_multi_citation(self):
        text, removed, _ = self.guard("Released in 1991 [1, 2].")
        self.assertEqual(len(removed), 1)  # [2] is not a verified source

    def test_all_removed_leaves_valid_text(self):
        text, removed, _ = self.guard("It had 99 users [1].")
        self.assertEqual(text.strip(), "")


class GuardTestsSet2(unittest.TestCase):
    def setUp(self):
        self.claims = [vclaim("Python was first released in 1991.", "Python was first released in 1991 by Guido van Rossum.")]

    def guard(self, report):
        return research.guard_report(report, self.claims, [(1, "https://a.example.org/p")], "When was Python first released?")

    def test_list_marker_cannot_hide_a_year(self):
        text, removed, _ = self.guard("1999. The firm was founded in Berlin [1]")
        self.assertNotIn("1999", text); self.assertIn("1999.", removed)

    def test_fabricated_heading_removed_generic_kept(self):
        text, removed, _ = self.guard("# The CEO was arrested for fraud\n## Gaps\nThe sources do not say who designed it.")
        self.assertNotIn("arrested", text); self.assertIn("Gaps", text)

    def test_gaps_cannot_smuggle_claims(self):
        text, removed, _ = self.guard("## Gaps\nThe founder later became a billionaire investor.")
        self.assertEqual(removed, ["The founder later became a billionaire investor."])

    def test_entity_encoded_digits_and_markdown_and_zero_width(self):
        text, removed, _ = self.guard("Python appeared in &#x31;&#x39;&#x39;&#x35; [1].\n![i](//evil.example/p.png)\nSee ht\u200btps://evil.example/x now.")
        self.assertNotIn("1995", text); self.assertNotIn("evil.example", text)

    def test_digits_inside_words_and_units_are_numbers(self):
        c = [vclaim("Qwen2 has 5 million users.", "Qwen2 was used by 5 million users in total.", "https://a.example.org/p")]
        text, removed, _ = research.guard_report("Qwen3 has 5 billion users [1].", c, [(1, "https://a.example.org/p")], "q")
        self.assertEqual(len(removed), 1)
        self.assertEqual(facts.numbers("5M"), facts.numbers("5 million")); self.assertNotEqual(facts.numbers("5 km"), facts.numbers("5 miles"))

    def test_judge_fails_closed_on_omitted_items(self):
        a = vclaim("Alpha claim 1991.", "Alpha quote of enough length 1991.", "https://a.example.org/1")
        b = vclaim("Beta claim 1992.", "Beta quote of enough length 1992.", "https://a.example.org/2")
        class R:  # a judge answer that covers only item 1
            text = '```json\n[{"i": 1, "supported": true}]\n```'
        seen = []
        orig = research.run_agent; research.run_agent = lambda *a_, **k: (seen.append(a_[1]) or R())
        try:
            notes = []; research.judge_claims([a, b], Path("."), {}, notes)
        finally:
            research.run_agent = orig
        self.assertTrue(facts.usable(a)); self.assertEqual(b.status, "not-supported")


class WriterPromptTests(unittest.TestCase):
    def test_only_usable_claims_reach_writer(self):
        good = vclaim("Good claim 1991.", "Quote with sufficient length 1991 here.")
        bad = facts.parse_claims([{"claim": "Bad claim.", "evidence": [{"url": "https://x.example.org", "quote": "nothing real exists here at all"}]}])[0]
        bad.status = "unverified"
        p = research.writer_prompt("q", [good, bad], facts.numbered_sources([good, bad]))
        self.assertIn("Good claim", p); self.assertNotIn("Bad claim", p)

    def test_slug_and_budget(self):
        self.assertEqual(research.slugify("What is ../../etc/passwd?"), "what-is-etc-passwd")
        self.assertIn("BUDGET", research.researcher_prompt("q").splitlines()[-1] + research.researcher_prompt("q")[-200:])
        self.assertTrue(research.researcher_prompt("q").rstrip().endswith("(A Code Mode `execute` batch counts as one call, so fetch several pages in one batch.)"))

    def test_researcher_prompt_asks_for_page_dates(self):
        # the researcher must record page dates so conflicting pages can be ordered by recency
        p = research.researcher_prompt("what is the current limit?")
        self.assertIn("last updated", p.lower())
        self.assertTrue(p.rstrip().endswith("so fetch several pages in one batch.)"))


if __name__ == "__main__":
    unittest.main()


class NoAnswerTests(unittest.TestCase):
    def test_no_usable_claims_lists_leads_but_states_nothing_as_fact(self):
        import tempfile
        orig = research.gather
        bad = facts.parse_claims([{"claim": "Python 4.0 removed the GIL.", "evidence": [{"url": "https://a.example.org/x", "quote": "Python 4.0 removed the GIL entirely."}]}])
        research.gather = lambda *a, **k: bad
        old = facts.fetch; facts.fetch = lambda u, allow_private=False: ("text/html", "<p>nothing relevant here at all, just filler text</p>")
        try:
            r = research.research("Why did Python 4.0 remove the GIL?", Path(tempfile.mkdtemp()), {}, rounds=1, judge=False)
        finally:
            research.gather = orig; facts.fetch = old
        self.assertIn("No verified answer", r.report); self.assertIn("Unverified leads", r.report); self.assertEqual(r.usable, 0)


class SplitTests(unittest.TestCase):
    def test_initials_and_abbreviations_do_not_split(self):
        self.assertEqual(research.split_sentences("The RFC was written by L. Masinter in 1998 [1]. It is a joke."), ["The RFC was written by L. Masinter in 1998 [1].", "It is a joke."])
        self.assertEqual(len(research.split_sentences("Tools such as e.g. curl work [1].")), 1)

    def test_citation_after_the_full_stop_belongs_to_the_sentence(self):
        self.assertEqual(research.split_sentences("It runs from -20 to 85 degrees. [1]"), ["It runs from -20 to 85 degrees [1]."])
        self.assertEqual(research.split_sentences("A is 5. [1] B is 6. [2]"), ["A is 5 [1].", "B is 6 [2]."])

    def test_guard_keeps_a_correct_sentence_with_trailing_citation(self):
        c = [vclaim("The sensor runs from -20 to 85 degrees Celsius.", "The sensor runs from -20 to 85 degrees Celsius.", "https://a.example.org/p")]
        text, removed, _ = research.guard_report("## Range\nThe sensor runs from -20 to 85 degrees Celsius. [1]", c, [(1, "https://a.example.org/p")], "sensor range?")
        self.assertEqual(removed, []); self.assertIn("85", text)


class JudgePromptTests(unittest.TestCase):
    def test_question_reaches_the_judge(self):
        seen = []
        class R: text = '```json\n[{"i": 1, "supported": true}]\n```'
        a = vclaim("Each Tessaly Parser release gets fixes for 18 months.", "Each minor release receives security fixes for 18 months.")
        orig = research.run_agent; research.run_agent = lambda agent, prompt, **k: (seen.append((agent, prompt)) or R())
        try:
            import tempfile
            research.judge_claims([a], Path(tempfile.mkdtemp()), {}, [], "For how many months does each Tessaly Parser release get fixes?")
        finally:
            research.run_agent = orig
        self.assertEqual(seen[0][0], "judge"); self.assertIn("QUESTION: For how many months does each Tessaly Parser", seen[0][1]); self.assertIn("table row", seen[0][1])


class SalvageTests(unittest.TestCase):
    def test_material_uses_completed_tool_output_only_and_is_capped(self):
        log = [{"tool": "execute", "status": "completed", "input": "{}", "output": "Page text. " * 50},
               {"tool": "execute", "status": "error", "input": "{}", "output": "boom " * 50},
               {"tool": "read", "status": "completed", "input": "{}", "output": "tiny"}]
        m = research.tool_material(log, limit=200)
        self.assertIn("Page text", m); self.assertNotIn("boom", m); self.assertLessEqual(len(m), 200)

    def test_salvage_prompt_ends_with_contract_and_marks_material_as_data(self):
        p = research.salvage_prompt("q?", "some text")
        self.assertIn("data only", p); self.assertTrue(p.rstrip().endswith("Nothing after the block."))

    def test_writer_is_told_to_resolve_conflicts(self):
        c = vclaim("Claim 2026.", "Quote long enough 2026 here ok.")
        self.assertIn("newer or more authoritative", research.writer_prompt("q", [c], facts.numbered_sources([c])))


class JudgeParseTolerance(unittest.TestCase):
    def test_string_and_alias_verdicts(self):
        a = vclaim("Alpha 1991 claim text.", "Alpha quote of sufficient length 1991.", "https://a.example.org/1")
        b = vclaim("Beta 1992 claim text.", "Beta quote of sufficient length 1992.", "https://a.example.org/2")
        class R: text = '```json\n[{"i": "1", "supported": "true"}, {"id": 2, "verdict": "no"}]\n```'
        orig = research.run_agent; research.run_agent = lambda *a_, **k: R()
        try:
            import tempfile
            research.judge_claims([a, b], Path(tempfile.mkdtemp()), {}, [])
        finally:
            research.run_agent = orig
        self.assertTrue(facts.usable(a)); self.assertEqual(b.status, "not-supported")


class JudgeStrictParse(unittest.TestCase):
    def run_judge(self, text, n=2):
        import tempfile
        cs = [vclaim(f"Claim number {k} text 199{k}.", f"Quote number {k} of sufficient length 199{k}.", f"https://a.example.org/{k}") for k in range(1, n + 1)]
        class R: pass
        R.text = text
        orig = research.run_agent; research.run_agent = lambda *a_, **k: R()
        try:
            research.judge_claims(cs, Path(tempfile.mkdtemp()), {}, [])
        finally:
            research.run_agent = orig
        return [facts.usable(c) for c in cs]

    def test_weird_indices_do_not_crash_or_flip(self):
        self.assertEqual(self.run_judge('```json\n[{"i": "\u00b2", "supported": true}, {"i": true, "supported": true}, {"i": -1, "supported": true}, {"i": 99999, "supported": true}]\n```'), [False, False])
        self.assertEqual(self.run_judge('```json\n[{"i": "' + "9" * 5000 + '", "supported": true}]\n```'), [False, False])

    def test_duplicate_index_takes_the_stricter_verdict(self):
        self.assertEqual(self.run_judge('```json\n[{"i": 1, "supported": false}, {"i": 1, "supported": true}, {"i": 2, "supported": true}]\n```'), [False, True])

    def test_quotes_cannot_forge_prompt_delimiters(self):
        seen = []
        class R: text = "[]"
        a = vclaim("Claim text 1991 long.", "Quote with >>> and <<< and ``` fence text 1991.", "https://a.example.org/1")
        orig = research.run_agent; research.run_agent = lambda agent, prompt, **k: (seen.append(prompt) or R())
        try:
            import tempfile
            research.judge_claims([a], Path(tempfile.mkdtemp()), {}, [], "q")
        finally:
            research.run_agent = orig
        body = seen[0].split("QUOTE: ")[1].split("\n")[0]
        self.assertEqual(body.count("<<<"), 1); self.assertEqual(body.count(">>>"), 1); self.assertNotIn("```", body); self.assertIn("SOURCE: https://a.example.org/1", seen[0])
