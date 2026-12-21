@echo off
REM Build the Android APK(s) on Windows.  Requires JDK 17 and the Android SDK.
REM   build.bat                -> all three variants
REM   build.bat ontpos         -> one variant (ontpos / rosette / charlene)
cd /d "%~dp0"
if "%1"=="" (
  call gradlew.bat assembleRelease
) else (
  call gradlew.bat assemble%1Release
)
echo.
echo APKs are under app\build\outputs\apk\
