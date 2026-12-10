"""Convert an existing SVG to previews without changing its editable source."""
import math, os, re, shutil, subprocess, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

MM2PX = 96 / 25.4

def find_exe(names):
    return next((path for name in names if (path := shutil.which(name))), None)


def browser_export(svg_path, dest, dpi):
    chrome = find_exe(["chromium", "chromium-browser", "google-chrome", "chrome", "msedge"])
    if not chrome and os.name == "nt":
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            for rel in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
                path = Path(os.getenv(env, ".")) / rel
                if path.is_file():
                    chrome = str(path)
                    break
            if chrome:
                break
    if not chrome:
        return False
    w, h = svg_w_mm(svg_path), svg_h_mm(svg_path)
    with tempfile.TemporaryDirectory() as root:
        page = Path(root) / "print.html"
        page.write_text('<meta charset="utf-8"><style>@page{size:%fmm %fmm;margin:0}'
                        'html,body{margin:0;background:white}img{display:block;width:%fmm;height:%fmm}</style>'
                        '<img src="%s">' % (w, h, w, h, svg_path.resolve().as_uri()), encoding="utf-8")
        args = [chrome, "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                "--allow-file-access-from-files", "--user-data-dir=" + str(Path(root)/"profile")]
        if dest.suffix == ".png":
            poppler = shutil.which("pdftoppm")
            if poppler:
                preview_pdf = Path(root) / "page.pdf"
                try:
                    subprocess.run(args + ["--no-pdf-header-footer",
                                           "--print-to-pdf=" + str(preview_pdf), page.as_uri()],
                                   check=True, timeout=60, capture_output=True)
                    subprocess.run([poppler, "-r", str(dpi), "-png", "-singlefile",
                                    str(preview_pdf), str(dest.resolve().with_suffix(""))],
                                   check=True, timeout=60, capture_output=True)
                    return dest.is_file() and dest.stat().st_size > 128
                except (OSError, subprocess.SubprocessError):
                    pass
            pixels = (math.ceil(w*dpi/25.4), math.ceil(h*dpi/25.4))
            css = "<style>body{zoom:%f}</style>" % (dpi/96.0)
            with page.open("a", encoding="utf-8") as html:
                html.write(css)
            args += ["--window-size=%d,%d" % pixels, "--screenshot=" + str(dest.resolve())]
        else:
            args += ["--no-pdf-header-footer", "--print-to-pdf=" + str(dest.resolve())]
        try:
            subprocess.run(args + [page.as_uri()], check=True, timeout=60, capture_output=True)
            return dest.is_file() and dest.stat().st_size > 128
        except (OSError, subprocess.SubprocessError):
            return False


def png_from_svg(svg_path, png_path, dpi, font_family):
    scale = dpi / 96.0
    try:
        import cairosvg
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), dpi=dpi)
        return "cairosvg"
    except Exception:
        pass
    exe = find_exe(["inkscape"])
    if exe:
        try:
            subprocess.run([exe, "--export-type=png", "--export-dpi=%d" % dpi,
                            "--export-filename=%s" % png_path, str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(png_path):
                return "inkscape"
        except Exception:
            pass
    exe = find_exe(["rsvg-convert"])
    if exe:
        try:
            subprocess.run([exe, "-z", "%.4f" % scale, "-o", str(png_path), str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(png_path):
                return "rsvg-convert"
        except Exception:
            pass
    return "chromium" if browser_export(svg_path, png_path, dpi) else None


def pdf_from_svg(svg_path, pdf_path, font_family):
    try:
        import cairosvg
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf_path))
        return "cairosvg"
    except Exception:
        pass
    exe = find_exe(["inkscape"])
    if exe:
        try:
            subprocess.run([exe, "--export-type=pdf", "--export-filename=%s" % pdf_path,
                            str(svg_path)], check=True, timeout=120, capture_output=True)
            if os.path.exists(pdf_path):
                return "inkscape"
        except Exception:
            pass
    exe = find_exe(["rsvg-convert"])
    if exe:
        try:
            subprocess.run([exe, "-f", "pdf", "-o", str(pdf_path), str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(pdf_path):
                return "rsvg-convert"
        except Exception:
            pass
    exe = find_exe(["libreoffice", "soffice"])
    if exe:
        try:
            subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir",
                            str(pdf_path.parent), str(svg_path)],
                           check=True, timeout=180, capture_output=True)
            target = pdf_path.parent / (svg_path.stem + ".pdf")
            if target.exists():
                if target != pdf_path:
                    shutil.move(str(target), str(pdf_path))
                return "libreoffice"
        except Exception:
            pass
    return "chromium" if browser_export(svg_path, pdf_path, 96) else None


def dimension(svg_path, axis):
    root = ET.parse(svg_path).getroot()
    raw = root.get(axis, "")
    match = re.fullmatch(r"([0-9.]+)(mm|cm|in|pt|pc|px)?", raw)
    if match:
        factors = {"mm":1.0, "cm":10.0, "in":25.4, "pt":25.4/72,
                   "pc":25.4/6, "px":25.4/96, None:25.4/96}
        return float(match[1]) * factors[match[2]]
    viewbox = root.get("viewBox", "").replace(",", " ").split()
    if len(viewbox) == 4:
        return float(viewbox[2 if axis == "width" else 3]) * 25.4 / 96
    raise ValueError("SVG requires an explicit viewport or viewBox")


def svg_w_mm(path):
    return dimension(path, "width")


def svg_h_mm(path):
    return dimension(path, "height")


def previews(svg_path, dpi=300):
    result = {"status": "partial", "warnings": [], "artifacts": {}}
    with tempfile.TemporaryDirectory(dir=svg_path.parent) as work:
        temporary = Path(work)
        for ext, converter, args, header in (
            ("pdf", pdf_from_svg, ("",), b"%PDF-"),
            ("png", png_from_svg, (dpi, ""), b"\x89PNG\r\n\x1a\n"),
        ):
            candidate = temporary / ("preview." + ext)
            name = converter(svg_path, candidate, *args)
            if name and candidate.is_file() and candidate.read_bytes().startswith(header):
                target = svg_path.with_suffix("." + ext)
                os.replace(candidate, target)
                result["artifacts"][ext] = {"name": target.name, "converter": name}
            else:
                result["warnings"].append("Unable to export " + ext)
    if len(result["artifacts"]) == 2:
        result["status"] = "complete"
    return result
