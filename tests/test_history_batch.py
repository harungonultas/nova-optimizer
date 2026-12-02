from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from nova import store


class BatchHistoryTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for name, file in (("CONFIG_PATH", "config.json"), ("HISTORY_PATH", "history.json")):
            self.enterContext(patch.object(store, name, str(Path(temp.name, file))))
        self.cfg = store.Config()
        self.enterContext(patch.object(store, "config", self.cfg))
        self.log = store.History()

    def change(self, previous, new):
        self.cfg.set("accent", new)
        return self.log.add(new, undo={"kind": "config", "values": {"accent": previous}, "expected": {"accent": new}})

    def test_later_unselected_edit_protected(self):
        a = self.change("Amber", "Mavi")
        b = self.change("Mavi", "Mercan")
        result = self.log.undo_selected(store.SESSION_ID, {a["id"]})
        self.assertFalse(result[0][1])
        self.assertEqual(self.cfg.get("accent"), "Mercan")
        result = self.log.undo_selected(store.SESSION_ID, {a["id"], b["id"]})
        self.assertEqual([(name, ok) for name, ok, _ in result], [("Mercan", True), ("Mavi", True)])
        self.assertEqual(store.Config().get("accent"), "Amber")
        self.assertTrue(all(e["undone"] for e in store.History().items))

    def test_sessions_and_legacy_entries(self):
        a = self.change("Amber", "Mavi")
        self.assertEqual(self.log.undo_selected("other", {a["id"]}), [])
        a.pop("session")
        self.assertEqual(self.log.undo_selected(store.SESSION_ID, {a["id"]}), [])
        self.assertTrue(self.log.undo(a)[0])

    def test_external_change_preserved(self):
        a = self.change("Amber", "Mavi")
        self.cfg.set("accent", "Mercan")
        self.assertFalse(self.log.undo_selected(store.SESSION_ID, {a["id"]})[0][1])
        self.assertFalse(a["undone"])
