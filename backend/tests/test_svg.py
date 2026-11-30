import pytest

from app.svg import SvgError, process_svg

from .conftest import EXAMPLES


def test_example_layers():
    p = process_svg((EXAMPLES / "mappa-piomarta-S.svg").read_bytes())
    assert p.layers == ["info3", "info1", "info2", "studio-nord", "studio-sud", "aula-21"]
    assert p.warnings == []
    assert 'id="sfondo"' in p.svg and 'id="scritte"' in p.svg


def test_missing_reserved_layer_warns():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g id="sfondo"><rect width="10" height="10"/></g><g id="magna"><rect width="5" height="5"/></g></svg>'
    p = process_svg(svg)
    assert p.layers == ["magna"]
    assert any("scritte" in w for w in p.warnings)


def test_classes_are_prefixed_consistently():
    p = process_svg((EXAMPLES / "mappa-piomarta-0.svg").read_bytes())
    assert 'class="cls-1"' not in p.svg
    import re

    prefix = re.search(r'class="(m[0-9a-f]{6}-)cls-1"', p.svg).group(1)
    assert f".{prefix}cls-1" in p.svg
    assert "font-size: 24px" in p.svg  # i numeri decimali e il resto del CSS restano intatti


def test_sanitization():
    svg = b"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
        xmlns:i="http://ns.adobe.com/AdobeIllustrator/10.0/" viewBox="0 0 10 10" width="10" onload="x()">
      <script>alert(1)</script>
      <style>@import url(http://evil); .a { fill: url(http://evil/x) }</style>
      <foreignObject><div>x</div></foreignObject>
      <i:pgf>junk</i:pgf>
      <g id="aula" onclick="x()"><a xlink:href="javascript:alert(1)"><rect width="1" height="1"/></a></g>
      <use xlink:href="#aula"/>
    </svg>"""
    out = process_svg(svg).svg
    for bad in ("script", "onload", "onclick", "foreignObject", "javascript", "evil", "pgf", 'width="10"'):
        assert bad not in out
    assert 'xlink:href="#aula"' in out


@pytest.mark.parametrize(
    "data",
    [b"not xml", b"<html/>", b'<svg xmlns="http://www.w3.org/2000/svg"/>',
     b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><svg viewBox="0 0 1 1">&e;</svg>'],
)
def test_invalid(data):
    with pytest.raises(SvgError):
        process_svg(data)
