"""Anindir uygulamasını başlatır (Anindir.exe de bunu çalıştırır): tarayıcıda yerel arayüz açılır."""

import sys

from anindir.sunucu import main

if __name__ == "__main__":
    sys.exit(main())
