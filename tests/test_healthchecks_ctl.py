"""healthchecks-ctl create: the ping URL goes into a file or a pipe, never onto a screen. Run with `just test`."""

import contextlib
import importlib.machinery
import importlib.util
import io
import pathlib
import unittest
from unittest import mock

PATH = pathlib.Path(__file__).resolve().parent.parent / "roles/healthchecks/files/healthchecks-ctl"
loader = importlib.machinery.SourceFileLoader("healthchecks_ctl", str(PATH))
ctl = importlib.util.module_from_spec(importlib.util.spec_from_loader("healthchecks_ctl", loader))
loader.exec_module(ctl)


class Screen(io.StringIO):
    def isatty(self):
        return True


class Create(unittest.TestCase):
    def create(self, *args, out=None, there=()):
        sent, out, err = [], out or io.StringIO(), io.StringIO()

        def call(_key, method, _url, body=None):
            if method == "GET":
                return {"checks": [{"name": n} for n in there]}
            sent.append(body)
            return {"name": args[0], "ping_url": "https://hc.invalid/secret", "grace": 3600, "timeout": 86400}

        code = 0
        with mock.patch.object(ctl, "call", call), mock.patch.object(ctl, "read_key", lambda: "k"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                ctl.main(["create", *args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue(), sent

    def test_the_url_is_all_that_reaches_the_pipe(self):
        code, out, err, sent = self.create("backup", "grace=3600", "timeout=86400")
        self.assertEqual((code, out), (0, "https://hc.invalid/secret\n"))
        self.assertNotIn("hc.invalid", err)
        self.assertEqual(sent, [{"name": "backup", "grace": 3600, "timeout": 86400}])

    def test_it_refuses_a_screen_a_taken_name_and_an_option_as_name(self):
        for args, more in ((("backup",), {"out": Screen()}), (("backup",), {"there": ("backup",)}), (("--help",), {})):
            code, out, _, sent = self.create(*args, **more)
            self.assertEqual((code, out, sent), (2, "", []), args)


if __name__ == "__main__":
    unittest.main()
