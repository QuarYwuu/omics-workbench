# Release validation — 2026-09-15

Verified locally on Windows with a newly created isolated environment, uv 0.12.14, managed CPython 3.11.16 and the committed `uv.lock`.

- **15 automated tests passed**, including five-model SHAP additivity, train-only preprocessing, grouped splits, GA frequency counting, forced/excluded features, and protection against using test labels to select the threshold.
- CSV and XLSX upload, synthetic example creation without fabricated selection history, saved feature panels, custom compound-set enrichment, and project ZIP export passed.
- A complete reduced-budget training job for **RF, linear SVM and XGBoost** completed, generated ROC and SHAP figures, and returned a single-sample prediction CSV.
- The actual Windows PowerShell launcher started the Waitress server from the isolated environment. Edge browser automation uploaded the example as a user file and checked the custom enrichment form; no JavaScript page errors occurred.
- The homepage screenshot uses only an empty workspace and synthetic-example text.

Linux and macOS launch scripts and GitHub Actions configuration are included. They have not been executed on Linux/macOS locally; check CI after publishing. The bootstrap download path for a machine with neither uv nor Python has not been tested on a separate clean operating-system installation. Scientific tests use small synthetic datasets and reduced budgets, not a rerun or validation of the original study.

Warnings about future pandas and matplotlib APIs were observed but did not cause test failures. macOS may require Homebrew `libomp`; minimal Linux systems may need `libgomp1`.
