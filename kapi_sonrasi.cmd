@echo off
rem Sabah turu öncelik kapısında beklediyse (logs\kapi_bekliyor.txt) günlük turu yeniden dener.
rem Windows görevi "MOF-Dokum-Kapi-Sonrasi": her gün 13:30'dan 21:30'a iki saatte bir. İşaret yoksa hiçbir şey yapmaz.
if not exist C:\Users\HQ\Documents\mof-dokum-onarim\logs\kapi_bekliyor.txt exit /b 0
call C:\Users\HQ\Documents\mof-dokum-onarim\gunluk_calistir.cmd
