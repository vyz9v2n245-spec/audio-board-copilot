param(
    [Parameter(Mandatory = $true)]
    [string]$RepoUrl,
    [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "== 1. 检查工作区 =="
$status = git status --porcelain
if ($status) {
    Write-Host "工作区不干净，先提交或还原：" -ForegroundColor Red
    Write-Host $status
    exit 1
}
Write-Host "工作区干净"

Write-Host "== 2. 检查 remote =="
$remotes = git remote
if ($remotes -contains "origin") {
    $current = git remote get-url origin
    if ($current -ne $RepoUrl) {
        Write-Host "origin 已存在且地址不同：" -ForegroundColor Yellow
        Write-Host "  当前: $current"
        Write-Host "  目标: $RepoUrl"
        Write-Host "确认要改就手动执行：git remote set-url origin $RepoUrl"
        exit 1
    }
    Write-Host "origin 已配置: $current"
} else {
    git remote add origin $RepoUrl
    Write-Host "已添加 origin: $RepoUrl"
}

Write-Host "== 3. 推送 =="
git branch -M $Branch
git push -u origin $Branch
if ($LASTEXITCODE -ne 0) {
    Write-Host "推送失败。按顺序尝试：" -ForegroundColor Red
    Write-Host "1) 用 GitHub Desktop 推送"
    Write-Host "2) 配 SSH：ssh-keygen -t ed25519，把公钥加到 GitHub，再 git remote set-url origin git@github.com:<账号>/<仓库>.git"
    Write-Host "3) 配代理：git config --global http.proxy http://127.0.0.1:7897"
    exit 1
}

Write-Host "== 4. 推送后检查 =="
git log --oneline -3
git remote -v
Write-Host "完成。去 GitHub 确认仓库是 Public，并等 CI 跑完。" -ForegroundColor Green
