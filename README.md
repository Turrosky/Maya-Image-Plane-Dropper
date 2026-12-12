# Maya-Image-Plane-Dropper
Drag and drop an image into a plane in maya

- INSTALLATION
1. Copy maya_image_plane_dropper.py into your Maya scripts folder, in windows this sis usually Documents->maya->2026(or your current version)->scripts
2. Open Maya's Script Editor.
3. Select the Python tab and execute:
import maya_image_plane_dropper
maya_image_plane_dropper.install()

HOWEVER
If you want to make the script to load on startup, copy and paste the provided userSetup.py file in the same scripts folder, or add the following code to your existing userSetup.py

import maya.utils

def load_image_dropper():
    import maya_image_plane_dropper
    maya_image_plane_dropper.install()

maya.utils.executeDeferred(load_image_dropper)
