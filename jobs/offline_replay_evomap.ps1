$ErrorActionPreference = "Stop"

Write-Host "[1/3] load_dwd_from_raw"
python jobs/load_dwd_from_raw.py --project evomap --platform xiaohongshu

Write-Host "[2/3] run_project_pipeline"
python jobs/run_project_pipeline.py --project evomap --cycles 1

Write-Host "[3/3] build_dashboard_snapshot"
python jobs/build_dashboard_snapshot.py --project evomap

Write-Host "offline replay done"

