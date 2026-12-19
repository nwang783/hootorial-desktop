from xml.etree import ElementTree as ET

import pytest

from engine.vision import validate_svg


def drawing(body, attrs='viewBox="0 0 400 300"'):
    return f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>'


def test_static_diagram_and_annotation():
    body = """
      <g transform="translate(20 10)">
        <path d="M0 0 C60 80, 80 90, 100 100" fill="none" stroke="#123456" stroke-width="1.5" />
        <circle cx="12" cy="30" r="3" fill="rgb(29, 54, 31)" />
        <text x="20" y="20" font-size="16" text-anchor="middle">Δx &amp; Δy</text>
      </g>
    """
    svg = validate_svg(drawing(body))
    assert "Δx &amp; Δy" in svg
    mark = ET.fromstring(validate_svg(drawing(body), annotation=True))
    assert mark.get("preserveAspectRatio") == "none"
    assert mark.get("viewBox") == "0 0 400 300"


@pytest.mark.parametrize("bad", [
    '<svg><text>Missing view box</text></svg>',
    drawing("", 'viewBox="0 0 NaN 123"'),
    drawing("", 'viewBox="0 0 50 0"'),
    drawing("", 'viewBox="0 0 40 50" onload="open()"'),
    drawing('<script>alert(1)</script>'),
    drawing('<text onclick="foo()">click</text>'),
    drawing('<path style="fill:url(https://example.org)"/>'),
    drawing('<g><foreignObject><iframe /></foreignObject></g>'),
    drawing('<circle stroke="url(#line)"/>'),
    drawing('<image href="file:///tmp/photo"/>'),
    drawing('<a href="https://example.org/"/>'),
    drawing('<animate attributeName="href"/>'),
    '<!DOCTYPE svg [<!ENTITY a "test">]>' + drawing('<text>&a;</text>'),
    drawing('<path d="M1e999 2"/>'),
    drawing('<g>' * 16 + '</g>' * 16),
    drawing('<line/>' * 520),
    drawing(' ' * 66_000),
])
def test_reject_unknown_features_and_excess_work(bad):
    with pytest.raises(ValueError):
        validate_svg(bad)


def test_limit_paper_labels():
    long_text = drawing(f'<text>{"x" * 140}</text>')
    with pytest.raises(ValueError):
        validate_svg(long_text, annotation=True)
    assert validate_svg(long_text)
