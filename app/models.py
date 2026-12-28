"""Arayüzden ve veritabanından bağımsız alan modelleri ve doğrulama."""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from bson import ObjectId

MAX_CENTS = 100_000_000


def object_id(value):
    if isinstance(value, ObjectId):
        return value
    if not isinstance(value, str) or not ObjectId.is_valid(value):
        raise ValueError('Geçersiz kayıt kimliği.')
    return ObjectId(value)


def text(value, label='Metin', maximum=200):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(f'{label} boş olamaz ve en fazla {maximum} karakter olmalıdır.')
    return value.strip()


def normalize(value):
    if not isinstance(value, str):
        raise ValueError('Arama metni geçerli bir metin olmalıdır.')
    return unicodedata.normalize('NFC', value).translate(str.maketrans({'I': 'ı', 'İ': 'i'})).lower()


def cents(value, allow_zero=False):
    if type(value) is not int or not (0 if allow_zero else 1) <= value <= MAX_CENTS:
        raise ValueError('Tutar tam sayı kuruş olarak 0–1.000.000 TL aralığında olmalıdır.')
    return value


def to_cents(value):
    try:
        amount = Decimal(str(value).replace(',', '.'))
        if not amount.is_finite() or amount <= 0 or amount > Decimal('1000000'):
            raise ValueError('Tutar 0 TL üzerinde ve en fazla 1.000.000 TL olmalıdır.')
        return cents(int((amount * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)))
    except (InvalidOperation, TypeError, OverflowError) as exc:
        raise ValueError('Geçerli bir tutar giriniz.') from exc


def tl(value):
    whole, frac = divmod(abs(int(value)), 100)
    return ('-' if value < 0 else '') + f'{whole:,}'.replace(',', '.') + f',{frac:02d} ₺'


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('Tarih YYYY-AA-GG biçiminde olmalıdır.')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError('Geçersiz takvim tarihi.') from exc


@dataclass(frozen=True)
class Abonelik:
    ad: str
    kategori_id: ObjectId
    tutar_kurus: int
    odeme_gunu: int
    baslangic_tarihi: str
    aktif: bool = True
    aciklama: str = ''
    periyot: str = 'monthly'
    durum: str | None = None

    @property
    def state(self):
        return self.durum or ('active' if self.aktif else 'paused')

    def validate(self):
        text(self.ad, 'Abonelik adı')
        object_id(self.kategori_id)
        cents(self.tutar_kurus)
        if type(self.odeme_gunu) is not int or not 1 <= self.odeme_gunu <= 31:
            raise ValueError('Ödeme günü 1–31 arasında olmalıdır.')
        iso_date(self.baslangic_tarihi)
        if self.periyot not in ('monthly', 'yearly') or self.state not in ('active', 'paused', 'cancelled'):
            raise ValueError('Geçersiz abonelik periyodu veya durumu.')
        if not isinstance(self.aciklama, str) or len(self.aciklama) > 4000:
            raise ValueError('Açıklama en fazla 4000 karakter olmalıdır.')


@dataclass(frozen=True)
class Fatura:
    baslik: str
    kategori_id: ObjectId
    tutar_kurus: int
    son_odeme_tarihi: str
    aciklama: str = ''
    abonelik_id: ObjectId | None = None

    def validate(self):
        text(self.baslik, 'Fatura başlığı')
        object_id(self.kategori_id)
        cents(self.tutar_kurus)
        iso_date(self.son_odeme_tarihi)
        if self.abonelik_id is not None:
            object_id(self.abonelik_id)
        if not isinstance(self.aciklama, str) or len(self.aciklama) > 4000:
            raise ValueError('Açıklama en fazla 4000 karakter olmalıdır.')
