@echo off
REM Build the Android APK(s) on Windows.
REM Requires JDK 17, the Android SDK and Python 3.12 (the "py -3.12" launcher is used by default).
REM   build.bat                -> all three variants
REM   build.bat ontpos         -> one variant (ontpos / rosette / charlene)
cd /d "%~dp0"
if "%1"=="" (
  call gradlew.bat assembleRelease "-PBUILD_PYTHON=py -3.12"
) else (
  call gradlew.bat assemble%1Release "-PBUILD_PYTHON=py -3.12"
)
echo.
echo APKs are under app\build\outputs\apk\
