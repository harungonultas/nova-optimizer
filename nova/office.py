"""Selective installation of Office desktop applications with Microsoft's ODT."""
import shutil
import tempfile
import urllib.request
import winreg
from pathlib import Path
from xml.etree import ElementTree as ET

from . import util

APPS = {"Office.Word": "Word", "Office.Excel": "Excel", "Office.PowerPoint": "PowerPoint"}
PRODUCTS = {"Microsoft 365 Bireysel / Aile": "O365HomePremRetail", "Office Ev 2024": "Home2024Retail"}
DEFAULT_PRODUCT = "O365HomePremRetail"
COMPONENTS = set(APPS.values()) | {
    "Access", "Groove", "Lync", "OneDrive", "OneNote", "Outlook", "OutlookForWindows", "Publisher", "Teams"}
ODT_URL = ("https://download.microsoft.com/download/6c1eeb25-cf8b-41d9-8d0d-cc1dbc032140/"
           "officedeploymenttool_20527-20150.exe")
CONFIG_KEY = r"SOFTWARE\Microsoft\Office\ClickToRun\Configuration"


def existing_install(product):
    """Return the exclusions for this suite, or None for a new installation."""
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CONFIG_KEY, 0, winreg.KEY_READ | view)
        except FileNotFoundError:
            continue
        with key:
            try:
                ids = winreg.QueryValueEx(key, "ProductReleaseIds")[0]
            except FileNotFoundError:
                continue
            if not ids.strip():
                continue
            if ids.strip().lower() != product.lower():
                raise ValueError("Farklı bir Office ürünü kurulu. Mevcut kurulum için eşleşen lisansı seç.")
            try:
                value = winreg.QueryValueEx(key, product + ".ExcludedApps")[0]
            except FileNotFoundError:
                value = ""
            return {part.strip().lower() for part in value.split(",") if part.strip()}
    return None


def configuration(ids, product, existing=None):
    keys = set(ids)
    if not keys or not keys <= APPS.keys() or product not in PRODUCTS.values():
        raise ValueError("Office uygulamasını ve lisans türünü seç.")
    selected = {APPS[key] for key in keys}
    root = ET.Element("Configuration")
    add = ET.SubElement(root, "Add")
    suite = ET.SubElement(add, "Product", ID=product)
    if existing is None:
        ET.SubElement(suite, "Language", ID="MatchOS", Fallback="tr-tr")
    else:
        ET.SubElement(suite, "Language", ID="MatchInstalled", TargetProduct=product)
    for app in sorted(COMPONENTS - selected):
        if existing is None or app.lower() in existing:
            ET.SubElement(suite, "ExcludeApp", ID=app)
    ET.SubElement(root, "Display", Level="Full", AcceptEULA="TRUE")
    return ET.ElementTree(root)


def verify(path):
    literal = str(path).replace("'", "''")
    rc, _ = util.ps(
        r"Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1');"
        f"$s=Get-AuthenticodeSignature -LiteralPath '{literal}';"
        "if ($s.Status -ne 'Valid' -or $s.SignerCertificate.GetNameInfo('SimpleName',$false) "
        "-ne 'Microsoft Corporation') {exit 1}")
    if rc:
        raise ValueError("Microsoft yükleyici imzası doğrulanamadı.")


def install(ids, product, run):
    try:
        existing = existing_install(product)
        xml = configuration(ids, product, existing)
        with tempfile.TemporaryDirectory(prefix="NOVA-Office-") as folder:
            base = Path(folder)
            package = base / "odt.exe"
            setup = base / "setup.exe"
            config = base / "configuration.xml"
            xml.write(config, encoding="utf-8", xml_declaration=True)
            with urllib.request.urlopen(ODT_URL, timeout=60) as source, package.open("wb") as output:
                shutil.copyfileobj(source, output)
            verify(package)
            rc, message = run([str(package), "/quiet", f"/extract:{base}"], timeout=120)
            if rc or not setup.is_file():
                return -1, f"Office kurulum aracı açılamadı. {message}"
            verify(setup)
            return run([str(setup), "/configure", str(config)], timeout=7200)
    except (OSError, ValueError) as exc:
        return -1, str(exc)
