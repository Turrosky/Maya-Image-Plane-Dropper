# Maya Image Plane Dropper
# Drop an image file onto a Maya model viewport to create a textured plane.
# Tested design target: Maya 2025+ (PySide6), with PySide2 fallback for older Maya.
#
# Installation:
#   1. Save this file as maya_image_plane_dropper.py in your Maya scripts folder.
#   2. In Maya's Python tab, run:
#        import maya_image_plane_dropper
#        maya_image_plane_dropper.install()
#   3. Drag an image file from your file browser into a model viewport.
#
# Sizing:
#   The plane is 1 meter wide; its height is calculated from the image aspect ratio.
#   Maya stores scene distances internally in centimeters, so the default dimensions
#   are 100 cm wide and (100 * image_height / image_width) cm high.
#   The plane is created at the world origin in the XY plane, facing +Z.
#
# Supported formats depend on the image readers installed with your Maya/Qt build
# and on the formats supported by Maya's file texture node.

from __future__ import print_function

import os

import maya.cmds as cmds
import maya.OpenMayaUI as omui

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from shiboken6 import wrapInstance
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets
    from shiboken2 import wrapInstance


_FILTERS = []
_WIDGET_STATES = {}
_DEFAULT_WIDTH_METERS = 1.0


def _maya_main_window():
    ptr = omui.MQtUtil.mainWindow()
    if ptr is None:
        return None
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def _supported_image(path):
    if not os.path.isfile(path):
        return False
    # Qt's image reader is a useful first-pass check. Maya's own file node remains
    # responsible for decoding the texture at render/display time.
    reader = QtGui.QImageReader(path)
    if reader.canRead():
        return True
    # Some Maya image formats are handled by Maya plug-ins rather than Qt readers.
    ext = os.path.splitext(path)[1].lower()
    maya_formats = {
        ".exr", ".iff", ".sgi", ".pic", ".tx", ".tex", ".map",
        ".psd", ".tif", ".tiff", ".tga", ".bmp", ".jpg", ".jpeg",
        ".png", ".gif", ".dds", ".hdr"
    }
    return ext in maya_formats


def _image_dimensions(path):
    reader = QtGui.QImageReader(path)
    size = reader.size()
    if size.isValid() and size.width() > 0 and size.height() > 0:
        return size.width(), size.height()

    image = QtGui.QImage(path)
    if not image.isNull():
        return image.width(), image.height()

    raise RuntimeError(
        "Could not read image dimensions. The file may use a format unsupported "
        "by this Maya/Qt installation: {}".format(path)
    )


def _unique_name(base):
    return cmds.createNode("transform", name=base) if False else base


def create_image_plane(path):
    """Create a centered XY plane with a Lambert material and file texture."""
    path = os.path.normpath(os.path.abspath(path))
    if not _supported_image(path):
        cmds.warning("Image Plane Dropper: unsupported or unreadable image: {}".format(path))
        return None

    width_px, height_px = _image_dimensions(path)
    width_cm = _DEFAULT_WIDTH_METERS * 100.0
    height_cm = width_cm * float(height_px) / float(width_px)

    # polyPlane dimensions are interpreted in the scene's current linear unit.
    # Convert from centimeters so the physical size remains correct in cm, m,
    # mm, inches, feet, or yards scenes.
    linear_unit = cmds.currentUnit(query=True, linear=True)
    centimeters_per_unit = {
        "mm": 0.1, "millimeter": 0.1,
        "cm": 1.0, "centimeter": 1.0,
        "m": 100.0, "meter": 100.0,
        "km": 100000.0, "kilometer": 100000.0,
        "in": 2.54, "inch": 2.54,
        "ft": 30.48, "foot": 30.48,
        "yd": 91.44, "yard": 91.44
    }
    unit_factor = centimeters_per_unit.get(linear_unit)
    if unit_factor is None:
        raise RuntimeError("Unsupported Maya linear unit: {}".format(linear_unit))
    width_scene_units = width_cm / unit_factor
    height_scene_units = height_cm / unit_factor

    # Create the polygon plane using values converted to the current scene unit.
    safe_base = os.path.splitext(os.path.basename(path))[0]
    safe_base = "".join(c if c.isalnum() or c == "_" else "_" for c in safe_base)
    if not safe_base:
        safe_base = "image"

    plane_name = cmds.polyPlane(
        name=safe_base + "_imagePlane",
        width=width_scene_units,
        height=height_scene_units,
        subdivisionsX=1,
        subdivisionsY=1,
        axis=(0, 0, 1),
        constructionHistory=False
    )[0]

    # Explicitly center it at the world origin.
    cmds.xform(plane_name, worldSpace=True, translation=(0.0, 0.0, 0.0))

    lambert = cmds.shadingNode("lambert", asShader=True, name=safe_base + "_lambert")
    shading_group = cmds.sets(
        renderable=True, noSurfaceShader=True, empty=True,
        name=safe_base + "_SG"
    )
    file_node = cmds.shadingNode("file", asTexture=True, name=safe_base + "_fileTexture")
    place2d = cmds.shadingNode("place2dTexture", asUtility=True, name=safe_base + "_place2dTexture")

    cmds.setAttr(file_node + ".fileTextureName", path, type="string")

    # Standard Maya place2dTexture -> file connections.
    place_attrs = (
        "coverage", "translateFrame", "rotateFrame", "mirrorU", "mirrorV",
        "stagger", "wrapU", "wrapV", "repeatUV", "offset", "rotateUV",
        "noiseUV", "vertexUvOne", "vertexUvTwo", "vertexUvThree",
        "vertexCameraOne"
    )
    # Connect only attributes present in the installed Maya version.
    for attr in place_attrs:
        source_attr = place2d + "." + attr
        target_attr = file_node + "." + attr
        if cmds.objExists(source_attr) and cmds.objExists(target_attr):
            try:
                cmds.connectAttr(source_attr, target_attr, force=True)
            except Exception:
                pass
    for attr in ("outUV", "outUvFilterSize"):
        target = "uvCoord" if attr == "outUV" else "uvFilterSize"
        if cmds.objExists(file_node + "." + target):
            cmds.connectAttr(place2d + "." + attr, file_node + "." + target, force=True)

    cmds.connectAttr(file_node + ".outColor", lambert + ".color", force=True)
    cmds.connectAttr(lambert + ".outColor", shading_group + ".surfaceShader", force=True)
    cmds.sets(plane_name, edit=True, forceElement=shading_group)

    # Keep the plane selected for immediate positioning/inspection.
    cmds.select(plane_name, replace=True)
    print(
        "Image Plane Dropper: created {} ({} x {} px; {:.3f} m x {:.3f} m).".format(
            plane_name, width_px, height_px, _DEFAULT_WIDTH_METERS,
            height_cm / 100.0
        )
    )
    return plane_name


