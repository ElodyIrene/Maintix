import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import enre_loader


def _write(data, tmp, name="e.json"):
    p = tmp / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


class TestEnreLoader(unittest.TestCase):
    def test_resolve_by_id_and_index(self):
        from .fixtures import make_enre_doc

        with tempfile.TemporaryDirectory() as d:
            p = _write(make_enre_doc(), Path(d))
            enre, _ = enre_loader.load_enre_json(p)
            self.assertEqual(len(enre.variables), 12)
            self.assertEqual(enre.resolve(2)["qualifiedName"], "com.example.Foo")
            self.assertEqual(enre.resolve("5")["qualifiedName"], "com.example.Bar")

    def test_missing_variables(self):
        with tempfile.TemporaryDirectory() as d:
            p = _write({"cells": []}, Path(d))
            _, diag = enre_loader.load_enre_json(p)
            self.assertTrue(any(e["code"] == "BAD_ENRE_VARIABLES" for e in diag.errors))

    def test_duplicate_id_warning(self):
        doc = {"variables": [{"id": 1, "qualifiedName": "a"}, {"id": 1, "qualifiedName": "b"}], "cells": []}
        with tempfile.TemporaryDirectory() as d:
            p = _write(doc, Path(d))
            _, diag = enre_loader.load_enre_json(p)
            self.assertTrue(any(w["code"] == "DUPLICATE_ENRE_ID" for w in diag.warnings))

    def test_missing_cell_endpoint(self):
        doc = {"variables": [{"id": 0, "qualifiedName": "a"}], "cells": [{"src": 0, "values": {}}]}
        with tempfile.TemporaryDirectory() as d:
            p = _write(doc, Path(d))
            _, diag = enre_loader.load_enre_json(p)
            self.assertTrue(any(w["code"] == "MISSING_CELL_ENDPOINT" for w in diag.warnings))


if __name__ == "__main__":
    unittest.main()
