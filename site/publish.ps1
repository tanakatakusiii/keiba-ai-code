# 公開版（GitHub Pages）を更新する
# 使い方:  site フォルダで  .\publish.ps1
#   先に build_site.py を実行して out/data.json を新しくしておくこと
#   ビルドもまとめてするなら  .\publish.ps1 -Build
param([switch]$Build)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$gh = "C:\Program Files\GitHub CLI\gh.exe"

if ($Build) { py -3.14 -X utf8 build_site.py; if ($LASTEXITCODE) { throw "build_site.py で止まりました" } }
py -3.14 -X utf8 public_site.py --base https://tanakatakusiii.github.io/keiba-ai/
if ($LASTEXITCODE) { throw "public_site.py で止まりました" }

Set-Location public
git add -A
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Host "変更がないので、アップロードしませんでした"; exit 0 }
git commit -q -m ("予想を更新 " + (Get-Date -Format "yyyy-MM-dd HH:mm"))
# 競馬用のアカウントでアップロードする（今の名前は tanakatakusiii。このパソコンの gh には前の名前 kazuyattu-stack で登録されている）
# gh は成功の知らせもエラー出力に出すので、ここだけ止まらないようにする
$ErrorActionPreference = "Continue"
& $gh auth switch -h github.com -u kazuyattu-stack 2>&1 | Out-Null
& $gh auth setup-git 2>&1 | Out-Null
git push -q
if ($LASTEXITCODE) { throw "アップロードに失敗しました" }
Write-Host "アップロードしました → https://tanakatakusiii.github.io/keiba-ai/ （反映まで1〜2分）"
