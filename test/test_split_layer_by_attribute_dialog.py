# -*- coding: utf-8 -*-
"""Kiểm thử tích hợp bằng Python đi kèm QGIS."""

import os
import tempfile
import unittest
from unittest.mock import patch

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QCoreApplication, QEvent
from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QMessageBox
from qgis.core import NULL, QgsApplication, QgsFeature, QgsProject, QgsVariantUtils, QgsVectorLayer

from ..split_layer_by_attribute import SplitLayerByAttribute
from ..split_layer_by_attribute_dialog import SplitLayerByAttributeDialog
QGIS_APP = QgsApplication([], True)
QGIS_APP.initQgis()


class SplitLayerByAttributeDialogTest(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.initial_ids = set(self.project.mapLayers())
        self.temp = tempfile.TemporaryDirectory()
        self.dialog = SplitLayerByAttributeDialog()
        self.plugin = SplitLayerByAttribute(None)
        self.dialog.mQgsFileWidget.setFilePath(self.temp.name)

    def tearDown(self):
        self.dialog.close()
        sip.delete(self.dialog)
        for layer_id in set(self.project.mapLayers()) - self.initial_ids:
            layer = self.project.mapLayer(layer_id)
            if layer.providerType() == "ogr":
                layer.dataProvider().invalidateConnections(layer.source())
            self.project.removeMapLayer(layer_id)
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.temp.cleanup()

    def make_layer(self, values):
        layer = QgsVectorLayer("Point?crs=EPSG:4326&field=nhom:string", "Lớp gốc", "memory")
        self.assertTrue(layer.isValid())
        features = []
        for value in values:
            feature = QgsFeature(layer.fields())
            feature.setAttributes([value])
            features.append(feature)
        self.assertTrue(layer.dataProvider().addFeatures(features)[0])
        layer.updateExtents()
        self.project.addMapLayer(layer)
        self.dialog.mMapLayerComboBox.setLayer(layer)
        self.dialog.mFieldComboBox.setField("nhom")
        return layer

    def test_cancel(self):
        self.dialog.button_box.button(QDialogButtonBox.Cancel).click()
        self.assertEqual(self.dialog.result(), QDialog.Rejected)

    @patch.object(QMessageBox, "warning")
    def test_invalid_input_is_reported(self, warning):
        self.plugin._split(self.dialog)
        warning.assert_called_once()

    @patch.object(QMessageBox, "warning")
    @patch.object(QMessageBox, "information")
    def test_export_null_unicode_collisions_and_group(self, information, warning):
        layer = self.make_layer([NULL, "NULL", "", "A/B", "A?B", "O'Brien", "Việt Nam", "Việt Nam"])
        layer.selectAll()
        self.plugin._split(self.dialog)
        warning.assert_not_called()
        information.assert_called_once()
        self.assertEqual(layer.selectedFeatureCount(), 0)
        files = [name for name in os.listdir(self.temp.name) if name.endswith(".gpkg")]
        self.assertEqual(len(files), 7)
        self.assertEqual(len({name.casefold() for name in files}), 7)
        group = self.project.layerTreeRoot().findGroup("Lớp gốc (Tách theo nhom)")
        self.assertIsNotNone(group)
        children = group.findLayers()
        self.assertEqual(len(children), 7)
        seen = {}
        for node in children:
            output = node.layer()
            self.assertEqual(output.crs().authid(), "EPSG:4326")
            self.assertGreaterEqual(output.fields().indexFromName("nhom"), 0)
            for feature in output.getFeatures():
                value = feature["nhom"]
                key = None if QgsVariantUtils.isNull(value) else value
                seen[key] = seen.get(key, 0) + 1
        self.assertEqual(seen, {None: 1, "NULL": 1, "": 1, "A/B": 1, "A?B": 1,
                                "O'Brien": 1, "Việt Nam": 2})

    def test_preview_follows_layer_switch_and_removal(self):
        first = self.make_layer(["a", "b"])
        second = self.make_layer(["x"])
        self.assertIn("Giá trị duy nhất: 1", self.dialog.lblPreview.text())
        self.dialog.mMapLayerComboBox.setLayer(first)
        self.assertIn("Giá trị duy nhất: 2", self.dialog.lblPreview.text())
        self.project.removeMapLayer(second.id())
        self.project.removeMapLayer(first.id())
        self.assertIn("Chọn một lớp vector", self.dialog.lblPreview.text())

    @patch.object(QMessageBox, "warning")
    @patch.object(QMessageBox, "information")
    def test_numeric_values_are_split_without_string_conversion(self, information, warning):
        layer = QgsVectorLayer("Point?crs=EPSG:4326&field=code:integer", "numbers", "memory")
        features = []
        for value in [-2, 0, 0, 42]:
            feature = QgsFeature(layer.fields())
            feature.setAttributes([value])
            features.append(feature)
        self.assertTrue(layer.dataProvider().addFeatures(features)[0])
        self.project.addMapLayer(layer)
        self.dialog.mMapLayerComboBox.setLayer(layer)
        self.dialog.mFieldComboBox.setField("code")
        self.dialog.chkLoadResult.setChecked(False)
        self.plugin._split(self.dialog)
        warning.assert_not_called()
        counts = {}
        for name in os.listdir(self.temp.name):
            if name.endswith(".gpkg"):
                output = QgsVectorLayer(os.path.join(self.temp.name, name), name, "ogr")
                self.assertTrue(output.isValid())
                for feature in output.getFeatures():
                    value = feature["code"]
                    counts[value] = counts.get(value, 0) + 1
                sip.delete(output)
        self.assertEqual(counts, {-2: 1, 0: 2, 42: 1})

    @patch.object(QMessageBox, "warning")
    @patch.object(QMessageBox, "information")
    def test_shapefile_and_existing_files_are_not_overwritten(self, information, warning):
        self.make_layer(["x"])
        existing = os.path.join(self.temp.name, "Lớp_gốc_nhom_x.shp")
        with open(existing, "wb") as file:
            file.write(b"existing")
        self.dialog.cmbFormat.setCurrentIndex(1)
        self.dialog.chkLoadResult.setChecked(False)
        self.plugin._split(self.dialog)
        warning.assert_not_called()
        with open(existing, "rb") as file:
            self.assertEqual(file.read(), b"existing")
        output = QgsVectorLayer(os.path.join(self.temp.name, "Lớp_gốc_nhom_x_2.shp"), "test", "ogr")
        self.assertTrue(output.isValid())
        self.assertEqual(output.featureCount(), 1)

    @patch.object(QMessageBox, "question", return_value=QMessageBox.No)
    def test_more_than_30_requires_confirmation(self, question):
        self.make_layer([str(i) for i in range(31)])
        self.plugin._split(self.dialog)
        question.assert_called_once()
        self.assertEqual(os.listdir(self.temp.name), [])

    @patch.object(QMessageBox, "question")
    @patch.object(QMessageBox, "information")
    def test_30_values_do_not_require_confirmation(self, information, question):
        self.make_layer([str(i) for i in range(30)])
        self.dialog.chkLoadResult.setChecked(False)
        self.plugin._split(self.dialog)
        question.assert_not_called()
        information.assert_called_once()
        self.assertEqual(len([f for f in os.listdir(self.temp.name) if f.endswith(".gpkg")]), 30)

    @patch.object(QMessageBox, "warning")
    @patch.object(QMessageBox, "information")
    def test_uncommitted_edit_updates_preview_and_export(self, information, warning):
        layer = self.make_layer(["trước"])
        self.assertTrue(layer.startEditing())
        feature_id = next(layer.getFeatures()).id()
        self.assertTrue(layer.changeAttributeValue(feature_id, 0, "sau"))
        self.assertIn("Giá trị duy nhất: 1", self.dialog.lblPreview.text())
        self.dialog.chkLoadResult.setChecked(False)
        self.plugin._split(self.dialog)
        warning.assert_not_called()
        self.assertEqual(len([f for f in os.listdir(self.temp.name) if f.endswith(".gpkg")]), 1)


if __name__ == "__main__":
    unittest.main()
