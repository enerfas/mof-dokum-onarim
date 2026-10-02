@echo off
rem Dergah Sohbetleri doküm onarımı — günlük sürdürücü (Windows görevi "MOF-Dokum-Devam" çağırır).
rem Yalnız yerel dosyalara yazar; canlı siteye yazmaz. Kota dolunca temiz durur.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d C:\Users\HQ\Documents\mof-dokum-onarim\hat
echo ==== %date% %time% ==== >> ..\logs\gorev.log
C:\Users\HQ\AppData\Local\Programs\Python\Python313\python.exe C:\Users\HQ\Documents\sef\oncelik.py --kapi mof-dokum >> ..\logs\gorev.log 2>&1
if errorlevel 1 exit /b 0
C:\Users\HQ\AppData\Local\Programs\Python\Python313\python.exe devam.py --adet 6 >> ..\logs\gorev.log 2>&1