class _ImageDropFilter(QtCore.QObject):
    def eventFilter(self, watched, event):
        event_type = event.type()
        if event_type == QtCore.QEvent.DragEnter:
            urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
            paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
            if paths and any(_supported_image(p) for p in paths):
                event.acceptProposedAction()
                return True

        elif event_type == QtCore.QEvent.DragMove:
            urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
            paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
            if paths and any(_supported_image(p) for p in paths):
                event.acceptProposedAction()
                return True

        elif event_type == QtCore.QEvent.Drop:
            urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
            paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
            image_paths = [p for p in paths if _supported_image(p)]
            if image_paths:
                event.acceptProposedAction()
                # Create one plane for each image dropped.
                for path in image_paths:
                    try:
                        create_image_plane(path)
                    except Exception as exc:
                        cmds.warning("Image Plane Dropper: {}".format(exc))
                return True

        return False


def _iter_widgets(root):
    yield root
    for child in root.findChildren(QtWidgets.QWidget):
        yield child


def install():
    """Install drag/drop handling on all currently existing model viewports."""
    global _FILTERS
    uninstall()

    panels = cmds.getPanel(type="modelPanel") or []
    installed = 0
    for panel in panels:
        try:
            control_name = cmds.modelPanel(panel, query=True, control=True)
            ptr = omui.MQtUtil.findControl(control_name)
            if ptr is None:
                continue
            root = wrapInstance(int(ptr), QtWidgets.QWidget)
        except Exception:
            continue

        drop_filter = _ImageDropFilter(root)
        _FILTERS.append(drop_filter)

        # Model panels are composed of nested Qt widgets; enable drops on each so
        # Qt routes drag/drop events to the viewport under the cursor.
        for widget in _iter_widgets(root):
            key = id(widget)
            if key not in _WIDGET_STATES:
                _WIDGET_STATES[key] = (widget, widget.acceptDrops())
            widget.setAcceptDrops(True)
            widget.installEventFilter(drop_filter)
        installed += 1

    if installed:
        print("Image Plane Dropper installed on {} Maya model panel(s).".format(installed))
    else:
        cmds.warning("Image Plane Dropper: no model panels found. Run install() again after opening a viewport.")
    return installed


def uninstall():
    """Remove installed event filters and restore each widget's prior drop setting."""
    global _FILTERS, _WIDGET_STATES
    for drop_filter in list(_FILTERS):
        try:
            for widget, old_value in list(_WIDGET_STATES.values()):
                if widget is not None:
                    widget.removeEventFilter(drop_filter)
        except RuntimeError:
            pass
    for widget, old_value in list(_WIDGET_STATES.values()):
        try:
            if widget is not None:
                widget.setAcceptDrops(old_value)
        except RuntimeError:
            pass
    _FILTERS = []
    _WIDGET_STATES = {}
    print("Image Plane Dropper uninstalled.")


def set_width_meters(value):
    """Set the plane width used for future drops; image height stays proportional."""
    global _DEFAULT_WIDTH_METERS
    value = float(value)
    if value <= 0:
        raise ValueError("Width must be greater than zero.")
    _DEFAULT_WIDTH_METERS = value
    print("Image Plane Dropper: default width set to {:.3f} m.".format(value))


# Convenience: call install() manually after importing this module.
