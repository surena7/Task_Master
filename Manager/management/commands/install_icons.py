"""Install the Font Awesome icons inside the project, so TaskMaster doesn't depend on the icon CDN.

    python manage.py install_icons            (or double-click get_icons.bat)

The CDN (cdnjs, part of Cloudflare) is blocked or very slow on many connections, which leaves
every icon blank. This downloads the free Font Awesome package once and puts the stylesheet
and font files in static/vendor/fontawesome/. Pages then use that copy automatically.

Sources, tried in order: GitHub (official release), then the jsDelivr mirror.
Font Awesome Free: icons CC BY 4.0, fonts SIL OFL 1.1, code MIT (see LICENSE.txt).
"""
import io
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

VERSION = "6.4.2"
GITHUB_ZIP = f"https://github.com/FortAwesome/Font-Awesome/releases/download/{VERSION}/fontawesome-free-{VERSION}-web.zip"
JSDELIVR = f"https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@{VERSION}/"
UA = {"User-Agent": "TaskMaster install_icons"}
FONT_MAGIC = {".woff2": b"wOF2", ".ttf": (b"\x00\x01\x00\x00", b"true", b"OTTO")}


def fetch(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def check_css(css):
    text = css.decode("utf-8", "replace")
    if "Font Awesome" not in text[:600] or ".fa-" not in text:
        raise ValueError("that isn't the Font Awesome stylesheet")
    return sorted(set(re.findall(r"url\(\.\./webfonts/([A-Za-z0-9_.-]+)\)", text)))


def check_font(name, data):
    ext = Path(name).suffix
    magic = FONT_MAGIC.get(ext)
    if magic is None:
        raise ValueError(f"unexpected font file {name}")
    if not data.startswith(magic if isinstance(magic, tuple) else (magic,)):
        raise ValueError(f"{name} isn't a real font file")


class Command(BaseCommand):
    help = "Download the free Font Awesome icons into static/vendor/fontawesome (so icons work without the CDN)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Reinstall even if the icons are already there.")

    def handle(self, *args, force=False, **options):
        target = Path(settings.BASE_DIR) / "static" / "vendor" / "fontawesome"
        if (target / "css" / "all.min.css").exists() and not force:
            self.stdout.write(self.style.SUCCESS("The icons are already installed (static/vendor/fontawesome)."))
            return
        files = None
        for name, getter in (("GitHub", self.from_github), ("jsDelivr", self.from_jsdelivr)):
            self.stdout.write(f"Downloading Font Awesome {VERSION} from {name}...")
            try:
                files = getter()
                break
            except Exception as exc:   # try the next source
                self.stdout.write(self.style.WARNING(f"  {name} didn't work: {exc}"))
        if not files:
            raise CommandError("The icons couldn't be downloaded from GitHub or jsDelivr.\n"
                               "Check the internet connection (or try with a VPN) and run this again.")
        tmp = target.with_name("fontawesome.new")
        if tmp.exists():
            shutil.rmtree(tmp)
        for rel, data in files.items():
            path = tmp / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if target.exists():
            shutil.rmtree(target)
        tmp.rename(target)
        size = sum(len(d) for d in files.values()) / 1024 / 1024
        self.stdout.write(self.style.SUCCESS(
            f"Installed {len(files)} files ({size:.1f} MB) in static/vendor/fontawesome. "
            "Restart the server and reload the page: the icons now come from TaskMaster itself."))

    def from_github(self):
        archive = zipfile.ZipFile(io.BytesIO(fetch(GITHUB_ZIP, timeout=120)))
        names = {Path(n).as_posix(): n for n in archive.namelist()}

        def read(suffix):
            match = [n for n in names if n.endswith(suffix)]
            if not match:
                raise ValueError(f"{suffix} missing in the package")
            return archive.read(names[match[0]])

        css = read("/css/all.min.css")
        files = {"css/all.min.css": css}
        for font in check_css(css):
            data = read(f"/webfonts/{font}")
            check_font(font, data)
            files[f"webfonts/{font}"] = data
        files["LICENSE.txt"] = read("/LICENSE.txt")
        return files

    def from_jsdelivr(self):
        css = fetch(JSDELIVR + "css/all.min.css")
        files = {"css/all.min.css": css}
        for font in check_css(css):
            data = fetch(JSDELIVR + f"webfonts/{font}")
            check_font(font, data)
            files[f"webfonts/{font}"] = data
        files["LICENSE.txt"] = fetch(JSDELIVR + "LICENSE.txt")
        return files
