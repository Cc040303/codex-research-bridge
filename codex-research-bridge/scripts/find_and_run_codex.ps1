param(
  [string]$Workspace = ".",
  [ValidateSet("check","options","exec","review")][string]$Mode = "exec",
  [string]$BriefFile, [string]$OutputFile, [string]$Model,
  [string]$ReasoningEffort, [string]$ServiceTier,
  [ValidateSet("read-only","workspace-write")][string]$Sandbox = "workspace-write",
  [string]$Commit = "HEAD", [int]$Timeout = 900,
  [string[]]$InputFile, [string[]]$Expect, [string[]]$Require, [switch]$Files,
  [switch]$Confirmed, [switch]$NonGit
)
$ErrorActionPreference = "Stop"
$parameters = @("-B", (Join-Path $PSScriptRoot "bridge.py"), $Mode, "--workspace", $Workspace, "--timeout", "$Timeout")
if ($Mode -eq "exec") {
  if (!$BriefFile) { throw "Supply -BriefFile" }
  $parameters += @("--brief",$BriefFile)
  if ($Sandbox -eq "workspace-write") { $parameters += "--write" }
  if ($NonGit) { $parameters += "--non-git" }
}
if ($Mode -eq "review") { $parameters += @("--commit",$Commit) }
if ($OutputFile) { $parameters += @("--output",$OutputFile) }
if ($Model) { $parameters += @("--model",$Model) }
if ($ReasoningEffort) { $parameters += @("--effort",$ReasoningEffort) }
if ($ServiceTier) { $parameters += @("--tier",$ServiceTier) }
if ($Confirmed) { $parameters += "--confirmed" }
foreach ($item in $InputFile) { $parameters += @("--input",$item) }
foreach ($item in $Expect) { $parameters += @("--expect",$item) }
foreach ($item in $Require) { $parameters += @("--require",$item) }
if ($Files) { $parameters += "--files" }
& python @parameters
exit $LASTEXITCODE
