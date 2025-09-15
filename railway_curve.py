import os.path
import math
from qgis.PyQt.QtCore import QSettings, QTranslator, QCoreApplication, Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QMessageBox
from qgis.core import (
    QgsProject, QgsFeature, QgsGeometry, QgsPointXY,
    QgsVectorLayer, QgsField, QgsFields, QgsWkbTypes,
    QgsCoordinateReferenceSystem, QgsLineString,
    QgsCoordinateTransform, QgsMessageLog, Qgis
)
from qgis.gui import QgsMapTool
from .railway_curve_dialog import RailwayCurveDialog
from . import resources


class RailwayCurve:
    """QGIS Plugin Implementation."""

    def __init__(self, iface):
        """Constructor.
        
        :param iface: An interface instance that will be passed to this class
            which provides the hook by which you can manipulate the QGIS
            application at run time.
        :type iface: QgsInterface
        """
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        locale = QSettings().value('locale/userLocale')[0:2]
        locale_path = os.path.join(
            self.plugin_dir,
            'i18n',
            'RailwayCurve_{}.qm'.format(locale))

        if os.path.exists(locale_path):
            self.translator = QTranslator()
            self.translator.load(locale_path)
            QCoreApplication.installTranslator(self.translator)

        self.actions = []
        self.menu = self.tr(u'&Railway Curve Generator')
        self.first_start = None

    def tr(self, message):
        """Get the translation for a string using Qt translation API."""
        return QCoreApplication.translate('RailwayCurve', message)

    def add_action(
        self,
        icon_path,
        text,
        callback,
        enabled_flag=True,
        add_to_menu=True,
        add_to_toolbar=True,
        status_tip=None,
        whats_this=None,
        parent=None):
        """Add a toolbar icon to the toolbar."""

        icon = QIcon(icon_path)
        action = QAction(icon, text, parent)
        action.triggered.connect(callback)
        action.setEnabled(enabled_flag)

        if status_tip is not None:
            action.setStatusTip(status_tip)

        if whats_this is not None:
            action.setWhatsThis(whats_this)

        if add_to_toolbar:
            self.iface.addToolBarIcon(action)

        if add_to_menu:
            self.iface.addPluginToVectorMenu(
                self.menu,
                action)

        self.actions.append(action)
        return action

    def initGui(self):
        """Create the menu entries and toolbar icons inside the QGIS GUI."""

        icon_path = ':/plugins/railway_curve/icon.png'
        self.add_action(
            icon_path,
            text=self.tr(u'Generate Railway Curve'),
            callback=self.run,
            parent=self.iface.mainWindow())
        
        self.first_start = True

    def unload(self):
        """Removes the plugin menu item and icon from QGIS GUI."""
        for action in self.actions:
            self.iface.removePluginVectorMenu(
                self.tr(u'&Railway Curve Generator'),
                action)
            self.iface.removeToolBarIcon(action)

    def get_projected_crs(self, layer_crs, center_point):
        """Get an appropriate projected CRS for the given location."""
        if not layer_crs.isGeographic():
            # Already projected, use as is
            return layer_crs

        # For geographic CRS, find a suitable UTM zone
        lon = center_point.x()
        lat = center_point.y()

        # Calculate UTM zone
        zone = int((lon + 180) / 6) + 1

        # Determine EPSG code for UTM zone
        if lat >= 0:
            # Northern hemisphere
            epsg = 32600 + zone
        else:
            # Southern hemisphere
            epsg = 32700 + zone

        return QgsCoordinateReferenceSystem(f'EPSG:{epsg}')

    def transform_point(self, point, transform):
        """Transform a QgsPointXY using the given transform."""
        return transform.transform(point)

    def transform_points(self, points, transform):
        """Transform a list of QgsPointXY using the given transform."""
        return [transform.transform(p) for p in points]

    def calculate_curve_radius(self, line1_start, line1_end, line2_start, line2_end):
        """Calculate the radius of the curve between two lines."""
        dir1 = [line1_end.x() - line1_start.x(), line1_end.y() - line1_start.y()]
        dir2 = [line2_end.x() - line2_start.x(), line2_end.y() - line2_start.y()]

        len1 = math.sqrt(dir1[0]**2 + dir1[1]**2)
        len2 = math.sqrt(dir2[0]**2 + dir2[1]**2)

        if len1 == 0 or len2 == 0:
            return None, None, None

        dir1 = [dir1[0]/len1, dir1[1]/len1]
        dir2 = [dir2[0]/len2, dir2[1]/len2]

        dot = dir1[0]*dir2[0] + dir1[1]*dir2[1]
        dot = max(-1, min(1, dot))
        angle = math.acos(dot)

        if angle == 0:
            return None, None, None

        distance = QgsGeometry.fromPointXY(line1_end).distance(
            QgsGeometry.fromPointXY(line2_start))

        radius = distance / (2 * math.sin(angle/2))

        return radius, angle, distance

    def find_intersection_point(self, line1_start, line1_end, line2_start, line2_end):
        """Find the intersection point of two lines extended."""
        x1, y1 = line1_start.x(), line1_start.y()
        x2, y2 = line1_end.x(), line1_end.y()
        x3, y3 = line2_start.x(), line2_start.y()
        x4, y4 = line2_end.x(), line2_end.y()
        
        denom = (x1-x2)*(y3-y4) - (y1-y2)*(x3-x4)
        if abs(denom) < 1e-10:
            return None
            
        t = ((x1-x3)*(y3-y4) - (y1-y3)*(x3-x4)) / denom
        
        px = x1 + t*(x2-x1)
        py = y1 + t*(y2-y1)
        
        return QgsPointXY(px, py)

    def generate_curve_points(self, start_point, end_point, center, radius):
        """Generate points along the curve from start_point to end_point."""
        points = []

        # Calculate start and end angles from center
        start_angle = math.atan2(start_point.y() - center.y(), start_point.x() - center.x())
        end_angle = math.atan2(end_point.y() - center.y(), end_point.x() - center.x())

        # Determine the direction of the arc
        angle_diff = end_angle - start_angle

        # Normalize angle difference to [-pi, pi] for shortest arc
        while angle_diff > math.pi:
            angle_diff -= 2 * math.pi
        while angle_diff < -math.pi:
            angle_diff += 2 * math.pi

        # Generate points along the arc
        # Use more points for smoother curves
        num_points = max(int(abs(math.degrees(angle_diff)) / 2) + 1, 10)

        for i in range(num_points + 1):
            t = i / num_points
            current_angle = start_angle + angle_diff * t

            x = center.x() + radius * math.cos(current_angle)
            y = center.y() + radius * math.sin(current_angle)

            points.append(QgsPointXY(x, y))

        return points

    def run(self):
        """Run method that performs all the real work."""

        layer = self.iface.activeLayer()
        if not layer or layer.type() != QgsVectorLayer.VectorLayer:
            QMessageBox.warning(None, self.tr("Warning"),
                              self.tr("Please select a vector layer"))
            return

        if layer.geometryType() != QgsWkbTypes.LineGeometry:
            QMessageBox.warning(None, self.tr("Warning"),
                              self.tr("Please select a line layer"))
            return

        selected_features = layer.selectedFeatures()
        if len(selected_features) != 2:
            QMessageBox.warning(None, self.tr("Warning"),
                              self.tr("Please select exactly 2 line features"))
            return

        line1_geom = selected_features[0].geometry()
        line2_geom = selected_features[1].geometry()

        if line1_geom.isMultipart():
            line1 = line1_geom.asMultiPolyline()[0]
        else:
            line1 = line1_geom.asPolyline()

        if line2_geom.isMultipart():
            line2 = line2_geom.asMultiPolyline()[0]
        else:
            line2 = line2_geom.asPolyline()

        if len(line1) < 2 or len(line2) < 2:
            QMessageBox.warning(None, self.tr("Warning"),
                              self.tr("Both lines must have at least 2 points"))
            return

        # Store original points
        line1_original = line1[:]
        line2_original = line2[:]

        line1_start = line1[0]
        line1_end = line1[-1]
        line2_start = line2[0]
        line2_end = line2[-1]

        # Get the layer's CRS
        layer_crs = layer.crs()

        # Check if we need to transform to a projected CRS
        transform_to_projected = None
        transform_from_projected = None

        if layer_crs.isGeographic():
            # Calculate center point for choosing appropriate projection
            center_x = (line1_end.x() + line2_start.x()) / 2
            center_y = (line1_end.y() + line2_start.y()) / 2
            center_point = QgsPointXY(center_x, center_y)

            # Get appropriate projected CRS
            projected_crs = self.get_projected_crs(layer_crs, center_point)

            # Create coordinate transforms
            transform_to_projected = QgsCoordinateTransform(
                layer_crs, projected_crs, QgsProject.instance())
            transform_from_projected = QgsCoordinateTransform(
                projected_crs, layer_crs, QgsProject.instance())

            # Transform all points to projected CRS
            line1 = self.transform_points(line1, transform_to_projected)
            line2 = self.transform_points(line2, transform_to_projected)
            line1_start = transform_to_projected.transform(line1_start)
            line1_end = transform_to_projected.transform(line1_end)
            line2_start = transform_to_projected.transform(line2_start)
            line2_end = transform_to_projected.transform(line2_end)

        # Find the closest endpoints between the two lines
        dist1_to_2start = QgsGeometry.fromPointXY(line1_end).distance(
            QgsGeometry.fromPointXY(line2_start))
        dist1_to_2end = QgsGeometry.fromPointXY(line1_end).distance(
            QgsGeometry.fromPointXY(line2_end))
        dist1start_to_2start = QgsGeometry.fromPointXY(line1_start).distance(
            QgsGeometry.fromPointXY(line2_start))
        dist1start_to_2end = QgsGeometry.fromPointXY(line1_start).distance(
            QgsGeometry.fromPointXY(line2_end))

        # Find minimum distance and set proper endpoints
        min_dist = min(dist1_to_2start, dist1_to_2end, dist1start_to_2start, dist1start_to_2end)

        if min_dist == dist1_to_2start:
            # line1_end to line2_start - correct orientation
            pass
        elif min_dist == dist1_to_2end:
            # line1_end to line2_end - reverse line2
            line2_start, line2_end = line2_end, line2_start
            line2.reverse()
            if transform_from_projected:
                line2_original.reverse()
        elif min_dist == dist1start_to_2start:
            # line1_start to line2_start - reverse line1
            line1_start, line1_end = line1_end, line1_start
            line1.reverse()
            if transform_from_projected:
                line1_original.reverse()
        else:  # dist1start_to_2end
            # line1_start to line2_end - reverse both
            line1_start, line1_end = line1_end, line1_start
            line1.reverse()
            line2_start, line2_end = line2_end, line2_start
            line2.reverse()
            if transform_from_projected:
                line1_original.reverse()
                line2_original.reverse()

        # Determine which segments to use for direction calculation based on connection points
        # We already determined line1_end and line2_start as the connection points

        # For line1: find the segment that approaches line1_end
        if len(line1) >= 2:
            # If line1_end is the actual last point, use the last segment
            if line1_end == line1[-1]:
                dir1_point1 = line1[-2]
                dir1_point2 = line1[-1]
            # If line1_end is the first point (reversed), use the first segment in reverse
            else:  # line1_end == line1[0]
                dir1_point1 = line1[1]
                dir1_point2 = line1[0]
        else:
            dir1_point1 = line1_start
            dir1_point2 = line1_end

        # For line2: find the segment that starts from line2_start
        if len(line2) >= 2:
            # If line2_start is the actual first point, use the first segment
            if line2_start == line2[0]:
                dir2_point1 = line2[0]
                dir2_point2 = line2[1]
            # If line2_start is the last point (reversed), use the last segment in reverse
            else:  # line2_start == line2[-1]
                dir2_point1 = line2[-1]
                dir2_point2 = line2[-2]
        else:
            dir2_point1 = line2_start
            dir2_point2 = line2_end

        # Find intersection of the extended lines using the correct segment directions
        intersection = self.find_intersection_point(dir1_point1, dir1_point2,
                                                   dir2_point1, dir2_point2)
        if not intersection:
            QMessageBox.warning(None, self.tr("Warning"),
                              self.tr("Lines are parallel, cannot create curve"))
            return

        # Calculate the direction vectors using the correct segments
        # vec1: direction approaching line1_end
        vec1 = [dir1_point2.x() - dir1_point1.x(), dir1_point2.y() - dir1_point1.y()]
        # vec2: direction departing from line2_start
        vec2 = [dir2_point2.x() - dir2_point1.x(), dir2_point2.y() - dir2_point1.y()]

        len1 = math.sqrt(vec1[0]**2 + vec1[1]**2)
        len2 = math.sqrt(vec2[0]**2 + vec2[1]**2)

        if len1 == 0 or len2 == 0:
            QMessageBox.warning(None, self.tr("Warning"),
                              self.tr("Cannot calculate curve radius"))
            return

        vec1 = [vec1[0]/len1, vec1[1]/len1]
        vec2 = [vec2[0]/len2, vec2[1]/len2]

        # Calculate angle between vectors
        dot = vec1[0]*vec2[0] + vec1[1]*vec2[1]
        dot = max(-1, min(1, dot))
        angle_rad = math.acos(dot)

        # Calculate distances to intersection for both lines
        dist_to_intersection1 = QgsGeometry.fromPointXY(line1_end).distance(
            QgsGeometry.fromPointXY(intersection))
        dist_to_intersection2 = QgsGeometry.fromPointXY(line2_start).distance(
            QgsGeometry.fromPointXY(intersection))

        # Use a default radius or calculate based on available space
        # For railway curves, typical radius ranges from 100m to several thousand meters
        # We'll calculate based on the smaller distance to intersection
        min_dist = min(dist_to_intersection1, dist_to_intersection2)

        # Calculate tangent length for the curve
        # T = R * tan(deflection_angle/2)
        max_tangent_length = min_dist * 0.8  # Use 80% of available distance

        # Calculate the radius from tangent length
        if angle_rad > 0.01:
            radius = max_tangent_length / math.tan(angle_rad/2)
        else:
            radius = 10000.0  # Very large radius for nearly parallel lines

        # Original tangent length calculation
        tangent_length = radius * math.tan(angle_rad/2)

        # But we'll use symmetric tangent length based on the farther line
        # This will be calculated after distance comparison

        # Calculate tangent points on each line
        # These are the points where the curve will actually start and end

        # Direction from endpoints toward intersection
        vec_to_int1 = [intersection.x() - line1_end.x(),
                       intersection.y() - line1_end.y()]
        len_to_int1 = math.sqrt(vec_to_int1[0]**2 + vec_to_int1[1]**2)

        vec_to_int2 = [intersection.x() - line2_start.x(),
                       intersection.y() - line2_start.y()]
        len_to_int2 = math.sqrt(vec_to_int2[0]**2 + vec_to_int2[1]**2)

        # Normalize vectors
        if len_to_int1 > 0:
            vec_to_int1 = [vec_to_int1[0]/len_to_int1, vec_to_int1[1]/len_to_int1]
        if len_to_int2 > 0:
            vec_to_int2 = [vec_to_int2[0]/len_to_int2, vec_to_int2[1]/len_to_int2]

        # CORRECT STRATEGY based on exp-2.png understanding:
        # - Extend the FARTHER line to a symmetric distance
        # - Use the CLOSER line's endpoint as the tangent point
        # - Symmetric distance = distance of closer line to intersection

        # Use the shorter distance (closer line) as the symmetric length
        symmetric_tangent_length = min(dist_to_intersection1, dist_to_intersection2)

        # Recalculate radius based on symmetric tangent length
        if angle_rad > 0.01:
            symmetric_radius = symmetric_tangent_length / math.tan(angle_rad/2)
        else:
            symmetric_radius = 10000.0  # Very large radius for nearly parallel lines

        QgsMessageLog.logMessage(f"CORRECTED: Using symmetric distance = closer line distance: {symmetric_tangent_length:.3f}", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"Recalculated symmetric radius: {symmetric_radius:.3f}", "Railway Curve", Qgis.Info)

        # Calculate tangent points: extend farther line, use closer line endpoint
        if dist_to_intersection1 > dist_to_intersection2:
            # L1 is farther - extend L1, use L2 endpoint
            QgsMessageLog.logMessage("L1 is farther - extending L1, using L2 endpoint", "Railway Curve", Qgis.Info)
            tangent1 = QgsPointXY(
                intersection.x() - symmetric_tangent_length * vec_to_int1[0],
                intersection.y() - symmetric_tangent_length * vec_to_int1[1]
            )
            tangent2 = line2_start  # Use L2 endpoint (closer line)
        else:
            # L2 is farther - extend L2, use L1 endpoint
            QgsMessageLog.logMessage("L2 is farther - extending L2, using L1 endpoint", "Railway Curve", Qgis.Info)
            tangent1 = line1_end    # Use L1 endpoint (closer line)
            tangent2 = QgsPointXY(
                intersection.x() - symmetric_tangent_length * vec_to_int2[0],
                intersection.y() - symmetric_tangent_length * vec_to_int2[1]
            )

        # Use the symmetric values for further calculations
        radius = symmetric_radius

        QgsMessageLog.logMessage(f"Original calculated tangent length: {tangent_length:.3f}", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"line1_end: ({line1_end.x():.3f}, {line1_end.y():.3f})", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"tangent1 (Point B): ({tangent1.x():.3f}, {tangent1.y():.3f})", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"line2_start: ({line2_start.x():.3f}, {line2_start.y():.3f})", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"tangent2 (Point C): ({tangent2.x():.3f}, {tangent2.y():.3f})", "Railway Curve", Qgis.Info)

        dist_line1_to_tangent1 = QgsGeometry.fromPointXY(line1_end).distance(QgsGeometry.fromPointXY(tangent1))
        dist_line2_to_tangent2 = QgsGeometry.fromPointXY(line2_start).distance(QgsGeometry.fromPointXY(tangent2))
        QgsMessageLog.logMessage(f"Distance line1_end to tangent1 (B): {dist_line1_to_tangent1:.6f}", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"Distance line2_start to tangent2 (C): {dist_line2_to_tangent2:.6f}", "Railway Curve", Qgis.Info)

        # CRITICAL CHECK: Are we calculating tangent points correctly?
        # If L1 needs extension, tangent1 should be beyond line1_end
        # If L2 needs extension, tangent2 should be beyond line2_start
        # But in current implementation, BOTH tangents are calculated the same way!
        QgsMessageLog.logMessage("ISSUE IDENTIFIED: Both tangent points calculated using same tangent_length!", "Railway Curve", Qgis.Warning)
        QgsMessageLog.logMessage("This means both lines will always need 'extension' which is wrong!", "Railway Curve", Qgis.Warning)

        # Calculate the center of the circular arc
        # The center is located such that it's equidistant (radius) from both tangent points
        # and perpendicular to the lines at the tangent points

        # Get perpendiculars to the line directions
        perp1 = [-vec1[1], vec1[0]]  # 90 degree rotation
        perp2 = [-vec2[1], vec2[0]]

        # Determine which side the center should be on based on the turn direction
        cross = vec1[0]*vec2[1] - vec1[1]*vec2[0]

        if cross < 0:
            # Right turn - flip perpendiculars
            perp1 = [-perp1[0], -perp1[1]]
            perp2 = [-perp2[0], -perp2[1]]

        # The center is at radius distance from tangent points along perpendiculars
        center1 = QgsPointXY(
            tangent1.x() + radius * perp1[0],
            tangent1.y() + radius * perp1[1]
        )

        center2 = QgsPointXY(
            tangent2.x() + radius * perp2[0],
            tangent2.y() + radius * perp2[1]
        )

        # Average the two center calculations (they should be the same theoretically)
        center = QgsPointXY(
            (center1.x() + center2.x()) / 2,
            (center1.y() + center2.y()) / 2
        )

        angle_deg = math.degrees(angle_rad)

        # According to CLAUDE.md strategy and exp-2.png:
        # - Extend the line that is CLOSER to the intersection point A
        # - The other line (farther from A) uses a point on its existing segment
        # - This ensures AB = AC symmetry

        # Debug messages using QGIS message log
        QgsMessageLog.logMessage(f"Distance from line1_end to intersection: {dist_to_intersection1:.3f}", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"Distance from line2_start to intersection: {dist_to_intersection2:.3f}", "Railway Curve", Qgis.Info)

        # Determine which line needs extension based on distance to intersection
        # The line with LONGER distance to intersection needs to be extended (correct understanding)
        if dist_to_intersection1 > dist_to_intersection2:
            # L1 is farther from intersection, extend L1
            need_extend1 = True
            need_extend2 = False
            QgsMessageLog.logMessage("L1 is farther from intersection - extending L1 only", "Railway Curve", Qgis.Info)
        else:
            # L2 is farther from intersection, extend L2
            need_extend1 = False
            need_extend2 = True
            QgsMessageLog.logMessage("L2 is farther from intersection - extending L2 only", "Railway Curve", Qgis.Info)

        QgsMessageLog.logMessage(f"Extension flags: need_extend1={need_extend1}, need_extend2={need_extend2}", "Railway Curve", Qgis.Info)
        QgsMessageLog.logMessage(f"According to strategy: L1 needs extension = {need_extend1}, L2 needs extension = {need_extend2}", "Railway Curve", Qgis.Info)

        tolerance = 0.00001 if layer_crs.isGeographic() else 0.01

        # Generate the curve points between tangent points
        curve_points = self.generate_curve_points(tangent1, tangent2, center, radius)

        # Transform curve points back to original CRS if needed
        if transform_from_projected:
            curve_points = self.transform_points(curve_points, transform_from_projected)
            tangent1 = transform_from_projected.transform(tangent1)
            tangent2 = transform_from_projected.transform(tangent2)
            # Use original line points instead of transformed ones
            line1 = line1_original
            line2 = line2_original
            line1_end = line1[-1]
            line2_start = line2[0]

        # Check if layer was already in editing mode
        was_editing = layer.isEditable()

        if not was_editing:
            layer.startEditing()

        # Build the complete joined geometry: line1 -> curve -> line2
        joined_points = []

        # Add all points from line1 (preserve the original shape)
        joined_points.extend(line1)

        # Add extension from line1_end to tangent1 if L1 needs extension
        if need_extend1:
            QgsMessageLog.logMessage("Adding L1 extension to tangent1 (Point B)", "Railway Curve", Qgis.Info)
            joined_points.append(tangent1)
        else:
            QgsMessageLog.logMessage("NOT extending L1 - tangent1 is on existing L1 segment", "Railway Curve", Qgis.Info)

        # Add curve points (from tangent1 to tangent2)
        if len(curve_points) > 0:
            QgsMessageLog.logMessage(f"Adding {len(curve_points)} curve points from B to C", "Railway Curve", Qgis.Info)
            joined_points.extend(curve_points)
        else:
            # If no curve points, add a direct connection (fallback)
            QgsMessageLog.logMessage("No curve points - adding direct connection", "Railway Curve", Qgis.Warning)
            joined_points.append(line1_end)
            joined_points.append(line2_start)

        # Add connection from tangent2 (Point C) to line2_start, then line2
        if need_extend2:
            QgsMessageLog.logMessage("Adding L2 extension: connecting from tangent2 (Point C) to line2_start", "Railway Curve", Qgis.Info)
            # Curve ends at tangent2, add connection to line2_start
            joined_points.append(line2_start)
            # Then add the rest of line2
            joined_points.extend(line2)
        else:
            QgsMessageLog.logMessage("NOT extending L2 - tangent2 is on existing L2 segment", "Railway Curve", Qgis.Info)
            # tangent2 is on line2, so just add line2 from tangent2 position
            joined_points.extend(line2)

        # Remove consecutive duplicate points
        final_points = []
        for i, current in enumerate(joined_points):
            if i == 0:
                final_points.append(current)
            else:
                previous = joined_points[i-1]
                # Only add if point is different (with small tolerance for floating point)
                # Use smaller tolerance for geographic coordinates
                tolerance = 0.000001 if layer_crs.isGeographic() else 0.001
                if abs(current.x() - previous.x()) > tolerance or abs(current.y() - previous.y()) > tolerance:
                    final_points.append(current)

        # Create the joined geometry
        joined_line = QgsLineString(final_points)
        joined_geom = QgsGeometry(joined_line)

        # Group all operations into a single undo action
        layer.beginEditCommand("Generate Railway Curve")

        try:
            # Delete the original selected features
            feature_ids = [f.id() for f in selected_features]
            layer.deleteFeatures(feature_ids)

            # Create new joined feature
            new_feature = QgsFeature(layer.fields())
            new_feature.setGeometry(joined_geom)

            # Copy attributes from the first line segment (line1)
            # Find which selected feature corresponds to line1
            line1_feature = None
            line1_geom = selected_features[0].geometry()
            line2_geom = selected_features[1].geometry()

            if line1_geom.isMultipart():
                line1_check = line1_geom.asMultiPolyline()[0]
            else:
                line1_check = line1_geom.asPolyline()

            # Compare with our processed line1 to find the correct feature
            if line1_check == line1:
                line1_feature = selected_features[0]
            else:
                line1_feature = selected_features[1]

            # Copy all attributes from line1_feature except curve-specific ones
            for field in layer.fields():
                if field.name() not in ['radius', 'angle']:
                    value = line1_feature.attribute(field.name())
                    new_feature.setAttribute(field.name(), value)

            # Set curve-specific attributes if fields exist
            field_names = [field.name() for field in layer.fields()]
            if 'radius' in field_names:
                new_feature.setAttribute('radius', radius)
            if 'angle' in field_names:
                new_feature.setAttribute('angle', angle_deg)

            layer.addFeature(new_feature)

            # End the edit command (this groups all operations into one undo action)
            layer.endEditCommand()

        except Exception as e:
            # If anything fails, destroy the edit command to avoid partial state
            layer.destroyEditCommand()
            raise e

        # Only commit changes if layer wasn't already in editing mode
        if not was_editing:
            layer.commitChanges()

        self.iface.mapCanvas().refresh()
        
        if self.first_start == True:
            self.first_start = False
            dlg = RailwayCurveDialog()
            dlg.label_info.setText(
                self.tr("Curve created successfully!\n") +
                self.tr("Radius: {:.2f} units\n").format(radius) +
                self.tr("Angle: {:.2f} degrees").format(angle_deg)
            )
            dlg.exec_()