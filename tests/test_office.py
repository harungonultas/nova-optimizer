import itertools
import unittest
from unittest.mock import Mock, patch

from nova import office
from nova.pages.setup import install_packages


class OfficeTests(unittest.TestCase):
    def test_all_seven_choices_for_both_products(self):
        for length in (1, 2, 3):
            for keys in itertools.combinations(office.APPS, length):
                for product in office.PRODUCTS.values():
                    suite = office.configuration(keys, product).find("Add/Product")
                    excluded = {node.get("ID") for node in suite.findall("ExcludeApp")}
                    self.assertEqual(office.COMPONENTS - excluded, {office.APPS[key] for key in keys})
                    self.assertEqual(suite.get("ID"), product)

    def test_existing_apps_preserved_when_adding_excel(self):
        xml = office.configuration(["Office.Excel"], office.DEFAULT_PRODUCT, {"excel", "powerpoint"})
        self.assertEqual([app.get("ID") for app in xml.findall(".//ExcludeApp")], ["PowerPoint"])
        self.assertEqual(xml.find(".//Language").get("ID"), "MatchInstalled")

    def test_office_failure_stays_pending_and_other_packages_install(self):
        run = Mock(return_value=(0, ""))
        checkpoint = Mock()
        with patch.object(office, "install", return_value=(5, "error")) as installer:
            rows = install_packages([("Word", "Office.Word"), ("7-Zip", "7zip.7zip"), ("Excel", "Office.Excel")],
                                    run, Mock(), checkpoint=checkpoint)
        installer.assert_called_once_with(["Office.Word", "Office.Excel"], office.DEFAULT_PRODUCT, run)
        self.assertEqual(len(rows), 3)
        self.assertEqual([c.args[1] for c in checkpoint.call_args_list], [False, False, True])
        self.assertEqual(run.call_count, 1)
