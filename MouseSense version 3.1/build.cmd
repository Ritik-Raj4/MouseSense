@echo off
setlocal
cd /d "%~dp0"
set "ZIG=.build\compiler\ziglang\zig.exe"
if not exist "%ZIG%" (
  echo Getting a local C++ compiler...
  uv pip install --target .build\compiler --cache-dir .build\cache --only-binary :all: ziglang==0.14.1
  if errorlevel 1 exit /b 1
)
set "LIBROOT=.build\compiler\ziglang\lib"
set "MINGW=%LIBROOT%\libc\mingw"
for %%L in (kernel32 user32) do (
  "%ZIG%" clang -E -P -x c -DDEF_X64 -I "%MINGW%\def-include" "%MINGW%\lib-common\%%L.def.in" -o .build\%%L.def
  if errorlevel 1 exit /b 1
  "%ZIG%" lld-link /lib /machine:x64 /def:.build\%%L.def /out:.build\%%L.lib
  if errorlevel 1 exit /b 1
)
"%ZIG%" clang -target x86_64-windows-gnu -isystem "%LIBROOT%\include" -isystem "%LIBROOT%\libc\include\any-windows-any" -std=c++17 -Wall -Wextra -O2 -fno-exceptions -fno-rtti -c mouse_reader.cpp -o .build\mouse.obj
if errorlevel 1 exit /b 1
"%ZIG%" lld-link /dll /noentry /nodefaultlib /out:mouse_reader.dll /implib:.build\mouse_reader.lib .build\mouse.obj .build\user32.lib .build\kernel32.lib
exit /b %errorlevel%
