# Third-party licenses

The Apache License, Version 2.0 covers Hootorial's original code. Each dependency keeps its own license. This file lists key dependencies to review before distribution. It is not a complete set of notices for a binary release.

## Mac app and services

| Component | Where Hootorial uses it | Terms |
| --- | --- | --- |
| [PyMuPDF and MuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) | Camera frames and document conversion. Both Mac hosts bundle PyMuPDF. The materials service also uses it. | [AGPL-3.0 or a commercial license from Artifex](https://artifex.com/licensing) |
| [Phonemizer](https://github.com/bootphon/phonemizer) | The optional Pipecat speech build installs it through Kokoro ONNX. | GPL-3.0 |
| [eSpeak NG](https://github.com/espeak-ng/espeak-ng#license-information) | The optional speech build includes the native library through espeakng-loader. | GPL-3.0-or-later |

Commercial use and closed-source distribution are separate questions. If you plan to keep your product's source private, review the terms for PyMuPDF. Replace it or obtain suitable commercial rights if you cannot meet the AGPL terms. You can omit the optional speech packages by building without `--pipecat`.

## Other components

Check the exact versions in the npm and Cargo lockfiles and the Python packages in the finished app. Include the licenses, notices and source required for those versions. Check the KaTeX fonts and the artwork separately. The ChatGPT icon comes from Simple Icons v13.21.0. Its source file identifies the artwork as CC0. Trademark rights are separate.

The source archive excludes downloaded model weights. Check the terms of each speech and search model before use or redistribution. The download lists are in `engine/speech/assets.py` and `service/search/install.py`.
