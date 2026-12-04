# Регистрирует ежедневный запуск мониторинга в Планировщике заданий Windows.
# Запуск:  powershell -ExecutionPolicy Bypass -File setup_daily_task.ps1 [-Time 10:00]
# Удалить: Unregister-ScheduledTask -TaskName "FedresursMonitor" -Confirm:$false
param([string]$Time = "10:00")

$dir    = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = (Get-Command python).Source
$action  = New-ScheduledTaskAction -Execute $python -Argument "`"$dir\fedresurs_monitor.py`"" -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName "FedresursMonitor" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Готово: мониторинг будет запускаться каждый день в $Time (если ПК был выключен — при включении)."
