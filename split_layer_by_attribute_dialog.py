# -*- coding: utf-8 -*-
"""Giao diện và xem trước dữ liệu đầu vào."""

import os

from qgis.PyQt import uic
from qgis.PyQt.QtWidgets import QDialog
from qgis.core import QgsFeatureRequest, QgsMapLayerProxyModel
from qgis.gui import QgsFileWidget


FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), "split_layer_by_attribute_dialog_base.ui")
)


class SplitLayerByAttributeDialog(QDialog, FORM_CLASS):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self._preview_layer = None
        self.busy = False
        self.mMapLayerComboBox.setFilters(QgsMapLayerProxyModel.VectorLayer)
        self.mQgsFileWidget.setStorageMode(QgsFileWidget.GetDirectory)
        self.mQgsFileWidget.setDialogTitle("Chọn thư mục lưu kết quả")
        self.chkLoadResult.toggled.connect(self.chkGroupLayers.setEnabled)
        self.mMapLayerComboBox.layerChanged.connect(self._layer_changed)
        self.mFieldComboBox.fieldChanged.connect(self.update_preview)
        self.button_box.rejected.connect(self.reject)
        self._layer_changed(self.mMapLayerComboBox.currentLayer())

    def _layer_changed(self, layer):
        if self._preview_layer is not None:
            self._preview_layer.dataChanged.disconnect(self.update_preview)
            self._preview_layer.crsChanged.disconnect(self.update_preview)
            self._preview_layer.featureAdded.disconnect(self.update_preview)
            self._preview_layer.featureDeleted.disconnect(self.update_preview)
            self._preview_layer.attributeValueChanged.disconnect(self.update_preview)
            self._preview_layer.editingStopped.disconnect(self.update_preview)
        self._preview_layer = layer
        self.mFieldComboBox.setLayer(layer)
        if layer is not None:
            layer.dataChanged.connect(self.update_preview)
            layer.crsChanged.connect(self.update_preview)
            layer.featureAdded.connect(self.update_preview)
            layer.featureDeleted.connect(self.update_preview)
            layer.attributeValueChanged.connect(self.update_preview)
            layer.editingStopped.connect(self.update_preview)
        self.update_preview()

    def update_preview(self, *args):
        if self.busy:
            return
        layer = self.mMapLayerComboBox.currentLayer()
        if layer is None or not layer.isValid():
            self.lblPreview.setText("Chọn một lớp vector hợp lệ để xem trước.")
            return
        field_index = layer.fields().indexFromName(self.mFieldComboBox.currentField())
        crs = layer.crs().authid() or layer.crs().description() or "Chưa xác định"
        source = layer.materialize(QgsFeatureRequest()) if layer.isEditable() else layer
        if source is None or not source.isValid():
            self.lblPreview.setText("Không thể đọc dữ liệu để xem trước.")
            return
        count = len(source.uniqueValues(field_index)) if field_index >= 0 else 0
        self.lblPreview.setText(
            "Số đối tượng: {} | CRS: {} | Giá trị duy nhất: {}".format(
                layer.featureCount(), crs, count
            )
        )

    def reject(self):
        if not self.busy:
            super().reject()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)
