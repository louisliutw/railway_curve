def classFactory(iface):
    """Load RailwayCurve class from file railway_curve.
    
    :param iface: A QGIS interface instance.
    :type iface: QgsInterface
    """
    from .railway_curve import RailwayCurve
    return RailwayCurve(iface)