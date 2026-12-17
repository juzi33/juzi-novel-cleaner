# 一键构建「橘子小说清理器.exe」
# 用法：在 PowerShell 里执行  .\build.ps1
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

Write-Host "[1/3] 编译前端样式 …"
Push-Location "$here\web"
if (-not (Test-Path "node_modules")) { npm install }
npx tailwindcss -i src.css -o styles.css --minify --config tailwind.config.js
Pop-Location

Write-Host "[2/3] 内嵌前端资源 …"
python gen_assets.py

Write-Host "[3/3] 打包单文件 exe …"
python -m PyInstaller --noconfirm --onefile --windowed --name "橘子小说清理器" `
  --distpath "$here\dist" --workpath "$env:TEMP\nl_build" --specpath "$env:TEMP\nl_build" `
  "$here\novel_web.py"
Copy-Item "$here\dist\橘子小说清理器.exe" "$here\橘子小说清理器.exe" -Force
Remove-Item "$here\dist" -Recurse -Force

Write-Host "完成：$here\橘子小说清理器.exe"