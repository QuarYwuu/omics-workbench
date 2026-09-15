# Omics Workbench

A local, English-language web interface for tabular omics analysis. Upload your own CSV or Excel matrix, explore the data, choose features, compare classifiers, and export figures and methods.

**Your data stays on your computer.** The application listens only on localhost. No account, cloud upload, or API key is needed. Internet is needed for the first installation; analysis uses local files.

[中文安装说明](README.zh-CN.md) · [Data formats](docs/DATA_FORMAT.md) · [Release notes](CHANGELOG.md)

![Omics Workbench local interface](docs/welcome.png)

## Download and start

Download this repository with **Code → Download ZIP** and extract it, or clone it with Git. Open the extracted project folder.

```sh
git clone https://github.com/QuarYwuu/omics-workbench.git
cd omics-workbench
```

| Computer | Start |
| --- | --- |
| Windows 10/11, 64-bit | Double-click **start.bat** |
| Linux | Run **bash start.sh** |
| macOS | Install OpenMP once with **brew install libomp**, then run **bash start.sh** |

The launcher installs uv if needed, downloads Python 3.11 if needed, creates `.venv`, installs the versions in `uv.lock`, and opens your browser. First setup can take several minutes and requires access to astral.sh, GitHub and PyPI. Do not close the terminal while using the app. Press Ctrl+C to stop it.

The default address is `http://127.0.0.1:8767`. If occupied, the launcher tries the next available port and prints the actual address. To suppress browser launch, run `start.bat --no-browser` or `bash start.sh --no-browser`.

The bootstrap scripts use the [official uv installers](https://docs.astral.sh/uv/getting-started/installation/). You can inspect these scripts or install uv manually first. uv supports [automatic Python installation](https://docs.astral.sh/uv/guides/install-python/).

## Workflow

1. **Import & review**: CSV/XLSX matrix, optional metadata and feature annotations; check missingness and labels.
2. **Preprocess & explore**: configurable imputation, normalization, transformation and scaling; descriptive PCA.
3. **Select features**: manual, automatic or guided selection; explicit include/exclude decisions; per-model GA selection counts with completed-run denominators and seed details.
4. **Train & validate**: Elastic Net, linear SVM, logistic regression, random forest and XGBoost; repeated splits, fold-local selection options and group-aware splits.
5. **Interpret & export**: ROC curves, SHAP, aligned three-panel figures, distributions, predictions, CSV tables and generated methods documents.
6. **Optional enrichment**: upload compound-set definitions and annotations containing compound IDs. Reference databases are not distributed in this repository. A fictional pathway example is included for testing the workflow.

Click **Load example dataset** to use 80 synthetic samples with 30 features. The example contains no patient data or prior research results. Selection frequencies appear after running GA, not before.

## Data and operation

- Projects, uploaded data, trained models and results are stored in `workspace/`, excluded from Git. Back up that folder when no task is running. Set `OMICS_WORKSPACE` to use another location; exclude that location from any repository yourself.
- Each person downloads their own copy and uses their own local workspace. This is not an account-based multi-user server.
- Current prediction tasks support **binary classification**. Fixed panels chosen from the complete dataset yield conditional validation; use fold-local selection for estimates that include the selection procedure.
- Only one analysis job runs at a time. The server deliberately uses one process with multiple threads. Do not run two instances against the same workspace. Interrupted jobs retain completed outputs but do not resume automatically.
- File uploads are limited to 250 MB per request. Start with the quick budget and a few seeds before larger GA searches.
- No automatic raw mass-spectrometry peak processing or batch correction is claimed. Verify the input scale before enabling another log transform.

## Troubleshooting

- **Installation download failed**: check network access to the download services; rerun the same launcher to retry. Corporate networks may require a configured proxy or certificate. Do not disable TLS verification.
- **libgomp.so.1 missing on Ubuntu/Debian**: install `sudo apt-get install libgomp1`.
- **libomp missing on macOS**: install `brew install libomp`, then start again. macOS and Linux CI are supplied, but only Windows has been tested locally for this release.
- **Browser did not open**: copy the address printed in the terminal. Keep the terminal open.
- **Need a fully offline machine**: perform installation on that machine while online first. Downloading the source ZIP alone does not contain Python or all dependency wheels.

For a preinstalled Python 3.11 environment, the manual alternative is `python -m venv .venv`, activate it, then `python -m pip install -r requirements.txt` and `python run.py`. This alternative uses version ranges; the launchers use the exact lockfile.

## Development and verification

```sh
uv run --locked python -m unittest discover -s tests -v
```

GitHub Actions runs the tests on Windows, Ubuntu and macOS. Local validation details are in `docs/VALIDATION.md`; a workflow file is not evidence that remote CI has already passed.

See [third-party notices](THIRD_PARTY_NOTICES.md). The repository owner should choose a license before advertising the project as open source; no license grant is inferred here.
