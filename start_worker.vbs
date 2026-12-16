' Behind the Billions — Hidden Windows PC Worker launcher (logs to logs\worker.log)
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
projDir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = projDir
pyw = projDir & "\.venv\Scripts\pythonw.exe"
sh.Run """" & pyw & """ -m btb worker", 0, False
