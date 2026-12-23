"""The one rule for when a raster image counts as transparent."""

# Some exporters leave a stray 254 in the alpha of an opaque image. Below this value the transparency is real.
OPAQUE_ALPHA = 250
# Resizing in a design tool can leave a half-transparent outermost pixel on a full-frame photo. At or above this
# value that edge still holds the photo's own color, so it is ignored. Below it the transparency is real.
EDGE_ALPHA = 128


def transparent(image):
    """True when an RGBA image has a pixel you can see through, ignoring a soft one-pixel outer edge."""
    alpha = image.getchannel("A")
    lowest = alpha.getextrema()[0]
    width, height = alpha.size
    if EDGE_ALPHA <= lowest < OPAQUE_ALPHA and min(width, height) >= 16:
        lowest = alpha.crop((1, 1, width - 1, height - 1)).getextrema()[0]
    return lowest < OPAQUE_ALPHA
