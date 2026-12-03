@echo off
rem Anindir.exe'yi yeniden olusturur: once testleri calistirir, gecerse paketler.
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller requests pillow pytest || goto hata
python -m pytest tests -q || goto hata
python paketleme\simge_olustur.py paketleme\anindir.ico || goto hata
rem Yollar mutlak olmalı: PyInstaller bazılarını --specpath'e göre çözer.
python -m PyInstaller --noconfirm --onefile --windowed --name Anindir ^
  --icon "%~dp0paketleme\anindir.ico" --version-file "%~dp0paketleme\surum_bilgisi.txt" ^
  --add-data "%~dp0anindir\web;anindir\web" ^
  --distpath "%~dp0dagitim" --workpath "%~dp0build" --specpath "%~dp0build" "%~dp0baslat.py" || goto hata
rmdir /s /q "%~dp0build"
echo.
echo Hazir: %~dp0dagitim\Anindir.exe  (Python'u olmayan bilgisayarlar icin)
echo Bu bilgisayarda Anindir kisayolunu kullan: Akilli Uygulama Denetimi imzasiz exe'leri engelleyebilir.
pause
exit /b 0
:hata
echo.
echo Paketleme durdu: yukaridaki hataya bak.
pause
exit /b 1
