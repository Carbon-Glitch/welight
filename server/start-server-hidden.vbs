Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "cmd /c cd /d D:\project\yj\server && .venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8002 --reload > uvicorn.log 2>&1", 0, False
Set WshShell = Nothing
