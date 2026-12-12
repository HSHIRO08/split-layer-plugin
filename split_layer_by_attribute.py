# -*- coding: utf-8 -*-
"""Tách lớp vector thành các tệp theo một trường thuộc tính."""

import os
import re
import traceback
import unicodedata

from qgis.PyQt.QtCore import QEventLoop
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QApplication, QMessageBox
from qgis.core import (
    Qgis,
    QgsExpression,
    QgsFeatureRequest,
    QgsMessageLog,
    QgsProject,
    QgsVariantUtils,
    QgsVectorFileWriter,
    QgsVectorLayer,
)

from .split_layer_by_attribute_dialog import SplitLayerByAttributeDialog


def _value_label(value):
    return "NULL" if QgsVariantUtils.isNull(value) else str(value)


def _safe_part(value):
    text = unicodedata.normalize("NFC", str(value))
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", text)
    text = re.sub(r"\s+", "_", text).strip(" ._")
    return (text or "rong")[:32].rstrip(" .") or "rong"


def _output_path(directory, layer_name, field_name, value, extension, used):
    base = "_".join(_safe_part(part) for part in (layer_name, field_name, _value_label(value)))
    candidate = base
    number = 2
    while candidate.casefold() in used:
        candidate = "{}_{}".format(base, number)
        number += 1
    used.add(candidate.casefold())
    return os.path.join(directory, candidate + extension)


class SplitLayerByAttribute:
    def __init__(self, iface):
        self.iface = iface
        self.menu = "&Tách lớp theo thuộc tính"
        self.action = None

    def initGui(self):
        icon = QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))
        self.action = QAction(icon, "Tách lớp theo thuộc tính", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu(self.menu, self.action)
        self.iface.addToolBarIcon(self.action)

    def unload(self):
        if self.action is not None:
            self.iface.removePluginMenu(self.menu, self.action)
            self.iface.removeToolBarIcon(self.action)

    def run(self):
        # Tạo hộp thoại mới cho mỗi lần mở, chỉ kết nối signal một lần.
        dialog = SplitLayerByAttributeDialog(self.iface.mainWindow())
        dialog.button_box.accepted.connect(lambda: self._split(dialog))
        dialog.exec_()
        dialog.deleteLater()

    def _split(self, dialog):
        layer = dialog.mMapLayerComboBox.currentLayer()
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            QMessageBox.warning(dialog, "Thiếu dữ liệu", "Vui lòng chọn một lớp vector hợp lệ.")
            return
        field_name = dialog.mFieldComboBox.currentField()
        field_index = layer.fields().indexFromName(field_name)
        if field_index < 0:
            QMessageBox.warning(dialog, "Thiếu dữ liệu", "Vui lòng chọn một trường thuộc tính hợp lệ.")
            return
        directory = dialog.mQgsFileWidget.filePath().strip()
        if not directory or not os.path.isdir(directory) or not os.access(directory, os.W_OK):
            QMessageBox.warning(dialog, "Thư mục không hợp lệ",
                                "Vui lòng chọn thư mục đang tồn tại và có quyền ghi.")
            return

        try:
            # uniqueValues có thể còn giá trị cũ trong bộ đệm chỉnh sửa.
            source = layer.materialize(QgsFeatureRequest()) if layer.isEditable() else layer
            if source is None or not source.isValid():
                raise RuntimeError("Không thể đọc dữ liệu lớp đang chỉnh sửa.")
            values = list(source.uniqueValues(field_index))
            values.sort(key=lambda value: (not QgsVariantUtils.isNull(value),
                                            _value_label(value).casefold(), _value_label(value)))
            used = {os.path.splitext(name)[0].casefold() for name in os.listdir(directory)}
        except (OSError, RuntimeError) as error:
            QMessageBox.critical(dialog, "Không thể đọc dữ liệu", str(error))
            return

        if not values:
            QMessageBox.information(dialog, "Không có dữ liệu", "Lớp không có giá trị nào để tách.")
            return
        if len(values) > 30:
            answer = QMessageBox.question(
                dialog, "Xác nhận số lượng tệp",
                "Trường này có {} giá trị duy nhất và sẽ tạo {} tệp. Bạn có muốn tiếp tục?".format(
                    len(values), len(values)),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

        is_gpkg = dialog.cmbFormat.currentIndex() == 0
        extension = ".gpkg" if is_gpkg else ".shp"
        driver = "GPKG" if is_gpkg else "ESRI Shapefile"
        load_results = dialog.chkLoadResult.isChecked()
        group_results = load_results and dialog.chkGroupLayers.isChecked()
        project = QgsProject.instance()
        group = None
        success = 0
        errors = []
        dialog.groupInput.setEnabled(False)
        dialog.groupOutput.setEnabled(False)
        dialog.button_box.setEnabled(False)
        dialog.busy = True
        dialog.progressBar.setRange(0, len(values))
        dialog.progressBar.setValue(0)
        try:
            for index, value in enumerate(values, 1):
                label = _value_label(value)
                try:
                    path = _output_path(directory, layer.name(), field_name, value, extension, used)
                    expression = QgsExpression.createFieldEqualityExpression(
                        field_name, value, source.fields().at(field_index).type()
                    )
                    request = QgsFeatureRequest().setFilterExpression(expression)
                    subset = source.materialize(request)
                    if subset is None or not subset.isValid():
                        raise RuntimeError("Không thể lọc các đối tượng.")
                    if subset.featureCount() == 0:
                        raise RuntimeError("Không tìm thấy đối tượng phù hợp với giá trị này.")
                    options = QgsVectorFileWriter.SaveVectorOptions()
                    options.driverName = driver
                    options.fileEncoding = "UTF-8"
                    result = QgsVectorFileWriter.writeAsVectorFormatV3(
                        subset, path, project.transformContext(), options
                    )
                    if result[0] != QgsVectorFileWriter.NoError:
                        raise RuntimeError(result[1] or "Lỗi ghi dữ liệu không xác định.")
                    success += 1
                    if load_results:
                        result_layer = QgsVectorLayer(path, os.path.splitext(os.path.basename(path))[0], "ogr")
                        if not result_layer.isValid():
                            errors.append("{}: đã xuất tệp nhưng không thể nạp lên bản đồ.".format(label))
                        elif group_results:
                            if group is None:
                                group = project.layerTreeRoot().addGroup(
                                    "{} (Tách theo {})".format(layer.name(), field_name)
                                )
                            project.addMapLayer(result_layer, False)
                            group.addLayer(result_layer)
                        else:
                            project.addMapLayer(result_layer)
                except Exception as error:
                    errors.append("{}: {}".format(label, error))
                    QgsMessageLog.logMessage(traceback.format_exc(), "Tách lớp theo thuộc tính", Qgis.Warning)
                dialog.progressBar.setValue(index)
                # Không cho phép thay đổi đầu vào hoặc đóng hộp thoại khi đang xuất.
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        finally:
            layer.removeSelection()
            dialog.groupInput.setEnabled(True)
            dialog.groupOutput.setEnabled(True)
            dialog.chkGroupLayers.setEnabled(dialog.chkLoadResult.isChecked())
            dialog.button_box.setEnabled(True)
            dialog.busy = False

        summary = "Đã xuất thành công {}/{} lớp.".format(success, len(values))
        if errors:
            summary += "\n\nChi tiết lỗi:\n" + "\n".join(errors)
            QMessageBox.warning(dialog, "Kết quả tách lớp", summary)
        else:
            QMessageBox.information(dialog, "Kết quả tách lớp", summary)
