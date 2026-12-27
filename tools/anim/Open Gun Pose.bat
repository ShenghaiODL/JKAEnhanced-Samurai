@echo off
rem Drag a pose file onto this, or double-click for the Z-6 walk.
setlocal
if "%BLENDER%"=="" set "BLENDER=E:\Blender\blender.exe"
if "%JKA_MODELS%"=="" set "JKA_MODELS=G:\My Drive\Sheng's JK Enhanced\Mod Assets (Including Base Files)\models"
set "POSE=%~1"
if "%POSE%"=="" set "POSE=%~dp0poses\z6_walk1.json"
start "" "%BLENDER%" --python "%~dp0blender_gun_pose.py" -- "%POSE%" "%JKA_MODELS%"
