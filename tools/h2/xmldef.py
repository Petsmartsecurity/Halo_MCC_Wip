"""Read field offsets/sizes from the Assembly Halo2MCC plugin XML (upstream/Assembly, GPL-3.0, read-only data).
Used only to self-check our hard-coded offsets: declared elementSize vs the extent computed from the fields
(the Halo 2 analogue of tools/h1/tagdef.py). Nothing here is copied from Assembly's code; the XML is data."""
import pathlib
import xml.etree.ElementTree as ET

PLUGINS = pathlib.Path(__file__).parents[2] / 'upstream' / 'Assembly' / 'src' / 'Assembly' / 'Plugins' / 'Halo2MCC'

# primitive widths in bytes (tag names are matched case-insensitively). `undefined` steps by 4 in these files.
PRIM = {'int8': 1, 'uint8': 1, 'enum8': 1, 'flags8': 1, 'int16': 2, 'uint16': 2, 'enum16': 2, 'flags16': 2,
        'int32': 4, 'uint32': 4, 'float32': 4, 'enum32': 4, 'flags32': 4, 'stringid': 4, 'undefined': 4,
        'degree': 4, 'point2': 8, 'degree2': 8, 'point3': 12, 'degree3': 12, 'vector3': 12,
        'tagblock': 8, 'tagref': 8, 'dataref': 8}


def load(name):
    """Root element of upstream/Assembly/.../Halo2MCC/<name>.xml."""
    return ET.parse(PLUGINS / f'{name}.xml').getroot()


def width(node):
    t = node.tag.lower()
    if t == 'ascii':
        return int(node.get('size'), 16)
    if t not in PRIM:
        raise KeyError(f'unknown field type <{node.tag}>')
    return PRIM[t]


def fields(node):
    """{field name: (offset, element)} of the direct children that have an offset (first wins on duplicate names)."""
    out = {}
    for c in node:
        if c.get('offset') is not None:
            out.setdefault(c.get('name'), (int(c.get('offset'), 16), c))
    return out


def block(root, *path):
    """Descend through nested <tagblock name=...> elements by name."""
    n = root
    for p in path:
        n = next(c for c in n if c.tag.lower() == 'tagblock' and c.get('name') == p)
    return n


def check_size(node):
    """(declared elementSize/baseSize, computed end of last field, overlaps). Equal sizes and no overlaps = layout is consistent."""
    declared = int(node.get('elementSize') or node.get('baseSize'), 16)
    spans = sorted((int(c.get('offset'), 16), int(c.get('offset'), 16) + width(c)) for c in node if c.get('offset') is not None)
    overlaps = [(a, b) for a, b in zip(spans, spans[1:]) if b[0] < a[1]]
    return declared, max(e for _, e in spans), overlaps
