import maya.utils

def load_image_dropper():
    import maya_image_plane_dropper
    maya_image_plane_dropper.install()

maya.utils.executeDeferred(load_image_dropper)