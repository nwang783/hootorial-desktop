"""Tiny Office packages for the isolated material service tests."""
from io import BytesIO
from zipfile import ZipFile

def sample(kind, extra=None, link=""):
    out = BytesIO()
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    root = "http://schemas.openxmlformats.org/"
    main = "ppt/presentation.xml" if kind=="pptx" else "word/document.xml"
    subtype = "presentationml.presentation" if kind=="pptx" else "wordprocessingml.document"

    with ZipFile(out,"w") as z:
        def links(path, contents):
            z.writestr(path, f'<Relationships xmlns="{root}package/2006/relationships">{contents}</Relationships>')
        links("_rels/.rels",f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="{main}"/>'+link)
        overrides = [(main,subtype+".main")]
        if kind == "pptx":
            p = root+"presentationml/2006/main"
            a = root+"drawingml/2006/main"
            z.writestr(main,f'''<p:presentation xmlns:p="{p}" xmlns:r="{rel}">
                <p:sldIdLst><p:sldId id="256" r:id="s1"/><p:sldId id="257" r:id="s2"/></p:sldIdLst>
                <p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>''')
            links("ppt/_rels/presentation.xml.rels", "".join(
                f'<Relationship Id="s{i}" Type="{rel}/slide" Target="slides/slide{i}.xml"/>' for i in (1,2)))
            for i,text in enumerate(("Geometry","Pythagoras"),1):
                path = f"ppt/slides/slide{i}.xml"
                overrides.append((path, "presentationml.slide"))
                z.writestr(path, f'''<p:sld xmlns:p="{p}" xmlns:a="{a}"><p:cSld><p:spTree>
                    <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>
                    <p:sp><p:nvSpPr><p:cNvPr id="2" name="Heading"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
                    <p:spPr><a:xfrm><a:off x="457200" y="457200"/><a:ext cx="8000000" cy="800000"/></a:xfrm>
                    <a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
                    <p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody>
                    </p:sp></p:spTree></p:cSld></p:sld>''')
        else:
            z.writestr(main, f'''<w:document xmlns:w="{root}wordprocessingml/2006/main"><w:body>
                <w:p><w:r><w:t>Quadratic equations</w:t></w:r></w:p></w:body></w:document>''')
        z.writestr("[Content_Types].xml", f'<Types xmlns="{root}package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   + "".join(f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-officedocument.{t}+xml"/>'
                             for path,t in overrides) + '</Types>')
        if extra:
            z.writestr(extra,b"invalid")
    return out.getvalue()
