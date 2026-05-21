Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "cmd /c cd /d """ & WshShell.CurrentDirectory & """ && npm run dev > dev.log 2>&1", 0, False
Set WshShell = Nothing
