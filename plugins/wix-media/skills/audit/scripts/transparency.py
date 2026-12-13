"""The one rule for when a raster image counts as transparent."""

# Some exporters leave a stray 254 in the alpha of an opaque image. Below this value the transparency is real.
OPAQUE_ALPHA = 250


def transparent(image):
    """True when an RGBA image has a pixel you can see through."""
    return image.getchannel("A").getextrema()[0] < OPAQUE_ALPHA
