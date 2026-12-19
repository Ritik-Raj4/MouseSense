@echo off
setlocal
cd /d "%~dp0"
if not exist mouse_reader.dll (
  call build.cmd
  if errorlevel 1 goto problem
)
if exist         "%USERPROFILE%\AppData\Local\Python\pythoncore-3.14-64\python.exe" (
  "%USERPROFILE%\AppData\Local\Python\pythoncore-3.14-64\python.exe" mousesense.py %*
) else (
  py -3 mousesense.py %*
)
if not errorlevel 1 exit /b 0
:problem
echo MouseSense could not start. See the troubleshooting section in README.md.
pause
exit /b 1
                                                                                                