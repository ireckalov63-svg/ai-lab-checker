@echo off
setlocal
set "LAB_ACTION=%~1"
echo AI Lab Checker - Ollama for Windows
echo This allows https://ai-lab-checker-ehwxhvtshxbn8jfdhkyh8e.streamlit.app to access your local Ollama API.
echo Run setup-ollama.cmd undo to remove this origin.
powershell.exe -NoProfile -Command ^
 "$ErrorActionPreference='Stop';" ^
 "$site='https://ai-lab-checker-ehwxhvtshxbn8jfdhkyh8e.streamlit.app';" ^
 "$cli=(Get-Command ollama.exe -CommandType Application -ErrorAction Stop).Source;" ^
 "$app=Join-Path (Split-Path $cli) 'ollama app.exe';" ^
 "$old=[Environment]::GetEnvironmentVariable('OLLAMA_ORIGINS','User');" ^
 "$system=[Environment]::GetEnvironmentVariable('OLLAMA_ORIGINS','Machine');" ^
 "$origins=@($old -split ',' | Where-Object { $_ -and $_.Trim() -ne $site });" ^
 "if($env:LAB_ACTION -ne 'undo'){if(!$old -and $system){$origins=@($system)}; $origins+=$site};" ^
 "$value=$origins -join ','; if(!$value){$value=$null};" ^
 "[Environment]::SetEnvironmentVariable('OLLAMA_ORIGINS',$value,'User');" ^
 "$env:OLLAMA_ORIGINS=if($value){$value}else{$system};" ^
 "Write-Host 'User settings saved. No network ports were opened.';" ^
 "$base='http://127.0.0.1:11434/api';" ^
 "$tray=Get-Process -Name 'ollama app' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $app };" ^
 "$server=Get-Process -Name 'ollama' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $cli };" ^
 "if($server -or $tray){" ^
 "  $ps=Invoke-RestMethod ($base+'/ps') -TimeoutSec 4;" ^
 "  if(!$tray -or $ps.models.Count -gt 0 -or $server.Count -gt 1){Write-Host 'Please quit Ollama from the tray and start it again to apply changes.';exit 0};" ^
 "  Write-Host 'Restarting idle Ollama desktop app...';" ^
 "  $tray | Stop-Process -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2;" ^
 "  if($server -and !$server.HasExited){$server | Stop-Process -ErrorAction SilentlyContinue; Start-Sleep -Seconds 1}" ^
 "};" ^
 "if(!(Test-Path -LiteralPath $app)){Write-Host 'Start ollama serve in a new terminal.';exit 0};" ^
 "Start-Process -FilePath $app -WindowStyle Hidden;" ^
 "for($n=0;$n -lt 20;$n++){try{$response=Invoke-WebRequest -UseBasicParsing -Uri ($base+'/tags') -Headers @{Origin=$site} -TimeoutSec 2;break}catch{if($env:LAB_ACTION -eq 'undo' -and $_.Exception.Response.StatusCode -eq 403){Write-Host 'Site access removed.';exit 0};Start-Sleep -Seconds 1}};" ^
 "if(!$response){throw 'Could not verify access. Quit Ollama, restart it and try again.'};" ^
 "if($env:LAB_ACTION -eq 'undo'){Write-Host 'Origin removed. Check for other permissions in existing settings.';exit 0};" ^
 "if(!$response.Headers['Access-Control-Allow-Origin']){throw 'Ollama did not confirm site access.'};" ^
 "if(($response.Content | ConvertFrom-Json).models.name -contains 'qwen2.5:7b'){Write-Host 'Ready. Open the website and allow local network access.'}else{Write-Host 'Download the model with: ollama pull qwen2.5:7b'}"
set "result=%errorlevel%"
if not "%result%"=="0" echo Setup failed. Verify that Ollama for Windows is installed.
if not "%~2"=="quiet" pause
exit /b %result%
