"""Kullanıcıya gösterilen hatalar. Mesajlar Türkçe ve ne yapılacağını söyler."""


class AnindirHatasi(Exception):
    """Arayüzde/komut satırında olduğu gibi gösterilecek, anlaşılır hata."""


class IptalEdildi(AnindirHatasi):
    """Kullanıcı işi durdurdu."""


class BaglantiHatasi(AnindirHatasi):
    """Geçici ağ sorunu; aynı iş tekrar denenebilir."""
