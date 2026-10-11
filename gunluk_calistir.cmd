@echo off
rem Dergah Sohbetleri doküm onarımı — günlük sürdürücü (Windows görevi "MOF-Dokum-Devam" çağırır).
rem Yalnız yerel dosyalara yazar; canlı siteye yazmaz. Kota dolunca temiz durur.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=C:\Users\HQ\AppData\Local\Programs\Python\Python313\python.exe
cd /d C:\Users\HQ\Documents\mof-dokum-onarim\hat
echo ==== %date% %time% ==== >> ..\logs\gorev.log
%PY% C:\Users\HQ\Documents\sef\oncelik.py --kapi mof-dokum >> ..\logs\gorev.log 2>&1
rem Kapı kapalıysa (yeni sohbet yazıya çevriliyor ya da bekleniyor) işaret bırakılır; "MOF-Dokum-Kapi-Sonrasi" görevi
rem gün içinde yeniden dener (kapi_sonrasi.cmd), kapı açılınca tur o gün yine yapılır.
if errorlevel 1 (
  echo %date% %time% > ..\logs\kapi_bekliyor.txt
  exit /b 0
)
if exist ..\logs\kapi_bekliyor.txt del ..\logs\kapi_bekliyor.txt
rem Perşembe/Cumartesi: gece gelecek yeni sohbete Gemini payı kalsın diye tavan düşer (sef\oncelik.json "yedek").
for /f %%t in ('%PY% C:\Users\HQ\Documents\sef\oncelik.py --tavan mof-dokum') do set KOTA_TAVAN=%%t
if defined KOTA_TAVAN echo Gemini tavani bugun %KOTA_TAVAN%, yeni sohbete pay birakiliyor >> ..\logs\gorev.log
%PY% devam.py --adet 6 >> ..\logs\gorev.log 2>&1
