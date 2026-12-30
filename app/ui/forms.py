"""Designer dosyalarını yükler; beş sayfanın ortak kaynağı main_window.ui'dir."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from PyQt5 import uic


DESIGNER_DIR = Path(__file__).parent / 'designer'
MAIN_UI = DESIGNER_DIR / 'main_window.ui'


def designer_style():
    """Renk ve stiller Designer'da da görünen ana formdan okunur."""
    return ET.parse(MAIN_UI).findtext('./widget/property[@name="styleSheet"]/string', '')


def load_page(target, name):
    """Ana formdaki bir sayfayı, işlemlerini yöneten QWidget sınıfına yükler.

    Böylece Designer'da düzenlenen sayfa uygulamada da aynı dosyadan açılır.
    Sayfa önekleri kaldırılır: invoicesPage_search -> self.search.
    """
    document = ET.parse(MAIN_UI)
    widget = document.find(f'.//widget[@name="{name}"]')
    if widget is None:
        raise ValueError(f'Designer sayfası bulunamadı: {name}')
    _load_widget(target, widget, name)


def load_dialog(target, filename):
    document = ET.parse(DESIGNER_DIR / filename)
    widget = document.find('widget')
    _load_widget(target, widget, widget.get('name'))


def _load_widget(target, widget, name):
    widget = deepcopy(widget)
    for element in widget.iter():
        object_name = element.get('name', '')
        if object_name.startswith(name + '_'):
            element.set('name', object_name[len(name) + 1:])
    form = ET.Element('ui', version='4.0')
    ET.SubElement(form, 'class').text = name
    form.append(widget)
    ET.SubElement(form, 'resources')
    ET.SubElement(form, 'connections')
    uic.loadUi(BytesIO(ET.tostring(form, encoding='utf-8')), target)
