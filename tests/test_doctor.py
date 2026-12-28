import os, tempfile, unittest
from pathlib import Path
from unittest import mock
from qh import doctor


class TunnelWarningTests(unittest.TestCase):
    def test_quick_tunnel_hosts_flagged(self):
        for url in ("https://abc-def-ghi.trycloudflare.com/v1", "https://X.TryCloudflare.com./v1", "https://a.b.trycloudflare.com:443/v1"):
            self.assertTrue(doctor.quick_tunnel_warning(url), url)

    def test_other_hosts_not_flagged(self):
        for url in ("https://llm.example/v1", "http://127.0.0.1:8081/v1", "https://nottrycloudflare.com/v1",
                    "https://trycloudflare.com.evil.example/v1", "https://x.example/trycloudflare.com/v1"):
            self.assertIsNone(doctor.quick_tunnel_warning(url), url)

    def test_doctor_reports_warning_without_network_call_of_its_own(self):
        d = Path(tempfile.mkdtemp())
        env = {"HOME": str(d), "LLM_BASE_URL": "https://abc.trycloudflare.com/v1", "LLM_API_KEY": "k-doctor-1234567890"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(doctor, "_get", return_value=(0, "URLError")) as g:
            rows = doctor.doctor(d)
        row = [r for r in rows if r[0] == "endpoint host is stable"]
        self.assertEqual(len(row), 1)
        self.assertFalse(row[0][1])
        self.assertNotIn("k-doctor-1234567890", repr(rows))
        self.assertEqual(g.call_count, 2)  # only the pre-existing endpoint and SearXNG probes

    def test_doctor_no_warning_for_stable_host(self):
        d = Path(tempfile.mkdtemp())
        env = {"HOME": str(d), "QH_LLM_BASE_URL": "https://llm.example/v1", "QH_LLM_API_KEY": "k-doctor-1234567890"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(doctor, "_get", return_value=(0, "URLError")):
            rows = doctor.doctor(d)
        self.assertFalse([r for r in rows if r[0] == "endpoint host is stable"])
