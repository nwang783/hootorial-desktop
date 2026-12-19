"""Render untrusted Office uploads once, on the material server."""
from io import BytesIO
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from xml.parsers import expat
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

from engine.materials.convert import InvalidMaterial, MAX_PREVIEW

_slots = BoundedSemaphore(2)
_invalid = "Choose a valid, unlocked PPTX or DOCX file."
_parts = {"pptx": ("ppt/presentation.xml", "presentationml.presentation"),
          "docx": ("word/document.xml", "wordprocessingml.document")}


def _check(raw: bytes, kind: str) -> None:
    main, subtype = _parts[kind]
    content_type = f"application/vnd.openxmlformats-officedocument.{subtype}.main+xml"
    declared = False

    def element(tag, attrs):
        nonlocal declared
        if tag == "Override" and attrs.get("PartName") == "/" + main:
            declared = attrs.get("ContentType") == content_type
        if tag == "Relationship":
            target = attrs.get("Target", "")
            if (attrs.get("TargetMode","").lower() == "external" or ":" in target or target.startswith("//")):
                if not attrs.get("Type","").endswith("/hyperlink"):
                    raise InvalidMaterial("Embed linked images and other resources before uploading.")

    def reject_doctype(*args):
        raise InvalidMaterial(_invalid)

    try:
        with ZipFile(BytesIO(raw)) as package:
            parts = package.infolist()
            if len(parts) > 5000 or sum(p.file_size for p in parts) > 96 * 1024 * 1024:
                raise InvalidMaterial("This document is too complex. Split it into smaller files.")
            names = set()
            for part in parts:
                name = part.filename.lower()
                if (name in names or name.startswith("/") or ".." in name.split("/") or "\\" in name
                        or part.flag_bits & 1 or part.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                    raise InvalidMaterial(_invalid)
                names.add(name)
                if "vbaproject" in name or "/activex/" in name or "/embeddings/oleobject" in name:
                    raise InvalidMaterial("Remove macros and embedded objects or export a PDF.")
                if name == "[content_types].xml" or name.endswith(".rels"):
                    parser = expat.ParserCreate(namespace_separator=" ")
                    parser.StartDoctypeDeclHandler = reject_doctype
                    parser.StartElementHandler = lambda tag, attrs: element(tag.rsplit(" ", 1)[-1], attrs)
                    parser.Parse(package.read(part), True)
            if not declared or main not in names or "_rels/.rels" not in names:
                raise InvalidMaterial(_invalid)
    except (BadZipFile, EOFError, KeyError, NotImplementedError, expat.ExpatError, zlib.error, UnicodeError):
        raise InvalidMaterial(_invalid) from None


def executable() -> Path | None:
    paths = [os.getenv("HOOT_SOFFICE"), "/Applications/LibreOffice.app/Contents/MacOS/soffice",
             shutil.which("soffice")]
    return next((Path(p).resolve() for p in paths if p and os.access(p,os.X_OK)), None)


def _command(binary: Path, job: Path, kind: str) -> list[str]:
    # Only the job directory is writable. Do not inherit credentials or network access.
    if sys.platform == "darwin":
        bundle = next((p for p in binary.parents if p.suffix == ".app"), None)
        if not bundle:
            raise InvalidMaterial("Configure the LibreOffice app executable on the materials server.")
        prefix = ["/usr/bin/sandbox-exec", "-D", f"OFFICE={bundle}", "-D", f"JOB={job}", "-p", """
            (version 1)
            (allow default)
            (deny network* file-write*)
            (deny file-read-data (subpath "/Users") (subpath "/private/var/folders") (subpath "/private/tmp"))
            (allow file-read-data (subpath (param "OFFICE")))
            (allow file-read-data file-write* (subpath (param "JOB")) (literal "/dev/null"))
        """]
    else:
        prefix = ["bwrap","--unshare-all","--die-with-parent","--ro-bind","/usr","/usr",
                  "--ro-bind","/etc/fonts","/etc/fonts","--ro-bind-try","/var/cache/fontconfig","/var/cache/fontconfig",
                  "--proc","/proc","--dev","/dev","--tmpfs","/tmp","--bind",str(job),str(job),"--chdir",str(job)]
        for path in ("/bin","/lib","/lib64"):
            prefix.extend(["--ro-bind-try",path,path])
    export = ('pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
              if kind == "pptx" else "pdf:writer_pdf_Export")
    return [*prefix, str(binary), "-env:UserInstallation="+(job/"profile").as_uri(), "--headless",
            "--nologo", "--nodefault", "--norestore", "--convert-to", export, "--outdir", str(job),
            str(job/("source."+kind))]


def render(raw: bytes, kind: str) -> bytes:
    _check(raw, kind)
    binary = executable()
    if not binary:
        raise InvalidMaterial("The server needs LibreOffice. Upload a PDF instead.")
    if not _slots.acquire(timeout=2):
        raise InvalidMaterial("The document converter is busy. Try again.")
    try:
        with TemporaryDirectory(prefix="hoot-office-") as folder:
            job = Path(folder).resolve()
            (job/("source."+kind)).write_bytes(raw)
            env = dict(PATH="/usr/bin:/bin",HOME=str(job),TMPDIR=str(job),LANG="en_US.UTF-8")
            with subprocess.Popen(_command(binary,job,kind), cwd=job, env=env, start_new_session=True,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
                try:
                    code = proc.wait(timeout=14)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL)
                    raise InvalidMaterial("Conversion took too long. Split the file or export a PDF.") from None
            output = job/"source.pdf"
            if code or output.is_symlink() or not output.is_file():
                raise InvalidMaterial("Could not convert this document. Try a PDF copy.")
            if output.stat().st_size > MAX_PREVIEW:
                raise InvalidMaterial("The preview is too large. Split the file or compress its images.")
            return output.read_bytes()
    except OSError:
        raise InvalidMaterial("The document converter is unavailable. Try a PDF copy.") from None
    finally:
        _slots.release()
