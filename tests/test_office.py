import pytest

from engine.materials.convert import InvalidMaterial
from service.search import office
from office_samples import sample


@pytest.mark.parametrize("raw", [
    b"not a zip", b"%PDF-1.7", sample("docx"),
    sample("pptx",extra="../outside"), sample("pptx",extra="ppt/vbaProject.bin"),
    sample("pptx",link='<Relationship TargetMode="External" Target="https://example.test/img" Type="image"/>'),
])
def test_reject_invalid_office_before_conversion(raw,monkeypatch):
    monkeypatch.setattr(office,"executable",lambda:pytest.fail("Started converter"))
    with pytest.raises(InvalidMaterial):
        office.render(raw,"pptx")


def test_office_missing_converter(monkeypatch):
    monkeypatch.setattr(office,"executable",lambda:None)
    with pytest.raises(InvalidMaterial,match="LibreOffice"):
        office.render(sample("pptx"),"pptx")
