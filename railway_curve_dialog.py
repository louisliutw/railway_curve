import os
from qgis.PyQt import uic
from qgis.PyQt import QtWidgets

FORM_CLASS, _ = uic.loadUiType(os.path.join(
    os.path.dirname(__file__), 'railway_curve_dialog_base.ui'))


class RailwayCurveDialog(QtWidgets.QDialog, FORM_CLASS):
    
    def __init__(self, parent=None):
        """Constructor."""
        super(RailwayCurveDialog, self).__init__(parent)
        self.setupUi(self)